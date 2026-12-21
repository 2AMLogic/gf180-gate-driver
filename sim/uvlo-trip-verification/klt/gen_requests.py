#!/usr/bin/env python3
"""Emit the `klt sim` requests for the UVLO and drive_rail rows of T1 item 5
(issue #377). Deterministic.

    python3 sim/uvlo-trip-verification/klt/gen_requests.py

Writes request-trip.json, request-response.json (the 15 process x temperature
points of the harness record; VDD_DRV is itself the stimulus, so no supply_v
axis) and request-rail-nominal.json / request-rail-stretch.json (the applied
drive rail, as the same tied axis as the item-5 core-drive requests). Every
bound is the ratified one: spec/decision-records/0001 Decisions 4-5 for the
trip and response rows (harness/uvlo_limits.py's FALLING_RANGE, RISING_RANGE,
RESPONSE_MAX_S -- the same single definition ../run_uvlo_trip.py's verdicts
use, issue #727) and spec/gate-driver.md Sec.3 for the rail; nothing is
relaxed. Decision record 0018's false-trip finding is NOT encoded as an
exception: the corners it shows outside the ranges FAIL. Hysteresis has a
typical value only (0001 Decision 4), so it is reported ungraded.

sim/test_gen_requests.py asserts that this generator still reproduces its
committed request bytes, from a sandbox holding the harness package and this
script alone.
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))  # sim/, for the harness package
from harness.corners import DEFAULT_RAILS  # noqa: E402
from harness.corners import supply_points  # noqa: E402
from harness.klt_request import measurement  # noqa: E402
from harness.klt_request import write_request  # noqa: E402
from harness.klt_uvlo import base  # noqa: E402
from harness.klt_uvlo import trip  # noqa: E402
from harness.uvlo_levels import OUT_LOW_V  # noqa: E402
from harness.uvlo_limits import FALLING_TYP  # noqa: E402
from harness.uvlo_limits import RESPONSE_MAX_S  # noqa: E402
from harness.uvlo_transient import response_tran_args  # noqa: E402

# Response time is timed from VDD_DRV crossing the ratified typical falling trip
# (DR-0001 Decision 4, harness/uvlo_limits.py's FALLING_TYP, issue #809) to OUT
# reaching the shared OUT-low proxy. The harness times from each corner's own
# measured trip; over the 1 ns step edge the two differ by at most ~1 ns against
# a 500 ns bound, so the trigger choice stays here rather than in
# harness/uvlo_levels.py while its numeric value is shared with run_uvlo_trip.py
# through uvlo_limits.py.
RESPONSE_TRIG_V = FALLING_TYP


def response():
    meas = [
        measurement(
            "response_s",
            f"TRIG v(VDD_DRV) VAL={RESPONSE_TRIG_V:g} FALL=1 "
            f"TARG v(OUT) VAL={OUT_LOW_V:g} FALL=1",
            "s", {"max": RESPONSE_MAX_S}, "uvlo",
        )
    ]
    return base(
        "body-response.spice", {"kind": "tran", "args": response_tran_args()}, meas
    )


def rail(vdrv, limits):
    meas = [
        {
            "name": "drive_rail_v",
            "unit": "V",
            "spec_row": "drive_rail",
            "expr": "v(VDD_DRV)",
            "limits": limits,
        }
    ]
    return base("body-rail.spice", {"kind": "op", "args": ""}, meas, supply_v={"vsup_drv": vdrv})


def rail_requests():
    """The two drive-rail requests over the harness's own vdrv rail stimulus.

    The voltages swept are the named rail's (corners.DEFAULT_RAILS), so a
    change to the harness's drive-rail stimulus reaches the item-5 assertion
    (issue #766). The limits are not the harness's: they stay
    spec/gate-driver.md Sec.3's band, so a stimulus outside it FAILS rather
    than carrying the band along.
    """
    vdrv = next((entry for entry in DEFAULT_RAILS if entry.name == "vdrv"), None)
    if vdrv is None:
        raise SystemExit(
            "harness/corners.py defines no vdrv rail: the drive_rail rows sweep it"
        )
    if not vdrv.extra_v:
        raise SystemExit(
            "harness/corners.py gives the vdrv rail no stretch point (extra_v): "
            "request-rail-stretch.json has no rail voltage to assert"
        )
    return {
        # Sec.3: 5 V nominal, +/-10 % (DRM 14.1.2).
        "request-rail-nominal.json": rail(
            supply_points(vdrv.nominal_v, vdrv.tolerance), {"min": 4.5, "max": 5.5}
        ),
        # Sec.3: 6 V stretch, graded exact.
        "request-rail-stretch.json": rail(list(vdrv.extra_v), {"min": 6.0, "max": 6.0}),
    }


def main():
    reqs = {
        "request-trip.json": trip(),
        "request-response.json": response(),
        **rail_requests(),
    }
    for name, req in reqs.items():
        write_request(HERE / name, req)


if __name__ == "__main__":
    main()
