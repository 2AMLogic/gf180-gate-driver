#!/usr/bin/env python3
"""Emit the Challenge #5 rail `klt sim` requests for the RC-extracted block.
Deterministic.

    python3 sim/gate-driver-core-drive-with-uvlo-postlayout/klt/challenge5/gen_challenge5_requests.py

The requests beside ``../gen_requests.py`` cover the spec-rail grid (drive
rail 4.50 / 5.00 / 5.50 V, and 6 V stretch). The Chipalooza Challenge #5
brief states its timing rows on a different supply axis -- logic / drive
2.97 / 3.30, 3.30 / 4.15 and 3.63 / 5.00 V -- which had only ever been run
through the local harness, with timing thresholds placed inside each run's
own OUT swing. Two requests put that axis on the batch-fleet route, against
the same bench as the spec-rail RC record:

  * request-challenge5-rc.json: the 45-point Challenge grid (5 processes x 3
    temperatures x 3 tied rail pairs). It is ``harness.klt_drive.request``
    over ``../body-rc.spice`` at the nominal tier -- the measurement rows,
    bounds and transient command of ``../request-nominal-rc.json``, read from
    ``../../testbench/tb.json`` the same way -- built directly on the
    Challenge supply axis, passed as ``supply_override``. The timing rows
    are the rail-normalised 10 / 50 / 90 % crossings, so a point whose OUT never reaches a threshold reports no
    value; the three 200 ns probes (lockout, OUT, VDD_DRV) and ``vout_max_v``
    return a value at every point and say why.

  * request-challenge5-rc-crossings.json: a two-point check of those timing
    rows -- sf and tt at 27 C on the 3.30 / 4.15 V pair, the first a point
    the swing-relative bench scored while OUT stayed under 10 % of the rail,
    the second a switching control. Beside the same four timing cards it
    asks klt for the crossing times of the un-normalised ``v(IN)`` and
    ``v(OUT)`` at the same fractions of each point's own supplies. Those are
    interpolated from the saved waveform by klt, not by ngspice's ``.meas``,
    and are taken on the pins rather than on the monitors, so they check the
    cards instead of restating them. The timing cards carry
    ``on_unreached: "null"`` here: a threshold a completed solve never
    reaches is reported ``not_reached`` -- told apart from a failed solve --
    and is not graded.

The Challenge drive rail is the one decision record 0019 describes for the
harness runs: nominal 4.15 V with the tolerance that puts its low point on
3.30 V and its high point on 5.00 V, tied by index to the logic rail's
+/-10 % points (``harness.corners.tied_supply_grid``). The logic rail, the
process set and the temperatures are the harness defaults.
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
KLT_DIR = HERE.parent  # the facet's klt/ directory: body-rc.spice, ../testbench
sys.path.insert(0, str(HERE.parents[2]))  # sim/, for the harness package
from harness.corners import DEFAULT_RAILS, Rail, tied_supply_grid  # noqa: E402
from harness.klt_drive import (  # noqa: E402
    SUPPLY_KEYS,
    manifest,
    request,
    supply_v,
    uvlo_probes,
)
from harness.klt_request import process_entries, write_request  # noqa: E402

# The RC-extracted bench of the spec-rail requests, used as it stands: the
# envelope's netlist closure then pins the same body the spec-rail RC record
# ran, with the same extracted DUT behind its include.
BODY = "../body-rc.spice"

CHALLENGE_DRV_LOW_V = 3.30
CHALLENGE_DRV_NOMINAL_V = 4.15

# Low / nominal / high: 3.30 / 4.15 / 5.00 V.
CHALLENGE_RAILS = tuple(
    Rail(
        rail.name,
        CHALLENGE_DRV_NOMINAL_V,
        (CHALLENGE_DRV_NOMINAL_V - CHALLENGE_DRV_LOW_V) / CHALLENGE_DRV_NOMINAL_V,
    )
    if rail.name == "vdrv"
    else rail
    for rail in DEFAULT_RAILS
)

# The two points of the crossing check: one rail pair, one temperature, the
# locked example first and the switching control second.
CHECK_PROCESSES = ("sf", "tt")
CHECK_TEMPS_C = (27.0,)
CHECK_RAIL_INDEX = 1

TIMING_ROWS = ("trise_s", "tfall_s", "tpdlh_s", "tpdhl_s")

# (row name, pin, supply the level is a fraction of, fraction, edge). The
# fractions and edges are those of the four timing cards.
CROSSING_ROWS = (
    ("in_rise_50pct", "IN", "vlogic", 0.5, "rise"),
    ("in_fall_50pct", "IN", "vlogic", 0.5, "fall"),
    ("out_rise_10pct", "OUT", "vdrv", 0.1, "rise"),
    ("out_rise_50pct", "OUT", "vdrv", 0.5, "rise"),
    ("out_rise_90pct", "OUT", "vdrv", 0.9, "rise"),
    ("out_fall_90pct", "OUT", "vdrv", 0.9, "fall"),
    ("out_fall_50pct", "OUT", "vdrv", 0.5, "fall"),
    ("out_fall_10pct", "OUT", "vdrv", 0.1, "fall"),
)


def challenge_supply_v():
    """The tied Challenge rail pairs as the `corners.supply_v` object."""
    return supply_v(tied_supply_grid(CHALLENGE_RAILS))


def grid_request(tb):
    """The 45-point request: nominal RC bounds, built on the Challenge axis."""
    return request(
        BODY, tb, False, uvlo_probes(tb), supply_override=challenge_supply_v()
    )


def crossing_rows():
    """klt `crossings` rows at the timing cards' fractions, on the pins."""
    return [
        {
            "name": name,
            "crossings": {
                "signal": f"v({pin})",
                "level": {"frac_of": SUPPLY_KEYS[rail], "fraction": fraction},
                "edge": edge,
            },
        }
        for name, pin, rail, fraction, edge in CROSSING_ROWS
    ]


def crossings_request(grid):
    """The two-point check: the grid request's rows plus the pin crossings.

    Derived from ``grid_request``'s result, which is left unmodified.
    """
    corners = {
        "process": process_entries(CHECK_PROCESSES),
        "temperature_c": list(CHECK_TEMPS_C),
        "supply_v": {
            key: [volts[CHECK_RAIL_INDEX]]
            for key, volts in grid["corners"]["supply_v"].items()
        },
    }
    measurements = [
        {**row, "on_unreached": "null"} if row["name"] in TIMING_ROWS else dict(row)
        for row in grid["measurements"]
    ]
    measurements.extend(crossing_rows())
    return {**grid, "corners": corners, "measurements": measurements}


def main():
    grid = grid_request(manifest(KLT_DIR))
    write_request(HERE / "request-challenge5-rc.json", grid)
    write_request(
        HERE / "request-challenge5-rc-crossings.json", crossings_request(grid)
    )


if __name__ == "__main__":
    main()
