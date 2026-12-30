#!/usr/bin/env python3
"""Generate the drive-rail current measurement for an asserted UVLO clamp.

Run with an output directory, e.g. sim/.work/lockout-hold. The circuit body
and both requests are written there; the DUT and the PDK switch include are
referenced in place, so klt stages and hashes their bytes.

The body is the schematic deck ``body.spice`` with its IN stimulus swapped:
the 300 ns pulse becomes a 5 us hold, and a DC source ``vhold`` (0 V unless
a step alters it) is added to the pulse so an operating point can be taken
with IN high. Rails, ground tie, 1 nF load and DUT are the deck's own.

Each corner runs three solves from a freshly parsed circuit: the operating
point with IN low, the operating point with IN high, and the hold transient.
The transient averages the drive-source current, its power, the load
current, OUT and the clamp gate over successive windows while IN is high and
again after it returns low. The two derived rows subtract each operating
point from the last window of its IN state: the windows sit in an ordered
high group and an ordered low group, and each derived row reads its operand
off the last entry of its group, so a window appended to a group carries the
comparison with it.

A step-scoped ``meas`` result is stored by ngspice to seven significant
digits, so the window averages and the two derived rows resolve no finer.
"""

import argparse
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))  # sim/, for the harness package
from harness.klt_drive import paired_supply_v  # noqa: E402
from harness.klt_request import (  # noqa: E402
    expr_measurement as expr,
    measurement,
    process_entries,
    steps_envelope,
    write_request,
)
from harness.schematic_deck import (  # noqa: E402
    DUT_INCLUDE,
    SWITCH_INCLUDE,
    source_includes,
)

BODY = "body-lockout-hold.spice"

# The schematic deck's two stimulus cards, and the hold that replaces them.
# IN keeps the deck's 20 ns delay and 1 ns edges; times below are in ns.
PULSE = "vpls pls 0 pulse(0 1 20n 1n 1n 300n 700n)"
DRIVE = "bin IN GND_LOGIC V='v(VDD_LOGIC)*v(pls)'"
DELAY_NS, EDGE_NS, HIGH_NS, STOP_NS = 20, 1, 5000, 6000
HOLD = (
    "* IN held high for 5 us; vhold lifts IN for the IN-high operating point only\n"
    f"vpls pls 0 pulse(0 1 {DELAY_NS}n {EDGE_NS}n {EDGE_NS}n {HIGH_NS}n {2 * STOP_NS}n)\n"
    "vhold hold 0 dc 0"
)
HOLD_DRIVE = "bin IN GND_LOGIC V='v(VDD_LOGIC)*(v(pls)+v(hold))'"
NOTE = (
    "* Lockout-hold body, rendered by gen_lockout_hold_requests.py from the deck\n"
    "* below. Its IN pulse is replaced by a 5 us hold at the stimulus cards; the\n"
    "* header's 300n / 700n pulse describes the source deck."
)
TRAN = f"0.1n {STOP_NS}n"
UNIT_TIMEOUT_S = 900

# Averaging windows in ns, by IN state: five while IN is high, starting once
# the load has settled, and two after IN has returned low. Each group is in
# time order; a derived row reads the last entry of its group.
HIGH_WINDOWS = (
    ("h1", 100, 1000),
    ("h2", 1000, 2000),
    ("h3", 2000, 3000),
    ("h4", 3000, 4000),
    ("h5", 4000, 5000),
)
LOW_WINDOWS = (
    ("l1", 5200, 5600),
    ("l2", 5600, STOP_NS),
)

# Two locked cases and the released control, with rails in (logic V, drive V) pairs.
CASES = (
    ("ss-cold-low", "ss", -40.0, ((2.97, 4.5),)),
    ("tt-room", "tt", 27.0, ((3.3, 2.0), (3.3, 5.0))),
)

IDRV = "-i(vsup_drv)"
PDRV = "-v(VDD_DRV)*i(vsup_drv)"
ILOAD = "i(vimeas)"
LOCKOUT = "v(x3.lockout)"

# (stem, unit, expression); the override study reads the drive-rail pair alone.
DRIVE_CURRENT_AND_POWER = (
    ("idrv", "A", IDRV),
    ("pdrv", "W", PDRV),
)
CURRENT_AND_POWER = DRIVE_CURRENT_AND_POWER + (("iload", "A", ILOAD),)


def window_name(stem, window, suffix):
    """One signal's average over one window: its JSON name and its SPICE label alike."""
    return f"{stem}_{window}_{suffix}"


def last_window_idrv(windows):
    """``hold.<idrv over the group's last window>``, as a derived row reads it."""
    return f"hold.{window_name('idrv', windows[-1][0], 'a')}"


def hold_body(out, source, *, dut=HERE / DUT_INCLUDE):
    """Render the hold body from schematic text, with includes relative to ``out``.

    ``dut`` is the DUT the body includes, the schematic one unless given.
    """
    lines = source.split("\n")
    switch_at, dut_at = source_includes(lines)
    for what, card, replacement in (
        ("IN pulse", PULSE, HOLD),
        ("IN drive", DRIVE, HOLD_DRIVE),
    ):
        found = lines.count(card)
        if found != 1:
            raise ValueError(
                f"Cannot identify the {what} in body.spice: expected the card "
                f"{card!r} exactly once, found {found}"
            )
        lines[lines.index(card)] = replacement
    for at, path in ((switch_at, HERE / SWITCH_INCLUDE), (dut_at, dut)):
        lines[at] = f'.include "{os.path.relpath(path, out)}"'
    return "\n".join((NOTE, *lines))


def operating_point(name, hold):
    rows = [
        expr(f"{stem}_{unit.lower()}", unit, expression)
        for stem, unit, expression in CURRENT_AND_POWER
    ]
    return {
        "name": name,
        "analysis": {"kind": "op", "args": ""},
        "reset": True,
        "alter": {"vhold": hold},
        "measurements": rows + [
            expr("vout_v", "V", "v(OUT)"),
            expr("lockout_v", "V", LOCKOUT),
            expr("vin_v", "V", "v(IN)"),
            expr("indrv_v", "V", "v(IN_DRV)"),
            expr("vdrv_v", "V", "v(VDD_DRV)"),
        ],
    }


def hold_transient():
    # par() is file-scope only, so average these expressions via named vectors.
    rows = [
        dict(expr(stem, unit, expression), intermediate=True)
        for stem, unit, expression in CURRENT_AND_POWER
    ]
    signals = [(stem, unit, stem) for stem, unit, _ in CURRENT_AND_POWER] + [
        ("vout", "V", "v(OUT)"),
        ("lockout", "V", LOCKOUT),
    ]
    for window, start, stop in HIGH_WINDOWS + LOW_WINDOWS:
        for stem, unit, vector in signals:
            rows.append(
                measurement(
                    window_name(stem, window, unit.lower()),
                    f"AVG {vector} FROM={start}n TO={stop}n",
                    unit,
                )
            )
    rows += [
        expr("idrv_peak_a", "A", f"vecmax({IDRV})"),
        expr("iload_peak_a", "A", f"vecmax({ILOAD})"),
        expr("vout_max_v", "V", "vecmax(v(OUT))"),
    ]
    return {
        "name": "hold",
        "analysis": {"kind": "tran", "args": TRAN},
        "reset": True,
        "measurements": rows,
    }


def lockout_hold_steps(op_rows=()):
    """The corner's three solves in order: both operating points, then the hold.

    ``op_rows`` are extra readings appended to each operating point, which
    gets its own copy of every row.
    """
    steps = []
    for name, hold in (("op_low", 0), ("op_high", 1)):
        step = operating_point(name, hold)
        step["measurements"] += [dict(row) for row in op_rows]
        steps.append(step)
    steps.append(hold_transient())
    return steps


def hold_current_comparisons():
    return [
        expr(
            "idrv_high_hold_minus_op_a",
            "A",
            f"{last_window_idrv(HIGH_WINDOWS)} - op_high.idrv_a",
        ),
        expr(
            "idrv_low_hold_minus_op_a",
            "A",
            f"{last_window_idrv(LOW_WINDOWS)} - op_low.idrv_a",
        ),
    ]


def request(process, temperature, rail_pairs):
    req = steps_envelope(
        BODY,
        {
            "process": process_entries([process]),
            "temperature_c": [temperature],
            "supply_v": paired_supply_v(rail_pairs),
        },
        lockout_hold_steps(),
        hold_current_comparisons(),
    )
    # A corner takes about two minutes; the shared 3000 s allowance would put
    # the two-corner job past the fleet's whole-job ceiling.
    req["options"]["timeout_s"] = UNIT_TIMEOUT_S
    return req


def generate(out):
    body = hold_body(out, (HERE / "body.spice").read_text())
    out.mkdir(parents=True, exist_ok=True)
    (out / BODY).write_text(body)
    for stem, *corner in CASES:
        write_request(out / f"request-{stem}.json", request(*corner))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("outdir", type=Path)
    try:
        generate(parser.parse_args().outdir.resolve())
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{parser.prog}: {exc}\n")
