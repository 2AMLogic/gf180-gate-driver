# Work Plan

This is a generated roadmap of the current GitHub label state, maintained
automatically by the Guide role's document maintenance phase. Everything
between the markers below is machine-generated and overwritten wholesale on
each update; do not hand-edit that region.

<!-- guide:plan-body:start -->
_Generated: 2026-12-02T20:23:23Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

Judge-approved PRs under a hold (`loom:blocked` or `loom:operator`) — a human merge decision, or the prerequisite shown, is missing.

- **#618**: fix: wire loom-daemon secret-scan into pinned guard-loom-workflow.sh *(held: champion merge-risk hold)*
- **#619**: fix: guard installed Loom files against Edit, Write, and Bash writes *(held: champion critical-file hold)*
- **#626**: fix(guard): defer a Stop to an active roll-pause in the pinned subagent guard *(held: champion merge-risk hold)*
- **#628**: chore(hooks): route settings.json hook wirings through hook-wiring.sh *(held: champion merge-risk hold)*
- **#642**: chore(loom): resync installed Loom to v0.20.70 *(held: champion merge-risk hold)*

## Very Important

`loom:very-important` (one counts per workspace); every stage takes these first.

- **#557**: T1 item 7: re-run klt pex on a current klt and attribute the layout-induced stretch sink-current miss (ss / 27 C, 0.9996 A vs >= 1 A)

## Important

`loom:important`; taken before unlabelled work.

- **#370**: Track the gap to T1 sim-validated / bronze (graded: 8 of 11, items 5-7 open)

## Ready

Human-approved issues (`loom:issue`) ready for implementation — excluding held (`loom:blocked`/`loom:operator`/`loom:frozen`), `loom:building`, and issues with an open linked PR (native admission `OPEN_PR`; listed under Issues with Open PRs).

- **#557**: T1 item 7: re-run klt pex on a current klt and attribute the layout-induced stretch sink-current miss (ss / 27 C, 0.9996 A vs >= 1 A)

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

_None._

## In Progress

Issues currently being built (`loom:building`).

- **#616**: guard-loom-workflow.sh fork has no secret-scan wiring, and the suite that would catch it is not in CI
- **#617**: Pinned guard-worktree-paths.sh / guard-loom-workflow.sh forks lack the #7995 installed-file-write block (test-guard-installed-file-writes.sh: 23 FAIL)
- **#621**: test-hook-wiring.sh fails 38/47: .claude/settings.json PreToolUse guards are not routed through hook-wiring.sh
- **#622**: Pinned guard-background-subagents.sh never defers a Stop to an active roll-pause (test-roll-pause.sh 17/18)

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

_None._

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides).

- **#618**: fix: wire loom-daemon secret-scan into pinned guard-loom-workflow.sh — closes #616 *(held: champion merge-risk hold)*
- **#619**: fix: guard installed Loom files against Edit, Write, and Bash writes — closes #617 *(held: champion critical-file hold)*
- **#626**: fix(guard): defer a Stop to an active roll-pause in the pinned subagent guard — closes #622 *(held: champion merge-risk hold)*
- **#628**: chore(hooks): route settings.json hook wirings through hook-wiring.sh — closes #621 *(held: champion merge-risk hold)*
- **#642**: chore(loom): resync installed Loom to v0.20.70 *(held: champion merge-risk hold)*

## Proposed

Issues carrying `loom:curated`.

- **#616**: guard-loom-workflow.sh fork has no secret-scan wiring, and the suite that would catch it is not in CI *(curated)*
- **#617**: Pinned guard-worktree-paths.sh / guard-loom-workflow.sh forks lack the #7995 installed-file-write block (test-guard-installed-file-writes.sh: 23 FAIL) *(curated)*
- **#621**: test-hook-wiring.sh fails 38/47: .claude/settings.json PreToolUse guards are not routed through hook-wiring.sh *(curated)*
- **#622**: Pinned guard-background-subagents.sh never defers a Stop to an active roll-pause (test-roll-pause.sh 17/18) *(curated)*

## Proposed (Architect / Hermit)

- **#570**: Let pip resolve the pinned signoff grader’s dependencies *(hermit)* *(held)*

## Epics

_None._

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 5 |
| Very important | 1 |
| Important | 1 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 1 |
| In Progress (`loom:building`) | 4 |
| Held, no other bucket | 2 |
| PRs awaiting review | 0 |
| Approved PRs awaiting merge | 5 |
| Curated | 4 |
| Architect / Hermit proposals | 1 |
| Active epics | 0 |
<!-- guide:plan-body:end -->
