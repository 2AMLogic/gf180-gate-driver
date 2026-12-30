# Work Plan

Guide generates this backlog snapshot from GitHub labels. The generated
section is replaced on each update. For project milestones and design
priorities, see the [roadmap](docs/ROADMAP.md).

<!-- guide:plan-body:start -->
_Generated: 2026-12-30T15:41:53Z (snapshot; compare against live labels)_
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
- **#1785**: Remove the unread lockout flag from Challenge 5 point summaries

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

_None._

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides), and PRs marked `*(draft: not queued)*` are drafts the Champion queue skips.

- **#1798**: Remove the unread lockout flag from Challenge 5 point summaries — closes #1785

## Proposed

Issues carrying `loom:curated`.

- **#1206**: layout: 403 tap pads are under the DF.9 minimum COMP area and the stream DBU is 0.0005 um in gate_driver_core *(curated)*

## Proposed (Architect / Hermit)

- **#570**: Let pip resolve the pinned signoff grader’s dependencies *(hermit)* *(held)*
- **#1431**: Build UVLO startup case pairs without a callback table *(hermit)* *(held)*
- **#1500**: Drop the klt binary parameter from put_files *(hermit)* *(held)*
- **#1527**: Keep only numeric UVLO thresholds in the cold-lockout trip cache *(hermit)* *(held)*
- **#1530**: Remove the unused device-runner progress callback *(hermit)* *(held)*
- **#1571**: Drop the unused falling-edge mode from first_crossing after UVLO runner retirement *(hermit)* *(held)*
- **#1652**: Require the ramp end in the UVLO trip timing formatter *(hermit)* *(held)*
- **#1701**: Require an explicit reference verdict in mismatch campaign grading *(hermit)* *(held)*
- **#1721**: Stop staging the unused slow-from-stretch extracted deck *(hermit)* *(held)*
- **#1723**: Drop the control_seed_offset parameter that no mismatch campaign overrides *(hermit)* *(held)*
- **#1753**: Call the shared deck runner directly from both device point callbacks *(hermit)* *(held)*
- **#1800**: Generate UVLO closure staircase measurement pairs from their shared windows *(hermit)*
- **#1801**: Require explicit rail tolerance in supply_points *(hermit)*
- **#1802**: Share the UVLO hold bench’s current and power measurement definitions *(hermit)*
- **#1803**: Inline the evidence lint CLI’s single-use default_root helper *(hermit)*
- **#1804**: Append Challenge 5 pin crossings directly to the check request *(hermit)*
- **#1805**: Build both UVLO mismatch diagnostics from one trip request *(hermit)*

## Epics

_None._

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 0 |
| Very important | 0 |
| Important | 2 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 0 |
| In Progress (`loom:building`) | 2 |
| Held, no other bucket | 2 |
| PRs awaiting review | 0 |
| Approved PRs awaiting merge | 1 |
| Curated | 1 |
| Architect / Hermit proposals | 16 |
| Active epics | 0 |
<!-- guide:plan-body:end -->
