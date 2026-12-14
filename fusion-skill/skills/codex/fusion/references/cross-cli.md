# Another vendor's CLI as the sidekick

Use this when the lead's own harness cannot run a cheaper model, or when the
user wants a pairing across vendors (for example a Claude lead with a Codex or
DeepSeek sidekick).

**This is off by default.** A sidekick on another vendor's CLI sends the
brief, and whatever code it reads, to that vendor. Only do this when
`settings.md` records that the user allowed it (`cross_vendor: true`).
`scripts/dispatch.py` refuses a cross-vendor start otherwise.

## How it works

`scripts/dispatch.py` runs the other CLI in its non-interactive mode, in the
same repository, and keeps the session so feedback continues the same
conversation.

```bash
# first handoff
python3 <skill-dir>/scripts/dispatch.py start \
  --backend codex|claude|dsh --model <model> [--effort <effort>] \
  --mode explore|implement --brief /path/to/brief.md

# feedback to the same sidekick
python3 <skill-dir>/scripts/dispatch.py continue --message /path/to/feedback.md

# what happened so far
python3 <skill-dir>/scripts/dispatch.py status

# the task is over: end the keepalive loop
python3 <skill-dir>/scripts/dispatch.py stop
```

| Backend | Command it runs | Continues with | Model set by |
|---|---|---|---|
| `codex` | `codex exec --json -m … -s … -C … -o … -` | `codex exec … resume <thread-id>` | `--model` |
| `claude` | `claude -p --output-format json --model … --permission-mode … --allowedTools … --append-system-prompt …` | `--resume <session-id>` | `--model` |
| `dsh` | `dsh headless --json --permission-mode … --approval-policy never -` | `--session-id <id>` | the headless profile's default model (no flag) |

The script:

- prepends the standing sidekick instructions to the first brief (for
  `claude` it passes them as an appended system prompt);
- sets `FUSION_SIDEKICK=1` for the child so that a sidekick which loads this
  skill knows not to start its own sidekick, and refuses to run when that
  variable is already set;
- writes each report to `.fusion/reports/`, session state to
  `.fusion/state.json` and one line per handoff (time, duration, backend,
  model, exit code) to `.fusion/handoffs.jsonl`. The `.fusion` folder ignores
  itself in git;
- keeps an idle sidekick's prompt cache warm (`SKILL.md` section 7). After a
  handoff it reads the context size from the CLI's output (`claude`: the last
  entry of `usage.iterations`; `codex`: the growth of `input_tokens` in `turn.completed`;
  `dsh`: not reported). At or over `keepalive.min_context_tokens` it starts a
  detached loop that resumes the session with a `KEEPALIVE` message every
  `keepalive.interval_seconds`, with the same mode and flags as the last
  handoff so the prompt prefix still matches the cache. The loop ends on the
  next `continue`, on `stop`, at `keepalive.max_pings`, when a ping fails, or
  when a ping measures the context under the threshold. A lock file keeps a
  ping and a handoff from using the session at the same time. `--no-keepalive`
  skips it for one handoff; `keepalive --force` starts it regardless of size.
  The numbers follow the sidekick's backend, not the lead's harness, because
  the cache belongs to the sidekick's provider: `codex` pings every 1,500
  seconds at most 3 times; `claude` every 3,000 seconds at most twice when
  the run's usage shows one-hour cache writes, otherwise every 240 seconds
  at most 10 times; `dsh` not at all. `settings.md` overrides them only when
  it was written for the same harness as the backend;
- has `--dry-run`, which prints the command without running anything.

## Things to know

- **Permissions.** The sidekick runs unattended. `implement` mode lets it edit
  files in the repository and run shell commands (Codex and DSH inside their
  workspace sandbox; Claude Code with edits auto-accepted and its Bash tool
  allowed). `explore` mode is read-only where the CLI can enforce it (Codex:
  yes, by sandbox; Claude Code: edit tools are removed, shell is still
  available; DSH: the profile's default policy). Run it only in repositories
  where that is acceptable.
- **Project hooks and settings run.** A non-interactive `claude -p` or `codex
  exec` in a repository loads that repository's agent configuration.
- **Background process.** The keepalive loop keeps running after the script
  returns, for at most `interval × max_pings` (40 minutes by default), and
  each ping is a small paid request. `dispatch.py stop` ends it.
- **Timeouts.** The call blocks until the sidekick finishes. Give the shell
  call a long timeout (`--timeout`, default 30 minutes).
- **Sign-in.** Each CLI uses its own saved login or API key from the
  environment. `scripts/preflight.py --check-login` checks what can be checked
  without a model call.
- **Cost reporting.** Only `claude` reports a cost figure in its output. For
  the others, look at the vendor's usage page.

## Verification status

The commands above were checked against the `--help` output of Claude Code
2.1.346 and `codex-cli` 0.177.3. The start, continue, status, keepalive and
stop paths were run against stand-in programs that print output in the
documented shapes. The `codex` backend was also run against the real CLI: one
start and the keepalive loop.

Not run with a real sign-in: the `claude` backend, so session capture,
continuation, the cache-lifetime detection and keepalive are unconfirmed for
it. The `dsh` backend was written against DeepSeek Harness 0.2.2-rc.5; the
current documentation shows only `dsh --profile headless "<prompt>"` and none
of the flags this script passes, so treat that backend as broken until someone
runs it.
