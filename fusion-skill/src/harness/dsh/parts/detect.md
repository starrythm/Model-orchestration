Signs that this is DeepSeek Harness (dsh): you have a `subagent` tool together
with `send_message`, `list_agents` and `wait_agent`, and skills are loaded
with a `skill` tool; this skill sits under `.dsh/skills/` or
`.agents/skills/`. The project documents no environment variable for this
check, so do not rely on one. Codex also reads `.agents/skills/`, so finding
this file there does not settle it.
