The sidekick is a native sub-agent. A sub-agent has its own context and its
own prompt cache, is pinned to a model in its definition file, and can be
continued.

**Definition.** `install.py` writes `.claude/agents/fusion-sidekick.md` (or
`~/.claude/agents/` for a user install) from `assets/fusion-sidekick.md`:

```yaml
name: fusion-sidekick
description: Fusion sidekick. Explores, implements and runs tests from a brief written by the lead, then reports back. Use only when the fusion skill asks for it.
model: <the user's choice: an alias such as sonnet or haiku, or a full model ID>
tools: Read, Edit, Write, Bash, Grep, Glob
experimental:
  cacheTtl: 1h
```

- `model` is the whole point. It must be cheaper than your own model.
- `tools` leaves out `Agent` on purpose, so the sidekick cannot start
  sub-agents of its own.
- `experimental.cacheTtl` is this harness's answer to cache expiry; section 7
  explains it.
- Optional: `effort`, and `isolation: worktree` (the sidekick works in its own
  git worktree; you then review and run the acceptance commands in that
  worktree).

The body of the file is the block from `references/sidekick-instructions.md`.

**Start.** Call the Agent tool with the sub-agent type `fusion-sidekick` and
the brief as the prompt. Do not pass a per-call model: it overrides the
definition, and the definition is where the user's choice lives. The sidekick
sees the brief and the project's `CLAUDE.md`, nothing of your conversation,
and only its final message comes back. A background sub-agent's result arrives
as a completion notification in a later turn: end your turn instead of polling
or sleeping.

**Continue.** Send feedback to the same sub-agent with the `SendMessage` tool,
addressed to the agent ID or name returned when it started. A resumed
sub-agent keeps its full history, and its first request can read the cache the
earlier run warmed. Calling the Agent tool again would start a new instance
with an empty context. If `SendMessage` is not in your tool list, start a new
sidekick and make the feedback self-contained: include the original brief's
goal, constraints and acceptance commands.

**Verify the model.** Claude Code resolves a sub-agent's model in this order:
the per-call `model`, the definition's `model`, the
`CLAUDE_CODE_SUBAGENT_MODEL` environment variable, then your own model.
`CLAUDE_CODE_SUBAGENT_MODEL_FORCE=1` overrides the definition. Cheapest checks
first:

- `python3 scripts/preflight.py` reports whether the definition is installed,
  which model and cache lifetime it pins, and which of these variables are
  set.
- Sub-agent transcripts are stored under
  `~/.claude/projects/<project>/<session>/subagents/agent-<id>.jsonl`; the
  assistant entries carry the model name.

Say in the final report which of these you checked, or that you did not.

**Knobs.**

- Manual trigger: `disable-model-invocation: true` in this file's frontmatter
  (the installer adds it unless you chose `--trigger auto`). The user then
  types `/fusion <task>`.
- Do not set `model` on the skill itself. It changes the model for the turn
  that runs the skill, and switching your model mid-session throws away your
  own prompt cache.
- Delegation is guidance, not a hard rule. Denying yourself the edit tools
  through `disallowed-tools` would also block legitimate takeovers, so it is
  left off.
