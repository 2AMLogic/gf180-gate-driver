"""Shared timing, peak-current and UVLO measurements, the testbench manifest's
transient command, and the unsharded sweep grid, for gate-driver KLT requests."""

import json

from .corners import (
    CORNER_SETS,
    DEFAULT_CORNER_SET,
    DEFAULT_RAILS,
    DEFAULT_TEMPERATURES_C,
    stretch_points,
    tied_supply_grid,
)

# The sweep grid of the unsharded drive requests (issue #731): the harness's
# own default corner set (``corners.DEFAULT_CORNER_SET``, the one definition
# the UVLO envelope's ``process_entries`` and ``resolve_corners`` read, issue
# #757) and temperatures, then its tied two-rail points at the nominal rails
# and -- opted in -- at the 6 V stretch point. Defined here once rather than
# restated per generator, so a grid change in corners.py moves every unsharded
# request; the schematic item-5 shards and the attribution corner keep their
# own corner selections.
PROCESSES = CORNER_SETS[DEFAULT_CORNER_SET]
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


def transient_analysis(tb):
    """The manifest's one ``tran`` command as the `klt sim` ``analysis`` object.

    ``analyses`` is the control block the harness renders into every local
    deck: one ``tran`` command, then the ``let`` / ``meas`` lines that grade
    the sweep. A request carries only the simulation, so it takes that one
    command -- split into ``kind`` and ``args`` -- and the grading lines stay
    with the local harness (issue #761). Exactly one ``tran`` command, with
    arguments, is required: a manifest with none leaves a request no duration
    to run, and with two nothing would say which one it runs.
    """
    name = tb.get("name", "tb.json")
    words = [command.split(None, 1) for command in tb.get("analyses", ())]
    transients = [command for command in words if command[:1] == ["tran"]]
    if len(transients) != 1:
        raise SystemExit(
            f"{name}: analyses must carry exactly one `tran` command, "
            f"found {len(transients)}"
        )
    args = transients[0][1].strip() if len(transients[0]) == 2 else ""
    if not args:
        raise SystemExit(
            f"{name}: the `tran` command carries no arguments (step and stop)"
        )
    return {"kind": "tran", "args": args}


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


def uvlo_probes(lockout_node):
    """The UVLO diagnostics sampled 200 ns into IN's first high pulse.

    tb.json analyses: lockout_at_in_high / vout_at_in_high / vdrv_at_in_high,
    decision record 0001 Decision 5 evidence. Each row is a FIND, so it
    returns a value at every corner, UVLO-locked included. ``lockout_node``
    is the name the netlist under test resolves -- the schematic's
    hierarchical ``x3.lockout``, the flat extracted deck's ``x3_lockout``.
    Rows follow request order (lockout, OUT, VDD_DRV) and carry no limits:
    which rows a bench keeps, and whether they are graded, stay the caller's.
    """
    def find(name, node):
        spice = f".meas tran {name} FIND v({node}) AT=200n"
        return {"name": name, "unit": "V", "spice": spice}

    return [
        find("uvlo_lockout_at_in_high", lockout_node),
        find("uvlo_vout_at_in_high_v", "OUT"),
        find("uvlo_vdrv_at_in_high_v", "VDD_DRV"),
    ]
