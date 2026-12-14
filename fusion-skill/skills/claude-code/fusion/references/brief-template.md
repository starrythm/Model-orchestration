# Brief template (lead to sidekick)

The sidekick starts with none of your conversation. The brief is everything it
knows. Write it so that a capable engineer who has never seen the task could
finish it and know when to stop.

## Template

```markdown
# Brief: <short task name>

Mode: explore-only | implement | fix

## Goal
<What to achieve and why, in two or three sentences. The why lets the sidekick
make sensible small choices.>

## Context
<Pointers, not pastes: paths, line ranges, symbol names, the command that
reproduces the problem. Decisions already made, each with its reason.>

## Constraints
- <Must / must not. Performance bounds, compatibility, files that are off
  limits, style rules that matter here.>

## Edge cases
- <Inputs or states that must keep working.>

## Out of scope
- <What not to touch, even if it looks related.>

## Definition of done (acceptance commands)
- <Exact command, and what its output must show.>
- <...>

## Report back
Use the report format you were given. Include the commands you ran and the
tail of their output. Do not commit, push or open a pull request.
Stop and report instead of guessing if: <conditions, such as "the fix needs a
schema change" or "more than N files need editing">.
```

## Rules of thumb

- **Every implement or fix brief has acceptance commands.** They are the
  definition of done, and the lead runs them itself before accepting. Where
  the project has no test for the change, name a command that shows the
  result: a build, a script run, a `grep` for the corrected line. Only an
  explore-only brief goes without.
- **One sub-goal per brief.** If the brief has "and also", consider two briefs.
- **Constraints over instructions.** Say what must be true, not which lines to
  type. The exception is a weak sidekick on a fiddly step: then list the steps.
- **Explore first when you do not know the area.** An explore-only brief asks
  for findings (where the logic lives, what the tests cover, what surprised it)
  and forbids edits. Use its report to write the implement brief.
- **Name the stop conditions.** A sidekick that hits an unplanned decision
  should come back, not pick for you.
- **Invite pushback from a capable sidekick.** Add: "If the plan looks wrong,
  say so before implementing."
- **No secrets.** Do not put tokens, passwords or private keys in a brief.
- **Keep it short.** A brief longer than a screen usually contains pasted code
  or an implementation in disguise.

## Good brief

```markdown
# Brief: constant-time pointer hash

Mode: implement

## Goal
Replace the token-scanning hash in `src/intern/hash.cc` so lookups stop
dominating the parser profile. Callers rely on equal pointers hashing equal.

## Context
- Current implementation: `src/intern/hash.cc:40-88`, `operator()`.
- Benchmark: `make bench-intern` (baseline 412 ns/op on main).
- Decided: keep the public `Hasher` type and its header unchanged.

## Constraints
- `operator()` must be O(1) in pointer length: no full token scan.
- No new dependencies. No changes under `include/`.

## Edge cases
- Null pointer hashes to 0, as today.
- Interned and non-interned pointers to equal strings may differ; that is fine.

## Out of scope
- The interning table itself (`table.cc`).

## Definition of done (acceptance commands)
- `make test-intern` passes.
- `make bench-intern` reports under 60 ns/op.

## Report back
Report format as given. Include both command outputs (tail). Do not commit.
Stop and report if the header would need to change.
```

## Bad brief

```markdown
Overwrite src/intern/hash.cc with exactly:

    #include "hash.h"
    size_t Hasher::operator()(const Tok* p) const { ... 60 lines ... }

Then run the tests.
```

Why it is bad: the lead already did the implementation at lead prices, the
constraint that mattered (constant time) is not stated so a later fix can break
it, there are no acceptance commands, and the sidekick has no room to notice
the plan is wrong.

## Feedback (a follow-up brief to the same sidekick)

Send feedback as a short message to the *same* sidekick, so it keeps its
context:

```markdown
# Feedback: <task name>, round <n>

Not done yet:
1. <What is wrong, tied to a file and line of the diff, and what must be true
   instead. For a failing acceptance command: the command and the tail of its
   output from the lead's own run.>
2. <...>

Unchanged: goal, constraints and definition of done from the brief.
<On the second round: "Try these in order and keep the first that passes: A, B.">
Report back in the same format.
```
