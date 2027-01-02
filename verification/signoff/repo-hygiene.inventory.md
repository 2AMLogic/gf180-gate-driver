# Repository hygiene inventory (T1 item 10)

The item-10 evidence envelope `repo-hygiene.generic.json` is produced by
`klt signoff --attest 10` (issue #511) from the klt attestation inventory
`repo-hygiene.attest.json`; the manifest pins that inventory's hash through
the envelope. This markdown file is the audit narrative and the append-only
re-audit trail, and is itself listed as a raw-byte entry of that inventory.
Audited 2026-10-09 (issue #289) against `origin/main` at `ceea0e2`. When the
grader renders the manifest it re-hashes every inventory entry against the
live tree — raw bytes for the plain entries, the canonical YAML parse
(`sha256-canonical-yaml-v1`) for the `ci.yml` entry — so editing a listed
file without re-auditing and re-attesting fails `check_tier_report.py`. The
`ci.yml` binding is scoped to `jobs.signoff`: comments, whitespace, key
reordering and every edit outside that subtree (the routine
add-a-test-step PR) move no pin and need no chain refresh; a change inside
the signoff job — a weakened step, a removed step, a changed command, the
grader pin itself — is a gate change and does (the #511 re-audit below has
the full rationale). `klt signoff` does not read the README, run CI or
judge the audit; it proves the pinned scope's bytes/parse and nothing more.

## The requirement

T1 item 10 asks for: a README stating what the block is, its spec table, and
how to reproduce every result; a license; and CI that at minimum keeps the
harness and evidence formats valid.

## Artifacts audited

| requirement | artifact | sha256 |
|---|---|---|
| README: what the block is, spec table, reproduction | `README.md` | `sha256:3bd6d773852fbd6db872dcee4e3f876f2016b0e306a60b3cdc47ac0186136291` |
| License (Apache-2.0) | `LICENSE` | `sha256:cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30` |
| Authoritative spec (source of the README's table) | `spec/gate-driver.md` | `sha256:03d00d0640a642726be215248a5e95c43893c8d7fd8160d5e2706d6cb8a4a756` |
| CI (lint + evidence-record checks, harness self-test, signoff freshness) | `.github/workflows/ci.yml` | canonical YAML of `jobs.signoff` only (`sha256-canonical-yaml-v1`, `select: "jobs.signoff"`; no raw byte pin since issue #511 — comments and edits outside the signoff job are not drift, see the #511 re-audit below) |

Reproduction documents the README links to (read, hashed so a change forces a
re-audit of the links):

| document | sha256 |
|---|---|
| `design/README.md` | `sha256:57077ce9d683d9780c07559db7d28ffcc150d326c338942ad06160ddfc402b54` |
| `sim/README.md` | `sha256:db6808aa02c5701d4db3237f6ee33e0f6c472d1d0a938d31cb4673412e5040b5` |
| `sim/harness/README.md` | `sha256:8647ef2b436456522368c18d0e09228317e1690ad94ec0954a90177363264d31` |
| `layout/README.md` | `sha256:646003501cc039706b8506823b486fc9f556a75ad6925e46951b4628c7f16ee5` |
| `design/gate-driver-characterization.md` | `sha256:022a884b445645db4790c89861103eeefa778a1e5bcb47bb96eccbfd20a64c4b` |

## Findings

- **README states what the block is**: yes (opening paragraph, "Why this
  block", the two-facet scope section).
- **Spec table**: the README carries the target/stretch table of
  `spec/gate-driver.md` section 3, transcribed by hand (the check was a
  row-by-row visual comparison, not a mechanical diff; `>=` replaces the
  spec's U+2265, `--` replaces its dash). It links the spec as authoritative,
  labels the table as targets rather than results, and names the two ratified
  bounded exceptions (decision records 0016 and 0020).
- **Status line**: the stale "schematic capture underway" statements were
  replaced with a statement tied to committed evidence, listing the open UVLO
  finding and that the block is not tier T1 or tapeout-ready.
- **Reproduction**: the README gives root-relative commands that separate
  "validate committed evidence" from "generate new evidence", covers
  netlisting, schematic simulation, layout generation, DRC/LVS/extraction/ERC,
  no-RC versus RC post-layout runs, and the dedicated characterization and
  Monte Carlo scripts, and links the documents hashed above. It discloses the
  layout-regeneration byte-identity limitation recorded in
  `verification/signoff/README.md`.
- **License**: `LICENSE` is the Apache License 2.0 text, matching the README's
  license statement.
- **CI**: `.github/workflows/ci.yml` defines `lint` (runs
  `.github/scripts/lint.sh --require-shellcheck --require-append-only`,
  which includes the evidence-record format and append-only check), a harness
  self-test job, and the `signoff` job (checker regression tests and the
  freshness gate).

## What was actually read and run

- **Read** (not executed): all files in the two tables above, and the
  `layout/README.md` Status and Regenerating sections. Link targets in the
  README were checked for existence on disk with a shell loop.
- **Executed**: `python3 sim/run_corners.py --check-env` (ngspice-42 and the
  gf180mcuD PDK, open_pdks `c6d73a35f524070e85faff4a6a9eef49553ebc2b`, found),
  `python3 sim/run_corners.py --list`, `python3 sim/check_records.py`, and the
  lint, checker and signoff commands named in the PR.
- **Not executed**: no simulation campaign, no netlisting, no layout
  generation, DRC, LVS, extraction or ERC run was performed for this audit, so
  none of the README's "Generate new evidence" commands was verified end to
  end here. CI was not run remotely as part of the audit; the workflow was
  read, not observed to pass. The README's command lines were taken from the
  linked project documents, not exercised.
- **Known limitations the README repeats** (restated by the #1226 re-audit
  below, which brought this bullet into line with the README): the layout
  generator's byte-identical regeneration is tied to one `klt` build (the
  committed GDS reproduced under klt `0.7.1.dev2599`; the previous GDS did
  not under klt 0.6.0; see `verification/signoff/README.md`) and the
  committed GDS's provenance records a dirty tree; the superseded
  2026-08-26 with-UVLO post-layout records state they were taken on a dirty
  working tree, while the primary record (`20261123-222300-23c67d0`) does
  not. At the 2026-10-09 audit the host ran ngspice-42 against a
  ngspice-46 primary record; that mismatch is gone: the primary record's
  envelopes and the #1226 re-audit host are both ngspice-47.

## Re-audit for issue #333 (2026-10-23)

Two listed files changed on the issue #333 branch (`feature/issue-333`, on top
of `origin/main` at `9ed9ed8`) and were re-read against the findings above;
their hashes are refreshed in the tables:

- `.github/workflows/ci.yml` (**read** the diff): adds a `Stored-evidence
  manifests` step to `lint` (`scripts/check_artifact_manifests.py check`) and
  an `Evidence-store and manifest-check unit tests` step to `test`. `lint`
  (with the evidence-record check), the harness self-test and the `signoff`
  job are unchanged, so the CI finding still holds. CI was read, not observed
  to pass here.
- `sim/README.md` (**read** the diff): adds the "Stored evidence" section and
  marks the existing directory layout as the legacy one. The facet-table
  omission disclosed above is unchanged. The root `README.md`'s reproduction
  commands were not re-read or edited for this change, so they do not yet
  describe the manifest-backed layout.

The other listed files are unchanged. No simulation, netlisting or layout flow
was run for this re-audit.

## Re-audit for issue #348 (2026-10-24)

Two listed files changed on the issue #348 branch (`feature/issue-348`) and
were re-read against the findings above; their hashes are refreshed in the
tables:

- `.github/workflows/ci.yml` (**read** the diff): adds a `Signoff-store unit
  tests` step to `test` (`python3 layout/common/test_signoff_store.py`) and the
  matching row in the header table. `lint`, the harness self-test and the
  `signoff` job are unchanged, so the CI finding still holds. CI was read, not
  observed to pass here.
- `layout/README.md` (**read** the diff): adds the "Stored vs committed signoff
  outputs (#348)" section under the verification flow. It documents which
  layout outputs go to the artifact store and which stay in git; the
  reproduction commands and the stale "Post-layout simulation" status row noted
  above are unchanged. The root `README.md`'s reproduction commands were not
  re-read or edited for this change, so they do not yet describe the
  store-backed layout runners (which now exit `10` without
  `KLT_ARTIFACT_BROKER`).

The other listed files are unchanged. No simulation, netlisting or layout flow
was run for this re-audit.

Artifact binding verifies the bytes listed here, not the truth of this audit.

## Re-audit for issue #358 (2026-10-24)

Two listed files changed on the issue #358 branch (`feature/issue-358`) and
were re-read against the findings above; their hashes are refreshed in the
tables:

- `README.md` (**read** the diff): the status line and the Layout bullet now
  say DRC is not clean under the current deck (1513 violations) instead of
  quoting the old `status: clean`. Reproduction commands are unchanged.
- `layout/README.md` (**read** the diff): the DRC status heading, table row,
  "Latest report" paragraph and Known-gaps bullet now state the current
  violations and scope the old clean report as historical. Reproduction
  commands are unchanged.

The other listed files are unchanged. No simulation, netlisting or layout flow
was run for this re-audit beyond the DRC re-run recorded in
`layout/drc/triage_sab_implant.md`.

## Re-audit for issue #362 (2026-10-24)

Two listed files changed on the issue #362 branch (`feature/issue-362`) and
were re-read against the findings above; their hashes are refreshed in the
tables:

- `README.md` (**read** the diff): the status line and the Layout bullet now
  say DRC is clean under the current curated deck (not a medium-voltage
  signoff) and that the post-layout PVT records were not re-run on the
  regenerated GDS, instead of quoting 1513 violations. Reproduction commands
  are unchanged.
- `layout/README.md` (**read** the diff): the DRC status heading, table row,
  "Current status" paragraph, `dnwell_partition` description, LVS "Latest
  report" line, Known-gaps bullet and "Post-layout simulation" row now describe
  the regenerated GDS and its fresh DRC/LVS/ERC reports. Reproduction commands
  are unchanged.

The other listed files are unchanged. The layout flow was run for the change
itself (`gen_gate_driver_core.py`, `check_gate_driver_core.py`, `run_drc.py`,
`run_lvs.py`, `run_erc.py`), not as part of this audit; no simulation or
netlisting was run.

## Re-audit for issue #368 (2026-10-27)

`.github/workflows/ci.yml` changed and was re-read against the findings above;
its hash is refreshed in the table:

- adds a `Monte Carlo CSV to klt-yield converter unit tests` step to `test`
  (stdlib unittest, no ngspice or PDK) and moves the `signoff` job's klt pin
  from `3a75c3ae` to `879d39ba` (see `verification/signoff/README.md`, "Grader
  pin move, 3a75c3ae to 879d39ba"). `lint`, the harness self-test and the
  signoff job's steps are otherwise unchanged, so the CI finding still holds.
  CI was read, not observed to pass here.

The other listed files are unchanged for #368.

## Re-audit for issue #367 (2026-10-27)

One listed file changed on the issue #367 branch (`feature/issue-367`, on top of
`origin/main` at `03685aa`) and was re-read against the findings above; its
hash is refreshed in the table:

- `.github/workflows/ci.yml` (**read** the diff): the `signoff` job's grader pin
  moves from klayout-tools `3a75c3ae` to `879d39ba` (the older build grades
  item 5's multi-envelope + `spec_rows` form `invalid_evidence`), with the
  explanatory comment updated. `lint`, `test` and the harness self-test are
  unchanged, so the CI finding still holds. CI was read, not observed to pass
  here.

The other listed files are unchanged. `klt sim` corner envelopes were produced
for item 5 (see `verification/signoff/README.md`); no simulation (beyond those
envelopes, run on the batch fleet), netlisting or layout flow
was run for this re-audit.

## Re-audit for issue #379 (2026-10-28)

One listed file changed on the issue #379 branch (`feature/issue-379`, on top
of `origin/main` at `d7a2b69`) and was re-read against the findings above; its
hash is refreshed in the table:

- `README.md` (**read** the diff): the "Signoff" bullet now describes items 5-7
  as the report grades them (item 5 `check_failed`, item 6 `partial_coverage`,
  item 7 no `klt pex` envelope) instead of "no `klt`-native sim/yield/pex
  envelopes". Reproduction commands are unchanged.

The other listed files are unchanged. No simulation, netlisting or layout flow
was run for this re-audit.

## Re-audit for issue #424 (2026-11-13)

One listed file changed on the issue #424 branch (`feature/issue-424`, on top
of `origin/main` at `06ea774`) and was re-read against the findings above; its
hash is refreshed in the table:

- `.github/workflows/ci.yml` (**read** the diff): adds a `klt request-generator
  reproducibility tests` step to `test` (stdlib unittest, no ngspice, no PDK,
  writes nothing under `sim/`) and the matching row to the job table in the
  file's header comment. `lint`, the `signoff` job and every other `test` step
  -- including the grader pin -- are unchanged, so the CI finding still holds.
  CI was read, not observed to pass here.

The other listed files are unchanged. The new step exists because
`sim/gate-driver-core-drive-with-uvlo/klt/pex/gen_pex_requests.py` had been
calling `gen_requests.request()` with its pre-shard signature since `26ea6de`
and could not run, which broke the first line of item 7's documented
reproduction command; neither file is listed in this inventory, and no
committed request, bound or evidence file changed. No simulation, netlisting or
layout flow was run for this re-audit.

## Re-audit for issue #429 (2026-11-13)

One listed file changed on the issue #429 branch (`feature/issue-429`, on top
of `origin/main` at `fef935d`) and was re-read against the findings above; its
hash is refreshed in the table:

- `.github/workflows/ci.yml` (**read** the diff): adds a `run_*.py
  shared-helper unit tests` step to `test`, running
  `sim/test_harness_script_helpers.py` (stdlib unittest; its three ngspice
  tests put a two-line `/bin/sh` stub on `PATH`, so the step needs no
  simulator and no PDK and belongs on the PDK-free runner), plus the matching
  row in the job table in this file's header comment. The `signoff` job --
  including the grader pin -- and every other `test` step are unchanged, as is
  the `lint` job's own definition, so the CI finding above still holds. CI was
  read, not observed to pass here.

The `lint` job's behaviour does change, through the script it invokes rather
than through the workflow: `.github/scripts/lint.sh` gains a step 5/5 that
fails any tracked `test_*.py` which no non-comment line of the workflow names.
That script is not listed in this inventory and carries no hash here, so the
change is recorded but not pinned; the evidence-record format and append-only
checks it also runs, which the CI finding cites, are unchanged.

The other listed files are unchanged. Both changes exist because
`sim/test_harness_script_helpers.py` was written pytest-style in a stdlib-only
repo, so `python3 -m unittest` collected nothing from it and no CI step named
it -- its pins had never been enforced (issue #429). No simulation, netlisting
or layout flow was run for this re-audit.

## Re-audit for issue #437 (2026-11-13)

One listed file changed on the issue #437 branch (`feature/issue-437`, on top
of `origin/main` at `dffd337`) and was re-read against the findings above; its
hash is refreshed in the table:

- `sim/README.md` (**read** the diff): the append-only section gains one
  paragraph stating that the same check now covers
  `manifests/artifacts/*.manifest.json`, because for a manifest-backed record
  the manifest stands in for the netlist snapshot and per-corner logs that are
  not committed, and that a stored run is superseded by storing a fresh run and
  committing its manifest rather than by rewriting the old one. Nothing else
  moved: the "Stored evidence" section, the facet table (whose four-experiment
  omission disclosed above is unchanged) and every reproduction command are
  untouched, so the Reproduction finding still holds.

The other listed files are unchanged; in particular `.github/workflows/ci.yml`
is untouched by this branch, so the CI finding still holds. The `lint` job's
behaviour does broaden, through a module the workflow invokes rather than
through the workflow itself: `sim/harness/evidence_lint.py` (reached via
`sim/check_records.py --require-append-only`) now also refuses a modified or
deleted `manifests/artifacts/*.manifest.json`, with a distinct remedy string.
That module and `manifests/artifacts/README.md`, which gained the matching
prose, are not listed in this inventory and carry no hash here, so the change
is recorded but not pinned.

Both edits exist because the append-only guarantee was documented and enforced
for `sim/` records only, while the stored-run manifests that stand in for their
uncommitted bytes were editable (issue #437). No simulation, netlisting or
layout flow was run for this re-audit.

## Re-audit for issue #441 (2026-11-13)

Two listed files changed on the issue #441 branch (`feature/issue-441`, on top
of `origin/main` at `1a74908`) and were re-read against the findings above;
their hashes are refreshed in the tables:

- `.github/workflows/ci.yml` (**read** the diff): the `test` job's `klt
  request-generator reproducibility tests` step changes the path it runs from
  `sim/gate-driver-core-drive-with-uvlo/klt/test_gen_requests.py` to
  `sim/test_gen_requests.py` (the same test, moved up because it now covers
  generators under two testbenches rather than one), and its comment is
  rewritten to describe the widened coverage. No job, trigger, permission,
  concurrency setting or other step moved; `lint` (with the evidence-record and
  append-only checks), the harness self-test steps and the `signoff` job are
  unchanged, so the CI finding still holds. The header table's row for this
  step names no path and is unchanged. CI was read, not observed to pass here.
- `sim/harness/README.md` (**read** the diff): adds one section, "`klt sim`
  requests: `harness/klt_request.py`", before "smoke-mv-inverter", documenting
  the module the `sim/*/klt/` request generators now share and noting that
  editing `corners.CORNERS` for tt/ff/ss/fs/sf fails the generator test. The
  Quick start, Prerequisites, PVT grid, testbench-authoring, "What a run
  writes", Monte Carlo and xschem sections are untouched, so every reproduction
  command this inventory's Reproduction finding relies on is unchanged.

The other listed files are unchanged; in particular `README.md`, `LICENSE` and
`spec/gate-driver.md` are untouched by this branch, so those findings still
hold. Recorded but **not** pinned here: the new `sim/harness/klt_request.py`,
the relocated `sim/test_gen_requests.py`, the two `klt/` generators now
importing that module, and the two `sim/*/klt/README.md` files -- none is
listed in this inventory and none carries a hash in it. The committed
`request-*.json` files under both `klt/` directories are byte-identical before
and after (they are inputs of cited item-5 and item-7 evidence), which is what
the relocated test asserts.

Both edits exist because the UVLO request generator duplicated the process
table and request envelope of the item-5 core-drive generator and was the one
generator outside the reproduction test added for issue #424 (issue #441). No
simulation, netlisting or layout flow was run for this re-audit.

## Re-audit for issue #456 (2026-11-14)

One listed file changed on the issue #456 branch (`feature/issue-456`, on top
of `origin/main` at `cbf0cd4`) and was re-read against the findings above; its
hash is refreshed in the table:

- `.github/workflows/ci.yml` (**read** the diff): the "Extracted post-layout
  DUT netlists are in sync with their reports" step's two `mk_extracted_dut.py
  --check` invocations now point at the two extraction reports issue #456
  promoted from the current GDS (`20261114-194101-cbf0cd4.extract.json` and
  `20261114-194121-cbf0cd4.pex-extract.json`) instead of the 2026-08-26 pair.
  Both `--check` re-derivations pass byte-for-byte against the regenerated
  committed netlists. No job, step, trigger, permission or pin moved — the
  `lint`, `test` and harness self-test jobs and the signoff job's grader pin
  are unchanged, so every finding above still holds. CI was read, not observed
  to pass here.

The other listed files are unchanged; in particular `README.md`, `LICENSE` and
`spec/gate-driver.md` are untouched by this branch, so those findings still
hold. Recorded but **not** pinned here: `layout/lvs/mk_extracted_dut.py` and
the regenerated netlists/reports themselves — none is listed in this inventory
and none carries a hash in it. The extraction re-run and both oxide-safety
simulation runs happened for the change itself, not as part of this audit; no
additional simulation was run for this re-audit.

## Re-audit for issue #468 (2026-11-15)

Two listed files changed on the issue #468 branch (`feature/issue-468`, on top
of `origin/main` at `0f25e3c`) and were re-read against the findings above;
their hashes are refreshed in the tables:

- `.github/workflows/ci.yml` (**read** the diff): the `test` job's coverage
  comment gains one row (`layout/common/test_control_verdict.py`) and the job
  gains one step, `Negative-control verdict unit tests`, running
  `python3 layout/common/test_control_verdict.py` on the same PDK-free runner
  (pure stdlib; the controls themselves need klt + the PDK). No job, trigger,
  permission, concurrency setting or other step moved; `lint` (with the
  evidence-record and append-only checks), the harness self-test steps and the
  `signoff` job are unchanged, so the CI finding still holds. CI was read,
  not observed to pass here.
- `layout/README.md` (**read** the diff): adds two lines to the `common/`
  part of the directory tree, listing `common/control_verdict.py` (the one
  pass/fail epilogue all four negative controls now return through) and
  `common/test_control_verdict.py` (its unit tests, PDK-free CI). The Status
  and Regenerating sections and every reproduction command are untouched, so
  the listing the Reproduction finding relies on stays accurate.

The other listed files are unchanged; in particular `README.md`, `LICENSE` and
`spec/gate-driver.md` are untouched by this branch, so those findings still
hold. Recorded but **not** pinned here: the new
`layout/common/control_verdict.py` and `layout/common/test_control_verdict.py`
and the four negative controls now returning through the shared epilogue
(`layout/drc/deck_negative_control.py`, `layout/erc/erc_negative_control.py`,
`layout/ground_rail_negative_control.py`,
`layout/lvs/lvs_negative_control.py`) -- none is listed in this inventory and
none carries a hash in it.

Both edits exist because the four layout negative controls each carried their
own copy of the pass/fail epilogue and could drift apart (issue #468). No
simulation, netlisting or layout flow was run for this re-audit.

## Re-audit for issue #458 (2026-11-14)

Three listed files changed on the issue #458 branch (`feature/issue-458`, on
top of `origin/main` at `cbf0cd4`) and were re-read against the findings
above; their hashes are refreshed in the tables:

- `README.md` (**read** the diff): removes both workarounds this audit's
  findings recorded — the sentence disclosing that `sim/README.md`'s facet
  table omits four on-disk experiments (the table now lists all sixteen) and
  the parenthesis calling `layout/README.md`'s "Post-layout simulation" status
  row stale (the row now states the committed complete-block evidence, the
  pre-#362 extraction it ran against and the re-run's owner, issue #456).
  Reproduction commands are unchanged.
- `sim/README.md` (**read** the diff): the "Facets in this repo" table gains
  the five missing experiment rows (`gate-driver-core-drive-with-uvlo`,
  `uvlo-trip-verification`, `level-shifter-inb-mismatch`,
  `output-stage-taper-mismatch`, `uvlo-reference-study`) and the entry-count
  sentence is corrected to the new count, date-stamped. Reproduction commands
  are unchanged.
- `layout/README.md` (**read** the diff): the "Post-layout simulation" status
  row now states the committed complete-block records, the committed
  pre-#362-extraction DUTs they ran against, the primary record's dirty-tree
  provenance and the outstanding re-run's owner (issue #456); the
  "### Post-layout simulation" section note's #222 citation is updated to
  #456 and its substantive claim (nothing below the note has been
  re-verified against the current `gate_driver_core.gds`) is unchanged.
  Reproduction commands are unchanged.

This re-audit also corrected the two known-gap statements above that the same
edits close — the Reproduction finding's facet-omission disclosure and the
"Known limitations" bullet's stale-status-row clause — which is why this
inventory's own hash moved and its downstream pins are refreshed. The other
listed files are unchanged. No simulation, netlisting or layout flow was run
for this re-audit.

## Re-audit for issue #470 (2026-11-14)

One listed file changed on the issue #470 branch (`feature/issue-470`, on top
of `origin/main` at `cbf0cd4`) and was re-read against the findings above; its
hash is refreshed in the table:

- `layout/README.md` (**read** the diff): the Supply-island ERC section's
  "Latest report" line now cites the fresh envelope `20261114-193042-cbf0cd4`
  (the one item 11 pins) instead of the unpinned `20260921-155739`, the GDS
  hash it quotes is corrected from the pre-#362 `54f02626…` to the committed
  `15fa5b64…`, and a "Tool-drift history of this verdict" paragraph is added
  stating what klt ≥ 0.9 made of the pre-#470 committed ERC envelope and how
  the `substrate_gnd_logic` `well_boxes` correction (#470) restores the
  `erc_status: clean` verdict under the current build. A review-feedback fix
  on this branch (PR #488) also corrects that section's report-producer
  paragraph: it now names the repinned envelope's actual producing build
  (`klt 0.9.2.dev1029+g76f47afa48f1`, git rev `76f47afa48f1`) instead of the
  superseded `0.5.0`/`b15edf5e` one, gives the reproduction command in the
  `uvx --from`/scratch-venv form, and drops the stale "PATH-installed pin
  predates `--deck`" sentence — so the section's reproduction command *did*
  change; the Reproduction finding itself (the root README's
  validate-vs-generate command structure) is untouched and still holds. The
  "Post-layout simulation" status row this audit already disclosed
  as stale is untouched (issue #458 owns it).

The other listed files are unchanged; in particular `README.md`, `LICENSE`,
`spec/gate-driver.md` and `.github/workflows/ci.yml` are untouched by this
branch, so those findings still hold. Recorded but **not** pinned here:
`layout/erc-supply-spec.json` (its `well_boxes` correction and `_comment`
provenance are issue #470's own deliverable) and the fresh ERC envelope and
negative-control manifests, which item 11 pins through
`verification/signoff/manifest.json` instead. The ERC re-run and the
negative-control run happened for the change itself, not as part of this
audit; no simulation or netlisting was run.

## Re-audit for issue #463 (2026-11-15)

Two listed files changed on the issue #463 branch (`feature/issue-463`, on
top of `origin/main` at `f4f0cb4`) and were re-read against the findings
above; their hashes are refreshed in the table:

- `.github/workflows/ci.yml` (**read** the diff): the `signoff` job gains a
  "Layout provenance freshness" step running the new stdlib-only
  `layout/test_check_layout_provenance.py` and
  `layout/check_layout_provenance.py` beside the existing checker regression
  tests. The job's charter (CI keeps the harness and evidence formats valid)
  is extended, not changed -- the new step is a freshness check of the same
  class as the signoff re-grading already in the job, and it needs no klt
  generation install and no PDK. No other job or step moves.
- `layout/README.md` (**read** the diff): the "Reproducibility: pin the klt
  install (#190)" section gains a closing block recording the
  generated-layout drift class (#463): klt >= 0.9.2 renames generated
  sub-cells, so byte-equality against the committed GDS is not the
  reproducibility test on a drifted host (the same-klt comparison is); T1
  item 2's live claim rests on the criterion's documented-provenance arm;
  `check_layout_provenance.py` re-hashes the three recorded pins in CI with
  an advisory klt-version arm; and the upstream filing
  (klayout-tools#5808) is linked. The DRC/LVS status sections and the
  reproduction instructions the audit findings rest on are untouched.

The other listed files are unchanged, so those findings still hold. As with
the #470 re-audit, the envelope, manifest item 10 and tier-report citation
pins are refreshed for the new inventory bytes. No simulation, netlisting,
layout flow or generator re-run happened as part of this audit; the same-klt
generator comparison the refreshed `generator.sha256` pin rests on was run
into scratch directories outside the tree.

## Re-audit for issue #450 (2026-11-15)

One listed file changed on the issue #450 branch (`feature/issue-450`, on top
of `origin/main` at `0f25e3c`) and was re-read against the findings above; its
hash is refreshed in the tables:

- `sim/harness/README.md` (**read** the diff): adds one section, "The
  device-runner driver: `campaign.run_device_main`", before "`klt sim`
  requests: `harness/klt_request.py`", documenting the shared `main()` the
  three device-characterization runners now call -- what the driver owns, the
  `run_point` / `build_record_body` / `summarize` hooks, the optional
  `corner_key` and `progress_detail` hooks, and that a dirty input tree is
  disclosed by every runner using the driver. The Quick start, Prerequisites,
  PVT grid, testbench-authoring, "What a run writes", Monte Carlo and xschem
  sections are untouched (the diff is a single pure insertion), so every
  reproduction command this inventory's Reproduction finding relies on is
  unchanged. Each claim in the new section was checked against the code it
  documents: the driver's signature and hook defaults (`campaign.py`), the
  `report.write_corner_log` + `report.device_log_header` pair it names, and
  the three runners' calls (including `low-side-power-switch`'s
  `corner_key=lambda c: c.name` and `uvlo-trip-verification`'s two-decks-per
  point `_progress_detail`).

The other listed files are unchanged; in particular `README.md`, `LICENSE` and
`spec/gate-driver.md` are untouched by this branch, so those findings still
hold. Recorded but **not** pinned here: `campaign.run_device_main` itself, the
deletion of `report.write_device_corner_log`, the three migrated runners
(`sim/device-mv-fet`, `sim/low-side-power-switch`,
`sim/uvlo-trip-verification`) and the new driver tests in
`sim/test_harness_campaign.py` -- none is listed in this inventory and none
carries a hash in it.

The edit exists because the three device-characterization runners each carried
a near-identical copy of the same `main()` that had drifted -- only one of the
three disclosed a dirty input tree, and the driver is now the one place that
decision gets made (issue #450). No simulation, netlisting or layout flow was
run for this re-audit.

## Re-audit for issue #486 (2026-11-15)

Two listed files changed on the issue #486 branch (`feature/issue-486`, on
top of `origin/main` at `3c79c07`) and were re-read against the findings
above; their hashes are refreshed in the table:

- `layout/README.md` (**read** the diff): the "Reproducibility: pin the
  klt install (#190)" section gains a paragraph noting that the report
  runners (`drc/run_drc.py`, `lvs/run_lvs.py`, `lvs/run_pex_extract.py`,
  `erc/run_erc.py`, and `verification/signoff/check_tier_report.py`)
  accept `--klt <path>`, so a `uvx --from` or scratch-venv klt build can
  be passed directly instead of going through a PATH pin. Documentation
  only — the audit findings (block description, spec table, links, status
  sections) are untouched and still hold.
- `.github/workflows/ci.yml` (**read** the diff): the `test` job gains a
  "klt_env resolver + runner --klt plumbing unit tests" step running the
  new stdlib-only `layout/common/test_klt_env.py` (the
  `klt_env.require_klt` resolver contract plus the `--klt` argparse
  plumbing of the three report runners that gained the flag, issue #486),
  and the file's self-check table gains the matching row. The job's
  charter is extended, not changed — the new step is the same class as the
  existing PDK-free unit-test steps — and no other job or step moves. The
  **CI** finding above (what the workflow checks) still holds; it now
  covers one more PDK-free test.

The other listed files are unchanged, so those findings still hold. As with
the #463 re-audit, the envelope, manifest item 10 and tier-report citation
pins are refreshed for the new inventory bytes. No simulation, netlisting,
layout flow or generator re-run happened as part of this audit.

## Re-audit for the PR #498 merge (2026-11-15)

One listed file changed in the merge of `origin/main` into
`feature/issue-486` (PR #498's conflict resolution) and was re-read against
the findings above; its hash is refreshed in the table:

- `layout/README.md` (**read** both diffs against the merge base
  `3c79c07`): both sides had edited it, and the merged file carries each
  side's change in full — main's #458 facet-table/status-row corrections
  and this branch's "Reproducibility" paragraph noting the report runners'
  `--klt <path>` flag. `.github/workflows/ci.yml` did not change on main
  since the merge base, so the merged file is exactly this branch's version
  and the #486 re-audit above describes it unchanged. Nothing else moved,
  so every finding above still holds. CI was read, not observed to pass
  here.

All other listed hashes were re-computed against the merged tree and match
the tables. No simulation, netlisting or layout flow was run for this
re-audit.
## Re-audit for issue #451 (2026-11-15)

One listed file changed on the issue #451 branch (`feature/issue-451`, on top
of `origin/main` at `0f25e3c`) and was re-read against the findings above; its
hash is refreshed in the table:

- `.github/workflows/ci.yml` (**read** the diff): adds a `Negative-control
  klt-binary unit tests` step to `test`, running
  `layout/test_negative_control_klt_binary.py` (stdlib unittest;
  `klt_report.run_klt` is stubbed and `layout/build/` is redirected to a temp
  dir, so no `klt` runs, no PDK is read and nothing is written into the tree --
  the step belongs on the PDK-free runner), plus the matching row in the job
  table in the file's header comment. The PR's own diff leaves `lint`, the
  harness self-test and the `signoff` job -- including the grader pin --
  unchanged, and no existing `test` step moves, so the CI finding still holds.
  The refreshed row pins the post-merge union of this PR's step with #463's
  `Layout provenance freshness` step in the `signoff` job (documented by its
  own re-audit above), so the merged tree is what is pinned. CI was read, not
  observed to pass here.

The other listed files are unchanged by this branch. Recorded but **not**
pinned here: the new `layout/test_negative_control_klt_binary.py` and the two
negative-control runners it exercises (`layout/drc/deck_negative_control.py`,
`layout/ground_rail_negative_control.py`) -- none is listed in this inventory
and none carries a hash in it. Both changes exist because the negative
controls invoked a hardcoded `"klt"` argv instead of the binary
`klt_env.require_klt()` resolved, so a control could draw its fixture with a
different `klt` than the one its own guard approved (issue #451); they now
route through `klt_report.run_klt` with the resolved binary threaded down.
No simulation, netlisting or layout flow was run for this re-audit.

Post-merge re-pin (2026-11-15): merging `origin/main` (`d46e492`, PRs #490/#493)
into the issue #451 branch updated three of the rows above on the main side
(`README.md`, `sim/README.md`, `layout/README.md`, re-audited by the issue #458
section) and added its own re-audit section; the issue #451 rows are unchanged
(`ci.yml` did not move on main, so the union row above still matches the merged
`ci.yml` byte for byte). The merged inventory's own hash moved, so the pins
downstream of it were refreshed to the merged bytes: `repo-hygiene.generic.json`
`provenance.input.content_hash`, `manifest.json` item 10, and both occurrences
in `tier-report.json`. No simulation, netlisting or layout flow was run for
this re-pin.
## Re-audit for the PR #471 merge (2026-11-15)

Two listed files changed in the merge of `origin/main` into
`feature/issue-468` (PR #471's conflict resolution) and were re-read against
the findings above; their hashes are refreshed in the tables:

- `.github/workflows/ci.yml` (**read** both diffs against the branch's last
  main-merge point): both sides had edited it, and the merged file carries
  each side's change in full — this branch's re-audited state (the #468
  re-audit above) plus main's signoff job "Layout provenance freshness"
  step (the #463 re-audit above). No other job, step, trigger, permission
  or pin moved, so the findings above still hold.
- `layout/README.md` (**read** both diffs): both sides had edited it, and
  the merged file carries each side's change in full — main's #458
  facet-table/status-row corrections and this branch's #468 re-audit
  refresh. The audit findings that lean on its Status/Regenerating
  sections still hold.

The other listed files are unchanged, so those findings still hold. CI was
read, not observed to pass here. No simulation, netlisting or layout flow
was run for this re-audit.

## Re-audit for the PR #489 merge (2026-11-15)

One listed file changed in the merge of `origin/main` into
`feature/issue-456` (PR #489's conflict resolution) and was re-read against
the findings above; its hash is refreshed in the table:

- `.github/workflows/ci.yml` (**read** both diffs against the merge base
  `cbf0cd4`): both sides had edited it, and the merged file carries each
  side's change in full — the "Extracted post-layout DUT netlists are in
  sync with their reports" step's two `mk_extracted_dut.py --check`
  invocations re-pointed at the 20261114 reports (the #456 re-audit above),
  and the signoff job's "Layout provenance freshness" step (the #463
  re-audit above). Nothing else moved: no job, trigger, permission or pin
  changed on either side, so every finding above still holds. CI was read,
  not observed to pass here.

All nine listed hashes were re-computed against the merged tree and match
the tables (the #458/#470 refreshes of the README set still hold — this
branch touched none of those files). The other findings are unchanged. No
simulation, netlisting or layout flow was run for this re-audit.

## Re-audit for the PR #462 merge (2026-11-15)

Two listed rows changed in the merge of `origin/main` into
`feature/issue-450` (PR #462's conflict resolution); each now lists the hash
of the merged file it pins, re-computed from the live tree:

- `sim/README.md`: main's side (the #458 re-audit above covers its change);
  this branch did not touch the file.
- `sim/harness/README.md`: this branch's side (the #450 re-audit above
  covers its change); main did not touch the file since the branch's last
  main-merge.
- `layout/README.md`: main's side, likewise unchanged by this branch.

Both sides' re-audit sections are preserved. Nothing else in the tables
moved, so the findings above still hold. CI was read, not observed to pass
here. No simulation, netlisting or layout flow was run for this re-audit.
## Re-audit for issue #479 (2026-11-15)

One listed file changed on the issue #479 branch (`feature/issue-479`,
authored on top of `origin/main` at `5f0632d`, since merged forward) and was
re-read against the findings above; its hash is refreshed in the table:

- `sim/harness/README.md` (**read** the diff): renames one helper in the
  campaign API bullet list — `fmt` is now `sigfig` — because
  `sim/harness/campaign.py`'s significant-figures formatter and
  `sim/harness/script_helpers.py`'s fixed-decimal formatter both exported the
  name `fmt` (issue #479); the two behaviours are kept, only the names moved.
  The Quick start, Prerequisites, PVT grid, testbench-authoring, "What a run
  writes", Monte Carlo and xschem sections are untouched, so every
  reproduction command this inventory's Reproduction finding relies on is
  unchanged.

The other listed files are unchanged; in particular `README.md`, `LICENSE`,
`spec/gate-driver.md` and `.github/workflows/ci.yml` are untouched by this
branch, so those findings still hold. The renamed helpers are recorded but
**not** pinned here: `sim/harness/campaign.py`,
`sim/harness/script_helpers.py` and the seven bench runners that call them
carry no hash in this inventory. No simulation, netlisting or layout flow was
run for this re-audit; the rename is a pure name change with byte-identical
formatter output, verified by the harness test suites and an old-vs-new
equivalence battery on the PR (210 calls, 0 mismatches).

## Re-audit for issue #502 (2026-11-15)

One listed file changed on the issue #502 branch (`feature/issue-502`, on
top of `origin/main` at `89390e0`) and was re-read against the findings
above; its hash is refreshed in the table:

- `layout/README.md` (**read** the diff): the "Generated layout drifts the
  same way, and #463 made it checked" paragraph gains a dated same-klt
  comparison record for the #467 generator refactor (merged as PR #478):
  regeneration from pre-#478 main (`d46e492`) and from main (`89390e0`)
  under one host `klt 0.9.3.dev3+gd5d57daf9a14` produced byte-identical
  GDS output (`cmp`: identical, both `736c92bb…`), so the refactor is
  GDS-neutral and `gate_driver_core.provenance.json`'s `generator.sha256`
  moved to the post-#467 generator with the committed GDS untouched
  (issue #502). The DRC/LVS status sections and the reproduction
  instructions the audit findings rest on are untouched.

The other listed files are unchanged; in particular `README.md`, `LICENSE`,
`spec/gate-driver.md` and `.github/workflows/ci.yml` are untouched by this
branch, so those findings still hold. As with the #463 re-audit, the
envelope, manifest item 10 and tier-report citation pins are refreshed for
the new inventory bytes. No simulation, netlisting, layout flow or
generator re-run happened as part of this audit; the same-klt generator
comparison summarized above was run into scratch directories outside the
tree and is recorded in `layout/README.md` and the issue #502 commit.

## Re-audit for the PR #498 second merge (2026-11-15)

`origin/main` moved again after the first PR #498 conflict-resolution merge
above, and this second merge brings the issue #479 and issue #502 re-audit
sections (and their hash-table refreshes) into this inventory from main.
The merged tree was re-checked against the findings above:

- `sim/harness/README.md`: main's issue #479 `fmt` -> `sigfig` rename is
  the version this merge brings in; the branch never touched that file, so
  the table row is main's refreshed hash, re-computed against the merged
  tree and matching.
- `layout/README.md` (**read** both diffs): main's issue #502 same-klt
  comparison paragraph and this branch's "Reproducibility" `--klt <path>`
  paragraph are different sections of the file, so the merge carries each
  side's change in full; the table row is re-computed against the combined
  file and refreshed.
- `.github/workflows/ci.yml` did not change on the main side of this
  second merge — the merged file is exactly this branch's version, and the
  #486 re-audit above describes it unchanged.

All nine listed hashes were re-computed against the final merged tree and
match the tables. The other findings are unchanged. No simulation,
netlisting or layout flow was run for this re-audit.

Post-merge re-pin (2026-11-15): a further merge of `origin/main` (`5c051fd`,
since `d46e492`: PRs #478/#484/#494/#496/#497/#506 and the intervening
generator-refresh commit `0f715ff`) into the issue #451 branch appended the
issue #479 and issue #502 re-audit sections above and moved two listed rows --
`sim/harness/README.md` (#479's rename re-audit) and `layout/README.md`
(#502's generator-comparison record). The issue #451 rows are unchanged; in
particular `ci.yml` did not move on either side, so the union row above still
matches the merged `ci.yml` byte for byte. The merged inventory's own hash
moved again, so the pins downstream of it were refreshed to the merged bytes:
`repo-hygiene.generic.json` `provenance.input.content_hash`, `manifest.json`
item 10, and both occurrences in `tier-report.json`. No simulation,
netlisting, layout flow or generator re-run happened as part of this re-pin.

## Re-audit for the second PR #471 merge (2026-11-15)

Two listed files changed in the merge of `origin/main` (`5c051fde`) into
`feature/issue-468` (PR #471's second conflict resolution) and were re-read
against the findings above; their hashes are refreshed in the table:

- `sim/harness/README.md`: changed on main only — the #479 `fmt`→`sigfig`
  helper rename, already recorded in the #479 re-audit above. The merge
  takes main's side verbatim (re-hash matches), so that re-audit's
  findings hold unchanged here.
- `layout/README.md` (**read** the merged result against both sides): the
  merged file is a disjoint-section union of the three edits — this
  branch's #468 `common/` listing additions
  (`common/control_verdict.py` + its test, verifiable in the merged
  listing), main's #458 facet-table/status-row corrections, and main's
  #502 same-klt generator comparison record (the `736c92bb…` paragraph).
  `git diff origin/main -- layout/README.md` reduces to exactly the two
  #468 listing entries, so no main-side content was dropped or altered.
  The audit findings that lean on its Status/Regenerating sections still
  hold.

Every pinned file in both tables was re-hashed against the merged tree;
the other seven rows are byte-identical to their pins, so those findings
hold. CI was read, not observed to pass here. No simulation, netlisting or
layout flow was run for this re-audit; the ERC-control equivalence
re-establishment that accompanied this merge is recorded in the PR
conversation, not here (it touches no pinned file).

## Re-audit for issue #492 (2026-11-15)

One listed file changed on the issue #492 branch (`feature/issue-492`,
authored on top of `origin/main` at `ec0ee77`) and was re-read against the
findings above. Its hash is refreshed in the table for the **merged** bytes:
this re-audit was re-derived while resolving the branch's merge with a main
that had since taken #479 and #502, so the pinned `layout/README.md` is the
merge of this branch's change with #502's same-klt comparison paragraph
(recorded in the #502 re-audit above):

- `layout/README.md` (**read** the diff): the "Reproducibility: pin the klt
  install (#190)" section's pinned-install recipe is restated in the
  throwaway-environment form the ERC section already uses
  (`uvx --from "git+https://github.com/2AMLogic/klayout-tools@<rev>" klt …`,
  or a scratch `uv venv` from the same pinned source) instead of a bare
  `uv tool install --from` into the host's shared tool paths — a
  host-mutating step agents working on this repo are not permitted to run —
  and the before-trusting-a-re-run sentence now names both
  `provenance.deck.content_hash` and `provenance.klt_version`. The
  section's point (pin the revision; a content-hash mismatch means the deck
  build moved, not the layout), the klayout-tools#1149/#1154 history and
  the `sha256:6a323622…` reference triple are unchanged, and line 576's
  bare-install mention survives only as the drift hazard it always was.
  `verification/signoff/README.md` (mentioned in prose above, not pinned in
  the hash table) also gained a sentence directing shared-host grading
  installs into a throwaway venv or `uvx` — no cascade cost. No findings
  change.

The other listed files are unchanged relative to the merged tree
(`sim/harness/README.md` carries #479's recorded rename and nothing from this
branch), so those findings still hold. The envelope, manifest item 10 and
tier-report citation pins are refreshed for the new inventory bytes. No
simulation, netlisting, layout flow or generator re-run happened as part of
this audit.
## Re-audit for the PR #489 second merge (2026-11-15)

`origin/main` moved again after the first PR #489 conflict-resolution merge
above, and this second merge brings the issue #479 and issue #502 re-audit
sections (and their hash-table refreshes) into this inventory from main.
The merged tree was re-checked against the findings above:

- `.github/workflows/ci.yml` did **not** change on the main side of this
  second merge — branch-vs-main the only difference remains the AC 4
  re-point recorded in the first PR #489 merge section above, so its table
  hash is unchanged and still matches.
- The issue #479 (`sim/harness/README.md`) and issue #502
  (`layout/README.md`) table rows this merge brings in were re-computed
  against the merged tree and match.

All nine listed hashes were re-computed against the final merged tree and
match the tables. The other findings are unchanged. No simulation,
netlisting or layout flow was run for this re-audit.

## Re-audit for the PR #462 second merge (2026-11-15)

`origin/main` moved again after the first PR #462 conflict-resolution merge
above, and this second merge brings the issue #479 and issue #502 re-audit
sections (and their hash-table refreshes) into this inventory from main.
The merged tree was re-checked against the findings above:

- `sim/harness/README.md`: the merged file now carries this branch's
  "device-runner driver" section (the #450 re-audit above) **and** main's
  issue #479 `fmt` -> `sigfig` rename in the campaign API bullet list —
  different sections of the file, so the merge keeps both; the table row is
  re-computed against the combined file and refreshed.
- `layout/README.md`: main's issue #502 same-klt paragraph is the version
  this merge brings in; this branch has never touched the file, so the row
  is main's refreshed hash, re-computed and matching.
- `.github/workflows/ci.yml`, `README.md`, `sim/README.md` did not change
  on the main side of this second merge beyond what the existing rows
  already name; re-computed against the merged tree and matching.

All nine listed hashes were re-computed against the final merged tree and
match the tables. The other findings are unchanged. No simulation,
netlisting or layout flow was run for this re-audit.

## Re-audit for issue #472 / the PR #473 merge (2026-11-15)

Two listed files changed — one by the issue #472 branch, one via the merge
of `origin/main` into it (merge base `0f25e3c9`) — and were re-read against
the findings above; their hashes are refreshed in the tables:

- `.github/workflows/ci.yml` (**read** the diff): the issue #472 branch adds
  a `klt report-runner unit tests` step to `test`
  (`python3 layout/common/test_klt_report.py`) and the matching row in the
  header table — the shared `klt` runner every layout/ signoff script goes
  through now has both legs checked against the caller's `ok_codes`, with one
  copy of the failure block (issue #472). The merge carries main's side in
  full: the signoff job's "Layout provenance freshness" step (the issue #463
  re-audit above). The job's charter is extended with one more PDK-free
  unit-test step of the same class as the existing ones; the CI finding above
  (what the workflow checks) still holds and now covers one more PDK-free
  test. CI was read, not observed to pass here.
- `layout/README.md` (**read** the diff, via the merge): the issue #502
  re-audit section above records the same-klt generator comparison paragraph
  this merge brings in; the merged file's hash matches that section's table
  row, and this branch made no edit of its own to the file (as of this
  merge — the issue #492 branch's own restate of the pinning recipe edits
  the same file, recorded and pinned in the issue #492 re-audit above and
  the second merge section below).

The other listed files are unchanged by the branch; the merge's updates to
`README.md`, `sim/README.md` and `sim/harness/README.md` (the issue #479
`fmt` -> `sigfig` rename) are the versions the existing table rows already
name, re-computed against the merged tree and matching. No simulation,
netlisting or layout flow was run for this re-audit.

## Re-audit for the PR #462 third merge (2026-11-16)

`origin/main` moved again after the second PR #462 conflict-resolution merge
above (#473: the issue #472 `klt` report-runner refactor and its re-audit
section), and this third merge brings that section and the ci.yml change
into this inventory from main. The merged tree was re-checked against the
findings above:

- `.github/workflows/ci.yml` (**read** the diff): the merge brings main's
  issue #472 side in full — the `klt report-runner unit tests` step and its
  header-table row; this branch has never touched the file, so the merged
  file is main's version and the table row is re-computed against it and
  refreshed.
- `sim/harness/README.md`: main did not change the file on its side of this
  merge; the merged file is still this branch's combined version (the #450
  device-runner-driver section plus main's issue #479 `fmt` -> `sigfig`
  rename) named by the second-merge section above; the row is re-computed
  and matching.
- `layout/README.md`, `README.md`, `sim/README.md` and the other listed
  files are byte-identical in both parents of this merge; rows re-computed
  and matching.

All nine listed hashes were re-computed against the final merged tree and
match the tables. The other findings are unchanged. No simulation,
netlisting or layout flow was run for this re-audit.

## Re-audit for the PR #498 third merge (2026-11-16)

One listed file changed in the merge of `origin/main` into
`feature/issue-486` (PR #498's conflict resolution) and was re-read against
the findings above; its hash is refreshed in the table:

- `.github/workflows/ci.yml` (**read** both diffs against the merge base
  `5c051fd`): both sides had edited it this time — this branch's
  `klt_env resolver + runner --klt plumbing unit tests` step (the #486
  re-audit above) and main's `klt report-runner unit tests` step (the
  #472/#473 merge re-audit above) are additions of the same class, and the
  merge carries each side's change in full; the table row is re-computed
  against the combined file and refreshed. Nothing else moved, so every
  finding above still holds. CI was read, not observed to pass here.

All other listed hashes were re-computed against the merged tree and match
the tables. As with the #502 re-audit, the envelope, manifest item 10 and
tier-report citation pins are refreshed for the new inventory bytes. No
simulation, netlisting or layout flow was run for this re-audit.

## Re-audit for the PR #489 third merge (2026-11-16)

`origin/main` moved again after the PR #489 second merge above — PR #473
(issue #472) landed on main carrying the `klt report-runner unit tests`
step — so the second-merge section's statement that `ci.yml` did not change
on the main side held for that merge but does not hold for this one, and
the merged `.github/workflows/ci.yml` was re-read (**read** both diffs
against the merge base `5c051fd`): it now carries each side's change in
full — the "Extracted post-layout DUT netlists are in sync with their
reports" step's two `mk_extracted_dut.py --check` invocations re-pointed at
the 20261114 reports (the #456 re-audit above) on the branch side, and the
`klt report-runner unit tests` step plus its header-table row
(`layout/common/test_klt_report.py`, issue #472) on the main side. Nothing
else moved: no job, trigger, permission or pin changed on either side, and
the new step is one more PDK-free unit test of the same class as the
existing ones, so the findings above still hold and the CI table row is
re-pinned for the merged bytes (the hash above supersedes both the second
PR #489 merge's value and main's pre-merge value). CI was read, not
observed to pass here.

All nine listed hashes were re-computed against the final merged tree and
match the tables, including the refreshed `ci.yml` row. The other findings
are unchanged. No simulation, netlisting or layout flow was run for this
re-audit.

## Re-audit for issue #499 (2026-11-16)

One listed file changed on the issue #499 branch (`feature/issue-499`, on top
of `origin/main` at `e498a877`) and was re-read against the findings above;
its hash is refreshed in the table:

- `.github/workflows/ci.yml` (**read** the diff): adds one
  `python3 scripts/tests/test_run_tests.py` line to the existing
  `Evidence-store and manifest-check unit tests` step of `test` (and names it
  in that step's comment) — the regression test for the `run_tests.py`
  per-module `==` header flush (issue #499), required by lint step 5/5's
  every-tracked-test-run-by-CI check. `lint`, the harness self-test and the
  `signoff` job are unchanged, so the CI finding still holds; the new step
  line was observed passing locally (`npm test` 16/16 modules after this
  re-audit's pin cascade; CI itself was read, not observed).

The other listed files are unchanged for #499. As with the #368 re-audit,
the envelope, manifest item 10 and tier-report citation pins are refreshed
for the new inventory bytes. No simulation, netlisting or layout flow was
run for this re-audit.

Post-merge re-pin (2026-11-16): a third merge of `origin/main` (`e498a877`,
since `5c051fd`: PR #473 -- issue #472's `klt report-runner unit tests` step
and `klt_report.run_klt`'s keyword-only `ok_codes` -- and PR #489, issue
#456's third conflict-resolution merge carrying the 20261114 extracted-DUT
re-points, the oxide-safety record pair and the stored-evidence fix) into
the issue #451 branch. The merged `.github/workflows/ci.yml` was re-read
(**read** both diffs against the merge base `5c051fd`): it carries each
side's change in full -- this branch's `Negative-control klt-binary unit
tests` step plus its header-table row (re-aligned by one space to the
table's column width in this merge), and main's `klt report-runner unit
tests` step, its header-table row and the 20261114 `mk_extracted_dut.py
--check` re-points. No job, trigger, permission or grader pin moved on
either side, so the findings above still hold, and the CI table row is
re-pinned for the merged union bytes (the hash above supersedes both this
branch's `7793805a…` value and main's `7256f033…` value). Recorded but
**not** pinned here: main's `layout/common/klt_report.py` keyword-only
`ok_codes` refactor, matched in this merge by the one-character
keyword-only fix to the `fake_run_klt` stub in
`layout/test_negative_control_klt_binary.py` (neither file is listed in
this inventory). All nine listed hashes were re-computed against the final
merged tree and match the tables. The merged inventory's own hash moved
again, so the pins downstream of it were refreshed to the merged bytes and
the report re-rendered with the pinned grader (`879d39ba`):
`repo-hygiene.generic.json` `provenance.input.content_hash`, `manifest.json`
item 10, and both occurrences in `tier-report.json`. No simulation,
netlisting, layout flow or generator re-run happened as part of this re-pin.
## Re-audit for the issue #492 second merge (2026-11-16)

`origin/main` moved again after the issue #492 re-audit above resolved this
branch's first conflict-resolution merge — PR #473 (issue #472) landed on
main carrying the `klt report-runner unit tests` step, and the PR #489
record gained its third-merge section — so the four signoff cascade files
(`repo-hygiene.inventory.md`, `repo-hygiene.generic.json`, `manifest.json`,
`tier-report.json`) conflicted again. The merged tree was re-checked against
the findings above:

- `.github/workflows/ci.yml` changed on the main side only (this branch has
  never edited it): the merged file is byte-identical to `origin/main`'s and
  carries each side's history in full — the #456 report re-point and #472's
  test step — so its table row already names the merged bytes; re-computed
  against the final merged tree, it matches.
- `layout/README.md` did not change on the main side of this merge: the
  merged bytes are exactly the ones the issue #492 re-audit above pinned
  (this branch's recipe restate merged with #502's same-klt paragraph), and
  its row re-computed against the final merged tree matches. The issue #472
  re-audit's "no edit of its own" claim above is scoped to that merge's
  pre-#492 state.
- `repo-hygiene.inventory.md` itself: both sides appended dated re-audit
  sections and both are kept (this branch's issue #492 section and main's
  second/third merge and issue #472 sections, all above); this section is
  the only new prose on the branch side.

The other listed files are unchanged by both sides of this merge; all nine
listed hashes were re-computed against the final merged tree and match the
tables. The other findings are unchanged. The envelope, manifest item 10 and
tier-report citation pins are refreshed for the new inventory bytes. No
simulation, netlisting or layout flow was run for this re-audit.

## Re-audit for the PR #462 fourth merge (2026-11-16)

`origin/main` moved again after the third PR #462 conflict-resolution merge
above — PR #489 (the issue #456 branch) landed on main carrying its three
re-audit sections above and the extracted-DUT report re-point, with the
docs-guide and sim-bounds updates (#505, #507) merged on top — and this
fourth merge brings those sections and changes into this inventory from
main. The merged tree was re-checked against the findings above:

- `.github/workflows/ci.yml` (**read** the diff against the merge base
  `3a4ee5a`): the merge brings main's side in full — the "Extracted
  post-layout DUT netlists are in sync with their reports" step's two
  `mk_extracted_dut.py --check` invocations re-pointed at the 20261114
  extracted reports (the #456 re-audit above). This branch has never
  touched the file, so the merged file is main's version and the table row
  is re-computed against it and refreshed (superseding the third-merge
  section's value).
- `README.md`, `LICENSE`, `spec/gate-driver.md`, `design/README.md`,
  `sim/README.md`, `sim/harness/README.md`, `layout/README.md` and
  `design/gate-driver-characterization.md` are byte-identical in both
  parents of this merge; rows re-computed and matching. Main's #505/#507
  changes touch `WORK_LOG.md`, `sim/harness/script_helpers.py`,
  `sim/mc_to_yield.py` and their tests, and the LVS report set — none of
  them is listed in this inventory.

All nine listed hashes were re-computed against the final merged tree and
match the tables. The other findings are unchanged. No simulation,
netlisting or layout flow was run for this re-audit.

## Re-audit for the PR #462 fifth merge (2026-11-16)

`origin/main` moved again after the fourth PR #462 conflict-resolution merge
above — PR #503 (the issue #492 branch) landed on main carrying the issue
#492 re-audit section and the issue #492 second-merge section above, with
the throwaway-environment install recipe — and this fifth merge brings
those sections and the change into this inventory from main. The merged
tree was re-checked against the findings above:

- `layout/README.md` (**read** the diff): the merge brings main's issue
  #492 side in full — the "Reproducibility: pin the klt install (#190)"
  section now restates the pinned-install recipe in the throwaway
  `uvx --from` / scratch `uv venv` form instead of a bare
  `uv tool install` into the host's shared tool paths, and the
  before-trusting-a-re-run sentence names both
  `provenance.deck.content_hash` and `provenance.klt_version`. This branch
  has never touched the file, so the merged file is main's version and the
  table row is re-computed against it and refreshed.
- `sim/harness/README.md`: main did not change the file on its side of this
  merge; the merged file is still this branch's combined version (the #450
  device-runner-driver section plus main's issue #479 `fmt` -> `sigfig`
  rename) named by the second-merge section above; the row stays this
  branch's hash and matches the live file (main's pre-merge row named
  main's driver-less bytes and does not apply to the merged tree).
- `README.md`, `LICENSE`, `spec/gate-driver.md`, `.github/workflows/ci.yml`,
  `design/README.md`, `sim/README.md` and
  `design/gate-driver-characterization.md` are byte-identical in both
  parents of this merge; rows re-computed and matching.

All nine listed hashes were re-computed against the final merged tree and
match the tables. The other findings are unchanged. No simulation,
netlisting or layout flow was run for this re-audit.

## Re-audit for the third PR #471 merge (2026-11-16)

`origin/main` moved again after the second PR #471 merge above, and the four
signoff cascade files (`repo-hygiene.inventory.md`, `repo-hygiene.generic.json`,
`manifest.json`, `tier-report.json`) conflicted again. Two listed files changed
in the merge of `origin/main` (at `592292f3`) into `feature/issue-468` and were
re-read against the findings above; their hashes are refreshed in the tables:

- `.github/workflows/ci.yml` (**read** both diffs against the merge base
  `5c051fde`): both sides had edited it — this branch's
  `Negative-control verdict unit tests` step (the issue #468 re-audit above)
  and main's `klt report-runner unit tests` step plus its header-table row
  (the issue #472 / PR #473 merge re-audit above). The merged file carries
  each side's change in full; no job, trigger, permission, concurrency
  setting or pin moved, so the findings above still hold. CI was read,
  not observed to pass here.
- `layout/README.md` (**read** the merged result against both sides): the
  merged file is a disjoint-section union of this branch's #468 `common/`
  listing additions (`git diff origin/main -- layout/README.md` reduces to
  exactly the two #468 listing entries) and main's side — the #458
  facet-table/status-row corrections, #502's same-klt generator comparison
  paragraph and #492's throwaway-environment restate of the pinned-install
  recipe, all recorded in the re-audits above. The audit findings that lean
  on its Status/Regenerating sections still hold.

Every pinned file in both tables was re-hashed against the final merged
tree; the other listed rows are byte-identical to their pins, so those
findings hold. The envelope, manifest item 10 and tier-report citation pins
are refreshed for the new inventory bytes. No simulation, netlisting or
layout flow was run for this re-audit.

## Re-audit for the issue #451 fourth merge (2026-11-16)

`origin/main` moved again after the issue #451 third-merge re-pin above —
tip now `44ba942`, with PR #471's merge (the issue #468 control-verdict
work), PR #525 (issue #508's `campaign.dropped_note` call fix) and the docs
guide-update PRs among the new commits — and the four signoff cascade files
(`repo-hygiene.inventory.md`, `repo-hygiene.generic.json`, `manifest.json`,
`tier-report.json`) conflicted again. Two listed files changed in this merge
of `origin/main` into `feature/issue-451` and were re-read against the
findings above; their hashes are refreshed in the tables:

- `.github/workflows/ci.yml` (**read** both diffs against the merge base
  `e498a877`): both sides had edited it — this branch's `Negative-control
  klt-binary unit tests` step plus its header-table row (the issue #451
  re-audit above) and main's `Negative-control verdict unit tests` step for
  `layout/common/test_control_verdict.py` plus its header-table row (the
  issue #468 branch's, recorded in the third PR #471 merge re-audit above).
  The merged file carries each side's change in full; no job, trigger,
  permission, concurrency setting or grader pin moved, so the findings above
  still hold. CI was read, not observed to pass here.
- `layout/README.md`: changed on the main side only (this branch has not
  edited it since the merge base) — the issue #468 `common/` listing
  additions and the issue #492 throwaway-environment restate of the
  pinned-install recipe, both already recorded in the re-audit sections
  above. The merge takes main's side verbatim; re-computed against the
  final merged tree, its table row matches.

The other seven listed files are unchanged by both sides of this merge; all
nine listed hashes were re-computed against the final merged tree and match
the tables. The other findings are unchanged. Recorded but **not** pinned
here: main's `layout/common/control_verdict.py` and its test, and issue
#508's `sim/harness/campaign.py` refactor — none is listed in this
inventory. The envelope, manifest item 10 and tier-report citation pins are
refreshed for the new inventory bytes, and the report is re-rendered with
the pinned grader (`879d39ba`). No simulation, netlisting, layout flow or
generator re-run happened as part of this re-audit.

## Re-audit for issue #515 (2026-11-16)

One listed file changed on the issue #515 branch (`feature/issue-515`, on top
of `origin/main` at `57cf193`) and was re-read against the findings above;
its hash is refreshed in the table:

- `sim/harness/README.md` (**read** the diff): adds one paragraph to the
  section documenting that the harness pins every ngspice invocation to a
  single thread, stating where the standalone `sim/*/run_*.py` experiments
  that bypass `compose_deck()` now get the same pin — from
  `harness/script_helpers.control_preamble()`, the one home for the
  `num_threads=1` setting plus the `width`/`height`/`numdgt` batch-table
  sizing, which `run_corner_deck()` inserts into every staged
  `control.spice` and self-staging scripts call directly, because a
  hand-typed per-script copy had already drifted into omitting the pin once
  (issue #515). The paragraph is documentation of an already-recorded
  behavior and adds no new reproduction command; the Quick start,
  Prerequisites, PVT grid, testbench-authoring, "What a run writes", Monte
  Carlo and xschem sections are untouched, so every reproduction command
  this inventory's Reproduction finding relies on is unchanged, and no
  README-content, spec-table or CI finding moves.

The other listed files are unchanged; in particular `README.md`, `LICENSE`,
`spec/gate-driver.md` and `.github/workflows/ci.yml` are untouched by this
branch, so those findings still hold. The hoisted preamble's code home and
its callers — `sim/harness/script_helpers.py`, the bench runners it now
serves and `sim/test_harness_script_helpers.py` — are recorded but **not**
pinned here: none is listed in this inventory. No simulation, netlisting or
layout flow was run for this re-audit. The envelope, manifest item 10 and
tier-report citation pins are refreshed for the new inventory bytes.

## Re-audit for the PR #517 merge (2026-11-16)

`origin/main` moved after this branch's inventory refresh, and the four
signoff cascade files (`repo-hygiene.inventory.md`,
`repo-hygiene.generic.json`, `manifest.json`, `tier-report.json`) plus
`layout/ground_rail_negative_control.py` conflicted in the merge of
`origin/main` (tip `9b45b29`) into `feature/issue-480`. The merged tree was
re-checked against the findings above:

- `sim/harness/README.md`: changed on the main side only — the issue #515
  preamble-hoisting paragraph, recorded by the re-audit section above. The
  merge takes main's side verbatim (re-hash matches), so that re-audit's
  findings hold unchanged here.
- `layout/README.md`: changed on the branch side only (the #480 same-klt
  regeneration record in the drift paragraph, recorded in this PR's own
  refresh); main has made no `layout/README.md` change since the merge base
  `44ba942`, so the merged bytes are exactly the ones this PR's row already
  pins — re-computed against the merged tree, it matches.
- `.github/workflows/ci.yml`: changed on the main side only — #451's
  `93fe90b` added the `Negative-control klt-binary unit tests` step and its
  header-table row (the branch made no `ci.yml` change since the merge base
  `44ba942`, so no side-by-side union was needed); the merge takes main's
  side verbatim — re-computed against the merged tree, its row matches.
- `layout/ground_rail_negative_control.py` (conflicted, **not** listed in
  this inventory): both sides had edited `main()`'s try block — this PR
  widened the catch to `(GenError, klt_report.KltRunError)` (the
  `KltRunError` path is `check_gate_driver_core.routed_metal_components`),
  and #451's merged form threads the `klt_env.require_klt()` binary down
  into `_verdict(klt, …)`. The resolution keeps both: main's threaded-binary
  calls plus this PR's widened catch.

All nine listed hashes were re-computed against the final merged tree and
match the tables. The other findings are unchanged. The merged inventory's
own hash moved, so the pins downstream of it were refreshed to the merged
bytes: `repo-hygiene.generic.json` `provenance.input.content_hash`,
`manifest.json` item 10, and both occurrences in `tier-report.json`. No
simulation, netlisting, layout flow or generator re-run happened as part of
this re-audit; the generator the provenance pin attests (`4ce5b530…`) is
byte-identical to the merged tree's (main made no generator change since
the merge base).

## Re-audit for issue #528 (2026-11-17)

Two listed files changed on the issue #528 branch (`feature/issue-528`, on
top of `origin/main` at `ab75e017`) and were re-read against the findings
above; their hashes are refreshed in the tables:

- `.github/workflows/ci.yml` (**read** the diff): the `signoff` job's
  "Layout provenance freshness" step changes only in its explanatory
  comment, which now records that the provenance record pins the
  generator's `layout/common/` import closure (`generator_deps: klt_env,
  klt_report`) beside the committed GDS, its source netlist and its
  generator. No job, step or pin otherwise moves -- `lint`, the harness
  self-test, the checker regression tests and the grader pin `879d39ba`
  are unchanged -- so the CI finding still holds. CI was read, not
  observed to pass here.
- `layout/README.md` (**read** the diff): the "Reproducibility: pin the
  klt install (#190)" section's drift paragraph gains the #528
  provenance-deps refresh record: the generator edit that derives
  `generator_deps` was measured GDS-neutral the same way as #480's
  refactor (regenerated from main `ab75e017` and from the branch head
  under the same host klt `0.9.3.dev234+g5ed4e55bffbd`, both into scratch
  directories, all 41 GDS outputs byte-identical, the top cell again
  hashing `736c92bb…`), so the generator pin moves to `2761d48e…` with the
  committed GDS bytes untouched, `generator_deps` pins the two
  `layout/common/` modules the #517 refactor made behavioural (`klt_env`
  `9d33447…`, `klt_report` `1b81a82…`), and the set is derived from the
  live generator's own imports (transitively) rather than trusted from the
  record. The paragraph also records the #528 measurement that motivated
  the change: all six commits that ever touched the two helpers changed
  them without touching the GDS. The DRC/LVS/ERC status sections and the
  reproduction instructions the audit findings rest on are untouched.

The other listed files are unchanged by this branch, so those findings
still hold. As with the #463 re-audit, the envelope, manifest item 10 and
tier-report citation pins are refreshed for the new inventory bytes, and
the report is re-rendered with the pinned grader (`879d39ba`). The
same-klt generator comparison the refreshed pins rest on was run for the
change itself (recorded in the README paragraph above), not as part of
this audit; no simulation, netlisting or layout flow was run for this
re-audit.

## Re-audit for the PR #498 fourth merge (2026-11-17)

`origin/main` moved again after the PR #498 third merge above — tip now
`ccd614de`, with PRs #514/#517/#525/#529/#530/#531/#533 and the intervening
generator-refresh and docs commits among the new ones — so the four signoff
cascade files (`repo-hygiene.inventory.md`, `repo-hygiene.generic.json`,
`manifest.json`, `tier-report.json`) conflicted again. Three listed files
changed in this merge of `origin/main` into `feature/issue-486` and were
re-read against the findings above; their hashes are refreshed in the tables:

- `.github/workflows/ci.yml` (**read** both diffs against the branch's last
  main-merge point): both sides had edited it — this branch's `klt_env
  resolver + runner --klt plumbing unit tests` step plus its header-table row
  (the #486 re-audit above) and main's `Negative-control verdict unit tests`
  step for `layout/common/test_control_verdict.py` plus its row (the issue
  #468 branch's, recorded in the third PR #471 merge re-audit above), main's
  `Negative-control klt-binary unit tests` step for
  `layout/test_negative_control_klt_binary.py` plus its row (the issue #451
  re-audit above), main's #456 re-point of the two `mk_extracted_dut.py
  --check` invocations at the 20261114 extracted-DUT reports (the first PR
  #489 merge re-audit above), and #528's comment-only change to the signoff
  job's "Layout provenance freshness" step (recording `generator_deps`,
  the issue #528 re-audit above). The merged file carries each side's change
  in full; no job, trigger, permission, concurrency setting or grader pin
  moved, so the findings above still hold. CI was read, not observed to
  pass here.
- `layout/README.md` (**read** the merged result against both sides): the
  merged file is a disjoint-section union of this branch's "Reproducibility"
  `--klt <path>` paragraph and main's side — the #492 throwaway-environment
  restate of the pinned-install recipe (naming both
  `provenance.deck.content_hash` and `provenance.klt_version`), the #468
  negative-control facet-table row, #517's same-klt regeneration record for
  the #480 `run_klt_json` refactor and #528's provenance-deps record, all
  already recorded in the re-audit sections above. The audit findings that
  lean on its Status/Regenerating sections still hold.
- `sim/harness/README.md`: changed on the main side only (this branch has
  never touched it) — the issue #515 preamble-hoisting paragraph, recorded
  by the re-audit section above. The merge takes main's side verbatim;
  re-computed against the final merged tree, its table row matches.

The other six listed files are unchanged by both sides of this merge (their
HEAD-vs-main diffs are empty); all nine listed hashes were re-computed
against the final merged tree and match the tables. The other findings are
unchanged. The envelope, manifest item 10 and tier-report citation pins are
refreshed for the new inventory bytes, and the report is re-rendered with
the pinned grader (`879d39ba`). No simulation, netlisting, layout flow or
generator re-run happened as part of this re-audit.

## Re-audit for the PR #462 sixth merge (2026-11-17)

`origin/main` moved again after the fifth PR #462 conflict-resolution merge
above — main gained the issue #528 chain (`klt_env` resolver plumbing, the
provenance `generator_deps` pin and its re-audit section), PR #533's
WORK_LOG/WORK_PLAN refresh and PR #534's docs-guide update, plus PR #498's
own re-audit sections landing with `feature/issue-486` — and the four
signoff cascade files (`repo-hygiene.inventory.md`,
`repo-hygiene.generic.json`, `manifest.json`, `tier-report.json`) plus
`sim/test_harness_campaign.py` conflicted. The merged tree was re-checked
against the findings above:

- `sim/harness/README.md` changed on **both** sides and auto-merged to the
  union: this branch's "The device-runner driver: `campaign.run_device_main`"
  section plus main's new paragraph on `script_helpers.control_preamble()`
  being the one home for the ngspice thread pin (issue #515). The row is
  re-pinned for the merged union bytes (the hash above supersedes this
  branch's `f67f77a0…` value and main's `b19c7b33…` value); each claim in
  main's new paragraph was checked against the code it documents
  (`sim/harness/script_helpers.py`).
- `layout/README.md` changed on the main side only (this branch has never
  edited it): the merged file is main's version and the row is re-computed
  against it and refreshed (`49bfde65…`, the #528 re-audit's value).
- `.github/workflows/ci.yml` changed on the main side only: the merged row
  is main's #528-refreshed value (`217aa32c…`), re-computed and matching.
- `sim/test_harness_campaign.py` (not listed in this inventory): the merge
  conflict was the import block only — this branch's `contextlib`/`io` (the
  `RunDeviceMainTests` driver suite) and main's `ast`/`re` (the #520
  bound-prose source guards) united alphabetically; both sides' test classes
  are kept and the merged suite passes (84 tests).
- Both sides' appended re-audit sections are kept in event order (this
  branch's #450 re-audit and #462 third/fourth/fifth merge sections, main's
  #486 re-audit, #498 third/fourth merge, third #471, #451 fourth, #515,
  #517 and #528 sections).

All nine listed hashes were re-computed against the final merged tree and
match the tables. The envelope, manifest item 10 and tier-report citation
pins are refreshed for the final merged inventory bytes. No simulation,
netlisting or layout flow was run for this re-audit.


## Re-audit for the PR #513 merge (2026-11-17)

`origin/main` moved past the issue #499 re-audit above (six more dated
sections: the issue #492 second merge, the third PR #471 merge, the issue
#451 fourth merge, issue #515, the PR #517 merge and issue #528), so the
four signoff cascade files (`repo-hygiene.inventory.md`,
`repo-hygiene.generic.json`, `manifest.json`, `tier-report.json`)
conflicted while merging `origin/main` into the issue #499 branch
(`feature/issue-499`, PR #513). The merged tree was re-checked against the
findings above:

- `.github/workflows/ci.yml` changed on **both** sides of this merge and
  auto-merged to the union: this branch's
  `python3 scripts/tests/test_run_tests.py` line in the
  `Evidence-store and manifest-check unit tests` step (issue #499) plus
  main's `Negative-control verdict unit tests` and
  `Negative-control klt-binary unit tests` steps, their header-table rows
  and the #528 provenance-freshness comment re-point. No job, trigger,
  permission or grader pin moved on either side, so the findings above
  still hold, and the CI table row is re-pinned for the merged union bytes
  (the hash above supersedes this branch's `b271fe5d…` value and main's
  `83d6cdd4…` value).
- All nine listed hashes were re-computed against the final merged tree
  and match the tables, including the refreshed `ci.yml` row. No other
  listed file changed on either side of this merge.

Both sides' appended re-audit sections are kept (this branch's issue #499
section above and main's six sections above it), so the inventory bytes
moved again; the envelope, manifest item 10 and tier-report citation pins
are refreshed for the final merged inventory bytes. No simulation,
netlisting or layout flow was run for this re-audit.

## Re-audit for the second PR #513 merge (2026-11-17)

`origin/main` moved past the PR #513 merge above (tip now `d6d00b8`: the
PR #512 merge carrying the issue #500 `--klt` flag work, plus the PR #498
fourth merge re-audit section recorded above it), so the four signoff
cascade files (`repo-hygiene.inventory.md`, `repo-hygiene.generic.json`,
`manifest.json`, `tier-report.json`) conflicted again while merging
`origin/main` into the issue #499 branch (`feature/issue-499`, PR #513).
The merged tree was re-checked against the findings above:

- `.github/workflows/ci.yml` changed on the main side of this merge (the
  issue #500 `--klt` resolver/runner unit-test steps and their
  header-table rows) and auto-merged with this branch's
  `python3 scripts/tests/test_run_tests.py` line and comment in the
  `Evidence-store and manifest-check unit tests` step (issue #499), kept
  in full. No job, trigger, permission or grader pin moved on either
  side, so the findings above still hold, and the CI table row is
  re-pinned for the merged union bytes (the hash above supersedes both
  this branch's `c011d4f0…` value and main's `217aa32c…` value).
- `layout/README.md` changed on the main side only (this branch has never
  touched it); the merge takes main's side verbatim and its table row
  re-computes clean against the final merged tree.
- All nine listed hashes were re-computed against the final merged tree
  and match the tables, including the refreshed `ci.yml` row. No other
  listed file changed on either side of this merge.

Both sides' appended re-audit sections are kept in commit-time order
(main's PR #498 fourth merge section at 04:34, then this branch's PR #513
merge section at 04:42), so the inventory bytes moved again; the
envelope, manifest item 10 and tier-report citation pins are refreshed
for the final merged inventory bytes. The PR's own fix
(`scripts/run_tests.py` per-module header flush and its regression test)
is untouched by the merge: main never modified that file after the base.
No simulation, netlisting or layout flow was run for this re-audit.

## Re-audit for the PR #462 seventh merge (2026-11-17)

`origin/main` moved again after the sixth PR #462 merge above (tip now
`48f2be0b`: PR #513's two re-audit sections landing with `feature/issue-499`,
the PR #535 installed-Loom resync to v0.19.1306, and the PR #536/#537
docs-guide WORK_LOG/WORK_PLAN updates), so the four signoff cascade files
(`repo-hygiene.inventory.md`, `repo-hygiene.generic.json`, `manifest.json`,
`tier-report.json`) conflicted again. The merged tree was re-checked against
the findings above:

- `.github/workflows/ci.yml` changed on the main side only (the issue #499
  `python3 scripts/tests/test_run_tests.py` line and its comment refresh in
  the `Evidence-store and manifest-check unit tests` step); the merge takes
  main's side verbatim and the CI table row is re-pinned for the merged
  bytes. No job, trigger, permission or grader pin moved.
- This branch's own side since the sixth merge is the review fix only:
  `sim/uvlo-trip-verification/run_uvlo_trip.py` (`_fmt` -> `fixed`, four call
  sites in `_progress_detail`) and a `RunnerHookSmokeTests` regression test in
  `sim/test_harness_campaign.py`. Neither file is listed in this inventory;
  the merged suite passes (85 tests).
- Both sides' appended re-audit sections are kept in commit-time order (this
  branch's sixth merge at 04:56, then main's PR #513 merge sections at
  05:19/05:30).

All nine listed hashes were re-computed against the final merged tree and
match the tables. The envelope, manifest item 10 and tier-report citation
pins are refreshed for the final merged inventory bytes, and the report is
re-rendered with the pinned grader (`879d39ba`). No simulation, netlisting,
layout flow or generator re-run happened as part of this re-audit.

## Re-audit for issue #483 (2026-11-17)

One listed file changed on the issue #483 branch (`feature/issue-483`, on top
of `origin/main` at `4b6f2b73`) and was re-read against the findings above;
its hash is refreshed in the table:

- `sim/harness/README.md` (**read** the diff): adds a "The run envelope:
  `campaign.start_run` / `campaign.finish_run`" section documenting the shared
  head/tail that every recorded run's `main()` now goes through (common
  `-n/-j/--smoke/--no-write` flag parsing, PDK/ngspice discovery,
  evidence-store preflight, record-id minting and stamp parsing for
  `start_run`; `commit_run`, the printed `record`/`manifest`/`staged`/
  `status` block, the `anomalies` list and the PASS-status return for
  `finish_run`), and rewrites the dirty-tree disclosure paragraph: the
  "record will not be reproducible" warning moved from the device-runner
  driver's own copy (given by #450) into the shared envelope, so the mismatch
  campaigns disclose it too. The envelope section documents the same
  `sim/harness/campaign.py` this PR refactors; nothing outside that file's
  documentation moved -- the facet-table omission disclosed above is in
  `sim/README.md`, not here, and every reproduction command is untouched, so
  the Reproduction finding still holds.

The other listed files are unchanged; in particular `.github/workflows/ci.yml`
is untouched by this branch, so the CI finding still holds. The PR's other
three changed files (`sim/harness/campaign.py`,
`sim/low-side-power-switch-ronw-mismatch/run_ronw_mismatch.py`,
`sim/test_harness_campaign.py`) are not listed in this inventory and carry no
hash here. The envelope, manifest item 10 and tier-report citation pins are
refreshed for the new inventory bytes, and the report is re-rendered with the
pinned grader (`879d39ba`). No simulation, netlisting or layout flow was run
for this re-audit.

## Re-audit for issue #541 (2026-11-17)

One listed file changed on the issue #541 branch (`feature/issue-541`, on top
of `origin/main` at `1848f6f3`) and was re-read against the findings above;
its hash is refreshed in the table:

- `sim/harness/README.md` (**read** the diff): in "The run envelope:
  `campaign.start_run` / `campaign.finish_run`", narrows the "every recorded
  run's `main()` shares a head and a tail" sentence to the mismatch campaigns
  and device runners the envelope actually covers, and appends why
  `run_corners.py` (`harness/cli.py`) keeps its own head and tail (larger
  flag set; `--no-write` must stay a preflight-free debugging run) while
  still sharing the dirty-input-tree disclosure through the new
  `campaign.disclose_dirty_tree` helper (issue #541). The measured refutation
  of routing `cli.py` onto `start_run` is recorded on that issue; the
  envelope section's `start_run`/`finish_run` descriptions are unchanged, and
  every reproduction command is untouched, so the Reproduction finding still
  holds.

The other listed files are unchanged; in particular `.github/workflows/ci.yml`
is untouched by this branch, so the CI finding still holds. The PR's other
changed files (`sim/harness/campaign.py`, `sim/harness/cli.py`,
`sim/test_harness_campaign.py`) are not listed in this inventory and carry no
hash here. The envelope, manifest item 10 and tier-report citation pins are
refreshed for the new inventory bytes, and the report is re-rendered with the
pinned grader (`879d39ba`). No simulation, netlisting or layout flow was run
for this re-audit.

## Re-audit for issue #547 (2026-11-18)

One listed file changed on the issue #547 branch (`feature/issue-547`, on top
of `origin/main` at `7e41699`) and was re-read against the findings above;
its hash is refreshed in the table:

- `.github/workflows/ci.yml` (**read** the diff): adds a `merge_group:` trigger
  (no filters; the `pull_request` and `push` triggers are byte-unchanged) and
  plumbing so the lint job's append-only check takes its merge base from the
  queue's trial-merge event instead of falling back to `origin/main`: the Lint
  step gains `MG_BASE: ${{ github.event.merge_group.base_sha }}` and a two-line
  shell `if` that exports `MERGE_GROUP_BASE_SHA` on `merge_group` runs only, so
  `pull_request` and `push` runs see exactly the environment they saw before.
  `lint` still runs
  `.github/scripts/lint.sh --require-shellcheck --require-append-only`, and the
  harness self-test and `signoff` job are unchanged, so the CI finding still
  holds. CI was read, not observed to pass here.

The other listed files are unchanged. The PR's other changed files
(`sim/harness/evidence_lint.py`, `sim/test_evidence_store.py`) are not listed
in this inventory and carry no hash here; `evidence_lint.py` is reached only
through the same `sim/check_records.py --require-append-only` invocation the
workflow already runs, and its merge-group fallback removal (fail closed on an
unresolvable base) tightens the check the CI finding already asserts. The
envelope, manifest item 10 and tier-report citation pins are refreshed for the
new inventory bytes, and the report is re-rendered with the pinned grader
(`879d39ba`). No simulation, netlisting or layout flow was run for this
re-audit.
## Re-audit for issue #511 (2026-11-18)

The item-10 binding migrates from a hand-maintained markdown hash chain to
the klt attestation producer (operator ruling 2026-11-15: keep every pin,
fix the record format in klayout-tools; klayout-tools #5862 shipped the
missing mode as `attest: "yaml"`, PR #6322, merge `33df0b12`). Nothing in
this re-audit relaxes an audit finding; every finding above still holds.
Changes:

- **The envelope is now produced, not hand-written.** A new klt item-10
  attestation inventory, `verification/signoff/repo-hygiene.attest.json`,
  lists the same audited files this table always listed — `README.md`,
  `LICENSE`, `spec/gate-driver.md`, the five reproduction documents and this
  audit file itself as raw-byte entries — and declares the three audit
  commands the original #289 audit executed PDK-free (`sim/check_records.py`,
  `sim/run_corners.py --list`, `.github/scripts/lint.sh`), which
  `klt signoff --attest 10` runs at attest time. The envelope
  (`repo-hygiene.generic.json`) is that command's output; the manifest pins
  the attest inventory's hash through it, exactly as it pinned this file's
  hash before.
- **`ci.yml` is pinned by canonical YAML parse, not raw bytes.** The
  inventory entry is `{"path": ".github/workflows/ci.yml", "attest": "yaml",
  "select": "jobs.signoff"}`. Choice and why: the property T1 item 10 audits
  in CI is that the harness and evidence formats stay valid under a live
  gate — the signoff job. Scoping the pin to `jobs.signoff` keeps that
  property bound (a `continue-on-error: true` on a signoff step, a removed
  step or a changed `run:` is still drift) while the routine
  add-a-test-step PR — the edit that put #461 and #498 through three
  conflict cycles each — moves no pin at all. Whole-document was rejected
  for exactly that reason: it would have kept every step addition a chain
  refresh, the starvation this issue records. Edits to the other jobs stay
  bound mechanically by `.github/scripts/lint.sh` step 5/5 (every tracked
  `test_*.py` must be named by a non-comment line of the workflow), which
  is not pinned here but is cited by the CI finding above; the canonical
  algorithm is the grader's named `sha256-canonical-yaml-v1`
  (klayout-tools #5862), so a comment-only, whitespace-only, key-reorder or
  anchor/alias refactor of the file is not drift, and the repo duplicates
  none of it.
- **The grader pin moved, `879d39ba` to `33df0b12`** (this file's own
  signoff job changed, which is itself a gate change and why the re-attest
  below was required); see `verification/signoff/README.md`, "Grader pin
  move, 879d39ba to 33df0b12". CI's `--no-deps` grading env now also
  installs `pyyaml>=6` (module-level import of the canonical-YAML module)
  and `klayout>=0.30` (the CLI entry imports `erc_islands`, which imports
  `klayout.db`, before parsing any argument — the third eager import
  `--no-deps` has surfaced, observed as a CI failure on this PR's first
  run).
- **The `ci.yml` row above no longer carries a raw sha256.** The other rows
  are unchanged and still match the live tree; they are now the audit's
  dated record, with the live pins carried by the attest inventory and the
  envelope it produced.

What was actually run for this re-audit: the three declared checks (all
passing, PDK-free); the pin-move render comparison recorded in the signoff
README; and `check_tier_report.py` against the refreshed chain. The negative
controls were exercised on scratch copies: a comment-only `ci.yml` edit and
a step added to an unrelated job leave the check green with no chain edit;
`continue-on-error: true` on a signoff step and an un-refreshed raw-byte
entry (`README.md`) both fail it. The new cases live in
`verification/signoff/test_check_tier_report.py` (klt-gated, so they run in
CI's signoff job where the pinned build is installed). No simulation,
netlisting or layout flow was run for this re-audit.

## Re-audit for issue #560 (2026-11-20)

At PR #566 head `ee1efc7f`, the two post-layout drive rows in
`sim/README.md` link to the batch instructions for the drive and drive-with-UVLO
facets. I followed both links and checked the four request files in each
directory against the documented nominal/stretch and no-RC/RC combinations.
Each circuit body includes the corresponding extracted netlist.

`python3 sim/test_gen_requests.py` passed all 12 tests, including byte-for-byte
regeneration and comparison with each facet's `tb.json` limits across the
45 nominal and 15 stretch corners. This verifies the committed inputs. The
fleet runs and their result envelopes are tracked in issue #485.

## Re-audit for issue #559 (2026-11-23)

At PR #573 head `745a4527`, `sim/README.md` updates the
`level-shifter-oxide-safety-postlayout` row in the experiment table to link to
[`sim/level-shifter-oxide-safety-postlayout/klt/README.md`](../../sim/level-shifter-oxide-safety-postlayout/klt/README.md)
and adds the section `#the-oxide-safety-facet-on-the-batch-fleet-and-envelope-backed-records-issue-559`
documenting the `analysis_steps[]` batch-fleet route (`request-norcx.json`,
`request-rc.json`, 60 corners per DUT over `body.spice` and `body-rc.spice`
including `layout/lvs/gate_driver_core.extracted.spice` and
`layout/lvs/gate_driver_core.extracted-rc.spice`) and the envelope-backed
record rule enforced by `sim/harness/evidence_lint.py`.

Read the updated `sim/README.md` diff, `sim/level-shifter-oxide-safety-postlayout/klt/README.md`,
and `body.spice`/`body-rc.spice` headers, and verified on disk that the linked
directory, anchor, request files, and committed envelopes under `envelopes/`
exist. Executed `python3 sim/test_gen_requests.py` (16 tests OK),
`python3 sim/test_evidence_store.py` (51 tests OK, including
`EnvelopeBackedLint`), `python3 sim/check_records.py` (44 records clean,
append-only clean), `python3 sim/run_corners.py --list`, and
`bash .github/scripts/lint.sh --require-shellcheck --require-append-only`
(PDK-free; no simulation, netlisting or layout flow was run for this re-audit).

## Re-audit for issue #487 (2026-11-23)

At PR #575 head `af0773ed`, `layout/README.md` changed in two places: the
Regenerating section now says `check_gate_driver_core.py` imports
`parse_netlist_full` (the MOS-only `parse_netlist` wrapper was removed), and
the provenance-pin paragraph records the GDS-neutral refresh for that removal.
I read the diff. Neither edit changes a link target or a claim the README makes
about what the block is. The `layout/README.md` row in the reproduction table
above moves from `49bfde65…` to `dd0513c7…`, matching
`sha256sum layout/README.md` at this head. The only `.github/workflows/ci.yml`
edit is a comment outside `jobs.signoff`, which moves no canonical pin.

## Re-audit for issue #485 (2026-11-24)

At the issue-#485 branch head, two raw-byte entries changed. In
`design/gate-driver-characterization.md`, a dated re-run note now points at
the four #485 drive post-layout records (`20261123-222000-23c67d0` …
`20261123-222300-23c67d0`) and defers the tables to their findings pending
#590; no verdict row or TL;DR figure was edited. In `layout/README.md`, the
Post-layout-simulation Status row now names the #456/#510 regeneration and
the #485 re-run records instead of asserting the retired
`sha256:6f0c9b8e…db97e` anchor and pointing at the then-open #456. I read
both diffs: neither changes a link target or a claim about what the block
is. The two rows in the reproduction table above move to `dbb608e0…` and
`cbc64b05…`, matching `sha256sum` at this head; the envelope's member rows
were re-attested to the same values (`klt signoff --attest 10`, staged
tree). No `.github/workflows/ci.yml` edit is in this PR, so no canonical
pin moved.

## Re-audit for issue #592 (2026-11-24)

At the issue-#592 branch head, `layout/README.md` changed in the two places
issue #592 tracks. The Post-layout-simulation Status row's opening summary
now states the current state — extraction regenerated from the current GDS
(#456, #510), both drive facets re-run on a clean tree by #485, open
FAIL/ERROR corners and the characterization-table re-derivation tracked in
#590 — instead of asserting the evidence was taken against a pre-#362
extraction and not re-verified against this GDS. The `### Post-layout
simulation` note drops the "older than the current GDS (#362)", "owned by
#456", and "nothing below re-verified" claims in favor of the same
current-extraction / #485 / #590 references, and keeps the
characterization tables below explicitly pre-regeneration pending #590. I
read the diff. Neither edit changes a link target or a claim the README
makes about what the block is; no simulation, netlisting or layout flow
was run for this re-audit. The `layout/README.md` row in the reproduction
table above moves from `dbb608e0…` to `b3ede870…`, matching `sha256sum
layout/README.md` at this head; the envelope's member rows were
re-attested with the CI-pinned klt (`33df0b12`). No
`.github/workflows/ci.yml` edit is in this PR, so no canonical pin moved.

## Re-audit for issue #596 (2026-11-24)

At the issue-#596 branch head, `layout/README.md` changed in the two places
issue #596 tracks, both inside the Post-layout-simulation Status row. The
re-run sentence now states the #485 verdict explicitly — **FAIL on the
current extraction**, every one of the four #485 records carrying
`Overall: FAIL` (48 PASS / 10 FAIL / 2 ERROR of 60 corners no-RC, 56
PASS / 2 FAIL / 2 ERROR RC) — instead of "report open FAIL/ERROR corners
(see the records)", keeping the #590 diagnosis pointer. The earlier-records
sentence now says all four pre-#485 with-uvlo records were taken against a
dirty working tree (each record's own `Netlist provenance` line says so,
re-verified by grep, count 1 per record) instead of singling out "the
primary one of them". I read the diff. Neither edit changes a link target
or a claim the README makes about what the block is; no simulation,
netlisting or layout flow was run for this re-audit. The `layout/README.md`
row in the reproduction table above moves from `b3ede870…` to `21fabcf5…`,
matching `sha256sum layout/README.md` at this head; the envelope's member
rows were re-attested with the CI-pinned klt (`33df0b12`). No
`.github/workflows/ci.yml` edit is in this PR, so no canonical pin moved.

## Re-audit for issue #590 (2026-11-24)

At the issue-#590 branch head, `design/gate-driver-characterization.md`
was re-derived against issue #485's four clean-tree records (primary: the
with-UVLO RC record `20261123-222300-23c67d0`; cross-check: its no-RC
sibling; historical comparison: the pre-UVLO drive pair) and gained a
"Diagnosis" section covering the ss/sf -40 C 2.97/4.50 V ERROR corners, the
regression-window verdict, and the carried-over `n1_min_v` and 6 V hot
sink-current findings. I read the diff. No link target the README relies on
moved, no `tb.json` bound or spec text changed, and decision record 0022 is
cited as proposed, not ratified. No simulation, netlisting or layout flow
was run for this re-audit. The `design/gate-driver-characterization.md`
row in the reproduction table above moves from `cbc64b05...` to
`3d5ccb90...`, matching `sha256sum` at this head; the envelope's member
rows were re-attested with the CI-pinned klt (`33df0b12`). No
`.github/workflows/ci.yml` edit is in this PR, so no canonical pin moved.

## Re-audit for issue #605 (2026-11-24)

At the issue-#605 branch head, `layout/README.md` gained one narrative entry
in the layout-provenance paragraph recording the pin refresh for the removal
of the generator's stale in-file walkthrough (the generator pin moves to
`0e2565e1...`, GDS bytes untouched, all 41 outputs byte-identical on both
sides). I read the diff. No link target moved and no claim the README makes
about what the block is changed; no simulation, netlisting or layout flow
was run for this re-audit. The `layout/README.md` row in the reproduction
table above moves from `21fabcf5...` to `bdd049a1...`, matching `sha256sum
layout/README.md` at this head; the envelope's member rows were re-attested
with the CI-pinned klt (`33df0b12`). No `.github/workflows/ci.yml` edit is
in this PR, so no canonical pin moved.

## Re-audit for issue #727 (2026-12-07)

At the issue-#727 branch head, `sim/harness/README.md` gained one section,
"The UVLO grading limits: `harness/uvlo_limits.py`", describing the
constants-only module that the UVLO runner and the `klt sim` trip generator
now both import. I read the diff. No link target the README relies on moved,
and no claim the README makes about what the block is changed; the section
restates the DR-0001 Decisions 4-5 bounds by name only, so no spec text,
`tb.json` bound or verdict figure was edited. No simulation, netlisting or
layout flow was run for this re-audit. The `sim/harness/README.md` row in
the reproduction table above moves from `60e0ae0e...` to `0e870307...`,
matching `sha256sum sim/harness/README.md` at this head; the envelope's
member rows were re-attested with the CI-pinned klt (`33df0b12`). No
`.github/workflows/ci.yml` edit is in this PR, so no canonical pin moved.

## Re-audit for issue #733 (2026-12-07)

At the issue-#733 branch head, `sim/harness/README.md` gained one paragraph in
the stretch-tier section naming `testbench.effective_limits(check, stretch)`,
the single function through which `report.evaluate_checks` and the KLT drive
generators resolve a check's per-point `min`/`max`. I read the diff. No link
target the README relies on moved, and no claim the README makes about what
the block is changed; the paragraph describes the resolver the PR introduces
and restates the existing stretch-tier rule by reference, so no spec text,
`tb.json` bound or verdict figure was edited. No simulation, netlisting or
layout flow was run for this re-audit. The `sim/harness/README.md` row in
the reproduction table above moves from `0e870307...` to `6dd11303...`,
matching `sha256sum sim/harness/README.md` at this head; the envelope's
member rows were re-attested with the CI-pinned klt (`33df0b12`). No
`.github/workflows/ci.yml` edit is in this PR, so no canonical pin moved.

## Re-audit for issue #966 (2026-12-16)

At the issue-#966 branch head, two listed files changed and were re-read
against the findings above; the refreshed row is in the table:

- `layout/README.md` (**read** the diff): the "Reproducibility: pin the
  klt install (#190)" section's drift paragraph gains one narrative entry
  recording the pin refresh for the shared import walk -- the generator's
  `layout/common/` import walk moves into `common/import_closure.py`, the
  one implementation its `generator_deps` writer and
  `check_layout_provenance.py` now both call; the generator pin moves to
  `8b98d88f...`, GDS bytes untouched, all 41 outputs byte-identical on both
  sides, and `generator_deps` gains the walker itself -- and the sentence
  describing how the `generator_deps` set is derived names that shared
  walk. No link target the README relies on moved, and no claim the README
  makes about what the block is changed. No simulation, netlisting or
  layout flow was run for this re-audit; the same-klt comparison the entry
  records was the change's own GDS-neutrality measurement. The
  `layout/README.md` row in the reproduction table above moves from
  `bdd049a1...` to `13f5a2dd...`, matching `sha256sum layout/README.md` at
  this head.
- `.github/workflows/ci.yml` (**read** the diff): the `signoff` job's
  "Layout provenance freshness" step changes only in its explanatory
  comment, whose parenthetical list of the pinned `generator_deps` modules
  gains `import_closure`. No job, step, command or pin otherwise moves, and
  a comment is outside the entry's canonical-YAML parse of `jobs.signoff`:
  the re-attested `ci.yml` row holds the same `sha256:ced34a1e...`.

The envelope's member rows were re-attested with the CI-pinned klt
(`33df0b12`). The other listed files are unchanged.

## Re-audit for issue #983 (2026-12-16)

The shared device runner section of `sim/harness/README.md` now documents
`deck_bytes`. The UVLO runner reads its DUT once before the first corner
and uses that copy for both deck bodies and the netlist snapshot. I checked
the README diff against the runner and harness changes. The edit preserves
the reproduction commands, spec limits, and evidence layout.

The README hash in the reproduction table moves from `6dd11303…` to
`783c5e03…`. The CI-pinned klt (`33df0b12`) re-attested the staged inventory
and passed all 13 checks.

## Re-audit for issue #702 (2026-12-06)

At the issue-#702 branch head (on top of `origin/main` at `5f7eae99`),
`README.md` changed in one place: the "Signoff" bullet of "Current status".
The bullet keeps the overall verdict (items `unmet`, so the block is not tier
T1) and now links the committed graded item table
(`verification/signoff/tier-report.json`) and the per-item signoff notes
(`verification/signoff/README.md`) directly. The hand-maintained item 5-7
breakdown is removed (the form the issue #379 re-audit above records; the
operator approved retiring it on 2026-12-06, issue #702): it had gone stale
silently, still saying item 7 has no `klt pex` envelope while
`manifest.json` cites a measured `klt pex` report
(`pex-report-gate_driver_core-15fa5b645815-klt0.10.1.dev157-g08a0865f98be.json`)
and `tier-report.json` grades item 7 `unmet` / `check_failed`. The root
README no longer explains individual items; their grades and reasons are
read from the table, which the `signoff` CI job re-renders on every PR.

I read the diff. I rendered `README.md` with GitHub's GFM renderer and
followed both links from the rendered bullet: each resolves to a file on
disk, and the verdict the bullet states matches the committed report
(`tier` `null`, `t1_met_count` 9 of 11, items 5 and 7 `unmet`). No
spec-table row, reproduction command or other link target moved, and no
claim the README makes about what the block is changed. No simulation,
netlisting or layout flow was run for this re-audit. The `README.md` row in
the table above moves from `fc9e1a78...` to `825c49b8...`, matching
`sha256sum README.md` at this head; the envelope's member rows were
re-attested with the CI-pinned klt (`33df0b12`). No
`.github/workflows/ci.yml` edit is in this PR, so no canonical pin moved.

## Re-audit for the PR #712 merge (2026-12-19)

The merged README retains the two signoff links audited in #702. Both files
exist, and the graded table still reports 9 of 11 T1 items met. The merge
retains the layout and harness README updates audited on main through #983.
Item 10 was re-attested against the combined inventory.

## Re-audit for issue #1208 (2026-12-21)

At the issue-#1208 branch head, `design/gate-driver-characterization.md`
gained one section, "Drive-rail current while the UVLO clamp is asserted",
one TL;DR bullet pointing to it and one Links entry. The section reports the
drive-source current of the schematic block while the UVLO clamp is
asserted, from two `klt sim` envelopes committed in the same PR
(`20261221-be7c8258-klt-sim-lockout-hold-ss-cold-low.json` and
`20261221-be7c8258-klt-sim-lockout-hold-tt-room.json`, both under
`sim/gate-driver-core-drive-with-uvlo/klt/envelopes/`). I read the diff and
checked every table cell against those envelopes. No existing figure,
verdict, `tb.json` bound or spec text changed, and no link target the README
relies on moved. The section states that it has no spec section 3 row and
that decision record 0020's bound is unchanged. Those two batch runs are the
only simulations behind this re-audit; no netlisting or layout flow was run.
The `design/gate-driver-characterization.md` row in the reproduction table
above moves from `3d5ccb90...` to `5d81f381...`, matching `sha256sum` at
this head; the envelope's member rows were re-attested with the CI-pinned
klt (`33df0b12`). No `.github/workflows/ci.yml` edit is in this PR, so no
canonical pin moved.

## Re-audit for issue #1226 (2026-12-21)

At the issue-#1226 branch head (merged with `origin/main` at `373530cf`),
`README.md` changed in three places. Each sentence had drifted from
committed evidence that replaced it, and each is restated from that
evidence:

- **Status line** (top of the page): the post-layout clause now says both
  post-layout drive facets were re-run on the current #362 extraction
  (#485) and that the four re-run records each report `Overall: FAIL`.
  The four-record link leads to `layout/README.md#post-layout-simulation`,
  which identifies the record IDs and facet directories. The earlier
  status line had said the post-layout records were taken on earlier GDS
  revisions and not re-run on the #362 layout. Checked against the
  records: the `Netlist provenance` line of each of
  `20261123-222000-23c67d0` … `20261123-222300-23c67d0` names
  `layout/gate_driver_core.gds` sha256 `15fa5b64…bf4aa`, equal to
  `sha256sum layout/gate_driver_core.gds` and the `layout.sha256` of
  `layout/gate_driver_core.provenance.json` at this head, and each
  record carries `Overall: FAIL`.
- **Known limitation** (step 3 of "Generate new evidence"): the
  2026-10-08 / klt 0.6.0 non-reproduction is now scoped to the previous
  GDS, and the sentence states that the committed GDS reproduced exactly
  with klt `0.7.1.dev2599` on 2026-10-24, as `verification/signoff/README.md`
  records under item 2. The two limits that still hold are kept: the
  claim is tied to that klt build, and the committed GDS's provenance
  records a dirty tree (`layout/gate_driver_core.provenance.json`,
  `git.describe` `de97a29-dirty`).
- **Reproducibility limits**: the dirty-tree statement now names the
  superseded 2026-08-26 with-UVLO records it is true of (`20260826-063405-a7dcce1`
  and `20260826-072640-a7dcce1`; each one's own `Netlist provenance` and
  `git` line says so, re-verified by grep) and says the primary
  post-layout record, `20261123-222300-23c67d0`, was taken on a clean
  tree (its "Clean-tree statement"). The ngspice clause was stale and is
  corrected: the committed envelopes of that record
  (`20261123-23c67d0d-klt-sim-nominal-rc.json` and
  `20261123-23c67d0d-klt-sim-stretch-rc.json`) record
  `environment.engine_version` 47 with `engine_host` `worker` for the
  nominal and stretch fleet jobs (45 and 15 corners, respectively).
  The submitting client's version probe reports a matching build.
  The README links to both envelopes and the primary record, and
  states the worker execution and client version probe separately.
  This re-audit's host runs `ngspice`-47 too.

I read the diff and checked the new evidence links. No spec-table row
or reproduction command changed, and the README's description of the
block is unchanged. The "Known limitations the README repeats" bullet in the
original audit's "What was actually read and run" section above is
brought into line with these three restatements. No simulation,
netlisting or layout flow was run for this re-audit; what ran is the
three declared attest checks at attest time and
`check_tier_report.py` with the CI-pinned klt. The `README.md` row in
the table above moves from `825c49b8...` to `1d254033...`, matching
`sha256sum README.md` at this head; the envelope's member rows were
re-attested with the CI-pinned klt (`33df0b12`). No
`.github/workflows/ci.yml` edit is in this PR, so no canonical pin moved.

## Re-audit for issue #1189 (2026-12-21)

At the issue-#1189 branch head (on top of `origin/main` at `70a043a2`), one
listed file changed and was re-read against the findings above; the
refreshed row is in the table:

- `layout/README.md` (**read** the diff): five additions, no removal. The
  DRC row of the Status table and the paragraph under that table each gain
  a sentence saying that the PDK's own DRC runset reports real violations
  on the committed GDS. The runner block under "Signoff checks" gains the
  opt-in `run_drc.py --engine both` command. The "Stored vs committed
  signoff outputs" table gains two rows, for the `<id>.drc-both.json`
  envelope (git) and the `<id>.drc-klayout.json` envelope (store). A new
  subsection, "What the PDK's own runset reports (#1189)", sits at the end
  of "What the DRC verdict covers" and summarises the recorded run and the
  classification in `layout/drc/triage_native_runset.md`.

I checked each added statement against its source. The counts (1,825
markers, 17 rule ids, the 1,813 / 4 / 8 split) match the `rule_counts` of
the committed envelope
`layout/drc/reports/gate_driver_core/20261221-162417-1dd5bc6.drc-both.json`,
whose curated half is `clean`. The added command is the one that produced
that record. The three new link targets resolve: the envelope and the
triage note exist on disk, and the in-page anchor matches the new heading.
The existing curated-deck statements are unchanged: the row still names
report `20261024-090822-de97a29` and still says the verdict is the curated
deck's only. No reproduction command, spec limit or other link target
moved. The layout itself, `spec/` and the manifest's item 3 citation are
untouched.

The DRC runs behind the new text were made for issue #1189, not for this
re-audit; no simulation or netlisting was run. The `layout/README.md` row
in the reproduction table above moves from `13f5a2dd...` to
`20649677...`, matching `sha256sum layout/README.md` at this head. The
envelope's member rows were re-attested with the CI-pinned klt
(`33df0b12`). The other listed files are unchanged.

## Re-audit for issue #1202 (2026-12-21)

The UVLO limits section of `sim/harness/README.md` now names the shared
`trip()` and `response()` request builders. I checked their definitions in
`sim/harness/klt_uvlo.py` and their use in both the sign-off and reference
study generators. The edit preserves the documented reproduction commands,
link targets and graded limits. The reproduction table records the new README
hash, and the item-10 attestation binds that hash to this audit.

After merging `origin/main` at `95b20f4f` (which carries the #1208 and #1226
re-audits above), the `sim/harness/README.md` hash is unchanged by the merge,
and the envelope was re-attested with the CI-pinned klt (`33df0b12`) over the
combined inventory. The issue-#1202 decision record was renumbered to 0030
because `main` already holds a 0027.

The later merge of `origin/main` at `f581b47a` brought the #1189 re-audit above
and its `layout/README.md` row. The table keeps that row and this branch's
`sim/harness/README.md` row, and the envelope was re-attested over both.

## Re-audit for issue #1210 (2026-12-21)

At the issue-#1210 branch head (with `origin/main` at `95b20f4f` merged in),
`sim/README.md` is the only listed file this change edits. The facet table
gains the `input-transfer-characteristic` row, the entry count below it moves
from sixteen (as of 2026-11-14) to seventeen (as of 2026-12-21), and the PDK
resolution paragraph names the new facet beside `uvlo-reference-study` as
`klt sim`-driven.

I read the diff. The row's link to
`sim/input-transfer-characteristic/klt/README.md` resolves and that file has
the "Reproduce" command block the row points to, both request files the row names exist,
and `python3 sim/run_corners.py --list` does not list the facet, as the row
says. No spec-table row or existing reproduction command changed, and no claim
about what the block is changed. No simulation, netlisting or layout flow was
run for this re-audit. The `sim/README.md` row in the reproduction table above
moves from `997d380b...` to `1fd3d972...`, matching `sha256sum sim/README.md`
at this head; the envelope's member rows were re-attested with the CI-pinned
klt (`33df0b12`). No `.github/workflows/ci.yml` edit is in this PR, so no
canonical pin moved.

After merging `origin/main` at `36107bf1` (which carries the #1189 and #1202
re-audits above), the table keeps this change's `sim/README.md` row and
`main`'s `sim/harness/README.md` and `layout/README.md` rows, and the envelope
was re-attested with the CI-pinned klt (`33df0b12`) over the combined
inventory.

## Re-audit for issue #1194 (2026-12-21)

The edit to `spec/gate-driver.md` adds the §7 link to proposed decision
record 0028. I followed the link from both the spec and its index and
compared the spec to main. The change is confined to the first §7 bullet.
The README's §3 target table and the §2.3 and §5 limits it relies on still
refer to the same requirements.

The DNWELL partition paragraph in `layout/README.md` now counts 31
thick-oxide instances, consistent with its floorplan. I counted 31
`*_06v0` and four `*_03v3` MOS instance lines in
`design/netlist/gate_driver_core.spice`. The committed layout check
counts their gate regions separately (1,765 inside the DNWELL, four
outside). This correction changes no layout reproduction command.
The raw hashes for the spec and layout guide above cover the reviewed
files. The same item 10 inventory and signoff job apply.

## Re-audit for PR #1238 EE-key follow-up (2026-12-21)

The floorplan and DNWELL partition sections of `layout/README.md` now cite
the full core netlist for the device counts. Counting the MOS instance
lines by subcircuit in `design/netlist/gate_driver_core.spice` gives eight
thick-oxide and four thin-oxide devices in `level_shifter`, twelve
thick-oxide devices in `output_stage`, and eleven in `uvlo`. The
level-shifter partition table supplies the original domain assignment.
The committed layout check accounts for 1,765 gate regions inside the
DNWELL and four outside.

I also read the changes to proposed record 0028 against DRM §14.1.2 and
§14.1.4.1–2 at `de3240d7`. The 5.5 V and 6.6 V HV drain comparisons
are derived from the conservative reading of the 10 % rule. The gate
checks retain the spec's DC differential limits and three exception
bounds. The spec itself, layout geometry, reproduction commands,
simulation evidence and signoff job are unchanged in this follow-up.
The raw layout-guide hash above moves from `d989b56b…` to
`e0affac3…`. Item 10 is re-attested against the staged files with CI's pinned klt
(`33df0b12`).

## Re-audit after merging main into PR #1238 (2026-12-21)

The merged layout guide keeps the native-runset results from #1189 and
the core netlist counts from #1238. I checked both sections against
`layout/drc/triage_native_runset.md` and `design/netlist/gate_driver_core.spice`.
The layout guide's combined bytes hash to `72ec6f4b…`. The harness
guide matches main at `4f716fa0…`, and the spec still links DR 0028
from §7. The reproduction table and item 10 envelope cover this merged tree.

## Re-audit after merging main at `7e66cb12` into PR #1238 (2026-12-21)

This merge combines the #1210 audit with the #1194 and PR #1238 audits above,
all kept as written. The `sim/README.md` row comes from main. The
`layout/README.md` and `spec/gate-driver.md` rows come from this branch. I
compared every raw-byte row of the reproduction table with `sha256sum` on the
merged tree. Item 10 is re-attested over the combined inventory with CI's
pinned klt (`33df0b12`).

## Re-audit for issue #1209 after the #1210 merge

The merged `sim/README.md` has eighteen facets. Its table includes the
input pull-down study from #1209 and the input transfer characteristic from
#1210. The PDK resolution paragraph lists both as `klt sim` studies
alongside the UVLO reference study. The reproduction links resolve to
`sim/input-pulldown-study/README.md` and
`sim/input-transfer-characteristic/klt/README.md`. The merged README hashes
to `735fd077...`, replacing the branch-specific hashes `9ae53822...` from
#1209 and `1fd3d972...` from #1210.

The "Input fail-safe" subsection and Links entry in
`design/gate-driver-characterization.md` describe the floating-pin study
under decision record 0001 Decision 2 and link to proposed decision record
0032. Both links resolve. The report hashes to `d8496ad8...`, matching the
item 8 envelope and manifest pin.

The item 10 envelope was regenerated with the CI-pinned grader
(`33df0b12`) over the merged documents and this inventory. The audit ran the
three checks declared in the attestation inventory.

## Re-audit for PR #1248 (2026-12-22)

The input fail-safe section of `design/gate-driver-characterization.md`
now distinguishes the two cold low-line corners named in proposed DR-0022
from two additional lockouts. The unmodified driven-high report measures
4.73406 V on the clamp and 0.28673 V on OUT at `ss`, -40 C, 3.30 / 5.00 V.
The NMOS high-to-disconnected report measures 4.49904 V on the clamp at
hold at `ss`, 27 C, 2.97 / 4.50 V. I checked the coordinates and readings
against the committed member reports and the four-measurement scope
against DR-0022. The characterization report now hashes to `022a884b...`.

## Re-audit for issue #1270 (2026-12-22)

At the issue-#1270 branch head (on top of `origin/main` at `8e5207e7`), one
listed file changed and was re-read against the findings above; its hash is
refreshed in the table:

- `layout/README.md` (**read** the diff): two edits, no removal. In the
  "Stored vs committed signoff outputs (#348)" table, the per-run extraction
  row is split so the two extraction JSONs (`<id>.extract.json`,
  `<id>.pex-extract.json`) are listed apart from `<id>.extracted.spice`:
  "store until promoted", with the "why" column saying a promotion moves the
  file to git and removes its manifest entry. The "Promoting an extraction"
  paragraph becomes a three-step procedure -- put the staged file, or a
  `klt artifact get ... -o` fetch of it, at its manifest `name`,
  remove its entry from the run's manifest (deleting the manifest when
  nothing remains), and commit the copy, the manifest and the citing consumer
  together -- and states that the removal has to precede the manifest
  reaching `main`, because manifests are append-only evidence (#437). A
  batch-routed PEX run's manifest keeps its `.pex-extract.spice` entry. The
  `klt artifact get` sentence above the procedure gains its required
  `-o <path>`.

I checked each statement against its source. The gate
(`scripts/check_artifact_manifests.py`, `check()` and
`manifest_problems()`) fails an entry whose `name` is a tracked path and
fails a manifest with no entries. The precedent `1b588c86` dropped the
`extract.json` entry from the 20261114 LVS manifest and deleted the
20261114 PEX manifest, whose only entry was the committed JSON, on its
branch before either manifest reached `main`.
`sim/harness/evidence_lint.py`'s `check_append_only` diffs
`manifests/artifacts/*.manifest.json` against the merge base with
`--diff-filter=MD`, so an entry removed from a manifest that is still only
on the branch is not a modification, while one removed from a manifest
`main` already carries is. Both runners list the extraction JSON in every
run's manifest, and `run_pex_extract.py` stages nothing else on a local run;
on a batch-routed run it also stores the collected `.pex-extract.spice`. The
fetch form in step 1 was run against the 20261024 PEX manifest, writing to a
scratch path, and verified the digest.

**Executed**, in a throwaway clone that was deleted afterwards: a committed
copy beside its manifest entry fails the gate with the two messages issue
#1270 reports; removing the entry and deleting the emptied manifest passes
it; an emptied manifest left in place fails with "has no entries"; and the
same removal applied to a manifest the base already carries is reported by
`check_append_only`. The reproduction commands, the Status sections, the
spec limits and every link target are untouched. No simulation, netlisting
or layout flow was run for this re-audit. The `layout/README.md` row in the
reproduction table above moves from `20649677...` to `0e102bb9...`,
matching `sha256sum layout/README.md` at this head; the envelope's member
rows were re-attested with the CI-pinned klt (`33df0b12`). No
`.github/workflows/ci.yml` edit is in this PR, so no canonical pin moved.

## Re-audit for issue #1204 (2026-12-22)

At the issue-#1204 branch head (on top of `origin/main` at `c2e51b62`), one
listed file changed and was re-read against the findings above; the refreshed
row is in the table:

- `layout/README.md` (**read** the diff): the DRC row of the Status table and
  the paragraph under it now cite the curated report on the #1204 GDS
  (`20261222-000218-03bf5bb`) and the PDK-runset record on it
  (`20261222-000141-03bf5bb.drc-both.json`, 1,821 markers in 15 rule ids),
  and say that `DV.1` and `DF.18` are fixed. The post-layout row gains a
  note that the committed extracted DUTs are unchanged, why (#1270), and what
  a regeneration was measured to change. "Regenerating" gains a paragraph
  naming the klt build the committed GDS was made with and what a newer
  build does to the stream. The DRC and LVS sections cite the new records,
  and "What the PDK's own runset reports" keeps its heading, now with a
  before/after classification table.

I checked each changed statement against its source. The counts (1,821
markers, 15 rule ids, 4 / 1,809 / 4 / 8) match the `rule_counts` of the
committed envelope `layout/drc/reports/gate_driver_core/20261222-000141-03bf5bb.drc-both.json`,
whose curated half is `clean` and whose native half carries neither `DV.1`
nor `DF.18` nor any id absent from the #1189 record. The DRC and LVS records
the text cites exist on disk and carry the GDS hash in
`gate_driver_core.provenance.json`. Every link target in the diff resolves,
and the in-page anchor for the unchanged heading still matches. The existing
curated-deck statements keep their meaning: the row still says the verdict is
the curated deck's only and not a medium-voltage signoff. No reproduction
command, spec limit or other link target moved. `spec/` is untouched; the
manifest's item 2, 3, 4, 7 and 11 citations move to the regenerated GDS
(`sha256:03ec0da6…`) and its records.

The DRC, LVS, ERC and PEX runs behind the new text were made for issue #1204,
not for this re-audit; no simulation was run for the re-audit itself. The
`layout/README.md` row in the reproduction table above moves from
`20649677...` to `d67e8032...`, matching `sha256sum layout/README.md` at this
head. The envelope's member rows were re-attested with the CI-pinned klt
(`33df0b12`). The other listed files are unchanged.

After merging `origin/main` at `564562f7` (which carries the #1210, #1209 and
#1248 re-audits above), the table keeps this branch's `layout/README.md` row
and `main`'s `design/gate-driver-characterization.md` and `sim/README.md`
rows, `layout/README.md` itself being unchanged by the merge, and the
envelope was re-attested with the CI-pinned klt (`33df0b12`) over the
combined inventory.

### Review follow-up for #1204 (2026-12-22)

The post-layout status and campaign table in `layout/README.md` identify the
GDS for the committed DUTs and for each set of measurements. I checked the
`000415` and `000433` extraction inputs against the #1204 GDS
(`03ec0da6…`), regenerated both DUTs from the linked reports, and checked
the four #485 records against their #362 GDS hash (`15fa5b64…`). The #1204
item-7 PEX report covers its own extraction and records 403 passing rows,
5 failures and 12 errors. The reproduction table above records the revised
layout README hash.

### Correction to the #1204 re-audit after merging #1270 (2026-12-22)

The #1204 re-audit above described the post-layout row before the DUT
refresh. The row now identifies both committed DUTs as regenerated from
the #1204 GDS (`03ec0da6…`). Their headers cite the promoted `000415`
no-RC and `000433` RC extraction reports. The round-trip check in
`layout/lvs/test_mk_extracted_dut.py` verifies each report's input GDS
hash and reproduces the committed DUT bytes. The four November #485
grids used the earlier #362 GDS (`15fa5b64…`).

The merged layout README also contains #1270's extraction promotion
procedure. Its hash in the reproduction table covers both changes.

## Re-audit for issue #1196 (2026-12-21)

`sim/README.md` adds the full-driver UVLO guaranteed-off probe as the
seventeenth facet. I followed its link to the facet README and checked
both repository-root `klt sim` commands against the committed below-window
and released-control requests. The linked record (`20261221-202342-efc46870`)
names both result envelopes and reports the released output at 3.20 V
from both supply directions at fast/fast, 125 °C. This audit used the
committed evidence. The reproduction table above pins the updated index.

After merging `origin/main` at `2d880f82`, which carries the #1202 re-audit
above, the table keeps this branch's `sim/README.md` row and `main`'s
`sim/harness/README.md` row. Both hashes match the merged files, and the
envelope was re-attested with the CI-pinned klt (`33df0b12`) over the
combined inventory.

After merging `origin/main` at `2a7117e1`, which carries the #1210 re-audit
above, `sim/README.md` holds both the `input-transfer-characteristic` row and
the `gate-driver-core-uvlo-guaranteed-off` row. The merge resolution moves the
entry count from seventeen to eighteen and names the guaranteed-off facet in
the PDK resolution paragraph as `klt sim`-driven. The reproduction table pins
the merged file, and the envelope was re-attested with the CI-pinned klt
(`33df0b12`) over the combined inventory.

PR #1246 review superseded the guaranteed-off record with
`20261222-025859-274de936`, a correction of its interpretation over the same
two envelopes. The `sim/README.md` facet row now names that record and the one
it supersedes. No simulation was run. The reproduction table pins the updated
index, and the envelope was re-attested with the CI-pinned klt (`33df0b12`).

After merging `origin/main` at `0a785469`, `sim/README.md` holds both the
`input-pulldown-study` row and the `gate-driver-core-uvlo-guaranteed-off` row.
The merge resolution moves the entry count from eighteen to nineteen. The
reproduction table pins the merged file, and the envelope was re-attested with
the CI-pinned klt (`33df0b12`) over the combined inventory.

## Re-audit for issue #1205 (2026-12-22)

At the issue-#1205 branch head (on top of `origin/main` at `30f13e8a`), one
listed file changed and was re-read against the findings above; the refreshed
row is in the table:

- `layout/README.md` (**read** the diff): the Status table's device-count,
  resistor-network, DRC, LVS and post-layout rows carry the regenerated
  layout's facts (542 `ppolyf_u` units at 0.84 µm, 2315/2315 devices and
  566/566 nets, the curated DRC record on the #1205 GDS, 415 runset markers
  in 10 ids). "Regenerating" names the klt build the committed GDS is now made
  with (`0.10.11.dev116`, the first whose `res_array` draws the P+ poly
  units' Pplus and SAB to the runset's rules), what that build's `TAP_PAD`
  ports did to the first regeneration, and why `klt lvs` still runs under the
  0.9.2 build. "Resistor network" states the unit width and its two reasons;
  "Reproducibility" records the layer-by-layer comparison against the #1204
  stream; the DRC, LVS, ERC and post-layout sections cite the new records.

I checked each changed statement against its source. The curated DRC, LVS,
ERC, PEX and `klt sim` records the text cites exist on disk and name the
committed GDS (`sha256:6f68d08e…`, matching `gate_driver_core.provenance.json`)
in their own provenance or netlist closure. The counts (415 markers, 10 rule
ids, 0 / 1,405 / 1 / 403 / 4 / 8 in the classification table; 2315 devices,
566 nets; 409 / 3 / 8 and 48 / 10 / 2, 55 / 2 / 3, 26 / 4 / 15) match the
`rule_counts` of `20261222-030103-814ebc0.drc-both.json`, the `counts` of
`20261222-030221-814ebc0.lvs.json`, the PEX report, and the three new records'
own tables. Every link target in the diff resolves, and the in-page anchor for
the unchanged "What the PDK's own runset reports" heading still matches. The
existing curated-deck statements keep their meaning: the DRC row still says the
verdict is the curated deck's only and not a medium-voltage signoff. The
post-layout text reports the RC DUT's one new UVLO-locked corner and the PEX
report's one newly released corner as measured, with #590 owning them; no
bound, reproduction command, spec limit or other link target moved. `spec/`
is untouched; the manifest's item 2, 3, 4, 7 and 11 citations move to the
regenerated GDS (`sha256:6f68d08e…`) and its records.

The DRC, LVS, ERC, PEX and `klt sim` runs behind the new text were made for
issue #1205, not for this re-audit; no simulation was run for the re-audit
itself. The `layout/README.md` row in the reproduction table above moves from
`8a9c4382...` to `a24b3868...`, matching `sha256sum layout/README.md` at this
head. The envelope's member rows were re-attested with the CI-pinned klt
(`33df0b12`). The other listed files are unchanged.

After merging `origin/main` at `44a0d3dc` (which carries the #1196 re-audit
above and moves the `sim/README.md` row), the table keeps this branch's
`layout/README.md` row beside main's `sim/README.md` row, `layout/README.md`
itself being unchanged by the merge, and the envelope was re-attested with
the CI-pinned klt (`33df0b12`) over the combined inventory.


## Re-audit for PR #1297 review (2026-12-22)

The layout reproduction text now cites the three superseding fleet records.
All six existing envelopes pin repository netlist inputs that match the Git
blobs at `0af433d9`, including the regenerated resistor DUTs. The records
correct the submission provenance and the Challenge #5 timing margins. The
layout text also records the shared drive measurement coverage, the doubled
resistor width and the separate measured clamp and OUT values on each DUT.
The item-7 discussion identifies the December and original PEX baselines.
No simulation was run for this correction. The reproduction table pins the
updated `layout/README.md`, and the envelope is re-attested with the CI-pinned
klt (`33df0b12`).

## Re-audit for issue #1260 (2026-12-22)

The `input-transfer-characteristic` row of `sim/README.md`'s facet table
now names the bench's third request, `request-hysteresis-typical.json`,
alongside `request-hysteresis.json` and `request-levels.json`, and says
that the typical request is one corner and runs on the local engine. Its
spec-claim cell states that the levels and typical hysteresis envelopes
are the T1 item-5 `input_levels` and `input_hysteresis` evidence. The
facet count stays at eighteen at this pre-merge audit (the #1196 merge
follow-up below brings it to nineteen). The reproduction link resolves to
`sim/input-transfer-characteristic/klt/README.md`, whose Reproduce section
carries the local command the row describes. The file hashes to
`1e44c8aa...`, replacing `735fd077...` from the #1248 re-audit above.

No other entry of the inventory changed: `README.md`, `LICENSE`,
`spec/gate-driver.md`, `design/README.md`, `sim/harness/README.md`,
`layout/README.md`, `design/gate-driver-characterization.md` and the
canonical `jobs.signoff` keep their rows under this re-audit
(`layout/README.md`'s row reflects the #1270 and #1204 re-audits above).
The item 10 envelope was
regenerated with the CI-pinned grader (`33df0b12`) over this tree and this
inventory. The audit ran the three checks declared in the attestation
inventory.

### Merge follow-up for #1260 and #1196 (2026-12-22)

After merging `origin/main` at `a32a864d`, the facet table contains nineteen
entries. It retains #1196's guaranteed-off UVLO row (including the superseding
record) and #1260's input-transfer row with the typical-only hysteresis
request. Both reproduction links resolve, and all five named requests exist
and appear in the linked READMEs. The PDK resolution paragraph includes both
facets. The combined `sim/README.md` hashes to `07d6d22f...`, and the
reproduction table pins that hash. The item-10 envelope is regenerated with
the CI-pinned grader (`33df0b12`) over the combined inventory and staged tree.

## Re-audit for issue #1266 (2026-12-22)

At the issue-#1266 branch head (on top of `origin/main` at `574c0e1b`, after
merging #1301 and #1303), two listed files changed and were re-read against
the findings above; their refreshed rows are in the table:

- `sim/README.md` (**read** the diff): the post-layout drive paragraph now
  attributes the manifest-equality assertion to
  `sim/test_gen_requests_drive.py` and the byte-for-byte reproduction of the
  committed requests to `sim/test_gen_requests.py`, where before it named
  the one file for both. Nothing else in the file moved: the facet table, the
  PDK resolution paragraph, every reproduction command and every other link
  target are as the #1260 merge follow-up above left them.
- `sim/harness/README.md` (**read** the diff): the UVLO grading-limits
  paragraph (`harness/uvlo_limits.py`) now names
  `sim/test_gen_requests_uvlo.py` for the test that compares the runner's
  and the generators' limits and for the failure an edit to a value now
  raises, beside `sim/test_gen_requests.py` for the committed requests it
  moves. The `klt_request.py` section's statement that
  `sim/test_gen_requests.py` re-runs every generator and fails if any output
  moves a byte is unchanged and still holds.

The change behind both is the split of `sim/test_gen_requests.py` (10,796
lines, 57 top-level classes, 155 tests at `574c0e1b`) into four per-area
siblings (`sim/test_gen_requests_uvlo.py`, `..._startup.py`, `..._drive.py`
and `..._oxide.py`) over one shared module, `sim/gen_requests_testlib.py`,
with the byte comparison and the sandbox self-check kept in
`sim/test_gen_requests.py`. The audit ran the result rather than reading it:
the 155 `Class.test_method` names the five test modules load are the same
155 the single file loaded at `574c0e1b` (compared as sorted lists, no
duplicate); each module passes alone under `python3` on 3.12 and on 3.9.25;
and no test module imports another `test_*.py` module (every import
statement read, and `sys.modules` listed at run time). Every top-level block
of the original was compared byte for byte with its new home; the only
original lines not carried over are the eight lines of the module docstring
paragraph that pointed at "the other classes". #1301's edit to
`StartupRequestsAreNamedForTheirDecks`, merged from main after the split was
first cut, is carried in `sim/test_gen_requests_startup.py` by the same
comparison. Both new module names resolve
as files beside the two READMEs' mentions. No bound, reproduction command,
spec limit or other link target moved; `spec/` is untouched.

The `sim/README.md` row in the reproduction table above moves from
`07d6d22f...` to `cf8e793d...` and the `sim/harness/README.md` row from
`4f716fa0...` to `af452241...`, each matching `sha256sum` at this head. The
envelope's member rows were re-attested with the CI-pinned klt (`33df0b12`)
over the staged tree, the attestation running the three checks declared in
its inventory. The merged `ci.yml` edit (#1303, the 3.9-floor step in the
`test` job) lies outside `jobs.signoff`: its canonical pin is unchanged, and
only the envelope's informational raw-bytes digest of that file moves with
the re-attestation. The other listed files are unchanged.

## Re-audit for issue #1284 (2026-12-22)

At the issue-#1284 branch head (on top of `origin/main` at `3f37bb06`),
three listed files changed and were re-read against the findings above;
their refreshed rows are in the tables:

- `README.md` (**read** the diff): step 6 of the reproduction list no longer
  names a UVLO trip script among the dedicated campaigns. It lists
  `sim/device-mv-fet`, `sim/low-side-power-switch` and the `*-mismatch`
  campaigns, and one added sentence says the standalone UVLO trip and
  response rows are reproduced as `klt sim` requests from
  `sim/uvlo-trip-verification/klt/`. The what-the-block-is paragraphs, the
  spec table and every other reproduction step are untouched, and the three
  links of step 6 (`sim/README.md`, `sim/harness/README.md`,
  `verification/signoff/testbenches.inventory.md`) resolve as before.
- `sim/README.md` (**read** the diff): the `uvlo-trip-verification` row of
  the facet table now gives the `klt sim` route (the trip and response
  requests, the two rail requests, the generator that renders them, and a
  link to that directory's README for the command lines) in place of the
  dedicated script, says which record the retired runner produced and that
  reproducing it means checking out the commit that made it, and keeps the
  note that `run_corners.py` runs only a discovery subset. The PDK
  resolution paragraph adds this facet's trip and response requests to the
  ones that resolve the PDK through `klt`'s own search. The table still has
  nineteen rows, and no other row, command or link target moved.
- `sim/harness/README.md` (**read** the diff): the device-runner section
  names two families (`sim/device-*`, `sim/low-side-power-switch`) where it
  named three, lists two optional keywords of `campaign.run_device_main`
  where it listed three (`deck_bytes` is removed from the driver, and from
  `report.write_device_netlist_snapshot`, having had no caller but the
  retired runner), and describes the retired runner's two-deck corner log in
  the past tense beside the committed logs it explains. The UVLO
  grading-limits section says the `klt sim` generators are what grade
  against `harness/uvlo_limits.py` and that the standalone runner was a
  second path until this issue.

The change behind all three is the retirement of the standalone UVLO trip
runner (`run_uvlo_trip.py` under `sim/uvlo-trip-verification/`), approved by
operator ruling on issue #1284: the script is deleted and the `klt sim`
requests under that experiment's `klt/` are the one way to reproduce the
UVLO trip and response rows. That is a change to how a result is
reproduced, so the reproduction finding was re-checked rather than assumed:
every path the new text names exists (the four `request-*.json`, the
generator `klt/gen_requests.py` and the `klt/` README beside them, record
`20260826-013053-6299c36` and its `corners/` directory), the new link in the
facet table resolves, and the README it points at carries the full command
lines. The route is not a like-for-like replacement, and the item-9
inventory (`verification/signoff/testbenches.inventory.md`, re-audited for
the same issue) says how it differs. The harness record, its corner logs and
its netlist snapshot are untouched, and the append-only check
(`python3 sim/check_records.py --require-append-only`) exits 0 against the
merge base. No bound, spec limit or grading limit moved; `spec/` is
untouched, and no simulation was run.

The `README.md` row in the artifact table above moves from `1d254033...` to
`3bd6d773...`. In the reproduction table the `sim/README.md` row moves from
`cf8e793d...` to `db6808aa...` and the `sim/harness/README.md` row from
`af452241...` to `ae287219...`. Each matches `sha256sum` at this head. The
envelope's member rows were re-attested with the CI-pinned klt (`33df0b12`)
over the staged tree, the attestation running the three checks declared in
its inventory. This branch does not touch `ci.yml`. An edit merged since the
#1266 re-audit (#1308, to the 3.9-floor step in the `test` job) lies outside
`jobs.signoff`: the canonical pin is unchanged, and only the envelope's
informational raw-bytes digest of that file moves with the re-attestation.
The other listed files are unchanged.

## Re-audit after merging main at `6a04c623` into PR #1238 (2026-12-24)

This merge keeps the audit sections of both sides as written. In the
reproduction table the `sim/README.md`, `sim/harness/README.md` and
`design/gate-driver-characterization.md` rows come from main, and the
`spec/gate-driver.md` row comes from this branch. Both sides changed
`layout/README.md`: the merged file keeps main's text and this branch's core
netlist counts (31 thick-oxide and four thin-oxide MOS instances), and hashes
to `65ef9c78...`. The reproduction table pins that hash. Item 10 is re-attested
over the combined inventory with CI's pinned klt (`33df0b12`).

## Re-audit for issue #1446 (2026-12-28)

The item-10 envelope moves to klayout-tools' per-file records format
(klayout-tools #5945; `--migrate-records`, #5947, PR #11628, commit
`8dd067e1`). Nothing in this re-audit relaxes an audit finding; every
finding above still holds. Changes:

- **The envelope is a judgment envelope plus a records file.**
  `repo-hygiene.generic.json` is now `"kind": "generic-records"`
  (`record_format: 2`): it keeps the three audit commands' results, each
  under an `id`, and the `covered` list, and no longer carries the ten
  per-file hashes, the combined digest or the counts. Those hashes are in
  `verification/signoff/repo-hygiene.generic.records`, one JSON line per
  covered file, sorted by path, with an owner line naming the attest
  inventory. The migration (`klt signoff --migrate-records --manifest
  verification/signoff/manifest.json`) converted item 10 only: 10 pins and
  3 command judgments carried, the other 26 citations skipped as not
  attestations, none refused, and `manifest.json` byte-unchanged, because
  the manifest pin was already the attest inventory's hash and still is.
  Before the re-attest, each records line was compared with the classic
  envelope at this branch's base: the same ten paths, the same digest per
  path, the same `attest: "yaml"` / `select: "jobs.signoff"` rule on the
  `ci.yml` line (its informational raw-bytes digest is the one thing not
  carried, since the records format does not commit it), and the three
  commands with identical argv, cwd and exit status.
- **Why.** Every re-attestation used to rewrite the one envelope that held
  all ten hashes, so two PRs that each renewed a different file conflicted
  on it. A records line is renewed alone, and git merges the file line by
  line. Two limits stay: two PRs that renew the *same* line still conflict
  (that conflict is the gate working), and the envelope still records
  `provenance.klt_version`, so attest with the CI-pinned build.
- **The grader pin moved, `33df0b12` to `8dd067e1`** (this file's own
  signoff job changed, which is a gate change and why the re-attest below
  was required): a grader that predates the format renders
  `generic-records` as `unmet` / `unrecognized_envelope`, so the pin had to
  move before the format was adopted. See `verification/signoff/README.md`,
  "Grader pin move, 33df0b12 to 8dd067e1". CI's `--no-deps` install list is
  unchanged: at the new pin the CLI entry still eagerly imports exactly
  `jsonschema`, `pyyaml` and `klayout`, checked by installing the pinned
  commit with `--no-deps` plus those three and running the full grading
  path.
- **The gate is unchanged.** The grader re-hashes every records line
  through the same rule the classic pins used (raw bytes; the canonical
  YAML parse for the `ci.yml` line) and lists each member as `verified` or
  stale in the item-10 citation; the git index must track the records file,
  as it must every bound artifact. On this tree, before the re-attest, the
  `ci.yml` pin edit alone rendered item 10 `unmet` / `stale_evidence`;
  after it, `met` again with all ten members `verified`. The comment-only,
  key-reorder and unrelated-job controls, the un-refreshed raw-byte entry,
  the records-specific refusals and a scratch-repo migration are in
  `verification/signoff/test_check_tier_report.py` (klt-gated, run in CI's
  signoff job against the pinned build).
- **`check_tier_report.py`** learned the `generic-records` kind: pass 1
  anchors the envelope to the attest inventory through its declared
  `provenance.input.path` exactly as before (the manifest pin is that
  inventory's hash) and requires the `records` reference to name an existing
  in-repo file; it does not re-hash the records lines, which the fresh
  render re-hashes, as it did the classic pins.

What was actually run for this re-audit: the three declared checks (all
passing, PDK-free, re-run by the re-attestation itself); the migration and
the pin-move render comparison recorded in the signoff README; and
`check_tier_report.py` with its test module, against the pinned build. The
rows in the tables above are unchanged: this branch edits none of the nine
raw-byte members, and the `ci.yml` row carries no raw pin. No simulation,
netlisting or layout flow was run for this re-audit.

## Re-audit for issues #854 and #927 (2026-12-29)

Two changes inside `jobs.signoff`, both approved by operator ruling on
2026-12-29 (`remove_now_batched` on #854, `split_now_batched` on #927) to
share this one re-attestation:

- **The layout-provenance tests run once.** The `Layout provenance freshness`
  step no longer runs `layout/test_check_layout_provenance.py`; it still runs
  the live checker, `layout/check_layout_provenance.py`. The test module needs
  no `klt` and is discovered by the `test` job's `scripts/run_tests.py` step.
- **The item-10 attest regressions have their own command.** The two classes
  that drive the real grader moved, assertions unchanged, from
  `verification/signoff/test_check_tier_report.py` to
  `verification/signoff/attest_item10_regressions.py`, which the signoff job
  runs in place of the combined module after installing the pinned grader.
  A missing or too-old `klt` is now an error there, where it was a skip. The
  stdlib cases stay in `test_check_tier_report.py` and run in the `test` job
  only.

The CI finding above still holds, with one correction to where things run: the
signoff job runs the attest regressions and the two freshness checkers; the
stdlib checker tests and the layout-provenance tests run in the `test`
(harness self-test) job, which is a required status check on `main` beside the
lint and signoff jobs. The evidence-record and append-only check in `lint` is
untouched. The grader pin and the install step are unchanged (#570 is not part
of this change).

What was actually run for this re-audit: the three declared checks (re-run by
the re-attestation itself); `attest_item10_regressions.py` under the pinned
build `8dd067e1` (23 cases pass), with no `klt` on `PATH` and with a stub
`klt` that rejects `--attest` (both exit nonzero);
`test_check_tier_report.py` with and without `klt` (67 cases, no skips);
`scripts/run_tests.py` with no `klt` (all modules pass); the live
layout-provenance checker; and `check_tier_report.py`. Before the re-attest,
the `ci.yml` edit rendered item 10 `unmet` / `stale_evidence`. The rows in the
tables above are unchanged: none of those raw-byte members is edited, and the
`ci.yml` row carries no raw pin. No simulation, netlisting or layout flow was
run.

## Re-audit for issue #1469 (2026-12-29)

One raw-byte member changed: `layout/README.md`, one line of the directory
listing. `common/report_id.py` was described as "shared <record-id> minting";
it now reads "git sha lookup for the run scripts' <record-id>". That matches
the tree: the ID format moved to `sim/harness/record_id.py`, shared with
`sim/`, and `report_id.py` holds only the git sha lookup. The Status and
Regenerating sections, and every reproduction command, are unchanged. The
findings above still hold. Only that file's row in the tables above moved.

What was actually run for this re-audit: the three declared checks (re-run by
the re-attestation itself) and `check_tier_report.py`, under the CI-pinned
grader `8dd067e1`. No simulation, netlisting or layout flow was run.

## Re-audit for issue #1472 (2026-12-29)

One raw-byte member changed: `sim/harness/README.md`, the "`klt sim`" mismatch
campaign example. The example no longer defines a `PointOutcome` subclass with
a `reference_delta` method or passes `outcome_cls`, and the `PointOutcome`
bullet now says `campaign.PointOutcome` is the default. That matches the tree:
`campaign.control_table_rows` does the reference subtraction itself, and
`run_mismatch_main` defaults `outcome_cls` to `PointOutcome`. No reproduction
command changed. The findings above still hold. Only that file's row in the
tables above moved.

What was actually run for this re-audit: the three declared checks (re-run by
the re-attestation itself) and `check_tier_report.py`, under the CI-pinned
grader `8dd067e1`. No simulation, netlisting or layout flow was run.

## Re-audit for issue #1674 (2026-12-30)

One raw-byte member changed: `layout/README.md`, one line of the directory
listing. The `common/report_id.py` entry is replaced by
`common/signoff_store.py`, "run scripts' <record-id> and signoff output
storage". That matches the tree: the git sha lookup moved into its only caller,
`signoff_store`, and `report_id.py` is gone. The Status and Regenerating
sections, and every reproduction command, are unchanged. The findings above
still hold. Only that file's row in the tables above moved.

What was actually run for this re-audit: the three declared checks (re-run by
the re-attestation itself) and `check_tier_report.py`, under the CI-pinned
grader `8dd067e1`. No simulation, netlisting or layout flow was run.

## Re-audit for issue #1718 (2026-12-30)

One raw-byte member changed: `sim/harness/README.md`, one bullet of the
campaign-helper description. The record-table formatter list names
`sigma_range_summary` where it named `point_sigma_summary`. That matches the
tree: `distribution_table_rows` now returns its unrounded sample sigmas, the
INB and IN_DRV runners format them with `sigma_range_summary`, and
`point_sigma_summary` is gone. No reproduction command changed. The findings
above still hold. Only that file's row in the tables above moved.

What was actually run for this re-audit: the three declared checks (re-run by
the re-attestation itself), `test_harness_campaign` and
`test_harness_script_helpers`, and `check_tier_report.py`, under the CI-pinned
grader `8dd067e1`. No simulation, netlisting or layout flow was run.

## Re-audit for issue #570 (2026-12-30)

One attested member changed: `.github/workflows/ci.yml`, inside
`jobs.signoff` (operator ruling on #570, `resolve_at_current_pin`). The
grader install step drops `--no-deps` and its second `pip install` of a
hand-listed `jsonschema`, `pyyaml` and `klayout`; pip now resolves the runtime
dependencies from the pinned package's own metadata. The step name and comment
moved with it. The grader commit (`8dd067e1`), every other step and every
check the job runs are unchanged. The reproduction recipe in
`verification/signoff/README.md` carries the same one-line install; that file
is not an attested member. The findings above still hold. No row in the tables
above moved.

What was actually run for this re-audit: the one-command install in a fresh
Python 3.12 virtual environment, then `python -m pip check` (no broken
requirements); under that build, `attest_item10_regressions.py` (23 cases
pass), `test_check_tier_report.py` (66 cases pass), `.github/scripts/lint.sh`,
the three declared checks (re-run by the re-attestation itself) and
`check_tier_report.py`, which passed on the unchanged tree before the edit.
Before the re-attest, the `ci.yml` edit rendered item 10 `unmet` /
`stale_evidence`. No simulation, netlisting or layout flow was run.

## Re-audit for issue #1913 (2026-12-30)

One raw-byte member changed: `sim/harness/README.md`, the `PointOutcome`
bullet, which now lists the `log_draws(worst)` accessor. That matches the tree:
`campaign.PointOutcome.log_draws` yields the seed-A control and then `worst`
when present, and `campaign.write_outcome_logs` and the Ron*W runner's
`write_logs` both use it. No reproduction command changed. The findings above
still hold. Only that file's row in the tables above moved.

What was actually run for this re-audit: the three declared checks (re-run by
the re-attestation itself), `test_harness_campaign` and
`check_tier_report.py`, under the CI-pinned grader `8dd067e1`. No simulation,
netlisting or layout flow was run.

## Re-audit for issue #1922 (2026-12-30)

The generator unit-test example in `layout/README.md` and the check-limit
example in `sim/harness/README.md` each dropped a comment naming an npm
alias removed from `package.json`. Both documented commands passed from
the repository root. `python3 layout/test_gen_gate_driver_core.py` ran 80
tests and `python3 sim/test_harness_checks.py` ran 48.

The CI-pinned grader (`8dd067e1`) identified both README records as stale
before the refresh. Re-attestation ran the three declared audit checks.

## Re-audit for issue #2028 (2026-12-31)

The device-runner example in `sim/harness/README.md` now returns the raw
log and parsed measurements. Its description of `corner_key` matches
`campaign.run_device_main`, which derives the log filename and progress ID
from the same corner name and temperature used for the results key.
Replaying the archived simulator output through both device runners
reproduced all 30 log files byte for byte and printed their IDs in grid order.

## Re-audit for issue #2446 (2027-01-02)

One raw-byte member changed: `layout/README.md`. The LVS reference now
carries the schematic's NMOS body nets (1,102 on `GND_DRV`, 3 on
`GND_LOGIC`) instead of `GND_LOGIC` on all 1,105, and six passages follow
it: the Status table's body-tie row, the last paragraph of "Regenerating",
the NMOS bullet of "Body ties and guard ring", two sentences of "Why
`ground_rail_isolation` exists", the LVS section (latest report, the
transform list, and a new issue #2446 paragraph with two comparison tables)
and the body-terminal bullet of "Known gaps". "Regenerating" no longer says
`klt lvs` cannot match under the GDS's own klt; it says what caused the
earlier mismatch.

I checked each changed statement against its source. The cited report
`20270102-014701-e9d943f.lvs.json` exists, names the committed GDS
(`sha256:6f68d08e…`) and the regenerated reference (`sha256:78de3bbc…`), and
reads `match`, 2315/2315 devices, 566/566 nets and 25/25 pins under klt
`0.10.11.dev116+g72919b52fe22`. The counts in the two tables are the ones
the scratch `klt lvs` runs returned under the four builds named. The
1,102 / 3 split is the schematic netlist's, and an extraction under klt
`0.10.19.dev244` reads the same. Every in-page link and relative file link
in the file resolves. No reproduction command, bound or spec limit moved.
The findings above still hold. Only that file's row in the tables above
moved. The manifest's item 4 and item 11 LVS citations move to the new
report, and no item's grade changes.

What was actually run for this re-audit: `layout/lvs/run_lvs.py` on the
committed GDS under klt `0.10.11.dev116` (the report above); `klt lvs` in
scratch under klt `0.9.2.dev1029`, `0.10.0`, `0.10.11.dev116` and
`0.10.19.dev244`; `layout/lvs/test_make_reference.py` (18 tests) and
`layout/test_gen_gate_driver_core.py` (80 tests); `.github/scripts/lint.sh`;
the three declared checks (re-run by the re-attestation itself) and
`check_tier_report.py`, under the CI-pinned grader `8dd067e1`. No simulation
was run and the GDS was not regenerated.

## Re-audit for PR #2463 review (2027-01-02)

One raw-byte member changed again: `layout/README.md`. The review found that
it credited a passing LVS result with checking each NMOS's own body tap. klt
extracts one NMOS body net per connected DNWELL, and all 17 `LVPWELL` patches
share one DNWELL. Six passages now say that a match compares extracted body
nets and can miss an open tap in one patch: the Status table's body-tie row,
the NMOS bullet of "Body ties and guard ring", the issue #2446 passage of the
LVS section (which gains a third table), "What the LVS verdict covers", the
`erc.missing_tie` bullet of "Supply-island ERC", and the body-terminal bullet
of "Known gaps". The NMOS bullet also now counts 3 and 17 NMOS devices where
it gave the 4 and 31 of both polarities.

I checked the new statements against their sources. The per-DNWELL body net
is `substrate_isolation=(12, 0)` and the `connect_global` loop over its
islands in klt `72919b52fe22`'s `extract.py`. The third table holds the
results of `klt lvs` (`0.10.11.dev116`) and `klt erc` (`0.9.2.dev1029`) on
three copies of the committed GDS, with 0, 7 and 229 tap contacts removed.
The contact counts per patch (5 to 107) were read from the GDS, and the 3 and
17 NMOS from the schematic netlist. Every in-page link and relative file link
in the file resolves. No reproduction command, bound or spec limit moved. The
findings above still hold, only that file's row in the tables above moved,
and no item's grade changes.

What was actually run for this re-audit: the scratch `klt lvs` and `klt erc`
runs above; `layout/lvs/make_reference.py`, whose output is byte-identical to
the committed reference; `scripts/run_tests.py`; `.github/scripts/lint.sh`;
the three declared checks (re-run by the re-attestation itself),
`check_tier_report.py` and `attest_item10_regressions.py`, under the CI-pinned
grader `8dd067e1`. No simulation was run, and the GDS and the LVS and ERC
records were not regenerated.

## Re-audit for issue #2469 (2027-01-02)

One raw-byte member changed: `layout/README.md`. The layout checker's
`devices` check now compares the extracted transistor model name
(`nfet_06v0`, `pfet_03v3`, …) where it compared `nfet` or `pfet`, and its
`voltage_domain` check no longer copies `klt extract`'s
`voltage_domain_warnings` into the check report. Three passages follow it:
the `devices` and `voltage_domain` rows of the Checks table, and the
`Dualgate` bullet of "Known gaps". That bullet said klt extracts every
thick-oxide device as a 3.3 V model and that klayout-tools #1089 was still
open. It now says that the curated DRC deck reads `Dualgate` for a few rules
only, that extraction binds the 6 V models and the checker compares them,
that LVS does not compare voltage class, and why the post-layout DUT still
binds models by drawn L. It gains one table of scratch comparisons.

I checked each changed statement against its source. klayout-tools #1089 is
closed (2026-08-24, as a finished tracking issue), PRs #1115 and #1119 are
merged, and `v0.3.0` is the first tag that contains #1119's merge commit. The
committed DRC report `20261222-030153-814ebc0` carries one
`coverage.voltage_domain_warnings` entry and 97 `unmodeled_rules`. The
table's values are what `klt extract`, the checker before and after this
change and `klt lvs` returned under klt `0.10.19.dev244`, on the committed
GDS and on a scratch copy with `Dualgate` cut away over `x2_XMN3`. With
`options.compare_mos_flavour` set, `klt lvs` rejects the generated reference
and asks for the `subckt-call` form. `mk_extracted_dut.py` binds by device
class and drawn L, and its T2 text is unchanged. Every in-page link and
relative file link in the file resolves. No reproduction command, bound or
spec limit moved. The findings above still hold, only that file's row in the
tables above moved, and no item's grade changes.

What was actually run for this re-audit: `layout/check_gate_driver_core.py`
on the committed GDS (five checks pass; `gate_driver_core.checks.json` is its
regenerated report) and on the scratch copy; the previous checker and
`klt lvs` on both streams, in scratch; `layout/lvs/make_reference.py`, whose
output is byte-identical to the committed reference;
`layout/check_layout_provenance.py`; `scripts/run_tests.py`;
`.github/scripts/lint.sh`; the three declared checks (re-run by the
re-attestation itself), `check_tier_report.py` and
`attest_item10_regressions.py`, under the CI-pinned grader `8dd067e1`. No
simulation was run, and the GDS and the DRC, LVS and ERC records were not
regenerated.

## Re-audit for issue #2539 (2027-01-02)

One raw-byte member changed: `sim/harness/README.md`, two paragraphs of the
`set num_threads=1` note under "Writing a testbench". The note gains a
paragraph naming `runner.NGSPICE_SINGLE_THREAD_CMD` as the one spelling both
emitters read. Its paragraph on the standalone runners now says that
`device-mv-fet`, `low-side-power-switch` and
`low-side-power-switch-ronw-mismatch` all take the pin through
`run_corner_deck()` and that none calls `control_preamble()` directly, where
it had said scripts that stage their own decks call it directly. That matches
the tree: the pin is one constant in `harness/runner.py`, which
`compose_deck()` emits into every generated deck and
`script_helpers.control_preamble()` reads as its first line, and no script
outside `harness/` references `control_preamble()`. The three `*-mismatch`
runners reach `compose_deck()` through `run_samples`. No reproduction command
changed. The findings above still hold. Only that file's row in the tables
above moved.

What was actually run for this re-audit: `sim/test_harness_runner.py` (54
tests) and `sim/test_harness_script_helpers.py` (38 tests); a byte comparison
of the generated deck's control lines (a plain and a mismatch draw), the
complete standalone preamble and the staged `control.spice` against the same
artifacts captured at `f61601f9` before the change (identical by `cmp` and
sha256); three mutation checks (either emitter retyping the literal, and a
typo in the shared constant), each caught by the new tests;
`scripts/run_tests.py`; `.github/scripts/lint.sh`; the three declared checks
(re-run by the re-attestation itself), `check_tier_report.py` and
`attest_item10_regressions.py`, under the CI-pinned grader `8dd067e1`. No
simulation, netlisting or layout flow was run.
