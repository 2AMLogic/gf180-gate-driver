# Rail history of the drive rail (issue #1227, 2026-12-22)

The item-5 drive bench applies the drive rail as a flat DC source, so every
graded run starts with the rail already at its grid value. The UVLO has
hysteresis, so where a grid rail lies between a corner's falling and rising
trip the lockout both asserted and released are valid solutions and the
operating-point solve picks one. This directory holds the same bench run
with a rail history: the drive rail is ramped to its grid value, from 0 V
and from the 6.0 V stretch rail, held, and only then does IN move. It is a
measurement beside the graded requests: no row here declares a bound, and
no envelope below is cited by the sign-off manifest.

## Method

[`gen_rail_history_requests.py`](gen_rail_history_requests.py) renders the
item-5 deck (`../body.spice`) with three stimulus cards changed, and writes
every request and body here deterministically. `vsup_drv` keeps the swept
grid value on `VDD_SET`; a behavioural source makes `VDD_DRV` follow it
through a unit ramp, the scaling the deck already uses for IN, so one body
serves every grid point. The rail starts at the approach's voltage, reaches
the grid value 2 µs later and holds for 2 µs; IN then runs the deck's own
pulse. The transient is `tran 0.1n <hold end + 700n> <hold end>`: stepped
at the graded 0.1 ns throughout, reporting from the end of the hold, so the
700 ns window is the graded bench's shifted in time and the approach stays
out of the saved vectors. The file-scope `.meas` cards carry literal times,
so the eight graded cards are shifted by the same amount and otherwise
unchanged. Two probes are added: the lockout node 10 ns before IN first
moves, and `VDD_DRV` at the graded sample time. The logic rail stays flat.

A crossing the locked output never makes is reported as data
(`on_unreached: "null"`, "Absent" in the tables), not as an error.

The history is a transient, not a chain of operating points: `alter` + `op`
on the regenerative latch leaves non-converged node voltages (the failure
that sent the standalone trip sweep to a ramp). Which state the latch holds
at the end of the approach is set by the rail's final value against the
static trips; the ramp rate decides only how long the settle takes, which
is why the lockout is read before IN moves and why each leg has a rate
control. A first extracted-leg attempt with a 200 ns ramp and 300 ns hold
left the clamp gate at 0.18 V and 0.12 V at the two between-trips points,
a node still settling, and was discarded for the approach above.

| Request | DUT | Corners | Approach |
|---|---|---|---|
| `request-from-zero.json`, `request-from-stretch.json` | schematic | nominal 45-point grid | 2 µs ramp, 2 µs hold |
| `request-slow-from-zero.json`, `request-slow-from-stretch.json` | schematic | `ss`, −40 and 27 °C, 2.97/4.50 and 3.30/5.00 V | 100 µs ramp, 2 µs hold |
| `request-extracted-{from-zero,from-stretch}-{point}.json` | December extraction | four points, one unit each | 2 µs ramp, 2 µs hold |
| `request-extracted-slow-from-zero-{point}.json` | December extraction | the two between-trips points | 10 µs ramp, 2 µs hold |

The four extracted points are the two the standalone trip table puts between
a corner's trips (`ss`, 27 °C at 4.50 V: 4.352 / 4.726 V; `ss`, −40 °C at
5.00 V: 4.737 / 5.115 V) and, at each of their process and temperature, one
point both approaches leave released (3.30 / 5.00 V and 3.63 / 5.50 V).
The extracted requests name `extracted/body-*.spice`, which only
`--extracted` stages; the staged directory is not committed.

Reproduce (2026-12-22; the generator ran at `bd7f8ee` for the schematic set
and `2d70082` for the extracted set). The extracted leg takes the December
GDS, which main no longer carries as `layout/gate_driver_core.gds`, so it is
read out of git first. A replay writes its reports into a new directory
under `sim/.work/` and renders the tables from there; the committed envelopes
under `../envelopes/` are not written (`python3 tables.py` alone renders
those):

```bash
G=sim/gate-driver-core-drive-with-uvlo/klt
python3 $G/rail-history/gen_rail_history_requests.py
run_dir=$PWD/sim/.work/rail-history/$(date -u +%Y%m%dT%H%M%SZ)
reports=$run_dir/reports
mkdir -p "$run_dir/extracted" "$reports"
git show bd7f8ee:layout/gate_driver_core.gds > "$run_dir/gate_driver_core-15fa5b64.gds"
klt extract "$run_dir/gate_driver_core-15fa5b64.gds" --deck gf180mcu --top gate_driver_core \
  --pdk gf180mcuD --pins GND_DRV,GND_LOGIC,IN,OUT,VDD_DRV,VDD_LOGIC \
  --tie-declared-pins --parasitics -o "$run_dir/extracted/dut.spice" --format json \
  > "$run_dir/extraction.json"
python3 $G/rail-history/gen_rail_history_requests.py --extracted "$run_dir/extracted/dut.spice"
cd $G/rail-history
for r in from-zero from-stretch; do
  klt sim request-$r.json --backend batch --wait-for-capacity 600 --hosts 15 \
    -o "$run_dir/run-$r" --format json \
    --report-out "$reports/replay-klt-sim-rail-history-$r.json"
done
for r in slow-from-zero slow-from-stretch; do
  klt sim request-$r.json --backend batch --wait-for-capacity 600 --hosts 4 \
    -o "$run_dir/run-$r" --format json \
    --report-out "$reports/replay-klt-sim-rail-history-$r.json"
done
for r in request-extracted-*.json; do
  s=${r#request-}; s=${s%.json}
  klt sim "$r" --backend batch --wait-for-capacity 600 \
    -o "$run_dir/run-$s" --format json \
    --report-out "$reports/replay-klt-sim-rail-history-$s.json"
done
python3 tables.py --envelopes "$reports"
```

`from-stretch` lost one of its fifteen shards to an AWS `CreateFleet`
idempotency contention (`lost_shard`, three units unrun); the committed
envelope is the `--resume` of that run, which resubmitted the one shard and
collected all 45.

## Envelopes and batch jobs

All under `../envelopes/`, append-only, `aws-batch-fleet`, every unit
`pass` (no row declares a limit, so `pass` means the solve completed):

| Envelopes | Units | Batch jobs |
|---|---|---|
| `20261222-bd7f8ee-klt-sim-rail-history-from-zero.json`, `…-from-stretch.json` | 45 each, 15 shards | 15 jobs each: `environment.remote.job_ids` |
| `20261222-bd7f8ee-klt-sim-rail-history-slow-from-zero.json` | 4 | `klt-sim-ee872b23a0b6`, `klt-sim-204e63f6d94f`, `klt-sim-362ef0ab05bd`, `klt-sim-f7117c412eb2` |
| `20261222-bd7f8ee-klt-sim-rail-history-slow-from-stretch.json` | 4 | `klt-sim-c76e619ec8fe`, `klt-sim-45043f00bf57`, `klt-sim-b20f4cea9c26`, `klt-sim-2c100a5f9448` |
| `20261222-2d70082-klt-sim-rail-history-extracted-from-zero-ss-27c-low.json` | 1 | `klt-sim-56c34bf4321d` |
| `…-extracted-from-zero-ss-27c-mid.json` | 1 | `klt-sim-273fc960bb1e` |
| `…-extracted-from-zero-ss-m40c-mid.json` | 1 | `klt-sim-b55f99249145` |
| `…-extracted-from-zero-ss-m40c-high.json` | 1 | `klt-sim-005637f1af09` |
| `…-extracted-from-stretch-ss-27c-low.json` | 1 | `klt-sim-8d2431b07b5f` |
| `…-extracted-from-stretch-ss-27c-mid.json` | 1 | `klt-sim-e29615006164` |
| `…-extracted-from-stretch-ss-m40c-mid.json` | 1 | `klt-sim-8cdeea534850` |
| `…-extracted-from-stretch-ss-m40c-high.json` | 1 | `klt-sim-2722cdf55f9f` |
| `…-extracted-slow-from-zero-ss-27c-low.json` | 1 | `klt-sim-851efc311e23` |
| `…-extracted-slow-from-zero-ss-m40c-mid.json` | 1 | `klt-sim-252f2c2759cd` |

**Tools and models.** Client `klt` `0.10.11.dev103+gaeafef23df22`, KLayout
`0.30.14`, `ngspice-47` on client and worker, fleet runner `0.10.0`
(`runner_compatibility: "match"`), PDK `gf180mcuD` at `open_pdks
f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`, `sm141064.ngspice`
`sha256:f6f4a96e…` on both (`models_lib_comparison: "match"`). One warning
per envelope, `batch_ngspice_init_unverified`.

**Netlist closure (worker-verified).** Schematic: `body-from-zero.spice`
`0b8e6b78…`, `body-from-stretch.spice` `e42598fc…`, `body-slow-from-zero.spice`
`02eeeed0…`, `body-slow-from-stretch.spice` `b6b08fb6…`,
`design.ngspice` `7e222f05…` and `design/netlist/gate_driver_core.spice`
`1d442503…`. Extracted: the staged body (from 0 V `7e045320…`) and the
extracted DUT `b42a2a24…`.

**Which extraction.** The extracted leg is the GDS the December item-7
report extracted (`15fa5b645815…`, `layout/gate_driver_core.gds` as of
`bd7f8ee`), read here with KLayout 0.30.14 and `klt` 0.10.11 where that
report used KLayout 0.30.13 and `klt` 0.10.1.dev157: 2,044 devices and 295
nets as in December, sha256 `b42a2a24…` against December's `ef036a66…`, so
not the December netlist byte for byte. Main has since carried the
regenerated GDS `03ec0da6…` (#1198), whose own item-7 report reads the same
flat-rail state and values at the four points above; its rail history is
not measured here.

## Tables

Printed by [`tables.py`](tables.py) from the envelopes above, the four
item-5 nominal envelopes the sign-off manifest cites
(`20261028-d7a2b69-klt-sim-nominal-*.json`) and the December item-7 report.
Lockout above 1.0 V reads as the clamp asserted.

### Schematic grid: state

Nominal 45-point grid, lockout read before IN moves and 180 ns after IN rises. 
Points whose state depends on the approach: **2** of 45: `ss`, 27 °C, 2.970 / 4.500 V; `ss`, -40 °C, 3.300 / 5.000 V.

| Point | Rail (V) | Flat rail: lockout (V) | Flat rail: OUT (V) | From 0 V: lockout before IN (V) | From 0 V: lockout (V) | From 0 V: OUT (V) | From 6.0 V: lockout before IN (V) | From 6.0 V: lockout (V) | From 6.0 V: OUT (V) |
|---|---|---|---|---|---|---|---|---|---|
| `tt`, -40 °C | 2.970 / 4.500 | 0.0000 | 4.5000 | 0.0000 | 0.0000 | 4.5000 | 0.0000 | 0.0000 | 4.5000 |
| `tt`, 27 °C | 2.970 / 4.500 | 0.0000 | 4.5000 | 0.0000 | 0.0000 | 4.5000 | 0.0000 | 0.0000 | 4.5000 |
| `tt`, 125 °C | 2.970 / 4.500 | 0.0000 | 4.5000 | 0.0000 | 0.0000 | 4.5000 | 0.0000 | 0.0000 | 4.5000 |
| `tt`, -40 °C | 3.300 / 5.000 | 0.0000 | 5.0000 | 0.0000 | 0.0000 | 5.0000 | 0.0000 | 0.0000 | 5.0000 |
| `tt`, 27 °C | 3.300 / 5.000 | 0.0000 | 5.0000 | 0.0000 | 0.0000 | 5.0000 | 0.0000 | 0.0000 | 5.0000 |
| `tt`, 125 °C | 3.300 / 5.000 | 0.0000 | 5.0000 | 0.0000 | 0.0000 | 5.0000 | 0.0000 | 0.0000 | 5.0000 |
| `tt`, -40 °C | 3.630 / 5.500 | 0.0000 | 5.5000 | 0.0000 | 0.0000 | 5.5000 | 0.0000 | 0.0000 | 5.5000 |
| `tt`, 27 °C | 3.630 / 5.500 | 0.0000 | 5.5000 | 0.0000 | 0.0000 | 5.5000 | 0.0000 | 0.0000 | 5.5000 |
| `tt`, 125 °C | 3.630 / 5.500 | 0.0000 | 5.5000 | 0.0000 | 0.0000 | 5.5000 | 0.0000 | 0.0000 | 5.5000 |
| `ff`, -40 °C | 2.970 / 4.500 | 0.0000 | 4.5000 | 0.0000 | 0.0000 | 4.5000 | 0.0000 | 0.0000 | 4.5000 |
| `ff`, 27 °C | 2.970 / 4.500 | 0.0000 | 4.5000 | 0.0000 | 0.0000 | 4.5000 | 0.0000 | 0.0000 | 4.5000 |
| `ff`, 125 °C | 2.970 / 4.500 | 0.0000 | 4.5000 | 0.0000 | 0.0000 | 4.5000 | 0.0000 | 0.0000 | 4.5000 |
| `ff`, -40 °C | 3.300 / 5.000 | 0.0000 | 5.0000 | 0.0000 | 0.0000 | 5.0000 | 0.0000 | 0.0000 | 5.0000 |
| `ff`, 27 °C | 3.300 / 5.000 | 0.0000 | 5.0000 | 0.0000 | 0.0000 | 5.0000 | 0.0000 | 0.0000 | 5.0000 |
| `ff`, 125 °C | 3.300 / 5.000 | 0.0000 | 5.0000 | 0.0000 | 0.0000 | 5.0000 | 0.0000 | 0.0000 | 5.0000 |
| `ff`, -40 °C | 3.630 / 5.500 | 0.0000 | 5.5000 | 0.0000 | 0.0000 | 5.5000 | 0.0000 | 0.0000 | 5.5000 |
| `ff`, 27 °C | 3.630 / 5.500 | 0.0000 | 5.5000 | 0.0000 | 0.0000 | 5.5000 | 0.0000 | 0.0000 | 5.5000 |
| `ff`, 125 °C | 3.630 / 5.500 | 0.0000 | 5.5000 | 0.0000 | 0.0000 | 5.5000 | 0.0000 | 0.0000 | 5.5000 |
| `ss`, -40 °C | 2.970 / 4.500 | 4.5000 | 0.2404 | 4.5000 | 4.5000 | 0.2404 | 4.5000 | 4.5000 | 0.2404 |
| `ss`, 27 °C | 2.970 / 4.500 | 0.0456 | 4.5000 | 4.4989 | 4.4991 | 0.2681 | 0.0454 | 0.0456 | 4.5000 |
| `ss`, 125 °C | 2.970 / 4.500 | 0.0000 | 4.5000 | 0.0000 | 0.0000 | 4.5000 | 0.0000 | 0.0000 | 4.5000 |
| `ss`, -40 °C | 3.300 / 5.000 | 0.0000 | 5.0000 | 4.7281 | 4.7342 | 0.2867 | 0.0000 | 0.0000 | 5.0000 |
| `ss`, 27 °C | 3.300 / 5.000 | 0.0000 | 5.0000 | 0.0000 | 0.0000 | 5.0000 | 0.0000 | 0.0000 | 5.0000 |
| `ss`, 125 °C | 3.300 / 5.000 | 0.0000 | 5.0000 | 0.0000 | 0.0000 | 5.0000 | 0.0000 | 0.0000 | 5.0000 |
| `ss`, -40 °C | 3.630 / 5.500 | 0.0000 | 5.5000 | 0.0000 | 0.0000 | 5.5000 | 0.0000 | 0.0000 | 5.5000 |
| `ss`, 27 °C | 3.630 / 5.500 | 0.0000 | 5.5000 | 0.0000 | 0.0000 | 5.5000 | 0.0000 | 0.0000 | 5.5000 |
| `ss`, 125 °C | 3.630 / 5.500 | 0.0000 | 5.5000 | 0.0000 | 0.0000 | 5.5000 | 0.0000 | 0.0000 | 5.5000 |
| `fs`, -40 °C | 2.970 / 4.500 | 0.0000 | 4.5000 | 0.0000 | 0.0000 | 4.5000 | 0.0000 | 0.0000 | 4.5000 |
| `fs`, 27 °C | 2.970 / 4.500 | 0.0000 | 4.5000 | 0.0000 | 0.0000 | 4.5000 | 0.0000 | 0.0000 | 4.5000 |
| `fs`, 125 °C | 2.970 / 4.500 | 0.0000 | 4.5000 | 0.0000 | 0.0000 | 4.5000 | 0.0000 | 0.0000 | 4.5000 |
| `fs`, -40 °C | 3.300 / 5.000 | 0.0000 | 5.0000 | 0.0000 | 0.0000 | 5.0000 | 0.0000 | 0.0000 | 5.0000 |
| `fs`, 27 °C | 3.300 / 5.000 | 0.0000 | 5.0000 | 0.0000 | 0.0000 | 5.0000 | 0.0000 | 0.0000 | 5.0000 |
| `fs`, 125 °C | 3.300 / 5.000 | 0.0000 | 5.0000 | 0.0000 | 0.0000 | 5.0000 | 0.0000 | 0.0000 | 5.0000 |
| `fs`, -40 °C | 3.630 / 5.500 | 0.0000 | 5.5000 | 0.0000 | 0.0000 | 5.5000 | 0.0000 | 0.0000 | 5.5000 |
| `fs`, 27 °C | 3.630 / 5.500 | 0.0000 | 5.5000 | 0.0000 | 0.0000 | 5.5000 | 0.0000 | 0.0000 | 5.5000 |
| `fs`, 125 °C | 3.630 / 5.500 | 0.0000 | 5.5000 | 0.0000 | 0.0000 | 5.5000 | 0.0000 | 0.0000 | 5.5000 |
| `sf`, -40 °C | 2.970 / 4.500 | 4.5000 | 0.3337 | 4.5000 | 4.5000 | 0.3337 | 4.5000 | 4.5000 | 0.3337 |
| `sf`, 27 °C | 2.970 / 4.500 | 0.0000 | 4.5000 | 0.0000 | 0.0000 | 4.5000 | 0.0000 | 0.0000 | 4.5000 |
| `sf`, 125 °C | 2.970 / 4.500 | 0.0000 | 4.5000 | 0.0000 | 0.0000 | 4.5000 | 0.0000 | 0.0000 | 4.5000 |
| `sf`, -40 °C | 3.300 / 5.000 | 0.0000 | 5.0000 | 0.0000 | 0.0000 | 5.0000 | 0.0000 | 0.0000 | 5.0000 |
| `sf`, 27 °C | 3.300 / 5.000 | 0.0000 | 5.0000 | 0.0000 | 0.0000 | 5.0000 | 0.0000 | 0.0000 | 5.0000 |
| `sf`, 125 °C | 3.300 / 5.000 | 0.0000 | 5.0000 | 0.0000 | 0.0000 | 5.0000 | 0.0000 | 0.0000 | 5.0000 |
| `sf`, -40 °C | 3.630 / 5.500 | 0.0000 | 5.5000 | 0.0000 | 0.0000 | 5.5000 | 0.0000 | 0.0000 | 5.5000 |
| `sf`, 27 °C | 3.630 / 5.500 | 0.0000 | 5.5000 | 0.0000 | 0.0000 | 5.5000 | 0.0000 | 0.0000 | 5.5000 |
| `sf`, 125 °C | 3.630 / 5.500 | 0.0000 | 5.5000 | 0.0000 | 0.0000 | 5.5000 | 0.0000 | 0.0000 | 5.5000 |

### Schematic grid: drive and timing

Peak load current and crossings over the graded 700 ns window; the flat-rail columns are the item-5 envelopes the sign-off manifest cites.

| Point | Rail (V) | Flat rail: source / sink (A) | Flat rail: rise (ns) | Flat rail: fall (ns) | Flat rail: tPDLH (ns) | Flat rail: tPDHL (ns) | From 0 V: source / sink (A) | From 0 V: rise (ns) | From 0 V: fall (ns) | From 0 V: tPDLH (ns) | From 0 V: tPDHL (ns) | From 6.0 V: source / sink (A) | From 6.0 V: rise (ns) | From 6.0 V: fall (ns) | From 6.0 V: tPDLH (ns) | From 6.0 V: tPDHL (ns) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `tt`, -40 °C | 2.970 / 4.500 | 1.0083 / 0.9161 | 4.534 | 4.362 | 3.882 | 3.808 | 1.0063 / 0.9175 | 4.533 | 4.362 | 3.882 | 3.808 | 1.0065 / 0.9157 | 4.533 | 4.362 | 3.882 | 3.808 |
| `tt`, 27 °C | 2.970 / 4.500 | 0.8713 / 0.8200 | 5.486 | 5.070 | 4.542 | 4.321 | 0.8693 / 0.8231 | 5.486 | 5.069 | 4.542 | 4.321 | 0.8734 / 0.8233 | 5.486 | 5.069 | 4.542 | 4.321 |
| `tt`, 125 °C | 2.970 / 4.500 | 0.7393 / 0.6954 | 6.748 | 6.274 | 5.448 | 5.136 | 0.7393 / 0.6954 | 6.748 | 6.274 | 5.448 | 5.136 | 0.7393 / 0.6954 | 6.748 | 6.274 | 5.448 | 5.136 |
| `tt`, -40 °C | 3.300 / 5.000 | 1.2063 / 1.0779 | 4.214 | 4.144 | 3.617 | 3.593 | 1.2074 / 1.0779 | 4.214 | 4.144 | 3.617 | 3.593 | 1.2145 / 1.0774 | 4.214 | 4.144 | 3.617 | 3.593 |
| `tt`, 27 °C | 3.300 / 5.000 | 1.0487 / 0.9542 | 5.074 | 4.816 | 4.209 | 4.070 | 1.0450 / 0.9591 | 5.073 | 4.816 | 4.209 | 4.070 | 1.0446 / 0.9572 | 5.074 | 4.816 | 4.209 | 4.070 |
| `tt`, 125 °C | 3.300 / 5.000 | 0.8943 / 0.8131 | 6.198 | 5.968 | 5.018 | 4.834 | 0.8944 / 0.8145 | 6.198 | 5.968 | 5.018 | 4.834 | 0.8944 / 0.8131 | 6.198 | 5.968 | 5.018 | 4.834 |
| `tt`, -40 °C | 3.630 / 5.500 | 1.4103 / 1.2213 | 3.970 | 3.982 | 3.419 | 3.429 | 1.4075 / 1.2216 | 3.970 | 3.982 | 3.419 | 3.429 | 1.4117 / 1.2216 | 3.970 | 3.982 | 3.419 | 3.429 |
| `tt`, 27 °C | 3.630 / 5.500 | 1.2284 / 1.0943 | 4.754 | 4.629 | 3.957 | 3.880 | 1.2284 / 1.0940 | 4.754 | 4.629 | 3.957 | 3.880 | 1.2283 / 1.0929 | 4.754 | 4.629 | 3.957 | 3.880 |
| `tt`, 125 °C | 3.630 / 5.500 | 1.0609 / 0.9247 | 5.767 | 5.744 | 4.684 | 4.604 | 1.0621 / 0.9280 | 5.766 | 5.744 | 4.684 | 4.604 | 1.0623 / 0.9280 | 5.766 | 5.744 | 4.684 | 4.604 |
| `ff`, -40 °C | 2.970 / 4.500 | 1.2019 / 1.1132 | 3.832 | 3.675 | 3.213 | 3.140 | 1.2019 / 1.1133 | 3.832 | 3.675 | 3.213 | 3.140 | 1.2019 / 1.1132 | 3.832 | 3.675 | 3.213 | 3.140 |
| `ff`, 27 °C | 2.970 / 4.500 | 1.0487 / 0.9806 | 4.607 | 4.304 | 3.732 | 3.576 | 1.0489 / 0.9799 | 4.607 | 4.304 | 3.732 | 3.576 | 1.0490 / 0.9859 | 4.607 | 4.305 | 3.732 | 3.576 |
| `ff`, 125 °C | 2.970 / 4.500 | 0.9011 / 0.8252 | 5.635 | 5.369 | 4.443 | 4.270 | 0.9012 / 0.8261 | 5.635 | 5.369 | 4.443 | 4.270 | 0.9012 / 0.8261 | 5.635 | 5.369 | 4.443 | 4.270 |
| `ff`, -40 °C | 3.300 / 5.000 | 1.4232 / 1.2739 | 3.598 | 3.516 | 3.028 | 2.987 | 1.4232 / 1.2739 | 3.598 | 3.516 | 3.028 | 2.987 | 1.4232 / 1.2739 | 3.598 | 3.516 | 3.028 | 2.987 |
| `ff`, 27 °C | 3.300 / 5.000 | 1.2469 / 1.1323 | 4.303 | 4.123 | 3.497 | 3.398 | 1.2469 / 1.1323 | 4.303 | 4.123 | 3.497 | 3.398 | 1.2469 / 1.1323 | 4.303 | 4.123 | 3.497 | 3.398 |
| `ff`, 125 °C | 3.300 / 5.000 | 1.0846 / 0.9488 | 5.232 | 5.152 | 4.134 | 4.056 | 1.0844 / 0.9554 | 5.232 | 5.153 | 4.134 | 4.056 | 1.0844 / 0.9554 | 5.232 | 5.153 | 4.134 | 4.056 |
| `ff`, -40 °C | 3.630 / 5.500 | 1.6527 / 1.4523 | 3.417 | 3.399 | 2.887 | 2.869 | 1.6454 / 1.4522 | 3.417 | 3.399 | 2.887 | 2.869 | 1.6526 / 1.4523 | 3.417 | 3.399 | 2.887 | 2.869 |
| `ff`, 27 °C | 3.630 / 5.500 | 1.4568 / 1.2873 | 4.069 | 3.991 | 3.318 | 3.263 | 1.4567 / 1.2867 | 4.069 | 3.991 | 3.317 | 3.263 | 1.4568 / 1.2873 | 4.069 | 3.991 | 3.318 | 3.263 |
| `ff`, 125 °C | 3.630 / 5.500 | 1.2745 / 1.0816 | 4.918 | 4.998 | 3.892 | 3.893 | 1.2744 / 1.0816 | 4.917 | 4.998 | 3.891 | 3.893 | 1.2744 / 1.0816 | 4.917 | 4.998 | 3.891 | 3.893 |
| `ss`, -40 °C | 2.970 / 4.500 | 0.4994 / 0.5951 | Absent | Absent | Absent | Absent | 0.4965 / 0.5915 | Absent | Absent | Absent | Absent | 0.4949 / 0.5952 | Absent | Absent | Absent | Absent |
| `ss`, 27 °C | 2.970 / 4.500 | 0.6963 / 0.6622 | 6.755 | 6.182 | 5.763 | 5.434 | 0.4321 / 0.5148 | Absent | Absent | Absent | Absent | 0.6954 / 0.6665 | 6.754 | 6.181 | 5.763 | 5.434 |
| `ss`, 125 °C | 2.970 / 4.500 | 0.5826 / 0.5734 | 8.385 | 7.555 | 6.970 | 6.404 | 0.5818 / 0.5742 | 8.385 | 7.555 | 6.970 | 6.404 | 0.5818 / 0.5742 | 8.385 | 7.555 | 6.970 | 6.404 |
| `ss`, -40 °C | 3.300 / 5.000 | 0.9908 / 0.8572 | 5.087 | 5.092 | 4.501 | 4.521 | 0.6004 / 0.7387 | Absent | Absent | Absent | Absent | 0.9908 / 0.8572 | 5.087 | 5.092 | 4.501 | 4.521 |
| `ss`, 27 °C | 3.300 / 5.000 | 0.8530 / 0.7751 | 6.180 | 5.826 | 5.277 | 5.072 | 0.8529 / 0.7752 | 6.180 | 5.826 | 5.277 | 5.072 | 0.8530 / 0.7751 | 6.180 | 5.826 | 5.277 | 5.072 |
| `ss`, 125 °C | 3.300 / 5.000 | 0.7160 / 0.6728 | 7.625 | 7.120 | 6.347 | 5.965 | 0.7160 / 0.6728 | 7.625 | 7.120 | 6.347 | 5.965 | 0.7160 / 0.6728 | 7.625 | 7.120 | 6.347 | 5.965 |
| `ss`, -40 °C | 3.630 / 5.500 | 1.1693 / 0.9868 | 4.750 | 4.865 | 4.212 | 4.286 | 1.1694 / 0.9866 | 4.750 | 4.865 | 4.212 | 4.286 | 1.1694 / 0.9866 | 4.750 | 4.865 | 4.212 | 4.286 |
| `ss`, 27 °C | 3.630 / 5.500 | 1.0077 / 0.8924 | 5.740 | 5.562 | 4.911 | 4.799 | 1.0077 / 0.8924 | 5.740 | 5.562 | 4.911 | 4.799 | 1.0077 / 0.8922 | 5.740 | 5.562 | 4.911 | 4.799 |
| `ss`, 125 °C | 3.630 / 5.500 | 0.8551 / 0.7706 | 7.031 | 6.799 | 5.869 | 5.633 | 0.8551 / 0.7706 | 7.031 | 6.799 | 5.869 | 5.633 | 0.8551 / 0.7706 | 7.031 | 6.799 | 5.869 | 5.633 |
| `fs`, -40 °C | 2.970 / 4.500 | 0.8845 / 1.0417 | 5.144 | 3.864 | 4.206 | 3.565 | 0.8875 / 1.0404 | 5.144 | 3.864 | 4.206 | 3.565 | 0.8874 / 1.0415 | 5.144 | 3.864 | 4.206 | 3.565 |
| `fs`, 27 °C | 2.970 / 4.500 | 0.7564 / 0.9282 | 6.257 | 4.517 | 4.960 | 4.068 | 0.7556 / 0.9280 | 6.257 | 4.517 | 4.960 | 4.068 | 0.7569 / 0.9282 | 6.257 | 4.517 | 4.960 | 4.068 |
| `fs`, 125 °C | 2.970 / 4.500 | 0.6362 / 0.7863 | 7.750 | 5.621 | 5.992 | 4.859 | 0.6379 / 0.7863 | 7.750 | 5.621 | 5.992 | 4.859 | 0.6379 / 0.7863 | 7.750 | 5.621 | 5.992 | 4.859 |
| `fs`, -40 °C | 3.300 / 5.000 | 1.0650 / 1.2164 | 4.747 | 3.690 | 3.890 | 3.369 | 1.0701 / 1.2119 | 4.746 | 3.690 | 3.890 | 3.369 | 1.0649 / 1.2133 | 4.747 | 3.690 | 3.890 | 3.369 |
| `fs`, 27 °C | 3.300 / 5.000 | 0.9177 / 1.0743 | 5.746 | 4.316 | 4.564 | 3.839 | 0.9177 / 1.0743 | 5.746 | 4.316 | 4.564 | 3.839 | 0.9183 / 1.0743 | 5.746 | 4.316 | 4.564 | 3.839 |
| `fs`, 125 °C | 3.300 / 5.000 | 0.7772 / 0.9067 | 7.080 | 5.382 | 5.482 | 4.582 | 0.7784 / 0.9061 | 7.080 | 5.382 | 5.482 | 4.582 | 0.7784 / 0.9084 | 7.080 | 5.382 | 5.482 | 4.582 |
| `fs`, -40 °C | 3.630 / 5.500 | 1.2631 / 1.3871 | 4.445 | 3.562 | 3.655 | 3.220 | 1.2620 / 1.3872 | 4.445 | 3.562 | 3.654 | 3.220 | 1.2521 / 1.3868 | 4.445 | 3.562 | 3.654 | 3.220 |
| `fs`, 27 °C | 3.630 / 5.500 | 1.0846 / 1.2204 | 5.355 | 4.170 | 4.264 | 3.666 | 1.0850 / 1.2233 | 5.355 | 4.170 | 4.264 | 3.666 | 1.0841 / 1.2198 | 5.355 | 4.170 | 4.264 | 3.665 |
| `fs`, 125 °C | 3.630 / 5.500 | 0.9295 / 1.0271 | 6.561 | 5.210 | 5.088 | 4.372 | 0.9295 / 1.0271 | 6.561 | 5.210 | 5.088 | 4.372 | 0.9295 / 1.0271 | 6.561 | 5.210 | 5.088 | 4.372 |
| `sf`, -40 °C | 2.970 / 4.500 | 0.6945 / 0.9147 | Absent | Absent | Absent | Absent | 0.6966 / 0.9146 | Absent | Absent | Absent | Absent | 0.6947 / 0.9146 | Absent | Absent | Absent | Absent |
| `sf`, 27 °C | 2.970 / 4.500 | 0.9889 / 0.7088 | 4.875 | 5.823 | 4.273 | 4.743 | 0.9872 / 0.7139 | 4.876 | 5.823 | 4.274 | 4.743 | 0.9872 / 0.7140 | 4.876 | 5.823 | 4.273 | 4.743 |
| `sf`, 125 °C | 2.970 / 4.500 | 0.8416 / 0.6103 | 5.958 | 7.148 | 5.089 | 5.593 | 0.8434 / 0.6100 | 5.958 | 7.148 | 5.090 | 5.593 | 0.8434 / 0.6100 | 5.958 | 7.148 | 5.090 | 5.593 |
| `sf`, -40 °C | 3.300 / 5.000 | 1.3441 / 0.9134 | 3.787 | 4.779 | 3.453 | 3.971 | 1.3527 / 0.9132 | 3.787 | 4.779 | 3.453 | 3.971 | 1.3486 / 0.9133 | 3.787 | 4.779 | 3.453 | 3.971 |
| `sf`, 27 °C | 3.300 / 5.000 | 1.1760 / 0.8350 | 4.537 | 5.499 | 3.985 | 4.455 | 1.1763 / 0.8350 | 4.537 | 5.499 | 3.985 | 4.455 | 1.1761 / 0.8350 | 4.537 | 5.499 | 3.985 | 4.455 |
| `sf`, 125 °C | 3.300 / 5.000 | 1.0166 / 0.7109 | 5.500 | 6.753 | 4.714 | 5.245 | 1.0153 / 0.7104 | 5.500 | 6.753 | 4.713 | 5.245 | 1.0149 / 0.7091 | 5.500 | 6.754 | 4.714 | 5.245 |
| `sf`, -40 °C | 3.630 / 5.500 | 1.5604 / 1.0586 | 3.588 | 4.573 | 3.280 | 3.781 | 1.5619 / 1.0587 | 3.587 | 4.573 | 3.281 | 3.781 | 1.5604 / 1.0587 | 3.588 | 4.573 | 3.280 | 3.781 |
| `sf`, 27 °C | 3.630 / 5.500 | 1.3765 / 0.9533 | 4.274 | 5.260 | 3.765 | 4.237 | 1.3763 / 0.9546 | 4.274 | 5.260 | 3.765 | 4.237 | 1.3760 / 0.9515 | 4.274 | 5.260 | 3.765 | 4.237 |
| `sf`, 125 °C | 3.630 / 5.500 | 1.1977 / 0.8144 | 5.136 | 6.463 | 4.420 | 4.981 | 1.1971 / 0.8145 | 5.136 | 6.463 | 4.420 | 4.981 | 1.1978 / 0.8144 | 5.136 | 6.463 | 4.420 | 4.981 |

### Extracted leg: state

December extraction, the same approach as the grid, with the schematic grid's row beside it.

| Point | Approach | December, flat rail: OUT (V) | lockout before IN (V) | lockout (V) | OUT (V) | Schematic: lockout (V) | Schematic: OUT (V) |
|---|---|---|---|---|---|---|---|
| `ss`, 27 °C, 2.970 / 4.500 V | from 0 V | 0.2789 | 4.2320 | 4.4061 | 0.2781 | 4.4991 | 0.2681 |
| `ss`, 27 °C, 2.970 / 4.500 V | from 6.0 V | 0.2789 | 0.0000 | 0.0000 | 4.5000 | 0.0456 | 4.5000 |
| `ss`, 27 °C, 3.300 / 5.000 V | from 0 V | 5.0000 | 0.0000 | 0.0000 | 5.0000 | 0.0000 | 5.0000 |
| `ss`, 27 °C, 3.300 / 5.000 V | from 6.0 V | 5.0000 | 0.0000 | 0.0000 | 5.0000 | 0.0000 | 5.0000 |
| `ss`, -40 °C, 3.300 / 5.000 V | from 0 V | 5.0000 | 0.4191 | 0.1349 | 5.0000 | 4.7342 | 0.2867 |
| `ss`, -40 °C, 3.300 / 5.000 V | from 6.0 V | 5.0000 | 0.0000 | 0.0000 | 5.0000 | 0.0000 | 5.0000 |
| `ss`, -40 °C, 3.630 / 5.500 V | from 0 V | 5.5000 | 0.0000 | 0.0000 | 5.5000 | 0.0000 | 5.5000 |
| `ss`, -40 °C, 3.630 / 5.500 V | from 6.0 V | 5.5000 | 0.0000 | 0.0000 | 5.5000 | 0.0000 | 5.5000 |

### Extracted leg: drive and timing

| Point | Approach | December, flat rail: source / sink (A) | December, flat rail: rise (ns) | December, flat rail: fall (ns) | December, flat rail: tPDLH (ns) | December, flat rail: tPDHL (ns) | source / sink (A) | rise (ns) | fall (ns) | tPDLH (ns) | tPDHL (ns) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `ss`, 27 °C, 2.970 / 4.500 V | from 0 V | 0.4138 / 0.4772 | Absent | Absent | Absent | Absent | 0.4254 / 0.4945 | Absent | Absent | Absent | Absent |
| `ss`, 27 °C, 2.970 / 4.500 V | from 6.0 V | 0.4138 / 0.4772 | Absent | Absent | Absent | Absent | 0.6957 / 0.6594 | 6.765 | 6.234 | 18.287 | 13.790 |
| `ss`, 27 °C, 3.300 / 5.000 V | from 0 V | 0.8469 / 0.7714 | 6.192 | 5.875 | 16.850 | 12.946 | 0.8494 / 0.7784 | 6.190 | 5.875 | 16.856 | 12.709 |
| `ss`, 27 °C, 3.300 / 5.000 V | from 6.0 V | 0.8469 / 0.7714 | 6.192 | 5.875 | 16.850 | 12.946 | 0.8493 / 0.7752 | 6.190 | 5.875 | 16.762 | 12.710 |
| `ss`, -40 °C, 3.300 / 5.000 V | from 0 V | 0.9892 / 0.8521 | 5.100 | 5.140 | 14.810 | 11.683 | 0.9913 / 0.8566 | 5.393 | 5.139 | 14.823 | 11.433 |
| `ss`, -40 °C, 3.300 / 5.000 V | from 6.0 V | 0.9892 / 0.8521 | 5.100 | 5.140 | 14.810 | 11.683 | 0.9909 / 0.8559 | 5.098 | 5.139 | 14.731 | 11.434 |
| `ss`, -40 °C, 3.630 / 5.500 V | from 0 V | 1.1650 / 0.9809 | 4.761 | 4.911 | 13.832 | 10.995 | 1.1666 / 0.9838 | 4.759 | 4.910 | 13.851 | 10.735 |
| `ss`, -40 °C, 3.630 / 5.500 V | from 6.0 V | 1.1650 / 0.9809 | 4.761 | 4.911 | 13.832 | 10.995 | 1.1708 / 0.9762 | 4.759 | 4.910 | 13.765 | 10.736 |

### Rate controls

Schematic, 100 µs ramp against the grid's 2 µs:

| Point | Approach | lockout before IN (V) | lockout (V) | OUT (V) | source / sink (A) | slower ramp: lockout before IN (V) | slower ramp: lockout (V) | slower ramp: OUT (V) | slower ramp: source / sink (A) |
|---|---|---|---|---|---|---|---|---|---|
| `ss`, -40 °C, 2.970 / 4.500 V | from 0 V | 4.5000 | 4.5000 | 0.2404 | 0.4965 / 0.5915 | 4.5000 | 4.5000 | 0.2404 | 0.4941 / 0.5966 |
| `ss`, -40 °C, 2.970 / 4.500 V | from 6.0 V | 4.5000 | 4.5000 | 0.2404 | 0.4949 / 0.5952 | 4.5000 | 4.5000 | 0.2404 | 0.4966 / 0.5915 |
| `ss`, 27 °C, 2.970 / 4.500 V | from 0 V | 4.4989 | 4.4991 | 0.2681 | 0.4321 / 0.5148 | 4.4989 | 4.4991 | 0.2681 | 0.4313 / 0.5148 |
| `ss`, 27 °C, 2.970 / 4.500 V | from 6.0 V | 0.0454 | 0.0456 | 4.5000 | 0.6954 / 0.6665 | 0.0454 | 0.0456 | 4.5000 | 0.6953 / 0.6665 |
| `ss`, -40 °C, 3.300 / 5.000 V | from 0 V | 4.7281 | 4.7342 | 0.2867 | 0.6004 / 0.7387 | 4.7281 | 4.7342 | 0.2867 | 0.6006 / 0.7379 |
| `ss`, -40 °C, 3.300 / 5.000 V | from 6.0 V | 0.0000 | 0.0000 | 5.0000 | 0.9908 / 0.8572 | 0.0000 | 0.0000 | 5.0000 | 0.9908 / 0.8572 |
| `ss`, 27 °C, 3.300 / 5.000 V | from 0 V | 0.0000 | 0.0000 | 5.0000 | 0.8529 / 0.7752 | 0.0000 | 0.0000 | 5.0000 | 0.8530 / 0.7751 |
| `ss`, 27 °C, 3.300 / 5.000 V | from 6.0 V | 0.0000 | 0.0000 | 5.0000 | 0.8530 / 0.7751 | 0.0000 | 0.0000 | 5.0000 | 0.8530 / 0.7751 |

Extracted, 10 µs ramp from 0 V against the 2 µs:

- `ss`, 27 °C, 2.970 / 4.500 V: lockout before IN 4.2320 → 4.2647 V, lockout 4.4061 → 4.4226 V, OUT 0.2781 → 0.2772 V, source / sink 0.4254 / 0.4945 → 0.4246 / 0.4935 A, rise / fall / tPDLH / tPDHL Absent / Absent / Absent / Absent → Absent / Absent / Absent / Absent ns (2 µs → 10 µs)
- `ss`, -40 °C, 3.300 / 5.000 V: lockout before IN 0.4191 → 0.4460 V, lockout 0.1349 → 0.1547 V, OUT 5.0000 → 5.0000 V, source / sink 0.9913 / 0.8566 → 0.9898 / 0.8566 A, rise / fall / tPDLH / tPDHL 5.393 / 5.139 / 14.823 / 11.433 → 5.496 / 5.139 / 14.826 / 11.433 ns (2 µs → 10 µs)

## Reading the tables

- **Two of the 45 grid points depend on the approach**, the two the
  standalone trip table predicts: `ss`, 27 °C at 2.97 / 4.50 V and `ss`,
  −40 °C at 3.30 / 5.00 V. Brought up from 0 V the driver is locked at four
  points (those two, `ss`, −40 °C at 2.97 / 4.50 V and `sf`, −40 °C at
  2.97 / 4.50 V); approached from 6.0 V it is locked at the last two only.
  `sf`, 27 °C at 4.50 V, 19 mV above its rising trip, is released from 0 V.
- **From 6.0 V the grid reproduces the committed flat-rail rows.** All
  45 points are in the flat-rail state, and over them the largest
  difference from the item-5 envelopes is 11 mA on a peak current, 5 µV on
  lockout and OUT and 1 ps on a crossing (`ss`, 27 °C at 2.97 / 4.50 V:
  0.6954 / 0.6665 A against 0.6963 / 0.6622 A, 6.754 / 6.181 / 5.763 /
  5.434 ns against 6.755 / 6.182 / 5.763 / 5.434 ns). The flat-rail solve
  lands on the state a rail coming down from above keeps, and the two
  item-5 passes the issue name are that state, not the one a power-up
  reaches. From 0 V the other 43 points stay within 9 mA of the flat-rail
  peaks.
- **From 0 V the two points read as the issue's scratch runs did**:
  `ss`, 27 °C at 4.50 V lockout 4.4991 V, OUT 0.2681 V, 0.4321 / 0.5148 A;
  `ss`, −40 °C at 5.00 V lockout 4.7342 V, OUT 0.2867 V, 0.6004 / 0.7387 A.
  No crossing is reached at either.
- **Rate.** A 100 µs ramp gives the same state as the 2 µs one at all four
  rate-control points from both approaches; over those eight pairs lockout
  and OUT agree to 1 µV and the crossings, where reached, to under 1 ps.
  The peak currents do not agree to the printed digits: the largest
  difference is 2.4 mA on source and 5.1 mA on sink, both at `ss`, −40 °C,
  2.97 / 4.50 V (from 0 V the sink peak is 0.5915 A at 2 µs and 0.5966 A at
  100 µs). On the extracted leg the 10 µs ramp from 0 V keeps both states:
  clamp gate 4.2647 V before IN and 4.4226 V with IN high, OUT 0.2772 V at
  `ss`, 27 °C, and 0.4460 V then 0.1547 V, OUT 5.0000 V at `ss`, −40 °C. Its
  readings move more than the schematic's: the clamp gate by up to 33 mV,
  the peaks by up to 1.5 mA, and at `ss`, −40 °C the rise time from 5.393 to
  5.496 ns.
- **The extracted leg settles more slowly than the schematic.** At the two
  between-trips points its clamp gate is still in an RC tail when IN moves:
  after the 0 V approach it reads 4.2320 V 10 ns before IN and 4.4061 V with
  IN high at `ss`, 27 °C, and 0.4191 V then 0.1349 V at `ss`, −40 °C. The
  direction is unambiguous and OUT agrees with it (0.2781 V clamped against
  5.0000 V released). Between the same two reads the schematic node moves
  0.1 mV and 6 mV at those points.
- **At `ss`, 27 °C, 2.97 / 4.50 V the two legs agree once the history is
  the same.** Both are locked from 0 V and released from 6.0 V. The
  extracted leg's 0 V approach is the December flat-rail reading: OUT
  0.2781 V against 0.2789 V, 0.4254 / 0.4945 A against 0.4138 / 0.4772 A,
  no crossing either way. The six item-7 rows at that corner (two current
  failures and four timing errors) are the present UVLO's lockout after a
  power-up. What remains between the legs with one history is 0.09 V on the
  clamp gate (4.4061 V against 4.4991 V), 10 mV on OUT (0.2781 V against
  0.2681 V) and 7 mA / 20 mA on the peaks (0.4254 / 0.4945 A against
  0.4321 / 0.5148 A).
- **At `ss`, −40 °C, 3.30 / 5.00 V they do not.** From 0 V the schematic is
  locked (lockout 4.7342 V, OUT 0.2867 V) and the extracted leg is released
  (clamp gate falling to 0.1349 V, OUT 5.0000 V, 0.9913 / 0.8566 A,
  5.393 / 5.139 / 14.823 / 11.433 ns). From 6.0 V both are released. The
  December flat-rail extracted row at this point (OUT 5.0000 V,
  0.9892 / 0.8521 A) is therefore the extracted leg's power-up state but
  not the schematic's.
- **Both controls agree** on the two legs from both approaches: `ss`,
  27 °C at 3.30 / 5.00 V and `ss`, −40 °C at 3.63 / 5.50 V are released,
  with peaks within 1 % and the rise and fall the December report carries
  to 3 ps.

## What this does not cover

One ramp shape on the grid (2 µs, 2 µs held), with the rate controls above
at four points on the schematic and two on the extracted leg; the nominal
grid only (the Challenge-rail grid has seven points between their trips and
the stretch grid none); ideal rails and the bench's 1 mΩ ground tie; and one
extraction of the December GDS, taken with newer tools than the item-7
report's and not repeated on the regenerated layout. Which state
items 5 and 7 should grade, and any amendment to decision records 0018 or
0022, are operator decisions this measurement informs and does not make.
