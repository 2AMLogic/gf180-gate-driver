# Work Plan

Guide generates this backlog snapshot from GitHub labels. The generated
section is replaced on each update. For project milestones and design
priorities, see the [roadmap](docs/ROADMAP.md).

<!-- guide:plan-body:start -->
_Generated: 2026-12-31T18:44:33Z (snapshot; compare against live labels)_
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
- **#2228**: Share Git index discovery between the test runner and generator fixtures
- **#2229**: Accumulate extracted MOS facts without the intermediate record
- **#2230**: Reuse the signoff path resolver for PEX testbench inputs
- **#2231**: Use the UVLO hold duration for the final IN-high averaging window
- **#2233**: Share Challenge 5 crossing identities between the request and timing report
- **#2242**: Let build_grid own the per-point supply copies in mismatch campaigns
- **#2243**: Keep only parsed envelope citations in loaded simulation records
- **#2244**: Restore the scratch workflow and README in the item-10 cases that edit them

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

- **#2246**: refactor(sim): let build_grid own per-point supply copies
- **#2247**: Keep only parsed envelope citations in loaded simulation records

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides), and PRs marked `*(draft: not queued)*` are drafts the Champion queue skips.

- **#2235**: Share Git index discovery between the test runner and generator fixtures — closes #2228
- **#2236**: Accumulate extracted MOS facts without the intermediate record — closes #2229
- **#2238**: Reuse the signoff path resolver for PEX testbench inputs — closes #2230
- **#2240**: End the final UVLO high window at the hold duration — closes #2231
- **#2241**: Share Challenge 5 pin crossings between request and timing report — closes #2233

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
- **#2245**: Apply each UVLO override card edit before finding the next card *(hermit)*

## Epics

_None._

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 0 |
| Very important | 0 |
| Important | 2 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 0 |
| In Progress (`loom:building`) | 9 |
| Held, no other bucket | 2 |
| PRs awaiting review | 2 |
| Approved PRs awaiting merge | 5 |
| Curated | 1 |
| Architect / Hermit proposals | 23 |
| Active epics | 0 |
<!-- guide:plan-body:end -->
