"""Shared timing, peak-current and UVLO measurements, the testbench manifest's
transient command, the unsharded sweep grid, and the schematic and post-layout
request builders, for gate-driver KLT requests.

Two generators under ``sim/*/klt/`` emit the post-layout drive requests of
issue #560: ``gate-driver-core-drive-postlayout/klt/gen_requests.py`` (the
plain drive facet) and ``gate-driver-core-drive-with-uvlo-postlayout/klt/
gen_requests.py`` (the same bench with x3=uvlo). Three parts are the same
request in both, so neither defines them:

* :func:`measurements` -- the tb.json checks as klt measurement rows, each
  at its tier-appropriate bound (issue #686), with the caller's facet-specific
  rows following the base set;
* :func:`request` -- one ``request-{tier}{suffix}.json`` document over a DUT
  body, on :func:`klt_request.envelope` over the unsharded grid (issue #731)
  and running the manifest's own ``tran`` command (issue #761);
* :func:`write_requests` -- the four-file writer, over the manifest the
  caller parsed from the ``testbench/tb.json`` beside the directory it is
  handed, so each facet's own manifest grades its own set.

Both CLIs import the writer directly (issue #760) and pass their own
directory; neither loads the other. The with-UVLO CLI appends
:func:`uvlo_probes` as its extra measurements, graded by its own manifest.

The schematic drive bench, ``gate-driver-core-drive-with-uvlo/klt/``, stands
on one builder the same way (issue #778): :func:`schematic_request` -- the six
drive rows at a tier's bounds with the caller's overrides laid on top, then the
two UVLO probes the schematic netlist samples, over a corner selection the
caller makes and the manifest's own ``tran`` command -- and
:func:`pex_measurements`, which drops the hierarchical probe a flat extracted
DUT cannot resolve. :func:`item5_shard_requests` -- the seven item-5 shard
selections with their ratified DR-0016 / DR-0020 overrides, each a freshly
built :func:`schematic_request` under its request stem (issue #1416) -- is
what both ``gen_requests.py`` and the UVLO override study's generator
(``uvlo-override-study/klt/gen_requests.py``) iterate, so the study's drive
bench cannot drift from the signoff shards it compares its arms on.
``pex/gen_pex_requests.py`` and ``gen_attribution_requests.py`` import the
builder and the filter from here and pass the same schematic manifest.

The drive timing cards are not read from the manifest the way the voltage
extrema (:func:`voltage_extrema`) and the UVLO probes (:func:`uvlo_probes`)
are: they time rail-normalised monitors by the schematic method
(:func:`drive_measurement_rows`), not the manifests' swing-relative
``meas tran`` lines.

Stdlib-only and import-cheap on the same terms as ``klt_request.py``: the
generators run on the PDK-free CI runner (``sim/test_gen_requests.py``), so
this module must not pull in ngspice, ``klt`` or a located PDK. It imports
only ``corners``, ``klt_request`` and the stdlib-only ``testbench`` (for
``effective_limits``, the harness evaluator's own bound resolver, issue
#733).
"""

import json
import re

from .corners import (
    CORNER_SETS,
    DEFAULT_CORNER_SET,
    DEFAULT_RAILS,
    DEFAULT_TEMPERATURES_C,
    stretch_points,
    tied_supply_grid,
)
from .klt_request import (
    envelope,
    expr_measurement,
    measurement,
    process_entries,
    write_request,
)
from .testbench import effective_limits

# The sweep grid of the unsharded drive requests (issue #731): the harness's
# own default corner set (``corners.DEFAULT_CORNER_SET``, the one definition
# the UVLO envelope's ``process_entries`` and ``resolve_corners`` read, issue
# #757) and temperatures, then its tied two-rail points at the nominal rails
# and -- opted in -- at the 6 V stretch point. Defined here once rather than
# restated per generator, so a grid change in corners.py moves every unsharded
# request; the schematic item-5 shards and the attribution corner keep their
# own corner selections.
PROCESSES = CORNER_SETS[DEFAULT_CORNER_SET]
TEMPS_C = DEFAULT_TEMPERATURES_C

# The harness names each rail by its net (corners.Rail.name); the drive decks'
# supply parameters, and so klt's `supply_v` keys, name the same rails by role.
SUPPLY_KEYS = {"vlogic": "vsup_logic", "vdrv": "vsup_drv"}


def supply_v(points):
    """The `corners.supply_v` object for a harness tied-rail point list.

    corners.tied_supply_grid / corners.stretch_points list one dict per
    point, every rail named; `klt sim` instead takes one list per supply and
    ties them by index, so this is that transpose under SUPPLY_KEYS.
    """
    return {
        SUPPLY_KEYS[rail]: [point[rail] for point in points] for rail in points[0]
    }


def paired_supply_v(points):
    """The `corners.supply_v` object for ``(logic V, drive V)`` rail pairs.

    For the callers that name their own rail points -- the item-5 shards, the
    attribution controls and the rail-history runs -- rather than take a
    harness point list (:func:`supply_v`). Logic key first, tied by index.
    """
    logic_v, drive_v = [], []
    for logic, drive in points:
        logic_v.append(logic)
        drive_v.append(drive)
    return {"vsup_logic": logic_v, "vsup_drv": drive_v}


def nominal_supply_v():
    """The tied nominal-rail `supply_v` of the unsharded requests.

    A function, not a module constant: the item-5 shards and the attribution
    controls import this module for the schematic builder only
    (:func:`schematic_request`, and :func:`item5_shard_requests` over it), and
    must not compute a grid they do not use (an empty opt-in stretch list
    would then fail them at import).
    """
    return supply_v(tied_supply_grid(DEFAULT_RAILS))


def stretch_supply_v():
    """The tied 6 V stretch-point `supply_v` of the unsharded requests."""
    return supply_v(stretch_points(DEFAULT_RAILS))


def manifest(klt_dir):
    """Load the testbench manifest for this facet's KLT requests.

    The one read of a generator invocation (issue #793): a post-layout
    drive CLI calls it once and passes what it returns to
    :func:`uvlo_probes` and :func:`write_requests` alike, so a manifest
    saved mid-run cannot leave a request mixing two revisions.
    """
    return json.loads((klt_dir / ".." / "testbench" / "tb.json").read_text())


def transient_analysis(tb):
    """The manifest's one ``tran`` command as the `klt sim` ``analysis`` object.

    ``analyses`` is the control block the harness renders into every local
    deck: one ``tran`` command, then the ``let`` / ``meas`` lines that grade
    the sweep. A request carries only the simulation, so it takes that one
    command -- split into ``kind`` and ``args`` -- and the grading lines stay
    with the local harness (issue #761). Exactly one ``tran`` command, with
    arguments, is required: a manifest with none leaves a request no duration
    to run, and with two nothing would say which one it runs.
    """
    name = tb.get("name", "tb.json")
    words = [command.split(None, 1) for command in tb.get("analyses", ())]
    transients = [command for command in words if command[:1] == ["tran"]]
    if len(transients) != 1:
        raise SystemExit(
            f"{name}: analyses must carry exactly one `tran` command, "
            f"found {len(transients)}"
        )
    args = transients[0][1].strip() if len(transients[0]) == 2 else ""
    if not args:
        raise SystemExit(
            f"{name}: the `tran` command carries no arguments (step and stop)"
        )
    return {"kind": "tran", "args": args}


def drive_measurement_rows():
    """Build fresh timing and current rows so each bench can apply its bounds."""
    return [
        measurement(
            "trise_s",
            "TRIG v(vout_n) VAL=0.1 RISE=1 TARG v(vout_n) VAL=0.9 RISE=1",
            "s",
            spec_row="rise_fall_time",
        ),
        measurement(
            "tfall_s",
            "TRIG v(vout_n) VAL=0.9 FALL=1 TARG v(vout_n) VAL=0.1 FALL=1",
            "s",
            spec_row="rise_fall_time",
        ),
        measurement(
            "tpdlh_s",
            "TRIG v(vin_n) VAL=0.5 RISE=1 TARG v(vout_n) VAL=0.5 RISE=1",
            "s",
            spec_row="propagation_delay",
        ),
        measurement(
            "tpdhl_s",
            "TRIG v(vin_n) VAL=0.5 FALL=1 TARG v(vout_n) VAL=0.5 FALL=1",
            "s",
            spec_row="propagation_delay",
        ),
        expr_measurement(
            "ipeak_source_a",
            "A",
            "vecmax(i(vimeas))",
            spec_row="peak_source_current",
        ),
        expr_measurement(
            "ipeak_sink_a",
            "A",
            "-vecmin(i(vimeas))",
            spec_row="peak_sink_current",
        ),
    ]


_MEAS_KEYWORDS = frozenset(("trig", "targ", "val", "rise", "fall", "find", "at"))


def _spelled(word):
    keyword, equals, value = word.partition("=")
    if keyword.lower() in _MEAS_KEYWORDS:
        return keyword.upper() + equals + value
    return word


def meas_tran_index(tb):
    """The manifest's ``meas tran`` commands, split into tokens, by lowercased label.

    Every command under a label is kept in ``analyses`` order, incomplete ones
    and those of any kind included: judging them is :func:`meas_words`'s job,
    for the labels it is asked about.
    """
    index = {}
    for command in tb.get("analyses", ()):
        words = command.split()
        if len(words) >= 3 and [word.lower() for word in words[:2]] == ["meas", "tran"]:
            index.setdefault(words[2].lower(), []).append(words)
    return index


def meas_words(tb, index, name, label, kind):
    """The tokens of the manifest's one ``meas tran <label> <kind>`` command.

    ``index`` is ``tb``'s :func:`meas_tran_index`, built once by a caller
    that looks up several commands. Exactly one such transient command, of
    ``kind``, must stand behind the ``name`` card (issues #789, #805): with
    none, with two, or with one of another kind, nothing would say which
    instant or crossing the request reports.
    """
    manifest_name = tb.get("name", "tb.json")
    named = index.get(label.lower(), [])
    found = [
        command
        for command in named
        if len(command) > 3 and command[3].lower() == kind.lower()
    ]
    if len(named) != 1 or len(found) != 1:
        raise SystemExit(
            f"{manifest_name}: analyses must carry exactly one "
            f"`meas tran {label} {kind}` command behind the `{name}` card "
            f"and no other `meas tran {label}` command, "
            f"found {len(named)} named {label} ({len(found)} of kind {kind})"
        )
    return found[0]


def format_meas_card(name, words):
    """Render validated ``meas tran`` tokens under the request's measurement name."""
    return "." + " ".join(
        ["meas", "tran", name, *(_spelled(word) for word in words[3:])]
    )


def meas_card(tb, index, name, label, kind):
    """The manifest's one ``meas tran <label> <kind>`` command as the ``name`` card.

    ``analyses`` is the control block the harness renders into every local
    deck: the ``meas tran`` command it carries behind ``label`` is the one
    the local sweep grades, so the ``name`` card is that command with its
    meas name swapped for ``name`` and its keywords in the committed
    requests' spelling. Keywords are matched without regard to case; nodes
    and values are carried as written. The command is looked up, and refused,
    by :func:`meas_words`.
    """
    words = meas_words(tb, index, name, label, kind)
    return format_meas_card(name, words)


def uvlo_probes(tb):
    """The UVLO diagnostics, each its manifest's own mid-pulse FIND command.

    Both with-UVLO manifests sample lockout, OUT and VDD_DRV mid-way through
    IN's first high pulse (decision record 0001 Decision 5 evidence) with
    the ``meas tran`` FIND commands in ``analyses`` -- the control block the
    harness renders into every local deck -- and ``measure`` aliases each
    command to a probe's fleet measurement name, ``uvlo_lockout_at_in_high``
    being ``lockout_at_in_high``. Each row is the aliased command under the
    fleet name (issue #784), so a request samples where the local sweep
    samples. Until then the FIND expressions were typed out here at 200 ns
    and each caller named its own lockout node, so a manifest's sample time
    could move and the requests went on reporting the same names for a
    different instant. The lockout command names the node the netlist under
    test resolves -- the schematic manifest's hierarchical ``x3.lockout``,
    the extracted one's flat ``x3_lockout``.

    Each row is a FIND, so it returns a value at every corner, UVLO-locked
    included. Rows follow request order (lockout, OUT, VDD_DRV) and carry no
    limits: which rows a bench keeps, and whether they are graded, stay the
    caller's. Exactly one ``meas tran <alias>`` command, of kind FIND, must
    stand behind each probe (:func:`meas_card`, issue #805) -- all three,
    whichever rows a caller keeps: a probe ``measure`` does not alias, or
    one with no such command, two behind it, or another kind under the same
    alias, fails generation before a write -- nothing would say which instant
    the request reports.
    """
    name = tb.get("name", "tb.json")
    aliases = tb.get("measure", {})
    index = meas_tran_index(tb)
    rows = []
    for probe in (
        "uvlo_lockout_at_in_high",
        "uvlo_vout_at_in_high_v",
        "uvlo_vdrv_at_in_high_v",
    ):
        label = aliases.get(probe)
        if label is None:
            raise SystemExit(
                f"{name}: measure must alias {probe} to a `meas tran` FIND command"
            )
        rows.append(
            {
                "name": probe,
                "unit": "V",
                "spice": meas_card(tb, index, probe, label, "FIND"),
            }
        )
    return rows


def schematic_measurements(tb, tier, overrides=None, *, include_vdrv_probe=False):
    """The schematic drive bench's measurement rows, at one tier's bounds.

    The six drive rows (:func:`drive_measurement_rows`), each graded at its
    check's bound in ``tb`` for ``tier`` -- ``nominal`` or ``stretch`` -- then
    ``overrides`` laid on top per measurement: the form a ratified
    corner-scoped bound takes on an item-5 shard (DR-0016, DR-0020). A shard
    carries one bound for every corner, so an excepted corner gets a shard of
    its own.
    """
    if tier not in ("nominal", "stretch"):
        raise ValueError(f"Unknown drive tier: {tier}")
    rows = drive_measurement_rows()
    for row in rows:
        name = row["name"]
        limits = effective_limits(tb["checks"][name], stretch=tier == "stretch")
        limits.update((overrides or {}).get(name, {}))
        if limits:
            row["limits"] = limits

    # UVLO end-to-end behaviour (decision record 0001 Decision 5): reported, not
    # graded -- the harness record scores these informational too, and the UVLO
    # trip points are an open finding (spec Sec.5, DR-0018), not a ratified bound.
    # Validate all three probes even when only lockout and OUT are requested.
    probes = uvlo_probes(tb)
    return rows + (probes if include_vdrv_probe else probes[:2])


def schematic_request(
    tb, processes, temps, supply, tier, *, overrides=None, include_vdrv_probe=False
):
    """One `klt sim` request of the schematic drive bench, over ``body.spice``.

    The builder of the seven item-5 shards (:func:`item5_shard_requests`)
    and, through it, of the item-7 PEX pair and the attribution controls
    (issue #778). The caller selects the corners -- ``processes``, ``temps``
    and the tied rail points as ``supply``, a `corners.supply_v` object --
    because each stands on a grid of its own: the shards partition the
    45 + 15 corners, the PEX pair runs the unsharded matrices, the controls
    one point. Everything else comes from ``tb``, the schematic bench's
    manifest, whoever the caller is: the bounds
    (:func:`schematic_measurements`), the probe rows and the transient
    command (:func:`transient_analysis`). Set ``include_vdrv_probe`` to include
    the VDD_DRV row after the default lockout and OUT rows.
    """
    return envelope(
        "body.spice",
        {
            "process": process_entries(processes),
            "temperature_c": temps,
            "supply_v": dict(supply),
        },
        transient_analysis(tb),
        schematic_measurements(
            tb, tier, overrides, include_vdrv_probe=include_vdrv_probe
        ),
    )


def pex_measurements(probes):
    """Keep probes usable on the flat extracted DUT and its attribution controls.

    The flat netlist cannot resolve schematic node names such as ``x3.lockout``:
    a probe whose ``spice`` names one is dropped, the rest keep their order.
    """
    return [probe for probe in probes if "x3." not in probe.get("spice", "")]


# The seven item-5 shards (issues #367, #376), in the order the signoff CLI
# writes them: (tier, shard, processes, temperatures in C, tied rail points
# as (logic V, drive V), overrides). A request's `measurements[].limits` hold
# at every one of its corners, so each ratified corner-scoped exception takes
# a shard of its own carrying that bound -- DR-0020's ipeak_source_a floor at
# ss / -40 C on the low line, DR-0016's ipeak_sink_a floor at ss and sf /
# 125 C on the 6 V stretch rail -- while every other corner keeps its
# spec/gate-driver.md Sec.3 bound; the union is exactly the 45 nominal + 15
# stretch corners. One definition for the signoff CLI and the UVLO override
# study's drive bench (issue #1416), which compares its two arms on these
# shards, so a corner or an override cannot move in one and not the other.
# Typed out rather than taken from PROCESSES / TEMPS_C and the harness rail
# grid above: the shards name their corners, do not follow a change to the
# unsharded default grid, and must not compute the opt-in stretch points.
_ITEM5_LOW_LINE = (2.97, 4.5)
_ITEM5_MID_HIGH_LINE = ((3.3, 5.0), (3.63, 5.5))
_ITEM5_NOMINAL = (_ITEM5_LOW_LINE, *_ITEM5_MID_HIGH_LINE)
_ITEM5_STRETCH = ((3.3, 6.0),)
_ITEM5_SHARDS = (
    (
        "nominal",
        "main",
        ("tt", "ff", "fs", "sf"),
        (-40.0, 27.0, 125.0),
        _ITEM5_NOMINAL,
        None,
    ),
    (
        "nominal",
        "ss-warm-hot",
        ("ss",),
        (27.0, 125.0),
        _ITEM5_NOMINAL,
        None,
    ),
    (
        "nominal",
        "ss-cold-mid-high",
        ("ss",),
        (-40.0,),
        _ITEM5_MID_HIGH_LINE,
        None,
    ),
    (
        "nominal",
        "ss-cold-low",
        ("ss",),
        (-40.0,),
        (_ITEM5_LOW_LINE,),
        {"ipeak_source_a": {"min": 0.45}},  # DR-0020
    ),
    (
        "stretch",
        "main",
        ("tt", "ff", "fs"),
        (-40.0, 27.0, 125.0),
        _ITEM5_STRETCH,
        None,
    ),
    (
        "stretch",
        "slow-cold-mid",
        ("ss", "sf"),
        (-40.0, 27.0),
        _ITEM5_STRETCH,
        None,
    ),
    (
        "stretch",
        "hot-slow",
        ("ss", "sf"),
        (125.0,),
        _ITEM5_STRETCH,
        {"ipeak_sink_a": {"min": 0.85}},  # DR-0016
    ),
)


def item5_shard_requests(tb):
    """The seven item-5 shards as ``(request stem, request)``, in file order.

    Each stem is ``{tier}-{shard}``, the suffix of the signoff CLI's
    ``request-{stem}.json``; each request is :func:`schematic_request` over
    the shard's row of :data:`_ITEM5_SHARDS`, so it carries what every
    schematic drive request does from ``tb`` -- the tier's bounds under the
    row's overrides, the two probe rows and the transient command. Built on
    every call, never shared: a caller may edit the request it is handed --
    the netlist, the rows, the options, the batch split -- and no other
    caller, nor a later call, sees the edit. The override study stands each
    arm's deck on a call of its own that way (issue #1416).
    """
    return [
        (
            f"{tier}-{shard}",
            schematic_request(
                tb,
                list(processes),
                list(temps),
                paired_supply_v(points),
                tier,
                overrides=overrides,
            ),
        )
        for tier, shard, processes, temps, points, overrides in _ITEM5_SHARDS
    ]


# The post-layout drive manifests' voltage extrema (issue #1020): OUT, IN,
# IN_DRV and the five taper nodes, each its maximum then its minimum, in the
# committed requests' row order. A row is named <node>_max_v / <node>_min_v,
# and that suffix is the reduction its manifest expression must apply.
_EXTREMUM_NODES = ("vout", "vin", "indrv", "n1", "n2", "n3", "n4", "n5")
_EXTREMUM_REDUCTIONS = (
    ("max", "maximum", "vecmax"),
    ("min", "minimum", "vecmin"),
)
# Match one single-line voltage reduction, allowing horizontal whitespace
# around tokens. Preserve the node's spelling, including hierarchical dots.
_EXTREMUM = re.compile(
    r"[ \t]*(\w+)[ \t]*\([ \t]*v[ \t]*"
    r"\([ \t]*(\w[\w.]*)[ \t]*\)[ \t]*\)[ \t]*",
    re.IGNORECASE,
)


def _extremum(tb, name, reduction, klt_function):
    """The ``name`` voltage-extremum row, its expression the manifest's own.

    ``measure`` carries the expression the local harness evaluates -- it
    renders a ``let`` of every entry into each local deck -- and the request
    carries the same expression in KLT's spelling, over the same node.
    Exactly one form translates -- ``reduction(v(<node>))``, the
    ``reduction`` the row's name asks for -- so a missing entry, one under
    the other reduction, or one of any other shape (a difference of two
    nodes, a current, a ``meas tran`` label) fails generation here, naming
    the row. A request that fell back to a typed-out operand, or carried the
    manifest's expression through unchanged, would grade a waveform the
    manifest no longer defines, under the same name and bound.
    """
    expr = tb.get("measure", {}).get(name)
    found = _EXTREMUM.fullmatch(expr) if isinstance(expr, str) else None
    if found is None or found[1].lower() != reduction:
        raise SystemExit(
            f"{tb.get('name', 'tb.json')}: measure must define {name} as "
            f"{reduction}(v(<node>)), found "
            f"{repr(expr) if expr is not None else 'nothing'}"
        )
    return {"name": name, "unit": "V", "expr": f"{klt_function}(v({found[2]}))"}


def voltage_extrema(tb):
    """The manifest's 16 voltage extrema as request rows, in request order.

    OUT, IN, IN_DRV and the five taper nodes, each its maximum then its
    minimum (:func:`_extremum`), by the ``measure`` key of each row's name.
    The two IN extrema have no manifest check and ride ungraded; the others
    are graded by :func:`measurements` like every other row.
    """
    return [
        _extremum(tb, f"{node}_{suffix}_v", reduction, klt_function)
        for node in _EXTREMUM_NODES
        for suffix, reduction, klt_function in _EXTREMUM_REDUCTIONS
    ]


def measurements(tb, stretch, extra_measurements=()):
    """The tb.json checks as klt measurements, at this tier's bounds.

    The base rows are the six timing and current rows
    (:func:`drive_measurement_rows`), then the manifest's 16 voltage extrema
    (:func:`voltage_extrema`). Match each row to its manifest check by
    measurement name. A row stays ungraded when its check is absent or
    supplies no bound at this tier. Facet-specific rows, such as the three
    UVLO probes, follow the base rows and receive their limits from the same
    manifest.
    """
    meas = drive_measurement_rows() + voltage_extrema(tb)

    for extra in extra_measurements:
        if "limits" in extra:
            raise SystemExit(
                f"{extra['name']}: extra measurements carry no limits; "
                "tb.json grades them by name or they ride ungraded"
            )
        meas.append(dict(extra))

    checks = tb["checks"]
    uncarried = set(checks) - {m["name"] for m in meas}
    if uncarried:
        raise SystemExit(
            f"tb.json checks no request measurement carries: {sorted(uncarried)}"
        )
    for row in meas:
        limits = effective_limits(checks.get(row["name"], {}), stretch)
        if limits:
            row["limits"] = limits
    return meas


def request(netlist, tb, stretch, extra_measurements=(), *, supply_override=None):
    """A complete `klt sim` request over ``netlist`` at one tier's bounds.

    The transient command is ``tb``'s own, through :func:`transient_analysis`
    (issue #761): the manifest of the facet being written, never the
    writer's, so a post-layout request cannot run for a duration its local
    harness sweep does not.

    ``supply_override``, a `corners.supply_v` object, is the supply axis to
    use instead of the tier's default grid, which is then not computed.
    ``stretch`` still selects the measurement bounds.
    """
    if supply_override is not None:
        supply = supply_override
    else:
        supply = stretch_supply_v() if stretch else nominal_supply_v()
    return envelope(
        netlist,
        {
            "process": process_entries(PROCESSES),
            "temperature_c": TEMPS_C,
            "supply_v": supply,
        },
        transient_analysis(tb),
        measurements(tb, stretch, extra_measurements),
    )


def write_requests(out_dir, tb, extra_measurements=()):
    """Write the four request-{tier}{suffix}.json files into ``out_dir``.

    Every request is built from ``tb``, the manifest the caller parsed: its
    bounds and its transient command (issues #686 and #761), and the bounds
    of the ``extra_measurements``. Each post-layout drive CLI loads the
    ``testbench/tb.json`` beside its own ``klt/`` directory once -- the
    plain drive facet's or the with-uvlo facet's -- and passes that object
    here, so the file set stays in lockstep while each bench is graded and
    run by its own manifest, and regenerating after a manifest edit is
    enough to move its requests. The writer reads nothing itself (issue
    #793): until it took the manifest as an argument it reopened the file,
    and the with-UVLO CLI, which had already read it once for its probes,
    could write four requests that each mixed two revisions of the
    testbench. The ``extra_measurements`` follow the base rows and are
    graded from that same manifest: the with-uvlo CLI's three UVLO probes,
    its own manifest's FIND commands (:func:`uvlo_probes`).

    One request is built per tier, not per file (issue #1031). Within a
    tier the RC and no-RC requests differ only in the top-level ``netlist``
    path, so the two no-RC requests -- nominal, then stretch -- are built
    and written first, and each RC request is its tier's request with that
    path replaced in a shallow copy. The copy shares its nested fields with
    its no-RC twin, which is safe here: :func:`klt_request.write_request`
    only serializes what it is handed, and neither request leaves this
    function. Until #1031 the builder ran once per file, so an RC request
    was assembled a second time from the same manifest, corner grid,
    transient command and bounds and matched its no-RC twin only because
    nothing changed between the two calls. The write order is unchanged:
    request-nominal.json, request-stretch.json, request-nominal-rc.json,
    request-stretch-rc.json.
    """
    built = {}
    for tier in ("nominal", "stretch"):
        built[tier] = request("body.spice", tb, tier == "stretch", extra_measurements)
        write_request(out_dir / f"request-{tier}.json", built[tier])
    for tier in ("nominal", "stretch"):
        rc = {**built[tier], "netlist": "body-rc.spice"}
        write_request(out_dir / f"request-{tier}-rc.json", rc)
