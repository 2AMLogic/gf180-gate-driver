# `klt sim` requests for the package-inductance experiment (issue #1224)

Every other bench in this repo feeds the block from ideal rails. This one puts
a per-pin package model between ideal board-side sources and the assembled
schematic block (UVLO instantiated, 1 nF reference load) and records what the
die sees against its **own** rails. Evidence only: `design/`, `layout/`,
`verification/signoff/`, `spec/gate-driver.md`, every existing `sim/` request
and record, and the graded item-5 requests are untouched. No ratified bound is
graded as a pass/fail of the design here — the rows carry the ratified figures
so the envelope reports each corner's margin; what the margins mean is the
record's and decision record 0034's to say.

| File | What |
|---|---|
| `gen_requests.py` | Emits the three requests (deterministic). The transient command is the item-5 bench's own manifest `tran` line (`harness.klt_drive.transient_analysis`); the six §3 drive rows are `harness.klt_drive.drive_measurement_rows`, ungraded; the thick-oxide ceiling and the three exception bounds come from `harness.script_helpers`, the thin-oxide ceiling and the MiM rating from the oxide-safety bench's manifest through `harness.testbench.effective_limits`. Nothing is typed twice. |
| `body.spice` | Circuit body, **split grounds**: a series `LPKG` + `RPKG` on each of `VDD_LOGIC`, `VDD_DRV`, `GND_LOGIC`, `GND_DRV` and `OUT`; ideal sources on board ground; no decoupling on the die; `IN` board-referenced with no package model; the 1 nF load on the board side of `OUT`. The DUT is `design/netlist/gate_driver_core.spice`, pulled in by `.include` so its sha256 lands in `environment.netlist_closure`. |
| `body-shared-gnd.spice` | The same body with **one ground pin**: `GND_LOGIC` reaches the package through a milliohm die-side tie to `GND_DRV`. The comparison decision record 0001 Decision 1 asks for. |
| `design.ngspice` | The PDK switch include, copied so the batch worker can stage it (byte-identical to the item-5 copy). |
| `request-nominal.json` | `body.spice`: 5 processes x 3 temperatures x the 3 tied rail points (2.97/4.5, 3.3/5.0, 3.63/5.5 V) x 4 package rows = 180 corners. Thick-oxide nodes graded at the 6.0 V ceiling. |
| `request-stretch.json` | `body.spice`: the same 15 PVT points at 3.3/6.0 V x 4 rows = 60 corners. `IN_DRV` at 6.0 V + decision record 0007's 10 mV, `n1`..`n5` at 6.0 V + decision record 0013's 175 mV. |
| `request-shared-gnd.json` | `body-shared-gnd.spice`: the nominal request's 180 points, nominal-tier bounds. |
| `envelopes/` | Committed `klt sim` reports (append-only), cited by `../records/`. |
| `../records/` | The summary record. |

**The package model is a bracket, not a cited package.** The brief
(`docs/chipalooza/challenge-5-proposal.md` §5) names no package class, so the
requests sweep four rows through `corners.params` (`alterparam` + `reset`):
`LPKG = RPKG = 0`, the **zero-inductance control** (electrically the item-5
bench); then 1, 2 and 5 nH per pin with `RPKG` scaling at 50 mΩ per nH — the
ratio of a ~1 nH/mm, ~50 mΩ/mm bond wire, so each row is one wire length
(about 1, 2 and 5 mm) and the bracket runs from a compact leadless package to
a long leaded one. The inductance values are illustrative.

What each request measures, per corner (52 rows):

- the six §3 drive rows at the **board-side** load (`trise_s`, `tfall_s`,
  `tpdlh_s`, `tpdhl_s`, `ipeak_source_a`, `ipeak_sink_a`), ungraded;
- the on-die rail `VDD_DRV − GND_DRV`, its minimum, maximum, and the time it
  spends below 3.3 V (`rail_die_min_v`, `rail_die_max_v`, `rail_below_3v3_s`);
- both ground pins against board ground (`gnd_*_bounce_min_v`/`_max_v`);
- every thick-oxide gate node against the die's own `GND_DRV`, maximum and
  minimum (`indrv_*`, `n1_*`..`n5_*`), the maxima graded;
- the thin-oxide class as `level-shifter-oxide-safety` reduces it (six
  gate-to-node differences `thinox_q1_v`..`q6_v`, worst `thinox_worst_v` graded
  at 3.63 V), `inb` above its own `VDD_LOGIC` (`inb_above_rail_v`, graded at
  decision record 0015's 40 mV) and against die ground (`inb_max_v`);
- the four XCCOMP MiM legs and their worst (`xccomp_dev_max`, graded at the
  6 V MiM rating);
- `OUT` beyond each die rail, excursion and duration beyond 50 mV
  (`out_above_rail_*`, `out_below_rail_*`) and the board-side `OUT` extrema;
- the lockout node's peak against die ground, its level at 15 ns (before the
  edge) and at 200 ns (`lockout_max_v`, `lockout_pre_edge_v`,
  `lockout_at_in_high`);
- rising and falling 50 % crossings of the die pin and of the board-side `OUT`
  per run (`out_die_rises`/`_falls`, `out_brd_rises`/`_falls`), threshold half
  the board-side drive rail.

Reproduce (multi-corner requests go to the batch fleet; pass
`--wait-for-capacity`):

```bash
python3 sim/gate-driver-package-inductance/klt/gen_requests.py
cd sim/gate-driver-package-inductance/klt
for r in nominal stretch shared-gnd; do
  klt sim --wait-for-capacity 600 --format json \
    --report-out envelopes/<date>-<sha>-klt-sim-$r.json request-$r.json
done
```

Each job's `state=failed` / exit 3–4 is the verdict of its graded rows (limits
over, and the four drive rows producing no value at UVLO-locked corners), not a
crash. Result and caveats: `../records/`, summarized in decision record 0034.

[`sim/test_gen_requests.py`](../../test_gen_requests.py) re-runs the generator
in a temporary mirror of `sim/` and checks that it reproduces the three
committed request files byte for byte, and
`DefaultProcessSetHasOneDefinition`, in
[`sim/test_gen_requests_drive.py`](../../test_gen_requests_drive.py), holds
this directory to the harness grid.
