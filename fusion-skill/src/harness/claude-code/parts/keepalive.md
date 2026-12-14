**How Claude Code caches a sub-agent.** Anthropic's prompt cache lasts five
minutes by default and one hour on request; every cached read restarts the
lifetime at no extra charge. Claude Code gives sub-agents the five-minute
lifetime by default, even on a subscription whose main conversation gets one
hour. A sub-agent's lifetime can be raised to one hour in its definition, and
that is what this copy does.

**First line of defence: the one-hour lifetime.** The installed sidekick
definition carries

```yaml
experimental:
  cacheTtl: 1h
```

so an idle sidekick stays warm for an hour without anything pinging it. That
covers a review, a long acceptance run and most waits for the user, including
the time after your turn has ended, when you cannot ping. It costs a higher
write rate (2x the base input price instead of 1.25x), which is the right
trade for a sidekick that is expected to sit idle between handoffs.

The one-hour value is ignored, and the sidekick falls back to five minutes,
when any of these holds. `scripts/preflight.py` reports the ones it can see:

- Claude Code is older than 2.1.248;
- `FORCE_PROMPT_CACHING_5M=1` is set;
- `CLAUDE_CODE_SUBAGENT_PROMPT_CACHE_TTL` or the `subagentPromptCacheTtl`
  setting says `5m` (both take precedence over the definition);
- the user's Claude subscription is drawing on usage credits;
- the user installed with `--sidekick-cache-ttl 5m`.

**Second line: pings from you.** You send them yourself with `SendMessage`, so
they only go out while your turn is running.

| | With the 1-hour lifetime | With the 5-minute lifetime |
|---|---|---|
| Context threshold | 30,000 tokens | 30,000 tokens |
| Ping interval | 3,000 seconds (50 minutes) | 240 seconds |
| Ping limit per idle stretch | 2 | 10 |

`settings.md` records the row that applies to this install. In practice, with
the one-hour lifetime you ping only when a single acceptance command runs for
most of an hour.

- **While an acceptance command runs past the interval.** Start the command
  with the Bash tool's background option. Then repeat: wait for it for up to
  the interval; if it is still running, send `KEEPALIVE` to the sidekick with
  `SendMessage`. Its `ok` reply needs no answer.
- **While waiting for the user.** Your turn has ended and nothing can ping.
  With the one-hour lifetime the cache survives an hour of that; with five
  minutes it does not, and the next feedback pays for a cold start.
- **Context size.** Claude Code does not report a sub-agent's context size to
  you. The last assistant entry of the sub-agent's transcript has the usage of
  its final request: input tokens plus cache read plus cache creation tokens
  is the context size. Without that, assume an implement handoff that read
  several files is over the threshold and an explore of one file is not.
- **Why the limits.** A ping is a cached read of the whole context, at 0.1x
  the base input price (0.05x or 0.025x on some newer models). A cold start
  re-writes it at 1.25x or 2x. Ten five-minute pings cost about one cold
  start; past that, let the cache go.

**Release.** A native sub-agent needs no release step. Just stop pinging.
