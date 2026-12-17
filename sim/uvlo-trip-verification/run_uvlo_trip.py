#!/usr/bin/env python3
"""Run the standalone UVLO comparator/reference PVT trip-voltage sweep (issue #220).

Measures design/uvlo.sch's rising/falling trip voltage, hysteresis, and
lockout response time against spec/decision-records/0001-block-interface-
and-uvlo-parameters.md Decisions 4-5, across the full -40/27/125 degC x
process PVT axis (this cell has no two-rail supply of its own to sweep --
its only supply IS VDD_DRV, the quantity under test -- so the "supply" axis
of CLAUDE.md's PVT matrix is this script's own internal transient ramp of
VDD_DRV, not the harness's +/-10% tied-supply grid; see sim/README.md's
`nosupply` convention).

Like sim/device-mv-fet/run_device_mv_fet.py (the precedent for a campaign
that does not fit sim/harness/runner.compose_deck's single `op`-measurement-
per-PVT-point grid), this experiment drives sim/harness's library (pdk.py,
corners.py, report.py) directly instead of going through sim/run_corners.py.
testbench/tb.json still documents this experiment for harness discovery
(`python3 sim/run_corners.py --list`) and runs a representative op-point
subset for a generic-CLI sanity check
(`python3 sim/run_corners.py uvlo-trip-verification`); it is not what
produces the record below.

Why a transient ramp, not a `.dc` sweep: design/uvlo.sch's comparator is a
regenerative (Schmitt-trigger-style) positive-feedback circuit by design --
that is what creates decision record 0001 Decision 4's hysteresis. A raw
`.dc` sweep asks ngspice to find a *single* nonlinear DC operating point at
each swept value via Newton continuation from the previous point; near a
bistable circuit's actual flip point that continuation becomes numerically
close to singular and requires repeated gmin-stepping recovery at nearly
every point in the transition region, observed directly while developing
this script to take several minutes (or longer) per corner and once
required manual intervention to abort. A slow transient triangle-wave ramp
of VDD_DRV (this script's `_hysteresis_deck`) sidesteps this entirely: the
circuit's own (small, on-die) parasitic capacitances provide the transient
continuity a real hysteretic circuit needs, and the sweep rate (0V -> 6V
over 20us, then back) is many orders of magnitude slower than the
comparator's own bandwidth, so it is quasi-static in every sense that
matters for a trip-voltage measurement. This is standard practice for
characterizing hysteretic comparators and is *not* a shortcut against
decision record 0001's <500ns response-time target, which is measured
separately (`_response_deck`) with a fast (1ns) VDD_DRV step.

Usage:
    PDK_ROOT=... PDK=gf180mcuD sim/uvlo-trip-verification/run_uvlo_trip.py
"""

from __future__ import annotations

import functools
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from harness import campaign as harness_campaign  # noqa: E402
from harness import pdk as harness_pdk  # noqa: E402
from harness import runner as harness_runner  # noqa: E402
from harness.corners import CORNER_SETS  # noqa: E402
from harness.corners import CORNERS  # noqa: E402
from harness.corners import DEFAULT_TEMPERATURES_C  # noqa: E402
from harness.script_helpers import first_crossing as _first_crossing  # noqa: E402
from harness.script_helpers import fixed  # noqa: E402
from harness.script_helpers import column as _column  # noqa: E402
from harness.script_helpers import control_preamble as _control_preamble  # noqa: E402
from harness.script_helpers import corner_shim as _corner_shim  # noqa: E402
from harness.script_helpers import parse_dc_tables as _parse_dc_tables  # noqa: E402
from harness.script_helpers import range_verdict as _range_verdict  # noqa: E402
from harness.script_helpers import run_ngspice as _run_ngspice  # noqa: E402
from harness.uvlo_levels import LOCKOUT_LEVEL_V  # noqa: E402
from harness.uvlo_levels import OUT_LOW_V  # noqa: E402
from harness.uvlo_limits import FALLING_RANGE  # noqa: E402
from harness.uvlo_limits import FALLING_TYP  # noqa: E402
from harness.uvlo_limits import RESPONSE_MAX_S  # noqa: E402
from harness.uvlo_limits import RISING_RANGE  # noqa: E402
from harness.uvlo_transient import RESPONSE_STOP_S  # noqa: E402
from harness.uvlo_transient import RESPONSE_TRAN_ARGS  # noqa: E402
from harness.uvlo_transient import TRIP_TRAN_ARGS  # noqa: E402

# gf180mcu top-level MOS `.LIB` sections in sm141064.ngspice -- same five
# names sim/harness/corners.py's module docstring confirms already bundle
# the thick-oxide nfet_06v0/pfet_06v0 corner overlay this cell's devices use.
# Both axes are read off the harness (issue #745) so this sweep and the
# `klt sim` requests cannot drift: the MOS section (`sections[0]`, the
# MOS-first order corners.py documents) of each corner in the ordered `mos`
# set, and the harness's default temperatures.
SECTIONS = [CORNERS[name].sections[0] for name in CORNER_SETS["mos"]]
TEMPS = list(DEFAULT_TEMPERATURES_C)

DUT = HERE.parent.parent / "design" / "netlist" / "uvlo.spice"

# decision record 0001 Decision 4/5 targets. The three scored bounds --
# FALLING_RANGE, RISING_RANGE, RESPONSE_MAX_S (issue #727) -- and the typical
# falling trip FALLING_TYP (issue #809) are harness/uvlo_limits.py's (imported
# above), the same single definition the `klt sim` request generator in
# klt/gen_requests.py uses for its item-5 limits and fixed response trigger.
# The two typicals below still have only this runner's record prose as a
# consumer; nothing is graded against them.
RISING_TYP = 3.9
HYST_TYP = 0.3

# The Decision 4/5 paragraph every record of this claim opens its results
# section with, rendered from the constants above instead of carrying a second
# hand-typed copy of the same ratified figures (issue #454). The copy that
# reaches append-only evidence is this one, so it is the copy that has to read
# the block. Rendered by its own function -- not inline in build_record() -- so
# sim/test_gen_requests.py can pin it against the committed record
# byte-for-byte without composing a whole record, and can change a target and
# render again to see the paragraph follow it (issue #829).
def _dr0001_targets_prose() -> str:
    return (
        f"Decision record 0001 Decision 4: falling typ {FALLING_TYP:g}V / "
        f"worst-case corner range {FALLING_RANGE[0]:g}-{FALLING_RANGE[1]:g}V; "
        f"rising typ {RISING_TYP:g}V / worst-case corner range "
        f"{RISING_RANGE[0]:g}-{RISING_RANGE[1]:g}V; hysteresis typ "
        f"{HYST_TYP * 1e3:g}mV (no stated worst-case *range* for hysteresis, so "
        "it is reported but not scored, matching the convention "
        "`sim/device-mv-fet/run_device_mv_fet.py` uses for Cgg/Cgd/Ron). "
        f"Decision 5: response time < {RESPONSE_MAX_S * 1e9:g}ns, scored at every "
        "corner. Each point's verdict is **PASS** only if falling AND rising both "
        "land inside their stated worst-case range AND response time is under "
        f"{RESPONSE_MAX_S * 1e9:g}ns; a single measurement outside its bound fails "
        "that corner."
    )

RAMP_PEAK_V = 6.0
RAMP_EDGE_S = 20e-6

# Response-time step deck: from a voltage guaranteed above every measured
# corner's rising threshold (issue #220's own PVT sweep found a worst case
# of ~5.11V at ss/-40C) down to one guaranteed below every measured corner's
# falling threshold (worst case ~2.23V at ff/125C), with margin on both ends.
# The two levels the extractors below read at -- the lockout crossing
# (LOCKOUT_LEVEL_V) and the OUT-low proxy (OUT_LOW_V) -- are
# harness/uvlo_levels.py's (imported above), the same single definition the
# `klt sim` request generator in klt/gen_requests.py writes into its item-5
# trip and response requests (issue #744). The response trigger is deliberately
# not shared: this runner times from each corner's own measured falling trip,
# the generator from the fixed typical trip.
STEP_HIGH_V = 6.0
STEP_LOW_V = 1.8
STEP_EDGE_START_S = 500e-9
STEP_EDGE_END_S = 501e-9
# The low hold ends at the response deck's analysis stop,
# harness/uvlo_transient.py's RESPONSE_STOP_S (imported above) -- the number
# that module also formats into RESPONSE_TRAN_ARGS -- so one edit to the stop
# moves the source card and the `tran` line together (issue #993).

# The OUT boundary condition both standalone decks stage (see
# testbench/uvlo_trip_tb.spice's header for why): a weak pull-up standing in
# for "something external trying to hold OUT high", plus a small
# gate-load-scale capacitance. Each value is spelled once here, the way its
# card states it, and read twice -- by `_deck`, which renders the `rpu` and
# `cload` cards, and by `build_record`, which discloses the same load in the
# record's extraction-method line (issue #1026) -- so an edit to the deck
# cannot leave the append-only record describing a load the run did not use.
OUT_PULLUP = "100k"
OUT_LOAD_CAP = "6f"


# --------------------------------------------------------------------------
# Deck composition
# --------------------------------------------------------------------------


def _dut_text(data: bytes) -> str:
    """The DUT bytes `main` captured as the text a deck splices in.

    Decoded the way ``Path.read_text`` decoded the live netlist on every
    render before issue #983 -- UTF-8, every line ending normalized to
    ``\\n`` -- so rendering from one read leaves each deck body byte for byte
    what the per-leg reads staged.
    """
    return data.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")


def _deck(stimulus: str, tran_args: str, prints: str, dut: str) -> str:
    """One standalone deck, everything but the corner shim `_run_corner` adds.

    Both decks of a grid point differ only in `stimulus` (the experiment's
    own `vsup` line under its header comment), `tran_args` (its one `tran`
    command) and `prints` (the `print` lines its extractor reads); the
    ground source, the OUT boundary condition, the DUT and the `.control`
    scaffolding around them are written once, here. The boundary
    condition's two values are `OUT_PULLUP` and `OUT_LOAD_CAP` -- the ones
    `build_record` discloses in the record's extraction-method line. `dut`
    is the DUT text (`_dut_text` of the bytes `main` captured before the
    first corner, issue #983); nothing on this path reads the live netlist.
    """
    return (
        stimulus
        + "vgnd GND_DRV 0 dc 0\n"
        "* Minimal OUT boundary condition (see testbench/uvlo_trip_tb.spice's\n"
        "* header for why): a weak attempt to hold OUT high, plus a small\n"
        "* gate-load-scale capacitance.\n"
        f"rpu VDD_DRV OUT {OUT_PULLUP}\n"
        f"cload OUT GND_DRV {OUT_LOAD_CAP}\n"
        + dut
        + "\n.control\n"
        + _control_preamble()
        + f"tran {tran_args}\n"
        + prints
        + "quit\n.endc\n"
    )


def _trip_tran_args(ramp_end_us: float) -> str:
    """Keep the shared step and window, extending the stop for a longer ramp."""
    step, stop = TRIP_TRAN_ARGS.split()
    value = stop.lower().removesuffix("s")
    # SPICE times can be bare seconds or use an engineering suffix.
    scale_us = {"m": 1e3, "u": 1.0, "n": 1e-3, "p": 1e-6, "f": 1e-9}
    if value[-1] in scale_us:
        stop_us = float(value[:-1]) * scale_us[value[-1]]
    else:
        stop_us = float(value) * 1e6
    if ramp_end_us > stop_us:
        return f"{step} {ramp_end_us:g}u"
    return TRIP_TRAN_ARGS


# The ngspice vectors each of the decks' three `print` blocks lists, in the
# order the block prints them and spelled as the deck spells them. Each list
# is the one definition of its block (issue #1015): `_print` renders the
# command from it, and the extractors derive the header they look the block's
# table up by from the same list, so reordering a block for diagnostics is one
# edit here rather than a matching lookup and index edit.
HYSTERESIS_RAMP_VECTORS = ("VDD_DRV", "ndiv", "nref")
HYSTERESIS_STATE_VECTORS = ("lockout", "uvlo_ok", "OUT")
RESPONSE_VECTORS = ("VDD_DRV", "lockout", "OUT")


def _print(vectors: tuple[str, ...]) -> str:
    """The newline-terminated ``print`` command listing `vectors`."""
    return "print " + " ".join(f"v({name})" for name in vectors) + "\n"


def _hysteresis_deck(dut: str) -> str:
    """The triangle-wave deck body, rendered from the DUT text `dut`."""
    edge_us = RAMP_EDGE_S * 1e6
    ramp_end_us = 2 * edge_us
    return _deck(
        f"* Triangle-wave VDD_DRV ramp: 0V -> {RAMP_PEAK_V:g}V over {edge_us:g}us, "
        f"then back to 0V\n"
        f"* over another {edge_us:g}us -- quasi-static relative to the "
        "comparator's own\n"
        "* bandwidth (see module docstring for why a transient ramp, not a\n"
        "* .dc sweep).\n"
        f"vsup VDD_DRV 0 pwl(0 0 {edge_us:g}u {RAMP_PEAK_V:g} {ramp_end_us:g}u 0)\n",
        _trip_tran_args(ramp_end_us),
        _print(HYSTERESIS_RAMP_VECTORS) + _print(HYSTERESIS_STATE_VECTORS),
        dut,
    )


def _response_deck(dut: str) -> str:
    """The step deck body, rendered from the DUT text `dut`."""
    return _deck(
        f"* Fast VDD_DRV step: {STEP_HIGH_V}V (released at every measured\n"
        f"* corner) held until {STEP_EDGE_START_S * 1e9:g}ns, then a "
        f"{(STEP_EDGE_END_S - STEP_EDGE_START_S) * 1e9:g}ns edge down to\n"
        f"* {STEP_LOW_V}V (locked out at every measured corner) -- decision\n"
        "* record 0001 Decision 5's <500ns response-time target.\n"
        f"vsup VDD_DRV 0 pwl(0 {STEP_HIGH_V:g} {STEP_EDGE_START_S:g} {STEP_HIGH_V:g}"
        f" {STEP_EDGE_END_S:g} {STEP_LOW_V:g} {RESPONSE_STOP_S:g} {STEP_LOW_V:g})\n",
        RESPONSE_TRAN_ARGS,
        _print(RESPONSE_VECTORS),
        dut,
    )


def _run_corner(body: str, pdk: harness_pdk.Pdk, section: str, temp_c: float, tag: str) -> str:
    """Run `body` (a full deck minus the corner shim) through ngspice."""
    with tempfile.TemporaryDirectory(prefix=f"uvlo-trip-{tag}-") as tmp:
        work = Path(tmp)
        deck = work / f"{tag}.spice"
        deck.write_text(
            f"* uvlo-trip-verification -- {tag} deck\n"
            + _corner_shim(
                pdk,
                [section],
                temp_c,
                script="run_uvlo_trip.py",
                # sim/README.md's harness-wide transient tolerance convention
                # (issue #156) -- this script bypasses runner.compose_deck so
                # it must apply the same default by hand.
                extra_lines=[f".options reltol={harness_runner.DEFAULT_TRAN_RELTOL}"],
            )
            + body
            + ".end\n",
            encoding="utf-8",
        )
        return _run_ngspice(work, deck.name, f"{section} @ {temp_c} C")


# --------------------------------------------------------------------------
# Parsing
# --------------------------------------------------------------------------


def _merged_series(log: str) -> dict[tuple[str, ...], list[list[float]]]:
    """Merge same-header table chunks (ngspice re-prints the header every
    ``height`` rows in batch-mode ASCII output) into one continuous series
    per distinct header."""
    series: dict[tuple[str, ...], list[list[float]]] = {}
    for header, rows in _parse_dc_tables(log):
        series.setdefault(tuple(header), []).extend(rows)
    return series


def _vector(name: str) -> str:
    """`name`'s column as ngspice's batch-mode ASCII table header spells it."""
    return f"v({name.lower()})"


def _table_header(vectors: tuple[str, ...]) -> tuple[str, ...]:
    """The `_merged_series` key of a `print` of `vectors`: ngspice's leading
    `time` column, then the vectors as their table header spells them."""
    return ("time", *(_vector(name) for name in vectors))


def _interp(xs: list[float], ys: list[float], x: float | None) -> float | None:
    if x is None:
        return None
    for i in range(1, len(xs)):
        if xs[i - 1] <= x <= xs[i]:
            x0, x1 = xs[i - 1], xs[i]
            y0, y1 = ys[i - 1], ys[i]
            return y0 if x1 == x0 else y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return None


def extract_hysteresis(log: str) -> dict:
    series = _merged_series(log)
    ramp = _table_header(HYSTERESIS_RAMP_VECTORS)
    state = _table_header(HYSTERESIS_STATE_VECTORS)
    t1, t2 = series[ramp], series[state]
    time1 = _column(ramp, t1, "time")
    vdd = _column(ramp, t1, _vector("VDD_DRV"))
    time2 = _column(state, t2, "time")
    lockout = _column(state, t2, _vector("lockout"))
    if time1 != time2:
        raise RuntimeError("hysteresis deck: mismatched time axes between print blocks")

    imax = vdd.index(max(vdd))
    lock_up, time_up = lockout[: imax + 1], time1[: imax + 1]
    lock_dn, time_dn = lockout[imax:], time1[imax:]

    # Rising half: lockout starts HIGH (locked out) and falls through the
    # absolute threshold as VDD_DRV climbs past the RISING trip point.
    t_rise = _first_crossing(time_up, lock_up, LOCKOUT_LEVEL_V, rising=False)
    # Falling half: lockout starts LOW (released) and rises back through the
    # threshold as VDD_DRV drops past the FALLING trip point.
    t_fall = _first_crossing(time_dn, lock_dn, LOCKOUT_LEVEL_V, rising=True)

    v_rise = _interp(time1, vdd, t_rise)
    v_fall = _interp(time1, vdd, t_fall)
    hyst = (v_rise - v_fall) if (v_rise is not None and v_fall is not None) else None
    return {"rising_v": v_rise, "falling_v": v_fall, "hysteresis_v": hyst}


def extract_response(log: str, falling_v: float | None) -> dict:
    if falling_v is None:
        return {"response_s": None, "note": "no falling threshold measured this corner"}
    series = _merged_series(log)
    header = _table_header(RESPONSE_VECTORS)
    t = series[header]
    time = _column(header, t, "time")
    vdd = _column(header, t, _vector("VDD_DRV"))
    outv = _column(header, t, _vector("OUT"))

    t_vdrv_cross = _first_crossing(time, vdd, falling_v, rising=False)
    if t_vdrv_cross is None:
        return {
            "response_s": None,
            "note": f"VDD_DRV step never crossed the measured falling threshold "
            f"({falling_v:.4f}V) -- outside this deck's {STEP_HIGH_V}V..{STEP_LOW_V}V step range",
        }
    # Only look for the OUT crossing after the VDD_DRV edge.
    idx0 = next(i for i, tt in enumerate(time) if tt >= t_vdrv_cross)
    t_out_cross = _first_crossing(time[idx0:], outv[idx0:], OUT_LOW_V, rising=False)
    if t_out_cross is None:
        return {"response_s": None, "note": "OUT never reached the low proxy level in this deck's window"}
    return {"response_s": t_out_cross - t_vdrv_cross, "note": ""}


# --------------------------------------------------------------------------
# Pass/fail
# --------------------------------------------------------------------------


# --------------------------------------------------------------------------
# Record rendering
# --------------------------------------------------------------------------


def build_record(record, stamp, pdk, ngspice, results) -> tuple[str, dict]:
    lines: list[str] = []
    add = lines.append
    verdicts: dict[tuple[str, float], dict[str, str]] = {}

    add(f"# Record {record}")
    add("")
    add(f"- **Record ID**: {record}")
    add(
        "- **Claim**: Substantiates spec/gate-driver.md Sec.5 (drive-rail UVLO, "
        "in scope for this increment) against the numeric targets ratified by "
        "spec/decision-records/0001-block-interface-and-uvlo-parameters.md "
        "Decisions 4 (trip thresholds/hysteresis) and 5 (response time) -- the "
        "first PVT verification of design/uvlo.sch since it was captured "
        "(issue #220). Every threshold/hysteresis/response-time number in "
        "decision record 0001 was a **design target**, not yet a verified "
        "result, before this record."
    )
    ramp_edge_us = RAMP_EDGE_S * 1e6
    step_edge_ns = (STEP_EDGE_END_S - STEP_EDGE_START_S) * 1e9
    add(
        "- **Extraction method**: **Rising/falling trip voltage and "
        "hysteresis** -- a transient triangle-wave ramp of VDD_DRV (0V -> "
        f"{RAMP_PEAK_V:g}V over {ramp_edge_us:g}us, then back to 0V over another "
        f"{ramp_edge_us:g}us; quasi-static relative "
        "to the comparator's own bandwidth) with `design/netlist/uvlo.spice`'s "
        "internal `lockout` node (the active-high OUT-pulldown-enable signal) "
        f"crossing a fixed {LOCKOUT_LEVEL_V}V absolute level -- well "
        "below every measured corner's trip voltage and safely above 0V, so a "
        "single fixed threshold is valid across the whole grid. A raw `.dc` "
        "sweep was tried first and rejected: this comparator is a regenerative "
        "positive-feedback (Schmitt-trigger) circuit by design (decision record "
        "0001 Decision 4's hysteresis), and a `.dc` sweep's nonlinear-operating-"
        "point continuation becomes numerically close to singular near the "
        "flip point, requiring repeated gmin-stepping recovery at nearly every "
        "point in the transition region -- observed directly while developing "
        "this script to take minutes or longer per corner. See "
        "`run_uvlo_trip.py`'s module docstring for the full account. "
        "**Response time** -- a fast ("
        f"{step_edge_ns:g}ns) VDD_DRV step "
        f"({STEP_HIGH_V}V -> {STEP_LOW_V}V at "
        f"{STEP_EDGE_START_S * 1e9:g}ns), measuring the delay from VDD_DRV "
        "crossing *that corner's own measured falling threshold* (from the "
        f"hysteresis sweep above) to OUT reaching a {OUT_LOW_V}V low "
        f"proxy level, with a weak ({OUT_PULLUP}) pull-up plus a small "
        f"({OUT_LOAD_CAP}F) load capacitance on OUT standing in for \"something "
        "external trying to hold OUT high\" -- output_stage's own specific "
        "drive strength is arbitrated separately by "
        "`sim/gate-driver-core-drive-with-uvlo/` (issue #220 deliverable 4), "
        "not by this standalone cell."
    )
    add(
        "- **Netlist provenance**: schematic (`design/netlist/uvlo.spice`, "
        "from `design/uvlo.sch`) -- pre-layout, no extracted parasitics."
    )
    add("- **Corner matrix run**:")
    add(
        f"  - Process: {', '.join(SECTIONS)} (the top-level MOS `.LIB` "
        "sections, same five names sim/harness/corners.py's module docstring "
        "confirms already skew the thick-oxide nfet_06v0/pfet_06v0 family "
        "this cell is built from entirely)"
    )
    add("  - Temperature: " + ", ".join(f"{t:g} C" for t in TEMPS))
    add(
        f"  - Supply: **VDD_DRV itself is the swept quantity** (0V -> {RAMP_PEAK_V:g}V "
        "internal transient ramp per corner point), not a +/-10% tied-supply "
        "grid -- this cell has no independent supply rail to hold at a fixed "
        "tolerance point while VDD_DRV is what is under test. Per "
        "`sim/README.md`'s `nosupply` convention (inherited from "
        "2AMLogic/gf180-bandgap's device-characterization scripts), the "
        "corner-log filenames carry `nosupply` in the supply field. This is "
        "the explicit subset justification `sim/README.md` requires."
    )
    add(
        f"  - {len(SECTIONS) * len(TEMPS)} corner points "
        f"({len(SECTIONS)} process x {len(TEMPS)} temperature) -- full "
        "process/temperature axes of the CLAUDE.md PVT matrix, each "
        "internally sweeping the full VDD_DRV range."
    )
    add("- **Statistical convention**: N/A -- corner matrix, not a Monte Carlo/mismatch claim.")
    add("- **Result**: see the per-corner table below; overall verdict at the end.")
    add("")

    add("### Rising / falling trip voltage, hysteresis, response time")
    add("")
    add(_dr0001_targets_prose())
    add("")
    add(
        "| corner | falling (V) | rising (V) | hysteresis (V) | response (ns) "
        "| falling verdict | rising verdict | response verdict | corner overall |"
    )
    add("|---|---|---|---|---|---|---|---|---|")
    n_pass = 0
    n_total = 0
    for section in SECTIONS:
        for temp in TEMPS:
            r = results[(section, temp)]
            hv = r["hysteresis"]
            resp = r["response"]
            fv, rv, hy = hv["falling_v"], hv["rising_v"], hv["hysteresis_v"]
            rs = resp["response_s"]
            v_f = _range_verdict(fv, *FALLING_RANGE)
            v_r = _range_verdict(rv, *RISING_RANGE)
            v_t = _range_verdict(rs, None, RESPONSE_MAX_S)
            overall = "PASS" if "PASS" == v_f == v_r == v_t else "FAIL"
            verdicts[(section, temp)] = {
                "falling": v_f,
                "rising": v_r,
                "response": v_t,
                "overall": overall,
            }
            n_total += 1
            if overall == "PASS":
                n_pass += 1
            cid = f"{section}_{temp:g}c_nosupply"
            resp_ns = fixed(rs * 1e9 if rs is not None else None, 1)
            add(
                f"| `{cid}` | {fixed(fv)} | {fixed(rv)} | {fixed(hy)} | {resp_ns} "
                f"| {v_f} | {v_r} | {v_t} | {overall} |"
            )
    add("")
    add(
        f"**{n_pass}/{n_total} corners PASS** all three checks (falling range, "
        "rising range, response time) against decision record 0001 Decisions "
        "4-5's stated worst-case bounds."
    )
    add("")
    add(
        "**Historical note**: [decision record 0018]"
        "(../../../spec/decision-records/0018-uvlo-comparator-pvt-"
        "measurement.md) is the recorded analysis of the original campaign "
        "(record `sim/uvlo-trip-verification/records/20260826-013053-6299c36.md`, "
        "whose slow/cold `ss_-40c` rising threshold measured 5.115 V); this "
        "run's result is the table and overall verdict."
    )
    add("")

    overall_all = "PASS" if n_pass == n_total else "FAIL"
    add(
        f"- **Overall: {overall_all}** ({n_pass}/{n_total} corners pass all "
        "three checks)"
    )
    add("")
    add("- **Links**:")
    add("  - Testbench: `sim/uvlo-trip-verification/testbench/tb.json`, `sim/uvlo-trip-verification/testbench/uvlo_trip_tb.spice`")
    add("  - Run script: `sim/uvlo-trip-verification/run_uvlo_trip.py`")
    add(f"  - DUT: `design/netlist/uvlo.spice`")
    add(f"  - Netlist snapshot: `sim/uvlo-trip-verification/netlist-snapshots/{record}.spice`")
    add(f"  - Raw logs: `sim/uvlo-trip-verification/corners/{record}/`")
    add(f"  - PDK: {pdk.variant} ({pdk.path}), ngspice {ngspice}")
    add(
        f"  - Transient tolerance: reltol={harness_runner.DEFAULT_TRAN_RELTOL} "
        f"({harness_runner.RELTOL_SOURCE_DEFAULT}, applied by hand -- see module "
        "docstring)"
    )
    add(f"- **Timestamp / author**: {stamp:%Y-%m-%dT%H:%M:%SZ}, agent-builder (issue #220)")
    add("- **Supersedes**: (none -- first record for this claim)")
    add("")
    return "\n".join(lines), verdicts


def _run_point(
    pdk: harness_pdk.Pdk, section: str, temp_c: float, *, hysteresis: str, response: str
) -> tuple[str, str, dict]:
    """One grid point: *two* decks, filed as a single corner log.

    This runner is why `campaign.run_device_main` takes a `run_point` hook
    rather than one deck plus a control block: the hysteresis claim and the
    response-time claim need different stimuli (a slow triangle wave vs. a
    1 ns `VDD_DRV` step, see the module docstring), so a grid point is two
    ngspice runs whose raw output is concatenated into one log. The
    concatenation stays here rather than in the shared driver.

    `hysteresis` and `response` are the two deck bodies, each rendered once
    by `main` from the DUT it captured before the first corner (issue #983);
    `main` binds them to this hook. What still varies leg by leg -- the
    corner shim, the temperature, the transient tolerance -- is added per
    leg by `_run_corner`, as before.
    """
    hyst_log = _run_corner(hysteresis, pdk, section, temp_c, "hysteresis")
    hyst = extract_hysteresis(hyst_log)

    resp_log = _run_corner(response, pdk, section, temp_c, "response")
    resp = extract_response(resp_log, hyst["falling_v"])

    combined_log = (
        "==== hysteresis (triangle-wave) deck ====\n"
        + hyst_log
        + "\n\n==== response-time (step) deck ====\n"
        + resp_log
    )
    return (
        f"{section}_{temp_c:g}c_nosupply",
        combined_log,
        {"hysteresis": hyst, "response": resp},
    )


def _progress_detail(cid: str, extracted: dict) -> str:
    """The per-point progress line: both trip points, hysteresis, response."""
    hyst, resp = extracted["hysteresis"], extracted["response"]
    return (
        f"falling={fixed(hyst['falling_v'])} rising={fixed(hyst['rising_v'])} "
        f"hyst={fixed(hyst['hysteresis_v'])} "
        f"response={fixed(resp['response_s'] * 1e9 if resp['response_s'] is not None else None, 1)}ns"
    )


def _summarize(verdicts: dict) -> list[str]:
    """The closing line: how many of the grid's corners did not pass."""
    n_fail = sum(1 for v in verdicts.values() if v["overall"] != "PASS")
    return [f"verdicts: {n_fail}/{len(verdicts)} corners failing"]


def main() -> int:
    # One read of the DUT, before the campaign opens its first corner
    # (issue #983). Both deck bodies are rendered from these bytes once, and
    # the same bytes are what the record freezes as its netlist snapshot --
    # so an edit to design/netlist/uvlo.spice while the sweep runs cannot put
    # one circuit in a corner's hysteresis leg, another in its response leg,
    # and a third in the snapshot that is meant to identify both.
    dut = DUT.read_bytes()
    text = _dut_text(dut)
    return harness_campaign.run_device_main(
        here=HERE,
        repo_root=harness_pdk.REPO_ROOT,
        # Unlike the other two device runners this experiment composes its
        # decks in a temp dir per point (`_run_corner`); what a record freezes
        # as its netlist snapshot is the DUT itself. `deck` stays the live
        # path -- only its basename reaches the corner-log headers -- and
        # `deck_bytes` is the copy read above that actually gets frozen.
        deck=DUT,
        deck_bytes=dut,
        process_corners=SECTIONS,
        temperatures_c=TEMPS,
        run_point=functools.partial(
            _run_point,
            hysteresis=_hysteresis_deck(text),
            response=_response_deck(text),
        ),
        build_record_body=build_record,
        summarize=_summarize,
        progress_detail=_progress_detail,
    )


if __name__ == "__main__":
    raise SystemExit(main())
