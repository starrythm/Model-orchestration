**How DeepSeek Harness caches a child.** The harness documents no cache
controls of its own. What happens is decided by the provider behind the
sidekick's model, and the harness can route to several.

**Sidekick on the DeepSeek API: no keepalive.** DeepSeek's context cache is
automatic and stored on disk. Its documentation says an unused cache is
cleared "usually within a few hours to a few days", that hits are best effort,
and lists no charge for writing to the cache. An idle sidekick's cache
therefore outlives any review, acceptance run or ordinary wait for the user,
and a ping would spend money to refresh something that is not expiring.
Keepalive is **off** in this copy's defaults.

**Sidekick on another provider through DeepSeek Harness.** The provider's own
lifetime applies (Anthropic: five minutes by default; OpenAI GPT-5.6 and
later: thirty minutes by default). The documentation does not say whether the
harness requests caching from those providers at all, so pings may refresh
nothing. Turn keepalive on only when the user asks for it or the session's
token meter shows cached reads for the sidekick (`cacheReadTokens`). The
installer's `--keepalive-interval` turns it on and records the numbers in
`settings.md`.

| | DeepSeek API (default) | Enabled for another provider |
|---|---|---|
| Keepalive | off | on |
| Context threshold | not used | 30,000 tokens |
| Ping interval | not used | from `settings.md` (240 seconds suits a five-minute cache) |
| Ping limit per idle stretch | not used | from `settings.md` (10 at that interval) |

When it is on, you send the pings yourself, so they only go out while your
turn is running: start the long acceptance command in the background, then
repeat `wait_agent` or a wait on the command for up to the interval and
`send_message` the sidekick `KEEPALIVE` while the command is still running.
While your turn has ended to wait for the user, nothing can ping.

**Release.** A native child needs no release step.
