# Work Plan

Guide generates this backlog snapshot from GitHub labels. The generated
section is replaced on each update. For project milestones and design
priorities, see the [roadmap](docs/ROADMAP.md).

<!-- guide:plan-body:start -->
_Generated: 2026-12-03T22:24:55Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

Judge-approved PRs under a hold (`loom:blocked` or `loom:operator`) — a human merge decision, or the prerequisite shown, is missing.

_None._

## Very Important

`loom:very-important` (one counts per workspace); every stage takes these first.

- **#557**: T1 item 7: re-run klt pex on a current klt and attribute the layout-induced stretch sink-current miss (ss / 27 C, 0.9996 A vs >= 1 A) *(held)*

## Important

`loom:important`; taken before unlabelled work.

- **#370**: Track the gap to T1 sim-validated / bronze (graded: 8 of 11, items 5-7 open)
- **#672**: Route the item 7 PEX and sink-current runs to a batch submit worker

## Ready

Human-approved issues (`loom:issue`) ready for implementation — excluding held (`loom:blocked`/`loom:operator`/`loom:frozen`), `loom:building`, and issues with an open linked PR (native admission `OPEN_PR`; listed under Issues with Open PRs).

_None._

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

_None._

## In Progress

Issues currently being built (`loom:building`).

- **#621**: test-hook-wiring.sh fails 38/47: .claude/settings.json PreToolUse guards are not routed through hook-wiring.sh
- **#672**: Route the item 7 PEX and sink-current runs to a batch submit worker
- **#681**: Ron·W mismatch report also claims threshold-only mismatch for both 6 V families

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

_None._

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides).

- **#679**: test: record the live fleet submission of attribution control a — closes #672
- **#683**: fix(sim): give Ron·W mismatch reports the per-family 6 V coverage claim — closes #681

## Proposed

Issues carrying `loom:curated`.

- **#557**: T1 item 7: re-run klt pex on a current klt and attribute the layout-induced stretch sink-current miss (ss / 27 C, 0.9996 A vs >= 1 A) *(curated)* *(held)*
- **#621**: test-hook-wiring.sh fails 38/47: .claude/settings.json PreToolUse guards are not routed through hook-wiring.sh *(curated)*
- **#672**: Route the item 7 PEX and sink-current runs to a batch submit worker *(curated)*
- **#681**: Ron·W mismatch report also claims threshold-only mismatch for both 6 V families *(curated)*

## Proposed (Architect / Hermit)

- **#570**: Let pip resolve the pinned signoff grader’s dependencies *(hermit)* *(held)*
- **#662**: Remove the hardcoded slow/cold finding from new UVLO trip reports *(hermit)* *(held)*
- **#670**: Drop the fixed simulator-version conclusion from IN_DRV mismatch reports *(hermit)* *(held)*

## Epics

_None._

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 0 |
| Very important | 1 |
| Important | 2 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 0 |
| In Progress (`loom:building`) | 3 |
| Held, no other bucket | 2 |
| PRs awaiting review | 0 |
| Approved PRs awaiting merge | 2 |
| Curated | 4 |
| Architect / Hermit proposals | 3 |
| Active epics | 0 |
<!-- guide:plan-body:end -->
