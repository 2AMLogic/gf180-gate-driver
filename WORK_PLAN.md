# Work Plan

Guide generates this backlog snapshot from GitHub labels. The generated
section is replaced on each update. For project milestones and design
priorities, see the [roadmap](docs/ROADMAP.md).

<!-- guide:plan-body:start -->
_Generated: 2026-12-21T20:34:40Z (snapshot; compare against live labels)_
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
- **#1204**: layout: Dualgate does not enclose DNWELL (DV.1) and the P+ guard ring is 1.5 um from DNWELL (DF.18) in gate_driver_core *(held)*
- **#1205**: layout: the 271 P+ poly resistor units violate PRES.1, PRES.5, PRES.6 and PP.9 in gate_driver_core *(held)*
- **#1214**: Attribute the UVLO reference candidate's trip sigma to its devices
- **#1215**: Re-derive the UVLO reference candidate's layout cost at resistor widths the PDK runset accepts
- **#1219**: Measure the UVLO reference's mismatch with its core current mirror resized *(held)*
- **#1232**: Declare the ratified input-interface and gate-oxide rows in T1 item 5's row set
- **#1234**: Re-measure the UVLO reference candidate with the high-sheet resistor gf180mcuD can build *(held)*

## Ready

Human-approved issues (`loom:issue`) ready for implementation — excluding held (`loom:blocked`/`loom:operator`/`loom:frozen`), `loom:building`, and issues with an open linked PR (native admission `OPEN_PR`; listed under Issues with Open PRs).

- **#1239**: Reuse the JSON number parser across request comparison tests
- **#1241**: Reuse the empty-output assertion for oxide-safety bound refusals

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

_None._

## In Progress

Issues currently being built (`loom:building`).

- **#1183**: Measure how input-pair area affects UVLO reference mismatch
- **#1187**: Share one entry-point sandbox across the ERC, LVS and PEX runner tests
- **#1189**: Triage the PDK-native DRC runset's findings on the committed layout, medium-voltage rules first
- **#1194**: Record the HV-device withstand ledger and close spec §7's open ceiling question in a decision record
- **#1196**: Verify the full driver's guaranteed-off behavior just below 3.3 V
- **#1197**: Recheck Chipalooza timing at the 45 Challenge rail points using rail-relative crossings
- **#1201**: Measure the UVLO reference candidate's trip placement and the mismatch it leaves room for
- **#1202**: Measure the UVLO reference candidate's lockout response time at the 15 corners
- **#1203**: Point the post-layout klt README generator rows at the builder instead of restating it
- **#1207**: Trim the module docstrings of the UVLO trip and UVLO startup request generators
- **#1208**: Characterize sustained drive-rail current during UVLO lockout
- **#1209**: Demonstrate a weak pull-down for the powered, undriven IN pin
- **#1210**: Measure input switching thresholds against the 330 mV hysteresis target
- **#1214**: Attribute the UVLO reference candidate's trip sigma to its devices
- **#1215**: Re-derive the UVLO reference candidate's layout cost at resistor widths the PDK runset accepts
- **#1224**: Measure the driver with package inductance on the supply, ground and output pins
- **#1226**: Correct three README statements that committed post-layout and layout evidence has superseded
- **#1227**: Measure the full driver's lockout state with the drive rail ramped to each grid point
- **#1232**: Declare the ratified input-interface and gate-oxide rows in T1 item 5's row set

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

- **#1181**: docs: refresh the roadmap to 2026-12-21
- **#1198**: test(layout): share one entry-point sandbox across the runner suites
- **#1211**: feat(layout): record and triage the PDK-native DRC runset
- **#1218**: docs(chipalooza): restate timing rows from a rail-relative re-run of the 45 Challenge rail points
- **#1221**: feat(sim): measure the UVLO trip mismatch budget per device
- **#1229**: docs(sim): link post-layout klt README generator rows to the builder
- **#1230**: feat(sim): measure UVLO trip mismatch with a 25x larger input pair
- **#1240**: feat(signoff): declare input and oxide gap rows for item 5
- **#1242**: test(sim): measure gate-driver logic-rail sequencing at nominal PVT
- **#1243**: test(sim): add input transfer-characteristic bench and verdicts
- **#1244**: feat(sim): measure the gate driver behind per-pin package inductance

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides).

- **#1165**: Bump Repo Skills 0.29.20 -> 0.29.29 *(held: champion merge-risk hold)*
- **#1216**: docs: trim the UVLO trip and startup request generator docstrings — closes #1207
- **#1223**: feat(sim): measure drive-rail current while the UVLO clamp is asserted — closes #1208
- **#1231**: test(sim): measure UVLO reference candidates' lockout response time — closes #1202
- **#1236**: docs: price the UVLO reference layout cost at the node's 1k poly — closes #1215

## Proposed

Issues carrying `loom:curated`.

_None._

## Proposed (Architect / Hermit)

- **#1219**: Measure the UVLO reference's mismatch with its core current mirror resized *(architect)* *(held)*
- **#1225**: Measure a UVLO override that gates the pre-driver instead of overpowering the output stage *(architect)* *(held)*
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
| Important | 13 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 2 |
| In Progress (`loom:building`) | 19 |
| Held, no other bucket | 4 |
| PRs awaiting review | 11 |
| Approved PRs awaiting merge | 5 |
| Curated | 0 |
| Architect / Hermit proposals | 7 |
| Active epics | 0 |
<!-- guide:plan-body:end -->
