#!/usr/bin/env python3
"""Run a fusion sidekick as a separate command-line agent session.

For harnesses whose native sub-agents cannot be pinned to a cheaper model, and
for cross-vendor pairs. Starts the sidekick with a brief, keeps its session so
feedback continues the same conversation, and logs every handoff.

    dispatch.py start --backend codex --model <model> --mode implement --brief brief.md
    dispatch.py continue --message feedback.md
    dispatch.py status

The brief or message is read from a file, or from standard input with "-".
State lives in <repo>/.fusion/ (ignored by git). The sidekick's report is
printed after a one-line header.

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
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import (  # noqa: E402
    CLI_HARNESS,
    HARNESSES,
    git_head,
    git_root,
    is_placeholder,
    only_harness,
    read_settings,
    sidekick_instructions,
    which,
)

BACKENDS = ("codex", "claude", "dsh")
STATE_DIR = ".fusion"
CLAUDE_TOOLS = {
    "implement": ("Read,Edit,Write,Bash,Grep,Glob", "Agent"),
    "explore": ("Read,Grep,Glob,Bash", "Agent,Edit,Write,NotebookEdit"),
}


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


def load_state(repo: Path) -> dict:
    _, state_file, _, _ = state_paths(repo)
    if state_file.is_file():
        try:
            return json.loads(state_file.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    return {"sidekicks": {}}


def save_state(repo: Path, state: dict) -> None:
    base, state_file, _, reports = state_paths(repo)
    reports.mkdir(parents=True, exist_ok=True)
    ignore = base / ".gitignore"
    if not ignore.exists():
        ignore.write_text("*\n", encoding="utf-8")  # keep .fusion out of git status and diffs
    state_file.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def check_cross_vendor(backend: str, lead: str | None, settings: dict | None) -> None:
    allowed = bool((settings or {}).get("cross_vendor")) or os.environ.get("FUSION_ALLOW_CROSS_VENDOR") == "1"
    if lead is None and not allowed:
        raise Refused(2, "pass --lead claude-code|codex|dsh: settings.md does not say which harness the lead runs in")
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


def parse_output(backend: str, stdout: str, report_file: Path) -> dict:
    """Pull the session id, the report text and any cost figure out of a backend's output."""
    out: dict = {"session_id": None, "report": "", "cost_usd": None, "models_seen": None, "completed": None}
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


def handoff(args: argparse.Namespace, resume: bool) -> int:
    if os.environ.get("FUSION_SIDEKICK"):
        raise Refused(4, "FUSION_SIDEKICK is set: this process is a sidekick and must not start another sidekick")
    workdir = Path(args.cwd).resolve()  # where the sidekick runs; a worktree or sub-folder is fine
    repo = git_root(workdir)  # state and reports live at the top of that working tree
    if repo is None:
        raise Refused(2, f"{workdir} is not inside a git repository; the lead reviews the sidekick's work with git diff")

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
        lead = args.lead or only_harness(settings)
        configured = ((settings or {}).get("sidekicks") or {}).get(CLI_HARNESS[backend], {})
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

    _, _, log_file, reports = state_paths(repo)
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

    save_state(repo, state)  # creates .fusion/ and its .gitignore before the run
    head_before = git_head(repo)
    env = dict(os.environ, FUSION_SIDEKICK="1")
    started = time.monotonic()
    timed_out = False
    try:
        proc = subprocess.run(cmd, cwd=workdir, input=prompt, capture_output=True, text=True,
                              timeout=args.timeout, env=env)
        code, stdout, stderr = proc.returncode, proc.stdout, proc.stderr
    except subprocess.TimeoutExpired as exc:
        timed_out, code = True, 124
        stdout = exc.stdout.decode() if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        stderr = exc.stderr.decode() if isinstance(exc.stderr, bytes) else (exc.stderr or "")
    duration = round(time.monotonic() - started)

    parsed = parse_output(backend, stdout, report_file)
    if parsed["report"] and backend != "codex":
        report_file.write_text(parsed["report"], encoding="utf-8")
    (reports / f"{name}-{number:03d}.stdout.log").write_text(stdout, encoding="utf-8")
    if stderr.strip():
        (reports / f"{name}-{number:03d}.stderr.log").write_text(stderr, encoding="utf-8")

    head_after = git_head(repo)
    ok = code == 0 and parsed["completed"] is not False and bool(parsed["report"].strip())
    sk["handoffs"] = number
    sk["session_id"] = parsed["session_id"] or sk.get("session_id")
    sk["last_at"] = now()
    state["sidekicks"][name] = sk
    save_state(repo, state)

    record = {"at": sk["last_at"], "sidekick": name, "handoff": number, "kind": "continue" if resume else "start",
              "backend": backend, "model": sk.get("model") or "profile default", "effort": sk.get("effort"),
              "mode": sk["mode"], "exit_code": code, "ok": ok, "timed_out": timed_out, "duration_s": duration,
              "head_changed": head_before != head_after, "cost_usd": parsed["cost_usd"],
              "models_seen": parsed["models_seen"], "session_id": sk["session_id"]}
    with log_file.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")

    header = (f"[fusion] sidekick={name} backend={backend} model={record['model']} handoff={number} "
              f"exit={code} ok={str(ok).lower()} duration={duration}s head_changed={str(record['head_changed']).lower()}")
    if parsed["models_seen"]:
        header += " models_seen=" + ",".join(parsed["models_seen"])
    if parsed["cost_usd"] is not None:
        header += f" cost_usd={parsed['cost_usd']}"
    print(header)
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
    costs = [r["cost_usd"] for r in records if isinstance(r.get("cost_usd"), (int, float))]
    print(json.dumps({
        "repo": str(repo),
        "sidekicks": state.get("sidekicks", {}),
        "handoffs": len(records),
        "failed_handoffs": sum(1 for r in records if not r.get("ok")),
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

    p_start = sub.add_parser("start", help="start a sidekick with a brief")
    common(p_start)
    runnable(p_start)
    p_start.add_argument("--backend", required=True, choices=BACKENDS, help="which CLI runs the sidekick")
    p_start.add_argument("--model", help="sidekick model (default: the one recorded in settings.md)")
    p_start.add_argument("--effort", help="reasoning effort for the sidekick")
    p_start.add_argument("--brief", required=True, help='file holding the brief, or "-" for standard input')
    p_start.add_argument("--lead", choices=HARNESSES,
                         help="the harness the lead runs in (default: from settings.md when it lists exactly one)")
    p_start.add_argument("--budget-usd", type=float, help="claude backend only: stop the sidekick past this spend")

    p_cont = sub.add_parser("continue", help="send feedback to the same sidekick")
    common(p_cont)
    runnable(p_cont)
    p_cont.add_argument("--message", required=True, help='file holding the feedback, or "-" for standard input')

    p_status = sub.add_parser("status", help="show sidekicks and the handoff log")
    common(p_status)

    args = parser.parse_args()
    try:
        if args.command == "start":
            return handoff(args, resume=False)
        if args.command == "continue":
            return handoff(args, resume=True)
        return status(args)
    except Refused as exc:
        print(f"[fusion] {exc}", file=sys.stderr)
        return exc.code
    except FileNotFoundError as exc:
        print(f"[fusion] file not found: {exc.filename}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
