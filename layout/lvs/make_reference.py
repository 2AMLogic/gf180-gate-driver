#!/usr/bin/env python3
"""Emit the LVS **reference** netlist for ``gate_driver_core``.

``klt lvs`` compares a layout-extracted netlist against a reference netlist.
The reference cannot be ``design/netlist/gate_driver_core.spice`` verbatim,
because the extraction deck's own device-class/body-terminal capabilities
differ from what the schematic states -- mirroring
``2AMLogic/gf180-bandgap``'s ``layout/lvs/make_reference.py`` (CLAUDE.md:
"Harness bootstrap: copy the sim-harness pattern from 2AMLogic/gf180-bandgap
rather than reinventing it"), this script mechanically derives the reference
from the committed schematic netlist via
:func:`layout.gen_gate_driver_core.parse_netlist_full` -- the *same* parser
the generator itself draws from, so the drawn geometry and the LVS reference
cannot disagree about device count/W/L/connectivity -- applying exactly the
transformations the extraction deck's own capabilities and this layout's own
drawn decomposition imply. No hand editing, no per-device fudging.

Transformations applied (see ``layout/README.md`` "What the LVS verdict does
and does not cover" for the full rationale):

1. **Expand each device to its drawn finger count.** A netlist device with
   ``nf=N m=M`` draws as ``N*M`` parallel unit transistors of ``W/N`` each
   (``layout/gen_gate_driver_core.py``'s own ``Device.fingers``/``w_um``);
   ``klt extract`` reads each drawn finger back as its own separate
   transistor, so the reference must too.
2. **Device class: generic ``nfet``/``pfet``, not the schematic's
   voltage-flavored model name.** `klt lvs` pairs every MOS on the deck's
   base ``nfet``/``pfet`` device class, whatever ``Dualgate`` covers. The
   voltage flavor is only in the model name `klt extract --pdk` writes
   (``nfet_06v0`` inside the marker, ``nfet_03v3`` outside it, klayout-tools
   #1119), not in the class. Using the schematic's own flavored model name
   in the reference (e.g. ``nfet_06v0``) makes `klt lvs` see it as an
   unrelated device class from the layout's plain ``nfet``, and the whole
   compare fails to find a single correspondence -- confirmed against a real
   `klt lvs` run of the committed GDS (0 of 2315 devices matched, again on
   `klt` 0.10.19).

   **So this LVS does not compare voltage class.** A 5 V/6 V device drawn
   without ``Dualgate`` over it still matches (measured:
   ``layout/README.md``, "Known gaps"). The check that fails on it is
   ``check_gate_driver_core.py``'s ``devices``, which compares the extracted
   model name (issue #2469). `klt lvs` can compare flavors when the request
   sets ``options.compare_mos_flavour``, but that needs a reference in the
   ``subckt-call`` form, which this script does not write (#2483).
3. **NMOS body terminal -> the schematic's own GND_LOGIC/GND_DRV assignment
   (issue #2446).** ``device.b`` directly, as transform 4 does for PMOS.
   `klt` 0.10.0 and later give every NMOS inside one connected DNWELL a
   single body net, named by the substrate taps inside that DNWELL
   (klayout-tools #8337). This layout has one DNWELL, so its extraction
   reads ``GND_DRV`` on the 1102 NMOS bodies of the 5 V/6 V group and
   ``GND_LOGIC`` on the 3 of the 3.3 V group, which is the schematic's own
   split. `klt lvs` compares that extracted net device by device: one
   extracted body on the other ground is a mismatch.

   A match is not proof that each device's own tap is connected. The 17
   LVPWELL patches share the DNWELL's one body net, so the other taps hide
   an open tap in any one patch (measured: ``layout/README.md``, "LVS").

   Before issue #2446 this transform wrote ``GND_LOGIC`` on every NMOS body,
   because older `klt` builds tied all of them to the deck's one global
   substrate net (internal name ``vsubs``, which this layout's taps name
   ``GND_LOGIC``) whatever the layout drew (klayout-tools #1128). A
   reference written that way matches only an extraction with all 1105
   bodies on ``GND_LOGIC``: it fails on a correct layout under `klt` 0.10.0
   or later, and it still matches when every ``GND_DRV`` body is moved to
   ``GND_LOGIC``. The last LVS report compared against that form is
   ``20261222-030221-814ebc0`` (`klt` 0.9.2.dev1029).
4. **PMOS body terminal -> the schematic's own VDD_LOGIC/VDD_DRV assignment
   (issue #132).** `klt`'s gf180mcu deck
   derives a genuine per-Nwell-island well tie from an Nplus-covered Comp
   shape inside Nwell (`decks/gf180mcu.py`'s `tap_nplus` field, klayout-tools
   issue #1084) -- confirmed by drawing exactly that
   (``gen_gate_driver_core.py``'s ``Interconnect.body_ties()``: a per-device
   Comp+Nplus+Contact+Metal1 tap inside a redundant Nwell rectangle sized to
   merge with `klt gen mos_array`'s own internal Nwell, wired to the
   device's own ``VDD_LOGIC``/``VDD_DRV`` rail) and re-running `klt extract`:
   `unbiased_pmos_body_nets` drops from 660 entries to zero. Because each
   PMOS device's Nwell island is geometrically independent (11 separate,
   non-touching islands, one per schematic instance -- no well-merge
   geometry across devices), each ties to its *own* device's real body net
   with no cross-device or cross-domain merge risk. So this
   transform uses ``device.b`` directly instead of a per-instance
   anonymous placeholder.
5. **(Removed by issue #221.) `GND_LOGIC` and `GND_DRV` are two genuinely
   separate nets, and the reference states them as such** -- on every
   ordinary terminal since issue #221, and on the NMOS body terminal too
   since issue #2446 (transform 3). An earlier revision of this transform
   folded both names together everywhere a device used either one, reasoning
   that real substrate-tie geometry for both domains made `connect_global`
   merge them transitively on ordinary source/drain terminals too, not just
   on body -- confirmed at the time against an extraction on `klt` 0.2.0.
   Re-running that same GDS (``git show ec34094:layout/gate_driver_core.gds``)
   on `klt` 0.3.0 did not reproduce the merge (klayout-tools issue #1149):
   `GND_DRV` extracted as its own net on every ordinary terminal. Removing
   this transform is not just chasing the
   tool's current behavior, though -- it also matches this block's own
   ratified architecture better than the old assumption did:
   `spec/decision-records/0001` (Decision 1) states the two grounds are "one
   electrical reference node, split into two pins **only at the pad
   ring**." This layout is the bare core block, with no pad ring drawn --
   so at *this* level, `GND_LOGIC` and `GND_DRV` are correctly two distinct,
   unconnected nets, and a body-tie side effect that happened to merge them
   anyway (on the old deck build) was standing in for a tie this block does
   not itself draw, not confirming one that exists. `VDD_LOGIC`/`VDD_DRV`
   were never subject to this transform (each PMOS well island is its own
   geometrically independent net, transform 4) and are unaffected either
   way.
6. **MiM capacitors carry an extracted capacitance, not a schematic one
   (issue #166).** The schematic states the ``XCCOMP*`` stack as geometry
   (``c_width``/``c_length``), because that is what a layout can draw and
   what ``spec/decision-records/0014`` ratified; the layout side of the
   compare carries whatever `klt extract` *measures*, and
   ``kdb.NetlistComparer`` compares a matched device pair's parameters
   directly. So the reference restates the same geometry through the
   extraction deck's own published two-term MiM model
   (:data:`MIM_AREA_CAP_F_UM2` / :data:`MIM_PERIM_CAP_F_UM`, below), which is
   a *derivation* from the netlist's own numbers -- not a value copied back
   out of an extraction, which would make the compare circular.
7. **Bare-``R`` resistors -> one 3-terminal ``ppolyf_u`` card per drawn
   series unit, at the unit's ohms value (issue #221).** The generator folds
   each of ``uvlo.spice``'s ``Rref``/``R1``/``R2``/``Rfb`` into a chain of
   equal units (:func:`~gen_gate_driver_core.resistor_array_params`), and
   `klt lvs` compares devices one-for-one, so the reference writes
   ``R<name>_<i> <a> <b> <w> ppolyf_u R=<value>`` for every unit, not one
   device at the schematic's value. A chain sums to that value, which
   ``lvs/test_make_reference.py`` pins. Interior nodes, the ``w`` terminal
   and the evidence: the ``Transform 7`` comment in :func:`build_reference`.

Usage::

    python3 layout/lvs/make_reference.py -o layout/lvs/gate_driver_core.ref.spice
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "layout"))

import gen_gate_driver_core as generator  # noqa: E402

#: The gf180mcu extraction deck's internal name for its single synthesized
#: global substrate identity (no drawn p-sub tap layer to key on -- see
#: transform 3 above). Not used as a body net by this script any more: once
#: real tie geometry wires that identity to real labeled metal (both
#: grounds), `klt extract` names it after that metal instead, and this
#: literal string does not appear anywhere in a real extraction of this
#: layout. Kept only so a reader tracing an older evidence record (or the
#: docstring above) back to this module finds the name defined somewhere.
SUBSTRATE_NET = "vsubs"

#: The net every ``ppolyf_u`` unit's third (bulk) terminal is written on
#: (transform 7). The schematic's ``R`` elements have two terminals, so there
#: is no schematic net to take it from. `klt extract` puts a resistor's bulk
#: on the deck's global substrate net, which this layout's native-substrate
#: taps name ``GND_LOGIC``: all 542 units read it in an extraction on `klt`
#: 0.10.19. klayout-tools #8337 moved the NMOS bodies inside the DNWELL off
#: that net and left the resistor bulk on it, so this is not an NMOS body
#: net (transform 3).
RESISTOR_BULK_NET = "GND_LOGIC"

TOP = "gate_driver_core"

#: The two coefficients of gf180mcu's 2.0 fF/um^2 MiM model, as `klt`'s own
#: gf180mcu extraction deck publishes them
#: (``decks/gf180mcu.py``'s ``EXTRACTION_DECK.capacitors`` ->
#: ``cap_mim_2f0_m4m5_noshield``: ``area_cap_f_um2=1.99e-15``,
#: ``perim_cap_f_um=2.383e-16``), which that deck in turn transcribes from the
#: PDK's own ``libs.tech/ngspice/sm141064.ngspice`` ``.subckt cap_mim_2f0fF``
#: (``c_cox = 1.99e-3 F/m^2``, ``c_capsw = 2.383e-10 F/m``).
#:
#: Hard-coded rather than imported, deliberately: this script runs in CI
#: (``lvs/test_make_reference.py``) on a runner with neither `klt` nor the PDK
#: installed, and the whole point of the reference netlist is to be derivable
#: from the *schematic* without the layout toolchain. A drift between these
#: numbers and the deck's own would surface immediately as a
#: ``device.property`` LVS mismatch on all four capacitors, not silently.
MIM_AREA_CAP_F_UM2 = 1.99e-15
MIM_PERIM_CAP_F_UM = 2.383e-16


def mim_capacitance_f(width_um: float, length_um: float) -> float:
    """The two-term MiM capacitance of a ``width_um`` x ``length_um`` plate.

    ``C = area_cap * A + perim_cap * P`` -- the same expression `klt extract`
    evaluates over the *drawn* plate overlap (KLayout's own
    ``DeviceExtractorCapacitor`` contributes the area term; the deck's
    ``perim_cap_f_um`` post-correction adds the fringe term). Here it is
    evaluated over the plate the *netlist* asks for, so the two agree only if
    the layout actually drew the geometry the schematic specified -- which is
    exactly the thing LVS is supposed to be checking.
    """
    return (
        MIM_AREA_CAP_F_UM2 * width_um * length_um
        + MIM_PERIM_CAP_F_UM * 2.0 * (width_um + length_um)
    )


def build_reference() -> tuple[str, dict]:
    _top_ports, devices, passives, resistors = generator.parse_netlist_full(
        generator.NETLIST_PATH
    )

    lines: list[str] = []
    counts = {"nfet": 0, "pfet": 0, "cap": 0, "res": 0}
    # MOS terminal nets only: these become the pins (see "Pins" below).
    named_nets: set[str] = set()

    for device in devices:
        # All four terminals keep their own schematic name, the body
        # included (transforms 3 and 4): `GND_DRV` and `GND_LOGIC` are two
        # separate nets on every one of them (transform 5, removed).
        d, g, s, body = device.d, device.g, device.s, device.b
        named_nets.update((d, g, s, body))
        counts[device.flavor] += device.fingers
        for finger in range(device.fingers):
            lines.append(
                f"M{device.name}_{finger} {d} {g} {s} {body} "
                f"{device.flavor} L={device.l_um:g}U W={device.w_um:g}U"
            )

    # The full net inventory also takes the passive nets added below.
    used_nets = set(named_nets)

    # Transform 6: the MiM stack. Written in the plain-element form
    # `NetlistSpiceReader` turns into a device class named after the model
    # (`C<name> <a> <b> <model> C=<value>` -- the *only* C-card spelling that
    # names a class rather than falling back to the generic `CAP`, or reading
    # the model token as a third, bulk terminal). The class name is what pairs
    # this side with `klt extract`'s own `cap_mim_2f0_m4m5_noshield` devices;
    # KLayout matches device-class names case-insensitively, so the reader's
    # up-casing is harmless. Neither terminal is ever `GND_DRV`/`GND_LOGIC`
    # (the chain lives entirely on the level shifter's own internal/IN_DRV
    # nets), so no canonicalization applies here.
    for passive in passives:
        plus, minus = passive.plus, passive.minus
        used_nets.update((plus, minus))
        counts["cap"] += 1
        lines.append(
            f"C{passive.name} {plus} {minus} {passive.model} "
            f"C={mim_capacitance_f(passive.w_um, passive.l_um):.6g}"
        )

    # Transform 7: the uvlo bias resistor network (issue #221). A netlist `R`
    # element is *folded* by the generator into `num` series unit resistors
    # (`resistor_array_params`, `Interconnect.resistors`) -- so, exactly like
    # transform 6's MiM series chain, the reference must state each drawn
    # unit device and its real interior series node, not one lumped device at
    # the netlist's ohms value: `klt lvs` compares devices one-for-one, and a
    # single-device reference against `num` drawn units is a device-count
    # mismatch even though the two are electrically equivalent (confirmed
    # against a real `klt lvs` run -- a lumped reference reported 0/1777
    # devices matched). Every unit is written
    # `R<name>_<i> <a> <b> <w> ppolyf_u R=<value>` -- confirmed against a real
    # `klt lvs` run that this is the spelling `NetlistSpiceReader` reads as a
    # 3-terminal device of class `ppolyf_u` with an `R=` parameter, pairing
    # with `klt extract`'s own `ppolyf_u` devices. `plus`/`minus` are ordinary
    # two-terminal connections (one of R2's two is literally `GND_DRV`) and
    # keep their own schematic name unchanged, exactly like a MOS terminal;
    # only the third terminal has no schematic net and is written as
    # `RESISTOR_BULK_NET`. The `num - 1` interior nodes are synthesized here
    # (the schematic states one ideal resistor, no internal nodes) but stay
    # unpromoted (never added to `named_nets`/pins, same as the MiM stack's
    # interior nodes) -- `klt extract` leaves the layout's own matching
    # jumpers unlabeled too, so both sides resolve them structurally rather
    # than by name.
    for resistor in resistors:
        plus, minus = resistor.plus, resistor.minus
        num, _rows, length_um = generator.resistor_array_params(resistor.value_ohm)
        unit_ohm = generator.resistor_ohms(1, length_um)
        nodes = [plus] + [f"{resistor.name}_n{i}" for i in range(1, num)] + [minus]
        used_nets.update(nodes)
        used_nets.add(RESISTOR_BULK_NET)
        counts["res"] += num
        for i in range(num):
            lines.append(
                f"R{resistor.name}_{i} {nodes[i]} {nodes[i + 1]} "
                f"{RESISTOR_BULK_NET} ppolyf_u R={unit_ohm:.9g}"
            )

    # Pins: every net named directly on a device terminal (`klt extract`
    # promotes every such labeled net to a top-level pin when the layout is
    # flat with no sub-cell instances left to demote them). `GND_LOGIC` and
    # `GND_DRV` are now both real, separate pins (transform 5 removed) --
    # confirmed against a real extraction of the issue #221-extended GDS: 18
    # named nets, no merge. No separate synthesized `vsubs` pin: both PMOS
    # body (transform 4) and NMOS body (transform 3) are a named net this set
    # already carries, and the resistors' bulk is `GND_LOGIC` -- `vsubs` does
    # not appear anywhere in a real extraction of this layout.
    #
    # The MiM stack's own interior nodes (``x1_nccomp1``..``3``) are
    # deliberately *not* pins and deliberately not labeled in the layout
    # either: each is one floating plate-to-plate metal polygon with two
    # capacitor terminals on it and nothing else (issue #166 /
    # ``gen_gate_driver_core.Interconnect.mim_caps``), so `klt extract` leaves
    # them as internal, unnamed nets. They still have to *match*, which is the
    # point -- the comparer has to find the four-deep series chain
    # topologically, anchored at the two named ends.
    pins = sorted(named_nets)

    header = [
        "* LVS reference netlist for gate_driver_core -- GENERATED, do not edit.",
        "*",
        "* Produced by layout/lvs/make_reference.py from",
        "* design/netlist/gate_driver_core.spice via",
        "* layout/gen_gate_driver_core.py's own parse_netlist_full(), applying the",
        "* seven mechanical transforms documented in that script's module docstring.",
        "*",
        f"* MOS devices: {counts['nfet']} nfet + {counts['pfet']} pfet "
        f"({len(devices)} schematic instances, expanded to drawn finger count)",
        f"* MiM caps  : {counts['cap']} ({len(passives)} schematic instances, "
        "1:1 -- one drawn plate pair each)",
        f"* Resistors : {counts['res']} ppolyf_u ({len(resistors)} schematic "
        "instances, 1:1 -- one folded res_array block each)",
        "",
        f".SUBCKT {TOP} " + " ".join(pins),
    ]
    body = sorted(lines)
    return "\n".join(header + body + [f".ENDS {TOP}", ""]), {
        "counts": counts,
        "pins": pins,
        "nets": sorted(used_nets),
        "devices": len(devices),
        "passives": len(passives),
        "resistors": len(resistors),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "-o",
        "--output",
        default=str(REPO_ROOT / "layout" / "lvs" / "gate_driver_core.ref.spice"),
        help="output SPICE path",
    )
    args = parser.parse_args()

    text, info = build_reference()
    os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
    Path(args.output).write_text(text)
    print(f"wrote {args.output}")
    print(f"  devices : {info['devices']} schematic instances -> {info['counts']} fingers")
    print(f"  passives: {info['passives']} MiM cap(s)")
    print(f"  resistors: {info['resistors']} ppolyf_u")
    print(f"  pins    : {' '.join(info['pins'])}")
    print(f"  nets    : {len(info['nets'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
