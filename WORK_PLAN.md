# Work Plan

Guide generates this backlog snapshot from GitHub labels. The generated
section is replaced on each update. For project milestones and design
priorities, see the [roadmap](docs/ROADMAP.md).

<!-- guide:plan-body:start -->
_Generated: 2026-12-31T04:46:41Z (snapshot; compare against live labels)_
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

- **#1206**: layout: 403 tap pads are under the DF.9 minimum COMP area and the stream DBU is 0.0005 um in gate_driver_core
- **#2008**: Reuse probe variances in the UVLO trip-budget replay
- **#2010**: Mark slow-ramp eligibility on each rail-history point
- **#2022**: Derive folded-array placement from its compose blocks
- **#2023**: Make the December PEX replay digest check compare supplied hashes only
- **#2024**: Require explicit chain-head status in evidence-record validation
- **#2027**: Render simulation record rows directly from PointResult
- **#2028**: Derive device corner IDs once in campaign.run_device_main
- **#2029**: Count failed mismatch runs without copying sample lists
- **#2030**: Return only the artifact verification status from verify_entry
- **#2032**: Reuse the checked deck names in the generator byte comparison
- **#2034**: Read component shape counts with one lookup
- **#2035**: Index oxide-safety let definitions once per request

## PRs Awaiting Review

- **#2040**: Read component shape counts with one lookup — closes #2034
- **#2041**: Index oxide-safety let definitions once per request — closes #2035
- **#2042**: Reuse probe variances in the UVLO trip-budget replay — closes #2008
- **#2043**: Require explicit chain-head status in evidence-record validation — closes #2024
- **#2045**: Count mismatch failures without copying sample lists — closes #2029
- **#2047**: Require an explicit digest for PEX replay checks — closes #2023
- **#2048**: Render simulation record rows directly from PointResult — closes #2027
- **#2049**: Derive device corner IDs in the shared campaign driver — closes #2028

## Approved (Awaiting Merge)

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
- **#2044**: Compare normalized drive measurements directly in the manifest edit test *(hermit)*
- **#2046**: Use one PDK discovery loop for parent roots *(hermit)*

## Epics

_None._

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 0 |
| Very important | 0 |
| Important | 2 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 0 |
| In Progress (`loom:building`) | 13 |
| Held, no other bucket | 2 |
| PRs awaiting review | 8 |
| Approved PRs awaiting merge | 0 |
| Curated | 1 |
| Architect / Hermit proposals | 21 |
| Active epics | 0 |
<!-- guide:plan-body:end -->
