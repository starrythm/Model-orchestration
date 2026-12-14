# Adapter: DeepSeek Harness (dsh)

DeepSeek Harness has a native `subagent` tool that can run a child on a
different provider and model, and local children can be continued. That fits
fusion well. Everything in this file comes from the project's documentation and
package source; none of it has been run. Treat it as a draft to confirm on a
real install, and correct this file when something differs.

## 1. Install

- Skill: any of these (highest priority first):
  `<project>/.dsh/skills/fusion/`, `<project>/.agents/skills/fusion/`,
  `~/.dsh/skills/fusion/`, `~/.agents/skills/fusion/`.
  `.agents/skills` is shared with Codex.
- `python3 scripts/install.py --harness dsh --sidekick-model <model>
  --sidekick-provider <provider>`.
- The user invokes it with `/fusion <task>`. The model can also load it with
  the `skill` tool unless `disable-model-invocation: true` is set (the
  installer sets it for a manual trigger).

## 2. Define the sidekick

There is no sidekick definition file. The child's model is chosen in the
`subagent` call itself, and the user must first allow it:

1. Open **Plugins**, then **Subagent** (in the Official group).
2. Turn on the **Model selection** permission.
3. Select the exact provider and model routes the sidekick may use.
4. Start a **new session**. Edits to these settings only apply to sessions
   started afterwards.

Without this, a child may only use the parent's current provider and model,
and fusion saves nothing. Model selection on spawn is enabled in the Web and
Desktop presets. The headless, SDK and ACP profiles do not include model
discovery.

A static alternative exists: the subagent tool's configuration accepts default
child options (provider, model, reasoning effort). The patch-file syntax for
that was not verified, so the installer does not write it.

## 3. Start

Call the `subagent` tool:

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

- `provider` and `model` must be given together. They are only accepted when
  model selection is enabled for the session; `list_subagent_models` shows what
  is allowed.
- `name` must be unique in the session and cannot be `lead`.
- The call returns at once with a "started" line. The result arrives later as
  a completion notice. End your turn instead of sleeping or polling.
- Use `subagent`, not `subagent_fork`: a fork inherits your whole context,
  which is exactly what fusion avoids.

Because there is no definition file, put the standing instructions at the top
of the first prompt. Follow-ups do not need them again.

## 4. Continue

```json
{ "agent": "sidekick", "message": "<feedback>" }
```

with the `send_message` tool. `list_agents` shows running children;
`interrupt_agent` stops one. Local spawn children can be continued. Children
on external backends (Codex, Claude Code, ACP, DSH SDK) are one-shot and
reject follow-ups, so do not use those for the sidekick.

## 5. Verify the model

- If the `subagent` call is rejected with the provider or model fields, model
  selection is not enabled for this session. Tell the user the four steps
  above; do not silently fall back to a same-model child.
- If the fields are not in the tool's schema at all, the same applies.
- After the first handoff, confirm the child's model in the session's
  sub-agent view. Report what you saw, or that you could not check.

## 6. Knobs

- **Trigger.** `disable-model-invocation: true` and `user-invocable` in the
  skill frontmatter.
- **Depth.** Children cannot spawn their own children by default (maximum
  depth 1), which is what fusion wants.
- **Headless fallback.** When the lead is not inside DSH, or native model
  selection is not available, a DSH sidekick can run out of process:

  ```bash
  python3 <skill-dir>/scripts/dispatch.py start --backend dsh \
    --mode implement --brief /path/to/brief.md
  ```

  which runs `dsh headless --json --permission-mode workspace-write
  --approval-policy never -` and continues with `--session-id`. Headless has no
  model flag: the sidekick runs on the default model configured for the
  headless profile, and credentials come from the environment
  (`DEEPSEEK_API_KEY`) or a `.env` file, not from the desktop app's saved
  sign-in. `dispatch.py` records the model as "profile default" for this
  backend, because it cannot see or set it.

## 7. Keep the cache warm

With the native `subagent` tool you send the pings yourself, while your turn
is running (`SKILL.md` section 6): `send_message` to the same child with the
message `KEEPALIVE`, once per keepalive interval while an acceptance command
runs in the background. Read the child's context size from the session's
sub-agent view if it shows one; otherwise use the rule of thumb in section 6.

With the headless fallback, `dispatch.py` runs the keepalive loop itself, but
only when it knows the context size, and the headless event stream documents
no usage figure. So for this backend the loop stays off unless you start it
with `dispatch.py keepalive --force` after a handoff.

None of this has been run.

## Verification status

- Skill search paths and frontmatter, the `subagent`, `send_message`,
  `list_agents`, `interrupt_agent` and `list_subagent_models` tools and their
  fields, the Plugins and Subagent permission page, headless flags and the
  JSON event stream (`session` and `final` events): from the official
  documentation site and the README and source files inside the npm package
  `@deepseek-ai/dsh` 0.2.2-rc.5, read December 2026.
- Nothing was run. The package needs Node 24.9 or later, which was not
  available where this was written, and no DeepSeek credentials were used.
- The project is young (release candidates only). Tool names and fields may
  change between versions; check them against your installed version first.
