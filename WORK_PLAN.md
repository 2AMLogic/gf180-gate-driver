# Work Plan

Guide generates this backlog snapshot from GitHub labels. The generated
section is replaced on each update. For project milestones and design
priorities, see the [roadmap](docs/ROADMAP.md).

<!-- guide:plan-body:start -->
_Generated: 2026-12-17T00:57:59Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

Judge-approved PRs under a hold (`loom:blocked` or `loom:operator`) — a human merge decision, or the prerequisite shown, is missing.

- **#965**: chore(loom): resync installed Loom to v0.20.144 *(held: champion merge-risk hold)*
- **#997**: Bump Repo Skills 0.27.3 -> 0.29.20 *(held: champion merge-risk hold)*

## Very Important

`loom:very-important` (one counts per workspace); every stage takes these first.

_None._

## Important

`loom:important`; taken before unlabelled work.

- **#370**: Track the gap to T1 sim-validated / bronze (graded: 9 of 11, items 5 and 7 open)

## Ready

Human-approved issues (`loom:issue`) ready for implementation — excluding held (`loom:blocked`/`loom:operator`/`loom:frozen`), `loom:building`, and issues with an open linked PR (native admission `OPEN_PR`; listed under Issues with Open PRs).

_None._

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

- **#702**: Link the root README to the graded signoff items and remove the stale breakdown — open PR #712 (held)

## In Progress

Issues currently being built (`loom:building`).

- **#1006**: Remove SPICE stop-time parsing from the standalone UVLO triangle
- **#1014**: Read the oxide-safety peak probes from the testbench manifest
- **#1020**: Read post-layout drive voltage extrema from their testbench manifests
- **#1022**: Share the LVS comparison between the runner and its negative control
- **#1024**: Share the UVLO brownout request comparison across timing regressions
- **#1026**: Share the standalone UVLO OUT load values with its simulation record
- **#1027**: Stage attribution parity inputs once
- **#1031**: Build post-layout drive requests once per voltage tier
- **#1032**: Use one name for each fleet drive timing measurement
- **#1034**: Derive UVLO startup request filenames from their SPICE decks

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

- **#712**: docs: link the README signoff bullet to the graded item table *(held)*
- **#1010**: refactor(sim): format the UVLO trip tran arguments from shared numbers
- **#1029**: test(sim): stage the attribution parity inputs once
- **#1033**: refactor(sim): derive drive timing SPICE labels from measurement names
- **#1035**: test(sim): give the UVLO brownout regressions one sandbox fixture
- **#1037**: refactor(sim): build post-layout drive requests once per tier

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides).

- **#965**: chore(loom): resync installed Loom to v0.20.144 *(held: champion merge-risk hold)*
- **#997**: Bump Repo Skills 0.27.3 -> 0.29.20 *(held: champion merge-risk hold)*
- **#1017**: fix(sim): read oxide-safety peak probes from the manifest — closes #1014
- **#1023**: fix(sim): read post-layout drive voltage extrema from the manifest — closes #1020
- **#1028**: refactor(layout): share the LVS comparison between runner and control — closes #1022

## Proposed

Issues carrying `loom:curated`.

- **#702**: Link the root README to the graded signoff items and remove the stale breakdown *(curated)*

## Proposed (Architect / Hermit)

- **#570**: Let pip resolve the pinned signoff grader’s dependencies *(hermit)* *(held)*
- **#854**: Run layout provenance regression tests once in CI *(hermit)* *(held)*
- **#927**: Run item-10 attestation regressions through an explicit grader command *(hermit)* *(held)*
- **#941**: Keep stored-evidence validation in Harness self-test *(hermit)* *(held)*
- **#948**: Drop the duplicate PEX request renderer from the tests *(hermit)* *(held)*
- **#955**: Check UVLO study trip parity without a second JSON renderer *(hermit)* *(held)*
- **#956**: Verify the drive transient parser in emitted requests *(hermit)* *(held)*
- **#959**: Compare post-layout drive requests without a second JSON formatter *(hermit)* *(held)*
- **#969**: Skip the discarded SPICE file in post-layout RC extraction *(hermit)* *(held)*
- **#981**: Check UVLO rail and response supply axes in committed requests *(hermit)* *(held)*
- **#998**: Use one evidence-compatible formatter for device corner IDs *(hermit)* *(held)*
- **#1036**: Centralize sandbox request-path listings *(hermit)*

## Epics

_None._

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 2 |
| Very important | 0 |
| Important | 1 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 0 |
| In Progress (`loom:building`) | 10 |
| Held, no other bucket | 2 |
| PRs awaiting review | 6 |
| Approved PRs awaiting merge | 5 |
| Curated | 1 |
| Architect / Hermit proposals | 12 |
| Active epics | 0 |
<!-- guide:plan-body:end -->
