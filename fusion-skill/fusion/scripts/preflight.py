#!/usr/bin/env python3
"""Check that fusion can run here, and report what is and is not in place.

Prints one JSON object. Exit code 0 when nothing blocks a run for the chosen
harness, 1 when something does, 2 on usage errors. Makes no model calls and
prints no secrets (only whether a key is present).

    python3 preflight.py --harness claude-code
    python3 preflight.py --harness codex --check-login
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import (  # noqa: E402
    HARNESS_CLI,
    HARNESSES,
    SKILL_DIR,
    git_root,
    only_harness,
    read_settings,
    run,
    which,
)

DSH_MIN_NODE = (24, 9, 0)


def cli_info(name: str) -> dict:
    path = which(name)
    if not path:
        return {"installed": False}
    code, out = run([name, "--version"])
    return {"installed": True, "path": path, "version": out.splitlines()[0] if code == 0 and out else None}


def node_version() -> tuple[int, ...] | None:
    code, out = run(["node", "--version"])
    match = re.match(r"v?(\d+)\.(\d+)\.(\d+)", out) if code == 0 else None
    return tuple(int(x) for x in match.groups()) if match else None


def claude_agent(project: Path) -> dict:
    """Find the Claude Code sidekick definition and the model it pins."""
    for scope, base in (("project", project / ".claude" / "agents"), ("user", Path.home() / ".claude" / "agents")):
        path = base / "fusion-sidekick.md"
        if path.is_file():
            text = path.read_text(encoding="utf-8")
            front = text.split("---", 2)[1] if text.startswith("---") else ""
            model = re.search(r"^model:\s*(.+)$", front, re.MULTILINE)
            tools = re.search(r"^tools:\s*(.+)$", front, re.MULTILINE)
            return {
                "found": True,
                "scope": scope,
                "path": str(path),
                "model": model.group(1).strip() if model else None,
                "tools": tools.group(1).strip() if tools else None,
            }
    return {"found": False}


def codex_agent(project: Path) -> dict:
    for scope, base in (("project", project / ".codex" / "agents"), ("user", Path.home() / ".codex" / "agents")):
        path = base / "fusion-sidekick.toml"
        if path.is_file():
            model = re.search(r'^model\s*=\s*"([^"]*)"', path.read_text(encoding="utf-8"), re.MULTILINE)
            return {"found": True, "scope": scope, "path": str(path), "model": model.group(1) if model else None}
    return {"found": False}


def skill_installs(project: Path) -> list[str]:
    home = Path.home()
    dsh_home = Path(os.environ.get("DSH_HOME") or home / ".dsh")
    agents_home = Path(os.environ.get("DSH_AGENTS_HOME") or home / ".agents")
    candidates = [
        project / ".claude" / "skills" / "fusion",
        home / ".claude" / "skills" / "fusion",
        project / ".agents" / "skills" / "fusion",
        agents_home / "skills" / "fusion",
        project / ".dsh" / "skills" / "fusion",
        dsh_home / "skills" / "fusion",
    ]
    return [str(p) for p in candidates if (p / "SKILL.md").is_file()]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--harness", choices=HARNESSES, help="the harness the lead runs in")
    parser.add_argument("--project", default=".", help="project directory (default: current directory)")
    parser.add_argument("--check-login", action="store_true", help="also ask each installed CLI for its sign-in status")
    args = parser.parse_args()

    project = Path(args.project).resolve()
    settings = read_settings()
    harness = args.harness or only_harness(settings)
    problems: list[str] = []
    notes: list[str] = []

    root = git_root(project)
    git = {"installed": which("git") is not None, "repository": str(root) if root else None}
    if not git["installed"]:
        problems.append("git is not installed; the lead reviews the sidekick's work with git diff")
    elif not root:
        problems.append(f"{project} is not inside a git repository")
    else:
        _, status = run(["git", "status", "--porcelain"], cwd=project)
        git["uncommitted_entries"] = len([line for line in status.splitlines() if line.strip()])
        if git["uncommitted_entries"]:
            notes.append("the working tree already has uncommitted changes; the sidekick's diff will be mixed with them")

    clis = {name: cli_info(name) for name in HARNESS_CLI.values()}
    node = node_version()
    if clis["dsh"]["installed"] and node and node < DSH_MIN_NODE:
        notes.append("dsh needs Node %d.%d.%d or later; found %s" % (*DSH_MIN_NODE, ".".join(map(str, node))))

    env = {
        "FUSION_SIDEKICK": bool(os.environ.get("FUSION_SIDEKICK")),
        "CLAUDE_CODE_SUBAGENT_MODEL": os.environ.get("CLAUDE_CODE_SUBAGENT_MODEL") or None,
        "CODEX_API_KEY_present": bool(os.environ.get("CODEX_API_KEY")),
        "ANTHROPIC_API_KEY_present": bool(os.environ.get("ANTHROPIC_API_KEY")),
        "DEEPSEEK_API_KEY_present": bool(os.environ.get("DEEPSEEK_API_KEY")),
    }
    if env["FUSION_SIDEKICK"]:
        problems.append("FUSION_SIDEKICK is set: this process is itself a sidekick and must not start another")

    sidekick: dict = {}
    configured = ((settings or {}).get("sidekicks") or {}).get(harness or "", {})
    if harness == "claude-code":
        sidekick = claude_agent(project)
        if not sidekick["found"]:
            problems.append("no .claude/agents/fusion-sidekick.md; run scripts/install.py --harness claude-code")
        elif not sidekick.get("model") or sidekick["model"] == "inherit":
            problems.append("the sidekick definition does not pin a model, so it would run on the lead's model")
        if env["CLAUDE_CODE_SUBAGENT_MODEL"]:
            notes.append("CLAUDE_CODE_SUBAGENT_MODEL is set; it is used only when the definition has no model")
    elif harness == "codex":
        sidekick = {"native_agent": codex_agent(project), "configured": configured}
        if not clis["codex"]["installed"]:
            problems.append("the codex CLI is not on PATH")
        if not configured.get("model"):
            problems.append("no sidekick model recorded for codex in settings.md; run scripts/install.py --harness codex")
        notes.append("native Codex sub-agents may run on the parent's model; adapters/codex.md explains the exec path")
    elif harness == "dsh":
        sidekick = {"configured": configured}
        if not configured.get("model") or not configured.get("provider"):
            problems.append("no sidekick provider and model recorded for dsh in settings.md")
        notes.append("the user must enable Plugins > Subagent > Model selection and start a new session (adapters/dsh.md)")
    else:
        notes.append("no harness given and none in settings.md; pass --harness")

    logins: dict = {}
    if args.check_login:
        if clis["codex"]["installed"]:
            code, _ = run(["codex", "login", "status"], timeout=20)
            logins["codex"] = "signed in" if code == 0 else "not signed in"
        if clis["claude"]["installed"]:
            code, _ = run(["claude", "auth", "status"], timeout=20)
            logins["claude"] = "signed in" if code == 0 else "not signed in or status unavailable"
        if clis["dsh"]["installed"]:
            logins["dsh"] = "not checked: headless reads DEEPSEEK_API_KEY or a .env file"

    result = {
        "ok": not problems,
        "harness": harness,
        "project": str(project),
        "skill_dir": str(SKILL_DIR),
        "git": git,
        "clis": clis,
        "node": ".".join(map(str, node)) if node else None,
        "skill_installs": skill_installs(project),
        "settings": settings,
        "sidekick": sidekick,
        "env": env,
        "logins": logins,
        "problems": problems,
        "notes": notes,
    }
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
