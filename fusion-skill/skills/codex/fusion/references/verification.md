# Verification status: Codex copy

Read this before trusting a detail. Harnesses change quickly; treat anything
older than a few months as a claim to re-check.

## From documentation (read December 2026)

- OpenAI prompt caching guide: enabled by default; on GPT-5.6 and later a
  thirty-minute default lifetime (a twelve-hour option exists), reads at 0.1x
  the input rate (0.05x on some models) and writes at 1.25x; on earlier
  models, in-memory entries "typically remain active for around 5 to 10
  minutes of inactivity, up to one hour", with a 24-hour retention option.
- Codex documentation: `codex exec` and `codex exec resume` flags (`--json`,
  `-m`, `-s`, `-C`, `-o`, `-c`); the JSONL events `thread.started` and
  `turn.completed`; custom agents under `.codex/agents/*.toml` and their
  fields; skill locations (`.agents/skills` from the working directory up to
  the repository root, and `~/.agents/skills`); `agents/openai.yaml` and
  `policy.allow_implicit_invocation`; `$name` invocation; network access off
  by default in the sandbox, including workspace-write.
- Not in the documentation: which cache retention Codex requests; whether a
  ChatGPT sign-in is cached like an API key; any environment variable that
  identifies Codex to a subprocess; whether a background process survives the
  shell call that started it; whether `turn.completed` usage is per turn (a
  maintainer statement on openai/codex issue 17539 says it is cumulative for
  the session, which matches what was measured here).
- Sub-agents ignoring the model in their definition: openai/codex issues
  19399 and 28719, both open, no confirmed fix.

## Actually run (December 2026, `codex-cli` 0.177.0-alpha.2, Windows, ChatGPT sign-in, model `gpt-5.6-luna`)

- An explore handoff through `dispatch.py start`: the sidekick reported in the
  required format and the thread ID was captured.
- The detached keepalive loop: its first ping went out 240 seconds after the
  handoff by resuming the thread, the sidekick answered `ok`, and nearly all
  of the ping's input tokens were counted as cached. With the measured context
  under the threshold the loop then stopped by itself.
- `input_tokens` in `turn.completed` is a running total for the thread: three
  consecutive turns on one thread reported growing totals.
- Cache lifetime, measured by leaving a thread idle and then sending one ping:
  after 7 minutes idle, 21,248 of the ping's 28,888 input tokens were read
  from the cache; after a further 15 minutes idle, 28,672 of 28,915; after a
  further 30 minutes idle, 0 of 28,942. So the cache lasted 15 minutes and
  was gone at 30, which is at or under the documented thirty-minute default.
  Nothing between 15 and 30 minutes was measured. One thread, one run: treat
  it as an observation, not a guarantee.
- Against a stand-in program instead of the real CLI: `continue`, the ping
  limit, a handoff interrupting the loop without overlapping a ping, `stop`, a
  failing ping, and the refusal paths.

## Not run

- `dispatch.py continue` and an implement handoff against the real CLI.
- Anything from inside a Codex lead session: whether the sandboxed shell can
  start a nested `codex exec`, and whether the background loop survives there.
- Path A, the native custom agent.
- Whether a lead on a real task follows "delegate by default" and "run the
  acceptance commands yourself".
