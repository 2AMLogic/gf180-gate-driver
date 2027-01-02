# verification/signoff — the block's graded T1 state (issue #239)

This directory is how this block's gap to **T1 sim-validated** is stated from
here on: a [`klt signoff`](https://github.com/2AMLogic/klayout-tools/blob/main/docs/cli/signoff.md)
**block manifest** feeding the mechanical grader, with the graded output
committed beside it — **the verdict of record** (see the gap-to-T1 tracker,
issue #22), replacing the hand-maintained checkbox list in that issue's body.
A hand-read checklist goes stale silently the moment either the evidence or
the checklist itself moves (the 2026-09-17 eleventh item, klayout-tools#2025,
invalidated every prior hand-read in the fleet at a stroke); a manifest is
re-graded by a command, and CI re-grades it on every PR.

## Files

| file | what it is |
|---|---|
| `manifest.json` | The block manifest: `block` / `kind` and, per T1 item, the committed evidence envelope backing it, each pinned to the `content_hash` of the artifact the check actually ran against. Consumed as-is by fleet roll-ups ([2AMLogic/2am#956](https://github.com/2AMLogic/2am/issues/956)). |
| `tier-report.json` | The committed record of `klt signoff --manifest manifest.json --format json` — the graded item table. Regenerate after any evidence/manifest change; `check_tier_report.py` fails CI if it drifts from a fresh render. |
| `gate-driver-characterization.generic.json` | T1 item 8's opt-in `generic` evidence envelope wrapping `design/gate-driver-characterization.md` (the one item that names no `klt` verb). Its `provenance.input.content_hash` pins that report, so editing the report without refreshing this envelope renders the item stale. |
| `design-sources.generic.json`, `layout.generic.json`, `testbenches.generic.json` | The artifact-bound `generic` envelopes for T1 items **1**, **2** and **9** (klayout-tools#2843). Each declares `"t1_item": <n>` and names the audited artifact in `provenance.input.path` (`{"path", "scope": "repo"}`) with its `content_hash`; the manifest pins that same hash. |
| `repo-hygiene.attest.json`, `repo-hygiene.generic.json`, `repo-hygiene.generic.records`, `repo-hygiene.inventory.md` | T1 item **10** (issue #289; produced by `klt signoff --attest 10` since #511, with `--records` since #1446): the klt attestation inventory, the artifact-bound `generic-records` judgment envelope it emits (`"t1_item": 10`; the manifest pins the inventory's hash through it), the per-file records file beside it (one JSON line per covered file — the ten hashes the envelope used to carry inline, in a form git merges line by line, klayout-tools #5945), and the audit narrative + append-only re-audit trail (itself a raw-byte entry of the inventory). The inventory lists `README.md`, `LICENSE`, `spec/gate-driver.md`, the reproduction documents and the audit file as raw-byte entries, and `.github/workflows/ci.yml` as a canonical-YAML entry (`attest: "yaml"`, `select: "jobs.signoff"`, klayout-tools #5862): comments, key reordering and every edit outside the signoff job are not drift, while a weakened gate still is. |
| `design-sources.inventory.md`, `testbenches.inventory.md` | The audited inventories items 1 and 9 bind to: every listed source/testbench with its sha256, the regeneration or cold-start command, and what the audit did and did not run. Read the "What was actually run" sections before quoting either `met`. |
| `check_tier_report.py` | The freshness gate run by the `signoff` CI job (and `npm run signoff:check`): anchors every manifest pin to the live tree's sha256, re-runs the grading, and diffs the fresh render against the committed report. Explicit `provenance.input.path` bindings are resolved with the grader's own semantics (string beside the envelope, repo-scoped object from the repo root; a malformed declared path fails, never falls back to `source`), every `path` + `sha256:` pair an inventory lists is re-hashed, and a `generic-records` envelope's `records` reference must name an existing in-repo file (its lines the grader re-hashes in the render). |
| `yield/*.samples.json`, `yield/*.yield.json` | T1 item **6** (issue #368): per campaign, the `klt yield` sample-set document (converted from the committed `sim/*-mismatch` `samples-*.csv` by `sim/mc_to_yield.py`) and its committed `klt yield --format json` report. The manifest pins each *samples* file (a `yield` citation's `content_hash` is the hash of the samples document its report names). |
| `test_check_tier_report.py` | Stdlib regression tests for the checker: both path forms, malformed/missing/stale/wrong-item cases, `source` unable to redirect a binding, the `generic-records` kind and its `records` reference, the legacy item-8 rule, compound item 11, inventory hashes, committed-tree checks. Needs no `klt` and skips nothing: `python3 verification/signoff/test_check_tier_report.py`, also picked up by `python3 scripts/run_tests.py` (the `test` CI job). |
| `attest_item10_regressions.py` | The item-10 attest gate driven end to end through the real grader, on a classic and on a record-format envelope in a scratch git repo. Needs `klt` at the pinned build on `PATH` and exits nonzero without it: `python3 verification/signoff/attest_item10_regressions.py` (run by the `signoff` CI job). Not named `test_*.py`, so discovery does not run it. |

## Current graded state: 9/11 met, tier `null` — the honest state

Items **1 (design sources)**, **2 (layout)**, **3 (DRC clean)**, **4 (LVS
clean)**, **6 (Monte Carlo yield)**, **8 (characterization report)**, **9 (testbenches shipped)**, **10
(repo hygiene)** and **11 (power delivery, structural)** grade `met`; items
**5 and 7** render `unmet` with a per-item `reason` in
`tier-report.json` (items 5 and 7: `check_failed`, see below). Nine of eleven is not tier T1, and "met" on items 1, 2, 9
and 10 means what the next section says, no more. An `unmet` row with a `reason` is the machine-readable
statement of the gap (#239).

### Items 1, 2, 9, 10: artifact-bound attestations (issues #288, #289)

Since klayout-tools#2843 (merge `3a75c3ae`), `klt signoff` accepts a `generic`
envelope for items 1, 2, 9 and 10 (the last bound by #289) when it declares `t1_item`, names the audited
artifact in `provenance.input.path` with its `content_hash`, the manifest pins
the same hash, and the grader re-hashes the artifact
(`citation.artifact_binding.input_verified: true`). **That binds bytes, not
truth.** The grader does not regenerate a schematic, re-run a simulation or
re-audit a list; it proves the attestation names exactly these bytes and
turns `unmet` if they change. What each audit found:

- **Item 1** (binds to `design-sources.inventory.md`) — all four cells were
  re-netlisted with xschem 3.4.4 in a scratch export. Device lines and
  instantiated `.subckt` lines equal the committed netlists, but the files are
  **not byte-identical** (line wrapping, header blocks, a commented `**.subckt`
  port order, and `output_stage.spice`'s trailing `.end`). `.sym` files were
  not regenerated.
- **Item 2** (binds to `layout/gate_driver_core.gds`, the bytes items 3, 4 and
  11 already pin) — attested on **documented provenance**
  (`layout/gate_driver_core.provenance.json`: layout, source-netlist and
  generator hashes match the live tree) and, since issue #362, on
  **reproducibility**: re-running the generator with klt
  `0.7.1.dev2599+geaf26f00df36` into a scratch directory reproduced the
  committed bytes exactly (`cmp` identical, 2026-10-24; repeated 2026-12-21
  before #1204 regenerated the GDS under that same build, which moved only the
  Dualgate marker and the P+ guard ring). The previous GDS did
  not reproduce under later klt builds (2026-10-08, klt 0.6.0) and recorded
  klt `0.3.0+gc27f7eccf49c` on a dirty tree. The claim is tied to that klt
  build: a different `klt gen` can change the cells (as 0.3.0 → 0.7.1 did).
- **Item 9** (binds to `testbenches.inventory.md`) — every `sim/` experiment
  is listed with its manifest hash and cold-start invocation. `sim/pdk.json`
  pins the PDK *variant*; the *revision* (open_pdks `c6d73a35…`) is recorded
  per record, not machine-pinned. The primary post-layout record the
  characterization report cites
  (`sim/gate-driver-core-drive-with-uvlo-postlayout/records/20261123-222300-23c67d0.md`)
  was taken with every tracked file unmodified and carries no dirty-tree
  caveat (its "Clean-tree statement", line 146); the superseded 2026-08-26
  with-UVLO records (`20260826-063405-a7dcce1.md` and
  `20260826-072640-a7dcce1.md` in the same directory) were each taken
  against a dirty working tree, as their own provenance lines say (line 5
  and the git line at 126 in each). One invocation (the primary post-layout
  testbench, one process/temperature point set) was executed; the rest were
  checked by file existence and `run_corners.py --list`.
- **Item 10** (binds to the klt attest inventory `repo-hygiene.attest.json`
  since #511; before that, to `repo-hygiene.inventory.md`, issue #289) — the
  audit
  found `README.md` now states the block, carries the section 3 target/stretch
  table (hand-transcribed from `spec/gate-driver.md`, which stays
  authoritative; targets, not measured results) and gives root-relative
  reproduction instructions that separate validating committed evidence from
  generating new evidence; `LICENSE` is Apache-2.0; `.github/workflows/ci.yml`
  runs lint with evidence-record checks, the harness self-test and this
  signoff gate. The audit **read** those files and **executed** only
  `run_corners.py --check-env`/`--list`, `sim/check_records.py` and `npm run
  lint`; it did not re-run any simulation, netlisting or layout flow, did not
  observe CI run, and the README's "generate new evidence" commands were
  taken from the linked project documents, not exercised. Since #511 the
  envelope is the output of `klt signoff --attest 10` (the three PDK-free
  audit commands are declared in the inventory and run at attest time), and
  since #1446 it is a `generic-records` judgment envelope whose ten per-file
  hashes live in `repo-hygiene.generic.records`, one line per file. The
  grader re-hashes every one of those lines against the live tree when it
  grades the
  manifest: the raw entries (README, license, spec, reproduction documents,
  the audit file itself) by bytes — editing one without re-auditing and
  re-attesting fails `check_tier_report.py` — and `ci.yml` by the canonical
  parse of `jobs.signoff` only, so a comment-only edit or a step added to an
  unrelated job moves no pin and needs no chain refresh, while a change
  inside the signoff job is drift. Known gaps the README discloses: the layout
  GDS regeneration limitation above, and `sim/README.md`'s facet table
  omitting four on-disk experiments (`testbenches.inventory.md` is complete).

### Item 5: `klt sim` corner envelopes (issues #367, #376)

Item 5 cites seven `klt sim` envelopes, committed append-only under
`sim/gate-driver-core-drive-with-uvlo/klt/envelopes/` (`20261028-d7a2b69-*`),
from the **re-run route** (nothing re-expressed from the old records): the
schematic DUT `design/netlist/gate_driver_core.spice` (sha256 `1d442503…`,
pinned in each envelope's `environment.netlist_closure`) at the 45-point ±10 %
tied-rail matrix (four `…-nominal-*.json` shards, ratified *target* bounds) and
the 15-point 6 V stretch rail (three `…-stretch-*.json` shards, ratified
*stretch* bounds for current and propagation delay; rise/fall keep their only
bound). The requests and the generator that emits them are in
`sim/gate-driver-core-drive-with-uvlo/klt/` (`gen_requests.py`, `body.spice`).
The rows are `peak_source_current`, `peak_sink_current`, `propagation_delay`
and `rise_fall_time` (each measurement carries its `spec_row` tag). Issue #377
added `uvlo` and `drive_rail` from four more envelopes under
`sim/uvlo-trip-verification/klt/envelopes/` (requests and generator in that
directory; that closed the `gap` those two rows had carried), and #1260 binds
`input_levels` and `input_hysteresis` to two envelopes under
`sim/input-transfer-characteristic/klt/envelopes/`:

- `uvlo`, trip (`…-uvlo-trip.json`, 15 process × temperature points,
  `design/netlist/uvlo.spice`): falling trip 3.3–3.9 V and rising trip
  3.6–4.2 V (decision record 0001 Decision 4). **4/15 pass, 11 fail**, the same
  4 corners the harness record `20260826-013053-6299c36` passes — decision
  record 0018's false-trip finding is not softened and not encoded as an
  exception. Hysteresis is reported ungraded (a typical value only, no
  ratified worst-case range). So item 5 stays `check_failed`.
- `uvlo`, response (`…-uvlo-response.json`): lockout response < 500 ns
  (Decision 5), timed from `VDD_DRV` crossing 3.6 V to `OUT` at 0.5 V; 15/15
  pass, worst 237.7 ns (`ss`/−40 °C). The harness record timed from each
  corner's own trip; the difference is ~1 ns over the 1 ns step edge.
- `drive_rail` (`…-uvlo-rail-nominal.json`, `…-uvlo-rail-stretch.json`): a
  condition, not a measured bound, and `klt signoff` has only `{id}` /
  `{id, gap}` rows. It is graded as an `op` measurement of the applied rail at
  the DUT pin against the §3 band (4.5–5.5 V over the 45-point tied matrix;
  6.0 V at the 15 stretch points); 45/45 and 15/15 pass. The rail is an ideal
  source, so this **asserts the condition the other envelopes ran under**; it
  does not measure the design.
- `input_levels` (`sim/input-transfer-characteristic/klt/envelopes/20261221-363345bd-klt-sim-input-levels.json`,
  45 corners; issue #1260): `IN_DRV` reads high (≥ 0.9 × `VDD_DRV`) at
  0.7 × `VDD_LOGIC` and low (≤ 0.1 × it) at 0.3 × it, each from both
  approaches, on every tied nominal-rail point — **45 of 45 pass**. The
  verdict is taken on `IN_DRV`, upstream of the UVLO clamp; `OUT` is reported
  beside the clamp state (two cold low-line corners are locked out, the
  already-open finding of decision records 0018 and 0022).
- `input_hysteresis` (`sim/input-transfer-characteristic/klt/envelopes/20261222-abc6b26f-klt-sim-input-hysteresis-typical.json`,
  one corner; issue #1260): the quasi-static (1 ms per edge) width at
  `IN_DRV` and at `OUT` ≥ 0.33 V, graded at `tt` / 27 C / 3.30 / 5.00 V only,
  the typical point decision record 0001 Decision 2 names. **FAIL**:
  −0.011 mV and +0.013 mV against the 330 mV minimum. The fifteen-point
  characterisation beside it (`…-klt-sim-input-hysteresis.json`) is **not
  cited**: a `klt sim` limit holds at every corner of its request, so bound
  as it is the row would fail a receiver that meets the band at typical and
  not at another corner. It stays as committed evidence that the zero band is
  not a corner artefact. See "Input rows bound" below.

The response run's first batch attempt lost a Spot shard (5 corners `error`,
no values); that envelope was discarded and the request re-run in full with
5 shards — only the complete re-run is committed.

**Ratified exceptions are encoded by sharding (#376).** `klt sim` limits are
min/max only and apply to every corner of a request, so each excepted corner set
is its own request carrying the ratified bound; every other limit in every
request is the `spec/gate-driver.md` §3 bound. Exactly three corners differ, each
stated by a ratified decision record:

- DR-0016: stretch `ipeak_sink_a` >= 0.85 A at `ss_125c` (0.8776 A) and
  `sf_125c` (0.9221 A) — `request-stretch-hot-slow.json`.
- DR-0020: nominal `ipeak_source_a` >= 0.45 A at `ss_-40c_vlogic2p97v-vdrv4p50v`
  (0.49944 A) — `request-nominal-ss-cold-low.json`.

The seven drive shards partition the original 45 + 15 corners. Within those
shards, every graded row passes at all 15 stretch corners and 43 of 45
nominal corners. Across item 5, `failed_rows` lists `input_hysteresis`.

Item 5 still renders **`unmet`/`check_failed`**. Four cited envelopes fail:
the `uvlo` trip envelope (11 of 15 corners), the typical hysteresis envelope
(a failing row, see "Input rows bound" below), and two drive envelopes with
`sim__corner__errored_count` 1 in each. The errored corners have **no
ratified exception**, both routed to #378:

- `sf_-40c_vlogic2p97v-vdrv4p50v` (`request-nominal-main.json`): UVLO-locked, OUT
  never reaches 90 %, so rise/fall/propagation produce no value. Not a new
  observation: decision record 0018 Finding 2 already names `sf_-40c` and
  `ss_-40c` as the two locked corners at this point, and the false trip stays open.
- `ss_-40c_vlogic2p97v-vdrv4p50v` (`request-nominal-ss-cold-low.json`): the same
  lock-out. DR-0020 excepts only the source-current bound, which now passes at
  0.45 A; it does not except rise/fall/propagation at this corner, so those four
  rows stay errored.

The no-value timing rows at both locked corners are **bounded by draft decision
record 0022, awaiting operator ratification** (`proposed`; it extends 0018/0020
and relaxes nothing). They are not covered until it is ratified and encoded in
the requests, so item 5 renders as above.

The harness record scored the locked `ss_-40c` point with swing-relative
thresholds on a 0.24 V glitch; these envelopes use rail-normalised 10/50/90 %
crossings, so a block that never switches reports *no value* rather than a
flattering delay. The superseded un-sharded run (`20261027-03685aa-*`, #367)
stays in `envelopes/` as evidence but is no longer cited.

Method differences from the harness bench (`testbench/tb.json`): thresholds
are on rail-normalised monitors rather than min/max-swing vectors, the IN
pulse is built from a unit pulse scaled by `v(VDD_LOGIC)` (`supply_v` alters
DC sources only), `reltol=1e-4` is a body-level `.options` card (the fleet
runner drops `options.ngspice_options`), and the inherited sanity bands
(`n*_min_v ≥ −50 mV` etc.) are not re-asserted — they are not §3 rows and the
harness records still carry them. With `drive_rail`/`uvlo` expressed
(#377) no envelope-backed row is uncovered; item 5 is `check_failed` on the
failures above.

The grader pin moved to `879d39ba` for this: `3a75c3ae` grades the
multi-envelope list + `spec_rows` form `invalid_evidence`. Re-rendered with the
new pin, no other item's `status`/`reason` changed (only report metadata and
descriptive text).

#### Declared row set against the spec (issue #1232)

Item 5 grades the rows `spec_rows."5"` declares and nothing else: the grader
does not read the spec, so a spec row missing from that list is never graded
and never holds the item `unmet`. #367 took the four drive rows from §3 and
#377 added `uvlo` and `drive_rail`; the input-interface rows of decision record
0001 Decision 2, the full-block lockout behavior of Decision 5, and the
gate-oxide ceilings of `spec/gate-driver.md` §2.3 / §5 were left out of the
required row set. A UVLO redesign could have turned item 5 `met` with them
ungraded. They are declared now. Four rows lack graded envelope coverage and
are declared as `{id, gap}` rows: the grader lists each under
`detail.declared_gaps`, never counts it as covered, and keeps the item `unmet`
until an envelope covers it. A failing member is reported before
coverage is assessed, so the item's reason stays `check_failed` today; it
becomes `partial_coverage` once every cited envelope passes and a gap remains.
The eight envelope-backed rows, their envelopes and their bounds are unchanged;
the two `input_*` rows among them were gaps until #1260 bound them (below).
The table maps every row of §3 and every bounded row of §5 and of decision
record 0001 Decisions 2–5 to its row id and its envelope or gap, so the
declared set can be checked against those two documents.

| Spec row | Source | Row id | Envelope or gap |
|---|---|---|---|
| Drive rail 5 V nominal (+10 %), 6 V stretch | §3 | `drive_rail` | `…-uvlo-rail-nominal.json`, `…-uvlo-rail-stretch.json` |
| Peak source current ≥ 0.5 A, ≥ 1 A stretch | §3 | `peak_source_current` | the seven drive shards; DR-0020's `ss` low-line corner at ≥ 0.45 A |
| Peak sink current ≥ 0.5 A, ≥ 1 A stretch | §3 | `peak_sink_current` | the seven drive shards; DR-0016's `ss`/`sf` hot corners at ≥ 0.85 A |
| Propagation delay < 50 ns, < 25 ns stretch | §3 | `propagation_delay` | the seven drive shards |
| Rise/fall into 1 nF < 50 ns (10–90 %) | §3 | `rise_fall_time` | the seven drive shards |
| Logic input 3.3 V (2.97–3.63 V, decision record 0001 Decision 1) | §3 | — | Not a graded row. It is the sweep axis of every drive shard (`vsup_logic` 2.97/3.30/3.63 V nominal, 3.30 V stretch) and the range the `input_*` rows are declared over; no spec sentence bounds the DUT against the rail's own value, and unlike `drive_rail` no `op` measurement asserts it. |
| Reference load 1 nF | §3 | — | Not a graded row: the testbench condition every drive shard runs under. |
| Signoff DRC + LVS clean | §3 | — | Items 3 and 4, not item 5. |
| UVLO falling trip 3.3–3.9 V, rising trip 3.6–4.2 V | DR 0001 Decision 4 | `uvlo` | `…-uvlo-trip.json` (`falling_trip_v`, `rising_trip_v`) |
| UVLO guaranteed-off below 3.3 V, guaranteed-on above 4.2 V | DR 0001 Decision 4 | `uvlo` | The same trip bounds: their 3.3 V and 4.2 V edges are the two windows' edges. |
| UVLO hysteresis, typ 300 mV | DR 0001 Decision 4 | `uvlo` | `…-uvlo-trip.json` (`hysteresis_v`), reported ungraded: a typical value with no ratified worst-case range. |
| UVLO response < 500 ns | DR 0001 Decision 5 | `uvlo` | `…-uvlo-response.json` (`response_s`, standalone `uvlo` with a 100 kΩ pull-up and 6 fF load). |
| Full-block `OUT` actively held low by a low-impedance pull-down dominant over the normal output stage throughout UVLO lockout, independent of `IN` | DR 0001 Decision 5 | `uvlo_full_block_lockout` | **Gap**. The seven drive requests sample `uvlo_lockout_at_in_high` and `uvlo_vout_at_in_high_v` without limits or row tags. The cold-lockout replay below also provides evidence, but graded full-block coverage across the PVT corners is missing. |
| `VIH` ≥ 0.7 × `VDD_LOGIC`, `VIL` ≤ 0.3 × `VDD_LOGIC`, over 2.97–3.63 V | DR 0001 Decision 2 | `input_levels` | `sim/input-transfer-characteristic/klt/envelopes/20261221-363345bd-klt-sim-input-levels.json`: 45 corners, the four `IN_DRV` readings (`indrv_hi_up` / `indrv_hi_dn` ≥ 0.9, `indrv_lo_up` / `indrv_lo_dn` ≤ 0.1 of `VDD_DRV`), **met** 45 of 45. The request carries no `spec_row` tag, so the grader credits the row on the manifest's assertion (`row_sources: asserted`). |
| Input hysteresis, typical band ≥ 10 % of `VDD_LOGIC` (≈ 330 mV) | DR 0001 Decision 2 | `input_hysteresis` | `sim/input-transfer-characteristic/klt/envelopes/20261222-abc6b26f-klt-sim-input-hysteresis-typical.json`: one corner, `tt` / 27 C / 3.30 / 5.00 V, `ramp1ms_indrv_width_v` and `ramp1ms_out_width_v` ≥ 0.33 V (tagged). **FAIL**: −0.011 mV / +0.013 mV, so the row is listed under `failed_rows`. The typical-only scope is decision record 0001's own; see "Input rows bound". |
| Undriven `IN` reads low with `VDD_LOGIC` present, `OUT` off | DR 0001 Decision 2 | `input_pull_down` | **Gap**: no committed evidence. No bench drives `IN` open, and `design/netlist/level_shifter.spice` ties `in` to three MOS gates and nothing else, so there is no pull-down device to measure. |
| Non-inverting, `IN` high → `OUT` on; no `EN` pin | DR 0001 Decision 3 | — | Not a separate row. `propagation_delay`'s `tpdlh_s` / `tpdhl_s` time `IN` rising to `OUT` rising and `IN` falling to `OUT` falling, so an inverting block cannot pass it; the absent `EN` pin is a port-list fact (item 1), not an electrical bound. |
| Absolute voltage between each thin-oxide gate and any other terminal of its FET ≤ 3.63 V at all rails. Exception 1 only: transient `inb` (gate of `XMNPDB`) ≤ 3.670 V at `vlogic3p63v` | §2.3, §5 | `thin_oxide_gate_ceiling` | **Gap**: harness record only, `sim/level-shifter-oxide-safety/records/20260818-071216-5260603.md`. The schematic facet has no `klt sim` request; the post-layout sibling's two requests grade the bare 3.63 V ceiling (`vgate_thinox_max`) on the extracted netlist with no `spec_row` tag, so the 15 `vlogic3p63v` corners report as failures rather than against decision record 0015's bound. |
| Absolute voltage between every thick-oxide gate and any other terminal of its FET ≤ 6.0 V at all rails, including 6 V stretch. Exceptions only at 6 V stretch: transient taper nodes `n1…n5` ≤ 6.175 V (Exception 2) and `IN_DRV` ≤ 6.010 V (Exception 3). | §2.3, §5 | `thick_oxide_gate_ceiling` | **Gap**: schematic harness records graded against 6.6 V (`indrv_max_v`, `n1…n5_max_v`): `sim/gate-driver-core-drive/records/20260817-202640-d7bda87.md` (taper nodes) and `sim/gate-driver-core-drive/records/20260818-060517-673fcf0.md` (`IN_DRV`). The item-5 drive requests do not measure these nodes. Post-layout envelopes, e.g. `sim/gate-driver-core-drive-with-uvlo-postlayout/klt/envelopes/20261123-23c67d0d-klt-sim-stretch-rc.json`, grade node maxima against 6.6 V without row tags, leaving the schematic gap open. |

The three oxide exceptions are also declared under item 6
(`exception1_inb`, `exception2_taper`, `exception3_indrv`), which grades their
Monte Carlo half against the same limits. The corner half is what the two oxide
gap rows hold: on the corner matrix those bounds are compared by hand in the
decision records, because every bench and fleet request that measures the nodes
grades them against the bare 3.63 V ceiling or the 6.6 V sanity band.

Each gap is one work item. The oxide rows can be expressed from the two
existing benches, with the exception bound encoded per corner set as #376 did
for DR-0016 and DR-0020. The full-block lockout row needs graded evidence
that the clamp dominates the output stage throughout lockout. Of the three
input rows, `input_levels` and `input_hysteresis` are bound (below);
`input_pull_down` stays a gap until the design carries a pull-down to
measure — #1209's study measured a candidate beside the block
(decision record 0032), not the committed netlist.

#### Input rows bound (issue #1260, 2026-12-22)

Two envelopes under `sim/input-transfer-characteristic/klt/envelopes/`
replace the `input_levels` and `input_hysteresis` gaps. Both run the complete
block into the 1 nF reference load with `IN` driven by an external source;
the bench, its records and its requests are in
[`sim/input-transfer-characteristic/`](../../sim/input-transfer-characteristic/klt/README.md)
(#1210). No existing record or envelope was edited; the graded hysteresis
envelope is new evidence beside the fifteen-point characterisation.

- **`input_levels` is `met`**: 45 of 45 corners, `IN_DRV` reading high at
  0.7 × `VDD_LOGIC` and low at 0.3 × it from both approaches, on every logic
  rail from 2.97 to 3.63 V. The levels request predates the row and its
  measurements carry no `spec_row` tag, so the report credits the row as
  `asserted` under `detail.row_sources`, where the six item-5 rows before it
  are `derived`. Re-running a 45-corner fleet request to add the tag would
  re-mint committed evidence for the tag's sake; the binding is left
  asserted and disclosed.
- **`input_hysteresis` fails, and the report says so as a row**: the
  manifest citation is `unmet` / `check_failed`, `failed_rows` is
  `["input_hysteresis"]`, and the envelope is named under
  `failed_citations`. At `tt` / 27 C / 3.30 / 5.00 V the quasi-static width
  (1 ms per edge) is −0.011 mV at `IN_DRV` and +0.013 mV at `OUT` against the
  0.33 V minimum; the receiver is a plain inverter with no Schmitt stage, so
  its static band is nil. The bound is not relaxed and the 1 ms method is
  the characterisation's.
- **Typical-only scope.** Decision record 0001 Decision 2 states the band as
  a typical value only, but `klt sim` limits apply to every corner of a
  request. The fifteen-point characterisation grades 330 mV at all fifteen
  process × temperature points to show the zero band is not a corner
  artefact; bound as it is, it would fail a receiver that meets the band at
  typical and not at some other corner, a bound no ratified text states. The
  row therefore cites a one-corner request, `request-hysteresis-typical.json`,
  emitted by the same generator with the characterisation's steps, rows and
  limit and held at the typical point alone. It is a single corner, so it ran
  on the local engine; all 42 of its readings equal the characterisation
  envelope's own `tt` / 27 C row at the envelope's precision
  ([record](../../sim/input-transfer-characteristic/records/20261222-004646-abc6b26f.md)).
- **Scope of the shortfall.** [Proposed decision record
  0035](../../spec/decision-records/0035-input-hysteresis-receiver-scope.md)
  scopes the receiver change the row needs — the 330 mV typical target
  against the guaranteed levels, the thin-oxide gate ceilings, the
  UVLO-independent `IN_DRV` path and delay, and the benches, layout and
  post-layout evidence an adopted change re-runs — and adopts no circuit
  change.

Rendered with the CI-pinned grader (`33df0b12`) against this manifest, item 5
keeps `status` `unmet` and `reason` `check_failed`; no other item's `status`
or `reason` changed, and the tier stays `null` at 9 of 11.

#### Cold-lockout three-point replay (issue #807, 2026-12-13)

To verify whether both cold low-line item-5 timing failures reproduce against
the current schematic netlists and paired standalone UVLO thresholds,
[`sim/gate-driver-core-drive-with-uvlo/klt/cold_lockout_regression.py`](../../sim/gate-driver-core-drive-with-uvlo/klt/cold_lockout_regression.py)
slices the requests emitted by both benches' current generators
(`sim/gate-driver-core-drive-with-uvlo/klt/gen_requests.py` and
`sim/uvlo-trip-verification/klt/gen_requests.py`) down to the two locked
low-line points (`sf` and `ss` at −40 °C, 2.97 V / 4.50 V), the nearby passing
control (`sf` at −40 °C, 3.30 V / 5.00 V), and the paired standalone UVLO trip
points (`sf` and `ss` at −40 °C), pointing directly at the committed
`body.spice` and `body-trip.spice` netlists. DR-0020 remains scoped exclusively
to `ipeak_source_a` (`>= 0.45 A`) on `ss` low-line; all four timing checks stay
at the §3 `< 50 ns` rail-normalised 10/50/90 % definitions, and draft DR-0022
is not applied.

Run this Bash block from the repository root. Each invocation writes its
requests, simulator output and envelopes to a fresh directory under
`sim/.work`. Along with exit `0`, the recipe accepts exit `4` for the
expected drive timing errors and exit `3` for the expected out-of-range UVLO
trips. Each simulation must produce a nonempty envelope before reporting.

```bash
(
  set -e
  mkdir -p sim/.work
  run_dir=$(mktemp -d sim/.work/cold-lockout.XXXXXXXX)
  python3 sim/gate-driver-core-drive-with-uvlo/klt/gen_requests.py
  python3 sim/uvlo-trip-verification/klt/gen_requests.py
  python3 sim/gate-driver-core-drive-with-uvlo/klt/cold_lockout_regression.py generate "$run_dir"

  run_envelope() {
    local request=$1 expected_status=$2 status=0
    local envelope="$run_dir/$request.json"
    shift 2
    klt sim "$run_dir/request-$request.json" --backend batch --wait-for-capacity 600 \
      -o "$run_dir/run-$request" --format json --report-out "$envelope" "$@" || status=$?
    if [[ "$status" != 0 && "$status" != "$expected_status" ]]; then
      printf '%s\n' "klt sim for $request exited $status (expected 0 or $expected_status)" >&2
      return "$status"
    fi
    if [[ ! -s "$envelope" ]]; then
      printf '%s\n' "klt sim for $request did not write an envelope at $envelope" >&2
      return 1
    fi
  }

  run_envelope drive-sf-cold 4 --hosts 2
  run_envelope drive-ss-cold-low 4
  run_envelope uvlo-trip-cold 3 --hosts 2

  python3 sim/gate-driver-core-drive-with-uvlo/klt/cold_lockout_regression.py report \
    --drive-sf "$run_dir/drive-sf-cold.json" \
    --drive-ss "$run_dir/drive-ss-cold-low.json" \
    --uvlo-trip "$run_dir/uvlo-trip-cold.json" \
    --baseline-drive-main sim/gate-driver-core-drive-with-uvlo/klt/envelopes/20261028-d7a2b69-klt-sim-nominal-main.json \
    --baseline-drive-ss sim/gate-driver-core-drive-with-uvlo/klt/envelopes/20261028-d7a2b69-klt-sim-nominal-ss-cold-low.json \
    --baseline-uvlo-trip sim/uvlo-trip-verification/klt/envelopes/20261028-d7a2b69-klt-sim-uvlo-trip.json
)
```

**Input revisions, closure hashes, and tool/model provenance:**

- **Netlist closure (identical on `origin/main` at `c35b090286f9` and in all
  2026-10-28 cited envelopes; verified intact by `klt sim --check`):**
  - Schematic drive (`netlist_identity`
    `sha256:d420a642f1eb0f5ab77bd68db38ae792fdab68b1bf55601d95beafab57f743ff`):
    `sim/gate-driver-core-drive-with-uvlo/klt/body.spice`
    (`748db69ba6837218d4bcf066a1b39b81a5c48c58fd14525aa6aff6fb29f35ccb`),
    `sim/gate-driver-core-drive-with-uvlo/klt/design.ngspice`
    (`7e222f050318388f37543a64fbd0be55cc15e4b93f57501a09f7c159c4c9e561`),
    `design/netlist/gate_driver_core.spice`
    (`1d44250367d95eaa935645036a80f682c2e31770f908b90b46b9cc7c26dcb83c`).
  - Standalone UVLO trip (`netlist_identity`
    `sha256:46138aed8815fce9308577d2608f06858e0f277bd0a8b1c684f4b16fa68d96fa`):
    `sim/uvlo-trip-verification/klt/body-trip.spice`
    (`fbdaefe3e5988bdd42584d7b5f34a33f15d1b267dc25b76fecf9f067c26a17f5`),
    `sim/uvlo-trip-verification/klt/design.ngspice`
    (`7e222f050318388f37543a64fbd0be55cc15e4b93f57501a09f7c159c4c9e561`),
    `design/netlist/uvlo.spice`
    (`dcb299ea7da685ccc42c7fbb3ebbdcd3858626d676bf944ca815689fbb352d41`).
  - The 2026-10-28 UVLO trip envelope shares the `d7a2b69` filename prefix with
    the drive envelopes even though its bench first landed at `d72424f0`
    (#377); the closure hashes and `netlist_identity` digests confirm the
    simulated inputs are byte-identical on current `main`.
- **Replay envelopes (append-only, `aws-batch-fleet`):**
  [`20261213-c35b0902-klt-sim-cold-lockout-sf.json`](../../sim/gate-driver-core-drive-with-uvlo/klt/envelopes/20261213-c35b0902-klt-sim-cold-lockout-sf.json)
  (jobs `klt-sim-6126cc526d1a`, `klt-sim-6c7f7c133006`),
  [`20261213-c35b0902-klt-sim-cold-lockout-ss.json`](../../sim/gate-driver-core-drive-with-uvlo/klt/envelopes/20261213-c35b0902-klt-sim-cold-lockout-ss.json)
  (job `klt-sim-32b8e1612aaf`), and
  [`20261213-c35b0902-klt-sim-uvlo-trip-cold-lockout.json`](../../sim/uvlo-trip-verification/klt/envelopes/20261213-c35b0902-klt-sim-uvlo-trip-cold-lockout.json)
  (jobs `klt-sim-fb289176737a`, `klt-sim-99919fba019e`).
- **Provenance vs 2026-10-28 envelopes:** client `klt`
  `0.10.3.dev41+g66af5b831e53` (was `0.8.1.dev604+g4f345a577997`); fleet runner
  `klt 0.10.0` (`runner_compatibility: "match"`, worker-verified closure; was
  `0.8.0` on batch and local execution for `nominal-ss-cold-low.json`);
  simulator `ngspice-47` on client and worker (was `ngspice-46`); PDK
  `gf180mcuD` `open_pdks f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7` on both
  client and worker (`pdk_stamp_comparison: "match"`; was `open_pdks
  c6d73a35f524070e85faff4a6a9eef49553ebc2b` on 2026-10-28 batch workers and
  `f6eeac7d…` on the local `ss` run). The December client and all five batch
  workers recorded the same `sm141064.ngspice` digest
  (`sha256:f6f4a96e18fc5ad11270ad3451aaecc7ac37fc81eb61e15b0d7d94c7bc594a24`,
  worker `models_lib_comparison.status: "match"`). The October
  `nominal-main` and `uvlo-trip` envelopes report that digest at client scope,
  and the October `ss` envelope reports it at local scope. The October
  batch-worker model-deck digests are unavailable in those envelopes. Every
  measured value reproduces the 2026-10-28 envelopes to all ten printed digits
  (`0.0000 mV` / `0.0000 mA` / `0.0000 ns` delta).

**Result table (−40 °C; standalone UVLO trip paired with in-core 200 ns IN-high probes):**

| Process | Logic / drive (V) | Falling / rising trip (V) | Lockout / OUT at 200 ns (V) | Peak source / sink (A) | Timing checks (rail-normalised 10/50/90 %) | Diagnosis |
| --- | --- | --- | --- | --- | --- | --- |
| `sf` | 2.97 / 4.50 | 4.526 / 4.876 (fail) | 4.500 / 0.334 (`asserted`) | 0.6945 (pass) / 0.9147 (pass) | `trise_s`, `tfall_s`, `tpdlh_s`, `tpdhl_s`: all absent (`error`) | `physical_lockout` |
| `ss` | 2.97 / 4.50 | 4.737 / 5.115 (fail) | 4.500 / 0.240 (`asserted`) | 0.4994 (pass, DR-0020 `>= 0.45`) / 0.5951 (pass) | `trise_s`, `tfall_s`, `tpdlh_s`, `tpdhl_s`: all absent (`error`) | `physical_lockout` |
| `sf` | 3.30 / 5.00 | 4.526 / 4.876 (fail) | 1.75e-7 / 5.000 (`released`) | 1.3441 (pass) / 0.9134 (pass) | `trise` 3.787 ns, `tfall` 4.779 ns, `tpdlh` 3.453 ns, `tpdhl` 3.971 ns (all `pass`) | `released_switching` |

**Lockout vs discrepancy explanation:** Both low-line failures are confirmed
**physical UVLO lockouts**, not an input or measurement mismatch. At −40 °C,
the 4.50 V drive rail sits below **both** standalone thresholds for both
corners (`sf`: −26.1 mV below falling `4.526 V`, −376.0 mV below rising
`4.876 V`; `ss`: −237.0 mV below falling `4.737 V`, −614.8 mV below rising
`5.115 V`). The in-core probe confirms `v(x3.lockout) ≈ 4.500 V` (asserted)
during `IN`-high and `OUT` clamped at `0.334 V` (`7.4 %` of rail) and `0.240 V`
(`5.3 %` of rail) — below the 10 % (`0.45 V`) threshold, so none of the
10/50/90 % crossings can occur. At the `sf` 3.30/5.00 V control on the same
process, temperature, netlist closure and rail-normalised `.meas` cards,
`VDD_DRV = 5.00 V` clears the standalone rising trip by `+124.0 mV`,
`v(x3.lockout)` drops to `1.75e-7 V` (`released`), `OUT` reaches `5.000 V`, and
all four timing checks pass cleanly (`3.45–4.78 ns < 50 ns`).

**Signoff reader verification:** `verification/signoff/manifest.json` and
`verification/signoff/tier-report.json` remain unchanged (`9/11 met`, `tier:
null`, item 5 `unmet / check_failed`). Running
`python3 verification/signoff/check_tier_report.py` with CI's pinned `klt`
(`0.9.3.dev1281+g33df0b128c61`, commit `33df0b128c610f5093c5e10153ce9fc8251b74a2`)
passes (`25 pinned citation(s) checked`, `klt signoff exit 3`, exact match).
Grading the three replay envelopes directly with the same pinned `klt signoff`
reader renders all three `unmet / check_failed` (`sim__corner__errored_count =
1` on both drive envelopes and `fail` on the two-corner UVLO trip envelope):
absent crossings stay explicit timing errors, DR-0020 applies only to
`ipeak_source_a` at `ss` low-line, and draft DR-0022 confers no grading credit.

### Item 7: `klt pex` post-layout report (issues #369, #557)

`manifest.json` cites
`pex-report-gate_driver_core-6f68d08edaa4-klt0.10.1.dev157-g08a0865f98be.json`
(append-only; named for the GDS content hash prefix,
`layout/gate_driver_core.gds` sha256 `6f68d08edaa4…`, the same GDS items 3 and
4 cite, and the klt build that produced it). The December report on the #362
GDS (`pex-report-gate_driver_core-15fa5b645815-klt0.10.1.dev157-g08a0865f98be.json`),
the #1204 report on its GDS
(`pex-report-gate_driver_core-03ec0da6f175-klt0.10.1.dev157-g08a0865f98be.json`),
the original #369 report
(`pex-report-gate_driver_core-15fa5b645815.json`, SHA-256
`38daf8ce0e6588c68ac43ca6b260738df503e7e18295f421a1abef308467fb16`, klt
`0.8.1.dev758`) and the December submit-error diagnostic report
(`pex-report-gate_driver_core-15fa5b645815-klt0.9.2.dev111-g978f7464fae1-submit-error.json`)
remain in place unchanged as append-only history.

The cited report is the stdout of one `klt pex` campaign (`klt
`0.10.1.dev157+g08a0865f98be`, commit `08a0865f98bee61a4f7b6f7d022f07c8ddbc8e71`,
KLayout module `0.30.14` (`klayout_version_mismatch: true`: that klt build was
tested against 0.30.13), deck `gf180mcu`
`sha256:da31bdc5b81d37fc28c71a444f34439cf1db8439c2e8f8f4605758cb09ea8dcb`,
`gf180mcuD` `open_pdks f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`; graded by
CI's pinned `33df0b12` build, `klt 0.9.3.dev1281+g33df0b128c61`) over the 60
corners of the #367 request set, both schematic and extracted legs on the batch
fleet. Its first pass lost 15 of the 30 shards on the fleet side (`lost_shard`:
the spot workers' own IMDS credential resolution failed while uploading their
outputs); `--resume` re-dispatched those and harvested the finished ones, and
the resumed run's stdout is the cited report:

```bash
python3 sim/gate-driver-core-drive-with-uvlo/klt/pex/gen_pex_requests.py
cd sim/gate-driver-core-drive-with-uvlo/klt/pex
klt pex ../../../../layout/gate_driver_core.gds request-nominal.json request-stretch.json \
  --deck gf180mcu --top gate_driver_core --pdk gf180mcuD --flatten-schematic \
  --pins GND_DRV,GND_LOGIC,IN,OUT,VDD_DRV,VDD_LOGIC --tie-declared-pins \
  --backend batch --wait-for-capacity 600 --format json
klt pex … --resume   # same command, after the first pass's lost_shard rows
```

On `klt >= 0.10.1` (`klayout-tools#5255`), `--pins` defines the extracted
`.SUBCKT gate_driver_core` port order, so `--pins` must match `dut.spice`'s
alphabetical port list (`GND_DRV,GND_LOGIC,IN,OUT,VDD_DRV,VDD_LOGIC`); passing
the earlier non-alphabetical pin order triggers `pin_order_mismatch`. The report
is the evidence of record; `klt pex` also writes the 1 MB extracted netlist
(`-o`, default beside the GDS), which is regenerable and not committed.

- **`body_bias.status` is `"biased"`** (`unbiased_device_count: 0`,
  `unbiased_nets: []`, `unbiased_pmos_body_nets: []`), so the post-layout
  numbers were measured on a properly biased netlist, not one with floating
  wells.
- **`model_mismatch.counts.reference`** (fixed by
  [klayout-tools#4630](https://github.com/2AMLogic/klayout-tools/issues/4630) /
  [PR #4631](https://github.com/2AMLogic/klayout-tools/pull/4631); the original
  0.8.1 report returned `{}`): `nfet_03v3` 3, `nfet_06v0` 17, `pfet_03v3` 1,
  `pfet_06v0` 14, `cap_mim_2f0_m4m5_noshield` 4, `level_shifter` 1,
  `output_stage` 1, `uvlo` 1. Extracted counts: `nfet_03v3` 3, `nfet_06v0`
  1102, `pfet_03v3` 1, `pfet_06v0` 663, `cap_mim_2f0_m4m5_noshield` 4,
  `ppolyf_u` 542 (2,315 devices, 566 nets; 271 / 2,044 / 295 on the #362 and
  #1204 GDSs, whose resistor units were half as wide).

Result: item 7 still renders `unmet / check_failed`. **409 of 420 delta rows
pass; 3 fail and 8 error**. Both December's `0.10.1` batch report and the
#1204 report recorded 403 pass / 5 fail / 12 error. Six formerly non-passing
rows at `nominal ss`, 2.97 / 4.5 V, 27 °C (two current failures and four timing
errors), now pass, along with its OUT row. The original `0.8.1` report recorded
408 pass / 4 fail / 8 error and already passed all seven rows at that corner.
The schematic leg is identical to the #1204 report on all 412 valued rows; the
extracted leg, measured on the #1205 extraction, differs from it by at most
1.54 % on any row outside that corner. No bound is relaxed.

| Row | Corner | Schematic | Extracted | Delta |
|---|---|---|---|---|
| `ipeak_source_a` (>= 0.5 A) | nominal ss, 2.97/4.5 V, -40 C | 0.4994 A (fail) | 0.4654 A (fail) | -6.81 % |
| `ipeak_sink_a` (stretch, >= 1 A) | ss, 3.3/6.0 V, 125 C | 0.8776 A (fail) | 0.8685 A (fail) | -1.04 % |
| `ipeak_sink_a` (stretch, >= 1 A) | sf, 3.3/6.0 V, 125 C | 0.9221 A (fail) | 0.9197 A (fail) | -0.26 % |
| `trise_s`, `tfall_s`, `tpdlh_s`, `tpdhl_s` (nominal) | ss and sf, 2.97/4.5 V, -40 C | error | error | no value |

At the target corner (`stretch ss`, 3.3 V / 6.0 V, 27 °C), **`ipeak_sink_a`
passes**: the schematic delivers `1.0169711248 A` (`+16.971 mA` to 1 A) and the
PEX extraction of the #1205 GDS delivers **`1.0067055640 A`** (`+6.706 mA`
margin, delta `−10.266 mA` / `−1.009 %`; #1204: `1.0083682050 A`; December:
`1.0083994603 A`), up **+7.123 mA** from the original 0.8.1 PEX report
(`0.99958235583 A`, fail by `−0.418 mA`, delta `−17.389 mA` / `−1.71 %`).
At `nominal ss`, 2.97 V / 4.5 V, 27 °C, the #1204 and December reports read the
output at 200 ns as `0.2789 V` on the extracted leg against `4.5000 V` on the
schematic; on the #1205 GDS this corner reads `4.5000 V` and passes every row.
The #1205 drive-with-UVLO records measure the same corner at 200 ns on two
DUTs:

- [Per-net-star RC DUT](../../sim/gate-driver-core-drive-with-uvlo-postlayout/records/20261222-045356-0af433d9.md): `uvlo_lockout_at_in_high` is 4.49756 V and OUT is 0.276737 V; the clamp is asserted.
- [No-RC DUT](../../sim/gate-driver-core-drive-with-uvlo-postlayout/records/20261222-045355-0af433d9.md): `uvlo_lockout_at_in_high` is 46.49 mV and OUT is 4.5000 V; the clamp is released.

The coupled item-7 extraction measures OUT at 4.5000 V at the same instant.
The item-7 request samples only OUT, so the clamp state on that extraction
remains unmeasured. The different extraction models give different measured
OUT states at this corner.

#### UVLO clamp probe at 27 °C (issue #1184)

The values below are from the December batch report at slow/slow. Voltages
are sampled 200 ns into the transient, while IN is high. Timing values are in
ns. “Absent” means ngspice reported an out-of-interval crossing. The drive
voltage in the first column is the supply setting.

| Logic / drive (V) | DUT | Lockout (V) | OUT (V) | VDD_DRV (V) | Peak source / sink (A) | Rise | Fall | tPDLH | tPDHL |
|---|---|---|---:|---|---:|---:|---:|---:|---:|
| 2.97 / 4.50 | Schematic | Unmeasured | 4.5000 | Unmeasured | 0.6963 / 0.6622 | 6.755 | 6.182 | 5.763 | 5.434 |
| 2.97 / 4.50 | Extracted | Unmeasured | 0.2789 | Unmeasured | 0.4138 / 0.4772 | Absent | Absent | Absent | Absent |
| 3.30 / 5.00 | Schematic | Unmeasured | 5.0000 | Unmeasured | 0.8530 / 0.7751 | 6.180 | 5.826 | 5.277 | 5.072 |
| 3.30 / 5.00 | Extracted | Unmeasured | 5.0000 | Unmeasured | 0.8469 / 0.7714 | 6.192 | 5.875 | 16.850 | 12.946 |

The schematic probe reads `v(xdut.x3.lockout)`, the gate of XMPD between OUT
and GND_DRV. The extracted probe reads `v(xdut.x3_lockout)`, the hub feeding
all 800 clamp NFET gates through their star resistors. For example,
`Rx3_lockout_t404` connects that hub to the gate of `X$303`. At the passing
control point, check for low lockout and OUT near the sampled drive rail on
both legs before interpreting low-line lockout.

Regenerate the four one-corner requests from the repository root using the
report's `klt` commit `08a0865f98bee61a4f7b6f7d022f07c8ddbc8e71`,
KLayout `0.30.13` and the gf180mcuD installation recorded above. Commit
`564562f7` contains the December report's GDS (`sha256:15fa5b64…`).
Extract that revision into the replay directory so the probes use the same
layout as the measurements in the table.

```bash
run_dir=sim/.work/lockout-replay
layout_rev=564562f783ef3dde20f2b4e2477e6c835247e72f
mkdir -p "$run_dir/extracted" &&
  git show "$layout_rev:layout/gate_driver_core.gds" > "$run_dir/gate_driver_core.gds" &&
  klt extract "$run_dir/gate_driver_core.gds" --deck gf180mcu --top gate_driver_core \
    --pdk gf180mcuD --pins GND_DRV,GND_LOGIC,IN,OUT,VDD_DRV,VDD_LOGIC \
    --tie-declared-pins --parasitics -o "$run_dir/extracted/dut.spice" \
    --format json > "$run_dir/extraction.json" &&
  python3 sim/gate-driver-core-drive-with-uvlo/klt/pex/gen_lockout_replay.py "$run_dir"
```

The generator checks the extracted file against the report's SHA-256
(`ef036a6646e657c6e1bfc379e1a65bea21e111a6a7f224d79162c8eef9476be8`).
The match covers the three-terminal `ppolyf_u` models, body ties and
`Rvsubs_dctie`. The schematic uses the recorded wrapper (`1f9dff9d…`) and
included DUT (`1d44250367d95eaa935645036a80f682c2e31770f908b90b46b9cc7c26dcb83c`).
The report's schematic flatten step inlined zero instances. Both legs read
byte-identical copies of the recorded stimulus body (`597d2996…`) and use
the nominal request's model sections, transient options and seven measurements.

On a batch submit host, run the four diagnostics after generation succeeds.

```bash
for id in schematic-low extracted-low schematic-control extracted-control; do
  klt sim "$run_dir/request-$id.json" --backend batch --wait-for-capacity 600 \
    --outdir "$run_dir/run-$id" --format json --report-out "$run_dir/envelope-$id.json"
done
```

All four requests passed `klt sim --backend batch --dry-run` with one corner
apiece. Compare each envelope's sampled lockout, OUT and VDD_DRV, both peak
currents and all four crossing results against the table. A missing crossing
requires a measurement diagnostic from a completed transient. An upload or
worker failure leaves the measurement unknown.

The pinned tools go in a throwaway environment, never the host `klt`:

```bash
uv venv .venv --python 3.13 &&
  uv pip install --python .venv/bin/python "klayout==0.30.13" \
    "klayout-tools @ git+https://github.com/2AMLogic/klayout-tools@08a0865f98bee61a4f7b6f7d022f07c8ddbc8e71"
PATH="$PWD/.venv/bin:$PATH" klt --version   # 0.10.1.dev157+g08a0865f98be
```

**Live replay (2026-12-24).** The low-line extracted batch run and three local
runs were made from host `loom-crew-4` with the tools named above (built from a local clone of the same commit). The
GDS hashed to `15fa5b64…` and the regenerated extraction to `ef036a66…`, so
each probe reads the netlist the December report simulated. Client `klt
0.10.1.dev157+g08a0865f98be`, `ngspice-47`, PDK `gf180mcuD` at `open_pdks
f6eeac7…` and `sm141064.ngspice` `sha256:f6f4a96e…`. The batch job ran on
fleet runner `0.10.0` (`runner_compatibility: "match"`,
`models_lib_comparison: "match"`, closure verified by the worker). The
envelopes are committed unmodified under
`sim/gate-driver-core-drive-with-uvlo/klt/envelopes/` as
`20261224-6a04c623-klt-sim-lockout-replay-<leg>-<point>.json`. The three
`-local` files are single-unit runs of the same requests with
`--backend local` on the host `ngspice`, made after the fleet refused their
launches.

**Batch replay of the other three legs (2026-12-25).** The schematic low-line
leg and both controls ran on the fleet from host `loom-crew-3`, with the same
pinned client, a regenerated extraction that again hashed to `ef036a66…`, and
`--backend batch --wait-for-capacity 600`. Each is committed unmodified as
`20261225-c1ccc4af-klt-sim-lockout-replay-<leg>-<point>.json`. Each reports
fleet runner `0.10.0`, netlist closure verified by the worker, matching model
library and PDK stamp, and `ngspice-47`. All nine measurements in each are
equal to the corresponding `-local` value. The worker's `ngspice` banner and
binary digest differ from the local host's. Each envelope also carries the
`batch_ngspice_init_unverified` warning: the worker does not confirm that
`ngspice` applied the requested precision settings. The `-local` files stay as
evidence.

| Logic / drive (V) | DUT | Run | Lockout (V) | OUT (V) | VDD_DRV (V) | Peak source / sink (A) | Rise | Fall | tPDLH | tPDHL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 2.97 / 4.50 | Schematic | batch `klt-sim-31f4e3301e8f` | 0.0456 | 4.5000 | 4.5000 | 0.6963 / 0.6622 | 6.755 | 6.182 | 5.763 | 5.434 |
| 2.97 / 4.50 | Extracted | batch `klt-sim-5e50fe3b12f8` | 4.3916 | 0.2789 | 4.5000 | 0.4138 / 0.4772 | Absent | Absent | Absent | Absent |
| 3.30 / 5.00 | Schematic | batch `klt-sim-c3732de3185f` | -0.0000014 | 5.0000 | 5.0000 | 0.8530 / 0.7751 | 6.180 | 5.826 | 5.277 | 5.072 |
| 3.30 / 5.00 | Extracted | batch `klt-sim-ce2ed58e9fb2` | -0.0000022 | 5.0000 | 5.0000 | 0.8469 / 0.7714 | 6.192 | 5.875 | 16.850 | 12.946 |

**The December discrepancy reproduces, and the extracted clamp is asserted.**
At low line the extracted OUT is `0.27892731316 V`, the source peak
`0.41382406206 A` and the sink peak `0.47720428583 A`. Each equals the
December report's value digit for digit. Lockout is `4.3915916188 V` at 200 ns
with VDD_DRV at `4.5 V`, so the UVLO clamp, not the output stage, holds OUT
low. The schematic leg at the same point reads lockout `0.0456 V` and OUT
`4.4999995929 V`; its four crossings and both peaks also equal the December
values digit for digit. All four extracted crossings are absent from a
transient that completed (ngspice exit 0, 43 s); each reports
`out of interval`, "the analysis completed but the target was never reached
inside the analysis window". The same corner logs `dc_homotopy_recovery`: the
operating point was recovered through dynamic gmin stepping.

**The controls confirm the probe.** At the passing control point the
schematic gate reads `-1.3542314993e-06 V` and the extracted hub
`-2.2308897363e-06 V`, with OUT at the drive rail on both legs. Every
crossing, peak and OUT value equals the December control row digit for digit.
The clamp probe therefore reads low when the clamp is released, on the
schematic gate and on the extracted hub alike.

All four legs now have batch evidence. This replay attributes the December
`0.2789 V` on that extraction; it does not grade the current layout, whose
item-7 leg reads 4.5000 V here.

#### Sink-current attribution (issue #557, 2026-12-04)

**Extracted SPICE and bias-resistor cards.** The extracted netlist simulated by
the `klt 0.10.1.dev157` PEX run hashes to
`ef036a6646e657c6e1bfc379e1a65bea21e111a6a7f224d79162c8eef9476be8` (distinct
from `4eea85a0ddec3caa94a674d19743e8b00c262d5191d4d1f1e59f248d9f817dcc` in the
0.8.1 and 0.9.2 reports). Both PEX decks emit all 271 bias units (`255 × 80 µm`
and `16 × 66 µm`, `r_width=0.42U`) as three-terminal PDK `ppolyf_u` subcircuit
calls whose substrate terminal connects to the `GND_LOGIC` hub through
extracted star resistors. In card order below, `RGND_LOGIC_t0`,
`RGND_LOGIC_t255` and `RGND_LOGIC_t263` have values of 10.224, 10.477 and 10.474 Ω
in the current deck and 2.359, 2.326 and 2.325 Ω in the historical deck.

```spice
X$1774 VDD_DRV__t0 \$21__t0 GND_LOGIC__t0 ppolyf_u r_length=80U r_width=0.42U
X$1786 VDD_DRV__t681 \$31__t0 GND_LOGIC__t255 ppolyf_u r_length=66U
+ r_width=0.42U
X$1794 x3_ndiv__t0 \$38__t0 GND_LOGIC__t263 ppolyf_u r_length=66U r_width=0.42U
```

In the December controls, the independent no-RC DUT (`layout/lvs/gate_driver_core.extracted.spice`)
emitted `R1774 VDD_DRV ANON21 66666.7` and the independent RC DUT
(`layout/lvs/gate_driver_core.extracted-rc.spice`) emitted
`R1774 VDD_DRV__t0 ANON21__t0 66666.7` — two-terminal ideal resistances with
the substrate terminal omitted (transform T9 / note BA4).

**DNWELL body assignment and rail resistance.** Under `klayout-tools#8337`,
`klt 0.10.1` moves the 1,102 `nfet_06v0` body terminals inside the DNWELL
isolation island from `GND_LOGIC` to `GND_DRV`. By default, `klt extract
--parasitics` distributes a net's series resistance across all its terminals,
including bodies. From the historical PEX deck (`4eea85a0…`) to the current
deck (`ef036a66…`), `GND_DRV` grows from 1,099 star legs (mean `8.143 Ω`) to
2,201 (mean `4.066 Ω`). Over the same decks, `GND_LOGIC` shrinks from 1,379
star legs (mean `1.549 Ω`, `R_par = 0.873 mΩ`) to 277 (mean `7.712 Ω`,
`R_par = 4.734 mΩ`). Every other net (`OUT`, `VDD_DRV`, `x2_n1..5`,
`x3_ndiv`, `x3_nref`, `x3_lockout`) keeps identical star resistances. All
295 ground capacitors tie to `.GLOBAL vsubs` shunted to `0` by
`Rvsubs_dctie = 1e+12 Ω`, with 304 vertical-overlap `Ccc_*` coupling
capacitors (`41.9 fF` total).

Two independently gated NFET banks connect `OUT` to `GND_DRV`. For each bank
and rail, the table gives the parallel equivalent of the star resistors alone,
`1 / sum(1/R)`, using the rail-side terminal in either drain/source order.

| NFET bank | Fingers | Historical PEX `GND_DRV` (mΩ) | Current PEX `GND_DRV` (mΩ) | Control (c) `GND_DRV` (mΩ) | Control (c) `OUT` (mΩ) |
|---|---:|---:|---:|---:|---:|
| XMN6 output driver (`x2_n5`) | 220 | 36.640 | 18.224 | 36.640 | 7.407 |
| XMPD UVLO clamp (`x3_lockout`) | 800 | 6.372 | 3.187 | 6.372 | 1.910 |

The output driver's source-leg resistance roughly halved. How much this
contributed to the `+8.817 mA` change in peak sink current remains unresolved.

**Four live one-corner controls.** All four legs were generated by
`sim/gate-driver-core-drive-with-uvlo/klt/gen_attribution_requests.py` and run
on `aws-batch-fleet` at `ss/vsup_drv=6.000_vsup_logic=3.300V/27C` with
identical stimulus, transient options (`reltol=1e-4`), 1 nF load, graded
measurements (`-vecmin(i(vimeas)) >= 1 A`), and no internal lockout probe
(`uvlo_lockout_at_in_high` omitted). All four fleet workers ran `klt 0.9.0`
(`runner_compatibility: "mismatch"`, required features reported `supported`,
`ngspice_init: null`, worker-verified `netlist_closure`). Leg (a) is reused
from PR #679; legs (b)–(d) were committed alongside their batch receipts under
`sim/gate-driver-core-drive-with-uvlo/klt/envelopes/`.

| Leg | DUT | DUT SHA-256 | Fleet job ID | `ipeak_sink_a` (A) | Margin to 1 A (mA) | Envelope |
|---|---|---|---|---:|---:|---|
| a | Schematic (`design/netlist/gate_driver_core.spice`) | `1d44250367d95eaa935645036a80f682c2e31770f908b90b46b9cc7c26dcb83c` | `klt-sim-95fbc5e14c12` | `1.0169711248` | `+16.971` | [`…-a.json`](../../sim/gate-driver-core-drive-with-uvlo/klt/envelopes/20261203-2e158360-klt-sim-drive-attribution-a.json) |
| b | Independent no-RC (`layout/lvs/gate_driver_core.extracted.spice`) | `c2ce7c28019a47db52fc08ea4c7338027db8086593c0eb9b85dcca40ce6fe8f6` | `klt-sim-b84ec60f0b2c` | `1.0208981366` | `+20.898` | [`…-b.json`](../../sim/gate-driver-core-drive-with-uvlo/klt/envelopes/20261204-7b8c37a9-klt-sim-drive-attribution-b.json) |
| c | Independent RC (`layout/lvs/gate_driver_core.extracted-rc.spice`) | `5daadeaee1d3f90d516e89798028a2440ba1bae1e262859b695d540c8a855950` | `klt-sim-af9d051fe64f` | `1.0046440206` | `+4.644` | [`…-c.json`](../../sim/gate-driver-core-drive-with-uvlo/klt/envelopes/20261204-7b8c37a9-klt-sim-drive-attribution-c.json) |
| d | Schematic + PDK `ppolyf_u` bias units (`gate_driver_core-poly.spice`) | `a12c0711e75c44371b6b4cbb8b3504a0cb0a3d856f6e8d2fef933a953729f3f0` | `klt-sim-70bd82537f1d` | `1.0133145279` | `+13.315` | [`…-d.json`](../../sim/gate-driver-core-drive-with-uvlo/klt/envelopes/20261204-7b8c37a9-klt-sim-drive-attribution-d.json) |

Legs (b) and (c) reproduce the November 23 post-layout stretch envelopes
(`1.0208981366 A` and `1.0046440206 A`) to all ten digits (only comment headers
in the extracted DUTs changed between the November and December runs).

**Signed differences and PEX comparison:**

- **b − a = +3.927 mA** (`+3.927012 mA`): combined effect of switching from the
  schematic to the independent no-RC extracted representation (expanded device
  instances, diffusion geometry, body-rail mapping, and two-terminal bias
  resistances).
- **c − b = −16.254 mA** (`−16.254116 mA`): incremental wiring RC effect in the
  independent extraction. Control (c) has 1,099 star legs on `GND_DRV` and
  1,520 on `OUT`, counted across each entire net. The table above gives the
  subsets for the driver and clamp. The power NFET bodies tie directly to the
  `GND_DRV` hub.
- **d − a = −3.657 mA** (`−3.656597 mA`): schematic sensitivity to replacing
  ideal `Rref`, `R1`, `R2` and `Rfb` with the 271 series three-terminal PDK
  `ppolyf_u` units (`0.42 µm` width, substrate tied to `GND_LOGIC`). This is a
  separate sensitivity experiment and is not additive onto `b − a` and `c − b`.
- **New PEX schematic vs (a):** `1.0169711248 A` vs `1.0169711248 A`
  (**0.000 mA** discrepancy).
- **New PEX extracted vs (c):** `1.0083994603 A` vs `1.0046440206 A`
  (**+3.755 mA**, nearly half of the new `+8.399 mA` margin and opposite in
  sign to the 0.8.1 PEX vs (c) discrepancy of `−5.062 mA`).
- **New PEX extracted vs original 0.8.1 PEX extracted:** `1.0083994603 A` vs
  `0.99958235583 A` (**+8.817 mA**).

**Attribution conclusion: inconclusive (no design change warranted).** On the
current `klt 0.10.1.dev157` run, `stretch ss / 27 °C` `ipeak_sink_a` **now
passes** at `1.008399 A` (`+8.399 mA` margin). However, the three RC
extractions span `8.817 mA` (`0.999582 A` in 0.8.1 PEX, `1.004644 A` in
independent RC control c, `1.008399 A` in 0.10.1 PEX) — over 21× the original
`0.418 mA` shortfall and larger than the current `+8.399 mA` margin. Because
(1) the 0.8.1 and 0.10.1 decks change body assignment and rail resistance
together, (2) the current PEX deck and control (c) differ simultaneously in
`ppolyf_u` vs ideal resistors, `GND_DRV` star-leg count, and `vsubs` 1 TΩ
floating-substrate + coupling-cap modeling, and (3) `d − a` (`−3.657 mA`)
measures resistor-model sensitivity only on the schematic, the controls cannot
attribute a single dominant circuit cause for the historical shortfall.
Resolving that attribution would require (i) a `klt pex` leg with
`--parasitic-variant drop-r-body:GND_DRV` (or `drop-r-body:*`,
`klayout-tools#7317`) so body terminals stay on the hub without halving the
power-NFET source-leg resistance, and (ii) a matched RC-extracted pair holding
`GND_DRV` star resistance and `vsubs` fixed while swapping only the 271 bias
resistors between `ppolyf_u` and ideal `R`. No layout routing edit or
bias-network redesign is filed or applied from this evidence.

To regenerate the four December controls, run from the repository root at
`564562f7`, which contains the recorded DUT bytes for legs (b) and (c) (`Rref`
12 × 80 µm, `R1` 16 × 66 µm, `R2` 3 × 80 µm, `Rfb` 240 × 80 µm at 0.42 µm
width, with `.global GND_LOGIC` exposing the substrate net inside UVLO):

```bash
run_dir=sim/.work/drive-attribution
python3 sim/gate-driver-core-drive-with-uvlo/klt/gen_attribution_requests.py "$run_dir"
for leg in a b c d; do
  klt sim "$run_dir/request-$leg.json" --backend batch --wait-for-capacity 600 \
    --outdir "$run_dir/run-$leg" --format json --report-out "$run_dir/envelope-$leg.json"
done
```

How the request set had to differ from item 5 so `klt pex` can run it
(`sim/gate-driver-core-drive-with-uvlo/klt/pex/`): the DUT fragment is wrapped as
`.subckt gate_driver_core` by `dut.spice` and instantiated as `xdut`, because
`klt pex` re-points exactly one `.include` at the extracted netlist (which always
carries that `.SUBCKT`), and the diagnostic `uvlo_lockout_at_in_high` probe of the
internal node `x3.lockout` is omitted (no spec row, no bound, and no equivalent
hierarchical name in the flat extracted netlist). The graded measurements and
the 60 corners are item 5's; the bounds are not. Item 7 grades every corner at
the plain `spec/gate-driver.md` §3 bounds and carries none of the corner-scoped
DR-0016 / DR-0020 exceptions in item 5's shards, so three of the five failed
current rows above are held to a different threshold than item 5 uses at the
same corner. For the thresholds that apply, see the
[`pex/` section of the drive-bench README](../../sim/gate-driver-core-drive-with-uvlo/klt/README.md#pex-issue-369),
which documents the PEX bounds and how they differ from item 5's shards.
`--pdk gf180mcuD` is required: without it the extracted netlist carries bare
`nfet`/`pfet` models that ngspice cannot load, and the 5 V / 6 V devices are not
distinguished from the 3.3 V ones.

### Item 6: Monte Carlo evidence (issue #368)

`spec_rows."6"` declares the four statistical rows the mismatch campaigns back:

| row id | spec row | campaign | status |
|---|---|---|---|
| `exception3_indrv` | `spec/gate-driver.md` §5 Exception 3, `IN_DRV` ≤ 10 mV over 6.0 V | `gate-driver-indrv-mismatch` | covered, limit 6.010 V |
| `exception1_inb` | §5 Exception 1, `inb` ≤ 40 mV over `VDD_LOGIC` 3.63 V | `level-shifter-inb-mismatch` | covered, limit 3.670 V |
| `exception2_taper` | §5 Exception 2, taper nodes ≤ 175 mV over 6.0 V | `output-stage-taper-mismatch` | covered, limit 6.175 V (max of `n1..n5_max_v`) |
| `ronw_nfet_06v0` | `spec/low-side-power-switch.md` §2.1 `Ron·W` | `low-side-power-switch-ronw-mismatch` | covered, per-PVT limit = that point's control + 0.13432 Ω·mm (`max`), target yield 0.98 |

What the item-6 evidence is, and is not:

- **Samples come from the committed `samples-*.csv`; nothing was re-simulated.**
  Each PVT point is its own population (15 measurements per report, named
  `<measurement>@<pvt>`), never pooled. Baseline and the `sw_stat_mismatch = 0`
  rows are excluded; non-converged draws are carried as errored samples (1 of
  3000 `indrv`, 10 of 3000 taper), which `klt yield` warns make the empirical
  yield conditional on the converged draws.
- **Sample size grades `sufficient`** on every measurement at the default
  ±0.01 half-width (zero failures in N = 198–200 gives "at least 98.15% at 95%
  confidence"); no `target_ci_halfwidth` was tuned. "At least ~98%" is the
  honest statement, not "100% yield".
- **No negative control is declared** (`not_declared`, which still grades `met`
  per the tiers doc). The harness's zero-sigma check is a bit-for-bit
  reproducibility control, not the seeded-defect campaign `klt yield` means by
  a negative control, so it is deliberately not presented as one. Producing one
  needs a second, defect-seeded Monte Carlo campaign per row; the harness decks
  are not expressed as `klt sim` requests, so it cannot be submitted to the
  batch fleet as they stand, and it was not hand-launched locally.
- **The `Ron·W` row is graded against the bound ratified in
  [decision record 0021](../../spec/decision-records/0021-ronw-statistical-row-for-item-6.md)**
  (operator ruling 2026-10-29): at each PVT point separately, a draw must stay
  within that point's deterministic control + 5 % of the §2.1 window
  (+0.13432 Ω·mm), target yield ≥ 0.98 at 95 % confidence. The samples document
  is emitted by `python3 verification/signoff/derive_ronw_bound.py --emit-samples
  verification/signoff/yield/ronw-nfet-06v0-mismatch.samples.json` (15
  populations of `ronw_n06_3.6`, N = 200, one `max` limit each); all 15 grade
  `sufficient` and pass. That script computes the per-PVT limit, but it does
  **not** decide which CSV rows are samples: it reads its draws and its control
  through `sim/mc_to_yield.py` (`select_draws` / `select_control`), so all four
  campaigns share the one row-selection rule `sim/test_mc_to_yield.py` pins —
  including the convention that a non-converged draw stays in the population as
  a `null` sample (`klt yield` counts it `errored`) instead of silently
  shrinking it (issue #427).
- The campaigns cover only the supply points each record justifies (a subset of
  the PVT matrix, per the records), and DR-0017 records the PDK's mismatch-model
  coverage limits for the 5 V / 6 V devices; this evidence inherits both.

**Grading context.** `scope: "repo"` paths are resolved by the grader from the
git repository root, so grading a copy of the tree that has no `.git`
directory renders items 1, 2, 9 and 10 `unmet`. CI's checkout has one.

## Claimant-enforced disclosures (read before quoting a `met`)

`klt signoff` grades, it does not adjudicate everything the checklist's prose
asks for. These are the disclosures the checklist texts make the claimant's
responsibility for the two layout legs:

- **Item 3 (DRC, `20261222-030153-814ebc0.drc.json`, klt
  `0.7.1.dev2599+geaf26f00df36`, klayout module 0.30.14, unreleased deck
  `0eb6df1b…`, 34 layers)** — `status: clean`, 0 violations **within the
  deck's own scope** (run on the #1205 GDS with the same deck and klt as the
  #362 report `20261024-090822-de97a29` and the #1204 report
  `20261222-000218-03bf5bb`, which it supersedes; the earlier
  18-layer-deck `clean` report
  `20260826-044706-fdf17d9` and #358's 1513-violation report stay in
  `layout/drc/reports/` as append-only history), quoted from the envelope's
  `coverage` block:
  - `deck_scope` (the DRM chapters the deck transcribes at all): 7.4 Nwell,
    7.5 Comp, 7.7 Poly2, 7.8 Nplus, 7.9 Pplus, 7.12 Contact, 7.13 Metaln, 7.14
    Vian, 7.15 MetalTop, 9.1 Bond Pad, 10.4.2 MIM Option B, 10.7 DRC_BJT Mark
    Layer, plus the ESD, GR, OFFGRID and SB (SAB) groups.
  - `layers_in_stream_without_rules` (drawn here, no rule in the deck):
    `36/10`.
  - `unmodeled_rules`: the `_MV` columns (`DF.6_MV`, `DV.*`, `NW.*_MV`,
    `LPW.*_MV`, `PL.*_MV`, …) are not transcribed, so 3.3 V thresholds apply
    to thick-oxide geometry: **this is not a medium-voltage DRC signoff.**
  - `rules_skipped`: 27 rules the deck carries that have no applicable
    geometry in this layout (`inapplicable`, reason `no_applicable_geometry`).
  - **The PDK's own runset, which this item does not cite, reports real
    violations on the same GDS (issue #1189).** The record on the previous
    GDS, `layout/drc/reports/gate_driver_core/20261221-162417-1dd5bc6.drc-both.json`
    (`layout/drc/run_drc.py --engine both`), had the curated half `clean` and
    the runset half at 1,825 markers in 17 rule ids.
    [`layout/drc/triage_native_runset.md`](../../layout/drc/triage_native_runset.md)
    classed 8 ids as real layout violations, among them both medium-voltage
    ids (`DV.1`: Dualgate did not enclose DNWELL; `DF.18`: the P+ guard ring
    was 1.5 µm from DNWELL where 2.5 µm is required), 1 as an artifact of the
    runset's MiM plate derivation, and 8 as die-level density rules that do
    not apply to a bare block. Only `DV.1` of the real ones is in the curated
    deck's `unmodeled_rules`; the others it neither checks nor lists. Issue
    #1204 has since fixed `DV.1` and `DF.18`, and #1205 the four resistor
    ids and `DBU`: the record on the current GDS,
    `layout/drc/reports/gate_driver_core/20261222-030103-814ebc0.drc-both.json`
    (curated half `clean`), has 415 markers in the other 10 ids with no new
    id. The manifest's item 3 citation and its grade are unchanged, and the
    remaining fix is tracked in #1206. Read a `met` on item 3 as
    "clean under the curated deck" and nothing more.
- **Item 4 (LVS, `20270102-014701-e9d943f.lvs.json`, klt
  `0.10.11.dev116+g72919b52fe22`, unreleased deck `51626a28…`, klayout module
  0.30.14)** —
  `status: match`, 2315/2315 devices, 566/566 nets, 25/25 pins, and:
  - three **warning-only** findings (two `device.geometry_not_compared`
    notes for the capacitor and resistor classes, whose geometry parameters
    KLayout compares as secondary, and one topology note: "device class has no
    counterpart on the other side, but no devices of this class were extracted
    either — not a real topology mismatch") — the same three as the run it
    supersedes, `20261222-030221-814ebc0` (klt `0.9.2.dev1029+g76f47afa48f1`);
  - the reference it is compared against (`sha256:78de3bbc…`, issue #2446)
    carries the schematic's own NMOS body nets: 1,102 on `GND_DRV` and 3 on
    `GND_LOGIC`. The superseded report's reference (`88adadef…`) had
    `GND_LOGIC` on all 1,105. That one matches only under klt builds older
    than 0.10.0, and it still matches with every `GND_DRV` body moved to
    `GND_LOGIC`, so a `match` against it said nothing about which ground a
    body extracts on (`layout/README.md`, "LVS", has the comparisons);
  - `body_verification.status: "verified"` — every MOS body terminal
    extracted on a real net and was part of the compare, not assumed. It
    does not show that each `LVPWELL` patch's own tap is connected: klt
    extracts one NMOS body net per connected DNWELL, all seventeen patches
    share one DNWELL, and an open tap in one patch still reads `match` and
    `verified` (`layout/README.md`, "LVS"; #2474);
  - `power_connectivity.status: "unchecked"`, reason: the reference is
    `plain-element`, whose netlist carries its own power/ground nets in the
    ordinary compare, so the per-standard-cell `power_connectivity` check
    does not apply — a supply-islands claim is item 11's subject (#238),
    not this verdict's.
- Both layout legs pin the same committed GDS:
  `sha256:6f68d08e…` = `layout/gate_driver_core.gds` (regenerated by issue
  #362 and #1204 under klt `0.7.1.dev2599+geaf26f00df36`, and by #1205 under
  klt `0.10.11.dev116+g72919b52fe22` for the resistor fix; against the #1204
  stream the device cells are geometrically identical and the interconnect
  differs only in the resistor column and its escape lanes -- see
  `layout/README.md`, "Regenerating"). Since issue #2446 the item-4 report
  is made under the GDS's own 0.10.11 build. An earlier version of this
  paragraph said `klt lvs` could not reach `match` under that build on any
  layout because it pairs device classes case-sensitively; the cause was the
  reference's NMOS body nets (`layout/README.md`, "Regenerating").
- **Item 11 (power delivery, structural, `20261222-030538-814ebc0.erc.json`,
  klt 0.9.2.dev1029+g76f47afa48f1)** — the one **compound** citation in the
  manifest (a list, because no single artifact proves this item): the `erc`
  envelope plus the item-4 LVS report above as the supply-continuity half.
  The `erc_status: clean` verdict rests on the `ties[]` declaration #256
  added to `layout/erc-supply-spec.json` — all four well/substrate classes
  grade `checked` with none `skipped` and zero `erc.missing_tie` — and the
  citation itself discloses which ties rested on the caller's word about
  the well side: `ties_checked_by_well_assertion` names the
  native-substrate tie (`well_layer: null` + `well_boxes`, the
  klayout-tools#2255 form). Quote that list beside any `met` claim; the
  item-4 disclosures above apply to the LVS half. The declared ties do not
  look at the contact layer, so this check also stays `clean` with a tap's
  contacts missing (`layout/README.md`, "LVS"; #2474).

## Refresh procedure

When evidence moves (design, layout, characterization report), the manifest
must move with it, and CI enforces that:

1. Refresh the evidence itself with this repo's own flows —
   `python3 layout/drc/run_drc.py layout/gate_driver_core.gds`,
   `python3 layout/lvs/run_lvs.py layout/gate_driver_core.gds` (append-only
   report records), etc.
2. Update the cited file paths and pinned `content_hash` in `manifest.json`
   (and item 8's envelope + pin if the characterization report changed). For
   items 1, 2 and 9, re-audit the inventory first (an edit to any listed
   schematic, netlist, `tb.json`, `sim/pdk.json` or the GDS fails
   `check_tier_report.py` until the inventory and its envelope's
   `provenance.input.content_hash` are refreshed). For item 10, re-audit
   `repo-hygiene.inventory.md` (append the re-audit section, refresh the
   raw rows) and re-attest the envelope — stage the tree first, the grader
   grades the git index (klayout-tools #5857), and `git add` the records
   file with the envelope since the index must track it too:

   ```bash
   klt signoff --attest 10 --inventory verification/signoff/repo-hygiene.attest.json \
     --records verification/signoff/repo-hygiene.generic.records \
     -o verification/signoff/repo-hygiene.generic.json
   git add verification/signoff/repo-hygiene.generic.records verification/signoff/repo-hygiene.generic.json
   ```

   Keep `--records` on that command (issue #1446). Without it the re-attest
   is *not* refused ([klayout-tools#11724](https://github.com/2AMLogic/klayout-tools/issues/11724)):
   it writes a classic `generic` envelope over the
   records-format one and leaves the records file orphaned, and both
   `klt signoff` and `check_tier_report.py` still accept the result, so the
   downgrade would surface only as a re-rendered item-10 citation.
   `test_check_tier_report.py::CommittedTree::test_item10_envelope_is_in_records_format`
   fails on it instead. A PR that edits one covered file rewrites exactly
   that file's line in the records file, so two PRs that renew different
   files merge line by line; two that renew the same line, or that both
   append to `repo-hygiene.inventory.md` (itself covered), still conflict —
   that conflict is the gate working.

   Which `ci.yml` edits no longer force this (issue #511): the `ci.yml`
   entry is pinned by the canonical parse of `jobs.signoff` only
   (`sha256-canonical-yaml-v1`, klayout-tools #5862), so a comment,
   whitespace, key-reorder or anchor/alias refactor — and any edit outside
   the signoff job, including the routine add-a-test-step PR — moves no pin
   and needs no re-audit or chain refresh. An edit inside `jobs.signoff` (a
   weakened, removed or changed step; the grader pin itself) is a gate
   change and does force the refresh, as does an edit to any raw-byte
   entry (`README.md`, `LICENSE`, `spec/gate-driver.md`, the reproduction
   documents, the audit inventory itself). The line between the two is the
   YAML parse: a `#` comment between a step's keys or a blank line inside
   the job is not drift, but a `#` line inside a step's `run: |` block is
   script text, so adding one there is a gate change (both cases are in
   `attest_item10_regressions.py`).
3. Regenerate the committed record:

   ```bash
   klt signoff --manifest verification/signoff/manifest.json --format json \
     > verification/signoff/tier-report.json
   ```

4. `python3 verification/signoff/check_tier_report.py` locally (CI reruns it):

   ```bash
   npm run signoff:check
   ```

`klt` install for grading-only (no PDK — this is what the
`signoff` CI job does). The pin is the exact source commit the committed
report was graded with (klayout-tools commit `8dd067e1…`, moved from merge `33df0b12…` by issue #1446 for klayout-tools #5945's per-file records format, which the item-10 attest envelope uses; `33df0b12` was reached from `879d39ba…` by issue #511 for klayout-tools #5862's canonical-YAML attest mode, itself moved from `3a75c3ae…` by issues #367 and #368; see "Grader pin move, 33df0b12 to 8dd067e1"); the PyPI
`0.5.0` wheel predates it (it bundles the 10-item tiers doc and lacks the
`source_doc_content_hash` report field, so its render can never match
`tier-report.json`). pip resolves the runtime
dependencies from the pinned package's own metadata, so there is no list here
to keep in step with a pin move (issue #570):

```bash
pip install "git+https://github.com/2AMLogic/klayout-tools@8dd067e180a92e3ed92d5a3b73642545a50f7c5a"
```

On a shared host with provisioned tool paths (e.g. a fleet worker), run that
install inside a throwaway `uv venv` — or skip the install entirely with
`uvx --from "git+https://github.com/2AMLogic/klayout-tools@8dd067e180a92e3ed92d5a3b73642545a50f7c5a" klt signoff …` — rather than installing into the host's
shared tool paths; the bare `pip install` above is for an ephemeral CI runner
or an already-isolated virtualenv. The attestation regressions run the same
way, with the pinned `klt` first on `PATH`:

```bash
uvx --from "git+https://github.com/2AMLogic/klayout-tools@8dd067e180a92e3ed92d5a3b73642545a50f7c5a" \
  python3 verification/signoff/attest_item10_regressions.py
```

## Grader pin move, 21b0cc1d to 3a75c3ae (issue #288)

Rendered first with the unchanged manifest and compared with the committed
report: no item's `status`, `reason` or `citation` changed. Only report
metadata (`source_doc_content_hash`, `tool.version`, `git_commit`,
`grading_ruleset_id`) and descriptive text (items 6 and 8 `text`, item 11
`notes`) differ. The four added citations were then rendered separately.

## Grader pin move, 3a75c3ae to 879d39ba (issue #368)

The older grader renders a `spec_rows."6"` multi-row item 6 as
`invalid_evidence`, so the pin moved to klayout-tools `879d39ba` (CI's `signoff`
job installs it with `--no-deps`; grading needs no native yield extension, only
producing the reports does). Re-rendered against the unchanged item 1–5 and 7–11
evidence: no item's `status` or `reason` changed; only report metadata
(`source_doc_content_hash`, `build`), the descriptive `text` of items 4, 5, 6, 11
and item 11's `notes` differ. Item 6 moved from `no_evidence` to
`partial_coverage`.

## Grader pin move, 879d39ba to 33df0b12 (issue #511)

Moved for klayout-tools #5862 (PR #6322, merge `33df0b12`): the
`attest: "yaml"` canonical-YAML hygiene mode the item-10 attest inventory
now uses for the `ci.yml` row (see the #511 re-audit in
`repo-hygiene.inventory.md`). The build imports PyYAML at module level and
— via the CLI entry's eager `erc_islands` import — `klayout` too, so CI's
`--no-deps` install adds `pyyaml>=6` and `klayout>=0.30` beside
`jsonschema`. Rendered
before the move with the committed report's own pin (`879d39ba`) against
the then-unchanged manifest: identical statuses, reasons and citations,
confirming the chain was fresh. Rendered after the move, still against the
unchanged manifest: no item's `status` or `reason` changed (9/11 met, tier
`null`, items 5/7 `check_failed`); the only differences are report metadata
(`source_doc_content_hash`, `tool.version`, `git_commit`,
`grading_ruleset_id`), descriptive `text` on items 3–6, 8 and 11, and three
additive citation details — item 6's `yield_campaign` gains
`not_applicable_negative_controls: []`, item 8's citation gains
`attestation: {tool_produced: false}`, item 11's `power_delivery` gains
`substrate_continuity: {checked: true, by_assertion: false}`. The chain
refresh in the same PR then re-attested item 10 under the new pin, so the
committed report carries the new build's citation fields from here on.

## Grader pin move, 33df0b12 to 8dd067e1 (issue #1446)

Moved for klayout-tools' per-file records format (#5945, PR #10938, in
v0.10.14) and its `--migrate-records` (#5947, PR #11628, merge `8dd067e1`,
not in a tagged release; CI pins the grader by commit, so no release was
waited for). The item-10 attest envelope is now a `generic-records`
judgment envelope plus `repo-hygiene.generic.records`, so two PRs that each
renew a different covered file merge line by line instead of colliding on
the one envelope that held all ten hashes. A grader that predates the format
renders `generic-records` as `unmet` / `unrecognized_envelope`, so the pin
had to move before the format was adopted. This is the grader refresh #570,
#854 and #927 were waiting on.

CI's `--no-deps` install list is unchanged. At `8dd067e1` the CLI entry still
eagerly imports exactly `jsonschema`, `pyyaml` and `klayout`: checked by
installing the pinned commit with `--no-deps` plus those three into a
throwaway `uv venv` and running the whole grading path on it (`--migrate-records`,
`--attest --records`, `--manifest` and the klt-gated test classes) with no
other package present.

Sequence, each step rendered and compared:

1. **Before the move**, with the committed report's own pin (`33df0b12`)
   against the unchanged tree at this branch's base: `check_tier_report.py`
   passed (27 citations, exact reproduction), so the chain was fresh.
2. **Migration first, while the classic envelope was still fresh** (the
   migration refuses stale evidence): `klt signoff --migrate-records
   --manifest verification/signoff/manifest.json` under `8dd067e1`, before
   `ci.yml` was touched. Item 10 converted (10 members, 3 judgments), the
   other 26 citations skipped as `not_an_attestation`, none refused, exit 0,
   and `manifest.json` byte-unchanged — the pin already was the attest
   inventory's hash and still is. Each records line was compared with the
   classic envelope: the same ten paths and digest per path, the same
   `attest: "yaml"` / `select: "jobs.signoff"` rule on the `ci.yml` line, and
   the three commands with identical argv, cwd and exit status. The envelope's
   `check_count`/`passed_count` (13/13) and the informational raw-bytes
   digest of `ci.yml` are the only values not carried, because the format
   commits neither. Rendered against the unchanged manifest under the new
   build: every item's `status` and `reason` identical to the committed
   report, item 10 `met` with all ten members `verified` in its citation.
3. **The `ci.yml` pin edit, before the re-attest:** item 10 rendered `unmet`
   / `stale_evidence`. The gate held on an unrenewed change inside
   `jobs.signoff`, on the records pair, on this tree.
4. **Re-attested with `--records`** under the pinned build over the staged
   tree (13/13, the three audit commands re-run). Exactly two records lines
   moved — `ci.yml`'s canonical hash (`ced34a1e…` to `64542316…`, the pin
   edit) and `repo-hygiene.inventory.md` (`5989c156…` to `4f2e0372…`, the
   #1446 re-audit section); the other eight equal the classic pins byte for
   byte, which is the format's point. The envelope's producer is now
   `0.10.15.dev419+g8dd067e180a9`; the manifest entry is unchanged.
5. **Re-rendered `tier-report.json`:** 9/11 met, tier `null`, items 5 and 7
   `check_failed`; no item's `status`, `reason`, `detail.row_sources` or
   `declared_gaps` changed, and item 5's `failed_rows` and `failed_citations`
   are the same. The differences are report metadata (`build.*`,
   `grading_ruleset_id`, `source_doc_content_hash`), the descriptive `text`
   of items 3–7 and the `notes` of items 6, 7 and 11 (the newer bundled tiers
   doc's wording; item 7 gains a second note), item 10's citation taking the
   records shape (`attestation.check_count`/`passed_count` replaced by
   `record_format: 2` and a `members[]` list with one `verified` entry per
   records line), and these additive fields the newer grader reports:
   - a top-level `spec_rows` block, one entry per declared row: `uvlo` and
     `input_hysteresis` `fail`, `propagation_delay` and `rise_fall_time`
     `error` (the two locked cold low-line corners), `drive_rail` and both
     peak currents `pass`, the four `{id, gap}` rows `gap`, and
     `input_levels` plus the four item-6 rows `unattributable` with no
     `sources[]` — their envelopes carry no `spec_row` tag (checked: zero
     occurrences in the `input-levels` and four yield envelopes; the
     `asserted` credit for `input_levels` is the one the row table above
     already discloses, and `detail.row_sources` is unchanged). Each row's
     `limit_disagreement` lists the per-shard limits that differ from the
     row's headline bound, and they are exactly the ratified exceptions —
     DR-0016's 0.85 A stretch sink bound, DR-0020's 0.45 A at `ss` cold
     low-line, the 25 ns stretch timing bound, the 6.0 V stretch rail, the
     3.6–4.2 V rising trip and the 500 ns response — and nothing else;
   - `citation.deck_drift` on items 3, 4 and 11, each `state: "stale"`: the
     running build's bundled deck (`sha256:5a7ccd35…`) differs from the deck
     the cited reports were produced with — the DRC report under klt
     `0.7.1.dev2599+geaf26f00df36` (deck `0eb6df1b…`), the LVS and ERC reports
     under klt `0.9.2.dev1029+g76f47afa48f1` (deck `c3f2cce4…`). Reported,
     not graded: the three reports are unchanged, each was made by the build
     named for it in the item sections above, and each item stays `met`.
     Re-running the layout checks under the current deck is a separate work
     item, not part of #1446;
   - item 4's `citation.reference_drift` (`current`: the LVS reference
     `layout/lvs/gate_driver_core.ref.spice` hashes to `88adadef…` now as
     then) and item 11's `citation.parts[]` (one entry per compound member,
     both `input_verified: true`, the LVS half `match`); `citations_graded[]`
     on items 5 and 6 gain `content_hash` and `input_verified: true`; items 5
     and 7 gain `detail.cited_evidence` (item 5's `coverage_qualification`
     names the `sf` 2.97 / 4.50 V, −40 °C timing limits as
     `unavailable_measurement`, the lock the cold-lockout replay above
     diagnoses); item 8's citation gains `input_verified_note:
     declared_hash_unbound`, the newer build's name for the legacy form the
     item-8 paragraph already describes (`input_verified` was `null` and
     still is).

`check_tier_report.py` learned the `generic-records` kind in the same
change (pass 1 had rejected it as `kind=None`): the manifest pin is still
the inventory's hash, so the envelope anchors through its declared
`provenance.input.path` as before, and pass 1 additionally requires the
`records` reference to name an existing in-repo file. The gate on both
formats is exercised against the pinned build by
`attest_item10_regressions.py`'s two classes (in
`test_check_tier_report.py` until issue #927), which run the same
cases on a classic and on a records envelope in a scratch git repo:
a trailing comment plus an unrelated-job step (combined in one edit), a
comment between a step's keys inside `jobs.signoff`, and a reorder of that
step's mapping keys stay `met` with no chain edit; a gate change inside `jobs.signoff` — including a `#` line
added inside a `run: |` block, which is script text — and an un-refreshed
raw-byte entry go `unmet` / `stale_evidence`; a records file the index does
not track is `unverifiable_provenance` / `records_untracked`; a rule
hand-edited on a line is `record_rule_mismatch`; and `--migrate-records`
converts a classic envelope without moving its verdict or pin. The same
four controls were also rendered on this tree with the index untouched: a
YAML comment and a blank line inside `jobs.signoff` left item 10 `met` with
all ten members `verified`, and an appended `README.md` line rendered it
`unmet` / `stale_evidence`. One edge is guarded on this
side: a plain `klt signoff --attest 10 -o …` *without* `--records` over the
pair is not refused by the tool and writes a classic envelope over it (only
`--skip-local-only` and `--update-tool-pin --output` are;
[klayout-tools#11724](https://github.com/2AMLogic/klayout-tools/issues/11724)),
and both kinds grade `met`, so
`CommittedTree.test_item10_envelope_is_in_records_format`
fails on the downgrade.

Not changed here, deliberately: the audit trail. Appending a re-audit to
`repo-hygiene.inventory.md` is still how a re-attestation is recorded, and
that file is itself covered, so two PRs that both re-audit still conflict
there — the envelope no longer is in that conflict, but the clean merge
applies to PRs that renew different files without touching the narrative.
Restructuring the trail is a separate question.

To regenerate the yield reports (needs the `klt_yield_native` extension, which
the published `klt` build lacks; built here in a throwaway env from a
klayout-tools checkout, never installed on the host):

```bash
python3 sim/mc_to_yield.py <campaign> sim/<campaign>/corners/<run> \
  -o verification/signoff/yield/<campaign>.samples.json
cd verification/signoff/yield && klt yield <campaign>.samples.json --format json > <campaign>.yield.json
```

The `ronw-nfet-06v0-mismatch` pair is the exception, because its bound is
relative to each PVT point's own control rather than a fixed ratified value, so
`mc_to_yield.py`'s `CAMPAIGNS` table cannot express it. Its samples document comes
from
`python3 verification/signoff/derive_ronw_bound.py --emit-samples
verification/signoff/yield/ronw-nfet-06v0-mismatch.samples.json` (it carries the
per-PVT `max` limits from decision record 0021), then the same `klt yield` step.
Only the *limit* is computed there — the draws and the control come from
`sim/mc_to_yield.py`, so the exception is in the bound, not in what counts as a
sample.

`sim/test_mc_to_yield.py` (`CommittedSampleSetsTest`) runs both `*.samples.json`
commands into a temporary directory and compares the bytes with the four
committed sample sets, taking each fixed-bound campaign's CSV directory from the
committed file's own `source` field. A converter change that moves a sample set
therefore fails CI until the set is regenerated. It covers that first step only:
it does not run `klt yield`, so it says nothing about the `*.yield.json` reports.
