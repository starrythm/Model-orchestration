**How Codex caches a sidekick.** OpenAI's prompt caching is automatic; there
is nothing to switch on. How long a cached prefix lives depends on the model:

- **GPT-5.6 and later:** thirty minutes by default. Cached reads cost 0.1x the
  input price (0.05x on some models) and cache writes 1.25x.
- **Earlier models:** "around 5 to 10 minutes of inactivity, up to one hour"
  with in-memory retention, and no write surcharge.

Codex's documentation does not say which retention the CLI requests, or
whether a ChatGPT sign-in is cached the same way as an API key. What was
measured is in `references/verification.md`: with a GPT-5.6 model and a
ChatGPT sign-in, a session left idle for fifteen minutes was still read
almost entirely from the cache, and one left idle for thirty minutes was not
read from the cache at all. The default interval therefore stays inside the
measured fifteen minutes instead of relying on the documented thirty.

| | Sidekick on GPT-5.6 or later (default) | Sidekick on an earlier model |
|---|---|---|
| Context threshold | 30,000 tokens | 30,000 tokens |
| Ping interval | 840 seconds (14 minutes) | 240 seconds |
| Ping limit per idle stretch | 5 | 10 |

`install.py` picks the column from the sidekick model's name and records it in
`settings.md`.

**How it runs: automatically, from `dispatch.py`.** After each `start` or
`continue`, the script works out the sidekick's context size and prints a
`keepalive:` line saying whether it is on and why. When the context is at or
over the threshold, it leaves a detached background process that sends
`KEEPALIVE` to the same thread (`codex exec resume`) once per interval. The
process outlives your turn, so it also covers waiting for the user. It ends on
your next `continue`, on `dispatch.py stop`, at the ping limit, or when a ping
fails.

- **Context size.** `turn.completed` reports `input_tokens` as a running total
  for the whole thread, so the script takes the difference from the previous
  turn. That difference sums the requests of the turn and overstates the
  context after a turn with several tool calls. A ping is one request and
  measures it exactly; when that measurement is under the threshold the loop
  stops by itself.
- **Same prompt prefix.** A ping resumes the thread with the same sandbox mode
  and model as the last handoff, because a different prefix would miss the
  cache it is meant to refresh. For the same reason, avoid switching `--mode`
  between handoffs more than you need to.
- **If the background process does not survive.** Whether Codex's sandbox lets
  a process outlive the shell call that started it is not documented. When
  `dispatch.py status` shows `keepalive_pings: 0` long after a handoff that
  printed `keepalive: on`, run `dispatch.py keepalive --foreground` in a
  background shell instead, or accept the cold start.
- **Cost.** Each ping is a small paid request, and the process runs for at
  most interval times limit (70 minutes by default).

**Path A (native agent).** You send the pings yourself, while your turn is
running: the message `KEEPALIVE` to the same agent thread, once per interval
while an acceptance command runs in the background.

**Release.** At Finish, run `python3 <skill-dir>/scripts/dispatch.py stop`.
Pass `--no-keepalive` on a handoff you know is the last.
