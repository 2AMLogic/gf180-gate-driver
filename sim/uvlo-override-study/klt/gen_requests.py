#!/usr/bin/env python3
"""Generate the `klt sim` requests of the UVLO override study (issue #1225).

Run with an output directory, e.g. sim/.work/uvlo-override. The circuit
bodies and every request are written there; the two DUTs and the PDK switch
include are referenced in place, so klt stages and hashes their bytes.

Two arms run the same four benches. ``committed`` is design/netlist/
gate_driver_core.spice as it stands. ``gated`` is ``dut-gated.spice`` beside
this script: the committed netlist with four edits, rendered here from the
committed file and checked against the committed copy before anything is
written, so a change to the design makes the study refuse rather than
measure a variant nobody reviewed. The edits:

* the output stage's first inverter becomes a two-input NAND of IN_DRV and
  the UVLO's ``uvlo_ok``: two parallel pfet_06v0 of W=4.4u, one per input,
  and two series nfet_06v0 of W=4.0u each, IN_DRV on the upper one;
* ``uvlo_ok`` leaves the uvlo cell as a fourth port and enters the output
  stage as a fifth;
* MPD goes from m=800 to m=8.

With lockout asserted the NAND output is high whatever IN_DRV does, and the
five inverters behind it turn MP6 off and MN6 on, so OUT is driven low by
the output stage's own pull-down instead of being won by an oversized
clamp. The sizing criterion is stated at SERIES_N_W and HOLD_OFF_M below.

The benches:

* ``hold`` -- the issue #1208 lockout-hold bench, imported from
  gate-driver-core-drive-with-uvlo/klt/gen_lockout_hold_requests.py and run
  unchanged on both arms at the 15 process x temperature corners, once per
  rail point of HOLD_RAILS: the IN-low and IN-high operating points and the
  5 us hold transient per corner.
* ``ramp`` -- VDD_DRV ramped 0 -> 4.5 -> 0 V (``lowline``, the issue's own
  ramp, which the cold slow corners never leave) and 0 -> 5.5 -> 0 V
  (``full``, released at every corner), with IN high, at two rates as the
  two steps of one request, over the three processes of RAMP_PROCESSES and
  the three temperatures.
* ``response`` -- VDD_DRV brought up over 1 us with IN high, then stepped
  down with the 1 nF load charged, two steps: 6.0 -> 1.8 V (the sign-off
  response bench's levels, locked at every corner) and 5.5 -> 4.5 V (the low
  line, locked only where the corner's own falling trip sits above 4.5 V),
  at the 15 corners.
* ``mpd-bleed`` -- the variant's XMPD card alone, its gate held at a rail
  level of BLEED_GATE_V, discharging the 1 nF load from BLEED_FROM_V, at
  the 15 corners: the fallback duty with MN6 taken away, which no full-block
  bench can isolate.
* ``drive`` -- the item-5 Sec.3 shards through harness.klt_drive
  .schematic_request, with the new gate nodes' extrema appended, so the
  released-state rows of the two arms compare point by point.

Deterministic. Stdlib plus the harness package; no ``klt``, no PDK, no
ngspice.
"""

import argparse
import hashlib
import importlib.util
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SIM = HERE.parents[1]  # sim/, for the harness package
sys.path.insert(0, str(SIM))
from harness.klt_drive import manifest, schematic_request  # noqa: E402
from harness.klt_request import process_entries, steps_envelope, write_request  # noqa: E402
from harness.schematic_deck import include_target, source_includes  # noqa: E402
from harness.uvlo_limits import FALLING_TYP, RESPONSE_MAX_S  # noqa: E402
from harness.uvlo_levels import LOCKOUT_LEVEL_V, OUT_LOW_V  # noqa: E402

# The issue #1208 generator, loaded by location: its hold body, operating
# point and hold transient are the lockout-hold bench this study reuses on
# both arms. Its directory is not a package.
CORE_KLT = SIM / "gate-driver-core-drive-with-uvlo" / "klt"
_spec = importlib.util.spec_from_file_location(
    "gen_lockout_hold_requests", CORE_KLT / "gen_lockout_hold_requests.py"
)
lockout_hold = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(lockout_hold)

COMMITTED_DUT = HERE.parents[2] / "design" / "netlist" / "gate_driver_core.spice"
GATED_DUT = HERE / "dut-gated.spice"
ARMS = {"committed": COMMITTED_DUT, "gated": GATED_DUT}
# How each arm names the UVLO's uvlo_ok net: an internal node of x3 in the
# committed DUT, the top-level port net the NAND reads in the variant, where
# ngspice collapses a subcircuit port onto its parent net.
UVLO_OK = {"committed": "x3.uvlo_ok", "gated": "uvlo_ok"}

# The sizing of the variant, stated once. The NAND replaces an inverter of
# pfet 4.4u over nfet 2.0u. Its two parallel pfets keep that pull-up: with
# uvlo_ok released (high) only the IN_DRV one conducts, so stage 1's
# pull-up is unchanged and the released-state delay should not move. Its
# two series nfets are 4.0u each, the width at which two equal series
# devices have the inverter's 2.0u of DC pull-down; the body-effect loss
# of the upper one is accepted and shows up in the drive comparison.
SERIES_N_W = "4.0u"
PARALLEL_P_W = "4.4u"
# The hold-off pull-down. In the variant it no longer fights MP6. It was
# chosen to hold OUT under the OUT-low proxy against the output stage's
# off-state leakage and, should the chain fail to discharge the 1 nF load,
# to bleed it there inside the response budget. The second duty is not met
# at low gate drive: the mpd-bleed bench measures where (README, item 5).
HOLD_OFF_M = 8

NOTE = (
    "* UVLO override study (issue #1225), rendered by"
    " sim/uvlo-override-study/klt/gen_requests.py."
)

# (stem, logic rail V, drive rail V). Below every measured falling trip
# (2.231 V, decision record 0018) at 1.0 and 2.0 V; 3.0 and 4.0 V at the
# nominal logic rail; then the item-5 low-line point, 2.97 / 4.50 V, where
# the cold slow corners lock today.
HOLD_RAILS = (
    ("vdrv1p0", 3.3, 1.0),
    ("vdrv2p0", 3.3, 2.0),
    ("vdrv3p0", 3.3, 3.0),
    ("vdrv4p0", 3.3, 4.0),
    ("lowline", 2.97, 4.5),
)
TEMPS = [-40.0, 27.0, 125.0]
PROCESSES = ["tt", "ff", "ss", "fs", "sf"]

# The ramp runs over the three processes x three temperatures that contain
# the coldest slow corner that locks on the low line today, the typical
# point, and the hottest fast point whose trips sit lowest.
RAMP_PROCESSES = ["ss", "tt", "ff"]
RAMP_NS = (("fast", 2000), ("slow", 20000))  # per edge
PLATEAU_NS = 5000
# (stem, top V, probe V): the issue's own ramp, 0 -> 4.50 V, which the cold
# slow corners never leave; and one to 5.5 V, above every measured rising
# trip (5.115 V), read where it crosses the low line on the way up.
RAMP_TOPS = (
    ("lowline", 4.5, 4.0),
    ("full", 5.5, 4.5),
)

# (step, start V, end V, trigger V): the sign-off response step and the
# low line. The trigger is the ratified typical falling trip for the step
# that crosses it and the step's midpoint for the one that does not.
RESPONSE_STEPS = (
    ("deep", 6.0, 1.8, FALLING_TYP),
    ("lowline", 5.5, 4.5, 5.0),
)
# The response bench brings VDD_DRV up from 0 V over STARTUP_NS before the
# step: from a cold operating point with IN high and the UVLO released, the
# variant's series-node n1s has no defined potential (both series nfets on,
# no current), and a transient started from that point aborts; a ramp lets
# the circuit reach the released state the way it would on a supply.
STARTUP_NS, STEP_AT_NS, STEP_EDGE_NS, RESPONSE_STOP_NS = 1000, 2000, 1, 3500
PROBE_BEFORE_NS, PROBE_AFTER_NS = 1900, 3400

# The item-5 shards of gate-driver-core-drive-with-uvlo/klt/gen_requests.py,
# restated: the seven corner selections with their DR-0016 / DR-0020 bounds.
LO, MID, HI = [2.97, 4.5], [3.3, 5.0], [3.63, 5.5]
DRIVE_SHARDS = (
    ("nominal", "main", ["tt", "ff", "fs", "sf"], TEMPS, [LO, MID, HI], None),
    ("nominal", "ss-warm-hot", ["ss"], [27.0, 125.0], [LO, MID, HI], None),
    ("nominal", "ss-cold-mid-high", ["ss"], [-40.0], [MID, HI], None),
    ("nominal", "ss-cold-low", ["ss"], [-40.0], [LO], {"ipeak_source_a": {"min": 0.45}}),
    ("stretch", "main", ["tt", "ff", "fs"], TEMPS, [[3.3, 6.0]], None),
    ("stretch", "slow-cold-mid", ["ss", "sf"], [-40.0, 27.0], [[3.3, 6.0]], None),
    ("stretch", "hot-slow", ["ss", "sf"], [125.0], [[3.3, 6.0]], {"ipeak_sink_a": {"min": 0.85}}),
)

IDRV = lockout_hold.IDRV
PDRV = lockout_hold.PDRV
# Per-unit ceiling and the job split it implies under the fleet's 3600 s
# whole-job ceiling: 300 s x 11 units + 120 s = 3420 s. The hold corner
# took 3-5 s on the fleet at issue #1208; the drive corner is shorter.
TIMEOUT_S = 300
MAX_UNITS_PER_JOB = 11


def expr(name, unit, expression, **extra):
    return {"name": name, "unit": unit, "expr": expression, **extra}


def spice(name, unit, command, **extra):
    return {"name": name, "unit": unit, "spice": f".meas tran {name} {command}", **extra}


# --- the variant DUT ---------------------------------------------------------


def _swap(text, old, new, what):
    found = text.count(old)
    if found != 1:
        raise ValueError(f"Cannot identify {what}: expected {old!r} exactly once, found {found}")
    return text.replace(old, new)


def gated_dut():
    """The committed DUT with the four edits, as text."""
    committed = COMMITTED_DUT.read_text()
    lines = committed.split("\n")

    def card(head):
        """The one two-line device card whose first line starts with ``head``."""
        found = [i for i, line in enumerate(lines) if line.startswith(head)]
        if len(found) != 1:
            raise ValueError(
                f"Cannot identify the {head.split()[0]} card: expected one line "
                f"starting {head!r}, found {len(found)}"
            )
        start = found[0]
        if start + 1 >= len(lines) or not lines[start + 1].startswith("+"):
            raise ValueError(f"Cannot identify the continuation of the {head.split()[0]} card")
        return start

    pull_up_at = card("XMP1 n1 IN_DRV VDD_DRV VDD_DRV pfet_06v0 ")
    pull_up = lines[pull_up_at]
    if f"W={PARALLEL_P_W} " not in pull_up:
        raise ValueError(f"XMP1 is not W={PARALLEL_P_W}: the pull-up sizing moved")
    second_p = _swap(pull_up, "XMP1 n1 IN_DRV ", "XMP1B n1 UVLO_OK ", "the XMP1 gate")

    series_at = card("XMN1 n1 IN_DRV GND_DRV GND_DRV nfet_06v0 ")
    first_n = _swap(
        _swap(lines[series_at], "XMN1 n1 IN_DRV GND_DRV GND_DRV ", "XMN1 n1 IN_DRV n1s GND_DRV ", "the XMN1 source"),
        "W=2.0u",
        f"W={SERIES_N_W}",
        "the XMN1 width",
    )
    second_n = _swap(first_n, "XMN1 n1 IN_DRV n1s GND_DRV ", "XMN1B n1s UVLO_OK GND_DRV GND_DRV ", "the series nfet")
    lines[series_at : series_at + 2] = [first_n, lines[series_at + 1], second_n, lines[series_at + 1]]
    lines[pull_up_at : pull_up_at + 2] = [pull_up, lines[pull_up_at + 1], second_p, lines[pull_up_at + 1]]

    hold_off_at = card("XMPD OUT lockout GND_DRV GND_DRV nfet_06v0 ")
    lines[hold_off_at + 1] = _swap(lines[hold_off_at + 1], " m=800", f" m={HOLD_OFF_M}", "the MPD multiplier")

    text = "\n".join(lines)
    for old, new, what in (
        ("x2 VDD_DRV IN_DRV OUT GND_DRV output_stage", "x2 VDD_DRV IN_DRV OUT GND_DRV uvlo_ok output_stage", "the output_stage instance"),
        ("x3 VDD_DRV OUT GND_DRV uvlo", "x3 VDD_DRV OUT GND_DRV uvlo_ok uvlo", "the uvlo instance"),
        (
            ".subckt output_stage VDD_DRV IN_DRV OUT GND_DRV\n",
            ".subckt output_stage VDD_DRV IN_DRV OUT GND_DRV UVLO_OK\n*.ipin UVLO_OK\n",
            "the output_stage ports",
        ),
        (
            ".subckt uvlo VDD_DRV OUT GND_DRV\n",
            ".subckt uvlo VDD_DRV OUT GND_DRV uvlo_ok\n*.opin uvlo_ok\n",
            "the uvlo ports",
        ),
    ):
        text = _swap(text, old, new, what)
    header = (
        "* gate_driver_core_gated.spice -- STUDY VARIANT of design/netlist/gate_driver_core.spice\n"
        "* (issue #1225). Rendered by sim/uvlo-override-study/klt/gen_requests.py\n"
        "* from the committed fragment; do not edit here, and do not adopt into\n"
        "* design/ without the operator's decision record. The committed fragment's\n"
        f"* sha256 is {hashlib.sha256(committed.encode()).hexdigest()}.\n"
        "*\n"
        "* Edits; everything after the blank line is the committed text, whose\n"
        "* header describes the committed design:\n"
        f"*   output_stage: XMP1 gains XMP1B (pfet_06v0 W={PARALLEL_P_W}, gate UVLO_OK);\n"
        f"*     XMN1 (W=2.0u, source GND_DRV) becomes XMN1 (W={SERIES_N_W}, source n1s,\n"
        f"*     gate IN_DRV) over XMN1B (W={SERIES_N_W}, gate UVLO_OK): a NAND of IN_DRV\n"
        "*     and UVLO_OK at n1. The ports gain UVLO_OK.\n"
        "*   uvlo: uvlo_ok, the second buffer's output, becomes the fourth port.\n"
        f"*   x2, x3: the uvlo_ok net joins the instances. MPD: m=800 -> m={HOLD_OFF_M}.\n"
    )
    return header + "\n" + text


def check_gated_dut():
    """Refuse a committed variant that no longer matches the committed design."""
    rendered = gated_dut()
    if not GATED_DUT.exists() or GATED_DUT.read_text() != rendered:
        raise ValueError(
            f"{GATED_DUT.name} does not match the variant rendered from "
            f"{COMMITTED_DUT.relative_to(COMMITTED_DUT.parents[2])}; rerun with --refresh-dut"
        )


# --- circuit bodies ----------------------------------------------------------


def _include(path, out):
    return f'.include "{os.path.relpath(path, out)}"'


def _dut_line(lines):
    """The one active include of the committed DUT fragment, as ``lines`` index."""
    found = [
        i
        for i, line in enumerate(lines)
        if (include_target(line) or "").strip('"').endswith("design/netlist/gate_driver_core.spice")
    ]
    if len(found) != 1:
        raise ValueError(f"Cannot identify the DUT include in the hold body: found {len(found)}")
    return found[0]


RAMP_BODY = """{note}
* VDD_DRV ramps 0 -> {top} -> 0 V (the request's steps set the rate); the
* logic rail is present from t=0 and IN is high from t=0, the worst case
* for a ramp. 1 nF load and ground tie are the item-5 bench's.
.options reltol=1e-4

.include "{switch}"
.include "{dut}"

vsup_logic VDD_LOGIC 0        dc 3.3
vgnd_logic GND_LOGIC 0        dc 0
rgndtie    GND_LOGIC GND_DRV  1m
vin        IN GND_LOGIC       dc 3.3
vsup_drv   VDD_DRV 0          pwl(0 0 20u 5.5 25u 5.5 45u 0 50u 0)

vimeas OUT outcap
cload outcap GND_DRV 1n
"""

RESPONSE_BODY = """{note}
* VDD_DRV rises from 0 V to the rail over {startup}n, holds to {at}n, then
* steps down with a {edge}n edge (the request's steps set the levels); IN is
* high throughout and the 1 nF load is charged to the rail before the step.
* Logic rail, ground tie and load are the ramp body's.
.options reltol=1e-4

.include "{switch}"
.include "{dut}"

vsup_logic VDD_LOGIC 0        dc 3.3
vgnd_logic GND_LOGIC 0        dc 0
rgndtie    GND_LOGIC GND_DRV  1m
vin        IN GND_LOGIC       dc 3.3
vsup_drv   VDD_DRV 0          pwl(0 0 {startup}n 6.0 {at}n 6.0 {after}n 1.8 {stop}n 1.8)

vimeas OUT outcap
cload outcap GND_DRV 1n
"""

# The stand-alone bleed: the load starts at BLEED_FROM_V and XMPD's gate is
# the locked `lockout` level, which follows the rail. 1.0 - 4.5 V are the
# rails of the lockout-hold bench, 1.8 V the deep response step's end.
BLEED_GATE_V = [1.0, 1.8, 2.0, 2.5, 3.0, 4.0, 4.5]
BLEED_FROM_V = 5.0
BLEED_STOP_NS = 20000

BLEED_BODY = """{note}
* The gated variant's XMPD card alone (source and body grounded) with its
* gate at the locked level and the 1 nF load precharged (UIC): no output
* stage, so MN6 cannot help.
.options reltol=1e-4

.include "{switch}"

vgnd_drv   GND_DRV 0          dc 0
vgate      lockout 0          dc 4.5
cload      OUT GND_DRV        1n
.ic v(OUT)={start:g}

{card}
"""


def bleed_body(out):
    """The stand-alone body, its device card cut from the rendered variant."""
    lines = gated_dut().split("\n")
    at = next(i for i, line in enumerate(lines) if line.startswith("XMPD "))
    return BLEED_BODY.format(
        note=NOTE,
        switch=os.path.relpath(CORE_KLT / "design.ngspice", out),
        start=BLEED_FROM_V,
        card="\n".join(lines[at : at + 2]),
    )


def bodies(out, files):
    """Render every body for ``out`` into ``files``; return {arm: {bench: name}}."""
    names = {}
    for arm, dut in ARMS.items():
        names[arm] = {}
        deck = (CORE_KLT / "body.spice").read_text()
        switch_at, dut_at = source_includes(deck)
        lines = deck.split("\n")
        lines[switch_at] = _include(CORE_KLT / "design.ngspice", out)
        lines[dut_at] = _include(dut, out)
        names[arm]["drive"] = f"body-drive-{arm}.spice"
        files[names[arm]["drive"]] = "\n".join((NOTE, *lines))
        hold = lockout_hold.hold_body(out).split("\n")
        hold[_dut_line(hold)] = _include(dut, out)
        names[arm]["hold"] = f"body-hold-{arm}.spice"
        files[names[arm]["hold"]] = "\n".join(hold)
        for bench, template in (("ramp", RAMP_BODY), ("response", RESPONSE_BODY)):
            names[arm][bench] = f"body-{bench}-{arm}.spice"
            files[names[arm][bench]] = (
                template.format(
                    note=NOTE,
                    switch=os.path.relpath(CORE_KLT / "design.ngspice", out),
                    dut=os.path.relpath(dut, out),
                    top=5.5,
                    startup=STARTUP_NS,
                    at=STEP_AT_NS,
                    edge=STEP_EDGE_NS,
                    after=STEP_AT_NS + STEP_EDGE_NS,
                    stop=RESPONSE_STOP_NS,
                )
            )
    return names


# --- requests ----------------------------------------------------------------


def _split(req):
    """Bound a unit and split the job under the fleet's whole-job ceiling."""
    req["options"]["timeout_s"] = TIMEOUT_S
    req["batch"]["max_units_per_job"] = MAX_UNITS_PER_JOB
    return req


def _pwl(points):
    """A PWL as klt's ``alter`` wants it: times in seconds, levels in volts.

    ``points`` alternate time in ns and level in V, the body's own spelling;
    klt emits ``alter @vsup_drv[pwl] = [...]`` as one flat vector in seconds.
    """
    return [value * 1e-9 if i % 2 == 0 else value for i, value in enumerate(points)]


def _currents():
    """The drive-rail current and power as vectors the step's cards read."""
    return [
        dict(expr("idrv", "A", IDRV), intermediate=True),
        dict(expr("pdrv", "W", PDRV), intermediate=True),
    ]


def hold_request(body, arm, logic, drive):
    """The issue #1208 three-step corner over the 15 process x temperature points."""
    steps = []
    for name, hold in (("op_low", 0), ("op_high", 1)):
        step = lockout_hold.operating_point(name, hold)
        step["measurements"].append(expr("uvlo_ok_v", "V", f"v({UVLO_OK[arm]})"))
        steps.append(step)
    steps.append(lockout_hold.hold_transient())
    return _split(
        steps_envelope(
            body,
            {
                "process": process_entries(PROCESSES),
                "temperature_c": list(TEMPS),
                "supply_v": {"vsup_logic": [logic], "vsup_drv": [drive]},
            },
            steps,
            [
                expr("idrv_high_hold_minus_op_a", "A", "hold.idrv_h5_a - op_high.idrv_a"),
                expr("idrv_low_hold_minus_op_a", "A", "hold.idrv_l2_a - op_low.idrv_a"),
            ],
        )
    )


def ramp_step(name, ramp_ns, ramp_top, probe_v):
    top = ramp_ns
    plateau_end = ramp_ns + PLATEAU_NS
    down_end = plateau_end + ramp_ns
    stop = down_end + PLATEAU_NS
    pwl = _pwl((0, 0, top, ramp_top, plateau_end, ramp_top, down_end, 0, stop, 0))
    probe = f"v(VDD_DRV)={probe_v:g}"
    rows = _currents() + [
        spice("vout_max_up_v", "V", f"MAX v(OUT) FROM=0 TO={top}n"),
        spice("vout_at_probe_up_v", "V", f"FIND v(OUT) WHEN {probe} RISE=1"),
        spice("vout_at_probe_dn_v", "V", f"FIND v(OUT) WHEN {probe} FALL=1"),
        spice("idrv_at_probe_up_a", "A", f"FIND idrv WHEN {probe} RISE=1"),
        spice("idrv_at_probe_dn_a", "A", f"FIND idrv WHEN {probe} FALL=1"),
        spice("idrv_max_up_a", "A", f"MAX idrv FROM=0 TO={top}n"),
        spice("pdrv_avg_up_w", "W", f"AVG pdrv FROM=0 TO={top}n"),
        spice("t_lockout_fall_s", "s", f"WHEN v(x3.lockout)={LOCKOUT_LEVEL_V:g} FALL=1", on_unreached="null"),
        dict(
            spice(
                "out_above_0p5_s",
                "s",
                f"TRIG v(OUT) VAL={OUT_LOW_V:g} RISE=1 TARG v(OUT) VAL={OUT_LOW_V:g} FALL=1",
                on_unreached="null",
            ),
            plausible_range={"min": 0},
        ),
        dict(
            spice(
                "response_dn_s",
                "s",
                f"TRIG v(x3.lockout) VAL={LOCKOUT_LEVEL_V:g} RISE=1 TD={plateau_end}n "
                f"TARG v(OUT) VAL={OUT_LOW_V:g} FALL=1 TD={plateau_end}n",
                on_unreached="null",
            ),
            plausible_range={"min": 0},
            limits={"max": RESPONSE_MAX_S},
        ),
    ]
    return {
        "name": name,
        "analysis": {"kind": "tran", "args": f"0.1n {stop}n"},
        "reset": True,
        "alter": {"vsup_drv": {"pwl": pwl}},
        "measurements": rows,
    }


def ramp_request(body, ramp_top, probe_v):
    return _split(
        steps_envelope(
            body,
            {"process": process_entries(RAMP_PROCESSES), "temperature_c": list(TEMPS)},
            [ramp_step(name, ns, ramp_top, probe_v) for name, ns in RAMP_NS],
            [expr(f"e_ramp_up_{name}_j", "J", f"{name}.pdrv_avg_up_w * {ns * 1e-9:g}") for name, ns in RAMP_NS],
        )
    )


def response_step(arm, name, start, end, trig):
    pwl = _pwl((0, 0, STARTUP_NS, start, STEP_AT_NS, start, STEP_AT_NS + STEP_EDGE_NS, end, RESPONSE_STOP_NS, end))
    since = f" TD={STEP_AT_NS}n"
    rows = _currents() + [
        dict(
            spice(
                "response_s",
                "s",
                f"TRIG v(VDD_DRV) VAL={trig:g} FALL=1{since} "
                f"TARG v(OUT) VAL={OUT_LOW_V:g} FALL=1{since}",
                on_unreached="null",
            ),
            spec_row="uvlo",
            plausible_range={"min": 0},
            limits={"max": RESPONSE_MAX_S},
        ),
        spice("vout_start_v", "V", f"FIND v(OUT) AT={PROBE_BEFORE_NS}n"),
        spice("vout_end_v", "V", f"FIND v(OUT) AT={PROBE_AFTER_NS}n"),
        spice("lockout_start_v", "V", f"FIND v(x3.lockout) AT={PROBE_BEFORE_NS}n"),
        spice("lockout_end_v", "V", f"FIND v(x3.lockout) AT={PROBE_AFTER_NS}n"),
        spice("uvlo_ok_end_v", "V", f"FIND v({UVLO_OK[arm]}) AT={PROBE_AFTER_NS}n"),
        spice("idrv_max_a", "A", "MAX idrv"),
        spice("idrv_end_a", "A", f"FIND idrv AT={PROBE_AFTER_NS}n"),
        spice(
            "t_uvlo_ok_fall_s",
            "s",
            f"WHEN v({UVLO_OK[arm]})={LOCKOUT_LEVEL_V:g} FALL=1{since}",
            on_unreached="null",
        ),
        spice("t_vout_fall_s", "s", f"WHEN v(OUT)={OUT_LOW_V:g} FALL=1{since}", on_unreached="null"),
    ]
    return {
        "name": name,
        "analysis": {"kind": "tran", "args": f"0.05n {RESPONSE_STOP_NS}n"},
        "reset": True,
        "alter": {"vsup_drv": {"pwl": pwl}},
        "measurements": rows,
    }


def response_request(body, arm):
    return _split(
        steps_envelope(
            body,
            {"process": process_entries(PROCESSES), "temperature_c": list(TEMPS)},
            [response_step(arm, *step) for step in RESPONSE_STEPS],
            [],
        )
    )


def bleed_request(body):
    step = {
        "name": "bleed",
        "analysis": {"kind": "tran", "args": f"0.1n {BLEED_STOP_NS}n uic"},
        "measurements": [
            dict(
                spice("t_out_low_s", "s", f"WHEN v(OUT)={OUT_LOW_V:g} FALL=1", on_unreached="null"),
                limits={"max": RESPONSE_MAX_S},
            ),
            spice("vout_at_budget_v", "V", f"FIND v(OUT) AT={RESPONSE_MAX_S * 1e9:g}n"),
            spice("vout_end_v", "V", f"FIND v(OUT) AT={BLEED_STOP_NS}n"),
        ],
    }
    req = steps_envelope(
        body,
        {
            "process": process_entries(PROCESSES),
            "temperature_c": list(TEMPS),
            "supply_v": {"vgate": list(BLEED_GATE_V)},
        },
        [step],
        [],
    )
    # 105 one-device units run in seconds each, so they go as one fleet job:
    # 105 x 30 s + 120 s = 3270 s, under the 3600 s whole-job ceiling.
    req["options"]["timeout_s"] = 30
    req["batch"]["max_units_per_job"] = len(PROCESSES) * len(TEMPS) * len(BLEED_GATE_V)
    return req


def oxide_rows(arm):
    """Extrema of the UVLO_OK gate and, in the variant, the series node.

    Reported, not graded: spec/gate-driver.md Sec.2.3's 6.0 V ceiling is a
    DC bound and the committed IN_DRV node already rides it at the stretch
    rail (decision record 0014); the README reads these against it.
    """
    nodes = [("uvlo_ok", UVLO_OK[arm])]
    if arm == "gated":
        nodes.append(("n1s", "x2.n1s"))
    rows = []
    for stem, node in nodes:
        rows.append(expr(f"{stem}_max_v", "V", f"vecmax(v({node}))"))
        rows.append(expr(f"{stem}_min_v", "V", f"vecmin(v({node}))"))
    return rows


def drive_requests(tb, body_by_arm):
    reqs = {}
    for tier, shard, processes, temps, points, overrides in DRIVE_SHARDS:
        for arm in ARMS:
            req = schematic_request(
                tb,
                processes,
                temps,
                [point[0] for point in points],
                [point[1] for point in points],
                tier,
                overrides=overrides,
            )
            req["netlist"] = body_by_arm[arm]
            req["measurements"] += oxide_rows(arm)
            reqs[f"request-drive-{arm}-{tier}-{shard}.json"] = _split(req)
    return reqs


def generate(out, refresh_dut=False):
    """Render everything, then write: a refusal leaves no output directory."""
    if refresh_dut:
        GATED_DUT.write_text(gated_dut())
    check_gated_dut()
    files = {}
    names = bodies(out, files)
    files["body-mpd-bleed.spice"] = bleed_body(out)
    requests = {"request-mpd-bleed.json": bleed_request("body-mpd-bleed.spice")}
    for stem, logic, drive in HOLD_RAILS:
        for arm in ARMS:
            requests[f"request-hold-{arm}-{stem}.json"] = hold_request(names[arm]["hold"], arm, logic, drive)
    for arm in ARMS:
        for stem, ramp_top, probe_v in RAMP_TOPS:
            requests[f"request-ramp-{arm}-{stem}.json"] = ramp_request(names[arm]["ramp"], ramp_top, probe_v)
        requests[f"request-response-{arm}.json"] = response_request(names[arm]["response"], arm)
    requests.update(drive_requests(manifest(CORE_KLT), {arm: names[arm]["drive"] for arm in ARMS}))
    out.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        (out / name).write_text(text)
    for name, req in requests.items():
        write_request(out / name, req)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("outdir", type=Path)
    parser.add_argument(
        "--refresh-dut",
        action="store_true",
        help="rewrite the committed dut-gated.spice from the committed design",
    )
    args = parser.parse_args()
    try:
        generate(args.outdir.resolve(), args.refresh_dut)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{parser.prog}: {exc}\n")
