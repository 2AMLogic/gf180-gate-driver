# Work Plan

Guide generates this backlog snapshot from GitHub labels. The generated
section is replaced on each update. For project milestones and design
priorities, see the [roadmap](docs/ROADMAP.md).

<!-- guide:plan-body:start -->
_Generated: 2026-12-31T03:04:28Z (snapshot; compare against live labels)_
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
- **#1971**: Read each simulation snapshot input once
- **#1972**: Use one case table for the ERC command regression
- **#1977**: Build the LVS request relative to the file that carries it
- **#1979**: Use the declared UVLO variant source for standalone budget replay
- **#1981**: Share manifest paths between evidence storage and record lint
- **#1984**: Key item 7 projection statuses by leg name instead of position
- **#1985**: Remove the unused digest from scratch generic signoff envelopes
- **#1988**: Read each RonW sample CSV once for draws and baseline
- **#1989**: Reuse the simulation test fixture selector for Challenge 5
- **#1990**: Use one device-class table for T5, T7, and T9 in mk_extracted_dut
- **#1991**: Share the voltage expressions behind package-inductance measurements
- **#1993**: Discover pull-down study test decks from Git
- **#1994**: Share the latch-drift sample schedule with the logic-rail reports
- **#1995**: Read mirror budget comparisons directly from measured trip names
- **#1996**: Strip the bandgap trip header once before the Gate 3 case loop

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

_None._

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides), and PRs marked `*(draft: not queued)*` are drafts the Champion queue skips.

- **#1999**: Build the LVS request relative to the file that carries it
- **#2000**: test(erc): use one case table for the ERC command regression
- **#2001**: fix: hash and render each snapshot source from one read
- **#2004**: test(sim): isolate Challenge 5 fixture lookup from Git overrides
- **#2005**: Key item 7 projection statuses by leg name instead of position
- **#2007**: Discover pull-down study test decks from Git
- **#2009**: refactor(sim): strip the trip header once for Gate 3
- **#2011**: Declare passive device classes once in mk_extracted_dut
- **#2012**: Use the declared UVLO variant source for standalone budget replay
- **#2013**: Read mirror budget comparisons directly from measured trip names
- **#2014**: Share package-inductance measurement expressions
- **#2018**: Share manifest paths between evidence storage and record lint
- **#2019**: refactor(sim): derive latch-drift probes and headings from shared offsets
- **#2020**: Remove the unused digest from scratch generic signoff envelopes
- **#2021**: fix(signoff): read each RonW sample CSV once for draws and baseline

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
- **#1948**: Build UVLO temperature and trip-limit containers directly from their defaults *(hermit)*
- **#1949**: Remove the UVLO override generator’s dependency on the lockout-hold CLI *(hermit)*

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
- **#2008**: Reuse probe variances in the UVLO trip-budget replay *(hermit)*
- **#2010**: Mark slow-ramp eligibility on each rail-history point *(hermit)*
- **#2022**: Derive folded-array placement from its compose blocks *(hermit)*
- **#2023**: Make the December PEX replay digest check compare supplied hashes only *(hermit)*
- **#2024**: Require explicit chain-head status in evidence-record validation *(hermit)*

_None._

## Epics

_None._

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 0 |
| Very important | 0 |
| Important | 2 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 0 |
| In Progress (`loom:building`) | 16 |
| Held, no other bucket | 2 |
| PRs awaiting review | 0 |
| Approved PRs awaiting merge | 15 |
| Curated | 1 |
| Architect / Hermit proposals | 21 |
| Active epics | 0 |
<!-- guide:plan-body:end -->
