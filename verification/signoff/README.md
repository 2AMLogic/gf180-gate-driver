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
| `repo-hygiene.attest.json`, `repo-hygiene.generic.json`, `repo-hygiene.inventory.md` | T1 item **10** (issue #289; produced by `klt signoff --attest 10` since #511): the klt attestation inventory, the artifact-bound `generic` envelope it emits (`"t1_item": 10`; the manifest pins the inventory's hash through it), and the audit narrative + append-only re-audit trail (itself a raw-byte entry of the inventory). The inventory lists `README.md`, `LICENSE`, `spec/gate-driver.md`, the reproduction documents and the audit file as raw-byte entries, and `.github/workflows/ci.yml` as a canonical-YAML entry (`attest: "yaml"`, `select: "jobs.signoff"`, klayout-tools #5862): comments, key reordering and every edit outside the signoff job are not drift, while a weakened gate still is. |
| `design-sources.inventory.md`, `testbenches.inventory.md` | The audited inventories items 1 and 9 bind to: every listed source/testbench with its sha256, the regeneration or cold-start command, and what the audit did and did not run. Read the "What was actually run" sections before quoting either `met`. |
| `check_tier_report.py` | The freshness gate run by the `signoff` CI job (and `npm run signoff:check`): anchors every manifest pin to the live tree's sha256, re-runs the grading, and diffs the fresh render against the committed report. Explicit `provenance.input.path` bindings are resolved with the grader's own semantics (string beside the envelope, repo-scoped object from the repo root; a malformed declared path fails, never falls back to `source`), and every `path` + `sha256:` pair an inventory lists is re-hashed. |
| `yield/*.samples.json`, `yield/*.yield.json` | T1 item **6** (issue #368): per campaign, the `klt yield` sample-set document (converted from the committed `sim/*-mismatch` `samples-*.csv` by `sim/mc_to_yield.py`) and its committed `klt yield --format json` report. The manifest pins each *samples* file (a `yield` citation's `content_hash` is the hash of the samples document its report names). |
| `test_check_tier_report.py` | Stdlib regression tests for the checker (run by the `signoff` CI job): both path forms, malformed/missing/stale/wrong-item cases, `source` unable to redirect a binding, the legacy item-8 rule, compound item 11, inventory hashes. |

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
  committed bytes exactly (`cmp` identical, 2026-10-24). The previous GDS did
  not reproduce under later klt builds (2026-10-08, klt 0.6.0) and recorded
  klt `0.3.0+gc27f7eccf49c` on a dirty tree. The claim is tied to that klt
  build: a different `klt gen` can change the cells (as 0.3.0 → 0.7.1 did).
- **Item 9** (binds to `testbenches.inventory.md`) — every `sim/` experiment
  is listed with its manifest hash and cold-start invocation. `sim/pdk.json`
  pins the PDK *variant*; the *revision* (open_pdks `c6d73a35…`) is recorded
  per record, not machine-pinned. The report's primary post-layout records
  state they were taken on a dirty working tree. One invocation (the primary
  post-layout testbench, one process/temperature point set) was executed; the
  rest were checked by file existence and `run_corners.py --list`.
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
  the grader re-hashes every entry against the live tree when it grades the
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
adds the last two rows, `uvlo` and `drive_rail`, from four more envelopes under
`sim/uvlo-trip-verification/klt/envelopes/` (requests and generator in that
directory; no `gap` is declared any more):

- `uvlo`, trip (`…-uvlo-trip.json`, 15 process × temperature points,
  `design/netlist/uvlo.spice`): falling trip 3.3–3.9 V and rising trip
  3.6–4.2 V (decision record 0001 Decision 4). **4/15 pass, 11 fail**, the same
  4 corners the harness record `20260826-013053-6299c36` passes — decision
  record 0018's false-trip finding is not softened and not encoded as an
  exception. Hysteresis is reported ungraded (a typical value only, no
  ratified worst-case range). So item 5 stays `check_failed`.
- `uvlo`, response (`…-uvlo-response.json`): lockout response < 500 ns
  (Decision 5), timed from `VDD_DRV` crossing 3.6 V to `OUT` at 0.5 V; 15/15
  pass, worst 237.7 ns (`ss`/−40 °C). The harness times from each corner's own
  trip; the difference is ~1 ns over the 1 ns step edge.
- `drive_rail` (`…-uvlo-rail-nominal.json`, `…-uvlo-rail-stretch.json`): a
  condition, not a measured bound, and `klt signoff` has only `{id}` /
  `{id, gap}` rows. It is graded as an `op` measurement of the applied rail at
  the DUT pin against the §3 band (4.5–5.5 V over the 45-point tied matrix;
  6.0 V at the 15 stretch points); 45/45 and 15/15 pass. The rail is an ideal
  source, so this **asserts the condition the other envelopes ran under**; it
  does not measure the design.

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

The shards partition the original 45 + 15 corners exactly. All 15 stretch corners
and 43 of 45 nominal corners now pass every graded row, and item 5's
`failed_rows` is empty.

Item 5 still renders **`unmet`/`check_failed`** (`sim__corner__errored_count` 1 in
each of two envelopes). The remaining failures are corners with **no ratified
exception**, both routed to #378:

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
(#377) item 5 no longer grades `partial_coverage`; it is `check_failed` on the
failures above.

The grader pin moved to `879d39ba` for this: `3a75c3ae` grades the
multi-envelope list + `spec_rows` form `invalid_evidence`. Re-rendered with the
new pin, no other item's `status`/`reason` changed (only report metadata and
descriptive text).

### Item 7: `klt pex` post-layout report (issue #369)

`manifest.json` cites `pex-report-gate_driver_core-15fa5b645815.json` (append-only;
named for the GDS content hash prefix, `layout/gate_driver_core.gds` sha256
`15fa5b645815…`, the same GDS items 3 and 4 cite). It is the stdout of one
`klt pex` run (klt 0.8.1.dev758, graded by the pinned `879d39ba` build) over
the 60 corners of the #367 request set, the schematic leg and the extracted leg
both on the batch fleet:

```bash
python3 sim/gate-driver-core-drive-with-uvlo/klt/pex/gen_pex_requests.py
cd sim/gate-driver-core-drive-with-uvlo/klt/pex
klt pex ../../../../layout/gate_driver_core.gds request-nominal.json request-stretch.json \
  --deck gf180mcu --top gate_driver_core --pdk gf180mcuD --flatten-schematic \
  --pins VDD_LOGIC,GND_LOGIC,IN,OUT,VDD_DRV,GND_DRV --tie-declared-pins \
  --backend batch --format json
```

The report is the evidence of record; `klt pex` also leaves the 1 MB extracted
netlist beside the GDS, which is regenerable and not committed.

**`body_bias.status` is `"biased"`** (0 unbiased devices, no unbiased nets), so
the post-layout numbers were measured on a properly biased netlist, not one with
floating wells.

Result: item 7 renders `check_failed`. 408 of 420 delta rows pass; 4 fail and 8
error. No bound is relaxed.

| Row | Corner | Schematic | Extracted | Delta |
|---|---|---|---|---|
| `ipeak_source_a` (>= 0.5 A) | nominal ss, 2.97/4.5 V, -40 C | 0.4994 A (fail) | 0.4670 A (fail) | -6.49 % |
| `ipeak_sink_a` (stretch, >= 1 A) | ss, 3.3/6.0 V, 27 C | 1.0170 A (pass) | 0.9996 A (fail) | -1.71 % |
| `ipeak_sink_a` (stretch) | ss, 3.3/6.0 V, 125 C | 0.8776 A (fail) | 0.8637 A (fail) | -1.59 % |
| `ipeak_sink_a` (stretch) | sf, 3.3/6.0 V, 125 C | 0.9221 A (fail) | 0.9145 A (fail) | -0.82 % |
| `trise_s`, `tfall_s`, `tpdlh_s`, `tpdhl_s` (nominal) | ss and sf, 2.97/4.5 V, -40 C | error | error | no value |

At ss / 27 °C, 3.3 V logic and 6.0 V drive, the schematic delivers
1.0169711248 A and PEX delivers 0.99958235583 A. The change is −17.389 mA
and the extracted margin to 1 A is −0.418 mA. This is the only row that
crosses a bound after extraction. Three rows already fail on the schematic.
At the two cold low-line corners, ngspice finds no crossing on either leg for
the eight timing rows.

#### Sink-current attribution (issue #557, 2026-12-03)

The December batch submission produced **zero measured rows**. All 420 rows
errored during upload because this worker lacked the `batch-runner-submit`
profile. Both target-corner values are null. Grading the diagnostic report
with CI's `33df0b12` pin gives item 7 `unmet / check_failed`. The manifest
continues to cite the measured report above (SHA-256
`38daf8ce0e6588c68ac43ca6b260738df503e7e18295f421a1abef308467fb16`).
[December PEX report](pex-report-gate_driver_core-15fa5b645815-klt0.9.2.dev111-g978f7464fae1-submit-error.json)
· [Fleet access for the outstanding runs](https://github.com/2AMLogic/gf180-gate-driver/issues/672)

- **Inputs.** klt `0.9.2.dev111+g978f7464fae1`, GF180MCU-D, GDS SHA-256
  `15fa5b64581549a8c46e60f0f7b444bbb0af77a5e98365ee5c655ca3730bf4aa`.
  Both extractions report `body_bias.status = biased` with zero unbiased devices.
- **Reference tally.** The original report returned `{}`. The new build follows
  the wrapper include and counts `nfet_03v3` 3, `nfet_06v0` 17, `pfet_03v3` 1,
  `pfet_06v0` 14, `cap_mim_2f0_m4m5_noshield` 4, and one call each to
  `level_shifter`, `output_stage` and `uvlo`. The extraction counts 271
  `ppolyf_u` units. [Upstream tally fix](https://github.com/2AMLogic/klayout-tools/pull/4631)
- **PEX resistor cards.** The regenerated `layout/gate_driver_core.spice`
  hashes to `4eea85a0ddec3caa94a674d19743e8b00c262d5191d4d1f1e59f248d9f817dcc`,
  the `extraction.netlist_sha256` in **both** reports. This identifies the
  resistor representation in the historical measured PEX deck. Two input
  cards from that file follow. The third terminal connects to the logic-ground
  hub through the extracted wiring, for example through `RGND_LOGIC_t0`.

```spice
X$1774 VDD_DRV__t0 \$21__t0 GND_LOGIC__t0 ppolyf_u r_length=80U r_width=0.42U
X$1786 VDD_DRV__t681 \$31__t0 GND_LOGIC__t255 ppolyf_u r_length=66U
+ r_width=0.42U
```

The independent no-RC DUT emits `R1774 VDD_DRV ANON21 66666.7`. Its RC
counterpart emits `R1774 VDD_DRV__t0 ANON21__t0 66666.7`. Both model each
bias unit as a two-terminal resistance. After expanding the no-RC MOS
multiplicities and mapping RC terminal nodes to their hubs, the 1,769 MOS,
4 capacitor and 271 resistor cards match in connectivity and parameters.

**Four one-corner controls.** Each request passed the batch dry run at
`ss/vsup_drv=6.000_vsup_logic=3.300V/27C`. All four submissions stopped on
their first input upload, before any worker launch. The current and margin
columns below are historical cross-checks from the October schematic and
November post-layout envelopes. The December controls have no measured
currents or fleet job IDs.
[October schematic envelope](../../sim/gate-driver-core-drive-with-uvlo/klt/envelopes/20261028-d7a2b69-klt-sim-stretch-slow-cold-mid.json)
· [November no-RC envelope](../../sim/gate-driver-core-drive-with-uvlo-postlayout/klt/envelopes/20261123-23c67d0d-klt-sim-stretch.json)
· [November RC envelope](../../sim/gate-driver-core-drive-with-uvlo-postlayout/klt/envelopes/20261123-23c67d0d-klt-sim-stretch-rc.json)

| Leg | DUT | SHA-256 | Prior sink (A) | Prior margin (mA) |
|---|---|---|---:|---:|
| a | Schematic | `1d44250367d95eaa935645036a80f682c2e31770f908b90b46b9cc7c26dcb83c` | 1.0169711248 | +16.971 |
| b | Independent no-RC extraction | `e2999045ff156d5d44a17b5a911cead6391c0ebd054a82266bec189bd1d82aa1` | 1.0208981366 | +20.898 |
| c | Independent RC extraction | `2c3cd778a8245ea9880082676f5c4b116545eb83adb52e89d934cd0acee7204b` | 1.0046440206 | +4.644 |
| d | Schematic with modeled bias units | `a12c0711e75c44371b6b4cbb8b3504a0cb0a3d856f6e8d2fef933a953729f3f0` | — | — |

Across those earlier runs, **b − a = +3.927 mA** for the combined change to
the no-RC representation. **c − b = −16.254 mA** for adding wiring RC in that
independent extraction. The earlier schematic agrees with the original PEX
schematic to the recorded digits. The independent RC value exceeds the
original PEX extracted value by **+5.062 mA**, over twelve times the
0.418 mA shortfall and enough to reverse the pass/fail result.

**Attribution is inconclusive.** The two RC decks differ in bias-resistor
representation. The missing **d − a** comparison measures schematic sensitivity
to that change. It would not partition the PEX loss into additive contributions.
The fresh PEX currents and the four matched fleet measurements remain outstanding.
The available evidence supports neither a routing change nor a bias-network change.

Generate the controls from the repository root. Each uses the schematic bench,
a 1 nF load, the same transient and measurements, and
`-vecmin(i(vimeas)) >= 1 A`. All four omit the internal lockout diagnostic.
Leg d replaces the four ideal cards with series PDK units at 0.42 µm width.
Rref uses 12 × 80 µm, R1 uses 16 × 66 µm, R2 uses 3 × 80 µm and Rfb
uses 240 × 80 µm. All four benches expose the logic-ground substrate net
inside the UVLO subcircuit.

```bash
run_dir=sim/.work/drive-attribution
python3 sim/gate-driver-core-drive-with-uvlo/klt/gen_attribution_requests.py "$run_dir"
for leg in a b c d; do
  klt sim "$run_dir/request-$leg.json" --backend batch --wait-for-capacity 600 \
    --outdir "$run_dir/run-$leg" --format json --report-out "$run_dir/envelope-$leg.json"
done
```

After a successful fleet run, check the worker job ID, DUT closure hash
and current in each envelope, then save each under a fresh name in
`sim/gate-driver-core-drive-with-uvlo/klt/envelopes/`.

How the request set had to differ from item 5 so `klt pex` can run it
(`sim/gate-driver-core-drive-with-uvlo/klt/pex/`): the DUT fragment is wrapped as
`.subckt gate_driver_core` by `dut.spice` and instantiated as `xdut`, because
`klt pex` re-points exactly one `.include` at the extracted netlist (which always
carries that `.SUBCKT`), and the diagnostic `uvlo_lockout_at_in_high` probe of the
internal node `x3.lockout` is omitted (no spec row, no bound, and no equivalent
hierarchical name in the flat extracted netlist). The graded measurements and
the 60 corners are item 5's; the bounds are not. Item 7 grades every corner at
the plain `spec/gate-driver.md` §3 bounds and carries none of the corner-scoped
DR-0016 / DR-0020 exceptions in item 5's shards, so three of the four failed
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
  through `sim/mc_to_yield.py` (`read_draws` / `read_control`), so all four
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

- **Item 3 (DRC, `20261024-090822-de97a29.drc.json`, klt
  `0.7.1.dev2599+geaf26f00df36`, klayout 0.30.12, unreleased deck
  `0eb6df1b…`, 34 layers)** — `status: clean`, 0 violations **within the
  deck's own scope** (issue #362; the earlier 18-layer-deck `clean` report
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
- **Item 4 (LVS, `20261024-090826-de97a29.lvs.json`, same klt/klayout/deck
  as item 3)** — `status: match`, 2044/2044 devices, 295/295 nets, 25/25 pins,
  and:
  - three **warning-only** findings (two `device.geometry_not_compared`
    notes for the capacitor and resistor classes, whose geometry parameters
    KLayout compares as secondary, and one topology note: "device class has no
    counterpart on the other side, but no devices of this class were extracted
    either — not a real topology mismatch") — the same three as the pre-#362
    run `20261024-075048-f4914d9`;
  - `body_verification.status: "verified"` — body ties were part of the
    compare, not assumed;
  - `power_connectivity.status: "unchecked"`, reason: the reference is
    `plain-element`, whose netlist carries its own power/ground nets in the
    ordinary compare, so the per-standard-cell `power_connectivity` check
    does not apply — a supply-islands claim is item 11's subject (#238),
    not this verdict's.
- Both layout legs pin the same committed GDS:
  `sha256:15fa5b64…` = `layout/gate_driver_core.gds` (regenerated by issue
  #362).
- **Item 11 (power delivery, structural, `20261114-193042-cbf0cd4.erc.json`,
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
  item-4 disclosures above apply to the LVS half.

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
   grades the git index (klayout-tools #5857):

   ```bash
   klt signoff --attest 10 --inventory verification/signoff/repo-hygiene.attest.json \
     -o verification/signoff/repo-hygiene.generic.json
   ```

   Which `ci.yml` edits no longer force this (issue #511): the `ci.yml`
   entry is pinned by the canonical parse of `jobs.signoff` only
   (`sha256-canonical-yaml-v1`, klayout-tools #5862), so a comment,
   whitespace, key-reorder or anchor/alias refactor — and any edit outside
   the signoff job, including the routine add-a-test-step PR — moves no pin
   and needs no re-audit or chain refresh. An edit inside `jobs.signoff` (a
   weakened, removed or changed step; the grader pin itself) is a gate
   change and does force the refresh, as does an edit to any raw-byte
   entry (`README.md`, `LICENSE`, `spec/gate-driver.md`, the reproduction
   documents, the audit inventory itself).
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
`signoff` CI job does; `klayout` is installed only because the CLI entry
imports it eagerly, the module itself is unused by grading). The pin is the exact source commit the committed
report was graded with (klayout-tools merge `33df0b12…`, moved from `879d39ba…` by issue #511 for klayout-tools #5862's canonical-YAML attest mode (itself moved from `3a75c3ae…` by issues #367 and #368; see "Grader pin move, 879d39ba to 33df0b12"); the PyPI
`0.5.0` wheel predates it (it bundles the 10-item tiers doc and lacks the
`source_doc_content_hash` report field, so its render can never match
`tier-report.json`). `jsonschema` is required
because `klt`'s CLI entry imports it eagerly, `pyyaml` because the
canonical-YAML attest module #5862 added imports it at module level, and
`klayout` because that same entry imports `erc_islands` (`klayout.db`)
before parsing any argument — at this pin the CLI eagerly imports all
three (klayout-tools declares `jsonschema>=4.0`, `klayout>=0.30` and
`pyyaml>=6`; `--no-deps` skips them, so each is listed by hand):

```bash
pip install --no-deps "git+https://github.com/2AMLogic/klayout-tools@33df0b128c610f5093c5e10153ce9fc8251b74a2"
pip install 'jsonschema>=4.0' 'pyyaml>=6' 'klayout>=0.30'
```

On a shared host with provisioned tool paths (e.g. a fleet worker), run that
install inside a throwaway `uv venv` — or skip the install entirely with
`uvx --from "git+https://github.com/2AMLogic/klayout-tools@33df0b128c610f5093c5e10153ce9fc8251b74a2" klt signoff …` — rather than installing into the host's
shared tool paths; the bare `pip install` above is for an ephemeral CI runner
or an already-isolated virtualenv.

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
