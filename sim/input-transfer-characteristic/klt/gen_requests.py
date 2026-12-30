#!/usr/bin/env python3
"""Emit the `klt sim` requests of the input transfer-characteristic bench
(issue #1210). Deterministic.

    python3 sim/input-transfer-characteristic/klt/gen_requests.py

Writes request-hysteresis.json, request-hysteresis-typical.json,
request-levels.json and body-levels.spice, the `klt sim` requests that measure
decision record 0001 Decision 2's two input properties on the existing
receiver, each with its own verdict:

* request-hysteresis.json -- the typical Schmitt band, characterised. IN ramps
  0 -> VDD_LOGIC -> 0 at three rates (10 us, 100 us and 1 ms per edge), one
  `analysis_steps` step each retargeting the unit triangle `vpls` in
  body-hysteresis.spice, so the apparent width is read at three slew rates and
  the slowest bounds what propagation delay contributes: a block with delay
  t_d shows an apparent band of about slew x t_d on top of its static band,
  and the three rows show that artefact shrinking tenfold per decade while the
  1 ms row is the quasi-static figure. The quasi-static width is graded
  against the ratified typical band at every corner; the two faster rows are
  reported ungraded.
* request-hysteresis-typical.json -- the same three steps, the same rows and
  the same limit at the typical point alone (issue #1260). Decision record 0001
  Decision 2 states the band as a typical value only, and a `klt sim` limit
  applies to every corner of its request (verification/signoff/README.md,
  "Ratified exceptions are encoded by sharding"), so the T1 item-5 row is
  graded by a request that holds `tt` / 27 C at nominal rails and nothing
  else. Its two graded rows carry the `input_hysteresis` spec-row tag. The
  fifteen-point request above stays as committed characterisation: binding it
  to the row would fail a receiver that meets the band at typical and not at
  some other corner, a bound the ratified text does not state.
* request-levels.json -- the guaranteed logic levels. IN steps to 0.7 x
  VDD_LOGIC and to 0.3 x VDD_LOGIC, each approached from the opposite state
  as well as from the same one, and the receiver's output is graded on
  reading high / low at both approaches.

All run the complete block (design/netlist/gate_driver_core.spice: receiver,
output stage and UVLO) into the 1 nF reference load, so the receiver's
threshold is observed where it is loaded, at IN_DRV and at OUT. The UVLO
clamp (x3.lockout, active high) is sampled in every request and reported
beside the rows it can mask: OUT is pulled low whenever lockout is asserted,
independent of IN, so an OUT reading at a locked corner is the clamp, not an
input property. The levels verdict is therefore taken on IN_DRV -- the
receiver's own output, upstream of the clamp -- at every corner, and the OUT
rows are reported beside the clamp state. The hysteresis request's OUT
crossings declare `on_unreached: "null"`: at a corner whose drive rail sits
below the UVLO release threshold the pin never crosses and the row records
that, instead of grading a solver-style error.

The rail points come from the harness's own rails (corners.DEFAULT_RAILS):
the levels request sweeps the tied nominal-rail grid of the item-5 requests
(harness/klt_drive.nominal_supply_v), the hysteresis request holds both rails
at nominal -- the typical band is a nominal-supply figure -- over the
harness's process and temperature axes. The process axis and the
`engine`/`models`/`batch`/`options` envelope come from harness/klt_request.py
(issue #441). Every level is a rail-normalised monitor in the body, so the
`.meas` cards carry literal thresholds that are right at every rail point.

"Reads high" / "reads low" is the bench's definition: IN_DRV at or above 90 %
of VDD_DRV / at or below 10 % of it, the conventional CMOS VOH / VOL levels
the repo's 10-90 % timing rows already use. Decision record 0001 Decision 2
states the ratiometric input levels (VIH >= 0.7 x VDD_LOGIC, VIL <= 0.3 x
VDD_LOGIC) and the typical band (>= 10 % of VDD_LOGIC); it does not define
the output levels, and nothing here is relaxed.

body-hysteresis.spice supplies the shared circuit. The hysteresis steps alter
its placeholder waveform. For body-levels.spice this generator replaces the
waveform using the plateau table that also sets the request's `FIND ... AT=`
sample times. sim/test_gen_requests.py stages the hysteresis body with this
script and the harness and checks the three requests and the rendered body
byte for byte (issues #424, #1057).
"""
from __future__ import annotations

import re
import sys
from collections.abc import Iterable
from itertools import dropwhile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))  # sim/, for the harness package
from harness.corners import DEFAULT_RAILS  # noqa: E402
from harness.corners import DEFAULT_TEMPERATURES_C  # noqa: E402
from harness.klt_drive import nominal_supply_v  # noqa: E402
from harness.klt_drive import supply_v  # noqa: E402
from harness.klt_request import envelope  # noqa: E402
from harness.klt_request import expr_measurement  # noqa: E402
from harness.klt_request import measurement  # noqa: E402
from harness.klt_request import process_entries  # noqa: E402
from harness.klt_request import steps_envelope  # noqa: E402
from harness.klt_request import write_request  # noqa: E402
from harness.schematic_deck import cards  # noqa: E402

# Decision record 0001 Decision 2: typical input hysteresis band >= 10 % of
# VDD_LOGIC, graded on the quasi-static row. The volts figure is that fraction
# of the vlogic rail's nominal voltage, read off the harness rail (330 mV).
HYSTERESIS_TYP_FRAC = 0.10
VLOGIC = next(rail for rail in DEFAULT_RAILS if rail.name == "vlogic")
HYSTERESIS_TYP_V = round(HYSTERESIS_TYP_FRAC * VLOGIC.nominal_v, 6)

# The typical point decision record 0001 Decision 2 states the band at: `tt`
# / 27 C, both rails nominal. The graded request holds this point alone.
TYPICAL_PROCESS = "tt"
TYPICAL_TEMPERATURE_C = 27.0
# The T1 item-5 spec row the graded request's two width rows are tagged with
# (verification/signoff/manifest.json, spec_rows."5").
INPUT_HYSTERESIS_ROW = "input_hysteresis"

# Decision record 0001 Decision 2: the guaranteed ratiometric input levels.
VIH_FRAC = 0.7
VIL_FRAC = 0.3

# The bench's reading of "reads high" / "reads low" at IN_DRV and OUT, as a
# fraction of the drive rail those nodes swing over.
READS_HIGH_MIN = 0.9
READS_LOW_MAX = 0.1

# The three ramp rates: (step name, seconds per edge). The slowest is the
# quasi-static row the typical band is graded on.
RAMP_EDGES = (("ramp10us", 10e-6), ("ramp100us", 100e-6), ("ramp1ms", 1e-3))
QUASI_STATIC_NAME = RAMP_EDGES[-1][0]
# Each plateau (at the top, and the tail after the fall) lasts this fraction of
# one edge, so the latch and the loaded output settle before the next edge.
RAMP_PLATEAU_FRAC = 0.1
# Each step's output interval is this fraction of its edge (10 ns, 100 ns,
# 1 us): the crossing is resolved by the solver's own timestep control, not
# by the output interval (see README.md, "Step sensitivity").
RAMP_STEP_FRAC = 1e-3

# The limits a graded IN_DRV reading is held to.
_READS_HIGH = {"min": READS_HIGH_MIN}
_READS_LOW = {"max": READS_LOW_MAX}

# The levels stimulus, one row per plateau in time order, each held PLATEAU_S:
# (unit level IN is driven to, sample label or None, IN_DRV limit or None).
# A labelled plateau is sampled; one with a limit is a graded level, one
# without is a full-swing reference. The PWL, the stop time and every sample
# time follow from this table, so an inserted or moved row carries its sample.
# Both 0.7 and 0.3 are approached first from 0, then from 1.
PLATEAUS = (
    (0.0, None, None),
    (VIH_FRAC, "hi_up", _READS_HIGH),
    (1.0, "ref_hi", None),
    (VIH_FRAC, "hi_dn", _READS_HIGH),
    (0.0, "ref_lo", None),
    (VIL_FRAC, "lo_up", _READS_LOW),
    (1.0, None, None),
    (VIL_FRAC, "lo_dn", _READS_LOW),
)
# The clamp is sampled with the low reference.
CLAMP_SAMPLE = "ref_lo"
PLATEAU_S = 5e-6
LEVEL_EDGE_S = 1e-9
LEVEL_STEP_S = 1e-9
# Samples are taken this long before a plateau ends, clear of the next edge.
SAMPLE_MARGIN_S = 50e-9


def _fmt(value: float, unit: str) -> str:
    """A time in `unit`, as a plain decimal: ngspice's `.meas` cards and `pwl`
    vectors are spelled without an exponent, which `:g` would switch to at
    1e6 (a millisecond of nanoseconds)."""
    text = f"{value:.9f}".rstrip("0").rstrip(".")
    return (text or "0") + unit


def _t(seconds: float) -> str:
    """A time in ns, us or ms, whichever keeps it shortest and exponent-free."""
    if seconds < 1e-6:
        return _fmt(seconds * 1e9, "n")
    if seconds < 1e-3:
        return _fmt(seconds * 1e6, "u")
    return _fmt(seconds * 1e3, "m")


def _sample_times() -> dict[str, str]:
    """Each labelled plateau's sample time, from its position in PLATEAUS."""
    return {
        label: _t((index + 1) * PLATEAU_S - SAMPLE_MARGIN_S)
        for index, (_level, label, _limits) in enumerate(PLATEAUS)
        if label is not None
    }


def ramp_step(name: str, edge_s: float) -> dict:
    """One ramp rate: retarget the unit triangle and read the two crossings.

    IN rises 0 -> VDD_LOGIC over `edge_s`, holds, falls over `edge_s`. The
    thresholds are IN (as a fraction of VDD_LOGIC) where IN_DRV, and the
    loaded OUT, cross half the drive rail -- the first rising and the first
    falling crossing. The clamp and the logic rail are sampled at the high
    plateau; the rail is what the fractions are multiplied by.
    """
    plateau = edge_s * RAMP_PLATEAU_FRAC
    step = edge_s * RAMP_STEP_FRAC
    # Seconds, as klt's `alter @src[pwl]` takes them; rounded to a picosecond
    # so the committed request carries the ramp's own numbers, not float noise.
    top = round(edge_s, 12)
    held = round(edge_s + plateau, 12)
    back = round(2 * edge_s + plateau, 12)
    pwl = [0, 0, top, 1, held, 1, back, 0]
    stop = 2 * edge_s + 2 * plateau
    mid = _t(edge_s + plateau / 2)
    return {
        "name": name,
        "analysis": {"kind": "tran", "args": f"{_t(step)} {_t(stop)}"},
        "alter": {"vpls": {"pwl": pwl}},
        "measurements": [
            measurement("indrv_r", "FIND v(in_n) WHEN v(indrv_n)=0.5 RISE=1", "V/V"),
            measurement("indrv_f", "FIND v(in_n) WHEN v(indrv_n)=0.5 FALL=1", "V/V"),
            # The pin never crosses at a UVLO-locked corner: record that.
            measurement(
                "out_r",
                "FIND v(in_n) WHEN v(out_n)=0.5 RISE=1",
                "V/V",
                on_unreached="null",
            ),
            measurement(
                "out_f",
                "FIND v(in_n) WHEN v(out_n)=0.5 FALL=1",
                "V/V",
                on_unreached="null",
            ),
            measurement("indrv_hi", f"FIND v(indrv_n) AT={mid}", "V/V"),
            measurement(
                "indrv_lo", f"FIND v(indrv_n) AT={_t(stop - step)}", "V/V"
            ),
            measurement("lockout", f"FIND v(x3.lockout) AT={mid}", "V"),
            measurement("vlogic", f"FIND v(VDD_LOGIC) AT={mid}", "V"),
        ],
    }


def hysteresis_request(
    process: Iterable[str] | None,
    temperatures_c: Iterable[float],
    spec_row: str | None = None,
) -> dict:
    """One hysteresis request: three ramp rates, nominal rails, the given corners.

    The quasi-static widths (1 ms per edge) at IN_DRV and at OUT are graded
    against the typical band. ``spec_row`` tags those two graded rows with the
    T1 item-5 row they grade and is left out of the reported rows; given, it
    goes where ``measurement`` puts it, ahead of the expression and the limit.
    The steps, the rows, the expressions and the limit are the same document
    whichever corner set the request holds, so a graded verdict at the typical
    point and the fifteen-point characterisation read the same method.
    """
    steps = [ramp_step(name, edge) for name, edge in RAMP_EDGES]
    derived: list[dict] = []
    for step in steps:
        name = step["name"]
        graded = name == QUASI_STATIC_NAME
        for node in ("indrv", "out"):
            width = expr_measurement(
                f"{name}_{node}_width_v",
                "V",
                f"({name}.{node}_r - {name}.{node}_f) * {name}.vlogic",
                limits={"min": HYSTERESIS_TYP_V} if graded else None,
                spec_row=spec_row if graded else None,
            )
            derived += [
                expr_measurement(
                    f"{name}_{node}_rise_v", "V", f"{name}.{node}_r * {name}.vlogic"
                ),
                expr_measurement(
                    f"{name}_{node}_fall_v", "V", f"{name}.{node}_f * {name}.vlogic"
                ),
                width,
            ]
    nominal = supply_v([{rail.name: rail.nominal_v for rail in DEFAULT_RAILS}])
    corners = {
        "process": process_entries(process),
        "temperature_c": list(temperatures_c),
        "supply_v": nominal,
    }
    return steps_envelope("body-hysteresis.spice", corners, steps, derived)


def hysteresis() -> dict:
    """The typical-band characterisation: three ramp rates, nominal rails, 15 corners.

    The quasi-static widths (1 ms per edge) at IN_DRV and at OUT are graded
    against the typical band at every corner, so the tt / 27 C row is the
    typical verdict and the other rows show the band is not a corner
    artefact. The two faster rates bound the propagation-delay contribution
    and are reported ungraded.
    """
    return hysteresis_request(None, DEFAULT_TEMPERATURES_C)


def hysteresis_typical() -> dict:
    """The graded request of the item-5 `input_hysteresis` row: the typical point alone.

    Decision record 0001 Decision 2 gives the band a typical value only, and a
    `klt sim` limit holds at every corner of its request, so the row's limit
    is stated where the ratified text states it: `tt` / 27 C at 3.30 / 5.00 V.
    The fifteen-point characterisation is the evidence that the band is not a
    corner artefact; this one is the envelope a sign-off manifest can cite.
    """
    return hysteresis_request(
        [TYPICAL_PROCESS], [TYPICAL_TEMPERATURE_C], INPUT_HYSTERESIS_ROW
    )


def levels_pwl() -> list[float]:
    """The levels stimulus as a flat PWL vector: (t, v) pairs, unit volts."""
    drive = [level for level, _label, _limits in PLATEAUS]
    points = [0.0, drive[0]]
    for index in range(1, len(drive)):
        edge = index * PLATEAU_S
        points += [edge - LEVEL_EDGE_S, drive[index - 1], edge, drive[index]]
    points += [len(drive) * PLATEAU_S, drive[-1]]
    return points


def levels_measurements() -> list[dict]:
    """The receiver's reading at each guaranteed level, both approaches.

    IN_DRV is graded at every level; OUT, the full-swing references and the
    clamp are reported beside it, sampled at the same instants.
    """
    at = _sample_times()
    graded = [(label, limits) for _level, label, limits in PLATEAUS if limits]
    references = [
        label for _level, label, limits in PLATEAUS if label and not limits
    ]
    rows = [
        measurement(f"indrv_{label}", f"FIND v(indrv_n) AT={at[label]}", "V/V", limits)
        for label, limits in graded
    ]
    rows += [
        measurement(f"out_{label}", f"FIND v(out_n) AT={at[label]}", "V/V")
        for label, _limits in graded
    ]
    for label in references:
        for node in ("indrv", "out"):
            expr = f"FIND v({node}_n) AT={at[label]}"
            rows.append(measurement(f"{node}_{label}", expr, "V/V"))
    clamp = f"FIND v(x3.lockout) AT={at[CLAMP_SAMPLE]}"
    rows.append(measurement("lockout", clamp, "V"))
    return rows


def levels() -> dict:
    """The guaranteed-levels request: the tied nominal-rail grid, 45 corners."""
    stop = len(PLATEAUS) * PLATEAU_S
    corners = {
        "process": process_entries(),
        "temperature_c": list(DEFAULT_TEMPERATURES_C),
        "supply_v": nominal_supply_v(),
    }
    return envelope(
        "body-levels.spice",
        corners,
        {"kind": "tran", "args": f"{_t(LEVEL_STEP_S)} {_t(stop)}"},
        levels_measurements(),
    )


def levels_body() -> str:
    """body-levels.spice: the hysteresis body with the levels waveform.

    Everything but `vpls` is body-hysteresis.spice's, so the two requests run
    the same DUT, rails, load and monitors; only IN's waveform differs.
    """
    pwl = " ".join(
        _t(point) if index % 2 == 0 else f"{point:g}"
        for index, point in enumerate(levels_pwl())
    )
    source = HERE / "body-hysteresis.spice"
    with source.open() as deck:
        circuit = "".join(
            dropwhile(
                lambda line: not line.strip() or line.lstrip().startswith("*"), deck
            )
        )
    # Count by device name first. ngspice accepts commas and other token
    # separators even on cards that the single-line replacement must reject.
    lines = circuit.split("\n")
    device = re.compile(r"\s*vpls(?:[\s,)=;]|$)", re.IGNORECASE)
    found = [index for index, line in enumerate(lines) if device.match(line)]
    if len(found) != 1:
        raise ValueError(f"{source.name}: expected one vpls PWL card, found {len(found)}")
    (at,) = found
    plain = r"[ \t]*vpls[ \t]+pls[ \t]+0[ \t]+pwl\([^)]*\)[ \t]*"
    # ngspice joins a '+' line to the preceding card across blanks and comments.
    # A continued delay would shift the plateaux past the request's samples.
    following = [
        card.lstrip()
        for card in cards("\n".join(lines[at + 1 :]))
        if not card.lstrip().startswith(("$", "//", "#"))
    ]
    continued = bool(following) and following[0].startswith("+")
    if continued or not re.fullmatch(plain, lines[at], flags=re.IGNORECASE):
        raise ValueError(f"{source.name}: vpls must be a single-line PWL card")

    # Replace the source and its attached stimulus comment.
    first = at - 1 if at and lines[at - 1].startswith("*") else at
    lines[first : at + 1] = [f"vpls pls 0 pwl({pwl})"]
    circuit = "\n".join(lines)
    return (
        "* input-transfer-characteristic -- `klt sim` circuit BODY for the\n"
        "* guaranteed input-level rows (issue #1210, decision record 0001\n"
        "* Decision 2). RENDERED by gen_requests.py from the plateau table its\n"
        "* request's FIND ... AT= sample times come from; edit that, not this.\n"
        "*\n"
        "* Same DUT, rails, ground tie, 1 nF reference load and rail-normalised\n"
        "* monitors as body-hysteresis.spice; only IN's waveform differs. An\n"
        "* external source actively drives IN to 0.7 and 0.3 of VDD_LOGIC, each\n"
        "* approached from the opposite state as well as from zero, with\n"
        "* full-swing plateaux between for the block's own reference levels.\n"
        "* The unit levels ride `pls`, scaled by v(VDD_LOGIC) in `bin`, because\n"
        "* `corners.supply_v` alters DC sources only. No models/.lib/.temp/\n"
        "* .control/.end -- klt owns those. The DUT is the live fragment\n"
        "* design/netlist/gate_driver_core.spice, pulled in by .include so its\n"
        "* sha256 lands in the report's environment.netlist_closure.\n"
        "*\n"
        "* Harness-wide transient tolerance (sim/harness/runner.py\n"
        "* DEFAULT_TRAN_RELTOL). Carried here, not in options.ngspice_options:\n"
        "* the batch fleet's runner drops that request field.\n"
    ) + circuit


def main() -> None:
    body = levels_body()
    write_request(HERE / "request-hysteresis.json", hysteresis())
    write_request(HERE / "request-hysteresis-typical.json", hysteresis_typical())
    write_request(HERE / "request-levels.json", levels())
    (HERE / "body-levels.spice").write_text(body)


if __name__ == "__main__":
    main()
