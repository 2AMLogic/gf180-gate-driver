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
MAX command. The generator uses `meas_words` to look up that command by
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
sim/harness/corners.py alone. sim/test_gen_requests.py checks that this
script reproduces its committed request bytes. sim/test_gen_requests_drive.py
checks that both requests follow edits to the harness grid.
sim/test_gen_requests_oxide.py checks the effective limits against tb.json
and verifies that edits to the manifest's transient command, five timing and
sample commands, or either ratio's `let` quotient reach the requests. It
also checks that the generator rejects an unsupported quotient before writing
and that the committed envelopes cover the 60-point grid exactly once per DUT.
"""
import re
import sys
from collections import deque
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))  # sim/, for the harness package
from harness import klt_request  # noqa: E402
from harness.klt_drive import (  # noqa: E402
    PROCESSES,
    TEMPS_C,
    format_meas_card,
    manifest as load_manifest,
    meas_card,
    meas_tran_index,
    meas_words,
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

LABEL = re.compile(r"[a-z_][a-z_0-9]*", re.IGNORECASE | re.ASCII)
MAX_TOKEN = re.compile(LABEL.pattern + r"|[^ \t]", LABEL.flags)
LET_TARGET = re.compile(r"\s*let\s+(" + LABEL.pattern + r")\s*(?:=|\[)", LABEL.flags)


def let_index(tb):
    """Every scalar ``let`` in the manifest's ``analyses``, by lowercased name.

    Each entry keeps all of a name's definitions in command order, as
    (position in ``analyses``, stripped right-hand side), bare and empty ones
    included. Nothing is validated here: :func:`let_definition` does that for
    the names a request asks for.
    """
    lets = {}
    for index, command in enumerate(tb["analyses"]):
        lhs, _, rhs = command.partition("=")
        words = lhs.lower().split()
        if len(words) == 2 and words[0] == "let":
            lets.setdefault(words[1], []).append((index, rhs.strip()))
    return lets


def let_definition(lets, name):
    """The position and expression of the manifest's one ``let <name>`` command.

    ``analyses`` is the control block the harness renders into every local
    deck. Exactly one ``let <name>`` must stand in it, with a non-empty
    expression: the request restates that definition, so with none, with
    two, or with nothing on the right of the ``=``, nothing would say which
    formula the request should carry. ``lets`` is :func:`let_index`'s table.
    """
    definitions = lets.get(name, [])
    if len(definitions) != 1:
        raise SystemExit(
            f"tb.json analyses must define `let {name}` exactly once, "
            f"found {len(definitions)}"
        )
    index, expression = definitions[0]
    if not expression:
        raise SystemExit(f"tb.json `let {name}` has an empty expression")
    return index, expression


def sample_ratio(lets, name):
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
    (:func:`let_definition`), both operands must be samples the step takes,
    and nothing else may enter the formula -- any other shape fails
    generation rather than leave the request dividing something the harness
    does not.
    """
    _, expression = let_definition(lets, name)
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
    tb = load_manifest(HERE)
    if list(tb["measure"].items()) != [(n, s) for n, _, s, _ in COLUMNS]:
        raise SystemExit(
            "tb.json `measure` map drifted from the generator's COLUMNS: "
            f"{list(tb['measure'].items())} vs "
            f"{[(n, s) for n, _, s, _ in COLUMNS]} -- update COLUMNS "
            "together with the request bodies."
        )
    return tb


def translate_max(name, expression, resolve):
    """Parse labels, grouping parentheses and binary max calls, consuming every token."""
    tokens = deque(MAX_TOKEN.findall(expression))
    invalid = SystemExit(
        f"tb.json `let {name}` does not parse as a label or two-argument "
        f"`max(...)` expression: `{expression}`"
    )

    def expect(token):
        if not tokens or tokens.popleft() != token:
            raise invalid

    def term():
        if not tokens:
            raise invalid
        token = tokens.popleft()
        if token == "(":
            result = term()
            expect(")")
            return result
        if not LABEL.fullmatch(token):
            raise invalid
        if not tokens or tokens[0] != "(":
            return resolve(token)
        if token.lower() != "max":
            raise invalid
        expect("(")
        first = term()
        expect(",")
        second = term()
        expect(")")
        return f"max({first},{second})"

    result = term()
    if tokens:
        raise invalid
    return result


def aggregate_max(tb, lets, column, waveforms):
    """Translate the aggregate using the measurements in scope at its ``let``."""
    name = tb["measure"][column]
    position, expression = let_definition(lets, name)
    prior = [
        line for entry in tb["analyses"][:position] for line in entry.splitlines()
    ]
    measurements = {}
    for index, command in enumerate(prior):
        words = command.lower().split()
        if len(words) >= 3 and words[0] == "meas":
            measurements.setdefault(words[2], []).append((index, words))

    def resolve(label):
        key = label.lower()
        context = f"tb.json `let {name}` names `{label}`"
        named = measurements.get(key, [])
        if len(named) != 1:
            raise SystemExit(
                f"{context}, which must have exactly one prior `meas` command, "
                f"found {len(named)}"
            )
        index, words = named[0]
        if (
            len(words) != 5
            or words[1] != "tran"
            or words[3] != "max"
            or words[4] not in waveforms
        ):
            raise SystemExit(
                f"{context}, which must have an unwindowed `meas tran {label} "
                f"max <waveform>` over a `wave` intermediate, found `{prior[index]}`"
            )

        # The measurement must still be the source of the value when the let
        # runs. Cross ordinary writes to other vectors, but fail closed on a
        # command whose effect on this operand we cannot establish.
        for command in prior[index + 1:]:
            parts = command.lower().split()
            if not parts or command.lstrip().startswith("*"):
                continue
            if parts[0] in ("echo", "print"):
                continue
            if len(parts) >= 3 and parts[0] == "meas" and LABEL.fullmatch(parts[2]):
                continue  # duplicate measurements were checked above
            target = LET_TARGET.match(command)
            if target and target[1].lower() != key:
                continue
            raise SystemExit(
                f"{context}, whose measured value cannot be used after `{command}`"
            )
        return words[4]

    return translate_max(name, expression, resolve)


def step_measurements(tb, lets):
    """The `wave` step's own measurements, over the manifest's one `tran` solve.

    Each thin-oxide, MiM leg and full-stack maximum wraps the corresponding
    manifest waveform in `vecmax`. The two checked maxima are the manifest's
    own `thinox_worst` / `vccomp_dev` reductions over the six thin-oxide and
    four leg maxima.
    Each peak wraps the direct voltage probe of the manifest's unwindowed
    `meas tran` MAX command its `measure` alias names (:func:`meas_words`).
    The five timing and sample cards are the manifest's own trig/targ and
    FIND...AT commands, each read behind its meas name (:func:`meas_card`)
    and rendered under the step's names.
    """

    def waveform_max(name):
        _, expression = let_definition(lets, name)
        return f"vecmax({expression})"

    index = meas_tran_index(tb)

    def peak_max(name):
        label = tb["measure"][name]
        words = meas_words(tb, index, name, label, "MAX")
        operands = words[4:]
        if len(operands) != 1 or not re.fullmatch(
            r"[vV]\([A-Za-z0-9_]+(?:\.[A-Za-z0-9_]+)*\)", operands[0]
        ):
            card = format_meas_card(name, words)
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
    intermediates = [
        {"name": name, "expr": waveform_max(name), "intermediate": True}
        for name in waveforms
    ]
    return intermediates + [
        # max()/min() are the two-argument control-language forms; a plain
        # max(x) over a vector is vecmax(x) (klt sim docs, "Functions expr
        # does not have").
        expr("vgate_thinox_max", aggregate_max(tb, lets, "vgate_thinox_max", waveforms)),
        *(expr(name, peak_max(name)) for name in ("vna_peak", "vnb_peak")),
        expr("vccomp_dev_max", aggregate_max(tb, lets, "vccomp_dev_max", waveforms)),
        expr("vccomp_stack_max", waveform_max("dvcstack")),
        *(
            spice(name, meas_card(tb, index, name, label, kind))
            for name, label, kind in CARDS
        ),
    ]


def measurements(tb, lets):
    """The nine record columns as derived expressions over `wave.*` results.

    The two sampled ratios are rendered from the manifest's own ``let``
    quotients (:func:`sample_ratio`); the other seven are typed aliases and
    conversions. Every column is settled before the caller writes, so a
    quotient the request cannot restate refuses generation before a write.
    """
    out = []
    for name, unit, measure, request_expr in COLUMNS:
        if callable(request_expr):
            request_expr = request_expr(lets, measure)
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
    # The transient command is checked before any ``let`` is looked up.
    analysis = transient_analysis(tb)
    lets = let_index(tb)
    return klt_request.steps_envelope(
        netlist,
        {
            "process": klt_request.process_entries(PROCESSES),
            "temperature_c": TEMPS_C,
            "supply_v": {rail: nominal[rail] + stretch[rail] for rail in nominal},
        },
        [{
            "name": "wave",
            "analysis": analysis,
            "measurements": step_measurements(tb, lets),
        }],
        measurements(tb, lets),
    )


def main():
    """Write the two requests, one per DUT, building the request once (#1063).

    One request is built per run, not per file: the two differ only in the
    top-level ``netlist`` path, so the no-RC request is built and written
    first, and the RC request is that request with the path replaced in a
    shallow copy. The copy shares its nested fields with the no-RC request,
    which is safe here: :func:`klt_request.write_request` only serializes
    what it is handed, and neither request leaves this function. Until #1063
    the builder ran once per file, so the RC request was assembled a second
    time from the same manifest, grid, transient command and bounds and
    matched its no-RC twin only because nothing changed between the two
    calls -- the construction the post-layout drive writer took in #1031.
    The write order is unchanged: request-norcx.json, request-rc.json.
    """
    tb = manifest()
    norcx = request("body.spice", tb)
    klt_request.write_request(HERE / "request-norcx.json", norcx)
    rc = {**norcx, "netlist": "body-rc.spice"}
    klt_request.write_request(HERE / "request-rc.json", rc)


if __name__ == "__main__":
    main()
