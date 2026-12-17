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

The UVLO corner envelope, the temperature axis and the trip request are not
defined here: all three come from sim/harness/klt_uvlo.py (issue #750), which
assembles the grid on sim/harness/klt_request.py (issue #441: the process axis
and the engine/models/batch/options envelope, derived from the harness's own
corners.CORNERS) over corners.DEFAULT_TEMPERATURES_C (issue #745, the same
definition ../run_uvlo_trip.py sweeps). ../../uvlo-reference-study/klt/
gen_startup_requests.py imports that module too and re-emits trip() over each
candidate's body (issue #624): neither generator loads the other, so this
script can move, or change what it imports, without breaking study
regeneration. The response row's OUT-low proxy is harness/uvlo_levels.py's
(issue #744), the same definition ../run_uvlo_trip.py's extractors read, and
its bound is harness/uvlo_limits.py's; both are constants-only, so importing
them drags no PDK, no klt and no ngspice into this PDK-free generator the way
importing run_uvlo_trip.py would. The `tran` step and stop of both transient
rows -- the trip request's through klt_uvlo.trip(), the response row's
directly -- are harness/uvlo_transient.py's (issue #768), the same arguments
../run_uvlo_trip.py's hysteresis and response decks run, so local
verification and sign-off share one resolution and end time. The response
trigger choice is deliberately this generator's own (fixed typical falling
trip vs. ../run_uvlo_trip.py's per-corner measured trip, so it is not a
shared measurement level in harness/uvlo_levels.py), while its numeric value
comes from harness/uvlo_limits.py's FALLING_TYP (issue #809): see
RESPONSE_TRIG_V. The response row is built by sim/harness/klt_request.py's
measurement() (issue #1016), as the trip rows are: its one name is its JSON
`name` and its own `.meas` label alike.

The rail rows' *stimulus* is the harness's; their *grading* is the spec's
(issue #766). This script typed the three nominal points and the stretch point
out beside the limits they are graded against, so a change to the harness's
drive-rail stimulus (corners.DEFAULT_RAILS's vdrv rail: its tolerance, its
opt-in extra_v) moved every request the #731 generators sweep the drive rail
over and left the item-5 assertion exercising its old voltages. The two rail
requests now take the named vdrv rail's nominal points through
corners.supply_points and its stretch values from its extra_v -- the
single-rail deck needs only vsup_drv, not the tied two-rail axis
harness/klt_drive.py renders -- while their limits stay spec/gate-driver.md
Sec.3's 4.5-5.5 V and exact 6.0 V: a harness stimulus outside the band still
FAILS instead of carrying the band along with it. A vdrv rail with no stretch
point fails generation rather than emitting a stretch request with an empty
axis.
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
