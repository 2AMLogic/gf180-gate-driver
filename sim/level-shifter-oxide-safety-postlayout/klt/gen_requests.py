#!/usr/bin/env python3
"""Emit the `klt sim` requests for level-shifter-oxide-safety-postlayout (issue #559). Deterministic.

    python3 sim/level-shifter-oxide-safety-postlayout/klt/gen_requests.py

Writes two requests, one per extracted DUT (body.spice ->
layout/lvs/gate_driver_core.extracted.spice, body-rc.spice ->
layout/lvs/gate_driver_core.extracted-rc.spice):

  * request-norcx.json / request-rc.json: the harness grid's full 60 points
    (5 processes x 3 temperatures x 4 tied rail points -- 2.97/4.5, 3.3/5.0,
    3.63/5.5 and the 3.3/6.0 vdrv stretch extra), the same grid the baseline
    harness records 20261114-194502-55af608 (no-RC) and
    20261114-202350-bb5cab0 (RC) ran. One request per DUT, not a
    nominal/stretch pair: every bound in ../testbench/tb.json's `checks` is
    tier-independent (the 6 V row is judged at the same 3.63 V / 6 V / 0.95 /
    0.05 bounds as every other row), so `measurements[].limits` needs no
    sharding -- the #560 tier split does not apply here.

This is the first `klt sim` route whose graded figures include quantities the
harness computes as one `.meas` result divided by another (vout_hi_ratio =
v(IN_DRV)@59ns / v(VDD_DRV)@59ns, vout_lo_ratio = v(IN_DRV)@19ns /
v(VDD_DRV)@59ns) -- the exact "derived from another .meas result" shape that
kept the schematic facets on the harness (the batch-backend gap
2AMLogic/klayout-tools#4902 tracks for the scalar-analysis form). The
requests therefore use the `analysis_steps[]` form (one `wave` transient
step running the manifest's own `tran` command):

  * the step carries the three FIND...AT samples (hi = IN_DRV at 59 ns,
    lo = IN_DRV at 19 ns, drv = VDD_DRV at 59 ns) as step-scoped `.meas`
    cards, the two TRIG/TARG propagation delays at the harness fragment's
    literal 1.65 V / 2.5 V levels -- all five the manifest's own `meas tran`
    commands -- and the waveform reductions as `expr` measurements over
    `vecmax`/`abs` -- the six thin-oxide gate excursion differences
    (dq1..dq6) and four XCCOMP MiM leg voltages (dvc1..dvc4) as
    `intermediate` lets, with the checked maxima (vgate_thinox_max,
    vccomp_dev_max) and the unbounded columns (vna_peak, vnb_peak,
    vccomp_stack_max) as reported step results;
  * the top-level `measurements[]` are the nine record columns as derived
    expressions over `wave.*` results -- aliases for the reductions, ns
    conversions for the delays, and the two ratios as `wave.hi / wave.drv`
    and `wave.lo / wave.drv`, each rendered from the manifest's own `let`
    quotient through the step's sample aliases, graded through `limits`
    exactly as the harness grades them.

Every bound is read from ../testbench/tb.json's `checks` at generate time
(not re-typed), so the request and the harness manifest cannot disagree; the
nine column names and their `measure` expressions are cross-checked against
its `measure` map. So is the `wave` step's transient command: it is the
manifest's one `analyses` `tran` line -- the command the harness runs for its
local sweep -- through sim/harness/klt_drive.py (`transient_analysis`, the
helper the drive requests take their `analysis` through since issue #761),
so the fleet regeneration and the local sweep cannot run for different
durations. So are the step's five timing and sample cards (issue #789):
each is the manifest's `meas tran` command behind its measurement name
(t_plh, t_phl, and the samples the step calls hi / lo / drv where the
manifest's meas lines say vout_hi_abs / vout_lo_abs / vdrv_now), required to
be exactly one transient command of its kind and rendered under the step's
name (`meas_card`), so the two cannot sample or trigger at different
points. The eleven thin-oxide and MiM waveform reductions wrap the
manifest's named `let` expressions in `vecmax`, and the two checked maxima
(vgate_thinox_max, vccomp_dev_max) are the manifest's own `thinox_worst` /
`vccomp_dev` reductions over them: each transient MAX result label those
`let`s name (`mq1` behind `meas tran mq1 max dq1`) becomes the intermediate
that is the maximum of the same waveform.
Each peak wraps the direct `v(node)` probe from one unwindowed `meas tran`
MAX command. The generator uses `meas_card` to look up that command by
the column's `measure` alias
(`na_peak` for `vna_peak` and `nb_peak` for `vnb_peak`, issue #1014).
The two top-level ratios come from the manifest's named `let` quotients
(`outhi_ratio` and `outlo_ratio`, issue #1041). Each quotient divides one
FIND sample by another, matching sample names case-insensitively to render
`wave.<alias> / wave.<alias>`.
The process axis and the engine/models/batch/options envelope come
from sim/harness/klt_request.py (`steps_envelope`, shared with the other
generators per issue #441), and the sweep grid -- the process set, the
temperatures, the tied nominal rail points and the 6 V stretch extra -- is
the harness's own, read through sim/harness/klt_drive.py (issue #731; this
generator joined in #755) so a grid change is made in
sim/harness/corners.py alone. sim/test_gen_requests.py pins that this script
still reproduces its committed request bytes, that the effective limits
still equal the tb.json checks, that a harness grid edit, a manifest
transient edit, an edit of the five timing and sample commands or of either
ratio's `let` quotient moves the requests, that a quotient the request
cannot restate is refused before a write, and that the committed envelopes
cover the 60-point grid exactly once per DUT.
"""
import ast
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))  # sim/, for the harness package
from harness import klt_request  # noqa: E402
from harness.klt_drive import (  # noqa: E402
    PROCESSES,
    TEMPS_C,
    meas_card,
    nominal_supply_v,
    stretch_supply_v,
    transient_analysis,
)
from harness.testbench import effective_limits  # noqa: E402

# The `wave` step's five timing and sample cards, in the step's order, as
# (step name, manifest meas name, kind): the delays keep their names, and
# the step's hi / lo / drv are the manifest's vout_hi_abs / vout_lo_abs /
# vdrv_now.
CARDS = (
    ("t_plh", "t_plh", "TRIG"),
    ("t_phl", "t_phl", "TRIG"),
    ("hi", "vout_hi_abs", "FIND"),
    ("lo", "vout_lo_abs", "FIND"),
    ("drv", "vdrv_now", "FIND"),
)


def let_expression(tb, name):
    """The expression the manifest's one ``let <name>`` command defines.

    ``analyses`` is the control block the harness renders into every local
    deck. Exactly one ``let <name>`` must stand in it, with a non-empty
    expression: the request restates that definition, so with none, with
    two, or with nothing on the right of the ``=``, nothing would say which
    formula the request should carry.
    """
    expressions = []
    for command in tb["analyses"]:
        lhs, _, rhs = command.partition("=")
        if lhs.lower().split() == ["let", name]:
            expressions.append(rhs.strip())
    if len(expressions) != 1:
        raise SystemExit(
            f"tb.json analyses must define `let {name}` exactly once, "
            f"found {len(expressions)}"
        )
    if not expressions[0]:
        raise SystemExit(f"tb.json `let {name}` has an empty expression")
    return expressions[0]


def sample_ratio(tb, name):
    """The request expression for the manifest's ``let <name>``, a sampled
    ratio: one of the `wave` step's FIND samples over another, as
    ``wave.<alias> / wave.<alias>``.

    The harness grades each output ratio as a ``let`` quotient of two
    ``.meas`` results -- ``outhi_ratio = vout_hi_abs/vdrv_now``,
    ``outlo_ratio = vout_lo_abs/vdrv_now`` -- and ``measure`` aliases the
    graded column to that ``let`` by name alone, so the two can agree while
    the quotient behind the name changes. The request therefore divides the
    same two samples, each under the name the step samples it as
    (:data:`CARDS`: ``vout_hi_abs`` is ``hi``, ``vdrv_now`` is ``drv``).
    Only this shape translates: the definition must stand exactly once
    (:func:`let_expression`), both operands must be samples the step takes,
    and nothing else may enter the formula -- any other shape fails
    generation rather than leave the request dividing something the harness
    does not.
    """
    expression = let_expression(tb, name)
    numerator, slash, denominator = expression.partition("/")
    if not slash:
        raise SystemExit(
            f"tb.json `let {name}` must be one sample over another, "
            f"found `{expression}`"
        )
    aliases = {label.lower(): step for step, label, kind in CARDS if kind == "FIND"}
    samples = []
    for operand in (numerator.strip(), denominator.strip()):
        alias = aliases.get(operand.lower())
        if alias is None:
            raise SystemExit(
                f"tb.json `let {name}` must be one sample over another: "
                f"`{operand}` is not a sample the wave step takes "
                f"({', '.join(aliases)})"
            )
        samples.append(f"wave.{alias}")
    return " / ".join(samples)


# The nine record columns, in the tb.json `measure` order the harness
# records carry: the unit each is reported in (the delay columns are
# converted to ns at the top level, as the harness's t_plh_ns does), the
# tb.json `measure` expression each column restates (the pre-conversion
# names -- the harness multiplies t_plh/t_phl by 1e9 itself), and the
# derived request expression over `wave.*` results that reproduces it: a
# typed alias or conversion, or, for the two sampled ratios, the function
# that renders the manifest's own `let` quotient (:func:`sample_ratio`).
COLUMNS = (
    ("vgate_thinox_max", "V", "thinox_worst", "wave.vgate_thinox_max"),
    ("vna_peak", "V", "na_peak", "wave.vna_peak"),
    ("vnb_peak", "V", "nb_peak", "wave.vnb_peak"),
    ("vccomp_dev_max", "V", "vccomp_dev", "wave.vccomp_dev_max"),
    ("vccomp_stack_max", "V", "vccomp_stack", "wave.vccomp_stack_max"),
    ("t_plh_ns", "ns", "t_plh*1e9", "wave.t_plh * 1e9"),
    ("t_phl_ns", "ns", "t_phl*1e9", "wave.t_phl * 1e9"),
    ("vout_hi_ratio", "V/V", "outhi_ratio", sample_ratio),
    ("vout_lo_ratio", "V/V", "outlo_ratio", sample_ratio),
)

def manifest():
    """The harness manifest this request restates, loaded and sanity-checked."""
    tb = json.loads((HERE / ".." / "testbench" / "tb.json").read_text())
    if list(tb["measure"].items()) != [(n, s) for n, _, s, _ in COLUMNS]:
        raise SystemExit(
            "tb.json `measure` map drifted from the generator's COLUMNS: "
            f"{list(tb['measure'].items())} vs "
            f"{[(n, s) for n, _, s, _ in COLUMNS]} -- update COLUMNS "
            "together with the request bodies."
        )
    return tb


def step_measurements(tb):
    """The `wave` step's own measurements, over the manifest's one `tran` solve.

    Each thin-oxide, MiM leg and full-stack maximum wraps the corresponding
    manifest waveform in `vecmax`. The two checked maxima are the manifest's
    own `thinox_worst` / `vccomp_dev` reductions over the six thin-oxide and
    four leg maxima.
    Each peak wraps the direct voltage probe of the manifest's unwindowed
    `meas tran` MAX command its `measure` alias names (:func:`meas_card`).
    The five timing and sample cards are the manifest's own trig/targ and
    FIND...AT commands, each read behind its meas name (:func:`meas_card`)
    and rendered under the step's names.
    """

    def waveform_max(name):
        return f"vecmax({let_expression(tb, name)})"

    def aggregate_max(column, waveforms):
        """The ``let`` that ``measure`` aliases ``column`` to, translated.

        The manifest grades the column over ``.meas`` results -- ``mq1`` is
        ``meas tran mq1 max dq1`` -- and the step reports that same maximum
        as its ``dq1`` intermediate. Each label must have exactly one
        measurement command, an unwindowed transient MAX over one of
        ``waveforms``. The lookup ignores case and the emitted expression
        uses the canonical names of the intermediates.
        """
        name = tb["measure"][column]
        expression = let_expression(tb, name)
        try:
            tree = ast.parse(expression, mode="eval").body
        except SyntaxError:
            raise SystemExit(
                f"tb.json `let {name}` must be two-argument `max(...)` calls "
                f"nested over transient MAX results; `{expression}` does not "
                "parse"
            ) from None

        def translate(node):
            if isinstance(node, ast.Name):
                label = node.id.lower()
                # ngspice can overwrite the result even with another analysis
                # spelling (such as `meas tr`), a different kind or a window.
                named = [
                    words for words in commands
                    if len(words) >= 3 and words[0] == "meas" and words[2] == label
                ]
                if len(named) != 1:
                    raise SystemExit(
                        f"tb.json `let {name}` names `{node.id}`, which must "
                        f"have exactly one `meas` command, found {len(named)}"
                    )
                command = named[0]
                if (
                    len(command) != 5
                    or command[1] != "tran"
                    or command[3] != "max"
                    or command[4] not in waveforms
                ):
                    raise SystemExit(
                        f"tb.json `let {name}` names `{node.id}`, which must "
                        f"have an unwindowed `meas tran {node.id} max <waveform>` "
                        "over a `wave` intermediate, "
                        f"found `{' '.join(command)}`"
                    )
                return command[4]
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id.lower() == "max"
                and len(node.args) == 2
                and not node.keywords
            ):
                first, second = (translate(arg) for arg in node.args)
                return f"max({first},{second})"
            raise SystemExit(
                f"tb.json `let {name}` must be two-argument `max(...)` calls "
                f"nested over transient MAX results; `{ast.unparse(node)}` is "
                "not one"
            )

        return translate(tree)

    def peak_max(name):
        label = tb["measure"][name]
        card = meas_card(tb, name, label, "MAX")
        operands = card.split()[4:]
        if len(operands) != 1 or not re.fullmatch(
            r"[vV]\([A-Za-z0-9_]+(?:\.[A-Za-z0-9_]+)*\)", operands[0]
        ):
            raise SystemExit(
                f"tb.json `meas tran {label} MAX` behind `{name}` must take "
                f"one unwindowed `v(node)` voltage probe, found `{card}`"
            )
        return f"vecmax({operands[0]})"

    def expr(name, expr):
        return {"name": name, "expr": expr, "unit": "V"}

    def spice(name, card):
        return {"name": name, "spice": card}

    thin_oxide = ("dq1", "dq2", "dq3", "dq4", "dq5", "dq6")
    mim_legs = ("dvc1", "dvc2", "dvc3", "dvc4")
    waveforms = thin_oxide + mim_legs
    commands = [command.lower().split() for command in tb["analyses"]]
    intermediates = [
        {"name": name, "expr": waveform_max(name), "intermediate": True}
        for name in waveforms
    ]
    return intermediates + [
        # max()/min() are the two-argument control-language forms; a plain
        # max(x) over a vector is vecmax(x) (klt sim docs, "Functions expr
        # does not have").
        expr("vgate_thinox_max", aggregate_max("vgate_thinox_max", waveforms)),
        *(expr(name, peak_max(name)) for name in ("vna_peak", "vnb_peak")),
        expr("vccomp_dev_max", aggregate_max("vccomp_dev_max", waveforms)),
        expr("vccomp_stack_max", waveform_max("dvcstack")),
        *(
            spice(name, meas_card(tb, name, label, kind))
            for name, label, kind in CARDS
        ),
    ]


def measurements(tb):
    """The nine record columns as derived expressions over `wave.*` results.

    The two sampled ratios are rendered from the manifest's own ``let``
    quotients (:func:`sample_ratio`); the other seven are typed aliases and
    conversions. Every column is settled before the caller writes, so a
    quotient the request cannot restate refuses generation before a write.
    """
    out = []
    for name, unit, measure, request_expr in COLUMNS:
        if callable(request_expr):
            request_expr = request_expr(tb, measure)
        entry = {"name": name, "unit": unit, "expr": request_expr}
        # The checked bounds come from the manifest itself, never re-typed:
        # vgate_thinox_max / vccomp_dev_max / vout_hi_ratio / vout_lo_ratio
        # are exactly tb.json's four `checks`.
        check = tb["checks"].get(name)
        if check is not None:
            nominal = effective_limits(check, stretch=False)
            stretch = effective_limits(check, stretch=True)
            if nominal != stretch:
                raise SystemExit(
                    f"tb.json check {name} has different nominal ({nominal}) "
                    f"and stretch ({stretch}) limits -- the combined request "
                    "requires a common bound across both tiers"
                )
            if not nominal:
                raise SystemExit(f"tb.json check {name} carries no min/max")
            entry["limits"] = nominal
        out.append(entry)
    unexpected = set(tb["checks"]) - {name for name, *_ in COLUMNS}
    if unexpected:
        raise SystemExit(f"tb.json checks drifted: unexpected {sorted(unexpected)}")
    return out


def request(netlist, tb):
    """One `klt sim` request over ``netlist``: the `wave` step and the columns.

    The transient command is ``tb``'s own, through ``transient_analysis``
    (issue #781): the manifest of the facet being regenerated, the one the
    harness runs for its local sweep, so the two cannot run for different
    durations. So are the step's five timing and sample cards, through
    ``meas_card`` (issue #789), and the two top-level ratios, through the
    manifest's ``let`` quotients (:func:`sample_ratio`, issue #1041).
    """
    # One request per DUT holds the whole harness grid (sim/README.md
    # "Two-tier checks"): the tied nominal rail points, then the vdrv 6 V
    # opt-in stretch extra. This facet's checks have no stretch override, so
    # the 6 V row is graded at the same bounds as every other row.
    nominal, stretch = nominal_supply_v(), stretch_supply_v()
    return klt_request.steps_envelope(
        netlist,
        {
            "process": klt_request.process_entries(PROCESSES),
            "temperature_c": TEMPS_C,
            "supply_v": {rail: nominal[rail] + stretch[rail] for rail in nominal},
        },
        [{
            "name": "wave",
            "analysis": transient_analysis(tb),
            "measurements": step_measurements(tb),
        }],
        measurements(tb),
    )


def main():
    tb = manifest()
    for body, suffix in (("body.spice", "-norcx"), ("body-rc.spice", "-rc")):
        name = f"request{suffix}.json"
        klt_request.write_request(HERE / name, request(body, tb))


if __name__ == "__main__":
    main()
