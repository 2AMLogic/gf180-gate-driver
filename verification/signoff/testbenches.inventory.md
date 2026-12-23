# Testbench inventory (T1 item 9)

Bound by `testbenches.generic.json` (T1 item 9). Audited 2026-10-08
(issue #288) against `origin/main` at `545b066`. `klt signoff` hashes **this file's
bytes**; it does not run simulations. `check_tier_report.py` checks the
per-file sha256 values below against the live tree and the test suite checks
that every path named here exists, so editing a listed `tb.json` or the
runner without refreshing this inventory fails.

## Scope of the attestation

The measurements claimed by `design/gate-driver-characterization.md` (spec
section 3: peak source/sink current, propagation delay, rise/fall into the
1 nF load; plus the level-shifter thin-oxide safety result it cites) are in
table A. Every other experiment directory under `sim/` is in table B so the
inventory is complete; for those, existence of the testbench and runner was
checked and the invocation is quoted from the runner's own documented usage.

## Common setup

- Harness: `sim/run_corners.py` (stdlib python3 >= 3.9) driving `ngspice`;
  documented in `sim/README.md` and `sim/harness/README.md`.
- PDK: `sim/pdk.json` (sha256
  `sha256:ac953614c421e8c3d3490a0a9cea0109113ee795f7c9bef7482de9a29a72e6cf`)
  commits only the **variant** (`gf180mcuD`). The PDK **revision** is not
  machine-pinned there; it is recorded per record, and every record cited
  below ran on open_pdks `c6d73a35f524070e85faff4a6a9eef49553ebc2b`
  (`sim/harness/README.md` documents `volare enable --pdk gf180mcu <hash>`
  as the install route). The audit host's resolved PDK reported that same
  revision under `python3 sim/run_corners.py --check-env`; `volare` itself
  was not run.
- Environment check: `python3 sim/run_corners.py --check-env`; export the
  resolved PDK to a shell with `source sim/env.sh`.
- The primary record states ngspice-46; the audit host has ngspice-42. No
  record was reproduced on ngspice-42; only the one point set named below was
  run.

## A. Testbenches behind the characterization report

| experiment | testbench manifest | cold-start invocation | claim |
|---|---|---|---|
| `sim/gate-driver-core-drive/` | `sim/gate-driver-core-drive/testbench/tb.json` `sha256:c390436cd0b75e4b53839cb9c36fdee7f359f831d07e01db902764550764065d` | `python3 sim/run_corners.py gate-driver-core-drive` | spec 3 end-to-end, schematic (cross-check) |
| `sim/gate-driver-core-drive-with-uvlo/` | `sim/gate-driver-core-drive-with-uvlo/testbench/tb.json` `sha256:62813d6ffd96c76580dc97bb3e79a0dc2eaa1bac64bd4b1cb01178e498897464` | `python3 sim/run_corners.py gate-driver-core-drive-with-uvlo` | spec 3 + UVLO, schematic |
| `sim/gate-driver-core-drive-postlayout/` | `sim/gate-driver-core-drive-postlayout/testbench/tb.json` `sha256:ac7bb04b4f2e3355c701575d732f5187319e9b0cc0c981573161ba5b6fed057c` | `python3 sim/run_corners.py gate-driver-core-drive-postlayout --dut layout/lvs/gate_driver_core.extracted.spice` | spec 3, post-layout (cross-check) |
| `sim/gate-driver-core-drive-with-uvlo-postlayout/` | `sim/gate-driver-core-drive-with-uvlo-postlayout/testbench/tb.json` `sha256:39da836a5e29368e705a4e94b34715db17bc0a68f8203d4e68b1dfa5e76dfb8b` | no-RC: `python3 sim/run_corners.py gate-driver-core-drive-with-uvlo-postlayout`; RC (the report's primary record): add `--dut layout/lvs/gate_driver_core.extracted-rc.spice` | spec 3, complete block, post-layout (primary) |
| `sim/output-stage-drive/` | `sim/output-stage-drive/testbench/tb.json` `sha256:6811aa2b0145ba6f52813a83c5f21208c367ac4954e69b852839c61beadf6f55` | `python3 sim/run_corners.py output-stage-drive` | spec 3, output stage alone (cross-check) |
| `sim/level-shifter-oxide-safety/` | `sim/level-shifter-oxide-safety/testbench/tb.json` `sha256:26122d87d71f8bf88cf0ba6e8357550c8e1d791ee63601055af14ff2dee60a12` | `python3 sim/run_corners.py level-shifter-oxide-safety` | spec 4, 2.3 |
| `sim/level-shifter-oxide-safety-postlayout/` | `sim/level-shifter-oxide-safety-postlayout/testbench/tb.json` `sha256:691c7e2cc618a13947c4f6495aae33d1146550c474b0eca6a2004660571d9d7d` | `python3 sim/run_corners.py level-shifter-oxide-safety-postlayout` (manifest DUT is the no-RC extraction; add `--dut layout/lvs/gate_driver_core.extracted-rc.spice` for RC) | spec 4, 2.3, post-layout |

Committed files each row depends on (all exist; checked):
`sim/gate-driver-core-drive/testbench/gate_driver_core_tb.spice`,
`sim/gate-driver-core-drive-with-uvlo/testbench/gate_driver_core_uvlo_tb.spice`,
`sim/gate-driver-core-drive-postlayout/testbench/gate_driver_core_tb.spice`,
`sim/gate-driver-core-drive-with-uvlo-postlayout/testbench/gate_driver_core_uvlo_tb.spice`,
`sim/output-stage-drive/testbench/output_stage_tb.spice`,
`sim/output-stage-drive/testbench/output_stage_dut.spice`,
`sim/level-shifter-oxide-safety/testbench/level_shifter_tb.spice`,
`sim/level-shifter-oxide-safety-postlayout/testbench/gate_driver_core_level_shifter_oxide_tb.spice`,
`design/netlist/gate_driver_core.spice`, `design/netlist/level_shifter.spice`,
`layout/lvs/gate_driver_core.extracted.spice`,
`layout/lvs/gate_driver_core.extracted-rc.spice`.

Audit findings for table A:

- Each of the five drive/timing manifests declares `trise_s`, `tfall_s`,
  `tpdlh_s`, `tpdhl_s`, `ipeak_source_a` and `ipeak_sink_a` in `measure`
  (checked by reading each `tb.json`). The two level-shifter manifests
  declare the oxide-safety excursions instead.
- `sim/output-stage-drive/testbench/output_stage_dut.spice` is a local copy of
  the DUT; it equals `design/netlist/output_stage.spice` on every non-comment
  line except the trailing `.end`.
- The report's primary record
  (`sim/gate-driver-core-drive-with-uvlo-postlayout/records/20260826-072640-a7dcce1.md`)
  ran against `layout/lvs/gate_driver_core.extracted-rc.spice`, whose sha256
  then (`6f0c9b8e...db97e`) equaled the one the record states — **that
  equality is historical, not live**: issue #456 (2026-11-14) regenerated
  both extracted netlists from the current GDS, and issue #510 (2026-11-23)
  re-rendered the `* layout gds` header line (a comment-line-only change --
  see the #510 records' bit-identical re-runs), so the live
  `extracted-rc.spice` is `2c3cd778...204b` and the live
  `extracted.spice` is `e2999045...2aa1`. The DUT hashes the 2026-08-26
  drive records state describe the pre-#456 files; the current DUTs are
  covered by the issue #510 oxide-safety records
  (`20261123-135100-266b013` no-RC, `20261123-135600-266b013` RC — each
  stating the live hash it ran; superseding the issue #456 records
  `20261114-194502-55af608` / `20261114-202350-bb5cab0` and the issue
  #559 batch-route records `20261121-135300-7a91490` /
  `20261121-135400-7a91490`, whose DUT pins are now historical) and, for
  the drive suite, by item 7's `klt pex` report over the current GDS. **Both 2026-08-26 drive records
  additionally state they were taken against a dirty working tree and are
  "not citable as a clean-tree result"**; the #456 replacements were taken
  clean. This inventory attests that the testbenches and invocations
  exist and run, not that any record is a clean-tree result.
- Issue #485 (2026-11-23) re-ran both drive post-layout facets against the
  live extractions (no-RC `e2999045...2aa1`, RC `2c3cd778...204b`) on the
  batch fleet, clean tree: `20261123-222000-23c67d0` / `20261123-222100-23c67d0`
  (`gate-driver-core-drive-postlayout`, no-RC / RC) and
  `20261123-222200-23c67d0` / `20261123-222300-23c67d0`
  (`gate-driver-core-drive-with-uvlo-postlayout`, no-RC / RC, superseding
  `20260826-063405-a7dcce1` / `20260826-072640-a7dcce1`). Each states the
  DUT hash it ran, matching the live file. The 45-point Challenge #5 records
  `20260826-074206-a7dcce1` / `20260826-074240-a7dcce1` (vdrv 3.30/4.15/5.00 V)
  were not re-run and remain on the pre-#456 extraction.
- Executed in this audit (single corner, nothing recorded, `--no-write`):
  `python3 sim/run_corners.py gate-driver-core-drive-with-uvlo-postlayout
  --dut layout/lvs/gate_driver_core.extracted-rc.spice --corner-set tt
  --temps 27 --subset-reason "inventory cold-start check" -j 1` ran 4 of 4
  points to completion with status PASS (about 4 minutes). No other
  invocation in this inventory was executed; the rest were checked by
  `python3 sim/run_corners.py --list` (exit 0, every manifest loads), by the
  existence of the files above, and by the invocation table in
  `sim/README.md`.

## B. Other experiments (present, runner checked, not re-run)

| experiment | testbench / runner | invocation |
|---|---|---|
| `sim/smoke-mv-inverter/` | `sim/smoke-mv-inverter/testbench/tb.json` `sha256:3281867142387840cd9b10590319212fc7d95a5014916f133e687e8030808a56` | `python3 sim/run_corners.py smoke-mv-inverter` (harness self-test, not a design claim) |
| `sim/device-mv-fet/` | `sim/device-mv-fet/testbench/tb.json` `sha256:1e64b7ee190330a3b81d73eb2845be5cbb64ce4f7eba4c3d3181fc356bdb75ed`, `sim/device-mv-fet/run_device_mv_fet.py` | `sim/device-mv-fet/run_device_mv_fet.py` |
| `sim/low-side-power-switch/` | `sim/low-side-power-switch/testbench/tb.json` `sha256:2505bfdb288c795af2a9e7730c8ae6567ef82091c59c0255600a9e24e1b4cc07`, `sim/low-side-power-switch/run_low_side_power_switch.py` | `sim/low-side-power-switch/run_low_side_power_switch.py` |
| `sim/uvlo-trip-verification/` | `sim/uvlo-trip-verification/testbench/tb.json` `sha256:e88ce1e4c067c46ea1465f107b76338a8e2cabd488913e8b8c64f5356eb689e9`; `klt sim` requests `sim/uvlo-trip-verification/klt/request-trip.json`, `sim/uvlo-trip-verification/klt/request-response.json`, `sim/uvlo-trip-verification/klt/request-rail-nominal.json` and `sim/uvlo-trip-verification/klt/request-rail-stretch.json`, rendered by `sim/uvlo-trip-verification/klt/gen_requests.py` (the standalone runner was retired, see the issue #1284 re-audit below) | `python3 sim/uvlo-trip-verification/klt/gen_requests.py`, then `klt sim` on each request from `sim/uvlo-trip-verification/klt/` (batch fleet; command lines in `sim/uvlo-trip-verification/klt/README.md`) |
| `sim/gate-driver-indrv-mismatch/` | `sim/gate-driver-indrv-mismatch/run_indrv_mismatch.py` (reuses the `gate-driver-core-drive` testbench) | `sim/gate-driver-indrv-mismatch/run_indrv_mismatch.py [--smoke]` |
| `sim/level-shifter-inb-mismatch/` | `sim/level-shifter-inb-mismatch/run_inb_mismatch.py` (reuses the `level-shifter-oxide-safety` testbench) | `sim/level-shifter-inb-mismatch/run_inb_mismatch.py [--smoke]` |
| `sim/low-side-power-switch-ronw-mismatch/` | `sim/low-side-power-switch-ronw-mismatch/run_ronw_mismatch.py` (reuses the `low-side-power-switch` testbench) | `sim/low-side-power-switch-ronw-mismatch/run_ronw_mismatch.py [--smoke]` |
| `sim/output-stage-taper-mismatch/` | `sim/output-stage-taper-mismatch/run_output_stage_mismatch.py` (reuses the `output-stage-drive` testbench) | `sim/output-stage-taper-mismatch/run_output_stage_mismatch.py [--smoke]` |

Dedicated runners take the PDK from the environment
(`PDK_ROOT=... PDK=gf180mcuD`, or `source sim/env.sh`) per their own module
docstrings; the `uvlo-trip-verification` row's `klt sim` requests resolve it
through `klt`'s own PDK search instead. No runner in this table was executed
in this audit.

`sim/README.md`'s "Facets in this repo" table lists all sixteen experiment
directories under `sim/` (as of 2026-11-14), including `uvlo-reference-study`,
which is a `klt sim` schematic study with no testbench manifest and is
therefore not rowed in the tables above.

The harness entry point `sim/run_corners.py` (sha256
`sha256:9f9b8199b5b20e974c715cbab0f4736394017809ba58604bf35ae683e41f5140`).

## Re-audit for issue #456 (2026-11-14)

No listed manifest, runner or testbench file changed; the audit findings
above were re-read against the issue #456 branch (`feature/issue-456`, on
top of `origin/main` at `cbf0cd4`) and updated where they had gone stale:

- The "Audit findings for table A" bullet asserting the live
  `extracted-rc.spice` hash is reworded: issue #456 regenerated both
  extracted DUT netlists from the current GDS (klt
  `0.9.2.dev1029+g76f47afa48f1`, extraction deck content hash
  `sha256:c3f2cce4…`, up from the 0.3.0-era `sha256:79e71a1e…` the
  committed netlist headers state), so the 2026-08-26 drive records' DUT
  hashes are historical. Device and parasitic populations are unchanged
  (2044 devices, same per-model tally; 6128 R / 295 C), and the
  level-shifter-oxide-safety-postlayout facet was re-run on the then-current
  DUTs (records `20261114-194502-55af608` and `20261114-202350-bb5cab0`,
  clean tree, ngspice-47, corner-for-corner verdicts identical to the
  superseded pair; issue #510's comment-line regeneration later superseded
  these with `20261123-135100-266b013` / `20261123-135600-266b013`,
  bit-identical through the batch route).
- `sim/level-shifter-oxide-safety-postlayout/testbench/tb.json` is
  byte-identical (its pin above still holds), as is every other hashed
  file in the tables; the extracted netlists are named by this inventory
  as existing files but are not `sha256:`-pinned here, so no row hash
  moved.
- Executed in this re-audit: `python3 sim/check_records.py`,
  `npm run lint`, and the two `mk_extracted_dut.py --check` re-derivations
  CI runs. The cold-start invocation of section A was not re-executed;
  `python3 sim/run_corners.py --list` exits 0. No simulation was run for
  this audit beyond the facet re-run recorded above, which happened for
  the change itself.

## Re-audit for issue #1284 (2026-12-22)

One row of table B changed. The standalone runner of
`sim/uvlo-trip-verification/` (`run_uvlo_trip.py`, which that row named as
both runner and invocation) was retired by operator ruling on issue #1284
and deleted; the row now names the `klt sim` generator under that
experiment's `klt/` and the four requests it renders, which are the one way
to reproduce the UVLO trip and response rows from here on. The audit
findings above were re-read against the issue #1284 branch
(`feature/issue-1284`, on top of `origin/main` at `3f37bb06`):

- `sim/uvlo-trip-verification/testbench/tb.json` is byte-identical (its pin
  above still holds), as is every other hashed file in the tables; no row
  hash moved. The generator and the four requests are named as existing
  files and are not `sha256:`-pinned here, as the dedicated runners are not.
  The request bytes are held elsewhere: `sim/test_gen_requests.py` re-runs
  the generator in a temporary mirror of `sim/` and fails if a request moves
  a byte.
- This row is not a like-for-like replacement, and should not be read as
  one. The retired runner timed lockout response from each corner's own
  measured falling trip; the response request times from a fixed 3.6 V
  crossing (about 1 ns apart over the 1 ns step edge, against the 500 ns
  limit; `verification/signoff/README.md`, "Item 5"). Both report hysteresis
  without grading it. The runner wrote a harness markdown record with corner
  logs and a netlist snapshot, where a request produces a `klt sim`
  envelope: a new record in the harness format can no longer be produced
  for this experiment.
- The record the runner produced
  (`sim/uvlo-trip-verification/records/20260826-013053-6299c36.md`), its
  corner logs and its netlist snapshot are untouched. Reproducing that
  record means checking out the commit that made it.
- `tb.json`'s own prose and the header comment of
  `sim/uvlo-trip-verification/testbench/uvlo_trip_tb.spice` still name the
  retired script as what produces the authoritative record, and the header
  comments of the request bodies under `klt/` still name it as the deck
  they restate. All are left byte-identical: `tb.json` is pinned above, and
  the bodies are pinned by the committed `klt sim` envelopes. Read them as
  describing how record `20260826-013053-6299c36` was produced.
- Executed in this re-audit:
  `python3 sim/uvlo-trip-verification/klt/gen_requests.py` (exit 0, the four
  committed requests byte-identical afterwards),
  `python3 sim/run_corners.py --list` (exit 0, `uvlo-trip-verification`
  listed), `python3 sim/check_records.py --require-append-only` (exit 0) and
  `python3 sim/test_gen_requests.py` (pass). No `klt sim` request and no
  other simulation was run for this audit.

## Re-audit for issue #1362 (2026-12-22)

One row hash of table B moved; no row gained or lost a file. Issue #1362
reworded the prose that the issue #1284 re-audit above left naming the
retired runner as if it still existed: four string fields of
`sim/uvlo-trip-verification/testbench/tb.json` (`description`, `claim`,
`subset_reason` and `checks.vref_v.description`) and the header comment of
`sim/uvlo-trip-verification/testbench/uvlo_trip_tb.spice`. Both files now
say that record `20260826-013053-6299c36` was produced by the standalone
runner `run_uvlo_trip.py`, which issue #1284 retired, and name the `klt sim`
requests under that experiment's `klt/` as the current route to the trip
and response rows. The audit findings above were re-read against the issue
#1362 branch (`feature/issue-1362`, on top of `origin/main` at `a980dc98`):

- The `tb.json` pin in the `sim/uvlo-trip-verification/` row of table B is
  the file's new sha256. Until this re-audit that row read
  `sha256:555693500f568a2144f2ea915abd6d59aca7275cdb4055d3ae853cb66fd6429d`,
  the pin the issue #1284 re-audit says still held. Every other hashed file
  in the tables is byte-identical and no other row hash moved.
- The edit is prose only. Parsed as JSON, the old and the new `tb.json`
  carry the same keys in the same order and differ in those four strings
  alone, so `netlist`, `dut`, `rails`, `temperatures_c`, `corners`,
  `analyses`, `measure` and the `vref_v` bounds are unchanged and the
  generic op-point subset the manifest declares is the same run. In the
  fragment only `*` comment lines differ. Its sha256 is not pinned here or
  anywhere else in the tree.
- This supersedes part of one bullet of the issue #1284 re-audit, which is
  left as written: `tb.json` and the fragment header no longer name the
  retired script as what produces the record. The header comments of the
  request bodies under `klt/` still name it as the deck they restate, and
  stay byte-identical because committed `klt sim` envelopes pin them; that
  bullet's reading still applies to those.
- The record (`sim/uvlo-trip-verification/records/20260826-013053-6299c36.md`),
  its corner logs, its netlist snapshot and everything under that
  experiment's `klt/` are untouched.
- Executed in this re-audit: `python3 sim/run_corners.py --list` (exit 0;
  the `uvlo-trip-verification` line prints the reworded description),
  `python3 sim/check_records.py --require-append-only` (exit 0), and one
  point of the manifest's own op-point subset as a check that the edited
  fragment still loads (`python3 sim/run_corners.py uvlo-trip-verification
  --corner-set tt --temps 27 -j 1 --no-write` with a `--subset-reason`:
  1 of 1 point, status PASS, nothing recorded; ngspice-47, open_pdks
  `f6eeac7d`). That point is a sanity range on a raw bias, not a trip
  measurement. No `klt sim` request and no other simulation was run for
  this audit.
