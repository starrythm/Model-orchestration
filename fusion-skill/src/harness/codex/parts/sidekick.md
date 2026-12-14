The sidekick is a separate `codex exec` session, started and continued by
`scripts/dispatch.py`, with the model given on the command line.

Codex also has native sub-agents (`.codex/agents/*.toml`), and its
documentation says a `model` in the agent file takes precedence. Open reports
(openai/codex issues 19399 and 28719, both still open in December 2026) say
spawned sub-agents run on the parent's model anyway. A sidekick on your own
model costs more than working alone, so the separate session is the default
here. The native agent is Path A below, for when you have checked that it
works on your version.

**Before the first handoff.** A nested `codex exec` needs the network, and
Codex's sandbox turns network access off by default, including in
workspace-write mode. If `dispatch.py` fails with a connection error, tell the
user the lead's session must allow it (`sandbox_workspace_write.network_access
= true`, or an approval for the command). Do not work around the sandbox.

**Start.** Write the brief to a file, then:

```bash
python3 <skill-dir>/scripts/dispatch.py start \
  --backend codex [--model <model>] [--effort <effort>] \
  --mode implement --brief /path/to/brief.md
```

`--model` and `--effort` default to what `settings.md` records. This runs, in
the repository:

```bash
codex exec --json -m <model> -s workspace-write -C <repo> -o <report-file> -
```

with the standing instructions and the brief on standard input. `--mode
explore` uses `-s read-only`, which Codex enforces with its sandbox. The
script prints the sidekick's report and records the session's thread ID in
`.fusion/state.json`. The command blocks until the sidekick finishes, so give
the shell call a long timeout.

**Continue.**

```bash
python3 <skill-dir>/scripts/dispatch.py continue --message /path/to/feedback.md
```

which runs `codex exec -s <sandbox> -C <repo> resume <thread-id> --json -o
<report-file> -`. The resumed session keeps its conversation.

**Verify the model.** The model is on the command line, and `dispatch.py`
records it with each handoff in `.fusion/handoffs.jsonl`. `dispatch.py status`
shows it.

**Path A: the native custom agent (optional).** `install.py
--codex-native-agent` also writes `.codex/agents/fusion-sidekick.toml` from
`assets/fusion-sidekick.toml` (`name`, `description`, `model`, optional
`model_reasoning_effort`, and the standing instructions as
`developer_instructions`). Ask Codex to spawn `fusion_sidekick` with the
brief, and send feedback to the same agent thread. On the first handoff, check
which model the sub-agent ran on. If it shows your model, switch to
`dispatch.py` and tell the user. A custom agent inherits your sandbox policy
and cannot change it.

**Knobs.**

- Trigger: `policy.allow_implicit_invocation` in `agents/openai.yaml`. `false`
  (the installer's default) means the skill loads only when the user names it
  with `$fusion`.
- Reasoning effort: `--effort` is passed as the `model_reasoning_effort`
  config override (`-c`).
- Write boundary: `-s read-only` for explore, `-s workspace-write` for
  implement. For an isolated sidekick, create a git worktree and pass it with
  `--cwd`; then review and run the acceptance commands in that worktree.
- Sign-in: `codex exec` uses the saved CLI login or `CODEX_API_KEY`.
  `scripts/preflight.py --check-login` runs `codex login status`.
