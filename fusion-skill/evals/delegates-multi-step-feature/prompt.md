---
tags: [fusion]
max_turns: 40
timeout_seconds: 1200
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash, Agent, SendMessage]
---

Use fusion for this. In this repo, durations.py has a stub parse_duration(). Implement it so strings like "1h30m", "45s", "2d 4h" and "90" (bare seconds) become a number of seconds, reject garbage with ValueError, add a format_duration() that does the reverse, and get the tests in test_durations.py passing. Extend the tests where they miss an edge case. Don't commit.

Input files: durations.py, test_durations.py
