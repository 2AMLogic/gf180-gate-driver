# `klt sim` requests for the UVLO guaranteed-off closure test (issue #1387)

The test decision record 0036 defines for the guaranteed-off window of
decision record 0001 (Decision 4: `VDD_DRV` < 3.3 V forces lockout; Decision
5: `OUT` actively held low during lockout, whatever `IN`), on the assembled
driver (`design/netlist/gate_driver_core.spice`, `x3` = uvlo). The window is
not met today: at `ff`, 125 °C the driver is released with `OUT` at the rail
at 3.20 V (`../gate-driver-core-uvlo-guaranteed-off/records/20261222-025859-274de936.md`).

Two things separate this bench from the probe beside it:

- **`OUT` carries a stimulus.** A 100 kΩ resistor from `OUT` to a fixed 5.0 V
  source, beside the 1 nF reference load. A pull-down that is missing lets
  `OUT` rise; the discharged capacitor alone does not.
- **The graded quantity is the clamp itself.** The drain current of `XMPD`
  (`@m.x3.xmpd.m0[id]`), read at every instant of each graded window, beside
  `OUT`'s voltage. `XMP6` has its body at `VDD_DRV`, so its drain junction
  holds a connected but undriven `OUT` near a low rail, where a voltage limit
  alone does not separate the two states. The limit is the current the
  pull-up delivers into `OUT` at `OUT`'s low proxy: 45 µA.

| File | What |
|---|---|
| `gen_requests.py` | Renders the two staircase decks and emits the six requests (deterministic). The window edge, the lockout level, `OUT`'s low proxy and the trip step are the shared definitions (`harness/uvlo_limits.py`, `harness/uvlo_levels.py`, `harness/uvlo_transient.py`); the process and temperature axes and the logic rail's ±10 % points come from `harness/corners.py` and `harness/klt_drive.py`; the envelope from `harness/klt_request.py`. |
| `body-closure-staircase.spice` | Quasi-static staircase: every drive-domain node opens at a 0 V rail with the pull-up live; the rail climbs to 3.30 V in 100 mV steps at 1 V/ms, dwelling 500 µs on each, holds 1 ms on the 3.30 V bound and descends the same way to 0 V. `VDD_LOGIC` and `IN` are the request's `v_logic` case axis. |
| `body-closure-staircase-control.spice` | The negative control: the same deck and one card, a 0 V source on `x3.lockout`, which holds `XMPD` off and leaves every other device connected. |
| `body-closure-trip.spice` | The two trip legs at 0.3 V/µs; the case axis is `v_start`, `v_hold` and `v_logic`. |
| `request-closure-staircase.json`, `request-closure-staircase-control.json` | The staircase and its control: 15 process × temperature points × 3 logic rails, the same rows and limits in both. |
| `request-closure-trip-falling.json` | `5.00 → 3.30 V`: released at the settled start, lockout rising through 1.5 V at `VDD_DRV` ≥ 3.30 V on the way down, clamp current and `OUT` low at the hold. |
| `request-closure-trip-rising.json` | `2.00 → 3.30 V`: locked at the settled start, no release crossing below 3.30 V, clamp current and `OUT` low from the start through the hold. |
| `request-closure-demo-<corner>-dut.json`, `request-closure-demo-<corner>-control.json` | The staircase and its control at `ff`, 125 °C and at `tt`, 27 °C, `VDD_LOGIC` 3.30 V, one unit each: the committed demonstration. |
| `envelopes/` | Committed `klt sim` reports (append-only). |
| `records/` | Summary records (append-only). |

Reproduce from the repository root. The demonstration pair is one unit per
request and runs on the local engine; the four grid requests go to the batch
fleet:

```bash
python3 sim/gate-driver-core-uvlo-closure-test/klt/gen_requests.py
klt_dir=sim/gate-driver-core-uvlo-closure-test/klt
for name in demo-ff125c-dut demo-ff125c-control demo-tt27c-dut demo-tt27c-control; do
  klt sim "$klt_dir/request-closure-$name.json" --backend local \
    -o "sim/.work/closure-run/$name" --format json \
    --report-out "$klt_dir/envelopes/<date>-<sha>-klt-sim-closure-$name.json"
done
for name in staircase staircase-control trip-falling trip-rising; do
  klt sim "$klt_dir/request-closure-$name.json" --backend batch --wait-for-capacity 600 \
    -o "sim/.work/closure-run/$name" --format json \
    --report-out "$klt_dir/envelopes/<date>-<sha>-klt-sim-closure-$name.json"
done
```

The demonstration requests exit 3: the control fails the graded rows at both
corners, which is the result it exists for, and on today's netlist the DUT
fails them too: below the rail at which its pull-down takes over at `tt`,
27 °C, and from the clamp's release at 2.448 V upward at `ff`, 125 °C. Result and
what it establishes: `../records/`.

[`sim/test_gen_requests_closure.py`](../../test_gen_requests_closure.py)
holds the decks' stimulus, the control's one card, the graded rows and the
staircase's coverage to the generator.
