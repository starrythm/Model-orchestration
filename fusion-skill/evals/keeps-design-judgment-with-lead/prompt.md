---
tags: [fusion]
max_turns: 40
timeout_seconds: 1200
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash, Agent, SendMessage]
---

Use fusion. We need to decide whether parse_duration should return an int of seconds or a datetime.timedelta. Callers today are a CLI flag parser and a retry scheduler. Which should it be, and why? No code changes yet.

Input files: durations.py, test_durations.py
