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
# How long a cache lives is the model provider's business, so the numbers differ by harness. These are the
# values each harness's skill is built with (src/harness/<id>/harness.json); settings.md overrides them.
HARNESS_KEEPALIVE = {
    # Sub-agents get Anthropic's 5-minute cache by default; the installed sidekick definition asks for 1 hour.
    "claude-code": {"enabled": True, "min_context_tokens": 30000, "interval_seconds": 3000, "max_pings": 2},
    # OpenAI documents 30 minutes for GPT-5.6 and later, but a Codex thread measured here was
    # still cached after 15 idle minutes and not after 30, so ping inside the measured 15.
    "codex": {"enabled": True, "min_context_tokens": 30000, "interval_seconds": 840, "max_pings": 5},
    # DeepSeek's disk cache lasts hours to days by itself: nothing to keep alive.
    "dsh": {"enabled": False, "min_context_tokens": 30000, "interval_seconds": 240, "max_pings": 10},
}
KEEPALIVE_KEYS = ("enabled", "min_context_tokens", "interval_seconds", "max_pings")

DEFAULT_SETTINGS = {
    "trigger": "manual",
    "rebriefs_before_takeover": 2,
    "handoff_limit": 6,
    "write_boundary": "workspace",
    "cross_vendor": False,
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


def skill_harness(skill_dir: Path = SKILL_DIR) -> str | None:
    """The harness this copy of the skill was built for (harness.json next to SKILL.md)."""
    try:
        value = json.loads((skill_dir / "harness.json").read_text(encoding="utf-8")).get("id")
    except (OSError, ValueError):
        return None
    return value if value in HARNESSES else None


def lead_harness(settings: dict | None, skill_dir: Path = SKILL_DIR) -> str | None:
    """The harness the lead runs in: what the installer recorded, else what this copy was built for."""
    value = (settings or {}).get("harness")
    return value if value in HARNESSES else skill_harness(skill_dir)


def sidekick_settings(settings: dict | None, harness: str | None) -> dict:
    """The sidekick the user chose at install time, when it was chosen for this harness."""
    if settings and harness and settings.get("harness") == harness and isinstance(settings.get("sidekick"), dict):
        return settings["sidekick"]
    return {}


def keepalive_settings(settings: dict | None, harness: str | None) -> dict:
    """Keepalive numbers for a sidekick whose model is served the way this harness's models are.

    settings.md applies only when it was written for that same harness: a Codex sidekick started from a
    Claude Code lead keeps Codex's numbers, because the cache belongs to the sidekick's provider.
    """
    merged = dict(HARNESS_KEEPALIVE.get(harness or "", HARNESS_KEEPALIVE["codex"]))
    stored = (settings or {}).get("keepalive")
    if isinstance(stored, dict) and (settings or {}).get("harness") == harness:
        merged.update({k: v for k, v in stored.items() if k in KEEPALIVE_KEYS and v is not None})
    return merged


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
