# Work Plan

Guide generates this backlog snapshot from GitHub labels. The generated
section is replaced on each update. For project milestones and design
priorities, see the [roadmap](docs/ROADMAP.md).

<!-- guide:plan-body:start -->
_Generated: 2026-12-21T22:59:46Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

Judge-approved PRs under a hold (`loom:blocked` or `loom:operator`) — a human merge decision, or the prerequisite shown, is missing.

- **#1165**: Bump Repo Skills 0.29.20 -> 0.29.29 *(held: champion merge-risk hold)*

## Very Important

`loom:very-important` (one counts per workspace); every stage takes these first.

- **#1227**: Measure the full driver's lockout state with the drive rail ramped to each grid point

## Important

`loom:important`; taken before unlabelled work.

- **#370**: Track the gap to T1 sim-validated / bronze (graded: 9 of 11, items 5 and 7 open)
- **#1183**: Measure how input-pair area affects UVLO reference mismatch
- **#1184**: Probe the extracted UVLO clamp at the failing 27 °C low-line corner *(held)*
- **#1196**: Verify the full driver's guaranteed-off behavior just below 3.3 V
- **#1201**: Measure the UVLO reference candidate's trip placement and the mismatch it leaves room for
- **#1202**: Measure the UVLO reference candidate's lockout response time at the 15 corners
- **#1204**: layout: Dualgate does not enclose DNWELL (DV.1) and the P+ guard ring is 1.5 um from DNWELL (DF.18) in gate_driver_core
- **#1205**: layout: the 271 P+ poly resistor units violate PRES.1, PRES.5, PRES.6 and PP.9 in gate_driver_core *(held)*
- **#1206**: layout: 403 tap pads are under the DF.9 minimum COMP area and the stream DBU is 0.0005 um in gate_driver_core
- **#1219**: Measure the UVLO reference's mismatch with its core current mirror resized *(held)*
- **#1225**: Measure a UVLO override that gates the pre-driver instead of overpowering the output stage
- **#1234**: Re-measure the UVLO reference candidate with the high-sheet resistor gf180mcuD can build *(held)*

## Ready

Human-approved issues (`loom:issue`) ready for implementation — excluding held (`loom:blocked`/`loom:operator`/`loom:frozen`), `loom:building`, and issues with an open linked PR (native admission `OPEN_PR`; listed under Issues with Open PRs).

- **#1254**: Use the final UVLO hold windows for the operating-point comparisons

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

_None._

## In Progress

Issues currently being built (`loom:building`).

- **#1183**: Measure how input-pair area affects UVLO reference mismatch
- **#1187**: Share one entry-point sandbox across the ERC, LVS and PEX runner tests
- **#1194**: Record the HV-device withstand ledger and close spec §7's open ceiling question in a decision record
- **#1196**: Verify the full driver's guaranteed-off behavior just below 3.3 V
- **#1197**: Recheck Chipalooza timing at the 45 Challenge rail points using rail-relative crossings
- **#1201**: Measure the UVLO reference candidate's trip placement and the mismatch it leaves room for
- **#1202**: Measure the UVLO reference candidate's lockout response time at the 15 corners
- **#1209**: Demonstrate a weak pull-down for the powered, undriven IN pin
- **#1210**: Measure input switching thresholds against the 330 mV hysteresis target
- **#1224**: Measure the driver with package inductance on the supply, ground and output pins
- **#1225**: Measure a UVLO override that gates the pre-driver instead of overpowering the output stage
- **#1227**: Measure the full driver's lockout state with the drive rail ramped to each grid point

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

- **#1181**: docs: refresh the roadmap to 2026-12-21
- **#1198**: test(layout): share one entry-point sandbox across the runner suites
- **#1218**: docs(chipalooza): restate timing rows from a rail-relative re-run of the 45 Challenge rail points
- **#1220**: feat(sim): add a 200 us UVLO trip grid and record the sigma budget
- **#1230**: feat(sim): measure UVLO trip mismatch with a 25x larger input pair
- **#1231**: test(sim): measure UVLO reference candidates' lockout response time
- **#1246**: test(sim): verify the full driver's guaranteed-off state at 3.2 V
- **#1252**: feat(sim): measure a gated pre-driver against the dominant UVLO clamp

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides).

- **#1165**: Bump Repo Skills 0.29.20 -> 0.29.29 *(held: champion merge-risk hold)*
- **#1238**: docs(spec): record HV-device withstand ledger, closing §7's question — closes #1194
- **#1243**: test(sim): add input transfer-characteristic bench and verdicts — closes #1210

## Proposed

Issues carrying `loom:curated`.

- **#1204**: layout: Dualgate does not enclose DNWELL (DV.1) and the P+ guard ring is 1.5 um from DNWELL (DF.18) in gate_driver_core *(curated)*
- **#1206**: layout: 403 tap pads are under the DF.9 minimum COMP area and the stream DBU is 0.0005 um in gate_driver_core *(curated)*

## Proposed (Architect / Hermit)

- **#1219**: Measure the UVLO reference's mismatch with its core current mirror resized *(architect)* *(held)*
- **#1234**: Re-measure the UVLO reference candidate with the high-sheet resistor gf180mcuD can build *(architect)* *(held)*
- **#570**: Let pip resolve the pinned signoff grader’s dependencies *(hermit)* *(held)*
- **#854**: Run layout provenance regression tests once in CI *(hermit)* *(held)*
- **#927**: Run item-10 attestation regressions through an explicit grader command *(hermit)* *(held)*
- **#1235**: Name the UVLO requests instead of counting them in the generator tests *(hermit)* *(held)*

## Epics

_None._

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 1 |
| Very important | 1 |
| Important | 12 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 1 |
| In Progress (`loom:building`) | 12 |
| Held, no other bucket | 4 |
| PRs awaiting review | 8 |
| Approved PRs awaiting merge | 3 |
| Curated | 2 |
| Architect / Hermit proposals | 6 |
| Active epics | 0 |
<!-- guide:plan-body:end -->
