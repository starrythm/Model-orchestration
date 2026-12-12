# Adapter: Codex

Codex has native sub-agents, but at the time of writing there is an open report
that spawned sub-agents inherit the parent's model and reasoning effort instead
of the ones in their definition. Until that is confirmed fixed, the reliable
way to get a cheaper sidekick is a separate `codex exec` session, which takes
its model on the command line. This adapter therefore has two paths. Path B is
the default.

## 1. Install

- Skill: `<repo>/.agents/skills/fusion/` or `~/.agents/skills/fusion/`. Codex
  scans `.agents/skills` from the working directory up to the repository root.
  DeepSeek Harness reads the same folder, so one copy can serve both.
- `python3 scripts/install.py --harness codex --sidekick-model <model>`.
- The user invokes it with `$fusion <task>`, or picks it from `/skills`.
- `agents/openai.yaml` in the skill folder carries Codex-only metadata. The
  installer sets `policy.allow_implicit_invocation: false` there when the
  trigger is manual.

## 2. Define the sidekick

**Path B (default): a `codex exec` session.** Nothing to define. The model and
effort are passed per run by `scripts/dispatch.py`, and the standing
instructions are prepended to the first brief.

**Path A (optional): a native custom agent.** `assets/codex/fusion-sidekick.toml`
is the template; it installs to `<repo>/.codex/agents/` or `~/.codex/agents/`:

```toml
name = "fusion_sidekick"
description = "Fusion sidekick: explores, implements and runs tests from the lead's brief, then reports back."
model = "<the user's choice>"
model_reasoning_effort = "<optional>"
developer_instructions = """
...the block from references/sidekick-instructions.md...
"""
```

A custom agent cannot change the sandbox mode, approval policy or model
provider of its parent. `agents.default_subagent_model` in Codex's config is
another place a sub-agent model can be set.

## 3. Start

**Path B.** Write the brief to a file, then:

```bash
python3 <skill-dir>/scripts/dispatch.py start \
  --lead codex --backend codex [--model <model>] [--effort <effort>] \
  --mode implement --brief /path/to/brief.md
```

`--model` and `--effort` default to what `settings.md` records for Codex.

This runs, in the repository:

```bash
codex exec --json -m <model> -s workspace-write -C <repo> -o <report-file> -
```

with the standing instructions and the brief on standard input. `--mode
explore` uses `-s read-only` instead, which Codex enforces with its sandbox.
The script prints the sidekick's report and records the session's thread ID in
`.fusion/state.json`. The command blocks until the sidekick finishes, so allow
a long timeout for the shell call.

**Path A.** Ask Codex to spawn the `fusion_sidekick` agent with the brief.
Codex spawns sub-agents when asked directly or when skill instructions ask for
delegation.

## 4. Continue

**Path B.**

```bash
python3 <skill-dir>/scripts/dispatch.py continue --message /path/to/feedback.md
```

which runs `codex exec -s <sandbox> -C <repo> resume <thread-id> --json -o
<report-file> -`. The resumed session keeps its conversation.

**Path A.** Send the feedback to the same agent thread rather than spawning a
new one. If you cannot address the existing thread, spawn again with a
self-contained feedback brief.

## 5. Verify the model

- **Path B:** the model is on the command line, and `dispatch.py` records it
  with each handoff in `.fusion/handoffs.jsonl`. `dispatch.py status` shows it.
- **Path A:** do not assume. On the first handoff, check which model the
  sub-agent ran on (the session's own view of its agents, or its rollout
  file). If it shows the lead's model, switch to Path B and tell the user.

## 6. Knobs

- **Trigger.** `policy.allow_implicit_invocation` in `agents/openai.yaml`:
  `false` means the skill loads only when the user names it.
- **Reasoning effort.** `--effort` is passed as the `model_reasoning_effort`
  config override. Codex's help marks the generic `-c` override flag as
  deprecated in favor of `config.toml`; if it stops working, set the effort in
  a Codex profile instead and leave `--effort` off.
- **Write boundary.** `-s read-only` for explore, `-s workspace-write` for
  implement. `dispatch.py --worktree` is not provided; if the user wants the
  sidekick isolated, create a git worktree and pass it with `--cwd`.
- **Sign-in.** `codex exec` uses the saved CLI login or `CODEX_API_KEY`.
  `scripts/preflight.py --check-login` runs `codex login status`.

## Verification status

- Skill locations, `agents/openai.yaml`, custom agent TOML fields: from
  OpenAI's Codex documentation, read December 2026.
- The model-inheritance problem: an OpenAI community thread opened July 2026,
  with a support reply in October 2026 pointing to separate `codex exec` runs.
  No fix was confirmed there. Whether it still applies to your version is not
  verified.
- `codex exec` and `codex exec resume` flags: read from `--help` of
  `codex-cli 0.177.3`. The `thread.started` event and its `thread_id` field are
  from the documentation.
- Not run end to end: no Codex sign-in was available where this was written.
  `dispatch.py --dry-run` output was checked against the help text only.
