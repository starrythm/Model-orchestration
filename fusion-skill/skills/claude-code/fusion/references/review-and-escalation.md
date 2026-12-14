# Review and escalation

## Reviewing a handoff

Review is where the lead earns its price. It is also where a lead most easily
wastes it, by re-reading everything. Two or three git commands and the
acceptance commands are usually enough.

1. **Read the report.** Note the status, the deviations and the "not verified"
   list. These tell you where to look.
2. **See the shape of the change.**
   - `git status --short` (new and deleted files do not show in a plain diff)
   - `git diff --stat`
3. **Read the diff where it matters:** the files tied to the constraints, the
   edge cases and anything the report flagged. Skim the rest.
4. **Run the acceptance commands yourself.** Every command in the brief's
   definition of done, in the tree the sidekick changed (its worktree, when it
   has one), reading the output. Do this on every implement or fix handoff
   before accepting, whatever the report says: the report's output tail tells
   you what to expect, it does not replace the run. If your result differs
   from the report's, that difference goes into the feedback. If a command
   runs for minutes and the sidekick's context is large, start it in the
   background and keep the sidekick's cache warm meanwhile (`SKILL.md`
   section 7).
5. **Check the boundaries.** Nothing out of scope changed, no commits were
   made (`git log -1` is unchanged), no secrets or generated junk were added.

Things a cheaper model gets wrong more often, worth a specific look:

- tests edited to pass instead of code fixed; assertions weakened or skipped;
- a constraint met in the common path and broken in an edge case;
- a narrow fix where the brief asked for the general one, or the reverse;
- "done" claimed with a check listed under "not verified", or a command
  reported as passing that fails when you run it;
- unrelated tidying mixed into the change.

## Writing feedback

- Tie each point to a place in the diff and say what must be true instead.
- Send all points in one message to the same sidekick.
- For a failing acceptance command, quote the command and the tail of the
  output from your own run.
- Restate nothing that has not changed. The sidekick still has the brief.
- Do not fix small things yourself on the side. Mixed authorship makes the
  next review harder and spends lead tokens on sidekick work.

## The takeover ladder

Per sub-goal:

| Round | What happened | What the lead does |
|---|---|---|
| 1 | Definition of done not met | Re-brief with concrete feedback. |
| 2 | Still not met | Re-brief with a narrower target, or simpler alternatives in order: "try A, then B; keep the first that passes." |
| 3 | Still not met, or the same error appears twice in a row | Take this sub-goal back. Do it yourself, then return to delegating the rest. |

Skip the ladder and take over at once when:

- the sidekick says it is blocked or out of its depth (when it is blocked on
  a decision, make the decision and re-brief instead: the work stays
  delegated);
- the next step is destructive, security-sensitive or needs the user's approval;
- the sidekick's context is clearly confused (it argues with the brief,
  repeats itself, or reports changes that are not in the tree). In that case
  you may instead start a fresh sidekick with a rewritten brief, once.

When you take over, take over a *sub-goal*, not the whole task. Keep what the
sidekick did that is correct.

After the handoff limit (default 6) without convergence, stop. Tell the user
what is done, what is not, and what you would try next. A loop that is not
converging is a planning problem, and more handoffs will not fix it.

## Where these numbers come from

The shape of the ladder follows what Cognition published about Devin Fusion:
the lead always reviews, sends work back rather than rewriting it, uses
"simpler alternatives in order" on a second attempt, and takes control when the
sidekick is out of its depth; a typical run has about three handoffs. The exact
thresholds here (two re-briefs, six handoffs) are this skill's own starting
values. They are not published figures. The same goes for the keepalive
numbers in `SKILL.md` section 7, which are derived from each provider's
documented cache lifetime and prices. Tune them in `settings.md` once you
have a few real runs to look at.
