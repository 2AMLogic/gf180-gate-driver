# Work Plan

Guide generates this backlog snapshot from GitHub labels. The generated
section is replaced on each update. For project milestones and design
priorities, see the [roadmap](docs/ROADMAP.md).

<!-- guide:plan-body:start -->
_Generated: 2026-12-07T04:47:41Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

Judge-approved PRs under a hold (`loom:blocked` or `loom:operator`) — a human merge decision, or the prerequisite shown, is missing.

- **#707**: chore(loom): resync installed Loom to v0.20.99 *(held: champion merge-risk hold)*

## Very Important

`loom:very-important` (one counts per workspace); every stage takes these first.

_None._

## Important

`loom:important`; taken before unlabelled work.

- **#370**: Track the gap to T1 sim-validated / bronze (graded: 8 of 11, items 5-7 open)
- **#721**: Read the schematic item-5 and PEX drive request bounds from the with-UVLO tb.json instead of re-typing them (extend #686 beyond the post-layout generators) *(held)*

## Ready

Human-approved issues (`loom:issue`) ready for implementation — excluding held (`loom:blocked`/`loom:operator`/`loom:frozen`), `loom:building`, and issues with an open linked PR (native admission `OPEN_PR`; listed under Issues with Open PRs).

_None._

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

_None._

## In Progress

Issues currently being built (`loom:building`).

- **#702**: Link the root README to the graded signoff items and remove the stale breakdown
- **#718**: Derive the request-generator output list in sim/test_gen_requests.py from the tree instead of hand-listing 39 request files
- **#719**: Use a bounded JSON diff for signoff report drift

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

- **#712**: docs: link the README signoff bullet to the graded item table *(held)*
- **#716**: chore(loom): resync installed Loom to v0.20.101
- **#724**: test(sim): derive request-generator outputs from the tracked tree

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides).

- **#707**: chore(loom): resync installed Loom to v0.20.99 *(held: champion merge-risk hold)*
- **#722**: feat(signoff): report tier-report drift as a bounded JSON diff — closes #719

## Proposed

Issues carrying `loom:curated`.

- **#662**: Remove the hardcoded slow/cold finding from new UVLO trip reports *(curated)* *(held)*
- **#670**: Drop the fixed simulator-version conclusion from IN_DRV mismatch reports *(curated)* *(held)*
- **#702**: Link the root README to the graded signoff items and remove the stale breakdown *(curated)*
- **#709**: Run tracked tests via run_tests.py in CI and retire lint step 5/5 *(curated)* *(held)*

## Proposed (Architect / Hermit)

- **#570**: Let pip resolve the pinned signoff grader’s dependencies *(hermit)* *(held)*
- **#717**: Run the .loom/hooks/tests suites by glob with a skip list and retire the partition checker *(hermit)* *(held)*
- **#725**: Drop the fixed "inside the bound" clause from the inb, taper and IN_DRV mismatch verdict lines *(hermit)*

## Epics

_None._

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 1 |
| Very important | 0 |
| Important | 2 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 0 |
| In Progress (`loom:building`) | 3 |
| Held, no other bucket | 2 |
| PRs awaiting review | 3 |
| Approved PRs awaiting merge | 2 |
| Curated | 4 |
| Architect / Hermit proposals | 3 |
| Active epics | 0 |
<!-- guide:plan-body:end -->
