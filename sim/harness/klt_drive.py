"""Shared timing and peak-current measurements, and the unsharded sweep grid,
for gate-driver KLT requests."""

import json

from .corners import (
    CORNER_SETS,
    DEFAULT_RAILS,
    DEFAULT_TEMPERATURES_C,
    stretch_points,
    tied_supply_grid,
)
from .klt_request import DEFAULT_PROCESS_SET

# The sweep grid of the unsharded drive requests (issue #731): the harness's
# own default MOS corner set and temperatures, then its tied two-rail points
# at the nominal rails and -- opted in -- at the 6 V stretch point. Defined
# here once rather than restated per generator, so a grid change in
# corners.py moves every unsharded request; the schematic item-5 shards and
# the attribution corner keep their own corner selections.
PROCESSES = CORNER_SETS[DEFAULT_PROCESS_SET]
TEMPS_C = DEFAULT_TEMPERATURES_C

# The harness names each rail by its net (corners.Rail.name); the drive decks'
# supply parameters, and so klt's `supply_v` keys, name the same rails by role.
SUPPLY_KEYS = {"vlogic": "vsup_logic", "vdrv": "vsup_drv"}


def supply_v(points):
    """The `corners.supply_v` object for a harness tied-rail point list.

    corners.tied_supply_grid / corners.stretch_points list one dict per
    point, every rail named; `klt sim` instead takes one list per supply and
    ties them by index, so this is that transpose under SUPPLY_KEYS.
    """
    return {
        SUPPLY_KEYS[rail]: [point[rail] for point in points] for rail in points[0]
    }


def nominal_supply_v():
    """The tied nominal-rail `supply_v` of the unsharded requests.

    A function, not a module constant: the item-5 shards and the attribution
    controls import this module for the measurement helpers only, and must not
    compute a grid they do not use (an empty opt-in stretch list would then
    fail them at import).
    """
    return supply_v(tied_supply_grid(DEFAULT_RAILS))


def stretch_supply_v():
    """The tied 6 V stretch-point `supply_v` of the unsharded requests."""
    return supply_v(stretch_points(DEFAULT_RAILS))


def manifest(klt_dir):
    """Load the testbench manifest for this facet's KLT requests."""
    return json.loads((klt_dir / ".." / "testbench" / "tb.json").read_text())


def effective_limits(check, stretch):
    """Read each bound at this tier, inheriting any side the override omits."""
    if stretch:
        check = {**check, **(check.get("stretch") or {})}
    return {k: v for k, v in check.items() if k in ("min", "max") and v is not None}


def drive_measurement_rows():
    """Build fresh timing and current rows so each bench can apply its bounds."""
    return [
        {
            "name": "trise_s",
            "unit": "s",
            "spec_row": "rise_fall_time",
            "spice": ".meas tran trise_s TRIG v(vout_n) VAL=0.1 RISE=1 TARG v(vout_n) VAL=0.9 RISE=1",
        },
        {
            "name": "tfall_s",
            "unit": "s",
            "spec_row": "rise_fall_time",
            "spice": ".meas tran tfall_s TRIG v(vout_n) VAL=0.9 FALL=1 TARG v(vout_n) VAL=0.1 FALL=1",
        },
        {
            "name": "tpdlh_s",
            "unit": "s",
            "spec_row": "propagation_delay",
            "spice": ".meas tran tpdlh_s TRIG v(vin_n) VAL=0.5 RISE=1 TARG v(vout_n) VAL=0.5 RISE=1",
        },
        {
            "name": "tpdhl_s",
            "unit": "s",
            "spec_row": "propagation_delay",
            "spice": ".meas tran tpdhl_s TRIG v(vin_n) VAL=0.5 FALL=1 TARG v(vout_n) VAL=0.5 FALL=1",
        },
        {
            "name": "ipeak_source_a",
            "unit": "A",
            "spec_row": "peak_source_current",
            "expr": "vecmax(i(vimeas))",
        },
        {
            "name": "ipeak_sink_a",
            "unit": "A",
            "spec_row": "peak_sink_current",
            "expr": "-vecmin(i(vimeas))",
        },
    ]
