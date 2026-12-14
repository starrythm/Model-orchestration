Signs that this is Claude Code: you have an `Agent` tool that starts
sub-agents and a `Skill` tool; project instructions come from `CLAUDE.md`;
this skill sits under `.claude/skills/`. To be sure, run `echo $CLAUDECODE` in
the Bash tool: Claude Code sets `CLAUDECODE=1` in the subprocesses it spawns.
