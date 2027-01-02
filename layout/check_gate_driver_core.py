#!/usr/bin/env python3
"""Check ``layout/gate_driver_core.gds`` against its source schematic netlist.

Five checks, all run against the *committed* GDS through `klt` -- none of
them reads the generator's internal state, so this is an independent audit of
the stream, not a replay of how it was built:

``devices``
    ``klt extract --deck gf180mcu`` the layout and compare every extracted
    transistor against ``design/netlist/gate_driver_core.spice``, flattened.
    A netlist device with ``nf=N m=M`` must appear as exactly ``N*M``
    extracted transistors of the same model, width ``W/N`` and the same
    length, whose gate net and (unordered) source/drain net pair match the
    schematic's (every device in the committed netlist has ``nf=1``, so today
    that is ``M`` transistors of width ``W``).  This is the issue's
    "connectivity/device-count check against the source netlist" -- it is
    deliberately *not* a full LVS run (that is issue #105's scope).

    The model is the full PDK name, voltage class included (issue #2469).
    ``klt extract --pdk`` writes ``nfet_06v0``/``pfet_06v0`` for a transistor
    drawn inside ``Dualgate`` and ``nfet_03v3``/``pfet_03v3`` for one that is
    not (klayout-tools #1119, klt 0.3.0), so a 5V/6V device drawn without its
    thick-oxide marker fails here, by name.  `klt lvs` does not see that
    fault: it compares the deck's generic ``nfet``/``pfet`` classes
    (``lvs/make_reference.py``, transform 2).  A `klt` older than 0.3.0
    extracts every transistor as a 3.3V model, so this check fails on each
    5V/6V device under it instead of passing.

    Note what this check can and cannot see: it re-derives the expected list
    through the generator's own ``parse_netlist_full``, so it audits the
    *stream* against that interpretation but cannot audit the interpretation
    itself.
    ``layout/test_gen_gate_driver_core.py`` is the independent half of that
    (issue #129).

``mim_stack``
    The same ``klt extract`` output, read for the ``XCCOMP*`` MiM capacitors
    the level shifter's compensation stack is built from (issue #166,
    spec/decision-records/0014).  Asserts the count, each device's *extracted*
    ``c_width``/``c_length`` against the schematic's, and -- the part DRC and
    LVS between them do not fully cover -- that the stack's interior nodes are
    genuinely **floating**: each one must touch exactly two capacitor
    terminals, no transistor terminal, and no top-level pin.

    It shares one read of the extraction with ``devices``
    (:func:`parse_extraction`): the transistors it rules against are exactly
    the ones ``devices`` counts (issue #600).

    That last ruling is the one this check exists for.  A stray strap, tie or
    shield on ``nccomp1``/``nccomp2``/``nccomp3`` changes the effective series
    capacitance, and neither verdict next door would necessarily catch it:
    DRC rules on geometry, not on intent, and LVS compares against a reference
    derived from the same netlist -- a *short* would show up there, but a
    connection to an otherwise-unused node, or a plate tied to something the
    reference also happens to model, need not.  Stating the floating property
    as its own mechanical assertion is cheaper than re-deriving it by eye
    every time the layout is regenerated.

``dnwell_partition``
    ``klt components`` with ``DNWELL`` (12/0) declared both as a conductor and
    as the via that joins it to ``Comp`` (22/0).  Every active region a DNWELL
    polygon overlaps therefore lands in the DNWELL's own component; every
    active region outside it does not.  The check asserts that component holds
    exactly the 5V/6V (``*_06v0``) devices' active regions and that every
    3.3V (``*_03v3``) device's active region is outside it -- DRM 7.2 /
    spec/gate-driver.md 2.4, the "no shared DNWELL" acceptance criterion.

    The "active region" counted here is the **gate-bearing** part of Comp
    (``Comp AND Poly``, one shape per finger), not every Comp shape.  Body
    taps are Comp too -- the per-device ties
    (``gen_gate_driver_core.Interconnect.body_ties()``, issue #132), the guard
    ring, and the corner/middle taps current ``klt gen mos_array`` cells draw
    themselves -- so a raw Comp count would have to predict how many taps the
    generator tool puts in each cell.  Counting channels instead pins the
    ruling that matters (which devices sit in the DNWELL) without that
    dependence.  The guard ring carries no poly, so it is no longer counted
    here; it stays outside DNWELL by construction (``GUARD_RING_MARGIN_UM`` >
    ``DNWELL_MARGIN_UM``) and an overlap would still add a second DNWELL
    region or a DRC finding.

``ground_rail_isolation``
    ``klt components`` over the *routed metal only* -- Metal1 (34/0) and
    Metal2 (36/0) as conductors, Via1 (35/0) as the sole bridge between them,
    net names read from the Metal2 text layer (36/10).  No PDK deck, no device
    recognition, and above all no deck-declared substrate global: this is a
    purely geometric connectivity ruling over the drawn interconnect.

    It asserts that **no component carries two distinct net names** (which
    generalizes past the two grounds for free -- any drawn short between any
    two named rails fails it) and, explicitly, that ``GND_LOGIC`` and
    ``GND_DRV`` land in *different* components.  It also asserts every routed
    net's label resolves to exactly one component, so the no-two-names ruling
    cannot pass vacuously because a label or a rail went missing.

    This check was added by issue #132, when drawing real substrate-tie
    geometry for *both* grounds appeared to remove the two extraction-side
    signals that used to distinguish them: against the `klt` build of the day,
    `klt extract` -- and therefore `klt lvs` -- reported ``GND_LOGIC`` and
    ``GND_DRV`` as one merged net regardless of the drawn metal, because the
    deck ties every NMOS body to one hardcoded substrate global
    (klayout-tools #1128).

    **Issue #221 disproved the merge half of that.** Under the `klt` build
    now installed, that global substrate identity surfaces as ``GND_LOGIC``
    on the NMOS *body* terminal only; ``GND_DRV`` extracts as its own,
    separate net on every ordinary terminal (klayout-tools #1149, a deck
    behavior drift -- re-running the *byte-identical* pre-#221 GDS no longer
    reproduces the merge; see ``layout/README.md``'s "Known gaps").  So
    ``klt lvs`` and this file's ``devices`` check can both see a cross-domain
    short again today, and this check is no longer the sole signal.

    It keeps its full value regardless, for two reasons.  It is the only one
    of the three that rules on the *drawn interconnect* rather than on the
    extractor's model of the substrate -- and #1149 is precisely the
    demonstration that that model can change under a design without the
    design changing at all.  And DRC covers none of it either way: two
    same-layer shapes on different nets that *overlap* merge into one polygon
    and raise no spacing violation.

``voltage_domain``
    ``klt layers --flattened`` for the three marker layers: ``DNWELL``,
    ``LVPWELL`` and ``Dualgate`` must each carry geometry.  It counts shapes
    and nothing else.  Whether ``Dualgate`` covers the right transistors is
    the ``devices`` check's ruling, through the extracted model name.

    Until issue #2469 this check also copied `klt extract`'s
    ``voltage_domain_warnings`` into the report, from when klt extracted
    every thick-oxide device as a 3.3V model and said so there
    (klayout-tools #552).  klt has not raised that warning for ``Dualgate``
    since it began binding the 6V models, so the field was always empty.

Usage::

    python3 layout/check_gate_driver_core.py                 # check the committed GDS
    python3 layout/check_gate_driver_core.py --gds /tmp/x.gds --report /tmp/r.json

Exit code 0 if every check passes, 1 otherwise.
"""

from __future__ import annotations

import argparse
import collections
import json
import os
import re
import sys
from typing import NamedTuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "common"))

import klt_report  # noqa: E402  (path set above)
from gen_gate_driver_core import (  # noqa: E402  (path set above)
    DEFAULT_PDK,
    HERE,
    L_COMP,
    L_DNWELL,
    L_DUALGATE,
    L_LVPWELL,
    L_METAL1,
    L_METAL2,
    L_METAL2_LABEL,
    L_VIA1,
    LV_MODELS,
    MV_MODELS,
    NETLIST_PATH,
    REPO_ROOT,
    TOP_CELL,
    Device,
    GenError,
    Passive,
    _spice_number,
    parse_netlist_full,
)

L_POLY = (30, 0)
DEFAULT_GDS = os.path.join(HERE, f"{TOP_CELL}.gds")


# --------------------------------------------------------------------------- #
# Extracted-netlist parsing
# --------------------------------------------------------------------------- #

_PARAM_RE = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(\S+)")

#: GND_LOGIC (3.3V group) and GND_DRV (5V/6V group) -- two drawn Metal2 nets,
#: two schematic pins, and (issue #221) two genuinely separate *extracted*
#: nets on every ordinary terminal. spec/decision-records/0001 Decision 1
#: makes them one electrical reference node only through a pad ring this bare
#: core block does not itself draw, so distinct is the electrically correct
#: picture at this level. Used by `ground_rail_isolation_verdict` below.
_GROUND_NETS = frozenset({"GND_LOGIC", "GND_DRV"})


def _device_key(model: str, w_um: float, l_um: float, gate: str, ds: frozenset) -> tuple:
    """The comparison key for one transistor: model, geometry, and net names.

    **The model is the full PDK name, so ``nfet_06v0`` and ``nfet_03v3`` are
    different keys.**  Until issue #2469 this was ``nfet`` or ``pfet`` only,
    because `klt` extracted every thick-oxide device as a 3.3V model and the
    names could not be compared.  klt 0.3.0 and later bind a transistor
    inside ``Dualgate`` to the 6V model (klayout-tools #1119).  With the
    shortened key, a 5V/6V device drawn without ``Dualgate`` over it had the
    same key as a correct one and passed this check, and `klt lvs` passed it
    too.  ``DeviceKeyModelTest`` in ``layout/test_gen_gate_driver_core.py``
    pins the distinction.

    **Net names are compared verbatim, ``GND_LOGIC`` and ``GND_DRV``
    included.**  An earlier revision of this module ran every name here
    through a ``_canon_net`` helper that collapsed the two grounds (and klt's
    own ``"GND_DRV|GND_LOGIC"`` merged label for them) onto one token,
    because gf180mcu's curated deck ties every NMOS body to one hardcoded
    substrate global (klayout-tools #1128) and, against the `klt` build of
    the day, that merge propagated to every terminal wired to either rail --
    so comparing them verbatim would have failed on a correct layout.

    Issue #221 re-ran the *byte-identical* pre-#221 GDS through the `klt` of
    the day and found that merge gone on every ordinary terminal
    (klayout-tools #1149, a deck behavior drift).  The canonicalization was
    therefore removed rather than narrowed, because there is no body
    terminal in this key to narrow it *to*: klt writes a 4-terminal MOS
    as ``X<id> <t1> <gate> <t3> <bulk> <model>`` and :func:`parse_extraction`
    passes only ``<gate>`` and the ``{<t1>, <t3>}`` pair in here -- all of
    them ordinary terminals.  The bulk terminal is `klt lvs`'s to compare,
    and since issue #2446 ``lvs/make_reference.py`` writes the schematic's
    own body net there as well, with no normalisation left.

    Keeping the collapse would have cost this check the one thing CLAUDE.md
    calls the design's central problem: a device wired to logic ground where
    the schematic says driver ground (or the reverse) produced an identical
    key, so this independent audit could not see a cross-domain wiring error
    that `klt lvs` and ``ground_rail_isolation`` would both still catch.
    ``DeviceKeyGroundDomainTest`` in ``layout/test_gen_gate_driver_core.py``
    pins the distinction.
    """
    return (model, round(w_um, 3), round(l_um, 3), gate, frozenset(ds))


def expected_devices(devices: list[Device]) -> collections.Counter:
    """Multiset of transistors the schematic calls for (``m`` expanded)."""
    expected: collections.Counter = collections.Counter()
    for device in devices:
        expected[
            _device_key(
                device.model, device.w_um, device.l_um, device.g, frozenset({device.d, device.s})
            )
        ] += device.fingers
    return expected


def _extracted_lines(spice_path: str) -> list[str]:
    """``spice_path``'s logical lines: ``+`` continuations joined, comments cut."""
    lines: list[str] = []
    with open(spice_path, encoding="utf-8") as handle:
        for raw in handle:
            stripped = raw.strip()
            if not stripped or stripped.startswith("*"):
                continue
            if stripped.startswith("+"):
                if lines:
                    lines[-1] += " " + stripped[1:].strip()
                continue
            lines.append(stripped)
    return lines


def _describe(key: tuple) -> str:
    model, w_um, l_um, gate, ds = key
    return f"{model} W={w_um}u L={l_um}u g={gate} d/s={{{', '.join(sorted(ds))}}}"


def _clean_net(token: str) -> str:
    """One extracted terminal token as a plain net name.

    KLayout's SPICE writer escapes a generated (unlabeled) net's name with a
    backslash -- ``\\$18`` -- so the backslash is escaping, not part of the
    name.  Nothing else is rewritten: a ``|``-joined name (klt's way of
    reporting one net that carries two labels) is left exactly as extracted,
    so that if one ever reappears it reads as the short it would be rather
    than being normalized out of sight (issue #221; see :func:`_device_key`).
    """
    return token.replace("\\", "")


def _extracted_capacitors(instance_cards: list[list[str]]) -> list[dict]:
    """Every extracted capacitor: ``{name, model, a, b, params}``, in file order.

    ``klt extract --pdk`` writes a two-terminal PDK device as
    ``X<id> <t1> <t2> <model> <param>=<value> ...``, so a MiM capacitor comes
    back carrying the *same* ``c_width``/``c_length`` parameter names the
    schematic states it with -- which is what makes a per-device geometry
    comparison possible here rather than only a count.

    The capacitor model follows the two terminals and immediately precedes
    the first parameter, if present.
    """
    found: list[dict] = []
    for tokens in instance_cards:
        if len(tokens) < 4:
            continue
        param_start = next(
            (i for i, token in enumerate(tokens) if "=" in token), len(tokens)
        )
        model = tokens[param_start - 1]
        if not model.startswith("cap_"):
            continue
        terminals = tokens[1 : param_start - 1]
        if len(terminals) != 2:
            continue
        found.append(
            {
                "name": tokens[0],
                "model": model,
                "a": _clean_net(terminals[0]),
                "b": _clean_net(terminals[1]),
                "params": dict(_PARAM_RE.findall(" ".join(tokens[param_start:]))),
            }
        )
    return found


def _extracted_pins(lines: list[str]) -> list[str]:
    """The extracted top cell's own pin list, off its ``.SUBCKT`` header.

    The first ``.subckt`` line in the file, in its own token order.
    """
    for line in lines:
        if line.lower().startswith(".subckt "):
            return [_clean_net(token) for token in line.split()[2:]]
    return []


class ExtractedNetlist(NamedTuple):
    """What one ``klt extract`` netlist states, read once (issue #600).

    ``devices`` -- a multiset of :func:`_device_key` tuples -- and
    ``mos_nets`` are both derived from the same recognized transistors, so the
    ``devices`` and ``mim_stack`` verdicts cannot disagree about which
    instances are transistors.  ``capacitors`` and ``pins`` keep rules of
    their own.  ``path`` is where klt wrote the netlist; the ``devices``
    record reports it.
    """

    path: str
    devices: collections.Counter
    mos_nets: set[str]
    capacitors: list[dict]
    pins: list[str]


def parse_extraction(spice_path: str) -> ExtractedNetlist:
    """Read one ``klt extract`` netlist into every fact the checks need.

    The file is opened and its ``+`` continuations joined exactly once,
    however many verdicts consume it.

    KLayout writes a 4-terminal MOS as ``X<id> <t1> <gate> <t3> <bulk>
    <model>``.  A MOS card has at least six tokens and its sixth names an
    ``nfet*`` or ``pfet*`` model, which goes into the device key exactly as
    written (issue #2469).  klt writes capacitors and resistors as
    ``X`` instances too, and they are excluded from both MOS facts here --
    once, for every reader (issue #600).  ``t1``/``t3`` are the drain/source
    pair, whose order is not meaningful for a symmetric MOS (a folded device
    alternates them finger to finger), so the device key compares them as an
    unordered pair.  ``mos_nets`` is every net a transistor terminal lands on,
    bulk included -- which is what lets ``mim_stack`` rule that a stack's
    interior node touches no transistor at all.
    """
    lines = _extracted_lines(spice_path)
    instance_cards = [line.split() for line in lines if line.startswith(("X", "x"))]
    devices: collections.Counter = collections.Counter()
    mos_nets: set[str] = set()
    for tokens in instance_cards:
        if len(tokens) < 6:
            continue
        model = tokens[5]
        if not (model.startswith("nfet") or model.startswith("pfet")):
            continue
        params = dict(_PARAM_RE.findall(" ".join(tokens[6:])))
        t1, gate, t3, bulk = (_clean_net(token) for token in tokens[1:5])
        key = _device_key(
            model,
            _spice_number(params["W"]) * 1e6,
            _spice_number(params["L"]) * 1e6,
            gate,
            frozenset({t1, t3}),
        )
        devices[key] += 1
        mos_nets.update((t1, gate, t3, bulk))
    return ExtractedNetlist(
        spice_path,
        devices,
        mos_nets,
        _extracted_capacitors(instance_cards),
        _extracted_pins(lines),
    )


def mim_stack_verdict(
    capacitors: list[dict],
    mos_nets: set[str],
    pins: list[str],
    passives: list[Passive],
) -> dict:
    """Rule on the extracted MiM stack: right devices, genuinely floating nodes.

    Pure (extraction facts in, check record out) for the same reason
    :func:`ground_rail_isolation_verdict` is -- its *failing* directions
    cannot be produced from the committed, correct GDS, so they are exercised
    from synthetic inputs in ``layout/test_gen_gate_driver_core.py`` on this
    repo's PDK-free CI runner.

    Four rulings:

    1. **Count and model.** One extracted capacitor per schematic capacitor,
       all of the model the schematic names.
    2. **Geometry, device by device.** Each extracted ``c_width``/
       ``c_length`` equals the schematic's -- the DRM MIMTM.8a minimum
       5.0 x 5.0 um that spec/decision-records/0014 ratified, read back off
       the drawn plates rather than assumed from the generator's intent.
    3. **Series topology.** Walking from the schematic chain's first node
       must traverse every capacitor exactly once and arrive at its last
       node.  A stack wired in parallel, or with one link shorted out, has
       the same device count and the same plate geometry -- only the walk
       tells them apart.
    4. **Interior nodes are floating.** Every node the walk passes through
       must touch exactly two capacitor terminals, no transistor terminal,
       and no top-level pin.  This is the ruling the issue calls the primary
       correctness risk: a stray strap, tie or shield there silently changes
       the effective series capacitance.
    """
    failures: list[str] = []
    models = sorted({cap["model"] for cap in capacitors})
    expected_models = sorted({p.model for p in passives})
    if len(capacitors) != len(passives):
        failures.append(
            f"{len(capacitors)} capacitor(s) extracted, expected {len(passives)}"
        )
    if models != expected_models:
        failures.append(
            f"extracted capacitor model(s) {models}, expected {expected_models}"
        )

    for cap in capacitors:
        try:
            width = _spice_number(cap["params"]["c_width"]) * 1e6
            length = _spice_number(cap["params"]["c_length"]) * 1e6
        except (KeyError, GenError):
            failures.append(
                f"extracted capacitor {cap['name']} carries no readable "
                f"c_width/c_length ({cap['params']})"
            )
            continue
        if not any(
            round(width, 3) == round(p.w_um, 3) and round(length, 3) == round(p.l_um, 3)
            for p in passives
        ):
            failures.append(
                f"extracted capacitor {cap['name']} is {width}x{length}um, "
                "which no schematic capacitor asks for"
            )

    # Rulings 3 and 4: walk the chain the schematic states, over the graph the
    # extraction reports.
    chain: list[str] = []
    interior: list[dict] = []
    if passives and len(capacitors) == len(passives):
        start = passives[0].plus
        end = passives[-1].minus
        incident: dict[str, list[dict]] = collections.defaultdict(list)
        for cap in capacitors:
            incident[cap["a"]].append(cap)
            incident[cap["b"]].append(cap)
        node = start
        remaining = list(capacitors)
        chain = [node]
        while remaining:
            options = [cap for cap in incident[node] if cap in remaining]
            if len(options) != 1:
                failures.append(
                    f"net {node} touches {len(options)} unvisited capacitor "
                    "terminal(s) walking the series chain, expected exactly 1 "
                    f"-- the extracted stack is not the schematic's series "
                    f"chain {[p.plus for p in passives] + [end]}"
                )
                break
            cap = options[0]
            remaining.remove(cap)
            node = cap["b"] if cap["a"] == node else cap["a"]
            chain.append(node)
        else:
            if node != end:
                failures.append(
                    f"the series chain from {start} ends at {node}, expected {end}"
                )

        pin_set = set(pins)
        for node in chain[1:-1]:
            terminals = len(incident[node])
            record = {
                "net": node,
                "capacitor_terminals": terminals,
                "on_transistor": node in mos_nets,
                "is_pin": node in pin_set,
            }
            interior.append(record)
            if terminals != 2:
                failures.append(
                    f"interior series node {node} touches {terminals} capacitor "
                    "terminal(s), expected exactly 2"
                )
            if record["on_transistor"]:
                failures.append(
                    f"interior series node {node} also lands on a transistor "
                    "terminal -- it is not floating, and the stack's effective "
                    "capacitance is not the schematic's"
                )
            if record["is_pin"]:
                failures.append(
                    f"interior series node {node} is a top-level pin -- it "
                    "carries a label or a connection it should not have"
                )

    return {
        "name": "mim_stack",
        "passed": not failures,
        "schematic_capacitors": len(passives),
        "extracted_capacitors": len(capacitors),
        "models": models,
        "chain": chain,
        "interior_nodes": interior,
        "failures": failures,
    }


# --------------------------------------------------------------------------- #
# Checks
# --------------------------------------------------------------------------- #


def devices_verdict(devices: list[Device], extraction: ExtractedNetlist, report: dict) -> dict:
    """Rule on the extracted transistors: exactly the schematic's multiset.

    Pure like :func:`mim_stack_verdict` -- the schematic's devices, the
    parsed extraction and the `klt extract` report in, the check record out
    -- so the comparison is pinned PDK-free in
    ``layout/test_gen_gate_driver_core.py`` even though only a real `klt`
    run can produce its passing input.
    """
    expected = expected_devices(devices)
    missing = expected - extraction.devices
    extra = extraction.devices - expected
    spice_path = extraction.path
    return {
        "name": "devices",
        "passed": not missing and not extra,
        "netlist_devices": len(devices),
        "expected_transistors": sum(expected.values()),
        "extracted_transistors": sum(extraction.devices.values()),
        "extracted_device_counts": report.get("device_counts"),
        "extracted_net_count": report.get("net_count"),
        "extracted_netlist": os.path.relpath(spice_path, REPO_ROOT)
        if spice_path.startswith(REPO_ROOT)
        else spice_path,
        "missing": [{"device": _describe(k), "count": v} for k, v in missing.items()],
        "unexpected": [{"device": _describe(k), "count": v} for k, v in extra.items()],
    }


def _shape_counts(rows: list[dict]) -> dict[str, int]:
    """Map name to shape count for one `klt components` conductor or via list."""
    return {row["name"]: row.get("shape_count", 0) for row in rows}


def check_dnwell_partition(gds: str, devices: list[Device]) -> dict:
    """Assert the 3.3V and 5V/6V devices never share a DNWELL (DRM 7.2)."""
    response = klt_report.run_klt_json(
        [
            "components",
            gds,
            "--top",
            TOP_CELL,
            "--conductors",
            json.dumps(
                [
                    {"name": "dnwell", "layer": list(L_DNWELL)},
                    # Gate-bearing Comp only: one shape per transistor finger,
                    # independent of how many body taps surround each device.
                    {"name": "active", "layer": list(L_COMP), "and": [list(L_POLY)]},
                ]
            ),
            "--vias",
            json.dumps(
                [
                    {
                        "name": "active_in_dnwell",
                        "layer": list(L_DNWELL),
                        "between": ["dnwell", "active"],
                    }
                ]
            ),
        ]
    )

    mv_devices = [d for d in devices if d.model in MV_MODELS]
    lv_devices = [d for d in devices if d.model in LV_MODELS]
    unknown = [d.model for d in devices if d.model not in MV_MODELS | LV_MODELS]

    expected_in_dnwell = sum(d.fingers for d in mv_devices)
    expected_outside = sum(d.fingers for d in lv_devices)

    dnwell_regions = 0
    dnwell_bbox = None
    active_in_dnwell = 0
    active_outside = 0
    for component in response.get("components", []):
        found = _shape_counts(component.get("conductors", []))
        dnwell = found.get("dnwell", 0)
        if dnwell > 0:
            if dnwell_regions == 0:
                dnwell_bbox = component["bbox_um"]
            dnwell_regions += 1
            active_in_dnwell += found.get("active", 0)
        elif dnwell == 0:
            active_outside += found.get("active", 0)

    failures: list[str] = []
    if unknown:
        failures.append(f"device model(s) not classified as 3.3V or 5V/6V: {sorted(set(unknown))}")
    if dnwell_regions != 1:
        failures.append(f"expected exactly one DNWELL region, found {dnwell_regions}")
    if active_in_dnwell != expected_in_dnwell:
        failures.append(
            f"{active_in_dnwell} gate region(s) inside DNWELL, expected "
            f"{expected_in_dnwell} (the fingers of {len(mv_devices)} 5V/6V device(s))"
        )
    if active_outside != expected_outside:
        failures.append(
            f"{active_outside} gate region(s) outside every DNWELL, expected "
            f"{expected_outside} (the fingers of {len(lv_devices)} 3.3V device(s))"
        )
    return {
        "name": "dnwell_partition",
        "passed": not failures,
        "dnwell_regions": dnwell_regions,
        "mv_devices": len(mv_devices),
        "lv_devices": len(lv_devices),
        "gate_regions_in_dnwell": active_in_dnwell,
        "gate_regions_outside_dnwell": active_outside,
        "dnwell_bbox_um": dnwell_bbox,
        "failures": failures,
    }


def routed_nets(devices: list[Device]) -> list[str]:
    """The net names the generator routes a labeled Metal2 rail pair for.

    Re-derived here with the same expression ``gen_gate_driver_core.build()``
    uses (``{d, g, s}`` over every device), so the isolation check below knows
    how many labeled rails it is *supposed* to find rather than only auditing
    whatever labels happen to be in the stream.
    """
    return sorted({n for device in devices for n in (device.d, device.g, device.s)})


def ground_rail_isolation_verdict(response: dict, expected_nets: list[str]) -> dict:
    """Rule on a ``klt components`` response: no drawn short between two nets.

    The verdict compares labeled metal components with the expected net names,
    independently of the extraction deck's substrate model. Taking both as
    inputs lets the PDK-free layout tests exercise shorts, opens and missing
    labels with synthetic component reports.

    Three rulings, in the order their failure messages read best:

    1. **No component carries two distinct net names.**  Two rails joined by
       any drawn Metal1/Via1/Metal2 path land in one component and carry both
       labels.  It is deliberately stated over *all* nets rather than only the
       two grounds -- the general form costs nothing and catches, say, an
       ``OUT``/``VDD_DRV`` short the same way.  It rules on the drawn metal
       only, so unlike `klt lvs` it does not depend on what the extraction
       deck's substrate global merges in any given `klt` build (#1128/#1149).
    2. **Every expected net resolves to exactly one component.**  Zero means
       the rail or its label vanished (which would make ruling 1 pass
       vacuously); more than one means the net is drawn open, split across
       unconnected islands.
    3. **``GND_LOGIC`` and ``GND_DRV`` are in different components**, stated
       explicitly so the failure names the two rails this check exists for
       even though ruling 1 already implies it.

    The returned ``components`` table has one row per *named* component.  The
    stream also holds metal that carries no net label -- pads inside device
    cells, the links between a resistor's series units -- and each such piece
    is a component of its own.  No ruling above can turn on one, and its row
    would hold an id and three shape counts but no position to find it by, so
    it is counted in ``component_count`` and left out of the table.
    """
    components = response.get("components", [])
    by_net: dict[str, list[str]] = collections.defaultdict(list)
    per_component: list[dict] = []
    failures: list[str] = []

    for component in components:
        names = sorted({label for label in component.get("labels", []) if label})
        if not names:
            continue
        conductors = _shape_counts(component.get("conductors", []))
        vias = _shape_counts(component.get("vias", []))
        per_component.append(
            {
                "component": component.get("id"),
                "nets": names,
                "m1_shapes": conductors.get("m1", 0),
                "m2_shapes": conductors.get("m2", 0),
                "via1_shapes": vias.get("via1", 0),
            }
        )
        for name in names:
            by_net[name].append(component.get("id"))
        if len(names) > 1:
            failures.append(
                f"component {component.get('id')} carries {len(names)} distinct net "
                f"names ({', '.join(names)}) -- these nets are shorted together in "
                "the drawn Metal1/Via1/Metal2 interconnect"
            )

    for net in expected_nets:
        owners = by_net.get(net, [])
        if len(owners) == 0:
            failures.append(
                f"net {net} has no labeled metal component -- its rail or its "
                "Metal2 label is missing from the stream"
            )
        elif len(owners) > 1:
            failures.append(
                f"net {net} is split across {len(owners)} unconnected metal "
                f"components ({', '.join(owners)}) -- drawn open"
            )

    ground_owners = {net: by_net.get(net, []) for net in sorted(_GROUND_NETS)}
    if all(len(owners) == 1 for owners in ground_owners.values()):
        if len({owners[0] for owners in ground_owners.values()}) == 1:
            failures.append(
                "GND_LOGIC and GND_DRV share one drawn metal component "
                f"({ground_owners['GND_DRV'][0]}) -- the two ground domains are "
                "shorted in the drawn interconnect, ruled here on the drawn "
                "metal alone, with no dependence on whatever the extraction "
                "deck's substrate global happens to merge (klayout-tools "
                "#1128/#1149)"
            )

    return {
        "name": "ground_rail_isolation",
        "passed": not failures,
        "component_count": len(components),
        "expected_nets": len(expected_nets),
        "ground_components": {net: owners for net, owners in ground_owners.items()},
        "components": sorted(per_component, key=lambda entry: entry["nets"]),
        "failures": failures,
    }


def routed_metal_components(gds: str, top: str = TOP_CELL) -> dict:
    """``klt components`` over the routed metal stack, with net names attached.

    The layer stack lives here, in one place, so
    ``layout/ground_rail_negative_control.py`` can prove *this* invocation
    (these conductors, this via, this label layer) is capable of reporting a
    short, rather than proving it about a re-typed copy of it.
    """
    return klt_report.run_klt_json(
        [
            "components",
            gds,
            "--top",
            top,
            "--conductors",
            json.dumps(
                [
                    {"name": "m1", "layer": list(L_METAL1)},
                    {"name": "m2", "layer": list(L_METAL2)},
                ]
            ),
            "--vias",
            json.dumps(
                [{"name": "via1", "layer": list(L_VIA1), "between": ["m1", "m2"]}]
            ),
            "--label-layers",
            json.dumps([{"name": "m2_label", "layer": list(L_METAL2_LABEL)}]),
        ]
    )


def check_voltage_domain(gds: str) -> dict:
    """Assert each voltage-domain marker layer carries geometry.

    A shape count per layer, not a placement ruling: which transistors
    ``Dualgate`` covers is read off the extracted model names by ``devices``.
    """
    response = klt_report.run_klt_json(["layers", gds, "--top", TOP_CELL, "--flattened"])
    by_layer = {
        (layer["layer"], layer["datatype"]): layer for layer in response.get("layers", [])
    }
    marker_layers = {
        "DNWELL": L_DNWELL,
        "LVPWELL": L_LVPWELL,
        "Dualgate": L_DUALGATE,
    }
    drawn = {
        name: by_layer.get(key, {}).get("flattened_shapes")
        or by_layer.get(key, {}).get("shapes")
        for name, key in marker_layers.items()
    }
    failures = [name for name, count in drawn.items() if not count]
    return {
        "name": "voltage_domain",
        "passed": not failures,
        "marker_shape_counts": drawn,
        "failures": [f"voltage-domain marker layer {name} carries no geometry" for name in failures],
    }


# --------------------------------------------------------------------------- #
# Entry point
# --------------------------------------------------------------------------- #


def _redact_local_paths(value):
    """Drop machine-local PDK install paths from a committed report.

    The same rule design/README.md applies to xschem's ``sch_path`` header: an
    absolute path from whichever machine ran the tool is meaningless (and
    sometimes misleading) to every other reader, so it does not get committed.
    """
    if isinstance(value, dict):
        return {
            key: _redact_local_paths(item)
            for key, item in value.items()
            if key not in ("root", "source")
        }
    if isinstance(value, list):
        return [_redact_local_paths(item) for item in value]
    return value


def run(gds: str, pdk: str, work_dir: str) -> dict:
    # Resistors (issue #221) are audited by `klt lvs` against
    # `lvs/make_reference.py`'s reference netlist, not by this script's own
    # checks -- none of the checks below (devices/mim_stack/dnwell_partition/
    # ground_rail_isolation/voltage_domain) need the resistor list.
    _, devices, passives, _resistors = parse_netlist_full(NETLIST_PATH)
    spice_path = os.path.join(work_dir, f"{TOP_CELL}.extracted.spice")
    extract_report = klt_report.run_klt_json(
        [
            "extract",
            gds,
            "--deck",
            "gf180mcu",
            "--pdk",
            pdk,
            "--top",
            TOP_CELL,
            "-o",
            spice_path,
        ]
    )
    extraction = parse_extraction(spice_path)
    checks = [
        devices_verdict(devices, extraction, extract_report),
        mim_stack_verdict(
            extraction.capacitors, extraction.mos_nets, extraction.pins, passives
        ),
        check_dnwell_partition(gds, devices),
        ground_rail_isolation_verdict(
            routed_metal_components(gds), routed_nets(devices)
        ),
        check_voltage_domain(gds),
    ]
    return {
        "layout": os.path.relpath(gds, REPO_ROOT) if gds.startswith(REPO_ROOT) else gds,
        "source_netlist": os.path.relpath(NETLIST_PATH, REPO_ROOT),
        "top_cell": TOP_CELL,
        "pdk": _redact_local_paths(extract_report.get("pdk")),
        "provenance": _redact_local_paths(extract_report.get("provenance")),
        "passed": all(check["passed"] for check in checks),
        "checks": checks,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--gds", default=DEFAULT_GDS, help="layout to check (default: %(default)s)")
    parser.add_argument("--pdk", default=DEFAULT_PDK, help="PDK variant (default: %(default)s)")
    parser.add_argument(
        "--work-dir",
        default=None,
        help="where to write the extracted netlist (default: alongside --gds)",
    )
    parser.add_argument("--report", default=None, help="also write the JSON report here")
    args = parser.parse_args(argv)

    gds = os.path.abspath(args.gds)
    if not os.path.exists(gds):
        print(f"error: {gds} does not exist -- run layout/gen_gate_driver_core.py first", file=sys.stderr)
        return 1
    work_dir = os.path.abspath(args.work_dir) if args.work_dir else os.path.dirname(gds)
    os.makedirs(work_dir, exist_ok=True)

    try:
        result = run(gds, args.pdk, work_dir)
    except (GenError, KeyError, klt_report.KltRunError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    for check in result["checks"]:
        status = "PASS" if check["passed"] else "FAIL"
        print(f"[{status}] {check['name']}")
        for key, value in check.items():
            # "components" is ground_rail_isolation's per-net evidence table --
            # one row per routed net, useful in the committed JSON report but
            # far too wide for the console summary.
            if key in (
                "name",
                "passed",
                "failures",
                "missing",
                "unexpected",
                "components",
            ):
                continue
            print(f"         {key}: {value}")
        for failure in check.get("failures", []):
            print(f"         ! {failure}")
        for entry in check.get("missing", []):
            print(f"         ! missing {entry['count']}x {entry['device']}")
        for entry in check.get("unexpected", []):
            print(f"         ! unexpected {entry['count']}x {entry['device']}")

    if args.report:
        with open(os.path.abspath(args.report), "w", encoding="utf-8") as handle:
            json.dump(result, handle, indent=2)
            handle.write("\n")
        print(f"report: {args.report}")

    print("PASS" if result["passed"] else "FAIL")
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
