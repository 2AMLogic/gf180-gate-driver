# Work Plan

Guide generates this backlog snapshot from GitHub labels. The generated
section is replaced on each update. For project milestones and design
priorities, see the [roadmap](docs/ROADMAP.md).

<!-- guide:plan-body:start -->
_Generated: 2026-12-15T06:15:55Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

Judge-approved PRs under a hold (`loom:blocked` or `loom:operator`) — a human merge decision, or the prerequisite shown, is missing.

- **#828**: chore(loom): resync installed Loom to v0.20.136 *(held: champion merge-risk hold)*

## Very Important

`loom:very-important` (one counts per workspace); every stage takes these first.

_None._

## Important

`loom:important`; taken before unlabelled work.

- **#370**: Track the gap to T1 sim-validated / bronze (graded: 9 of 11, items 5 and 7 open)

## Ready

Human-approved issues (`loom:issue`) ready for implementation — excluding held (`loom:blocked`/`loom:operator`/`loom:frozen`), `loom:building`, and issues with an open linked PR (native admission `OPEN_PR`; listed under Issues with Open PRs).

_None._

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

- **#702**: Link the root README to the graded signoff items and remove the stale breakdown — open PR #712 (held)

## In Progress

Issues currently being built (`loom:building`).

_None._

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

- **#712**: docs: link the README signoff bullet to the graded item table *(held)*

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides).

- **#828**: chore(loom): resync installed Loom to v0.20.136 *(held: champion merge-risk hold)*

## Proposed

Issues carrying `loom:curated`.

- **#702**: Link the root README to the graded signoff items and remove the stale breakdown *(curated)*

## Proposed (Architect / Hermit)

- **#570**: Let pip resolve the pinned signoff grader’s dependencies *(hermit)* *(held)*
- **#824**: Retire post-layout request tests that reject equivalent writer calls *(hermit)* *(held)*
- **#825**: Remove the redundant CI testbench manifest listing check *(hermit)* *(held)*
- **#827**: Stop printing simulator setup instructions on PDK-free runners *(hermit)* *(held)*
- **#832**: Retire schematic-drive request tests that reject equivalent calls to the shared builder *(hermit)* *(held)*
- **#834**: Let hook regression suites handle their own CI skips *(hermit)* *(held)*
- **#835**: Replace UVLO grading-limit source scans with verdict and request checks *(hermit)* *(held)*
- **#839**: Retire the UVLO rail request import-identity test *(hermit)* *(held)*
- **#842**: Retire direct-import assertions for the UVLO sweep axes *(hermit)* *(held)*

## Epics

_None._

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 1 |
| Very important | 0 |
| Important | 1 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 0 |
| In Progress (`loom:building`) | 0 |
| Held, no other bucket | 2 |
| PRs awaiting review | 1 |
| Approved PRs awaiting merge | 1 |
| Curated | 1 |
| Architect / Hermit proposals | 9 |
| Active epics | 0 |
<!-- guide:plan-body:end -->
