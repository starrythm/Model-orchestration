# Adapter: Claude Code

The sidekick is a native sub-agent with its own model. This is the best-fitting
harness for fusion: a sub-agent has a separate context and a separate prompt
cache, can be pinned to a model, and can be continued.

## 1. Install

- Skill: `<project>/.claude/skills/fusion/` or `~/.claude/skills/fusion/`.
- Sidekick definition: `<project>/.claude/agents/fusion-sidekick.md` or
  `~/.claude/agents/fusion-sidekick.md`.
- `python3 scripts/install.py --harness claude-code --sidekick-model <model>`
  does both. The user invokes the skill with `/fusion <task>`.

## 2. Define the sidekick

`assets/claude-code/fusion-sidekick.md` is the template. Its frontmatter:

```yaml
name: fusion-sidekick
description: Fusion sidekick. Explores, implements and runs tests from a brief written by the lead, then reports back. Use only when the fusion skill asks for it.
model: <the user's choice: an alias such as sonnet or haiku, or a full model ID>
tools: Read, Edit, Write, Bash, Grep, Glob
```

- `model` is the whole point. It must be cheaper than the lead's model.
- `tools` leaves out `Agent` on purpose, so the sidekick cannot start
  sub-agents of its own.
- Optional: `effort` (reasoning effort for the sidekick) and
  `isolation: worktree` (the sidekick works in its own git worktree; the lead
  then reviews that worktree's diff instead of the main tree's).

The body of the file is the block from `references/sidekick-instructions.md`.

## 3. Start

Call the Agent tool with the sub-agent type `fusion-sidekick` and the brief as
the prompt. Do not pass a per-call model: a per-call model overrides the
definition, and the definition is where the user's choice lives.

A sub-agent starts with a fresh context. It sees the brief and the project's
`CLAUDE.md`, nothing of your conversation. Only its final message comes back.

In an interactive session the result of a background sub-agent arrives as a
completion notice in a later turn. Do not poll or sleep for it; end the turn,
or do lead-only thinking that does not touch the workspace.

## 4. Continue

Send feedback to the same sub-agent with the `SendMessage` tool, addressed to
the agent ID or name returned when it started. A resumed sub-agent keeps its
full history. Calling the Agent tool again would start a new instance with an
empty context, which is the thing to avoid.

If `SendMessage` is not in your tool list, start a new sidekick and make the
feedback self-contained: include the original brief's goal, constraints and
definition of done.

## 5. Verify the model

The order Claude Code uses to pick a sub-agent's model: a per-call `model`,
then the definition's `model`, then the `CLAUDE_CODE_SUBAGENT_MODEL`
environment variable, then the main model. If the definition is not found, or
that variable is set, the sidekick may not be on the model the user chose.

Ways to check, cheapest first:

- `python3 scripts/preflight.py --harness claude-code` reports whether the
  definition is installed, which model it pins, and whether
  `CLAUDE_CODE_SUBAGENT_MODEL` is set.
- Sub-agent transcripts are stored under
  `~/.claude/projects/<project>/<session>/subagents/agent-<id>.jsonl`; the
  assistant entries carry the model name.
- In headless runs, `claude -p --output-format json` returns a per-model usage
  breakdown; the sidekick's model should appear in it.

Say in the final report which of these you checked, or that you did not.

## 6. Knobs

- **Trigger.** Manual only: `disable-model-invocation: true` in the skill's
  frontmatter (the installer adds it for `--trigger manual`). The user then
  types `/fusion`. Without it Claude may also load the skill on its own when a
  request matches the description.
- **Do not set `model` on the skill itself.** That field changes the model for
  the turn that runs the skill, and switching the lead's model mid-session
  throws away its prompt cache.
- **Enforcement.** By default delegation is guidance, not a hard rule. A
  stricter mode is possible in principle by denying the lead its edit tools
  through the skill's `disallowed-tools` field. That is untested here and it
  also blocks legitimate takeovers, so it is left off.
- **Write boundary.** `isolation: worktree` in the sidekick definition, as
  above.

## 7. Keep the cache warm

The sidekick is a native sub-agent, so you send the pings yourself and they
only go out while your turn is running (`SKILL.md` section 6).

- **Context size.** Sub-agent transcripts are under
  `~/.claude/projects/<project>/<session>/subagents/agent-<id>.jsonl`. The
  last assistant entry's usage is the final request: input tokens plus cache
  read plus cache creation tokens is the context size. A token total shown
  with the sub-agent's completion sums every request of the run, so it
  overstates the context. Where you have neither, use the rule of thumb in
  section 6.
- **While an acceptance command runs.** Start the command with the Bash
  tool's background option. Then repeat: wait for it for up to the keepalive
  interval; if it is still running, send `KEEPALIVE` to the sidekick with
  `SendMessage`. Its `ok` reply needs no answer. Stop at the ping limit.
- **While waiting for the user.** Your turn has ended and nothing can ping.
  The next feedback pays for a cold start.

When the sidekick runs through `scripts/dispatch.py --backend claude` instead,
the script's background loop does this for you, including between turns.

## Using `claude -p` as a sidekick from another harness

See `cross-cli.md`. The short form: `scripts/dispatch.py start --backend claude
--model <model> --brief brief.md`, which runs `claude -p` with JSON output,
keeps the session ID, and continues it with `--resume`.

## Verification status

- Skill and sub-agent locations, frontmatter fields, model resolution order,
  `SendMessage` continuation, transcript location: from Anthropic's Claude Code
  documentation, read December 2026.
- CLI flags used by `dispatch.py` (`-p`, `--model`, `--output-format`,
  `--resume`, `--permission-mode`, `--allowedTools`, `--disallowedTools`,
  `--append-system-prompt`, `--effort`): present in `claude --help` for version
  2.1.346.
- One real handoff was run in December 2026 inside a Claude Code session: the
  lead wrote a brief from the template, a sub-agent on a cheaper model tier
  implemented it, and the lead accepted after reviewing the diff and re-running
  the tests. That run used a general-purpose sub-agent with a per-call model,
  not the installed `fusion-sidekick` definition.
- Not run: the installed `fusion-sidekick` definition, continuing a sidekick
  with `SendMessage`, `/fusion` invocation with `disable-model-invocation`, and
  `claude -p` as a `dispatch.py` backend with a real sign-in.
- Keepalive (section 7): not run with a native sub-agent. For the `claude -p`
  backend, the `usage.iterations` field that `dispatch.py` reads the context
  size from was seen in the JSON output of Claude Code 2.1.317, on a run that
  made no model request because the CLI was not signed in.
