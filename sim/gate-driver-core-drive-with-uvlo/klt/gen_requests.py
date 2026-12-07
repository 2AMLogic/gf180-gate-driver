#!/usr/bin/env python3
"""Emit the `klt sim` requests for T1 item 5 (issues #367, #376). Deterministic.

    python3 sim/gate-driver-core-drive-with-uvlo/klt/gen_requests.py

`measurements[].limits` is min/max only and applies to every corner of a request,
so the ratified exceptions are encoded by sharding each corner matrix into
product-shaped requests: the excepted corners get their own request carrying the
ratified bound, every other corner keeps the spec/gate-driver.md Sec.3 bound.
The union of the shards is exactly the original 45 nominal + 15 stretch corners.

Writes request-nominal-*.json (the +/-10 % tied-rail matrix, TARGET bounds) and
request-stretch-*.json (the 6 V stretch rail, STRETCH bounds for the rows that
have one). The drive bounds come from ../testbench/tb.json at the request's
tier, read through harness.testbench.effective_limits -- the resolver the
harness evaluator grades local results with, so a request and its record read
a check the same way (issue #733). Two decision records override a single
bound on their respective shards:

  * DR-0016: stretch ipeak_sink_a >= 0.85 A (not 1.0 A) at ss_125c and sf_125c
    (request-stretch-hot-slow.json).
  * DR-0020: nominal ipeak_source_a >= 0.45 A (not 0.5 A) at the ss / -40 C /
    low-line (2.97 V logic, 4.5 V drive) corner (request-nominal-ss-cold-low.json).

DR-0020 excepts only that source-current bound. Rise/fall/propagation at that
corner stay at Sec.3 and still error; that, and the sf / -40 C low-line corner,
have no ratified exception (issue #378).

The process axis and the engine/models/batch/options envelope are not defined
here: both come from sim/harness/klt_request.py, which derives the five MOS
corner bundles from the harness's own corners.CORNERS (issue #441). Only what
is specific to this testbench -- netlist, which of the shared UVLO probes it
samples, the sharded corner matrices -- lives in this file. Like the bounds,
the transient command is read from ../testbench/tb.json at generate time: its
one `analyses` `tran` line, the command the harness runs locally, becomes the
request's `analysis` through harness.klt_drive.transient_analysis (issue #761),
so a facet that edits its sweep length moves its requests with it.
sim/test_gen_requests.py pins that every generator still reproduces its
committed request bytes.
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))  # sim/, for the harness package
from harness import klt_request  # noqa: E402
from harness.klt_drive import (  # noqa: E402
    drive_measurement_rows,
    manifest,
    transient_analysis,
    uvlo_probes,
)
from harness.testbench import effective_limits  # noqa: E402


def measurements(tier, overrides, checks):
    if tier not in ("nominal", "stretch"):
        raise ValueError(f"Unknown drive tier: {tier}")
    rows = drive_measurement_rows()
    for row in rows:
        name = row["name"]
        limits = effective_limits(checks[name], stretch=tier == "stretch")
        limits.update(overrides.get(name, {}))
        if limits:
            row["limits"] = limits

    # UVLO end-to-end behaviour (decision record 0001 Decision 5): reported, not
    # graded -- the harness record scores these informational too, and the UVLO
    # trip points are an open finding (spec Sec.5, DR-0018), not a ratified bound.
    # The schematic requests sample lockout and OUT, not VDD_DRV.
    return rows + uvlo_probes("x3.lockout")[:2]


def pex_measurements(probes):
    """Keep probes usable on the flat extracted DUT and its attribution controls."""
    # The flat netlist cannot resolve schematic node names such as x3.lockout.
    return [probe for probe in probes if "x3." not in probe.get("spice", "")]


def request(processes, temps, vlogic, vdrv, tier, *, overrides=None):
    tb = manifest(HERE)
    return klt_request.envelope(
        "body.spice",
        {
            "process": klt_request.process_entries(processes),
            "temperature_c": temps,
            "supply_v": {"vsup_logic": vlogic, "vsup_drv": vdrv},
        },
        transient_analysis(tb),
        measurements(tier, overrides or {}, tb["checks"]),
    )


def main():
    # tied two-rail points: (vlogic, vdrv) low / nominal / high, as the harness ties them
    lo, mid, hi = ([2.97, 4.5], [3.3, 5.0], [3.63, 5.5])

    def write_shard(tier, shard, processes, temps, points, *, overrides=None):
        vlogic = [p[0] for p in points]
        vdrv = [p[1] for p in points]
        req = request(processes, temps, vlogic, vdrv, tier, overrides=overrides)
        (HERE / f"request-{tier}-{shard}.json").write_text(
            json.dumps(req, indent=2) + "\n"
        )

    all_temps = [-40.0, 27.0, 125.0]
    nominal_rails = [lo, mid, hi]
    stretch_rails = [[3.3, 6.0]]
    write_shard("nominal", "main", ["tt", "ff", "fs", "sf"], all_temps, nominal_rails)
    write_shard("nominal", "ss-warm-hot", ["ss"], [27.0, 125.0], nominal_rails)
    write_shard("nominal", "ss-cold-mid-high", ["ss"], [-40.0], [mid, hi])
    write_shard(
        "nominal",
        "ss-cold-low",
        ["ss"],
        [-40.0],
        [lo],
        overrides={"ipeak_source_a": {"min": 0.45}},  # DR-0020
    )
    write_shard("stretch", "main", ["tt", "ff", "fs"], all_temps, stretch_rails)
    write_shard("stretch", "slow-cold-mid", ["ss", "sf"], [-40.0, 27.0], stretch_rails)
    write_shard(
        "stretch",
        "hot-slow",
        ["ss", "sf"],
        [125.0],
        stretch_rails,
        overrides={"ipeak_sink_a": {"min": 0.85}},  # DR-0016
    )


if __name__ == "__main__":
    main()
