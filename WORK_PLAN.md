# Work Plan

Guide generates this backlog snapshot from GitHub labels. The generated
section is replaced on each update. For project milestones and design
priorities, see the [roadmap](docs/ROADMAP.md).

<!-- guide:plan-body:start -->
_Generated: 2026-12-30T01:16:14Z (snapshot; compare against live labels)_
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
- **#1496**: Compute IN_DRV narrative standard deviations once
- **#1497**: Remove the unused subprocess import left in test_check_tier_report.py by the item-10 test split
- **#1498**: Use the shared entry-point loader in the two DRC and negative-control test modules
- **#1502**: Use the logic-rail generator’s case order in the report renderer
- **#1506**: Call the ground-rail isolation verdict directly from the layout checker
- **#1507**: Render the gated DUT once per UVLO override generation
- **#1508**: Write mismatch control and sample CSV rows in one loop
- **#1517**: Inline the single-use taper sigma wrapper in build_record_body

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

- **#1510**: Write mismatch control and sample CSV rows in one loop
- **#1511**: Use the shared entry-point loader in the DRC and negative-control tests
- **#1515**: Use the generator’s case order in logic-rail reports
- **#1516**: Call the ground-rail isolation verdict directly from the layout checker
- **#1524**: sim: compute IN_DRV narrative standard deviations once
- **#1528**: Inline the single-use taper sigma wrapper in build_record_body

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides), and PRs marked `*(draft: not queued)*` are drafts the Champion queue skips.

- **#1509**: signoff: remove unused subprocess import from test_check_tier_report.py — closes #1497
- **#1514**: Render the gated DUT once per UVLO override generation — closes #1507

## Proposed

Issues carrying `loom:curated`.

- **#1206**: layout: 403 tap pads are under the DF.9 minimum COMP area and the stream DBU is 0.0005 um in gate_driver_core *(curated)*
- **#1496**: Compute IN_DRV narrative standard deviations once *(curated)*

## Proposed (Architect / Hermit)

- **#570**: Let pip resolve the pinned signoff grader’s dependencies *(hermit)* *(held)*
- **#1431**: Build UVLO startup case pairs without a callback table *(hermit)* *(held)*
- **#1496**: Compute IN_DRV narrative standard deviations once *(hermit)*
- **#1500**: Drop the klt binary parameter from put_files *(hermit)* *(held)*
- **#1518**: Share the temporary-directory setUp across the four klt_report test classes *(hermit)*
- **#1520**: Keep nominal and shared-ground package requests in sync *(hermit)*
- **#1521**: Drop the stride override from sample_seed *(hermit)*
- **#1522**: Drop unused I–V table copies from device characterization results *(hermit)*
- **#1523**: Remove the unreachable ngspice error-prefix fallback *(hermit)*
- **#1525**: Store only validated manifests in the artifact verifier *(hermit)*
- **#1526**: Return the DRC payload from run_drc instead of the DrcRecord wrapper *(hermit)*
- **#1527**: Keep only numeric UVLO thresholds in the cold-lockout trip cache *(hermit)*

## Epics

_None._

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 0 |
| Very important | 0 |
| Important | 2 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 1 |
| In Progress (`loom:building`) | 9 |
| Held, no other bucket | 2 |
| PRs awaiting review | 6 |
| Approved PRs awaiting merge | 2 |
| Curated | 2 |
| Architect / Hermit proposals | 12 |
| Active epics | 0 |
<!-- guide:plan-body:end -->
