The sidekick is a child agent started with the native `subagent` tool on a
different provider and model. Everything in this section comes from the
project's documentation (deepseek-ai/deepseek-harness, version 0.3.0-rc.2).
None of it has been run, and the project warns of compatibility-breaking
changes. When the tools you see differ from this text, trust the tools and
tell the user.

**Before the first handoff: model selection must be on.** A child may use a
provider and model other than yours only when the Host's sub-agent
model-selection setting allows it. The `provider`, `model` and
`reasoning_effort` parameters exist on the `subagent` tool only then. If they
are missing from the tool's schema, or the call is rejected, tell the user to
enable model selection for sub-agents and allow the route in `settings.md`,
then start a new session. Do not fall back to a child on your own model:
fusion saves nothing that way.

**Start.** Call `subagent`:

```json
{
  "name": "sidekick",
  "description": "Fusion sidekick implement",
  "prompt": "<standing instructions from references/sidekick-instructions.md, then the brief>",
  "provider": "<provider>",
  "model": "<model>",
  "reasoning_effort": "<optional>"
}
```

- `provider` and `model` go together. `list_subagent_models`, where it is
  registered, shows the allowed routes.
- `name` is lowercase letters, digits and hyphens, at most 32 characters, and
  cannot be `lead`.
- There is no sidekick definition file, so the standing instructions go at the
  top of the first prompt. Follow-ups do not need them again.
- The call returns "started subagent sidekick" at once, and the result arrives
  later as a completion notice. End your turn, or use `wait_agent`, instead of
  sleeping or polling.
- Use `subagent`, not `subagent_fork`. A fork inherits your conversation,
  which is exactly what fusion avoids, and it cannot select a model.

**Continue.** `send_message` with `{"agent": "sidekick", "message":
"<feedback>"}`. A local child has a durable session: an idle child starts a
new turn with the message and keeps its context. `list_agents` shows the
children; `interrupt_agent` stops one. Children on external backends cannot be
continued, so do not use those for the sidekick.

**Verify the model.** After the first handoff, confirm the child's provider
and model in the session's view of its agents. Report what you saw, or that
you could not check.

**Knobs.**

- Trigger: `disable-model-invocation: true` in this file's frontmatter (the
  installer adds it unless you chose `--trigger auto`).
- Depth: children cannot spawn children by default (`subagent.maxDepth` is 1),
  which is what fusion wants.
- A sidekick outside DeepSeek Harness (another vendor's command-line agent) is
  the cross-vendor path in `references/cross-cli.md`, and is off unless the
  user allowed it.
