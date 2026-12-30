#!/usr/bin/env python3
"""Emit the `klt sim` requests of the package-inductance experiment (issue
#1224). Deterministic.

    python3 sim/gate-driver-package-inductance/klt/gen_requests.py

Every committed bench feeds the block from ideal rails; this experiment puts a
per-pin package model between the board-side sources and the die and records
what the die sees against its own rails. The circuit bodies carry the model as
two top-level `.param`s, LPKG and RPKG per pin, and the requests sweep them
with `corners.params` (alterparam + reset) as a fourth axis inside the harness's
own PVT grid, so one request is one tier:

* `request-nominal.json` -- body.spice, the five process corners x three
  temperatures x the three tied two-rail points x four package rows (180
  units). The thick-oxide gate nodes are graded at the 6.0 V ceiling alone:
  the two exceptions above it (decision records 0005 / 0013 and 0006 / 0007 /
  0014) are scoped to the 6 V stretch rail, so a nominal point has no bound
  but the ceiling.
* `request-stretch.json` -- body.spice, the same 15 stretch points at 6 V x
  the four rows (60 units), each thick-oxide node at its ratified exception
  bound: the taper nodes n1..n5 at the ceiling + decision record 0013's
  bound, IN_DRV at the ceiling + decision record 0007's bound.
* `request-shared-gnd.json` -- body-shared-gnd.spice, both die grounds on
  one package pin: the nominal request's own 180 points, nominal-tier
  bounds, so the comparison reads point for point. Decision record 0001
  Decision 1 chose the two-pin split to keep OUT's switching return off the
  IN reference; this is that comparison.

The package rows are a bracket, not a cited package: the brief
(docs/chipalooza/challenge-5-proposal.md Sec. 5) names no package class. Row
0 is LPKG = RPKG = 0, the zero-inductance control (electrically the T1 item-5
bench); the others are 1, 2 and 5 nH per pin with RPKG scaling at 50 mΩ per
nH, the ratio of a ~1 nH/mm, ~50 mΩ/mm bond wire. The inductance values are
illustrative and the record says so.

Every number a row is graded against is read, never typed here: the thick-
oxide ceiling and the three exception bounds from harness.script_helpers
(the ratified spec values one home, issue #477), the thin-oxide ceiling and
the MiM rating from the oxide-safety bench's manifest through
harness.testbench.effective_limits (the resolver the harness grades that
facet with), and the transient command from the item-5 bench's manifest
(harness.klt_drive.transient_analysis) so the sweep length moves with the
bench this one restates. The six Sec.3 drive rows are harness.klt_drive's
own (harness.klt_drive.drive_measurement_rows), taken at the board-side load
and carried ungraded: they are recorded for the bench comparison, not graded
-- the graded item-5 requests are unchanged (issue #1224, rejected
alternatives).

The process axis, the supply keys and the engine/models/batch/options
envelope come from harness.klt_request and harness.klt_drive, the scaffolding
every `klt sim` request in this repo shares. sim/test_gen_requests.py pins
these three files byte for byte.
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))  # sim/, for the harness package
from harness.klt_drive import (  # noqa: E402
    PROCESSES,
    TEMPS_C,
    drive_measurement_rows,
    nominal_supply_v,
    stretch_supply_v,
    transient_analysis,
)
from harness.klt_request import (  # noqa: E402
    envelope,
    expr_measurement as _expr,
    process_entries,
    write_request,
)
from harness.script_helpers import (  # noqa: E402
    EXCEPTION1_BOUND_V,
    EXCEPTION2_BOUND_V,
    EXCEPTION3_BOUND_V,
    GATE_CEILING_V,
    TAPER_MEASUREMENTS,
    TAPER_NODES,
)
from harness.testbench import effective_limits  # noqa: E402

#: The two sibling manifests this generator reads, relative to sim/: the
#: item-5 bench's, for its transient command, and the oxide-safety bench's
#: -- the schematic facet, where the thin-oxide ceiling and the MiM rating
#: are defined (its post-layout sibling ports them unchanged).
ITEM5_MANIFEST = Path("gate-driver-core-drive-with-uvlo/testbench/tb.json")
OXIDE_MANIFEST = Path("level-shifter-oxide-safety/testbench/tb.json")

#: The package bracket: (LPKG henries, RPKG ohms) per pin, one row each.
PACKAGE_ROWS = ((0.0, 0.0), (1e-9, 0.05), (2e-9, 0.10), (5e-9, 0.25))

#: An excursion beyond a rail that is counted in the durations: 50 mV, the
#: inherited sanity band of the ideal-rail benches, well above the solver's
#: voltage noise so a quiescent node does not accumulate time.
EXCURSION_BAND_V = 0.05

#: The nodes of the level shifter's thin-oxide devices whose gate-to-any-node
#: voltage harness `level-shifter-oxide-safety` reduces to its worst case --
#: the six differences of its `dq1..dq6`, here in the full block's names.
THIN_OXIDE_PAIRS = (
    ("IN", "x1.inb"),
    ("IN", "GND_LOGIC"),
    ("IN", "VDD_LOGIC"),
    ("IN", "x1.na"),
    ("x1.inb", "x1.nb"),
    ("x1.inb", "GND_LOGIC"),
)

#: The four series XCCOMP devices (decision record 0014): node pairs across
#: each MiM capacitor of the stack from ncb to IN_DRV.
XCCOMP_PAIRS = (
    ("x1.ncb", "x1.nccomp1"),
    ("x1.nccomp1", "x1.nccomp2"),
    ("x1.nccomp2", "x1.nccomp3"),
    ("x1.nccomp3", "IN_DRV"),
)

_N = "length(time)"
_DT = f"(time[1,{_N}-1] - time[0,{_N}-2])"


def _duration(name, cond):
    """Seconds `cond` (a vector comparison) holds, summed over the solver's own steps."""
    return _expr(name, "s", f"mean(({cond})[0,{_N}-2] * {_DT})*({_N}-1)")


def _edges(name, signal, direction):
    """Rising (`direction` +1) or falling (-1) crossings of `signal`, a
    vector comparison against the board-side half rail."""
    step = f"({signal}[1,{_N}-1] - {signal}[0,{_N}-2])"
    test = "gt 0.5" if direction > 0 else "lt -0.5"
    return _expr(name, "count", f"mean({step} {test})*({_N}-1)")


def _worst(name, units, limits):
    """The largest of the scalar `units` (expr rows declared ahead of it)."""
    inner = units[0]
    for unit in units[1:]:
        inner = f"max({inner},{unit})"
    return _expr(name, "V", inner, limits)


def oxide_bounds():
    """The thin-oxide ceiling and the MiM rating as the oxide-safety bench
    grades them, read from that facet's manifest."""
    checks = json.loads((HERE.parents[1] / OXIDE_MANIFEST).read_text())["checks"]
    return (
        effective_limits(checks["vgate_thinox_max"], stretch=False)["max"],
        effective_limits(checks["vccomp_dev_max"], stretch=False)["max"],
    )


def measurements(tier, thinox_ceiling, mim_rating):
    """The experiment's rows at one tier's bounds, in record order; the two
    oxide bounds are ``oxide_bounds()``'s."""
    if tier not in ("nominal", "stretch"):
        raise ValueError(f"Unknown drive tier: {tier}")
    rows = list(drive_measurement_rows())

    rows += [
        _expr("rail_die_max_v", "V", "vecmax(v(VDD_DRV)-v(GND_DRV))"),
        _expr("rail_die_min_v", "V", "vecmin(v(VDD_DRV)-v(GND_DRV))"),
        _duration("rail_below_3v3_s", "(v(VDD_DRV)-v(GND_DRV)) lt 3.3"),
        _expr("gnd_drv_bounce_min_v", "V", "vecmin(v(GND_DRV))"),
        _expr("gnd_drv_bounce_max_v", "V", "vecmax(v(GND_DRV))"),
        _expr("gnd_logic_bounce_min_v", "V", "vecmin(v(GND_LOGIC))"),
        _expr("gnd_logic_bounce_max_v", "V", "vecmax(v(GND_LOGIC))"),
    ]

    taper_bound = GATE_CEILING_V + (EXCEPTION2_BOUND_V if tier == "stretch" else 0)
    indrv_bound = GATE_CEILING_V + (EXCEPTION3_BOUND_V if tier == "stretch" else 0)
    rows.append(
        _expr("indrv_max_v", "V", "vecmax(v(IN_DRV)-v(GND_DRV))", {"max": indrv_bound})
    )
    rows.append(_expr("indrv_min_v", "V", "vecmin(v(IN_DRV)-v(GND_DRV))"))
    for node, name in zip(TAPER_NODES, TAPER_MEASUREMENTS):
        rows.append(
            _expr(
                name,
                "V",
                f"vecmax(v(x2.{node})-v(GND_DRV))",
                {"max": taper_bound},
            )
        )
        rows.append(
            _expr(f"{node}_min_v", "V", f"vecmin(v(x2.{node})-v(GND_DRV))")
        )

    units = []
    for index, (a, b) in enumerate(THIN_OXIDE_PAIRS, start=1):
        unit = f"thinox_q{index}_v"
        units.append(unit)
        rows.append(_expr(unit, "V", f"vecmax(abs(v({a})-v({b})))"))
    rows.append(_worst("thinox_worst_v", units, {"max": thinox_ceiling}))
    rows.append(
        _expr(
            "inb_above_rail_v",
            "V",
            "vecmax(v(x1.inb)-v(VDD_LOGIC))",
            {"max": EXCEPTION1_BOUND_V},
        )
    )
    rows.append(_expr("inb_max_v", "V", "vecmax(v(x1.inb)-v(GND_LOGIC))"))

    units = []
    for index, (a, b) in enumerate(XCCOMP_PAIRS, start=1):
        unit = f"xccomp_dev{index}_v"
        units.append(unit)
        rows.append(_expr(unit, "V", f"vecmax(abs(v({a})-v({b})))"))
    rows.append(_worst("xccomp_dev_max", units, {"max": mim_rating}))

    band = f"{EXCURSION_BAND_V:g}"
    rows += [
        _expr("out_above_rail_v", "V", "vecmax(v(OUT)-v(VDD_DRV))"),
        _expr("out_below_rail_v", "V", "vecmax(v(GND_DRV)-v(OUT))"),
        _duration("out_above_rail_s", f"(v(OUT)-v(VDD_DRV)) gt {band}"),
        _duration("out_below_rail_s", f"(v(GND_DRV)-v(OUT)) gt {band}"),
        _expr("out_brd_max_v", "V", "vecmax(v(brd_out))"),
        _expr("out_brd_min_v", "V", "vecmin(v(brd_out))"),
        _expr("lockout_max_v", "V", "vecmax(v(x3.lockout)-v(GND_DRV))"),
        {
            "name": "lockout_pre_edge_v",
            "unit": "V",
            "spice": ".meas tran lockout_pre_edge_v FIND v(x3.lockout) AT=15n",
        },
        {
            "name": "lockout_at_in_high",
            "unit": "V",
            "spice": ".meas tran lockout_at_in_high FIND v(x3.lockout) AT=200n",
        },
        _edges("out_die_rises", "((v(OUT)-v(GND_DRV)) gt v(thref))", 1),
        _edges("out_die_falls", "((v(OUT)-v(GND_DRV)) gt v(thref))", -1),
        _edges("out_brd_rises", "(v(brd_out) gt v(thref))", 1),
        _edges("out_brd_falls", "(v(brd_out) gt v(thref))", -1),
    ]
    return rows


def request(netlist, tier, processes, supply_v, analysis, bounds):
    """One `klt sim` request over `netlist`: the given processes and tied
    rail points, every temperature, crossed with the four package rows.
    ``analysis`` is the transient command and ``bounds`` the oxide bounds."""
    return envelope(
        netlist,
        {
            "process": process_entries(processes),
            "temperature_c": list(TEMPS_C),
            "supply_v": supply_v,
            "params": {
                "lpkg": [row[0] for row in PACKAGE_ROWS],
                "rpkg": [row[1] for row in PACKAGE_ROWS],
            },
        },
        analysis,
        measurements(tier, *bounds),
    )


def main():
    # Each manifest is read once, so the three requests share one revision.
    tb = json.loads((HERE.parents[1] / ITEM5_MANIFEST).read_text())
    analysis = transient_analysis(tb)
    bounds = oxide_bounds()

    nominal = request(
        "body.spice", "nominal", PROCESSES, nominal_supply_v(), analysis, bounds
    )
    stretch = request(
        "body.spice", "stretch", PROCESSES, stretch_supply_v(), analysis, bounds
    )
    write_request(HERE / "request-nominal.json", nominal)
    write_request(HERE / "request-stretch.json", stretch)
    # The paired comparison: the nominal request on the other circuit.
    write_request(
        HERE / "request-shared-gnd.json",
        {**nominal, "netlist": "body-shared-gnd.spice"},
    )


if __name__ == "__main__":
    main()
