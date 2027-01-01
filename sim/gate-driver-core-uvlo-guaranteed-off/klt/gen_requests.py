#!/usr/bin/env python3
"""Emit the `klt sim` requests that probe the UVLO guaranteed-off window just
below 3.3 V in the assembled driver (issue #1196). Deterministic.

    python3 sim/gate-driver-core-uvlo-guaranteed-off/klt/gen_requests.py

Two requests over one circuit body, body-guaranteed-off.spice: the current
full schematic (design/netlist/gate_driver_core.spice, `x3` = uvlo included)
at fast/fast and 125 C -- the standalone sweep's lowest-threshold point
(sim/uvlo-trip-verification/records/20260826-013053-6299c36.md: falling
2.2307 V, rising 2.5034 V) -- with VDD_LOGIC at 3.30 V, IN held high and the
1 nF reference load. VDD_DRV is the quantity under test, so neither request
carries corners.supply_v (which only alters DC sources); the case axis is
corners.params over the deck's two supply-history parameters, ``v_start``
(the settled level a case opens at) and ``v_hold`` (the level it is then
ramped to and held). Every case is its own transient, so the two approaches
to a hold share no history beyond what the parameters state.

* request-guaranteed-off-below-window.json -- every hold below decision
  record 0001 Decision 4's guaranteed-off window floor: the known 2.0 V
  locked state held (2.0 -> 2.0), the 3.2 V hold approached from it
  (2.0 -> 3.2) and from the known released state (5.0 -> 3.2). Graded: lockout
  asserted (>= harness/uvlo_levels.py LOCKOUT_LEVEL_V) and OUT low
  (<= OUT_LOW_V) throughout the settled window -- the claim itself, nothing
  relaxed. A hold at or above the floor refuses generation before any write.
* request-guaranteed-off-released-control.json -- the known released state,
  5.0 V held (5.0 -> 5.0). Graded: lockout released (<= LOCKOUT_LEVEL_V) and
  OUT high with IN high (>= 90 % of the rail, the level the item-5 timing
  rows read as reached).

`klt sim` limits are min/max and apply to every corner of a request, so the
two grades are two requests; everything else is one definition. Both grade
the conditions they ran under (VDD_LOGIC and IN at 3.30 V) and that each
sampled state is settled (lockout and OUT static over the start window and
over the settled window), and both report the start samples, the lockout
level's crossings on the ramp (release on the way up, assert on the way
down -- an unreached crossing is data, not an error) and the hold samples
the record tabulates.

The levels, the window floor and the transient step are the shared
definitions -- harness/uvlo_levels.py, harness/uvlo_limits.py and
harness/uvlo_transient.py -- not re-typed; the process axis and the
engine/models/batch/options envelope come from harness/klt_request.py.
sim/test_gen_requests.py pins the committed request bytes.
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))  # sim/, for the harness package
from harness.klt_request import envelope, measurement, process_entries  # noqa: E402
from harness.klt_request import write_request  # noqa: E402
from harness.uvlo_levels import LOCKOUT_LEVEL_V, OUT_LOW_V  # noqa: E402
from harness.uvlo_limits import FALLING_RANGE  # noqa: E402
from harness.uvlo_transient import TRIP_STEP_S, find_at, spice_time, time_window  # noqa: E402

NETLIST = "body-guaranteed-off.spice"
BELOW_WINDOW = "below-window"
RELEASED_CONTROL = "released-control"

# The corner probed, named rather than swept: a counterexample at the
# lowest-threshold point settles a claim made for every corner.
PROCESS = "ff"
TEMP_C = 125.0

# DR-0001 Decision 4's guaranteed-off window floor, and the levels probed
# against it: the hold just under the floor, the existing full-block
# evidence's locked level and the nominal released rail. Cases are
# (v_start, v_hold) rows.
WINDOW_FLOOR_V = FALLING_RANGE[0]
HOLD_V = 3.2
LOCKED_V = 2.0
RELEASED_V = 5.0
BELOW_WINDOW_CASES = ((LOCKED_V, LOCKED_V), (LOCKED_V, HOLD_V), (RELEASED_V, HOLD_V))
RELEASED_CONTROL_CASES = ((RELEASED_V, RELEASED_V),)

# The logic rail and the IN level the probe runs under, and the band each is
# asserted to: a condition of the probe, not a spec bound.
VDD_LOGIC_V = 3.3
CONDITION_TOL_V = 1e-3
# OUT with IN high and the clamp released, as a fraction of the rail: the
# 90 % level the item-5 timing rows read as reached.
OUT_HIGH_FRAC = 0.9
# A node static to within this over a window is settled.
SETTLED_PP_MAX_V = 1e-3

# Where the requests look inside body-guaranteed-off.spice's own stimulus:
# the start window and sample inside the first plateau (to 20 us), the
# settled window and the hold sample after the latest ramp end (26 us) and
# before the 60 us stop, which is also the transient's.
START_WINDOW_S = (10e-6, 19e-6)
START_SAMPLE_S = START_WINDOW_S[1]
HOLD_WINDOW_S = (30e-6, 59e-6)
HOLD_SAMPLE_S = HOLD_WINDOW_S[1]
STOP_S = 60e-6

LOCKOUT = "v(x3.lockout)"


def _case_axis(cases: tuple[tuple[float, float], ...]) -> dict[str, list[float]]:
    return {
        "v_start": [start for start, _ in cases],
        "v_hold": [hold for _, hold in cases],
    }


def _measurements(*, released: bool) -> list[dict]:
    level = f"{LOCKOUT}={LOCKOUT_LEVEL_V:g}"
    condition = {
        "min": round(VDD_LOGIC_V - CONDITION_TOL_V, 9),
        "max": round(VDD_LOGIC_V + CONDITION_TOL_V, 9),
    }
    start = time_window(START_WINDOW_S)
    hold = time_window(HOLD_WINDOW_S)
    settled = {"max": SETTLED_PP_MAX_V}
    # Released, OUT follows IN high to the rail; locked out, the clamp holds
    # it low.
    out_bound_v = OUT_HIGH_FRAC * RELEASED_V if released else OUT_LOW_V

    def state(signal: str, node: str, high: bool, bound_v: float) -> list[dict]:
        # A node's two settled-window extrema, MIN then MAX. The one its
        # expected state bounds carries the grade -- MIN for a high, MAX for
        # a low -- so exactly one of the pair is graded, and one name spells
        # that row's suffix, its reduction and its limit key: no bound is
        # matched to its row by a second spelling of the row's name.
        rows = []
        for extremum, graded in (("min", high), ("max", not high)):
            grade = ({extremum: bound_v}, "uvlo") if graded else ()
            rows.append(
                measurement(
                    f"{signal}_hold_{extremum}",
                    f"{extremum.upper()} {node} {hold}",
                    "V",
                    *grade,
                )
            )
        return rows

    return [
        measurement("vlogic_at_hold_v", find_at("v(VDD_LOGIC)", HOLD_SAMPLE_S), "V", dict(condition)),
        measurement("vin_at_hold_v", find_at("v(IN)", HOLD_SAMPLE_S), "V", dict(condition)),
        measurement("vdrv_start_v", find_at("v(VDD_DRV)", START_SAMPLE_S), "V"),
        measurement("lockout_start_v", find_at(LOCKOUT, START_SAMPLE_S), "V"),
        measurement("out_start_v", find_at("v(OUT)", START_SAMPLE_S), "V"),
        measurement(
            "release_v", f"FIND v(VDD_DRV) WHEN {level} FALL=1", "V", on_unreached="null"
        ),
        measurement(
            "assert_v", f"FIND v(VDD_DRV) WHEN {level} RISE=1", "V", on_unreached="null"
        ),
        measurement(
            "lockout_start_pp", f"PP {LOCKOUT} {start}", "V", dict(settled)
        ),
        measurement("out_start_pp", f"PP v(OUT) {start}", "V", dict(settled)),
        *state("lockout", LOCKOUT, not released, LOCKOUT_LEVEL_V),
        measurement(
            "lockout_hold_pp", f"PP {LOCKOUT} {hold}", "V", dict(settled)
        ),
        *state("out", "v(OUT)", released, out_bound_v),
        measurement("out_hold_pp", f"PP v(OUT) {hold}", "V", dict(settled)),
        measurement("vdrv_hold_v", find_at("v(VDD_DRV)", HOLD_SAMPLE_S), "V"),
        measurement("lockout_hold_v", find_at(LOCKOUT, HOLD_SAMPLE_S), "V"),
        measurement("out_hold_v", find_at("v(OUT)", HOLD_SAMPLE_S), "V"),
    ]


def _request(cases: tuple[tuple[float, float], ...], *, released: bool) -> dict:
    corners = {
        "process": process_entries([PROCESS]),
        "temperature_c": [TEMP_C],
        "params": _case_axis(cases),
    }
    analysis = {"kind": "tran", "args": f"{TRIP_STEP_S * 1e9:g}n {spice_time(STOP_S)}"}
    return envelope(NETLIST, corners, analysis, _measurements(released=released))


def below_window() -> dict:
    above = sorted({hold for _, hold in BELOW_WINDOW_CASES if hold >= WINDOW_FLOOR_V})
    if above:
        raise SystemExit(
            "the below-window request parks at or above the guaranteed-off window "
            f"floor {WINDOW_FLOOR_V:g} V (harness/uvlo_limits.py FALLING_RANGE): "
            f"holds {above} V; its graded lockout rows would assert a claim "
            "these cases do not make"
        )
    return _request(BELOW_WINDOW_CASES, released=False)


def released_control() -> dict:
    return _request(RELEASED_CONTROL_CASES, released=True)


def main() -> None:
    write_request(HERE / f"request-guaranteed-off-{BELOW_WINDOW}.json", below_window())
    write_request(
        HERE / f"request-guaranteed-off-{RELEASED_CONTROL}.json", released_control()
    )


if __name__ == "__main__":
    main()
