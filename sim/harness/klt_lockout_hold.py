"""Lockout-hold bench shared by the standalone and UVLO override generators.

Render the schematic deck's 5 us IN hold and build the two operating
points, hold transient and drive-current comparisons for a caller's corners.
"""

from .klt_request import expr_measurement as expr, measurement, steps_envelope
from .schematic_deck import (
    IN_HIGH_NS,
    IN_PERIOD_NS,
    in_pulse,
    relative_include,
    source_includes,
)

# The schematic deck's two stimulus cards, and the hold that replaces them.
DRIVE = "bin IN GND_LOGIC V='v(VDD_LOGIC)*v(pls)'"
HOLD_HIGH_NS, STOP_NS = 5000, 6000
HOLD = (
    "* IN held high for 5 us; vhold lifts IN for the IN-high operating point only\n"
    f"{in_pulse(high_ns=HOLD_HIGH_NS, period_ns=2 * STOP_NS)}\n"
    "vhold hold 0 dc 0"
)
HOLD_DRIVE = "bin IN GND_LOGIC V='v(VDD_LOGIC)*(v(pls)+v(hold))'"
# Keep the original deck header so regenerated bodies match the archived hashes.
NOTE = (
    "* Lockout-hold body, rendered by gen_lockout_hold_requests.py from the deck\n"
    "* below. Its IN pulse is replaced by a 5 us hold at the stimulus cards; the\n"
    f"* header's {IN_HIGH_NS}n / {IN_PERIOD_NS}n pulse describes the source deck."
)
TRAN = f"0.1n {STOP_NS}n"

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


def current_vectors(signals=DRIVE_CURRENT_AND_POWER):
    """Currents and powers as fresh named vectors for a transient's cards to read."""
    return [
        dict(expr(stem, unit, expression), intermediate=True)
        for stem, unit, expression in signals
    ]


def hold_body(out, source, *, switch, dut):
    """Render the hold stimulus with switch and DUT includes relative to ``out``."""
    lines = source.split("\n")
    switch_at, dut_at = source_includes(lines)
    for what, card, replacement in (
        ("IN pulse", in_pulse(), HOLD),
        ("IN drive", DRIVE, HOLD_DRIVE),
    ):
        found = lines.count(card)
        if found != 1:
            raise ValueError(
                f"Cannot identify the {what} in body.spice: expected the card "
                f"{card!r} exactly once, found {found}"
            )
        lines[lines.index(card)] = replacement
    for at, path in ((switch_at, switch), (dut_at, dut)):
        lines[at] = relative_include(path, out)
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
    rows = current_vectors(CURRENT_AND_POWER)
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


def lockout_hold_request(body, corners, op_rows=()):
    """Compare each state's last hold window with its operating point."""
    hold = hold_transient()

    def step_and_comparison(state, level, windows):
        step = operating_point(f"op_{state}", level)
        step["measurements"].extend(dict(row) for row in op_rows)
        last_current = window_name("idrv", windows[-1][0], "a")
        comparison = expr(
            f"idrv_{state}_hold_minus_op_a",
            "A",
            f"{hold['name']}.{last_current} - {step['name']}.idrv_a",
        )
        return step, comparison

    low, low_comparison = step_and_comparison("low", 0, LOW_WINDOWS)
    high, high_comparison = step_and_comparison("high", 1, HIGH_WINDOWS)
    return steps_envelope(body, corners, [low, high, hold], [high_comparison, low_comparison])
