#!/usr/bin/env python3
"""Generate the rail-history runs of the item-5 drive bench (issue #1227).

With no arguments this writes into its own directory, beside the graded
requests it leaves alone: two circuit bodies and two requests for the
schematic nominal 45-point grid, one per approach -- the drive rail ramped
from 0 V (``from-zero``) and from the 6.0 V stretch rail (``from-stretch``)
-- two slower-ramp rate controls at the points the trip table puts between
their trips, and the eight extracted-leg requests (four points, both
approaches). ``--extracted PATH`` also stages, under ``extracted/``, the
two bodies those requests name around the extracted DUT at PATH.

Each body is the graded deck with three stimulus cards changed. The drive
rail keeps the deck's scaling trick for IN: ``vsup_drv`` keeps the swept grid
value on ``VDD_SET`` and a behavioural source makes ``VDD_DRV`` follow it
through a unit ramp, so one body serves every grid point. The rail starts at
the approach's voltage, reaches the grid value ``RAMP_NS`` later and holds;
IN then runs the deck's own pulse, delayed by the whole approach, so the
700 ns window is the graded bench's shifted in time. The transient is
stepped at the graded 0.1 ns throughout and reports from the end of the
hold (``tran ... TSTART``), which keeps the three million approach steps out
of the saved vectors: the file-scope ``.meas`` cards carry literal times, so
the graded cards are shifted by the same amount and nothing else in them
changes. The graded rows lose their bounds here: this is a measurement
beside the graded requests, not a grade.

The transient is used rather than a chain of operating points because the
UVLO's positive feedback does not continue from one solve to the next:
``alter`` + ``op`` on the regenerative latch leaves non-converged node
voltages, the same failure that sent the standalone trip sweep to a ramp.
"""

import argparse
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))  # sim/, for the harness package
from harness import klt_drive  # noqa: E402
from harness.klt_request import TIMEOUT_S, measurement, write_request  # noqa: E402
from harness.schematic_deck import DUT_INCLUDE, SWITCH_INCLUDE  # noqa: E402

# The rate control runs at slow/slow over the two rail points between their
# trips and both temperatures: the two points that may disagree, and at each
# of their temperatures one point both approaches leave in the same state.
RATE_TEMPS = (-40.0, 27.0)
RATE_RAILS = ((2.97, 4.50), (3.30, 5.00))

# The deck's IN pulse, in ns; the approach is laid in front of it unchanged.
DELAY_NS, EDGE_NS, HIGH_NS, PERIOD_NS = 20, 1, 300, 700
# The approach: a 2 us ramp, then a 2 us hold before IN moves. Which state a
# latch holds at the end is set by the rail's final value against the static
# trips, not by the rate it got there; the rate decides only how long the
# settle takes, and the hold is four times the 500 ns response bound. The
# rate control is the 100 us ramp the issue's scratch runs used.
RAMP_NS, HOLD_NS = 2_000, 2_000
SLOW_RAMP_NS = 100_000
# The leg comparison's history: the extracted DUT costs about 150 us of wall
# clock per simulated nanosecond, so both legs take a shorter approach there,
# and the schematic repeats it so the comparison is at one history.
LEG_RAMP_NS, LEG_HOLD_NS = 200, 300
# The lockout is read this long before IN first moves.
SETTLED_NS = 10
# Per-unit allowances: the shared 3000 s for the slow ramp and the extracted
# leg, one unit to a job; 900 s lets three grid units share a job, and the
# schematic leg comparison is the shortest transient here.
GRID_TIMEOUT_S = 900
LEG_TIMEOUT_S = 600
# The graded bench's transient step, and its lockout sample 180 ns after IN rises.
STEP = "0.1n"
SAMPLE_NS = 200

# The deck's three stimulus cards, replaced by the rail history.
SUPPLY = "vsup_drv   VDD_DRV   0        dc 5.0"
PULSE = f"vpls pls 0 pulse(0 1 {DELAY_NS}n {EDGE_NS}n {EDGE_NS}n {HIGH_NS}n {PERIOD_NS}n)"
VOUT_N = "bvout_n vout_n 0 V='v(OUT)/v(VDD_DRV)'"
PEX_DUT_INCLUDE = ".include \"dut.spice\""

# (stem, where the rail starts, VDD_DRV as the swept value through a unit ramp)
APPROACHES = (
    ("from-zero", "0 V", "v(VDD_SET)*v(ramp)"),
    ("from-stretch", "the 6.0 V stretch rail", "6.0+(v(VDD_SET)-6.0)*v(ramp)"),
)

# (stem, process, temperature, logic rail, drive rail). The two points the
# standalone trip table puts between a corner's trips, and at each of their
# process and temperature one point both approaches leave released.
POINTS = (
    ("ss-27c-low", "ss", 27.0, 2.97, 4.50),  # 4.352 / 4.726 V
    ("ss-27c-mid", "ss", 27.0, 3.30, 5.00),
    ("ss-m40c-mid", "ss", -40.0, 3.30, 5.00),  # 4.737 / 5.115 V
    ("ss-m40c-high", "ss", -40.0, 3.63, 5.50),
)

SCHEMATIC_LOCKOUT = "v(x3.lockout)"
EXTRACTED_LOCKOUT = "v(xdut.x3_lockout)"
# Where the README's `klt extract` command puts the December extraction.
DEFAULT_EXTRACTED = HERE.parents[2] / ".work" / "rail-history" / "extracted" / "dut.spice"

AT = re.compile(r"AT=(\d+)n\b")


def swap(lines, old, new):
    """Replace the one line ``old`` in ``lines``; refuse a deck without exactly one."""
    found = lines.count(old)
    if found != 1:
        raise ValueError(f"Cannot identify the card {old!r} in the deck: found {found}")
    lines[lines.index(old)] = new


def rail_body(deck, expression, start, ramp_ns, hold_ns, out, includes):
    """The drive deck with the rail history; ``includes`` maps each deck
    include target to the path its card names, relative to ``out``."""
    stop_ns = ramp_ns + hold_ns + PERIOD_NS
    lines = deck.split("\n")
    swap(
        lines,
        PULSE,
        f"vpls pls 0 pulse(0 1 {ramp_ns + hold_ns + DELAY_NS}n {EDGE_NS}n "
        f"{EDGE_NS}n {HIGH_NS}n {PERIOD_NS}n)",
    )
    swap(
        lines,
        VOUT_N,
        "bvout_n vout_n 0 V='v(OUT)/v(VDD_SET)'",
    )
    swap(
        lines,
        SUPPLY,
        "\n".join(
            (
                "* Rail history (issue #1227): the drive rail is scaled, as IN is, so",
                f"* that it reaches its grid value by a ramp. It starts at {start},",
                f"* holds the grid value from {ramp_ns} ns, and IN does not move until",
                "* the hold has settled. The header's flat rails and 20n delay describe",
                "* the source deck.",
                "vsup_drv   VDD_SET   0        dc 5.0",
                f"vramp      ramp      0        pwl(0 0 {ramp_ns}n 1 {stop_ns}n 1)",
                f"bdrv       VDD_DRV   0        V='{expression}'",
            )
        ),
    )
    for target, path in includes.items():
        swap(lines, f'.include "{target}"', f'.include "{os.path.relpath(path, out)}"')
    return "\n".join(lines)


def shifted(row, approach_ns, lockout):
    """One graded row, its sample times moved past the approach and unbounded.

    A crossing row reports a lockout it never reaches as data rather than an
    error: at a locked point that absence is the measurement.
    """
    spice = AT.sub(lambda m: f"AT={int(m[1]) + approach_ns}n", row["spice"])
    spice = spice.replace(SCHEMATIC_LOCKOUT, lockout)
    out = {"name": row["name"], "unit": row["unit"], "spice": spice}
    if " TRIG " in spice:
        out["on_unreached"] = "null"
    return out


def request(tb, body, lockout, processes, temps, supply, ramp_ns, hold_ns, timeout_s):
    """The graded bench's rows over one rail-history body and corner set."""
    approach_ns = ramp_ns + hold_ns
    base = klt_drive.schematic_request(
        tb, processes, temps, supply["vsup_logic"], supply["vsup_drv"], "nominal"
    )
    rows = []
    for row in base["measurements"]:
        if "spice" in row:
            rows.append(shifted(row, approach_ns, lockout))
        else:
            rows.append({"name": row["name"], "unit": row["unit"], "expr": row["expr"]})
    vdrv = shifted(klt_drive.uvlo_probes(tb)[2], approach_ns, lockout)
    rows.append(vdrv)
    rows.append(
        measurement(
            "uvlo_lockout_before_in_v",
            f"FIND {lockout} AT={approach_ns + SETTLED_NS}n",
            "V",

        )
    )
    base["netlist"] = body
    base["analysis"] = {
        "kind": "tran",
        "args": f"{STEP} {approach_ns + PERIOD_NS}n {approach_ns}n",
    }
    base["measurements"] = rows
    # The fleet's whole-job ceiling is 3600 s, and a job's bound is this times
    # its units plus 120 s: a unit's allowance is what lets units share a job.
    base["options"]["timeout_s"] = timeout_s
    return base


def tied(rails):
    """Tied rail points, ``(logic, drive)``, as the request's ``supply_v``."""
    rails = tuple(rails)
    return {"vsup_logic": [p[0] for p in rails], "vsup_drv": [p[1] for p in rails]}


def generate(out, extracted):
    tb = klt_drive.manifest(HERE.parent)
    # Both decks are read, and every body rendered, before any write: a deck
    # that lost a card refuses the run with nothing on disk.
    schematic = (HERE.parent / "body.spice").read_text()
    pex = (HERE.parent / "pex" / "body.spice").read_text()
    includes = {
        SWITCH_INCLUDE: HERE.parent / SWITCH_INCLUDE,
        DUT_INCLUDE: HERE.parent / DUT_INCLUDE,
    }
    bodies = {}
    timings = {"": (RAMP_NS, HOLD_NS), "slow-": (SLOW_RAMP_NS, HOLD_NS)}
    for stem, start, expression in APPROACHES:
        for prefix, (ramp_ns, hold_ns) in timings.items():
            bodies[f"body-{prefix}{stem}.spice"] = rail_body(
                schematic, expression, start, ramp_ns, hold_ns, out, includes
            )
        bodies[f"body-leg-{stem}.spice"] = rail_body(
            schematic, expression, start, LEG_RAMP_NS, LEG_HOLD_NS, out, includes
        )
    staged = out / "extracted"
    # The extracted bodies are rendered from the documented staging path when
    # nothing is staged, so the PEX deck's three cards are checked either way.
    target = DEFAULT_EXTRACTED if extracted is None else extracted
    for stem, start, expression in APPROACHES:
        bodies[f"extracted/body-{stem}.spice"] = rail_body(
            pex, expression, start, LEG_RAMP_NS, LEG_HOLD_NS, staged, {"dut.spice": target}
        )
    for name, text in bodies.items():
        if name.startswith("extracted/"):
            if extracted is None:
                continue
            staged.mkdir(parents=True, exist_ok=True)
        (out / name).write_text(text)

    nominal = klt_drive.nominal_supply_v()
    leg_rails = tied(dict.fromkeys((p[3], p[4]) for p in POINTS))
    for stem, _, _ in APPROACHES:
        write_request(
            out / f"request-{stem}.json",
            request(
                tb,
                f"body-{stem}.spice",
                SCHEMATIC_LOCKOUT,
                klt_drive.PROCESSES,
                klt_drive.TEMPS_C,
                nominal,
                RAMP_NS,
                HOLD_NS,
                GRID_TIMEOUT_S,
            ),
        )
        write_request(
            out / f"request-slow-{stem}.json",
            request(
                tb,
                f"body-slow-{stem}.spice",
                SCHEMATIC_LOCKOUT,
                ("ss",),
                RATE_TEMPS,
                tied(RATE_RAILS),
                SLOW_RAMP_NS,
                HOLD_NS,
                TIMEOUT_S,
            ),
        )
        write_request(
            out / f"request-leg-{stem}.json",
            request(
                tb,
                f"body-leg-{stem}.spice",
                SCHEMATIC_LOCKOUT,
                ("ss",),
                RATE_TEMPS,
                leg_rails,
                LEG_RAMP_NS,
                LEG_HOLD_NS,
                LEG_TIMEOUT_S,
            ),
        )
        for name, process, temperature, logic, drive in POINTS:
            req = request(
                tb,
                f"extracted/body-{stem}.spice",
                EXTRACTED_LOCKOUT,
                (process,),
                [temperature],
                tied(((logic, drive),)),
                LEG_RAMP_NS,
                LEG_HOLD_NS,
                TIMEOUT_S,
            )
            req["netlist_source"] = "extracted"
            write_request(out / f"request-extracted-{stem}-{name}.json", req)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--extracted",
        type=Path,
        help="the extracted DUT (klt extract ... --parasitics); stages the "
        "extracted-leg bodies beside it",
    )
    try:
        generate(HERE, parser.parse_args().extracted)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{parser.prog}: {exc}\n")
