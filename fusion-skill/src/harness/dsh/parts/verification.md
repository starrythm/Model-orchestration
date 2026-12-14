# Verification status: DeepSeek Harness copy

Nothing in this copy has been run. It needs Node 24.22.3 or later (or 26.13.1
or later), which was not available where it was written, and no DeepSeek
credentials were used. Treat it as a draft to confirm on a real install, and
correct it where the harness differs.

## From documentation (read December 2026)

- DeepSeek API context caching (api-docs.deepseek.com/guides/kv_cache):
  enabled by default for all users; a request hits only when it fully matches
  a cache prefix unit; "Once the cache is no longer in use, it will be
  automatically cleared, usually within a few hours to a few days"; best
  effort, no guaranteed hit rate; `prompt_cache_hit_tokens` and
  `prompt_cache_miss_tokens` in `usage`. The pricing page lists a much lower
  price for cache-hit input and no cache-write charge.
- DeepSeek Harness (github.com/deepseek-ai/deepseek-harness, npm
  `@deepseek-ai/dsh` 0.3.0-rc.2), from `docs/tool-catalog.md`,
  `docs/subsystems/subagent.md`, `docs/subsystems/skills.md` and the provider
  guide: the `subagent`, `subagent_fork`, `send_message`, `list_agents`,
  `interrupt_agent`, `wait_agent` and `list_subagent_models` tools and their
  parameters; model selection as a Host setting; durable sessions for local
  children; `subagent.maxDepth` defaulting to 1; skill directories
  (`.dsh/skills` ranked before `.agents/skills`, plus the user-level folders);
  the `disable-model-invocation` and `user-invocable` frontmatter keys;
  routing to third-party providers.

## Not found in the documentation

- Where in the interface the model-selection setting is turned on.
- A user-facing `/fusion` invocation. Only the model-facing `skill` tool is
  documented.
- Any environment variable that identifies the harness to a subprocess.
- Any prompt-cache control, or whether the harness requests caching from
  Anthropic-protocol or OpenAI-protocol providers.
- The headless command line that `scripts/dispatch.py --backend dsh` uses
  (`dsh headless --json --permission-mode ... --session-id ...`). That code
  was written against version 0.2.2-rc.5. The current documentation shows
  only `dsh --profile headless "<prompt>"` and none of those flags, so treat
  the `dsh` backend of `dispatch.py` as broken until someone runs it.
