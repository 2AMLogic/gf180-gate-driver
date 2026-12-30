# Work Plan

Guide generates this backlog snapshot from GitHub labels. The generated
section is replaced on each update. For project milestones and design
priorities, see the [roadmap](docs/ROADMAP.md).

<!-- guide:plan-body:start -->
_Generated: 2026-12-30T03:28:47Z (snapshot; compare against live labels)_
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

_None._

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

_None._

## In Progress

Issues currently being built (`loom:building`).

- **#1206**: layout: 403 tap pads are under the DF.9 minimum COMP area and the stream DBU is 0.0005 um in gate_driver_core
- **#1520**: Keep nominal and shared-ground package requests in sync
- **#1526**: Return the DRC payload from run_drc instead of the DrcRecord wrapper
- **#1535**: Unify skipped-reference disclosure and verdict diagnostics
- **#1555**: Inline the single-use divider crossing measurement in candidate_response
- **#1559**: Count MOS fingers directly when folding the extracted DUT

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

- **#1547**: Keep nominal and shared-ground package requests in sync
- **#1562**: Count MOS fingers directly when folding the extracted DUT

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides), and PRs marked `*(draft: not queued)*` are drafts the Champion queue skips.

- **#1545**: refactor(sim): unify skipped-reference disclosure and verdict diagnostics — closes #1535
- **#1551**: Return the DRC payload from run_drc instead of the DrcRecord wrapper — closes #1526
- **#1565**: Inline the single-use divider crossing measurement in candidate_response — closes #1555

## Proposed

Issues carrying `loom:curated`.

- **#1206**: layout: 403 tap pads are under the DF.9 minimum COMP area and the stream DBU is 0.0005 um in gate_driver_core *(curated)*

## Proposed (Architect / Hermit)

- **#570**: Let pip resolve the pinned signoff grader’s dependencies *(hermit)* *(held)*
- **#1431**: Build UVLO startup case pairs without a callback table *(hermit)* *(held)*
- **#1500**: Drop the klt binary parameter from put_files *(hermit)* *(held)*
- **#1527**: Keep only numeric UVLO thresholds in the cold-lockout trip cache *(hermit)* *(held)*
- **#1530**: Remove the unused device-runner progress callback *(hermit)* *(held)*
- **#1563**: Use one item-10 verdict helper for both attestation manifests *(hermit)*
- **#1564**: Simplify the RonW mismatch fixture by binding _point_result directly *(hermit)*
- **#1566**: Call point_sigma_summary directly in the INB mismatch runner and drop claim_sigma_summary *(hermit)*
- **#1567**: Collect LVS reference pins while emitting MOS terminals *(hermit)*

## Epics

_None._

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 0 |
| Very important | 0 |
| Important | 2 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 0 |
| In Progress (`loom:building`) | 6 |
| Held, no other bucket | 2 |
| PRs awaiting review | 2 |
| Approved PRs awaiting merge | 3 |
| Curated | 1 |
| Architect / Hermit proposals | 9 |
| Active epics | 0 |
<!-- guide:plan-body:end -->
