#!/usr/bin/env python3
"""Install the fusion skill that matches the harness you use, and record your choices.

Fusion ships one skill per harness (skills/claude-code, skills/codex, skills/dsh), because starting a
sidekick, continuing it and keeping its cache warm work differently in each. This script works out which
harness it is being run for, copies that copy to where the harness looks for skills, writes settings.md,
and renders the sidekick definition where the harness has one. It changes nothing outside those folders.

    python3 install.py --sidekick-model <model>                       # harness detected
    python3 install.py --harness claude-code --sidekick-model <model>
    python3 install.py --harness codex --sidekick-model <model> --sidekick-effort low
    python3 install.py --harness dsh --sidekick-provider <provider> --sidekick-model <model>

If the harness cannot be told apart with confidence, the script stops and asks for --harness instead of
guessing. An agent running this for a user should then ask the user which harness they are in.

The sidekick model is the user's decision. There is no default.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src" / "core" / "scripts"))
from _common import (  # noqa: E402
    DEFAULT_SETTINGS,
    HARNESS_KEEPALIVE,
    HARNESSES,
    SETTINGS_FILE,
    is_placeholder,
    which,
)

SKILLS = ROOT / "skills"
IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc", SETTINGS_FILE, ".fusion", ".DS_Store")
NAMES = {"claude-code": "Claude Code", "codex": "Codex", "dsh": "DeepSeek Harness"}
# Claude Code sub-agents: Anthropic's cache lasts 5 minutes unless the definition asks for 1 hour.
CLAUDE_TTL_KEEPALIVE = {"1h": (3000, 2), "5m": (240, 10)}


def detect_harness(project: Path) -> tuple[str | None, list[str]]:
    """Work out the harness from the environment and the project. Returns (harness or None, evidence)."""
    strong: dict[str, str] = {}
    weak: dict[str, str] = {}
    if os.environ.get("CLAUDECODE") == "1":
        strong["claude-code"] = "CLAUDECODE=1 is set, which Claude Code does for the commands it runs"
    # Codex and DeepSeek Harness document no environment variable for this, and unrelated tools set
    # CODEX_* and DSH_* names, so the environment is not consulted for them.
    for harness, marker in (("claude-code", ".claude"), ("codex", ".codex"), ("dsh", ".dsh")):
        if (project / marker).is_dir():
            weak.setdefault(harness, f"the project has a {marker}/ folder")
    evidence = [f"{h}: {why}" for h, why in {**weak, **strong}.items()]
    if len(strong) == 1:
        return next(iter(strong)), evidence
    if not strong and len(weak) == 1:
        return next(iter(weak)), evidence
    return None, evidence


def skill_destination(harness: str, scope: str, project: Path) -> Path:
    home = Path.home()
    if harness == "claude-code":
        base = project / ".claude" if scope == "project" else home / ".claude"
    elif harness == "codex":
        base = project / ".agents" if scope == "project" else home / ".agents"
    else:  # dsh reads .dsh/skills before .agents/skills, so its copy wins over a Codex copy in the same project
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
    skill_md.write_text("---\n" + "\n".join(lines) + text[end:], encoding="utf-8", newline="\n")


def set_openai_yaml_trigger(path: Path, implicit: bool) -> None:
    lines = path.read_text(encoding="utf-8").split("\n")
    for i, line in enumerate(lines):
        if line.strip().startswith("allow_implicit_invocation:"):
            indent = line[: len(line) - len(line.lstrip())]
            lines[i] = f"{indent}allow_implicit_invocation: {'true' if implicit else 'false'}"
    path.write_text("\n".join(lines), encoding="utf-8", newline="\n")


def standing_instructions(skill: Path) -> str:
    text = (skill / "references" / "sidekick-instructions.md").read_text(encoding="utf-8")
    begin, end = "<!-- BEGIN SIDEKICK INSTRUCTIONS -->", "<!-- END SIDEKICK INSTRUCTIONS -->"
    return text[text.index(begin) + len(begin):text.index(end)].strip() + "\n"


def render_claude_agent(skill: Path, model: str, effort: str | None, worktree: bool, cache_ttl: str) -> str:
    template = (skill / "assets" / "fusion-sidekick.md").read_text(encoding="utf-8")
    optional = ""
    if effort:
        optional += f"effort: {effort}\n"
    if worktree:
        optional += "isolation: worktree\n"
    if cache_ttl == "1h":  # 5m is Claude Code's default for sub-agents, so it needs no line
        optional += "experimental:\n  cacheTtl: 1h\n"
    return (template.replace("{{MODEL}}", model).replace("{{OPTIONAL_LINES}}", optional)
            .replace("{{INSTRUCTIONS}}", standing_instructions(skill).rstrip()))


def render_codex_agent(skill: Path, model: str, effort: str | None) -> str:
    template = (skill / "assets" / "fusion-sidekick.toml").read_text(encoding="utf-8")
    instructions = standing_instructions(skill).replace("\\", "\\\\").replace('"""', '\\"\\"\\"')
    effort_line = f'model_reasoning_effort = "{effort}"\n' if effort else ""
    return (template.replace("{{MODEL}}", model.replace('"', '\\"')).replace("{{EFFORT_LINE}}", effort_line)
            .replace("{{INSTRUCTIONS}}", instructions))


def keepalive_for(args: argparse.Namespace, harness: str) -> tuple[dict, str]:
    """This harness's keepalive numbers for this install, and one line on where they come from."""
    ka = dict(HARNESS_KEEPALIVE[harness])
    why = ""
    if harness == "claude-code":
        ka["interval_seconds"], ka["max_pings"] = CLAUDE_TTL_KEEPALIVE[args.sidekick_cache_ttl]
        why = (f"The sidekick's cache lifetime is {args.sidekick_cache_ttl} "
               + ("(experimental.cacheTtl in its definition)." if args.sidekick_cache_ttl == "1h"
                  else "(Claude Code's default for sub-agents)."))
    elif harness == "codex":
        version = re.search(r"gpt-(\d+)(?:\.(\d+))?", args.sidekick_model.lower())
        if version and (int(version.group(1)), int(version.group(2) or 0)) < (5, 6):
            ka["interval_seconds"], ka["max_pings"] = 240, 10
            why = ("The sidekick model is older than GPT-5.6, where OpenAI's cache typically lasts 5 to 10 "
                   "minutes of inactivity.")
        else:
            why = ("OpenAI documents a 30-minute cache for GPT-5.6 and later; a measured Codex thread was "
                   "still cached after 15 idle minutes and not after 30, so the interval stays under 15.")
    else:
        provider = (args.sidekick_provider or "").lower()
        if args.keepalive_interval is not None:
            ka["enabled"] = True
            why = f"Turned on by the user for provider {provider}; the harness documents no cache lifetime of its own."
        elif "deepseek" in provider:
            why = "DeepSeek's context cache is kept for hours to days without any request, so there is nothing to keep alive."
        else:
            why = (f"Off: it is not documented whether DeepSeek Harness requests caching from provider {provider}. "
                   "Re-run with --keepalive-interval to turn it on.")
    if args.no_keepalive:
        ka["enabled"] = False
    for key, value in (("min_context_tokens", args.keepalive_min_tokens), ("interval_seconds", args.keepalive_interval),
                       ("max_pings", args.keepalive_max_pings)):
        if value is not None:
            ka[key] = value
    return ka, why


def render_settings(settings: dict, keepalive_why: str) -> str:
    harness, sidekick, ka = settings["harness"], settings["sidekick"], settings["keepalive"]
    model = f"{sidekick['provider']} / {sidekick['model']}" if sidekick.get("provider") else sidekick["model"]
    sender = {"claude-code": "you send the pings with SendMessage, while your turn is running",
              "codex": "scripts/dispatch.py sends the pings from a background process",
              "dsh": "you send the pings with send_message, while your turn is running"}[harness]
    keepalive_line = (
        f"- Keepalive: **on**. When the idle sidekick's context is at least **{ka['min_context_tokens']}** tokens, "
        f"it is pinged every **{ka['interval_seconds']}** seconds, at most **{ka['max_pings']}** times per idle "
        f"stretch; {sender}. {keepalive_why} See SKILL.md section 7."
        if ka["enabled"] else f"- Keepalive: **off**. Do not ping an idle sidekick. {keepalive_why}"
    )
    lines = [
        "# Fusion settings",
        "",
        f"Written by `install.py` on {datetime.date.today().isoformat()} for **{NAMES[harness]}**. These are the",
        "user's choices. Edit this file by hand, or re-run the installer with `--force`.",
        "",
        "```json",
        json.dumps(settings, indent=2, ensure_ascii=False),
        "```",
        "",
        "In words, for the lead:",
        "",
        f"- This copy of the skill is for **{NAMES[harness]}**. In any other harness, stop and tell the user.",
        f"- Sidekick model **{model}**" + (f", effort **{sidekick['effort']}**" if sidekick.get("effort") else "")
        + f", started through **{sidekick['backend']}**"
        + (f", cache lifetime **{sidekick['cache_ttl']}**" if sidekick.get("cache_ttl") else "") + ".",
        "- Delegation is the default: hand the hands-on work to the sidekick, and run the acceptance"
        " commands yourself before you accept anything.",
        f"- Take a sub-goal back after **{settings['rebriefs_before_takeover']}** rounds of feedback;"
        f" stop and check with the user after **{settings['handoff_limit']}** handoffs.",
        f"- The sidekick writes in: **{settings['write_boundary']}**.",
        "- Sending code to another vendor's CLI: **"
        + ("allowed by the user" if settings["cross_vendor"] else "not allowed") + "**.",
        keepalive_line,
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--harness", choices=HARNESSES,
                        help="the harness to install for (default: detected; the script stops when it cannot tell)")
    parser.add_argument("--scope", choices=("project", "user"), default="project",
                        help="install into the project (default) or the user's home folder")
    parser.add_argument("--project", default=".", help="project directory for --scope project (default: current directory)")
    parser.add_argument("--sidekick-model", help="the cheaper model the sidekick runs on (the user's choice; required)")
    parser.add_argument("--sidekick-provider", help="dsh only: provider name for the sidekick model")
    parser.add_argument("--sidekick-effort", help="reasoning effort for the sidekick, if the harness supports it")
    parser.add_argument("--sidekick-cache-ttl", choices=("1h", "5m"), default="1h",
                        help="claude-code only: prompt cache lifetime written into the sidekick definition (default 1h)")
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
    parser.add_argument("--keepalive-min-tokens", type=int,
                        help="sidekick context size, in tokens, from which keepalive applies (default 30000)")
    parser.add_argument("--keepalive-interval", type=int,
                        help="seconds between keepalive pings (default depends on the harness and the sidekick's cache)")
    parser.add_argument("--keepalive-max-pings", type=int,
                        help="pings per idle stretch before letting the cache go (default depends on the harness)")
    parser.add_argument("--codex-native-agent", action="store_true",
                        help="codex only: also write .codex/agents/fusion-sidekick.toml (read SKILL.md section 6 first)")
    parser.add_argument("--force", action="store_true", help="replace an existing install")
    parser.add_argument("--dry-run", action="store_true", help="print what would be written and change nothing")
    parser.add_argument("--detect", action="store_true", help="only report which harness was detected, then exit")
    args = parser.parse_args()

    project = Path(args.project).resolve()
    if args.scope == "project" and not project.is_dir():
        parser.error(f"project directory not found: {project}")

    harness, evidence = (args.harness, ["given with --harness"]) if args.harness else detect_harness(project)
    if args.detect:
        print(json.dumps({"harness": harness, "evidence": evidence}, indent=2, ensure_ascii=False))
        return 0 if harness else 1
    if harness is None:
        found = "; ".join(evidence) if evidence else "no sign of any of them"
        print("error: cannot tell which harness to install for (" + found + ").\n"
              "Pass --harness claude-code, --harness codex or --harness dsh.\n"
              "If you are an agent running this for a user, ask the user which harness they are using; do not guess.",
              file=sys.stderr)
        return 2

    if is_placeholder(args.sidekick_model):
        parser.error("--sidekick-model must be a real model name; this is the user's choice and has no default")
    if harness == "dsh" and is_placeholder(args.sidekick_provider):
        parser.error("--sidekick-provider is required for dsh (provider and model are given together)")
    if args.rebriefs < 0 or args.handoff_limit < 1:
        parser.error("--rebriefs must be 0 or more and --handoff-limit 1 or more")
    if ((args.keepalive_min_tokens is not None and args.keepalive_min_tokens < 0)
            or (args.keepalive_interval is not None and args.keepalive_interval < 1)
            or (args.keepalive_max_pings is not None and args.keepalive_max_pings < 1)):
        parser.error("--keepalive-min-tokens must be 0 or more, --keepalive-interval and --keepalive-max-pings 1 or more")

    source = SKILLS / harness / "fusion"
    if not (source / "SKILL.md").is_file():
        print(f"error: {source} is missing. Run python3 build.py first.", file=sys.stderr)
        return 1
    dest = skill_destination(harness, args.scope, project)
    if dest.exists() and not args.force:
        print(f"error: {dest} already exists. Re-run with --force to replace it.", file=sys.stderr)
        return 1

    keepalive, keepalive_why = keepalive_for(args, harness)
    sidekick = {"backend": {"claude-code": "native", "codex": "native" if args.codex_native_agent else "exec",
                            "dsh": "native"}[harness],
                "model": args.sidekick_model, "effort": args.sidekick_effort}
    if harness == "dsh":
        sidekick["provider"] = args.sidekick_provider
    if harness == "claude-code":
        sidekick["cache_ttl"] = args.sidekick_cache_ttl
    settings = {"harness": harness, **DEFAULT_SETTINGS, "trigger": args.trigger,
                "rebriefs_before_takeover": args.rebriefs, "handoff_limit": args.handoff_limit,
                "write_boundary": args.write_boundary, "cross_vendor": bool(args.cross_vendor),
                "keepalive": keepalive, "sidekick": sidekick}

    extra_files: dict[Path, str] = {}
    agents_base = project if args.scope == "project" else Path.home()
    if harness == "claude-code":
        extra_files[agents_base / ".claude" / "agents" / "fusion-sidekick.md"] = render_claude_agent(
            source, args.sidekick_model, args.sidekick_effort, args.write_boundary == "worktree", args.sidekick_cache_ttl)
    elif harness == "codex" and args.codex_native_agent:
        extra_files[agents_base / ".codex" / "agents" / "fusion-sidekick.toml"] = render_codex_agent(
            source, args.sidekick_model, args.sidekick_effort)
    blocked = [str(p) for p in extra_files if p.exists() and not args.force]
    if blocked:
        print("error: already exists (use --force): " + ", ".join(blocked), file=sys.stderr)
        return 1

    notes = []
    if harness == "codex" and not (project / ".dsh" / "skills" / "fusion").exists():
        notes.append("DeepSeek Harness also reads .agents/skills. If you use it in this project too, install its own "
                     "copy (--harness dsh): it goes to .dsh/skills, which DeepSeek Harness reads first.")
    if harness == "codex" and not which("codex"):
        notes.append("the codex CLI is not on PATH; the sidekick is started with codex exec.")
    next_steps = {
        "claude-code": [
            "Start a new Claude Code session in the project so the skill and the sub-agent are picked up.",
            "Invoke with /fusion <task>.",
        ],
        "codex": [
            "Invoke with $fusion <task> (or pick it from /skills).",
            "The sidekick runs through scripts/dispatch.py with codex exec: sign in to the codex CLI, and let the "
            "lead's session reach the network (Codex's sandbox turns it off by default).",
        ],
        "dsh": [
            "Turn on model selection for sub-agents in DeepSeek Harness and allow the route "
            f"{args.sidekick_provider} / {args.sidekick_model}, then start a new session.",
            "Ask the agent to use the fusion skill for a task.",
            "This copy has not been run on a real install; see references/verification.md.",
        ],
    }[harness]

    summary = {"dry_run": args.dry_run, "harness": harness, "harness_evidence": evidence, "skill": str(dest),
               "settings": settings, "keepalive_reason": keepalive_why,
               "also_written": [str(p) for p in extra_files], "notes": notes, "next_steps": next_steps}

    if not args.dry_run:
        if dest.exists():
            shutil.rmtree(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(source, dest, ignore=IGNORE)
        manual = args.trigger == "manual"
        if harness in ("claude-code", "dsh"):
            set_frontmatter_flag(dest / "SKILL.md", "disable-model-invocation", "true" if manual else None)
        if harness == "codex":
            set_openai_yaml_trigger(dest / "agents" / "openai.yaml", implicit=not manual)
        (dest / SETTINGS_FILE).write_text(render_settings(settings, keepalive_why), encoding="utf-8", newline="\n")
        for path, content in extra_files.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8", newline="\n")

    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
