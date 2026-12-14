Signs that this is Codex: project instructions come from `AGENTS.md`; skills
are listed by `/skills` and mentioned with `$name`; this skill sits under
`.agents/skills/`; your shell tool runs under a sandbox policy (read-only,
workspace-write or full access) with an approval policy. Codex documents no
environment variable for this check, so do not rely on one. DeepSeek Harness
also reads `.agents/skills/`, so finding this file there does not settle it.
