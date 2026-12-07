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

The process axis and the engine/models/batch/options envelope are not defined
here: both come from sim/harness/klt_request.py, shared with
../../gate-driver-core-drive-with-uvlo/klt/gen_requests.py and derived from the
harness's own corners.CORNERS (issue #441); the temperature axis is likewise
the harness's own corners.DEFAULT_TEMPERATURES_C (issue #745), the same
definition ../../run_uvlo_trip.py sweeps. The three trip/response bounds
likewise come from sim/harness/uvlo_limits.py -- constants-only, so importing
it drags no PDK, no klt and no ngspice into this PDK-free generator the way
importing run_uvlo_trip.py would -- and the klt-shaped `limits` dicts below
are derived from it, since klt wants plain numbers. The two levels the `.meas`
strings read at -- the lockout crossing and the OUT-low proxy -- likewise come
from sim/harness/uvlo_levels.py (issue #744), the same definition
../run_uvlo_trip.py's extractors cross at; the module-level names below stay
because the reference-study generator binds them (issue #624). The response
trigger is deliberately this generator's own, not a shared level: see
RESPONSE_TRIG_V. sim/test_gen_requests.py asserts that this generator still
reproduces its committed request bytes. The trip request itself is shared the
other way: ../../uvlo-reference-study/klt/gen_startup_requests.py loads this
file by path and re-emits trip() over each candidate's body (issue #624).
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))  # sim/, for the harness package
from harness import klt_request  # noqa: E402
from harness.corners import DEFAULT_TEMPERATURES_C  # noqa: E402
from harness.uvlo_levels import LOCKOUT_LEVEL_V  # noqa: E402
from harness.uvlo_levels import OUT_LOW_V  # noqa: E402
from harness.uvlo_limits import FALLING_RANGE  # noqa: E402
from harness.uvlo_limits import RESPONSE_MAX_S  # noqa: E402
from harness.uvlo_limits import RISING_RANGE  # noqa: E402

# The harness's default temperature axis (issue #745), not a re-typed copy:
# the same definition ../../run_uvlo_trip.py sweeps, so the standalone and
# sign-off paths exercise one grid. A list because the committed requests
# carry it as a JSON array and the tests compare the two directly.
TEMPS = list(DEFAULT_TEMPERATURES_C)

# Response time is timed from VDD_DRV crossing the ratified typical falling trip
# (3.6 V, DR-0001 Decision 4) to OUT reaching the shared OUT-low proxy. The
# harness times from each corner's own measured trip; over the 1 ns step edge the
# two differ by at most ~1 ns against a 500 ns bound, so the trigger stays here
# rather than in harness/uvlo_levels.py. (A literal: klt requires VAL to be a
# number.)
RESPONSE_TRIG_V = 3.6
# DR-0001 Decision 4 corner ranges, as the graded `limits` dicts of the trip
# request, derived from harness/uvlo_limits.py's FALLING_RANGE / RISING_RANGE
# (issue #727). Kept module-level: the reference-study generator reads the
# falling floor off FALLING_LIMITS (issue #624).
FALLING_LIMITS = {"min": FALLING_RANGE[0], "max": FALLING_RANGE[1]}
RISING_LIMITS = {"min": RISING_RANGE[0], "max": RISING_RANGE[1]}


def base(netlist, analysis, measurements, supply_v=None):
    corners = {
        "process": klt_request.process_entries(),
        "temperature_c": TEMPS,
    }
    if supply_v:
        corners["supply_v"] = supply_v
    return klt_request.envelope(netlist, corners, analysis, measurements)


def trip(netlist="body-trip.spice"):
    """The hysteresis-ramp request over ``netlist`` (the sign-off UVLO DUT by
    default; the reference-study generator passes each candidate's body)."""
    lvl = f"v(lockout)={LOCKOUT_LEVEL_V:g}"
    meas = [
        {
            "name": "falling_trip_v",
            "unit": "V",
            "spec_row": "uvlo",
            # lockout rises through the level on the way down, after the 20 us peak
            "spice": f".meas tran falling_trip_v FIND v(VDD_DRV) WHEN {lvl} RISE=1 TD=20u",
            "limits": dict(FALLING_LIMITS),
        },
        {
            "name": "rising_trip_v",
            "unit": "V",
            "spec_row": "uvlo",
            # lockout falls through the level as VDD_DRV climbs past the release point
            "spice": f".meas tran rising_trip_v FIND v(VDD_DRV) WHEN {lvl} FALL=1",
            "limits": dict(RISING_LIMITS),
        },
        # Reported, not graded: 0001 Decision 4 gives hysteresis a typical value
        # (300 mV) and no ratified worst-case range.
        {
            "name": "hysteresis_v",
            "unit": "V",
            "spice": ".meas tran hysteresis_v PARAM='rising_trip_v-falling_trip_v'",
        },
    ]
    return base(netlist, {"kind": "tran", "args": "10n 40u"}, meas)


def response():
    meas = [
        {
            "name": "response_s",
            "unit": "s",
            "spec_row": "uvlo",
            "spice": (
                f".meas tran response_s TRIG v(VDD_DRV) VAL={RESPONSE_TRIG_V:g} FALL=1 "
                f"TARG v(OUT) VAL={OUT_LOW_V:g} FALL=1"
            ),
            "limits": {"max": RESPONSE_MAX_S},
        }
    ]
    return base("body-response.spice", {"kind": "tran", "args": "0.05n 2000n"}, meas)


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


def main():
    reqs = {
        "request-trip.json": trip(),
        "request-response.json": response(),
        # Sec.3: 5 V nominal, +/-10 % (DRM 14.1.2); 6 V stretch.
        "request-rail-nominal.json": rail([4.5, 5.0, 5.5], {"min": 4.5, "max": 5.5}),
        "request-rail-stretch.json": rail([6.0], {"min": 6.0, "max": 6.0}),
    }
    for name, req in reqs.items():
        (HERE / name).write_text(json.dumps(req, indent=2) + "\n")


if __name__ == "__main__":
    main()
