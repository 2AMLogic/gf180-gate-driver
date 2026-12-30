#!/usr/bin/env python3
"""Generate the rail-history runs of the item-5 drive bench (issue #1227).

With no arguments this writes into its own directory, beside the graded
requests it leaves alone: two circuit bodies and two requests for the
schematic nominal 45-point grid, one per approach -- the drive rail ramped
from 0 V (``from-zero``) and from the 6.0 V stretch rail (``from-stretch``)
-- two slower-ramp rate controls at the points the trip table puts between
their trips, and the ten extracted-leg requests (four points, both
approaches, and the slower ramp from 0 V at the two between-trips points).
``--extracted PATH`` also stages four bodies under ``extracted/``, one for
each approach and ramp rate, with the extracted DUT at PATH.

Each body is the graded deck with three stimulus cards changed. The drive
rail keeps the deck's scaling trick for IN: ``vsup_drv`` keeps the swept grid
value on ``VDD_SET`` and a behavioural source makes ``VDD_DRV`` follow it
through a unit ramp, so one body serves every grid point. The rail starts at
the approach's voltage, reaches the grid value ``RAMP_NS`` later and holds;
IN then runs the deck's own pulse, delayed by the whole approach, so the
700 ns window is the graded bench's shifted in time. The transient is
stepped at the graded 0.1 ns throughout and reports from the end of the
hold (``tran ... TSTART``), which keeps the approach out of the saved
vectors: the file-scope ``.meas`` cards carry literal times, so the graded
cards are shifted by the same amount and nothing else in them changes. The
graded rows lose their bounds here: this is a measurement beside the graded
requests, not a grade.

The transient is used rather than a chain of operating points because the
UVLO's positive feedback does not continue from one solve to the next:
``alter`` + ``op`` on the regenerative latch leaves non-converged node
voltages, the same failure that sent the standalone trip sweep to a ramp.
Which state the latch holds at the end of the approach is set by the rail's
final value against the static trips; the rate decides only how long the
settle takes, which is why the lockout is also read before IN moves.
"""

import argparse
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))  # sim/, for the harness package
from harness import klt_drive  # noqa: E402
from harness.klt_request import (  # noqa: E402
    TIMEOUT_S,
    measurement,
    write_request,
)
from harness.schematic_deck import (  # noqa: E402
    DUT_INCLUDE,
    IN_DELAY_NS,
    IN_PERIOD_NS,
    SWITCH_INCLUDE,
    in_pulse,
    include_indices,
    relative_include,
    source_includes,
)

# The approach: a 2 us ramp, then a 2 us hold before IN moves. The rate
# decides only how long the latch takes to settle, and the lockout is read
# before IN moves, so an unsettled hold shows as such. The schematic rate
# control is the 100 us ramp the issue's scratch runs used; the extracted
# leg, which costs fleet minutes per approach, gets a 10 us one.
RAMP_NS, HOLD_NS = 2_000, 2_000
SLOW_RAMP_NS = 100_000
EXTRACTED_SLOW_RAMP_NS = 10_000
# The graded bench's transient step, and its lockout sample 180 ns after IN rises.
STEP_NS = 0.1
STEP = f"{STEP_NS}n"
# The lockout is read this long before IN first moves.
LOCKOUT_LEAD_NS = 10
# Per-unit allowances: the fleet's whole-job ceiling is 3600 s and a job's
# bound is this times its units plus 120 s. The shared 3000 s keeps a slow
# or extracted unit alone in its job; 900 s lets three grid units share one.
GRID_TIMEOUT_S = 900

# The other two cards replaced alongside the IN pulse.
SUPPLY = "vsup_drv   VDD_DRV   0        dc 5.0"
VOUT_N = "bvout_n vout_n 0 V='v(OUT)/v(VDD_DRV)'"

# (stem, where the rail starts, VDD_DRV as the swept value through a unit ramp)
APPROACHES = (
    ("from-zero", "0 V", "v(VDD_SET)*v(ramp)"),
    ("from-stretch", "the 6.0 V stretch rail", "6.0+(v(VDD_SET)-6.0)*v(ramp)"),
)

# (stem, process, temperature, logic rail, drive rail). The two points the
# standalone trip table puts between a corner's trips, and at each of their
# process and temperature one point both approaches should leave released.
BETWEEN_TRIPS = ("ss-27c-low", "ss-m40c-mid")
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


def in_start_ns(hold_end_ns):
    """Return the shifted pulse start, allowing for the saved pre-IN sample."""
    # ngspice saves its first point up to one step after TSTART, and a probe
    # ahead of that point has nothing to measure.
    if IN_DELAY_NS - LOCKOUT_LEAD_NS <= STEP_NS:
        raise ValueError(
            f"An IN delay of {IN_DELAY_NS} ns does not put the {LOCKOUT_LEAD_NS} ns "
            f"pre-IN lockout sample more than one {STEP_NS} ns transient step "
            "after the start of the saved transient window"
        )
    return hold_end_ns + IN_DELAY_NS


def rail_body(deck, expression, start, ramp_ns, hold_end_ns):
    """Apply the three stimulus changes to a copy of the relocated deck lines."""
    lines = deck.copy()
    swap(lines, in_pulse(), in_pulse(delay_ns=in_start_ns(hold_end_ns)))
    swap(lines, VOUT_N, "bvout_n vout_n 0 V='v(OUT)/v(VDD_SET)'")
    swap(
        lines,
        SUPPLY,
        "\n".join(
            (
                "* Rail history (issue #1227): the drive rail is scaled, as IN is, so",
                f"* that it reaches its grid value by a ramp. It starts at {start},",
                f"* holds the grid value from {ramp_ns} ns, and IN does not move until",
                f"* the hold has settled. The header's flat rails and {IN_DELAY_NS}n delay describe",
                "* the source deck.",
                "vsup_drv   VDD_SET   0        dc 5.0",
                f"vramp      ramp      0        pwl(0 0 {ramp_ns}n 1 "
                f"{hold_end_ns + IN_PERIOD_NS}n 1)",
                f"bdrv       VDD_DRV   0        V='{expression}'",
            )
        ),
    )
    return "\n".join(lines)


def shifted(row, hold_end_ns, lockout):
    """One graded row, its sample times moved past the approach and unbounded.

    A crossing row reports a lockout it never reaches as data rather than an
    error: at a locked point that absence is the measurement.
    """
    spice = AT.sub(lambda m: f"AT={int(m[1]) + hold_end_ns}n", row["spice"])
    out = {
        "name": row["name"],
        "unit": row["unit"],
        "spice": spice.replace(SCHEMATIC_LOCKOUT, lockout),
    }
    if " TRIG " in spice:
        out["on_unreached"] = "null"
    return out


def request(tb, body, lockout, processes, temps, supply, hold_end_ns, timeout_s=TIMEOUT_S):
    """The graded bench's rows over one rail-history body and corner set."""
    base = klt_drive.schematic_request(
        tb, processes, temps, supply, "nominal", include_vdrv_probe=True
    )
    rows = []
    for row in base["measurements"]:
        if "spice" in row:
            rows.append(shifted(row, hold_end_ns, lockout))
        else:
            rows.append({"name": row["name"], "unit": row["unit"], "expr": row["expr"]})
    rows.append(
        measurement(
            "uvlo_lockout_before_in_v",
            f"FIND {lockout} AT={in_start_ns(hold_end_ns) - LOCKOUT_LEAD_NS}n",
            "V",
        )
    )
    base["netlist"] = body
    base["analysis"] = {
        "kind": "tran",
        "args": f"{STEP} {hold_end_ns + IN_PERIOD_NS}n {hold_end_ns}n",
    }
    base["measurements"] = rows
    base["options"]["timeout_s"] = timeout_s
    return base


def generate(out, extracted):
    tb = klt_drive.manifest(HERE.parent)
    # Both decks are read, and every body rendered, before any write: a deck
    # that lost a card refuses the run with nothing on disk.
    schematic = (HERE.parent / "body.spice").read_text().split("\n")
    switch_at, dut_at = source_includes(schematic)
    schematic[switch_at] = relative_include(HERE.parent / SWITCH_INCLUDE, out)
    schematic[dut_at] = relative_include(HERE.parent / DUT_INCLUDE, out)

    staged = out / "extracted"
    # Use the documented DUT path to validate the PEX deck in default mode too.
    target = DEFAULT_EXTRACTED if extracted is None else extracted
    pex = (HERE.parent / "pex" / "body.spice").read_text().split("\n")
    (pex_dut_at,) = include_indices(
        pex,
        "PEX deck gate-driver-core-drive-with-uvlo/klt/pex/body.spice",
        ("DUT include", "dut.spice"),
    )
    pex[pex_dut_at] = relative_include(target, staged)

    # Path relative to ``out`` -> (deck text, the end of the hold it was
    # rendered with); a request over a deck is timed from that entry.
    bodies = {}
    for leg, deck, slow_ramp_ns in (
        ("", schematic, SLOW_RAMP_NS),
        ("extracted/", pex, EXTRACTED_SLOW_RAMP_NS),
    ):
        for stem, start, expression in APPROACHES:
            for name, ramp_ns in ((stem, RAMP_NS), (f"slow-{stem}", slow_ramp_ns)):
                hold_end_ns = ramp_ns + HOLD_NS
                text = rail_body(deck, expression, start, ramp_ns, hold_end_ns)
                bodies[f"{leg}body-{name}.spice"] = (text, hold_end_ns)
    for name, (text, _) in bodies.items():
        if name.startswith("extracted/"):
            if extracted is None:
                continue
            staged.mkdir(parents=True, exist_ok=True)
        (out / name).write_text(text)

    def over(body, lockout, processes, temps, supply, **options):
        """``request`` over ``body``, timed by the hold end that deck was given."""
        hold_end_ns = bodies[body][1]
        return request(
            tb, body, lockout, processes, temps, supply, hold_end_ns, **options
        )

    def write_extracted(stem, points):
        """One extracted-DUT request per point over the ``stem`` body."""
        for name, process, temperature, logic, drive in points:
            req = over(
                f"extracted/body-{stem}.spice",
                EXTRACTED_LOCKOUT,
                (process,),
                [temperature],
                klt_drive.paired_supply_v([(logic, drive)]),
            )
            req["netlist_source"] = "extracted"
            write_request(out / f"request-extracted-{stem}-{name}.json", req)

    rate_points = [point for point in POINTS if point[0] in BETWEEN_TRIPS]
    # Cross the selected axes for the schematic controls, keeping each rail pair tied.
    rate_processes = sorted({process for _, process, _, _, _ in rate_points})
    rate_temps = sorted({temp for _, _, temp, _, _ in rate_points})
    rate_rails = sorted({(logic, drive) for _, _, _, logic, drive in rate_points})
    rate_supply = klt_drive.paired_supply_v(rate_rails)
    nominal = klt_drive.nominal_supply_v()
    for stem, _, _ in APPROACHES:
        write_request(
            out / f"request-{stem}.json",
            over(
                f"body-{stem}.spice",
                SCHEMATIC_LOCKOUT,
                klt_drive.PROCESSES,
                klt_drive.TEMPS_C,
                nominal,
                timeout_s=GRID_TIMEOUT_S,
            ),
        )
        write_request(
            out / f"request-slow-{stem}.json",
            over(
                f"body-slow-{stem}.spice",
                SCHEMATIC_LOCKOUT,
                rate_processes,
                rate_temps,
                rate_supply,
            ),
        )
        write_extracted(stem, POINTS)
    write_extracted("slow-from-zero", rate_points)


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
