# UVLO override study: a gated pre-driver against the dominant clamp

Schematic-only measurement for issue #1225. Two arms of the committed block
run the same `klt sim` benches: **committed**, `design/netlist/
gate_driver_core.spice` as it stands, and **gated**, `klt/dut-gated.spice`.
Nothing under `design/`, `layout/` or `verification/signoff/` changes, no
ratified record is edited, and the choice is left to the operator in
[`spec/decision-records/0031`](../../spec/decision-records/0031-uvlo-override-gated-predriver.md).

## The variant

`klt/gen_requests.py` renders `klt/dut-gated.spice` from the committed
fragment (sha256 `1d44250367d95eaa935645036a80f682c2e31770f908b90b46b9cc7c26dcb83c`)
and refuses to run if the committed copy no longer matches. Four edits:

- The output stage's first inverter (`XMP1` 4.4 µm over `XMN1` 2.0 µm)
  becomes a two-input NAND of `IN_DRV` and `uvlo_ok`: `XMP1B`, a second
  4.4 µm `pfet_06v0` on `uvlo_ok`, in parallel with `XMP1`; `XMN1` 4.0 µm
  over `XMN1B` 4.0 µm in series, `IN_DRV` on the upper device and a new
  node `n1s` between them.
- `uvlo_ok`, the UVLO's second buffer output, leaves the `uvlo` cell as a
  fourth port and enters the output stage as a fifth.
- `MPD` goes from `m=800` to `m=8`.

With lockout asserted the NAND output is high whatever `IN_DRV` does; the
five inverters behind it turn `MP6` off and `MN6` on, and the output stage's
own 2200 µm pull-down drives `OUT` low instead of an 8000 µm clamp winning
against a 5000 µm pull-up that stays on.

**Sizing criterion.** The two parallel pfets keep the committed pull-up:
released, only the `IN_DRV` one conducts, so stage 1's rise is unchanged. The
two series nfets are each twice the committed nfet's width, the width at
which two equal series devices match its 2.0 µm of DC pull-down; the upper
device's body-effect loss is accepted and measured below. `MPD` at `m=8`
is a hold-off, not a clamp. It was chosen for two jobs: sink the output
stage's off-state leakage so `OUT` stays under the 0.5 V OUT-low proxy
(`sim/harness/uvlo_levels.py`), and bleed the 1 nF load to that proxy inside
the 500 ns response budget (`sim/harness/uvlo_limits.py`) should the chain
fail to discharge it. The second was first estimated from the committed
clamp's 0.29 Ω at `m=800` (issue #1208), measured with 4.5 V of gate drive
and 0.240 V at the drain. **That estimate does not hold at low rails**: the
stand-alone `mpd-bleed` bench (item 5) shows `m=8` misses the budget at 1.8 V of
gate drive.

## Benches

| Bench | Stimulus | Points | Rows |
|---|---|---|---|
| `hold-*-{vdrv1p0,vdrv2p0,vdrv3p0,vdrv4p0,lowline}` | The issue #1208 lockout-hold bench, imported unchanged from `gate-driver-core-drive-with-uvlo/klt/gen_lockout_hold_requests.py`: the IN-low and IN-high operating points and a 5 µs IN-high hold | 5 processes × 3 temperatures at each of 1.0, 2.0, 3.0, 4.0 V drive (3.3 V logic) and the item-5 low line, 2.97 / 4.50 V | Drive-rail current and power, load current, `OUT`, `lockout`, `uvlo_ok`; window averages and peaks |
| `ramp-*-{lowline,full}` | `VDD_DRV` ramped 0 → 4.5 → 0 V and 0 → 5.5 → 0 V with the logic rail present and `IN` high from t = 0, at 2 µs and 20 µs per edge (two steps of one request) | `ss`, `tt`, `ff` × 3 temperatures | `OUT` peak and level where the rail crosses 4.0 V / 4.5 V rising and falling, drive current there, ramp-up energy, the release instant, the time `OUT` is above 0.5 V, and the lockout-to-`OUT`-low delay on the way down |
| `response-*` | `VDD_DRV` raised over 1 µs, held to 2 µs, then stepped 6.0 → 1.8 V (the sign-off response levels) and 5.5 → 4.5 V (the low line) in 1 ns, `IN` high, 1 nF charged | 15 process × temperature corners | Response time from the rail crossing 3.6 V (deep) or 5.0 V (low line) to `OUT` below 0.5 V, against 500 ns; `OUT`, `lockout` and `uvlo_ok` before and after; the `uvlo_ok` falling instant; peak and final drive current |
| `mpd-bleed` | The variant's `XMPD` card alone, source and body grounded, gate held at the locked level, 1 nF precharged to 5.0 V (UIC) | Requested: 15 process × temperature corners (run: `ss`/−40 °C at 1.8 and 4.5 V only) at each of 1.0, 1.8, 2.0, 2.5, 3.0, 4.0, 4.5 V of gate drive | Time for `OUT` to fall below 0.5 V, against 500 ns; `OUT` at 500 ns and at 20 µs |
| `drive-*-<item-5 shard>` | The item-5 bench (`sim/gate-driver-core-drive-with-uvlo/klt/`): the 300 ns `IN` pulse into 1 nF, through `harness.klt_drive.schematic_request` so the §3 rows and bounds are the sign-off ones | The seven item-5 shards, 60 corners, both arms | The six §3 rows, the two UVLO probes, and ungraded extrema of `uvlo_ok` and `n1s` |

Mismatch is off, rails are ideal, and the transient tolerance is the harness
default `reltol=1e-4` throughout. The response bench raises the rail before
the step because the variant has no defined potential at `n1s` from a cold
operating point with `IN` high and the UVLO released; a transient started
there aborts. The ramp and response steps retarget `vsup_drv`'s PWL per step;
klt takes that vector in seconds, which the first submission got wrong and
which discarded its ramp and response envelopes.

Reproduce (single-unit shards stay local; the rest go to the fleet):

```bash
run_dir=sim/.work/uvlo-override
python3 sim/uvlo-override-study/klt/gen_requests.py "$run_dir"
cd "$run_dir"
klt sim --batch-set request-*.json --backend batch --wait-for-capacity 600 \
  --capacity-retries 3 --max-in-flight 8 -o run --format json --report-out aggregate.json
```

Envelopes are under `klt/envelopes/` (append-only), generated at `827fd779`:
one per request plus each `--batch-set` aggregate, which carries the job ids.
The `mpd-bleed` bench was added after review; its two single-corner envelopes
are dated 2026-12-25, at the commit their file names carry.
A fleet launch failure (EC2 describe-instances throttling, S3 reads) refused
several members of the first two sets; the refusals are recorded in
`aggregate-b` and `aggregate-c`, and the refused requests were resubmitted
(`aggregate-d`, `aggregate-e`). The committed low-line hold ran on its own.
Tool and model provenance is in every envelope: ngspice-47 on client and
worker, `gf180mcuD` at open_pdks `f6eeac7d…`, `sm141064.ngspice`
`sha256:f6f4a96e…` on both.

## Results

### 1. Lockout hold

The committed arm reproduces issue #1208: at `ss`, −40 °C, 2.97 / 4.50 V with
`IN` high it draws **0.82818 A** and `OUT` rests at **0.24043 V** (recorded
there: 0.82818332 A, 0.240425 V), with `lockout` at the rail.

Operating point with `IN` high at the 15 corners, by drive rail. "Locked" is
`lockout` within 1 mV of the rail; ranges span the locked points only, 49 of
the 75 in each arm:

| Drive rail | Locked corners | Committed: drive current | Committed: `OUT` | Gated: drive current | Gated: `OUT` |
|---|---:|---:|---:|---:|---:|
| 1.0 V | 15 | 67 µA – 22.1 mA | 0.30 – 77 mV | 1.15 – 1.77 µA | 4 – 71 nV |
| 2.0 V | 15 | 85 – 231 mA | 54 – 175 mV | 3.2 – 5.2 µA | 5 – 39 nV |
| 3.0 V | 12 | 248 – 586 mA | 115 – 280 mV | 5.4 – 8.5 µA | 7.6 – 26 nV |
| 4.0 V | 5 | 559 – 937 mA | 208 – 333 mV | 7.7 – 10.5 µA | 10 – 13 nV |
| 4.5 V (2.97 V logic) | 2 | 0.828 – 1.147 A | 0.240 – 0.334 V | 10.2 – 11.8 µA | 13 – 14 nV |

- **Worst locked-state current, committed: 1.147 A at `sf`, −40 °C,
  4.5 V** (`OUT` 0.334 V; the hold transient peaks at 1.190 A). The `ss`,
  −40 °C point issue #1208 named is 0.828 A. At 4.0 V `tt`/−40 °C and
  `sf`/27 °C are locked too; at 3.0 V so are twelve corners, so the
  contention is a property of every locked point, not of the low line alone.
- **Worst locked-state current, gated: 11.8 µA at `sf`, −40 °C, 4.5 V.**
  Each of the 49 locked points reads within 0.04 % of its `IN`-low current.
- **One low-`OUT` point outside that definition: `ss`, 125 °C, 4.0 V**, where
  `lockout` sits at 3.87 V, 0.13 V below that corner's falling trip, while
  `uvlo_ok` is near ground (19 µV gated) and `OUT` is low (80 nV). The gated
  arm draws **75.1 µA** there, equal to its `IN`-low current, so it is the
  UVLO's own quiescent current. The committed arm at the same point draws
  466 mA with `OUT` at 0.274 V: it is in contention there too.
- **Worst locked `OUT`, gated:** 2.5 µV over the whole hold transient
  (`sf`, −40 °C, 4.5 V), against 0.334 V committed. The gated transient's
  peak drive-rail current is 2.8 mA and its peak load current 18 µA, against
  1.19 A and 0.69 A.
- **The held output stays low.** With `IN` high the gated `OUT` is below
  0.1 µV at all 49 locked points and at the `ss`/125 °C point above. This
  does not bound the output stage's off-state leakage: `MN6` is on in
  parallel with `MPD`, so `OUT` alone cannot attribute the sinking to either.
  Nor was the bleed duty exercised in the full block (bench 3).
- **Released points mostly agree, with leakage-scale differences.** Where
  both arms release, `OUT` is at the rail in both and the `IN`-high current
  differs by up to **6.87 %** (`ff`, 125 °C, 3.0 V: 11.79 µA committed,
  10.98 µA gated). The larger differences are all at 125 °C and are under
  1.2 µA. The 3 % tolerance of item 4 applies to the §3 drive rows, not to
  these quiescent currents. At `ss`/27 °C and 4.5 V both operating points
  landed released: the rail lies between that corner's falling (4.35 V) and
  rising (4.73 V) trips, so the state there depends on history.

### 2. Ramps

`IN` high throughout. Levels where the rail crosses the probe on the way up:

| Corner, rate | Rail | Committed: `OUT` | Committed: drive current | Gated: `OUT` | Gated: drive current |
|---|---:|---:|---:|---:|---:|
| `ss` −40 °C, 2 µs | 4.5 V | 0.242 V | 0.828 A | 12 µV | 38 µA |
| `ss` −40 °C, 20 µs | 4.5 V | 0.242 V | 0.828 A | 12 µV | 13 µA |
| `ss` 27 °C, 2 µs | 4.5 V | 0.270 V | 0.706 A | 16 µV | 41 µA |
| `tt` −40 °C, 2 µs | 4.5 V | 0.876 V | **1.007 A** | 4.497 V (released) | 4.6 mA |
| `tt` −40 °C, 20 µs | 4.5 V | 4.500 V (released) | 0.29 mA | 4.500 V (released) | 0.22 mA |
| the other 12 corner and rate points (released) | 4.5 V | 4.485 – 4.500 V | 0.29 – 6.1 mA | 4.493 – 4.500 V | 0.22 – 3.7 mA |

Across all 18 full-ramp readings the committed current at the 4.5 V crossing
spans 0.29 mA to 1.007 A.

- At `ss`/−40 °C the ramp-up energy from the drive rail is **2.91 µJ
  (2 µs) and 24.6 µJ (20 µs) committed against 30 nJ and 30 nJ gated**.
- **The fast ramp is the committed arm's worst case.** At `tt`/−40 °C the
  rail reaches 4.5 V before the comparator has released (its `uvlo_ok`
  falls when the rail is at 4.40 V on that ramp, 37 ns earlier), so the
  pull-up has been driving the load into the still-asserted clamp: 1.007 A
  and `OUT` on its way through 0.876 V. The gated arm at the same instant
  has already released and charges the load through `MP6` alone: 4.6 mA.
  On the 20 µs ramp both arms release well before 4.5 V and read alike.
**The issue's own ramp, 0 → 4.5 V**, which the cold slow corners never
leave. `OUT` peak over the ramp-up, drive current where the rail crosses
4.0 V, time `OUT` spends above 0.5 V, and ramp-up energy:

| Corner, rate | Committed: `OUT` peak | Committed: current at 4.0 V | Committed: above 0.5 V | Committed: energy | Gated: `OUT` peak | Gated: current at 4.0 V | Gated: energy |
|---|---:|---:|---:|---:|---:|---:|---:|
| `ss` −40 °C, 2 µs | 1.546 V | 0.659 A | 169 ns | 1.77 µJ | 5.2 mV | 31 µA | 0.13 nJ |
| `ss` −40 °C, 20 µs | 1.263 V | 0.659 A | 646 ns | 17.7 µJ | 3.8 mV | 10 µA | 0.36 nJ |
| `ss` 27 °C, 2 µs | 1.468 V | 0.559 A | 180 ns | 1.51 µJ | 4.9 mV | 32 µA | 0.14 nJ |
| `ss` 27 °C, 20 µs | 1.175 V | 0.559 A | 687 ns | 15.1 µJ | 3.5 mV | 11 µA | 0.39 nJ |

The committed 1.263 V and the gated 3.8 mV at `ss`/−40 °C on the 20 µs ramp
reproduce the issue's scratch figures. The gated arm never takes `OUT`
above 0.5 V at those corners (`out_above_0p5_s` not reached) and draws
5,000 – 50,000× less energy. At the corners that release below 4.5 V both
arms end the ramp at the rail, as they should.

- **Rails too low for the comparator.** `lockout` reads the rail at 1.0 V at
  every corner in bench 1, so the comparator is alive there and both arms
  hold `OUT` low (committed through 67 µA – 22 mA of contention, gated
  through the chain). The committed peak above is the window before the
  comparator asserts on a ramp: `OUT` follows the rail through the level
  shifter and the chain until the clamp wins. In the gated arm `uvlo_ok`
  starts low, so the NAND holds the chain off from the first volt and the
  window does not open; its peak is the residue of the switching rail on a
  node the chain holds, under 6 mV.

### 3. Response time

Rail stepped with the 1 nF load charged, `IN` high. Time from the rail
crossing the trigger to `OUT` below 0.5 V:

| Corner | Committed, 6.0 → 1.8 V | Gated, 6.0 → 1.8 V | Committed, 5.5 → 4.5 V | Gated, 5.5 → 4.5 V |
|---|---:|---:|---:|---:|
| `tt` −40 °C | 171.5 ns | aborted | not locked | not locked |
| `tt` 27 °C | 164.5 ns | 84.2 ns | not locked | not locked |
| `tt` 125 °C | 157.7 ns | 75.3 ns | not locked | aborted |
| `ff` −40 °C | 129.4 ns | 76.9 ns | not locked | aborted |
| `ff` 27 °C | 123.4 ns | 69.9 ns | not locked | not locked |
| `ff` 125 °C | 122.5 ns | aborted | not locked | not locked |
| `ss` −40 °C | 240.8 ns | 119.3 ns | 91.1 ns | 51.4 ns |
| `ss` 27 °C | 233.9 ns | 106.2 ns | not locked | aborted |
| `ss` 125 °C | 225.7 ns | 93.2 ns | not locked | not locked |
| `fs` −40 °C | 170.9 ns | 89.4 ns | not locked | not locked |
| `fs` 27 °C | 164.6 ns | 80.0 ns | not locked | aborted |
| `fs` 125 °C | 160.3 ns | 73.6 ns | not locked | not locked |
| `sf` −40 °C | 177.7 ns | 99.2 ns | 155.4 ns | aborted |
| `sf` 27 °C | 171.1 ns | 88.8 ns | not locked | not locked |
| `sf` 125 °C | 165.0 ns | aborted | not locked | not locked |

"Aborted" and "not locked" are per step: a corner whose deep step aborted can
still have completed its low-line step (`ff` and `sf`, 125 °C, end that step
with `OUT` at 4.500 V, released).

- Where the gated arm completes, it is **faster** than the committed arm
  (70 – 119 ns against 123 – 241 ns on the deep step; 51 ns against 91 ns
  on the one low-line point that completed locked at `ss`/−40 °C), and its
  final `OUT` is under 150 nV in magnitude against 41 – 155 mV. The deep step
  leaves the rail at 1.8 V, where the chain and `MPD` both work at 1.8 V of
  gate drive. These times include `MN6`, so they **do not** show that `MPD`
  alone meets the budget (item 5: it does not).
- Most of the difference is in `uvlo_ok` itself. On completed deep steps it
  crosses 2.5 V 60 – 101 ns after step onset in the gated arm against
  94 – 174 ns in the committed arm; `OUT` then follows in about 8 – 22 ns
  gated and 25 – 76 ns committed. Why `uvlo_ok` moves sooner was not
  isolated. Both arms clear 500 ns at every point that produced a value.
- **The gated arm aborted 8 of its 30 response steps** (`timestep too small`,
  nodes `vimeas#branch` and `vsup_drv#branch`), none of them at the step:
  three during the deep step's power-on (1.20 – 1.90 µs, after the 1 µs ramp
  has reached 6 V) and five during the low-line step's power-on at 5.5 V. The
  committed arm completed all 30. The ramp bench shows the same thing at
  two points (`tt`/−40 °C at 21.6 µs and `tt`/125 °C at 24.8 µs, both in the
  slow step's 5.5 V plateau with `OUT` high) and two more on the 4.5 V ramp
  (`tt`/125 °C at 22.3 µs and `ff`/27 °C at 6.5 µs). The study counts these as
  12 of 33 gated ramp and response units against none committed. The cause
  was not isolated here: it is either the solver on a high-gain chain fed by
  a slowly settling `uvlo_ok`, or a real crowbar through `MP6` and `MN6` while
  that input sits between the rails, and the committed design has no
  equivalent exposure because an intermediate `lockout` only changes how hard
  `MPD` pulls. **This must be resolved before the mechanism is adopted.**

### 4. Released state: the §3 rows

Both arms ran the seven item-5 shards, 60 corners each. The committed arm
reproduces the October envelopes where they carry values (for example
`ipeak_source_a` 0.49944 A at `ss`/−40 °C/low line, against 0.49944 A in
`20261028-d7a2b69-klt-sim-nominal-ss-cold-low.json`). 58 corners produce
values in both arms; the two locked corners produce none in either.

| Row | Largest relative difference, gated against committed | At |
|---|---:|---|
| `trise_s` | 2.55 % (−0.12 ns of 4.67 ns) | `ff`, 125 °C, 6.0 V |
| `tfall_s` | 0.57 % (−0.04 ns of 7.56 ns) | `ss`, 125 °C, low line |
| `tpdlh_s` | 1.39 % (−0.04 ns of 3.11 ns) | `sf`, −40 °C, 6.0 V |
| `tpdhl_s` | 0.56 % (+0.03 ns of 4.86 ns) | `fs`, 125 °C, low line |
| `ipeak_source_a` | 1.06 % (+14 mA of 1.344 A) | `sf`, −40 °C, 5.0 V |
| `ipeak_sink_a` | 1.20 % (+11 mA of 0.949 A) | `ff`, 125 °C, 5.0 V |

**Stated tolerance: 3 % on every row at every released point.** The variant
meets it; every difference is in the table. At the two locked corners
(`ss` and `sf`, −40 °C, low line) the gated arm reads 1.0 – 1.6 µA of peak
source and sink current where the committed arm reads 0.499 / 0.595 A and
0.695 / 0.915 A. Those are the contention spikes decision record 0020
bounds; the variant has none, so its ≥ 0.45 A bound at `ss` fails by
construction.

**New gate nodes against the 6.0 V ceiling (ungraded extrema).** The
`UVLO_OK` gate is `uvlo_ok`, which peaks at **6.014 V** in the gated arm
(`ff`, 125 °C, 6.0 V rail) against 6.002 V in the committed arm, where the
same node exists inside the UVLO and was never probed: the NAND's gate load
moves the node 12 mV further above the ceiling at the stretch rail, the
class of excursion decision records 0006 and 0014 bound for `IN_DRV`
(≤ 10 mV). At the five nominal-rail points it stays under the rail. The
series node `n1s` swings 0.69 – 3.13 V and undershoots to **−140 mV**
(`sf`, 125 °C, 6.0 V rail; −97 mV at `tt`/−40 °C/low line) when `n1`
falls: a source-body forward bias on two `nfet_06v0` that the committed
stage does not have. Both are findings for the oxide record, not bounds.

### 5. Hold-off device

`MPD` at `m=8`, **which does not meet the bleed duty at 1.8 V of gate
drive**. The `XMPD` card alone at `ss`, −40 °C, source and body grounded,
1 nF precharged to 5.0 V, ideal gate:

| Gate drive | `OUT` below 0.5 V | `OUT` at 500 ns | Against 500 ns |
|---:|---:|---:|---|
| 4.5 V | 179 ns | 2.1 µV | meets |
| 1.8 V | **1.152 µs** | 2.96 V | **fails** |

These are two single-corner local runs
(`klt/envelopes/20261225-a2c54cdb-klt-sim-mpd-bleed-ss-cold-{1p8,4p5}.json`),
narrowed from the generated `request-mpd-bleed.json` to one corner and one
gate level (and a 60 s unit timeout). **The full sweep (15 corners × 7 gate
levels) was not run**: the fleet refused it at its instance cap. So no rail
range is claimed for `MPD` alone: the pass at 4.5 V holds for this corner
only, the failure at 1.8 V stands, and the crossover between them, the other
corners and the rails below 1.8 V are unmeasured. Meeting 500 ns at 1.8 V
would take roughly 2.3 times the width (about `m=19`, scaled from the time,
not simulated). The variant and every other envelope here stay at `m=8`.
Sizing `MPD` up to win against `MP6` would reintroduce the contention this
mechanism exists to remove; sizing for the bleed alone is far smaller.

### 6. Area

From `layout/gate_driver_core.provenance.json` (`placement`):
`x3_XMPD` occupies **15,315 µm²** of the 34,121 µm² the 35 placed devices
occupy, a single-row strip **1,026 µm** long. At `m=8` the strip is eight
fingers, about **10 µm × 15 µm = 155 µm²**: 15,160 µm², 44 % of the placed
device area, removed. The longest strip that remains is `x2_XMP6` at
**568 µm**, then `x2_XMN6` at 284 µm; the block's long axis would follow
those, and the outline (1,774 × 813 µm) would need re-planning around them,
since the Metal3 resistor escape the 800-finger fold forced
(`layout/README.md`, "Resistor network") exists because of `MPD`'s width.
The NAND adds two transistors and resizes one at the output stage's input,
under 110 µm² at the committed first-stage geometry, and `uvlo_ok` gains a route
to the output stage. None of this is laid out.

## What this does not cover

The schematic DUT only; no extraction, no mismatch, no package or supply
impedance, no self-heating. `MPD`'s stand-alone bleed assumes an ideal
asserted gate, not the `lockout` net. The gated arm's aborts are unexplained (bench
3). The NAND's sizing was not optimised and its body-effect loss appears
only as the §3 differences above. One committed ramp point
(`ff`/125 °C) graded `inconclusive` on its lockout-to-`OUT` delay because
`OUT` crossed 0.5 V before `lockout` rose on the way down. The low-line
response step locked only the two cold slow corners, as the trip table
says it should.

## Links

- Generator and committed variant: `klt/gen_requests.py`, `klt/dut-gated.spice`;
  test `sim/test_uvlo_override_requests.py`.
- Envelopes: `klt/envelopes/20261221-827fd779-klt-sim-*.json`, one per
  request and one aggregate per `--batch-set`.
- Lockout-hold bench and the committed arm's first measurement:
  `design/gate-driver-characterization.md` § "Drive-rail current while the
  UVLO clamp is asserted" (issue #1208).
- Trip thresholds used to choose the rail points:
  `sim/uvlo-trip-verification/klt/envelopes/20261028-d7a2b69-klt-sim-uvlo-trip.json`.
