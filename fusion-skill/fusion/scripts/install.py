#!/usr/bin/env python3
"""Install the fusion skill for one harness and record the user's choices.

Copies this skill folder to where the harness looks for skills, adds the
harness-private settings (trigger control), writes settings.md, and renders the
sidekick definition where the harness has one. Changes nothing outside the
target folders. Use --dry-run to see what would be written.

    python3 install.py --harness claude-code --sidekick-model <model>
    python3 install.py --harness codex --sidekick-model <model> --sidekick-effort low
    python3 install.py --harness dsh --sidekick-provider <provider> --sidekick-model <model>

The sidekick model is the user's decision. There is no default.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import (  # noqa: E402
    DEFAULT_KEEPALIVE,
    DEFAULT_SETTINGS,
    HARNESSES,
    SETTINGS_FILE,
    SKILL_DIR,
    is_placeholder,
    read_settings,
    sidekick_instructions,
)

IGNORE = shutil.ignore_patterns("evals", "__pycache__", "*.pyc", SETTINGS_FILE, ".fusion", ".DS_Store")


def skill_destination(harness: str, scope: str, project: Path, shared_agents_dir: bool) -> Path:
    home = Path.home()
    if harness == "claude-code":
        base = project / ".claude" if scope == "project" else home / ".claude"
    elif harness == "codex" or shared_agents_dir:
        if scope == "project":
            base = project / ".agents"
        else:
            base = Path(os.environ.get("DSH_AGENTS_HOME") or home / ".agents") if harness == "dsh" else home / ".agents"
    else:  # dsh, its own folder
        base = project / ".dsh" if scope == "project" else Path(os.environ.get("DSH_HOME") or home / ".dsh")
    return base / "skills" / "fusion"


def set_frontmatter_flag(skill_md: Path, key: str, value: str | None) -> None:
    """Add, replace or remove one top-level key in SKILL.md's frontmatter."""
    text = skill_md.read_text(encoding="utf-8")
    if not text.startswith("---\n"):
        raise SystemExit(f"{skill_md} has no YAML frontmatter")
    end = text.index("\n---", 4)
    lines = [line for line in text[4:end].split("\n") if not line.startswith(f"{key}:")]
    if value is not None:
        lines.append(f"{key}: {value}")
    skill_md.write_text("---\n" + "\n".join(lines) + text[end:], encoding="utf-8")


def set_openai_yaml_trigger(path: Path, implicit: bool) -> None:
    lines = path.read_text(encoding="utf-8").split("\n")
    for i, line in enumerate(lines):
        if line.strip().startswith("allow_implicit_invocation:"):
            indent = line[: len(line) - len(line.lstrip())]
            lines[i] = f"{indent}allow_implicit_invocation: {'true' if implicit else 'false'}"
    path.write_text("\n".join(lines), encoding="utf-8")


def render_settings(settings: dict) -> str:
    sidekick_lines = []
    for harness in settings["harnesses"]:
        sidekick = settings["sidekicks"].get(harness, {})
        model = sidekick.get("model")
        if sidekick.get("provider"):
            model = f"{sidekick['provider']} / {model}"
        sidekick_lines.append(
            f"- In **{harness}**: sidekick model **{model}**"
            + (f", effort **{sidekick['effort']}**" if sidekick.get("effort") else "")
            + f", started through **{sidekick.get('backend')}**. Read `adapters/{harness}.md`."
        )
    lines = [
        "# Fusion settings",
        "",
        f"Written by `scripts/install.py` on {datetime.date.today().isoformat()}. These are the user's choices.",
        "Edit this file by hand, or re-run the installer with `--force`.",
        "",
        "```json",
        json.dumps(settings, indent=2, ensure_ascii=False),
        "```",
        "",
        "In words, for the lead:",
        "",
        "- Use the entry for the harness you are running in. If it has no entry here, tell the user"
        " the sidekick model has not been chosen for this harness and work normally.",
        *sidekick_lines,
        "- Delegation is the default: hand the hands-on work to the sidekick, and run the acceptance"
        " commands yourself before you accept anything.",
        f"- Take a sub-goal back after **{settings['rebriefs_before_takeover']}** rounds of feedback;"
        f" stop and check with the user after **{settings['handoff_limit']}** handoffs.",
        f"- The sidekick writes in: **{settings['write_boundary']}**.",
        "- Sending code to another vendor's CLI: **"
        + ("allowed by the user" if settings["cross_vendor"] else "not allowed")
        + "**.",
        (
            f"- Keepalive: **on**. When the idle sidekick's context is at least"
            f" **{settings['keepalive']['min_context_tokens']}** tokens, ping it every"
            f" **{settings['keepalive']['interval_seconds']}** seconds, at most"
            f" **{settings['keepalive']['max_pings']}** times per idle stretch (SKILL.md section 6)."
            if settings["keepalive"]["enabled"]
            else "- Keepalive: **off**. Do not ping an idle sidekick."
        ),
        "",
    ]
    return "\n".join(lines)


def render_claude_agent(model: str, effort: str | None, worktree: bool) -> str:
    template = (SKILL_DIR / "assets" / "claude-code" / "fusion-sidekick.md").read_text(encoding="utf-8")
    optional = ""
    if effort:
        optional += f"effort: {effort}\n"
    if worktree:
        optional += "isolation: worktree\n"
    return (
        template.replace("{{MODEL}}", model)
        .replace("{{OPTIONAL_LINES}}", optional)
        .replace("{{INSTRUCTIONS}}", sidekick_instructions().rstrip())
    )


def render_codex_agent(model: str, effort: str | None) -> str:
    template = (SKILL_DIR / "assets" / "codex" / "fusion-sidekick.toml").read_text(encoding="utf-8")
    instructions = sidekick_instructions().replace("\\", "\\\\").replace('"""', '\\"\\"\\"')
    effort_line = f'model_reasoning_effort = "{effort}"\n' if effort else ""
    return (
        template.replace("{{MODEL}}", model.replace('"', '\\"'))
        .replace("{{EFFORT_LINE}}", effort_line)
        .replace("{{INSTRUCTIONS}}", instructions)
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--harness", required=True, choices=HARNESSES)
    parser.add_argument("--scope", choices=("project", "user"), default="project",
                        help="install into the project (default) or the user's home folder")
    parser.add_argument("--project", default=".", help="project directory for --scope project (default: current directory)")
    parser.add_argument("--sidekick-model", required=True, help="the cheaper model the sidekick runs on (the user's choice)")
    parser.add_argument("--sidekick-provider", help="provider name for the sidekick model (needed for dsh)")
    parser.add_argument("--sidekick-effort", help="reasoning effort for the sidekick, if the harness supports it")
    parser.add_argument("--trigger", choices=("manual", "auto"), default="manual",
                        help="manual: only when the user names the skill (default). auto: the model may load it itself")
    parser.add_argument("--write-boundary", choices=("workspace", "worktree"), default="workspace")
    parser.add_argument("--rebriefs", type=int, default=DEFAULT_SETTINGS["rebriefs_before_takeover"],
                        help="rounds of feedback on one sub-goal before the lead takes it back (default 2)")
    parser.add_argument("--handoff-limit", type=int, default=DEFAULT_SETTINGS["handoff_limit"],
                        help="handoffs after which the lead checks with the user (default 6)")
    parser.add_argument("--cross-vendor", action="store_true",
                        help="record that the user allows sending code to another vendor's CLI as the sidekick")
    parser.add_argument("--no-keepalive", action="store_true",
                        help="do not ping an idle sidekick to keep its prompt cache warm")
    parser.add_argument("--keepalive-min-tokens", type=int, default=DEFAULT_KEEPALIVE["min_context_tokens"],
                        help="sidekick context size, in tokens, from which keepalive applies (default 30000)")
    parser.add_argument("--keepalive-interval", type=int, default=DEFAULT_KEEPALIVE["interval_seconds"],
                        help="seconds between keepalive pings; keep it under the cache lifetime (default 240)")
    parser.add_argument("--keepalive-max-pings", type=int, default=DEFAULT_KEEPALIVE["max_pings"],
                        help="pings per idle stretch before letting the cache go (default 10)")
    parser.add_argument("--codex-native-agent", action="store_true",
                        help="codex only: also write .codex/agents/fusion-sidekick.toml (see adapters/codex.md first)")
    parser.add_argument("--shared-agents-dir", action="store_true",
                        help="dsh only: install into .agents/skills (shared with Codex) instead of .dsh/skills")
    parser.add_argument("--force", action="store_true", help="replace an existing install, keeping other harnesses' sidekick settings")
    parser.add_argument("--dry-run", action="store_true", help="print what would be written and change nothing")
    args = parser.parse_args()

    if is_placeholder(args.sidekick_model):
        parser.error("--sidekick-model must be a real model name; this is the user's choice and has no default")
    if args.harness == "dsh" and is_placeholder(args.sidekick_provider):
        parser.error("--sidekick-provider is required for dsh (provider and model are given together)")
    if args.rebriefs < 0 or args.handoff_limit < 1:
        parser.error("--rebriefs must be 0 or more and --handoff-limit 1 or more")
    if args.keepalive_min_tokens < 0 or args.keepalive_interval < 1 or args.keepalive_max_pings < 1:
        parser.error("--keepalive-min-tokens must be 0 or more, --keepalive-interval and --keepalive-max-pings 1 or more")

    project = Path(args.project).resolve()
    if args.scope == "project" and not project.is_dir():
        parser.error(f"project directory not found: {project}")

    dest = skill_destination(args.harness, args.scope, project, args.shared_agents_dir)
    if dest.resolve() == SKILL_DIR:
        parser.error("the destination is this very folder; run the installer from the source copy")
    existing = read_settings(dest) if dest.exists() else None
    if dest.exists() and not args.force:
        print(f"error: {dest} already exists. Re-run with --force to replace it.", file=sys.stderr)
        return 1

    settings = dict(DEFAULT_SETTINGS)
    settings["sidekicks"] = dict((existing or {}).get("sidekicks") or {})
    settings.update(
        trigger=args.trigger,
        rebriefs_before_takeover=args.rebriefs,
        handoff_limit=args.handoff_limit,
        write_boundary=args.write_boundary,
        cross_vendor=bool(args.cross_vendor),
        keepalive={
            "enabled": not args.no_keepalive,
            "min_context_tokens": args.keepalive_min_tokens,
            "interval_seconds": args.keepalive_interval,
            "max_pings": args.keepalive_max_pings,
        },
    )
    backend = {"claude-code": "native", "codex": "native" if args.codex_native_agent else "exec", "dsh": "native"}[args.harness]
    entry = {"backend": backend, "model": args.sidekick_model, "effort": args.sidekick_effort}
    if args.sidekick_provider:
        entry["provider"] = args.sidekick_provider
    settings["sidekicks"][args.harness] = entry
    ordered = {"harnesses": sorted(settings["sidekicks"]), **settings}

    extra_files: dict[Path, str] = {}
    agents_base = (project if args.scope == "project" else Path.home())
    if args.harness == "claude-code":
        extra_files[agents_base / ".claude" / "agents" / "fusion-sidekick.md"] = render_claude_agent(
            args.sidekick_model, args.sidekick_effort, args.write_boundary == "worktree"
        )
    elif args.harness == "codex" and args.codex_native_agent:
        extra_files[agents_base / ".codex" / "agents" / "fusion-sidekick.toml"] = render_codex_agent(
            args.sidekick_model, args.sidekick_effort
        )

    blocked = [str(p) for p in extra_files if p.exists() and not args.force]
    if blocked:
        print("error: already exists (use --force): " + ", ".join(blocked), file=sys.stderr)
        return 1

    next_steps = {
        "claude-code": [
            "Start a new Claude Code session in the project so the skill and the sub-agent are picked up.",
            "Invoke with /fusion <task>.",
        ],
        "codex": [
            "Invoke with $fusion <task> (or pick it from /skills).",
            "The sidekick runs through scripts/dispatch.py with codex exec; sign in to the codex CLI first.",
        ],
        "dsh": [
            "In DeepSeek Harness open Plugins > Subagent, turn on Model selection, and select the route "
            f"{args.sidekick_provider} / {args.sidekick_model}.",
            "Start a new session (the setting only applies to new sessions), then invoke with /fusion <task>.",
            "This adapter has not been run on a real install; see adapters/dsh.md.",
        ],
    }[args.harness]

    summary = {
        "dry_run": args.dry_run,
        "skill": str(dest),
        "settings": ordered,
        "also_written": [str(p) for p in extra_files],
        "next_steps": next_steps,
    }

    if not args.dry_run:
        if dest.exists():
            shutil.rmtree(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(SKILL_DIR, dest, ignore=IGNORE)
        manual = args.trigger == "manual"
        # .agents/skills can be shared by Codex and DSH: keep DSH's flag when it is also set up there.
        if args.harness in ("claude-code", "dsh") or "dsh" in ordered["sidekicks"]:
            set_frontmatter_flag(dest / "SKILL.md", "disable-model-invocation", "true" if manual else None)
        set_openai_yaml_trigger(dest / "agents" / "openai.yaml", implicit=not manual)
        (dest / SETTINGS_FILE).write_text(render_settings(ordered), encoding="utf-8")
        for path, content in extra_files.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")

    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
