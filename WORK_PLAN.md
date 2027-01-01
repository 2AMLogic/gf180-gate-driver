# Work Plan

Guide generates this backlog snapshot from GitHub labels. The generated
section is replaced on each update. For project milestones and design
priorities, see the [roadmap](docs/ROADMAP.md).

<!-- guide:plan-body:start -->
_Generated: 2027-01-01T13:21:53Z (snapshot; compare against live labels)_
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
- **#2296**: Cut a tagged release with layout renders and signoff files (Bronze requirement) *(held)*

## Ready

Human-approved issues (`loom:issue`) ready for implementation — excluding held (`loom:blocked`/`loom:operator`/`loom:frozen`), `loom:building`, and issues with an open linked PR (native admission `OPEN_PR`; listed under Issues with Open PRs).

- **#2344**: Reuse the IN_DRV verdict margin in the mismatch report’s findings
- **#2352**: Reuse the startup deck check to catch a wrong DUT in UVLO response tests
- **#2353**: Reuse the UVLO hold-window check across all four brownout requests
- **#2354**: Build UVLO ramp energy from the measured power row and its time window

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

_None._

## In Progress

Issues currently being built (`loom:building`).

- **#1206**: layout: 403 tap pads are under the DF.9 minimum COMP area and the stream DBU is 0.0005 um in gate_driver_core
- **#2335**: Set the 5 V dead-init stop without wrapping _deadinit
- **#2337**: Check UVLO hold probes directly instead of rewriting both requests
- **#2339**: Share the PVT record fixture so the retired keyword test exercises a complete call
- **#2342**: Group each manifest’s edits in EditedManifestSandbox
- **#2345**: Simplify the item 5 hysteresis tests to catch changes to the width formulas
- **#2346**: Remove the row-name lookup from UVLO guaranteed-off grading
- **#2348**: Normalize each MV FET current once for the Idsat and Ioff report rows
- **#2349**: Rebind FALLING_EDGE in the release-crossing test so comments cannot break it

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

_None._

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides), and PRs marked `*(draft: not queued)*` are drafts the Champion queue skips.

_None._

## Proposed

Issues carrying `loom:curated`.

- **#1206**: layout: 403 tap pads are under the DF.9 minimum COMP area and the stream DBU is 0.0005 um in gate_driver_core *(curated)*

## Proposed (Architect / Hermit)

- **#1500**: Drop the klt binary parameter from put_files *(hermit)* *(held)*
- **#1527**: Keep only numeric UVLO thresholds in the cold-lockout trip cache *(hermit)* *(held)*
- **#1530**: Remove the unused device-runner progress callback *(hermit)* *(held)*
- **#1571**: Drop the unused falling-edge mode from first_crossing after UVLO runner retirement *(hermit)* *(held)*
- **#1652**: Require the ramp end in the UVLO trip timing formatter *(hermit)* *(held)*
- **#1701**: Require an explicit reference verdict in mismatch campaign grading *(hermit)* *(held)*
- **#1721**: Stop staging the unused slow-from-stretch extracted deck *(hermit)* *(held)*
- **#1723**: Drop the control_seed_offset parameter that no mismatch campaign overrides *(hermit)* *(held)*
- **#1753**: Call the shared deck runner directly from both device point callbacks *(hermit)* *(held)*
- **#1826**: Use report.write_corner_log directly in mismatch campaigns *(hermit)* *(held)*
- **#1830**: Keep Git provenance local to campaign.start_run *(hermit)* *(held)*
- **#1844**: Drop the unused cwd override from layout run_klt_json *(hermit)* *(held)*
- **#1889**: Drop the test-only SHA override from layout record allocation *(hermit)* *(held)*
- **#1898**: Return ordered simulation results without a second filtering pass *(hermit)* *(held)*
- **#1936**: Remove the historical SUBSTRATE_NET constant from the LVS reference generator *(hermit)* *(held)*
- **#1973**: Keep taper reductions local and retire the mismatch outcome class hook *(hermit)* *(held)*
- **#2025**: Use the existing artifact-writer test seam for layout signoff *(hermit)* *(held)*
- **#2031**: Should the harness retain the campaign.sigfig compatibility name from #640? *(hermit)* *(held)*
- **#2033**: Use the recorded PWL for the UVLO brownout edge *(hermit)* *(held)*
- **#2054**: Pass the ordered PVT grid directly to run_mismatch_main *(hermit)* *(held)*
- **#2190**: Declare --reference in the LVS runner and drop the shared extraction parser switch *(hermit)* *(held)*
- **#2209**: Remove the obsolete temps keyword from the UVLO request builder *(hermit)* *(held)*
- **#2320**: Remove the klt 0.2.0 merged-ground path from the extracted DUT generator *(hermit)* *(held)*
- **#2323**: Retire the one-time cold-lockout replay script and its tests *(hermit)* *(held)*
- **#2336**: Retire the one-time sink-current attribution generator and its tests *(hermit)* *(held)*
- **#2343**: Retire the December UVLO clamp replay generator and its tests *(hermit)* *(held)*
- **#2350**: Retire the one-time rail-history generator, its table script and their tests *(hermit)* *(held)*
- **#2351**: Check for missing logic-rail readings once, in validate_report *(hermit)* *(held)*

## Epics

_None._

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 0 |
| Very important | 0 |
| Important | 3 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 4 |
| In Progress (`loom:building`) | 9 |
| Held, no other bucket | 2 |
| PRs awaiting review | 0 |
| Approved PRs awaiting merge | 0 |
| Curated | 1 |
| Architect / Hermit proposals | 28 |
| Active epics | 0 |
<!-- guide:plan-body:end -->
