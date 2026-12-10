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
    and `wave.lo / wave.drv`, graded through `limits` exactly as the harness
    grades them.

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
points. The process axis and the engine/models/batch/options envelope come
from sim/harness/klt_request.py (`steps_envelope`, shared with the other
generators per issue #441), and the sweep grid -- the process set, the
temperatures, the tied nominal rail points and the 6 V stretch extra -- is
the harness's own, read through sim/harness/klt_drive.py (issue #731; this
generator joined in #755) so a grid change is made in
sim/harness/corners.py alone. sim/test_gen_requests.py pins that this script
still reproduces its committed request bytes, that the effective limits
still equal the tb.json checks, that a harness grid edit, a manifest
transient edit or an edit of the five timing and sample commands moves the
requests, and that the committed envelopes cover the 60-point grid exactly
once per DUT.
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))  # sim/, for the harness package
from harness import klt_request  # noqa: E402
from harness.klt_drive import (  # noqa: E402
    PROCESSES,
    TEMPS_C,
    nominal_supply_v,
    stretch_supply_v,
    transient_analysis,
)

# The nine record columns, in the tb.json `measure` order the harness
# records carry: the unit each is reported in (the delay columns are
# converted to ns at the top level, as the harness's t_plh_ns does), the
# tb.json `measure` expression each column restates (the pre-conversion
# names -- the harness multiplies t_plh/t_phl by 1e9 itself), and the
# derived request expression over `wave.*` results that reproduces it.
COLUMNS = (
    ("vgate_thinox_max", "V", "thinox_worst", "wave.vgate_thinox_max"),
    ("vna_peak", "V", "na_peak", "wave.vna_peak"),
    ("vnb_peak", "V", "nb_peak", "wave.vnb_peak"),
    ("vccomp_dev_max", "V", "vccomp_dev", "wave.vccomp_dev_max"),
    ("vccomp_stack_max", "V", "vccomp_stack", "wave.vccomp_stack_max"),
    ("t_plh_ns", "ns", "t_plh*1e9", "wave.t_plh * 1e9"),
    ("t_phl_ns", "ns", "t_phl*1e9", "wave.t_phl * 1e9"),
    ("vout_hi_ratio", "V/V", "outhi_ratio", "wave.hi / wave.drv"),
    ("vout_lo_ratio", "V/V", "outlo_ratio", "wave.lo / wave.drv"),
)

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

# The control keywords the two card kinds carry: the manifest spells them
# in lower case, the committed requests in upper case.
_KEYWORDS = frozenset(("trig", "targ", "val", "rise", "fall", "find", "at"))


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


def _spelled(word):
    """A card word as the committed requests spell it: a control keyword in
    upper case, a node or a value as the manifest writes it."""
    keyword, equals, value = word.partition("=")
    if keyword.lower() in _KEYWORDS:
        return keyword.upper() + equals + value
    return word


def meas_card(tb, name, label, kind):
    """The manifest's one ``meas tran <label> <kind>`` command as the ``name`` card.

    ``analyses`` is the control block the harness renders into every local
    deck: the ``meas tran`` command it carries behind ``label`` is the one
    the local sweep grades, so the `wave` step's ``name`` card is that
    command with its meas name swapped for the step's and its keywords in
    the committed requests' spelling. Keywords are matched without regard
    to case; nodes and values are carried as written. Exactly one such
    transient command, of the card's ``kind``, must stand behind each card
    (issue #789): with none, with two, or with one of another kind, nothing
    would say which instant or crossing the request reports.
    """
    manifest = tb.get("name", "tb.json")
    words = [command.split() for command in tb.get("analyses", ())]
    # Count by meas name first, whatever the operation: the local harness
    # runs every `meas tran <label>` command, so a second definition of
    # another kind under the same name is as ambiguous as a second of the
    # same kind.
    named = [
        command
        for command in words
        if [word.lower() for word in command[:3]] == ["meas", "tran", label.lower()]
    ]
    found = [
        command
        for command in named
        if len(command) > 3 and command[3].lower() == kind.lower()
    ]
    if len(named) != 1 or len(found) != 1:
        raise SystemExit(
            f"{manifest}: analyses must carry exactly one "
            f"`meas tran {label} {kind}` command behind the `{name}` card "
            f"and no other `meas tran {label}` command, "
            f"found {len(named)} named {label} ({len(found)} of kind {kind})"
        )
    return "." + " ".join(
        ["meas", "tran", name, *(_spelled(word) for word in found[0][3:])]
    )


def step_measurements(tb):
    """The `wave` step's own measurements, over the manifest's one `tran` solve.

    Mirrors ../testbench/tb.json's `analyses` block: the six `dq*` /
    four `dvc*` waveform reductions are its `let`/`meas max` pairs restated
    as `vecmax(abs(...))` expressions (`intermediate`: let-only, not
    reported), the checked maxima are its `thinox_worst`/`vccomp_dev` lets,
    and the five timing and sample cards are its own trig/targ and
    FIND...AT commands, each read behind its meas name (:func:`meas_card`)
    and rendered under the step's names.
    """
    def inter(name, expr):
        return {"name": name, "expr": expr, "intermediate": True}

    def expr(name, expr):
        return {"name": name, "expr": expr, "unit": "V"}

    def spice(name, card):
        return {"name": name, "spice": card}

    dq = [
        inter("dq1", "vecmax(abs(v(IN)-v(x1_inb)))"),
        inter("dq2", "vecmax(abs(v(IN)-v(GND_LOGIC)))"),
        inter("dq3", "vecmax(abs(v(IN)-v(VDD_LOGIC)))"),
        inter("dq4", "vecmax(abs(v(IN)-v(x1_na)))"),
        inter("dq5", "vecmax(abs(v(x1_inb)-v(x1_nb)))"),
        inter("dq6", "vecmax(abs(v(x1_inb)-v(GND_LOGIC)))"),
    ]
    dvc = [
        inter("dvc1", "vecmax(abs(v(x1_ncb)-v(ANON293)))"),
        inter("dvc2", "vecmax(abs(v(ANON293)-v(ANON294)))"),
        inter("dvc3", "vecmax(abs(v(ANON294)-v(ANON295)))"),
        inter("dvc4", "vecmax(abs(v(ANON295)-v(IN_DRV)))"),
    ]
    return dq + dvc + [
        # max()/min() are the two-argument control-language forms; a plain
        # max(x) over a vector is vecmax(x) (klt sim docs, "Functions expr
        # does not have").
        expr("vgate_thinox_max",
             "max(max(max(dq1,dq2),max(dq3,dq4)),max(dq5,dq6))"),
        expr("vna_peak", "vecmax(v(x1_na))"),
        expr("vnb_peak", "vecmax(v(x1_nb))"),
        expr("vccomp_dev_max",
             "max(max(dvc1,dvc2),max(dvc3,dvc4))"),
        expr("vccomp_stack_max", "vecmax(abs(v(x1_ncb)-v(IN_DRV)))"),
        *(
            spice(name, meas_card(tb, name, label, kind))
            for name, label, kind in CARDS
        ),
    ]


def measurements(tb):
    """The nine record columns as derived expressions over `wave.*` results."""
    out = []
    for name, unit, _, request_expr in COLUMNS:
        entry = {"name": name, "unit": unit, "expr": request_expr}
        # The checked bounds come from the manifest itself, never re-typed:
        # vgate_thinox_max / vccomp_dev_max / vout_hi_ratio / vout_lo_ratio
        # are exactly tb.json's four `checks`.
        check = tb["checks"].get(name)
        if check is not None:
            limits = {}
            if "max" in check:
                limits["max"] = check["max"]
            if "min" in check:
                limits["min"] = check["min"]
            if not limits:
                raise SystemExit(f"tb.json check {name} carries no min/max")
            entry["limits"] = limits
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
    ``meas_card`` (issue #789).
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
        (HERE / name).write_text(
            json.dumps(request(body, tb), indent=2) + "\n"
        )


if __name__ == "__main__":
    main()
