# Fusion settings (example)

`scripts/install.py` writes a file like this as `settings.md` next to
`SKILL.md` in the installed copy. The lead reads it before the first handoff,
and `scripts/dispatch.py` reads the JSON block. Edit it by hand, or re-run the
installer with `--force`.

```json
{
  "harnesses": ["claude-code", "codex", "dsh"],
  "goal": "cost",
  "trigger": "manual",
  "rebriefs_before_takeover": 2,
  "handoff_limit": 6,
  "write_boundary": "workspace",
  "cross_vendor": false,
  "sidekicks": {
    "claude-code": { "backend": "native", "model": "<sidekick model>", "effort": null },
    "codex": { "backend": "exec", "model": "<sidekick model>", "effort": null },
    "dsh": { "backend": "native", "provider": "<provider>", "model": "<sidekick model>", "effort": null }
  }
}
```

| Key | Values | Meaning |
|---|---|---|
| `harnesses` | list of `claude-code`, `codex`, `dsh` | The harnesses this copy has a sidekick entry for. One copy in `.agents/skills` can serve Codex and DSH. |
| `goal` | `cost`, `quality`, `speed` | How the lead leans in grey areas (`references/goals.md`). |
| `trigger` | `manual`, `auto` | Whether the skill loads only when the user names it. |
| `rebriefs_before_takeover` | number | Rounds of feedback on one sub-goal before the lead takes it back. |
| `handoff_limit` | number | Handoffs after which the lead stops and checks with the user. |
| `write_boundary` | `workspace`, `worktree` | Whether the sidekick edits the working tree or its own git worktree. |
| `cross_vendor` | `true`, `false` | Whether code may be sent to another vendor's CLI as the sidekick. |
| `sidekicks.<harness>` | object | The sidekick's model (and provider, effort) for each harness. |
