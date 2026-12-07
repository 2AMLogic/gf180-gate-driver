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
importing run_uvlo_trip.py would. The response trigger is deliberately this
generator's own, not a shared level: see RESPONSE_TRIG_V.
sim/test_gen_requests.py asserts that this generator still reproduces its
committed request bytes, from a sandbox holding the harness package and this
script alone.
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))  # sim/, for the harness package
from harness.klt_uvlo import base  # noqa: E402
from harness.klt_uvlo import trip  # noqa: E402
from harness.uvlo_levels import OUT_LOW_V  # noqa: E402
from harness.uvlo_limits import RESPONSE_MAX_S  # noqa: E402

# Response time is timed from VDD_DRV crossing the ratified typical falling trip
# (3.6 V, DR-0001 Decision 4) to OUT reaching the shared OUT-low proxy. The
# harness times from each corner's own measured trip; over the 1 ns step edge the
# two differ by at most ~1 ns against a 500 ns bound, so the trigger stays here
# rather than in harness/uvlo_levels.py. (A literal: klt requires VAL to be a
# number.)
RESPONSE_TRIG_V = 3.6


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
