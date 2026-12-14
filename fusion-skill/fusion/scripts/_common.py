"""Shared helpers for the fusion scripts. Standard library only."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
SETTINGS_FILE = "settings.md"

HARNESSES = ("claude-code", "codex", "dsh")
# The command-line tool that belongs to each harness.
HARNESS_CLI = {"claude-code": "claude", "codex": "codex", "dsh": "dsh"}
CLI_HARNESS = {v: k for k, v in HARNESS_CLI.items()}

# Keepalive: while a sidekick with a large context sits idle, ping it so its prompt cache does not expire.
DEFAULT_KEEPALIVE = {
    "enabled": True,
    "min_context_tokens": 30000,  # below this a cold start is cheap; do not bother
    "interval_seconds": 240,  # caches typically expire after 300 s without a request
    "max_pings": 10,  # per idle stretch; past this the pings cost about as much as one cold start
}

DEFAULT_SETTINGS = {
    "trigger": "manual",
    "rebriefs_before_takeover": 2,
    "handoff_limit": 6,
    "write_boundary": "workspace",
    "cross_vendor": False,
    "keepalive": dict(DEFAULT_KEEPALIVE),
    "sidekicks": {},
}

_JSON_BLOCK = re.compile(r"```json\s*\n(.*?)\n```", re.DOTALL)
_BEGIN = "<!-- BEGIN SIDEKICK INSTRUCTIONS -->"
_END = "<!-- END SIDEKICK INSTRUCTIONS -->"


def read_settings(skill_dir: Path = SKILL_DIR) -> dict | None:
    """Return the settings stored in settings.md, or None when there is none."""
    path = skill_dir / SETTINGS_FILE
    if not path.is_file():
        return None
    match = _JSON_BLOCK.search(path.read_text(encoding="utf-8"))
    if not match:
        return None
    try:
        data = json.loads(match.group(1))
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def keepalive_settings(settings: dict | None) -> dict:
    """The keepalive settings, with defaults filled in for anything settings.md leaves out."""
    merged = dict(DEFAULT_KEEPALIVE)
    stored = (settings or {}).get("keepalive")
    if isinstance(stored, dict):
        merged.update({k: v for k, v in stored.items() if k in DEFAULT_KEEPALIVE and v is not None})
    return merged


def only_harness(settings: dict | None) -> str | None:
    """The harness a copy was installed for, when it was installed for exactly one."""
    harnesses = (settings or {}).get("harnesses") or []
    return harnesses[0] if len(harnesses) == 1 else None


def sidekick_instructions(skill_dir: Path = SKILL_DIR) -> str:
    """The standing instructions block from references/sidekick-instructions.md."""
    text = (skill_dir / "references" / "sidekick-instructions.md").read_text(encoding="utf-8")
    start = text.index(_BEGIN) + len(_BEGIN)
    end = text.index(_END)
    return text[start:end].strip() + "\n"


def which(name: str) -> str | None:
    return shutil.which(name)


def run(cmd: list[str], cwd: str | os.PathLike | None = None, timeout: int = 15) -> tuple[int, str]:
    """Run a short command and return (exit code, combined output). Never raises."""
    try:
        proc = subprocess.run(
            cmd,
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=timeout,
            stdin=subprocess.DEVNULL,
        )
        return proc.returncode, (proc.stdout + proc.stderr).strip()
    except FileNotFoundError:
        return 127, "not found"
    except subprocess.TimeoutExpired:
        return 124, "timed out"
    except OSError as exc:
        return 126, str(exc)


def git_root(cwd: str | os.PathLike) -> Path | None:
    code, out = run(["git", "rev-parse", "--show-toplevel"], cwd=cwd)
    return Path(out) if code == 0 and out else None


def git_head(cwd: str | os.PathLike) -> str | None:
    code, out = run(["git", "rev-parse", "HEAD"], cwd=cwd)
    return out if code == 0 else None


def is_placeholder(value: str | None) -> bool:
    """True for empty values and template placeholders such as <model> or {{MODEL}}."""
    if value is None:
        return True
    value = value.strip()
    return not value or value.startswith(("<", "{{")) or value.lower() in {"todo", "tbd", "model"}
