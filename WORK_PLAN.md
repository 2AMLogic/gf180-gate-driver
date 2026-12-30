# Work Plan

Guide generates this backlog snapshot from GitHub labels. The generated
section is replaced on each update. For project milestones and design
priorities, see the [roadmap](docs/ROADMAP.md).

<!-- guide:plan-body:start -->
_Generated: 2026-12-30T00:34:29Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

Judge-approved PRs under a hold (`loom:blocked` or `loom:operator`) — a human merge decision, or the prerequisite shown, is missing.

_None._

## Very Important

`loom:very-important` (one counts per workspace); every stage takes these first.

_None._

## Important

`loom:important`; taken before unlabelled work.

- **#370**: Track the gap to T1 sim-validated / bronze (graded: 9 of 11, items 5 and 7 open)
- **#1206**: layout: 403 tap pads are under the DF.9 minimum COMP area and the stream DBU is 0.0005 um in gate_driver_core

## Ready

Human-approved issues (`loom:issue`) ready for implementation — excluding held (`loom:blocked`/`loom:operator`/`loom:frozen`), `loom:building`, and issues with an open linked PR (native admission `OPEN_PR`; listed under Issues with Open PRs).

- **#1477**: Derive UVLO closure measurement windows while building the staircase

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

_None._

## In Progress

Issues currently being built (`loom:building`).

- **#1206**: layout: 403 tap pads are under the DF.9 minimum COMP area and the stream DBU is 0.0005 um in gate_driver_core
- **#1495**: Bind the layout sandbox writer with functools.partial in put_over
- **#1496**: Compute IN_DRV narrative standard deviations once
- **#1497**: Remove the unused subprocess import left in test_check_tier_report.py by the item-10 test split
- **#1498**: Use the shared entry-point loader in the two DRC and negative-control test modules
- **#1502**: Use the logic-rail generator’s case order in the report renderer
- **#1504**: Drop the gate_contact and deck keywords that no power_array_folded caller passes
- **#1506**: Call the ground-rail isolation verdict directly from the layout checker
- **#1507**: Render the gated DUT once per UVLO override generation
- **#1508**: Write mismatch control and sample CSV rows in one loop

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

- **#1298**: fix(layout): meet DF.9 on every tap pad and write the GDS at 0.001 um
- **#1509**: signoff: remove unused subprocess import from test_check_tier_report.py
- **#1510**: Write mismatch control and sample CSV rows in one loop
- **#1511**: Use the shared entry-point loader in the DRC and negative-control tests
- **#1512**: Bind the layout sandbox writer with functools.partial
- **#1513**: refactor: drop unused gate_contact and deck keywords from power_array_folded
- **#1514**: Render the gated DUT once per UVLO override generation
- **#1515**: Use the generator’s case order in logic-rail reports
- **#1516**: Call the ground-rail isolation verdict directly from the layout checker

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides), and PRs marked `*(draft: not queued)*` are drafts the Champion queue skips.

_None._

## Proposed

Issues carrying `loom:curated`.

- **#1206**: layout: 403 tap pads are under the DF.9 minimum COMP area and the stream DBU is 0.0005 um in gate_driver_core *(curated)*

## Proposed (Architect / Hermit)

- **#570**: Let pip resolve the pinned signoff grader’s dependencies *(hermit)* *(held)*
- **#1431**: Build UVLO startup case pairs without a callback table *(hermit)* *(held)*
- **#1496**: Compute IN_DRV narrative standard deviations once *(hermit)*
- **#1500**: Drop the klt binary parameter from put_files *(hermit)*
- **#1517**: Inline the single-use taper sigma wrapper in build_record_body *(hermit)*
- **#1518**: Share the temporary-directory setUp across the four klt_report test classes *(hermit)*

## Epics

_None._

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 0 |
| Very important | 0 |
| Important | 2 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 1 |
| In Progress (`loom:building`) | 11 |
| Held, no other bucket | 4 |
| PRs awaiting review | 9 |
| Approved PRs awaiting merge | 0 |
| Curated | 1 |
| Architect / Hermit proposals | 5 |
| Active epics | 0 |
<!-- guide:plan-body:end -->
