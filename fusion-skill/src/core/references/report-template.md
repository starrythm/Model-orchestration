# Report template (sidekick to lead)

The lead reads this report and then the diff in the working tree. The report
says what the diff cannot: what was run, what was decided, what is uncertain.
Keep it under roughly 1,500 tokens. Do not paste whole files or the whole diff.

```markdown
# Report: <task name>

Status: done | partial | blocked

## What changed
- `<path>`: <one line on what and why>
- ...
(For explore-only: "No files changed", then findings with paths and lines.)

## Verification
- `<exact command>` -> <pass/fail>, <one-line summary>
  <last few relevant lines of output>
- ...

## Deviations from the brief
- <Anything done differently, and why. "None" if none.>

## Decisions I made that the brief did not cover
- <Each choice and the alternative you rejected. "None" if none.>

## Open questions and risks
- <What the lead should look at or decide.>

## Not verified
- <Anything you did not run or could not check.>
```

Rules for the sidekick:

- Report what happened, not what was intended. If a command was not run, it
  goes under "Not verified".
- `partial` and `blocked` are useful answers. Say exactly where you stopped
  and what you need.
- If you think the plan is wrong, say so at the top, before the sections.
- A `KEEPALIVE` message is answered with `ok`, never with a report.
