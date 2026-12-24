# `klt sim` requests for the UVLO guaranteed-off probe (issue #1196)

The current full schematic (`design/netlist/gate_driver_core.spice`, `x3` = uvlo
instantiated) at the standalone sweep's lowest-threshold corner -- fast/fast,
125 °C: falling 2.2307 V, rising 2.5034 V in
`sim/uvlo-trip-verification/records/20260826-013053-6299c36.md` -- with 3.30 V
logic, IN held high and the 1 nF reference load, probed just under decision
record 0001 Decision 4's guaranteed-off window (`VDD_DRV` < 3.3 V forces
lockout). The existing full-block evidence for that window is one voltage,
2.00 V (`sim/gate-driver-core-drive-with-uvlo/records/20260826-013206-6299c36.md`).

| File | What |
|---|---|
| `gen_requests.py` | Emits the two requests (deterministic). The case axis is `corners.params` over the deck's `v_start` / `v_hold`: every case is its own transient that opens at the DC operating point of its `v_start`, ramps to `v_hold` and holds. The lockout level and OUT-low proxy (`harness/uvlo_levels.py`), the 3.3 V window floor (`harness/uvlo_limits.py` `FALLING_RANGE`) and the transient step (`harness/uvlo_transient.py` `TRIP_STEP_S`) are the shared definitions, not re-typed; the process axis and the `engine`/`models`/`batch`/`options` envelope come from `harness/klt_request.py`. A below-window case parked at or above the floor refuses generation before any write. |
| `body-guaranteed-off.spice`, `design.ngspice` | Circuit body (includes `design/netlist/gate_driver_core.spice`) and the PDK `design.ngspice` it needs, copied so the batch worker can stage it. |
| `request-guaranteed-off-below-window.json` | `ff`, 125 °C, three cases `(v_start -> v_hold)`: `2.0 -> 2.0` (the known locked state), `2.0 -> 3.2` (the hold approached from below) and `5.0 -> 3.2` (approached from above). Graded: `lockout_hold_min` ≥ 1.5 V and `out_hold_max` ≤ 0.5 V over the settled window 30–59 µs -- the claim itself, nothing relaxed. |
| `request-guaranteed-off-released-control.json` | `ff`, 125 °C, one case `5.0 -> 5.0` (the known released state). Graded: `lockout_hold_max` ≤ 1.5 V and `out_hold_min` ≥ 4.5 V (90 % of the rail). |
| `envelopes/` | Committed `klt sim` reports (append-only): `20261221-efc46870-klt-sim-guaranteed-off-below-window.json`, `20261221-efc46870-klt-sim-guaranteed-off-released-control.json`. |

`klt sim` limits are min/max and apply to every corner of a request, so the
two grades are two requests; everything else is one definition. Both also
grade the conditions they ran under (`VDD_LOGIC` and IN at 3.30 V) and that
each sampled state is settled (`x3.lockout` and OUT peak-to-peak ≤ 1 mV over
the start window 10–19 µs and the settled window), and both report, ungraded:
the start samples at 19 µs, the `x3.lockout` level's crossings on the ramp
(`release_v` falling on the way up, `assert_v` rising on the way down; a case
whose ramp never crosses is `not_reached` data, not an error) and the hold
samples at 59 µs.

Reproduce from the repository root (batch fleet; the three-case request is
sharded so each job sits under the fleet's whole-job ceiling):

```bash
python3 sim/gate-driver-core-uvlo-guaranteed-off/klt/gen_requests.py
klt_dir=sim/gate-driver-core-uvlo-guaranteed-off/klt
mkdir -p sim/.work/guaranteed-off-run "$klt_dir/envelopes"
klt sim "$klt_dir/request-guaranteed-off-below-window.json" --backend batch --wait-for-capacity 600 \
  --hosts 3 -o sim/.work/guaranteed-off-run/below-window --format json \
  --report-out "$klt_dir/envelopes/<date>-<sha>-klt-sim-guaranteed-off-below-window.json"
klt sim "$klt_dir/request-guaranteed-off-released-control.json" --backend batch --wait-for-capacity 600 \
  -o sim/.work/guaranteed-off-run/released-control --format json \
  --report-out "$klt_dir/envelopes/<date>-<sha>-klt-sim-guaranteed-off-released-control.json"
```

The below-window request exits 3 when a case fails its grade -- on the
committed run that is the expected outcome, not a tool failure. The committed
envelopes name the `<date>-<sha>` of the tree they ran on (`efc46870`);
`klt sim --check envelopes/<file>` re-verifies each closure as `intact`.

Result and caveats: `../records/20261222-025859-274de936.md`
(it supersedes the interpretation in `20261221-202342-efc46870.md`). In one line: at
fast/fast, 125 °C the assembled driver is **not** locked out at
`VDD_DRV` = 3.20 V -- approached from 2.00 V or from 5.00 V, the clamp is
released and OUT sits at the rail -- while 2.00 V stays locked and 5.00 V
released, so the universal "< 3.3 V" window has a counterexample at one
corner. One corner and one probe voltage were run; the record states what
that does and does not establish.

[`sim/test_gen_requests.py`](../../test_gen_requests.py) re-runs the generator
in a temporary mirror of `sim/` and checks that it reproduces the two
committed request files byte for byte, and
[`sim/test_gen_requests_uvlo.py`](../../test_gen_requests_uvlo.py) holds the
cases, the two grades and the windows to the deck and to the shared
definitions.
