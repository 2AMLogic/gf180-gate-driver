# Work Plan

Guide generates this backlog snapshot from GitHub labels. The generated
section is replaced on each update. For project milestones and design
priorities, see the [roadmap](docs/ROADMAP.md).

<!-- guide:plan-body:start -->
_Generated: 2026-12-22T02:44:17Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

Judge-approved PRs under a hold (`loom:blocked` or `loom:operator`) — a human merge decision, or the prerequisite shown, is missing.

- **#1165**: Bump Repo Skills 0.29.20 -> 0.29.29 *(held: champion merge-risk hold)*
- **#1238**: docs(spec): record HV-device withstand ledger, closing §7's question *(held: champion ratification hold)*
- **#1259**: docs(spec): draft record for the unmet UVLO guaranteed-off window *(held: champion ratification hold)*

## Very Important

`loom:very-important` (one counts per workspace); every stage takes these first.

- **#1227**: Measure the full driver's lockout state with the drive rail ramped to each grid point

## Important

`loom:important`; taken before unlabelled work.

- **#370**: Track the gap to T1 sim-validated / bronze (graded: 9 of 11, items 5 and 7 open)
- **#1184**: Probe the extracted UVLO clamp at the failing 27 °C low-line corner *(held)*
- **#1196**: Verify the full driver's guaranteed-off behavior just below 3.3 V
- **#1205**: layout: the 271 P+ poly resistor units violate PRES.1, PRES.5, PRES.6 and PP.9 in gate_driver_core
- **#1206**: layout: 403 tap pads are under the DF.9 minimum COMP area and the stream DBU is 0.0005 um in gate_driver_core
- **#1219**: Measure the UVLO reference's mismatch with its core current mirror resized
- **#1225**: Measure a UVLO override that gates the pre-driver instead of overpowering the output stage
- **#1257**: Decide what the UVLO guaranteed-off window is, now that 3.3 V has a counterexample
- **#1260**: Grade input transfer evidence and scope the measured receiver hysteresis shortfall

## Ready

Human-approved issues (`loom:issue`) ready for implementation — excluding held (`loom:blocked`/`loom:operator`/`loom:frozen`), `loom:building`, and issues with an open linked PR (native admission `OPEN_PR`; listed under Issues with Open PRs).

- **#1263**: Correct three study-3 statements in the UVLO reference study README that disagree with their own evidence

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

_None._

## In Progress

Issues currently being built (`loom:building`).

- **#1194**: Record the HV-device withstand ledger and close spec §7's open ceiling question in a decision record
- **#1196**: Verify the full driver's guaranteed-off behavior just below 3.3 V
- **#1205**: layout: the 271 P+ poly resistor units violate PRES.1, PRES.5, PRES.6 and PP.9 in gate_driver_core
- **#1206**: layout: 403 tap pads are under the DF.9 minimum COMP area and the stream DBU is 0.0005 um in gate_driver_core
- **#1217**: Chipalooza brief: peak-current and taper-node rows still cite the superseded August Challenge-rail record
- **#1219**: Measure the UVLO reference's mismatch with its core current mirror resized
- **#1225**: Measure a UVLO override that gates the pre-driver instead of overpowering the output stage
- **#1227**: Measure the full driver's lockout state with the drive rail ramped to each grid point
- **#1257**: Decide what the UVLO guaranteed-off window is, now that 3.3 V has a counterexample
- **#1260**: Grade input transfer evidence and scope the measured receiver hysteresis shortfall
- **#1278**: Generate UVLO mismatch campaigns from the shared trip request
- **#1279**: Generate UVLO startup decks from the shared trip boundary

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

- **#1252**: feat(sim): measure a gated pre-driver against the dominant UVLO clamp
- **#1267**: feat(signoff): bind the input rows of item 5 to graded evidence
- **#1282**: refactor(sim): render UVLO startup decks from shared trip boundary

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides).

- **#1165**: Bump Repo Skills 0.29.20 -> 0.29.29 *(held: champion merge-risk hold)*
- **#1238**: docs(spec): record HV-device withstand ledger, closing §7's question — closes #1194 *(held: champion ratification hold)*
- **#1259**: docs(spec): draft record for the unmet UVLO guaranteed-off window — closes #1257 *(held: champion ratification hold)*

## Proposed

Issues carrying `loom:curated`.

- **#1205**: layout: the 271 P+ poly resistor units violate PRES.1, PRES.5, PRES.6 and PP.9 in gate_driver_core *(curated)*
- **#1206**: layout: 403 tap pads are under the DF.9 minimum COMP area and the stream DBU is 0.0005 um in gate_driver_core *(curated)*
- **#1217**: Chipalooza brief: peak-current and taper-node rows still cite the superseded August Challenge-rail record *(curated)*
- **#1257**: Decide what the UVLO guaranteed-off window is, now that 3.3 V has a counterexample *(curated)*
- **#1260**: Grade input transfer evidence and scope the measured receiver hysteresis shortfall *(curated)*
- **#1263**: Correct three study-3 statements in the UVLO reference study README that disagree with their own evidence *(curated)*

## Proposed (Architect / Hermit)

- **#570**: Let pip resolve the pinned signoff grader’s dependencies *(hermit)* *(held)*
- **#854**: Run layout provenance regression tests once in CI *(hermit)* *(held)*
- **#927**: Run item-10 attestation regressions through an explicit grader command *(hermit)* *(held)*
- **#1266**: Split sim/test_gen_requests.py (9,379 lines) into per-area test modules *(hermit)* *(held)*
- **#1284**: Retire the standalone UVLO trip runner in favour of the klt sim requests *(hermit)* *(held)*

## Epics

_None._

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 3 |
| Very important | 1 |
| Important | 9 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 1 |
| In Progress (`loom:building`) | 12 |
| Held, no other bucket | 3 |
| PRs awaiting review | 3 |
| Approved PRs awaiting merge | 3 |
| Curated | 6 |
| Architect / Hermit proposals | 5 |
| Active epics | 0 |
<!-- guide:plan-body:end -->
