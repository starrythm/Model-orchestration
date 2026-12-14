#!/usr/bin/env python3
"""Run a fusion sidekick as a separate command-line agent session.

For harnesses whose native sub-agents cannot be pinned to a cheaper model, and
for cross-vendor pairs. Starts the sidekick with a brief, keeps its session so
feedback continues the same conversation, logs every handoff, and keeps an
idle sidekick's prompt cache warm.

    dispatch.py start --backend codex --model <model> --mode implement --brief brief.md
    dispatch.py continue --message feedback.md
    dispatch.py status
    dispatch.py keepalive          # start the keepalive loop by hand
    dispatch.py stop               # the task is over: end the keepalive loop

The brief or message is read from a file, or from standard input with "-".
State lives in <repo>/.fusion/ (ignored by git). The sidekick's report is
printed after a few header lines.

Keepalive: after a handoff, when the sidekick's context is at least
keepalive.min_context_tokens, a detached background process sends the session
a no-op message every keepalive.interval_seconds until the next handoff, a
stop, or keepalive.max_pings. The numbers follow the sidekick's backend, because cache
lifetimes differ by provider. See SKILL.md section 7.

Exit codes: 0 sidekick finished; 1 sidekick run failed; 2 usage error;
3 cross-vendor run not allowed; 4 refused because this process is a sidekick;
5 the backend CLI is not installed; 124 timed out.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import shlex
import subprocess
import sys
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import (  # noqa: E402
    CLI_HARNESS,
    HARNESSES,
    git_head,
    git_root,
    is_placeholder,
    keepalive_settings,
    lead_harness,
    read_settings,
    sidekick_settings,
    sidekick_instructions,
    which,
)

BACKENDS = ("codex", "claude", "dsh")
STATE_DIR = ".fusion"
CLAUDE_TOOLS = {
    "implement": ("Read,Edit,Write,Bash,Grep,Glob", "Agent"),
    "explore": ("Read,Grep,Glob,Bash", "Agent,Edit,Write,NotebookEdit"),
}
# The sidekick's standing instructions tell it to answer this with "ok" and nothing else.
KEEPALIVE_PROMPT = (
    "KEEPALIVE\n\nThe lead has no feedback for you yet. This message only keeps your session warm. "
    "Do not use any tools and do not write a report. Reply with exactly: ok\n"
)
PING_TIMEOUT = 120  # seconds one keepalive ping may take
LOCK_STALE = 300  # a lock file older than this was left behind by a dead process


class Refused(Exception):
    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code


def now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def read_text_arg(value: str) -> str:
    text = sys.stdin.read() if value == "-" else Path(value).read_text(encoding="utf-8")
    if not text.strip():
        raise Refused(2, "the brief or message is empty")
    return text


def state_paths(repo: Path) -> tuple[Path, Path, Path, Path]:
    base = repo / STATE_DIR
    return base, base / "state.json", base / "handoffs.jsonl", base / "reports"


def ensure_state_dir(repo: Path) -> None:
    base, _, _, reports = state_paths(repo)
    reports.mkdir(parents=True, exist_ok=True)
    ignore = base / ".gitignore"
    if not ignore.exists():
        ignore.write_text("*\n", encoding="utf-8")  # keep .fusion out of git status and diffs


def load_state(repo: Path) -> dict:
    _, state_file, _, _ = state_paths(repo)
    if state_file.is_file():
        try:
            return json.loads(state_file.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    return {"sidekicks": {}}


def save_state(repo: Path, state: dict) -> None:
    ensure_state_dir(repo)
    _, state_file, _, _ = state_paths(repo)
    state_file.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def append_log(repo: Path, record: dict) -> None:
    _, _, log_file, _ = state_paths(repo)
    with log_file.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")


class Lock:
    """One writer at a time for a sidekick's session: a handoff and a keepalive ping never overlap."""

    def __init__(self, repo: Path, name: str, wait: float):
        self.repo, self.wait = repo, wait
        self.path = repo / STATE_DIR / f"{name}.lock"

    def __enter__(self) -> "Lock":
        ensure_state_dir(self.repo)
        deadline = time.monotonic() + self.wait
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, f"{os.getpid()} {now()}".encode())
                os.close(fd)
                return self
            except FileExistsError:
                try:
                    age = time.time() - self.path.stat().st_mtime
                except OSError:
                    continue
                if age > LOCK_STALE:
                    self._remove()
                    continue
                if time.monotonic() > deadline:
                    raise Refused(1, f"{self.path} is held by another fusion process; try again shortly")
                time.sleep(0.5)

    def __exit__(self, *exc) -> None:
        self._remove()

    def _remove(self) -> None:
        try:
            self.path.unlink()
        except OSError:
            pass


def check_cross_vendor(backend: str, lead: str | None, settings: dict | None) -> None:
    allowed = bool((settings or {}).get("cross_vendor")) or os.environ.get("FUSION_ALLOW_CROSS_VENDOR") == "1"
    if lead is None and not allowed:
        raise Refused(2, "pass --lead claude-code|codex|dsh: this copy of the skill does not say which harness the lead runs in")
    if CLI_HARNESS[backend] != lead and not allowed:
        raise Refused(
            3,
            f"cross-vendor run refused: the lead runs in {lead} and the sidekick would run in the {backend} CLI, which sends "
            "the brief and the code it reads to that vendor. The user has to allow this: set "
            '"cross_vendor": true in settings.md (install.py --cross-vendor).',
        )


def build_command(backend: str, sk: dict, workdir: Path, report_file: Path, resume: bool) -> tuple[list[str], bool]:
    """Return (command, instructions_in_prompt). The prompt itself goes to standard input."""
    mode, model, effort, session = sk["mode"], sk.get("model"), sk.get("effort"), sk.get("session_id")
    if backend == "codex":
        sandbox = "read-only" if mode == "explore" else "workspace-write"
        cmd = ["codex", "exec", "-s", sandbox, "-C", str(workdir)]
        if resume:
            cmd.append("resume")
        cmd += ["--json", "-m", model, "-o", str(report_file)]
        if effort:
            cmd += ["-c", f'model_reasoning_effort="{effort}"']
        if resume:
            cmd.append(session)
        cmd.append("-")
        return cmd, True
    if backend == "claude":
        allowed, disallowed = CLAUDE_TOOLS[mode]
        cmd = ["claude", "-p", "--output-format", "json", "--model", model,
               "--permission-mode", "acceptEdits" if mode == "implement" else "default",
               "--allowedTools", allowed, "--disallowedTools", disallowed,
               "--append-system-prompt", sidekick_instructions()]
        if effort:
            cmd += ["--effort", effort]
        if sk.get("budget_usd"):
            cmd += ["--max-budget-usd", str(sk["budget_usd"])]
        if resume:
            cmd += ["--resume", session]
        return cmd, False
    if backend == "dsh":
        cmd = ["dsh", "headless", "--json", "--approval-policy", "never"]
        if mode == "implement":
            cmd += ["--permission-mode", "workspace-write"]
        if resume:
            cmd += ["--session-id", session]
        cmd.append("-")
        return cmd, True
    raise Refused(2, f"unknown backend {backend}")


def _prompt_tokens(usage: object) -> int | None:
    """Tokens the model read on one request: fresh input plus what came from, or went into, the cache."""
    if not isinstance(usage, dict):
        return None
    total = 0
    for key in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"):
        value = usage.get(key)
        if isinstance(value, (int, float)):
            total += int(value)
    return total or None


def parse_output(backend: str, stdout: str, report_file: Path) -> dict:
    """Pull the session id, the report text, the context size and any cost figure out of a backend's output."""
    out: dict = {"session_id": None, "report": "", "cost_usd": None, "models_seen": None, "completed": None,
                 "context_tokens": None, "thread_tokens": None, "cache_ttl": None}
    if backend == "claude":
        try:
            data = json.loads(stdout.strip().splitlines()[-1]) if stdout.strip() else {}
        except json.JSONDecodeError:
            data = {}
        if isinstance(data, list):  # some versions print an array of events; the result comes last
            data = next((e for e in reversed(data) if isinstance(e, dict) and e.get("type") == "result"), {})
        out["session_id"] = data.get("session_id")
        out["report"] = data.get("result") or ""
        out["cost_usd"] = data.get("total_cost_usd")
        usage = data.get("modelUsage")
        out["models_seen"] = sorted(usage) if isinstance(usage, dict) else None
        out["completed"] = (not data.get("is_error")) if data else None
        # usage sums every request of the run; the last entry of usage.iterations is the final request,
        # which is the session's context size. Without iterations the sum is an upper bound.
        run_usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
        iterations = run_usage.get("iterations")
        last = iterations[-1] if isinstance(iterations, list) and iterations else run_usage
        out["context_tokens"] = _prompt_tokens(last)
        # Which lifetime the run's cache writes used. A headless run is a "main conversation" to Claude Code:
        # one hour on a subscription within plan usage, five minutes on an API key.
        written = run_usage.get("cache_creation") if isinstance(run_usage.get("cache_creation"), dict) else {}
        if written.get("ephemeral_1h_input_tokens"):
            out["cache_ttl"] = "1h"
        elif written.get("ephemeral_5m_input_tokens"):
            out["cache_ttl"] = "5m"
        return out
    for line in stdout.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        kind = event.get("type")
        if backend == "codex" and kind == "thread.started":
            out["session_id"] = event.get("thread_id")
        elif backend == "codex" and kind == "turn.completed":
            # input_tokens (cached ones included) is a running total for the whole thread, across resumes.
            # measure_context() turns it into this turn's share.
            usage = event.get("usage")
            if isinstance(usage, dict) and isinstance(usage.get("input_tokens"), (int, float)):
                out["thread_tokens"] = int(usage["input_tokens"])
        elif backend == "dsh" and kind == "session":
            out["session_id"] = event.get("sessionId")
        elif backend == "dsh" and kind == "final":
            out["session_id"] = event.get("sessionId") or out["session_id"]
            out["report"] = event.get("text") or ""
            reason = event.get("reason") or {}
            out["completed"] = reason.get("kind") == "completed"
    if backend == "codex" and report_file.is_file():
        out["report"] = report_file.read_text(encoding="utf-8")
    return out


def measure_context(sk: dict, parsed: dict) -> int | None:
    """This turn's context size in tokens, or None when the backend gave nothing to go on.

    Codex reports a running total for the thread, so the turn's share is the difference from the last
    total. That share sums the turn's requests: exact for a keepalive ping, which is one request, and an
    overstatement after a turn with several tool calls. Updates the running total kept in sk.
    """
    total = parsed.get("thread_tokens")
    if total is None:
        return parsed.get("context_tokens")
    previous = sk.get("thread_tokens") or 0
    sk["thread_tokens"] = total
    share = total - previous if total > previous else None
    parsed["context_tokens"] = share
    return share


def run_backend(cmd: list[str], workdir: Path, prompt: str, timeout: int) -> tuple[int, str, str, bool]:
    """Run one sidekick turn. Returns (exit code, stdout, stderr, timed out)."""
    resolved = [which(cmd[0]) or cmd[0]] + cmd[1:]  # a full path, so Windows .cmd shims start too
    env = dict(os.environ, FUSION_SIDEKICK="1")
    try:
        proc = subprocess.run(resolved, cwd=workdir, input=prompt, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=timeout, env=env)
        return proc.returncode, proc.stdout or "", proc.stderr or "", False
    except subprocess.TimeoutExpired as exc:
        stdout = exc.stdout.decode("utf-8", "replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        stderr = exc.stderr.decode("utf-8", "replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        return 124, stdout, stderr, True


# --- keepalive ---------------------------------------------------------------


def effective_keepalive(ka: dict, sk: dict) -> dict:
    """Tighten the numbers for a Claude sidekick that is not known to be on the one-hour cache."""
    if sk.get("backend") == "claude" and sk.get("cache_ttl") != "1h":
        return dict(ka, interval_seconds=min(ka["interval_seconds"], 240), max_pings=max(ka["max_pings"], 10))
    return ka


def keepalive_decision(sk: dict, ka: dict, force: bool) -> tuple[bool, str]:
    """Whether to keep this idle sidekick warm, and why or why not."""
    if not sk.get("session_id"):
        return False, "no session id, so there is nothing to continue"
    if force:
        return True, "forced"
    if not ka["enabled"]:
        return False, "turned off in settings.md"
    context = sk.get("context_tokens")
    if context is None:
        return False, "the backend did not report the context size (dispatch.py keepalive --force starts it anyway)"
    if context < ka["min_context_tokens"]:
        return False, f"context about {context} tokens, under the {ka['min_context_tokens']} threshold"
    return True, f"context about {context} tokens"


def spawn_keepalive(repo: Path, workdir: Path, name: str, ka: dict, force: bool) -> str:
    """Start the detached keepalive loop for an idle sidekick. Returns the loop's id."""
    loop_id = uuid.uuid4().hex[:12]
    with Lock(repo, name, wait=PING_TIMEOUT + 30):
        state = load_state(repo)
        sk = state["sidekicks"][name]
        sk.update(keepalive_id=loop_id, keepalive_pings=0, keepalive_ended=None, closed=False)
        save_state(repo, state)
    _, _, _, reports = state_paths(repo)
    cmd = [sys.executable, str(Path(__file__).resolve()), "keepalive", "--foreground", "--loop-id", loop_id,
           "--name", name, "--cwd", str(workdir), "--interval", str(ka["interval_seconds"]),
           "--max-pings", str(ka["max_pings"]), "--min-context-tokens", str(ka["min_context_tokens"])]
    if force:
        cmd.append("--force")
    env = {k: v for k, v in os.environ.items() if k != "FUSION_SIDEKICK"}
    options: dict = {"stdin": subprocess.DEVNULL, "stderr": subprocess.STDOUT, "cwd": str(workdir), "env": env}
    if os.name == "nt":
        options["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
    else:
        options["start_new_session"] = True
    with (reports / f"{name}-keepalive.log").open("a", encoding="utf-8") as log:
        subprocess.Popen(cmd, stdout=log, **options)
    return loop_id


def keepalive_loop(repo: Path, workdir: Path, name: str, ka: dict, loop_id: str, force: bool) -> str:
    """Ping the idle sidekick until something ends the idle stretch. Returns the reason it stopped."""
    _, state_file, _, reports = state_paths(repo)
    pings = 0
    reason = f"reached the limit of {ka['max_pings']} pings"
    while pings < ka["max_pings"]:
        # Sleep in short steps and peek at the state, so a stop or a new handoff ends this process promptly.
        wake = time.monotonic() + ka["interval_seconds"]
        while time.monotonic() < wake:
            time.sleep(max(0.1, min(5.0, wake - time.monotonic())))
            try:
                peek = json.loads(state_file.read_text(encoding="utf-8"))["sidekicks"].get(name)
            except (OSError, ValueError, KeyError):
                continue  # mid-write or missing: the locked check below decides
            if not peek or peek.get("keepalive_id") != loop_id:
                print(f"{now()} keepalive ended: stopped or replaced by a handoff", flush=True)
                return "stopped or replaced by a handoff"
        try:
            lock = Lock(repo, name, wait=30).__enter__()
        except Refused:
            reason = "the sidekick's lock was busy"
            break
        try:
            state = load_state(repo)
            sk = state["sidekicks"].get(name)
            if not sk or sk.get("keepalive_id") != loop_id:
                return "replaced by a newer handoff or keepalive loop"  # not ours to record any more
            if sk.get("busy") or sk.get("closed"):
                reason = "the sidekick is working" if sk.get("busy") else "the lead stopped it"
                break
            backend = sk["backend"]
            ping_file = reports / f"{name}-keepalive.md"
            # Same mode, model and flags as the last handoff: a different tool list or sandbox would change
            # the start of the prompt, and the ping would then miss the cache it is meant to refresh.
            cmd, _ = build_command(backend, sk, workdir, ping_file, resume=True)
            started = time.monotonic()
            code, stdout, stderr, timed_out = run_backend(cmd, workdir, KEEPALIVE_PROMPT, PING_TIMEOUT)
            duration = round(time.monotonic() - started)
            parsed = parse_output(backend, stdout, ping_file)
            ok = code == 0 and parsed["completed"] is not False
            (reports / f"{name}-keepalive.stdout.log").write_text(stdout, encoding="utf-8")  # last ping only
            pings += 1
            sk["keepalive_pings"] = pings
            sk["last_ping_at"] = now()
            if ok:
                sk["session_id"] = parsed["session_id"] or sk["session_id"]
                if measure_context(sk, parsed):
                    sk["context_tokens"] = parsed["context_tokens"]
            save_state(repo, state)
            append_log(repo, {"at": sk["last_ping_at"], "sidekick": name, "kind": "keepalive", "ping": pings,
                              "backend": backend, "model": sk.get("model") or "profile default", "exit_code": code,
                              "ok": ok, "timed_out": timed_out, "duration_s": duration,
                              "context_tokens": parsed["context_tokens"], "cost_usd": parsed["cost_usd"]})
            print(f"{sk['last_ping_at']} ping {pings} exit={code} ok={str(ok).lower()} "
                  f"context={parsed['context_tokens']} duration={duration}s", flush=True)
            if not ok:
                tail = " | ".join(stderr.strip().splitlines()[-3:])
                reason = f"a ping failed (exit {code}){': ' + tail if tail else ''}"
                break
            if not force and parsed["context_tokens"] and parsed["context_tokens"] < ka["min_context_tokens"]:
                reason = f"measured context {parsed['context_tokens']} tokens, under the threshold"
                break
        finally:
            lock.__exit__()
    with Lock(repo, name, wait=30):
        state = load_state(repo)
        sk = state["sidekicks"].get(name)
        if sk and sk.get("keepalive_id") == loop_id:
            sk["keepalive_id"] = None
            sk["keepalive_ended"] = reason
            save_state(repo, state)
    print(f"{now()} keepalive ended: {reason}", flush=True)
    return reason


def locate(args: argparse.Namespace) -> tuple[Path, Path]:
    workdir = Path(args.cwd).resolve()  # where the sidekick runs; a worktree or sub-folder is fine
    repo = git_root(workdir)  # state and reports live at the top of that working tree
    if repo is None:
        raise Refused(2, f"{workdir} is not inside a git repository; the lead reviews the sidekick's work with git diff")
    return workdir, repo


def keepalive_command(args: argparse.Namespace) -> int:
    workdir, repo = locate(args)
    name = args.name
    sk = load_state(repo)["sidekicks"].get(name)
    if not sk:
        raise Refused(2, f'no sidekick named "{name}" in {repo}; run start first')
    ka = keepalive_settings(read_settings(), CLI_HARNESS[sk["backend"]])
    ka = effective_keepalive(ka, sk)
    for key, value in (("interval_seconds", args.interval), ("max_pings", args.max_pings),
                       ("min_context_tokens", args.min_context_tokens)):
        if value is not None:
            ka[key] = value
    if args.loop_id:  # the detached loop itself
        keepalive_loop(repo, workdir, name, ka, args.loop_id, args.force)
        return 0
    if sk.get("busy"):
        raise Refused(2, f'sidekick "{name}" is working; keepalive is for an idle sidekick')
    wanted, why = keepalive_decision(sk, ka, args.force)
    if not wanted:
        print(f"[fusion] keepalive not started: {why}")
        return 0
    if args.foreground:
        loop_id = uuid.uuid4().hex[:12]
        with Lock(repo, name, wait=PING_TIMEOUT + 30):
            state = load_state(repo)
            state["sidekicks"][name].update(keepalive_id=loop_id, keepalive_pings=0, keepalive_ended=None, closed=False)
            save_state(repo, state)
        keepalive_loop(repo, workdir, name, ka, loop_id, args.force)
        return 0
    spawn_keepalive(repo, workdir, name, ka, args.force)
    print(f"[fusion] keepalive started ({why}): one ping every {ka['interval_seconds']}s, at most {ka['max_pings']}")
    return 0


def stop_command(args: argparse.Namespace) -> int:
    _, repo = locate(args)
    with Lock(repo, args.name, wait=PING_TIMEOUT + 30):
        state = load_state(repo)
        sk = state["sidekicks"].get(args.name)
        if not sk:
            raise Refused(2, f'no sidekick named "{args.name}" in {repo}')
        was_running = bool(sk.get("keepalive_id"))
        sk.update(keepalive_id=None, closed=True)
        if was_running:
            sk["keepalive_ended"] = "the lead stopped it"
        save_state(repo, state)
    print(f'[fusion] sidekick "{args.name}" closed; keepalive ' + ("stopped" if was_running else "was not running"))
    return 0


# --- handoffs ----------------------------------------------------------------


def handoff(args: argparse.Namespace, resume: bool) -> int:
    if os.environ.get("FUSION_SIDEKICK"):
        raise Refused(4, "FUSION_SIDEKICK is set: this process is a sidekick and must not start another sidekick")
    workdir, repo = locate(args)

    settings = read_settings()
    state = load_state(repo)
    name = args.name

    if resume:
        sk = state["sidekicks"].get(name)
        if not sk or not sk.get("session_id"):
            raise Refused(2, f'no sidekick named "{name}" to continue in {repo}; run start first')
        if args.mode:
            sk["mode"] = args.mode
        backend = sk["backend"]
        prompt = read_text_arg(args.message)
    else:
        backend = args.backend
        lead = args.lead or lead_harness(settings)
        configured = sidekick_settings(settings, CLI_HARNESS[backend])
        model = args.model or configured.get("model")
        effort = args.effort or configured.get("effort")
        if backend != "dsh" and is_placeholder(model):
            raise Refused(2, "--model is required (or record it with install.py); the sidekick model is the user's choice")
        if backend == "dsh" and args.model:
            print("[fusion] note: dsh headless has no model flag; it uses the headless profile's default model", file=sys.stderr)
            model = None
        check_cross_vendor(backend, lead, settings)
        sk = {"backend": backend, "model": model, "effort": effort, "mode": args.mode or "implement",
              "session_id": None, "handoffs": 0, "started_at": now(), "budget_usd": args.budget_usd}
        prompt = read_text_arg(args.brief)

    _, _, _, reports = state_paths(repo)
    number = sk["handoffs"] + 1
    report_file = reports / f"{name}-{number:03d}.md"
    cmd, instructions_in_prompt = build_command(backend, sk, workdir, report_file, resume)
    if instructions_in_prompt and not resume:
        prompt = sidekick_instructions() + "\n---\n\n" + prompt

    if args.dry_run:
        shown = [c if len(c) < 200 else c[:60] + "...[standing instructions]..." for c in cmd]
        print(json.dumps({"dry_run": True, "cwd": str(workdir), "command": shlex.join(shown),
                          "stdin_chars": len(prompt), "env": {"FUSION_SIDEKICK": "1"},
                          "report_file": str(report_file)}, indent=2))
        return 0

    if not which(cmd[0]):
        raise Refused(5, f"the {cmd[0]} CLI is not installed or not on PATH")

    # Take the session: wait out a keepalive ping in flight, then mark the sidekick busy so the loop ends.
    with Lock(repo, name, wait=PING_TIMEOUT + 30):
        state = load_state(repo)
        if resume:
            fresh = state["sidekicks"].get(name) or sk
            fresh["mode"] = sk["mode"]
            sk = fresh  # a ping may have moved the session id since we first looked
            cmd, _ = build_command(backend, sk, workdir, report_file, resume)
        pings_before = sk.get("keepalive_pings") or 0
        sk.update(busy=True, keepalive_id=None, closed=False)
        if not resume:
            sk["thread_tokens"] = None  # a new session starts its running total from zero
        state["sidekicks"][name] = sk
        save_state(repo, state)

    head_before = git_head(repo)
    started = time.monotonic()
    code, stdout, stderr, timed_out = run_backend(cmd, workdir, prompt, args.timeout)
    duration = round(time.monotonic() - started)

    parsed = parse_output(backend, stdout, report_file)
    if parsed["report"] and backend != "codex":
        report_file.write_text(parsed["report"], encoding="utf-8")
    (reports / f"{name}-{number:03d}.stdout.log").write_text(stdout, encoding="utf-8")
    if stderr.strip():
        (reports / f"{name}-{number:03d}.stderr.log").write_text(stderr, encoding="utf-8")

    head_after = git_head(repo)
    ok = code == 0 and parsed["completed"] is not False and bool(parsed["report"].strip())
    with Lock(repo, name, wait=30):
        state = load_state(repo)
        sk.update(handoffs=number, session_id=parsed["session_id"] or sk.get("session_id"), last_at=now(),
                  busy=False, keepalive_pings=0, keepalive_ended=None)
        if measure_context(sk, parsed):
            sk["context_tokens"] = parsed["context_tokens"]
        if parsed["cache_ttl"]:
            sk["cache_ttl"] = parsed["cache_ttl"]
        state["sidekicks"][name] = sk
        save_state(repo, state)

    record = {"at": sk["last_at"], "sidekick": name, "handoff": number, "kind": "continue" if resume else "start",
              "backend": backend, "model": sk.get("model") or "profile default", "effort": sk.get("effort"),
              "mode": sk["mode"], "exit_code": code, "ok": ok, "timed_out": timed_out, "duration_s": duration,
              "head_changed": head_before != head_after, "cost_usd": parsed["cost_usd"],
              "models_seen": parsed["models_seen"], "session_id": sk["session_id"],
              "context_tokens": parsed["context_tokens"], "keepalive_pings_before": pings_before}
    append_log(repo, record)

    header = (f"[fusion] sidekick={name} backend={backend} model={record['model']} handoff={number} "
              f"exit={code} ok={str(ok).lower()} duration={duration}s head_changed={str(record['head_changed']).lower()}")
    if parsed["models_seen"]:
        header += " models_seen=" + ",".join(parsed["models_seen"])
    if parsed["cost_usd"] is not None:
        header += f" cost_usd={parsed['cost_usd']}"
    print(header)

    ka = effective_keepalive(keepalive_settings(settings, CLI_HARNESS[backend]), sk)
    if args.no_keepalive:
        print("[fusion] keepalive: off for this handoff (--no-keepalive)")
    elif not ok:
        print("[fusion] keepalive: not started, the handoff did not finish cleanly")
    else:
        wanted, why = keepalive_decision(sk, ka, force=False)
        if wanted:
            try:
                spawn_keepalive(repo, workdir, name, ka, force=False)
                print(f"[fusion] keepalive: on ({why}); one ping every {ka['interval_seconds']}s while idle, "
                      f"at most {ka['max_pings']}. Run dispatch.py stop when the task is over.")
            except (OSError, Refused) as exc:
                print(f"[fusion] keepalive: could not start the background loop: {exc}")
        else:
            print(f"[fusion] keepalive: off ({why})")

    if record["head_changed"]:
        print("[fusion] warning: HEAD moved during the run. The sidekick was told not to commit; check git log.")
    if not sk["session_id"]:
        print("[fusion] warning: no session id was captured, so this sidekick cannot be continued.")
    if timed_out:
        print(f"[fusion] the sidekick did not finish within {args.timeout}s and was stopped.")
    if not parsed["report"].strip():
        tail = "\n".join(stderr.strip().splitlines()[-15:])
        print("[fusion] no report came back. Last lines of the CLI's error output:\n" + (tail or "(none)"))
    else:
        print(f"[fusion] report saved to {report_file}\n---")
        print(parsed["report"].rstrip())
    if timed_out:
        return 124
    return 0 if ok else 1


def status(args: argparse.Namespace) -> int:
    repo = git_root(Path(args.cwd).resolve()) or Path(args.cwd).resolve()
    state = load_state(repo)
    _, _, log_file, _ = state_paths(repo)
    records = []
    if log_file.is_file():
        for line in log_file.read_text(encoding="utf-8").splitlines():
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    handoffs = [r for r in records if r.get("kind") != "keepalive"]
    pings = [r for r in records if r.get("kind") == "keepalive"]
    costs = [r["cost_usd"] for r in records if isinstance(r.get("cost_usd"), (int, float))]
    print(json.dumps({
        "repo": str(repo),
        "sidekicks": state.get("sidekicks", {}),
        "handoffs": len(handoffs),
        "failed_handoffs": sum(1 for r in handoffs if not r.get("ok")),
        "keepalive_pings": len(pings),
        "failed_keepalive_pings": sum(1 for r in pings if not r.get("ok")),
        "total_duration_s": sum(r.get("duration_s") or 0 for r in records),
        "reported_cost_usd": round(sum(costs), 4) if costs else None,
        "log": records[-10:],
    }, indent=2, ensure_ascii=False))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    def common(p: argparse.ArgumentParser) -> None:
        p.add_argument("--name", default="sidekick", help='sidekick name (default "sidekick")')
        p.add_argument("--cwd", default=".", help="repository or worktree to work in (default: current directory)")

    def runnable(p: argparse.ArgumentParser) -> None:
        p.add_argument("--mode", choices=("explore", "implement"),
                       help="explore: read-only where the CLI can enforce it. implement: may edit and run commands")
        p.add_argument("--timeout", type=int, default=1800, help="seconds to wait for the sidekick (default 1800)")
        p.add_argument("--dry-run", action="store_true", help="print the command and run nothing")
        p.add_argument("--no-keepalive", action="store_true",
                       help="do not keep the sidekick's cache warm after this handoff (use it for the last one)")

    p_start = sub.add_parser("start", help="start a sidekick with a brief")
    common(p_start)
    runnable(p_start)
    p_start.add_argument("--backend", required=True, choices=BACKENDS, help="which CLI runs the sidekick")
    p_start.add_argument("--model", help="sidekick model (default: the one recorded in settings.md)")
    p_start.add_argument("--effort", help="reasoning effort for the sidekick")
    p_start.add_argument("--brief", required=True, help='file holding the brief, or "-" for standard input')
    p_start.add_argument("--lead", choices=HARNESSES,
                         help="the harness the lead runs in (default: the one this copy of the skill is for)")
    p_start.add_argument("--budget-usd", type=float, help="claude backend only: stop the sidekick past this spend")

    p_cont = sub.add_parser("continue", help="send feedback to the same sidekick")
    common(p_cont)
    runnable(p_cont)
    p_cont.add_argument("--message", required=True, help='file holding the feedback, or "-" for standard input')

    p_status = sub.add_parser("status", help="show sidekicks, the handoff log and keepalive pings")
    common(p_status)

    p_keep = sub.add_parser("keepalive", help="keep an idle sidekick's prompt cache warm (normally started for you)")
    common(p_keep)
    p_keep.add_argument("--force", action="store_true", help="ping even when the context is small or its size is unknown")
    p_keep.add_argument("--foreground", action="store_true", help="run the loop in this process instead of detaching")
    p_keep.add_argument("--interval", type=int, help="seconds between pings (default: settings.md, else the harness default)")
    p_keep.add_argument("--max-pings", type=int, help="pings before giving up (default: settings.md, else the harness default)")
    p_keep.add_argument("--min-context-tokens", type=int, help="context size that makes keepalive worthwhile")
    p_keep.add_argument("--loop-id", help=argparse.SUPPRESS)

    p_stop = sub.add_parser("stop", help="the task is over: end the keepalive loop for this sidekick")
    common(p_stop)

    args = parser.parse_args()
    try:
        if args.command == "start":
            return handoff(args, resume=False)
        if args.command == "continue":
            return handoff(args, resume=True)
        if args.command == "keepalive":
            return keepalive_command(args)
        if args.command == "stop":
            return stop_command(args)
        return status(args)
    except Refused as exc:
        print(f"[fusion] {exc}", file=sys.stderr)
        return exc.code
    except FileNotFoundError as exc:
        print(f"[fusion] file not found: {exc.filename}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
