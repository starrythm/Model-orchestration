# Adapters

The protocol in `SKILL.md` is the same everywhere. An adapter answers the
harness-specific questions the protocol leaves open. Each adapter file has the
same seven parts, so a new harness can be added by filling in the same form.

## The adapter contract

1. **Install.** Where the skill folder goes, and how the user invokes it.
2. **Define the sidekick.** How a second agent gets a pinned, cheaper model
   and the standing instructions from `references/sidekick-instructions.md`.
3. **Start.** The exact call that starts the sidekick with a brief.
4. **Continue.** How to send feedback to the *same* sidekick so it keeps its
   context. If the harness cannot do this, say so: every handoff then pays for
   a cold start and the brief must carry more.
5. **Verify the model.** How to confirm which model the sidekick actually ran
   on. Harnesses fall back to the lead's model silently more often than one
   would like, and then the pair costs more than working alone.
6. **Knobs.** Manual versus automatic triggering, how strictly delegation can
   be enforced, where the sidekick may write.
7. **Keep warm.** Where the sidekick's context size can be read, and how a
   `KEEPALIVE` ping reaches an idle sidekick: sent by the lead, or by a
   background process that outlives the lead's turn (`SKILL.md` section 6).

## Included adapters

| Harness | File | Sidekick mechanism | Checked how |
|---|---|---|---|
| Claude Code | `claude-code.md` | Native sub-agent with its own model | Official docs; CLI flags on a local install; see the file for run status |
| Codex | `codex.md` | `codex exec` session per sidekick (native sub-agents optional) | Official docs; CLI flags on a local install; not run end to end |
| DeepSeek Harness | `dsh.md` | Native `subagent` tool with model selection | Official docs and package source only; never run |
| Any CLI agent | `cross-cli.md` | Another vendor's CLI as the sidekick | Dry-run only; off by default |

Each adapter ends with a "Verification status" section stating what was
actually checked and when. Harnesses change quickly; treat anything older than
a few months as a claim to re-check.

## Adding a harness

Copy the seven headings into a new file. Two questions decide whether the
harness is a good fit:

- **Can a sub-agent run on a different model than the main agent?** If not,
  use `scripts/dispatch.py` with a CLI the user has, or do not use fusion.
- **Can the same sub-agent be continued?** If not, fusion still works, with
  weaker savings.

If the harness reads `.agents/skills/`, install there and the same copy serves
several harnesses. Harness-private frontmatter (trigger control and the like)
is added by `scripts/install.py` at install time, so the source `SKILL.md`
stays valid for every harness.
