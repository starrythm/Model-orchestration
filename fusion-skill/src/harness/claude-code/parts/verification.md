# Verification status: Claude Code copy

Read this before trusting a detail. Harnesses change quickly; treat anything
older than a few months as a claim to re-check.

## From documentation (read December 2026)

- Anthropic prompt caching (platform.claude.com, "Prompt caching"): five-minute
  default lifetime, one-hour option, a cached read restarts the lifetime at no
  charge; writes cost 1.25x (five minutes) or 2x (one hour) the base input
  price, reads 0.1x (0.05x or 0.025x on some newer models); the cached prefix
  is tools, then system, then messages, so a changed tool list invalidates
  everything.
- Claude Code prompt caching (code.claude.com/docs/en/prompt-caching):
  sub-agents get five minutes by default, "even on a subscription"; the
  controls and their precedence (`FORCE_PROMPT_CACHING_5M`, the
  `CLAUDE_CODE_SUBAGENT_PROMPT_CACHE_TTL` variable, the
  `subagentPromptCacheTtl` setting, `experimental.cacheTtl` in the definition
  from 2.1.248, `ENABLE_PROMPT_CACHING_1H`); a resumed sub-agent's first
  request can read the cache the original run warmed. The page does not
  mention keepalive pings; the ping scheme here is this skill's own.
- Sub-agents (code.claude.com/docs/en/sub-agents): definition locations and
  frontmatter fields, model resolution order, `SendMessage` continuation,
  transcript location.
- Skills and environment (code.claude.com/docs/en/skills, /env-vars): skill
  locations, `disable-model-invocation`, `/name` invocation, `CLAUDECODE=1` in
  spawned subprocesses.

## Actually run

- One real handoff inside a Claude Code session in December 2026: the lead
  wrote a brief from the template, a sub-agent on a cheaper model tier
  implemented it, and the lead accepted after reviewing the diff and re-running
  the tests. That run used a general-purpose sub-agent with a per-call model,
  not the installed `fusion-sidekick` definition.
- `install.py` and `preflight.py` for this harness, in a temporary project.

## Not run

- The installed `fusion-sidekick` definition, continuing it with
  `SendMessage`, and `/fusion` invocation with `disable-model-invocation`.
- `experimental.cacheTtl: 1h` on the sidekick: taken from the documentation,
  not measured. Whether the sidekick's cache really survives an idle hour has
  not been observed.
- Keepalive pings sent by the lead to a native sub-agent.
- Whether a lead on a real task follows "delegate by default" and "run the
  acceptance commands yourself".
