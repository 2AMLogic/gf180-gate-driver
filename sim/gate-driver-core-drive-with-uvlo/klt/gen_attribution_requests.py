#!/usr/bin/env python3
"""Generate the four ss / 27 C stretch-current controls for T1 item 7.

Run with an output directory, e.g. sim/.work/drive-attribution. Requests and
their circuit bodies live together there. The three committed DUTs and the PDK
switch include are referenced in place, so klt stages and hashes their bytes.

Each control is the schematic bench's request at its one corner:
``harness.klt_drive.schematic_request`` builds it from that bench's own
manifest and ``pex_measurements`` (both imported directly since issue #778)
drops the probe the flat DUTs cannot resolve, so the transient command and
measurement rows are the PEX requests' and only the DUT differs between legs.

Each control's body is the schematic deck ``body.spice`` with its two
includes swapped: the PDK switch include gives way to a ``.global`` declaring
the logic ground beside the switch deck's path, and the schematic DUT
include to the leg's own DUT. Both includes are located by their active cards
through ``harness.schematic_deck`` (issue #1078) -- the one lookup
``pex/gen_pex_requests.py`` renders the `klt pex` body through -- so the two
generators read one edit to the deck alike: a comment repeating a card is no
card, and ``.inc`` or ``.InC`` is the card ``.include`` is.

Nothing is written until everything is derived: the deck's two anchors, the
derived poly DUT and the request the schematic manifest builds. A source
that refuses -- a card missing or not unique (issue #1078), a schematic
whose UVLO resistors are not the four it replaces, a malformed ``tran``
command or a lockout probe without exactly one FIND command (issue #1092)
-- stops the run with no output, not with the derived DUT alone on disk.
"""

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE.parents[1]))  # sim/, for the harness package
sys.path.insert(0, str(ROOT / "layout"))
from harness.klt_drive import (  # noqa: E402
    manifest,
    paired_supply_v,
    pex_measurements,
    schematic_request,
)
from harness.klt_request import write_request  # noqa: E402
from harness.schematic_deck import (  # noqa: E402
    DUT_REPO_PATH,
    SWITCH_INCLUDE,
    relative_include,
    source_includes,
)
import gen_gate_driver_core as layout  # noqa: E402

# The file the deck's DUT include is validated to name (issue #2303):
# control a includes it and control d's poly DUT is derived from it.
SCHEMATIC = ROOT / DUT_REPO_PATH


def poly_schematic():
    """Replace the four ideal UVLO cards, preserving the surrounding hierarchy."""
    expected = {"Rref", "R1", "R2", "Rfb"}
    replaced = set()
    lines = []
    in_uvlo = False
    for line in SCHEMATIC.read_text().splitlines(keepends=True):
        fields = line.split()
        if fields[:1] == [".subckt"]:
            in_uvlo = fields[1].lower() == "uvlo"
        elif fields[:1] == [".ends"]:
            in_uvlo = False
        if not (in_uvlo and fields and fields[0] in expected):
            lines.append(line)
            continue

        name, first, last, value, multiplicity = fields
        if name in replaced or multiplicity.lower() != "m=1":
            raise ValueError(f"Expected one unmultiplied {name} in UVLO: {line}")
        replaced.add(name)
        count, _, length = layout.resistor_array_params(layout._spice_number(value))
        nodes = [first] + [f"{name}_n{i}" for i in range(1, count)] + [last]
        for index, (a, b) in enumerate(zip(nodes, nodes[1:])):
            lines.append(
                f"X{name}_{index} {a} {b} GND_LOGIC ppolyf_u "
                f"r_length={length:g}u r_width={layout.RES_WIDTH_UM:g}u\n"
            )
    if replaced != expected:
        raise ValueError(f"Missing UVLO resistor cards: {sorted(expected - replaced)}")
    return "".join(lines)


def generate(out):
    lines = (HERE / "body.spice").read_text().split("\n")
    switch_at, dut_at = source_includes(lines)
    poly = poly_schematic()
    extracts = ROOT / "layout/lvs"
    derived = out / "gate_driver_core-poly.spice"
    duts = {
        "a": SCHEMATIC,
        "b": extracts / "gate_driver_core.extracted.spice",
        "c": extracts / "gate_driver_core.extracted-rc.spice",
        "d": derived,
    }
    req = schematic_request(
        manifest(HERE), ["ss"], [27.0], paired_supply_v([(3.3, 6.0)]), "stretch"
    )
    req["measurements"] = pex_measurements(req["measurements"])

    # The extracted resistor substrate is the top-level logic return. UVLO
    # has no GND_LOGIC port. Make it visible inside UVLO on all four benches.
    switch = relative_include(HERE / SWITCH_INCLUDE, out)
    lines[switch_at] = f".global GND_LOGIC\n{switch}"

    out.mkdir(parents=True, exist_ok=True)
    derived.write_text(poly)
    for leg, dut in duts.items():
        req["netlist"] = f"body-{leg}.spice"
        lines[dut_at] = relative_include(dut, out)
        (out / req["netlist"]).write_text("\n".join(lines))
        write_request(out / f"request-{leg}.json", req)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("outdir", type=Path)
    generate(parser.parse_args().outdir.resolve())
