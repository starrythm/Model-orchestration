# Goals: cost, quality, speed

`settings.md` records one goal. It changes how the lead leans in the grey
areas. It never changes the guardrails.

## cost (default)

Same quality bar, lower spend.

- Delegate everything that is execution. Keep only decisions and review.
- Read diffs, not files. Do not re-run checks the report already shows passing
  unless the result decides acceptance.
- Prefer one more re-brief over a takeover.

## quality

The best result, with cost second.

- Delegate exploration and mechanical work, keep subtle implementation.
- Run the decisive checks yourself after every implement handoff.
- Take over one round earlier on the ladder.
- Consider a second, explore-only handoff asking the sidekick to find holes in
  the finished change before you accept it.

## speed

Wall-clock time first.

- Front-load: one thorough brief instead of explore-then-implement, when you
  already know the area.
- Keep briefs and reports tight; accept on the first clean report.
- Take over small leftovers yourself instead of a round trip.
- Parallel sidekicks are only safe for work that touches disjoint files, or in
  separate worktrees. One writer per working tree still holds.
