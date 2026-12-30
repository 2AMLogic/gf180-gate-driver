# `klt sim` requests for the input transfer characteristic (issue #1210)

Decision record 0001 Decision 2 ratifies two input properties of the block:
a guaranteed ratiometric logic threshold (`VIH >= 0.7 x VDD_LOGIC`,
`VIL <= 0.3 x VDD_LOGIC`) and a typical Schmitt band of at least 10 % of
`VDD_LOGIC` (330 mV at 3.3 V). Until this bench nothing under `sim/` measured
either: both full-block drives step `IN` rail to rail in 1 ns, which times the
output and leaves both switching thresholds unknown. The receiver is a plain
3.3 V inverter (`XMNINV` / `XMPINV`) feeding the pull-downs of a cross-coupled
latch (`design/netlist/gate_driver_core.spice`), so its effective hysteresis
has to be read at the output, loaded, with the UVLO clamp watched.

Two properties, three requests, each with its own verdict, over the same
complete block into the 1 nF reference load. An external source drives `IN`
throughout; the undriven pin after its driver disconnects is #1209, not this.

| File | What |
|---|---|
| `gen_requests.py` | Emits all three requests and the levels body (deterministic). The rail points come from the harness's own rails: the levels request sweeps the tied nominal-rail grid of the item-5 requests (`harness/klt_drive.nominal_supply_v`), both hysteresis requests hold the rails at nominal over the harness's process and temperature axes. The process axis and the `engine`/`models`/`batch`/`options` envelope come from [`sim/harness/klt_request.py`](../../harness/klt_request.py) (issue #441). |
| `body-hysteresis.spice`, `body-levels.spice`, `design.ngspice` | Edit the shared circuit cards in `body-hysteresis.spice`. Both bodies include `design.ngspice` and `design/netlist/gate_driver_core.spice`. The hysteresis request retargets the placeholder waveform at each ramp rate. The generator replaces it in `body-levels.spice` using the plateau table that also sets the request's `FIND ... AT=` sample times. |
| `request-hysteresis.json` | 15 process x temperature points at 3.30 / 5.00 V; three `analysis_steps`, one per ramp rate. Graded: the 1 ms widths at `IN_DRV` and at `OUT` >= 0.33 V. Reported: the 10 us and 100 us widths, every threshold, the clamp. The committed characterisation (issue #1210). |
| `request-hysteresis-typical.json` | The same three steps, rows and limit at the typical point alone: `tt` / 27 C at 3.30 / 5.00 V, one corner. The two 1 ms widths carry the limit and the `input_hysteresis` spec-row tag. This is the envelope T1 item 5 cites for that row (issue #1260); the fifteen-point request above is not cited, see "Typical scope" below. |
| `request-levels.json` | 45 points (5 process x 3 temperatures x 3 tied rail points); one transient, eight plateaux. Graded: `IN_DRV` reads high at 0.7 x `VDD_LOGIC` and low at 0.3 x it, each from both approaches. Reported: `OUT`, the full-swing references, the clamp. |
| `envelopes/` | Committed `klt sim` reports (append-only), cited by `../records/`. |

## Method

Both bodies carry the DUT, rails, ground tie, load and rail-normalised
monitors of [`../../gate-driver-core-drive-with-uvlo/klt/body.spice`](../../gate-driver-core-drive-with-uvlo/klt/body.spice)
(the item-5 bench), with `IN` driven by
a unit waveform `pls` scaled by `v(VDD_LOGIC)` in a behavioural source, because
`corners.supply_v` alters DC sources only. `in_n`, `indrv_n` and `out_n` are
`IN`, `IN_DRV` and `OUT` as fractions of their own rails, so every `.meas`
card carries a literal threshold that is right at every rail point.

**Hysteresis.** `IN` ramps 0 -> `VDD_LOGIC` -> 0 at 10 us, 100 us and 1 ms per
edge, with plateaux of a tenth of an edge at the top and after the fall. Each
rate is one step retargeting the unit triangle (`alter @vpls[pwl]`). The two
thresholds are `IN` where `IN_DRV`, and the loaded `OUT`, cross half the drive
rail -- the first rising and the first falling crossing. A block with
propagation delay `t_d` shows an apparent band of about `slew x t_d` on top of
its static band, so the three rows bound that artefact: it shrinks tenfold per
decade of slew, and the 1 ms row is the quasi-static band that the typical
target is graded on. The 10 us and 100 us widths are reported, not graded.

The typical target is a nominal-supply figure, so the request holds both rails
at 3.30 / 5.00 V and sweeps the harness's process and temperature axes: the
`tt` / 27 C row is the typical verdict, and the other fourteen show the band is
not a corner artefact. The widths are graded at every corner for that reason.

**Typical scope.** Decision record 0001 Decision 2 states the band as a
typical value only, and a `klt sim` limit applies to every corner of its
request ([`verification/signoff/README.md`](../../../verification/signoff/README.md),
"Ratified exceptions are encoded by sharding"). Citing the fifteen-point
envelope for the item-5 `input_hysteresis` row would grade the 330 mV bound at
corners where the ratified text states nothing, and fail a receiver that meets
the band at typical and not there. The row therefore cites
`request-hysteresis-typical.json`: the characterisation's own steps, rows and
limit, held at `tt` / 27 C / 3.30 / 5.00 V alone, its two graded rows tagged
`input_hysteresis`. The fifteen-point envelope stays committed as
characterisation and is not cited.

**Levels.** `IN` steps (1 ns edges) through 0, 0.7, 1.0, 0.7, 0, 0.3, 1.0, 0.3
of `VDD_LOGIC`, each level held 5 us. At both 0.7 and 0.3, the stimulus
arrives first from 0 and then from 1. The two full-swing plateaux give
the block's own reference levels at that corner. Each sample is taken
50 ns before its plateau ends.

"Reads high" / "reads low" is the bench's definition: `IN_DRV` at or above
90 % of `VDD_DRV`, at or below 10 % of it -- the conventional CMOS `VOH` /
`VOL` levels the repo's 10-90 % timing rows already use. Decision record 0001
Decision 2 states the input levels and does not define the output levels;
nothing in the spec is relaxed or invented by this reading.

**The clamp.** `x3.lockout` (the UVLO's active-high `OUT`-pulldown enable) is
sampled in both requests. `OUT` is forced low while it is asserted, independent
of `IN`, so an `OUT` reading at a locked corner is the clamp, not an input
property. The levels verdict is therefore taken on `IN_DRV` -- the receiver's
own output, upstream of the clamp -- at every corner, and the `OUT` rows are
reported beside the clamp state. The hysteresis request's `OUT` crossings
declare `on_unreached: "null"`: at a corner whose drive rail sits below the
UVLO release threshold the pin never crosses, and the row records that rather
than grading a solver-style error (its derived width then reports
`derived_input_unavailable`, by `klt`'s rule).

**Step sensitivity.** Each ramp step's output interval is a thousandth of its
edge (10 ns, 100 ns, 1 us). The crossing is resolved by the solver's own
timestep control, not by that interval, because the latch flip is regenerative
and fast. Checked once at `tt` / 27 C on a local single corner (a probe, not
committed evidence): a 1 ns interval at every rate moved no threshold by more
than 1 uV against the committed intervals, at any of the three rates. The
committed interval keeps the 1 ms step at about a fifth of the per-corner CPU
time of a flat 1 ns interval.

[`sim/test_gen_requests.py`](../../test_gen_requests.py) re-runs the generator
in a temporary mirror of `sim/` holding the harness package, this script and
`body-hysteresis.spice`. It checks the three committed requests and the
rendered body byte for byte (issues #424, #1057).
[`sim/test_gen_requests_drive.py`](../../test_gen_requests_drive.py) also
holds the typical request to the characterisation: the same steps and the same
reported rows, the two quasi-static widths at the same limit, the typical
point and nothing else; and an edited band moves both requests' limits
together (issue #1260).

Reproduce (batch fleet; `--hosts 5` shards each request into five jobs, and
`--wait-for-capacity` waits out a full fleet instead of failing):

```bash
python3 sim/input-transfer-characteristic/klt/gen_requests.py
cd sim/input-transfer-characteristic/klt
for n in hysteresis levels; do   # one at a time: klt locks its outdir
  klt sim --backend batch --hosts 5 --wait-for-capacity 600 \
    --report-out envelopes/<date>-<sha>-klt-sim-input-$n.json --format json request-$n.json
done
```

The typical request is one corner, so it runs where it is submitted (a
single-unit run stays on the local engine; pass `--backend local` to say so):

```bash
klt sim --backend local \
  --report-out envelopes/<date>-<sha>-klt-sim-input-hysteresis-typical.json \
  --format json request-hysteresis-typical.json
```

## Result

Recorded 2026-12-21 from `363345bd` on ngspice-47, gf180mcuD at open_pdks
`f6eeac7d`: `envelopes/20261221-363345bd-klt-sim-input-hysteresis.json` and
`envelopes/20261221-363345bd-klt-sim-input-levels.json`, tabled and cited in
[`../records/20261221-223316-363345bd.md`](../records/20261221-223316-363345bd.md).

- **Typical hysteresis: FAIL.** At `tt` / 27 C the quasi-static width is
  -0.011 mV at `IN_DRV` and +0.013 mV at `OUT` against the 330 mV target; at
  the other fourteen corners it is -0.027 to +0.044 mV at `IN_DRV` and -0.028
  to +0.070 mV at `OUT`. The static band is zero to within the bench's
  resolution at every corner. The apparent band is propagation delay: at
  `tt` / 27 C it is 4.44 / 0.48 / 0.013 mV at `OUT` for 10 us / 100 us / 1 ms
  per edge.
- **Guaranteed input levels: PASS, 45 of 45 corners.** `IN_DRV` reads
  0.999999 to 1.000001 of `VDD_DRV` at 0.7 x `VDD_LOGIC` and within 3 x 10^-6
  of ground at 0.3 x it, from both approaches, on every logic rail from
  2.97 to 3.63 V and at every process and temperature corner. `OUT` agrees at
  43; at `ss` and `sf` / -40 C / 2.97 / 4.50 V the clamp is asserted
  (`lockout` = 4.5 V) and `OUT` sits at 0.05-0.07 of `VDD_DRV` while `IN_DRV`
  still reads correctly -- the already-open low-line lockout of decision
  records 0018 and 0022, not an input property.
- **Typical row, graded at the typical point: FAIL.** Recorded 2026-12-22
  from `abc6b26f` on ngspice-47, gf180mcuD at open_pdks `f6eeac7d`:
  `envelopes/20261222-abc6b26f-klt-sim-input-hysteresis-typical.json`,
  cited in [`../records/20261222-004646-abc6b26f.md`](../records/20261222-004646-abc6b26f.md)
  and by the item-5 `input_hysteresis` row. At `tt` / 27 C / 3.30 / 5.00 V the
  quasi-static width is -0.011 mV at `IN_DRV` and +0.013 mV at `OUT` against
  0.33 V;
  all 42 of its readings equal the characterisation envelope's own `tt` / 27 C
  row at the envelope's precision.

Across both 1 ms ramp directions and all fifteen nominal-supply corners, the
input threshold measured at the `IN_DRV` transition ranges from 1.4275 V to
1.7252 V (0.433 to 0.523 of `VDD_LOGIC`). The smallest margin to either
guaranteed level occurs on the rising ramp at `fs` / -40 C, about
0.133 x `VDD_LOGIC` above `VIL`. On the high side, the falling ramp at
`sf` / 125 C comes closest to `VIH`, about 0.177 x `VDD_LOGIC` below it.

The input and its inverse drive the differential pull-downs (`XMNPDA` /
`XMNPDB`). The cross-coupled PMOS pair (`XMPLATA` / `XMPLATB`) regenerates
after the input inverter switches, adding propagation delay. A future Schmitt
receiver needs to provide the target band while preserving the guaranteed
input levels.
