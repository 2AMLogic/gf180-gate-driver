#!/usr/bin/env python3
"""Emit the `klt pex` testbench requests for T1 item 7 (issue #369). Deterministic.

    python3 sim/gate-driver-core-drive-with-uvlo/klt/pex/gen_pex_requests.py

Builds both requests with the schematic bench's request builder and selects
probes for the flat extracted DUT. The builder is ``harness.klt_drive``'s
``schematic_request`` (issue #778), imported directly and handed this bench's
own manifest: it is the builder ``../gen_requests.py`` builds the item-5
shards with, so the corner construction, transient command and measurement
set are the schematic bench's. It uses the un-sharded 45 + 15 corner matrices at
the plain `spec/gate-driver.md` Sec.3 bounds -- NOT the seven DR-0016 / DR-0020
shards that `gen_requests.main()` emits for item 5. Those shards relax two bounds at
three corners; the Sec.3 bounds used here are the stricter of the two, so nothing is
relaxed. Whether item 7 should adopt the shards is an open spec/verification
question, not something this generator decides. The sweep axes are the harness's
own grid (sim/harness/klt_drive.py, issue #731), not restated here.

`netlist` is re-pointed at ./body.spice, whose single `.include` is dut.spice, the
schematic DUT wrapped as `.subckt gate_driver_core` and instantiated as `xdut` --
the swap point `klt pex` re-points at the extracted netlist.

`body.spice` is written here too, rendered from the item-5 schematic body
(../body.spice) and the PDK switch include it names (issue #1057). Until then
it was a second hand-kept copy of the same stimulus -- the transient
tolerance, the rail sources, the input pulse, the reference load and the
monitors -- so an edit to the schematic deck moved item 5 and left the item-7
comparison on the old one. The schematic body is carried through whole; four
passages are swapped, each of which must be found exactly once: the title,
the sentence on how the DUT is included, the switch include -- which becomes
the switch deck's active cards inlined under a note -- and the schematic DUT
include, which gives way to `.include "dut.spice"` and the `xdut` instance.
Generation refuses a rendered body that would carry any `.include` but that
one, whichever source brought it. The committed body is the bytes the cited
report's `netlist_sha256` attests, so the note's "7 .param cards" stays as
written although the committed design.ngspice carries six: a reworded body
is a new input of evidence that must be re-run and re-cited, not a
regeneration.
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))  # sim/, for the harness package
from harness import klt_drive  # noqa: E402
from harness.klt_request import write_request  # noqa: E402

#: The schematic bench's ``klt/``: its circuit body and PDK switch include
#: are the two sources the PEX body is rendered from.
SCHEMATIC = HERE.parent
BODY = "body.spice"
SWITCHES = "design.ngspice"

#: What the PEX body replaces in the schematic body, and what it puts there.
TITLE = "circuit BODY (T1 item 5, issue #367)."
PEX_TITLE = "circuit BODY (T1 item 7, issue #369; derived from ../body.spice)."
DUT_SENTENCE = (
    "pulled in by .include so its\n"
    "* sha256 lands in the report's environment.netlist_closure."
)
PEX_DUT_SENTENCE = (
    "wrapped as .subckt\n"
    "* gate_driver_core by dut.spice (the one .include below) so `klt pex` can swap it."
)
SCHEMATIC_DUT = "../../../design/netlist/gate_driver_core.spice"
SWITCH_NOTE = (
    "* PDK global switches (gf180mcuD design.ngspice, 7 .param cards) inlined: klt pex\n"
    "* needs EXACTLY ONE .include in the body (the DUT swap point), and these are needed\n"
    "* by the corner .lib sections on both the schematic and the extracted leg."
)
DUT_WRAPPER = '.include "dut.spice"'
XDUT = "xdut GND_DRV GND_LOGIC IN OUT VDD_DRV VDD_LOGIC gate_driver_core"


def _cards(deck):
    """The active cards of a deck, in order: its lines that are neither
    blank nor comments."""
    return [
        line
        for line in deck.splitlines()
        if line.strip() and not line.lstrip().startswith("*")
    ]


def _include_target(line):
    """Return the include operand, or None for other SPICE cards."""
    fields = line.strip().split(maxsplit=1)
    if fields and fields[0].lower() in (".include", ".inc"):
        return fields[1] if len(fields) == 2 else ""
    return None


def pex_body():
    """The `klt pex` circuit body: the schematic body under its four swaps.

    Each anchor must be found exactly once -- the PEX body is derived from
    the schematic body's text, so an anchor that is missing or ambiguous
    means the schematic deck moved and this derivation must be looked at,
    not guessed.
    """
    template = (SCHEMATIC / BODY).read_text()
    switches = _cards((SCHEMATIC / SWITCHES).read_text())
    for what, anchor, replacement in (
        ("title", TITLE, PEX_TITLE),
        ("DUT sentence", DUT_SENTENCE, PEX_DUT_SENTENCE),
    ):
        found = template.count(anchor)
        if found != 1:
            raise ValueError(
                f"Cannot identify the {what} in ../{BODY}: expected {anchor!r} "
                f"exactly once, found {found}"
            )
        template = template.replace(anchor, replacement)
    lines = template.split("\n")
    targets = [_include_target(line) for line in lines]
    for what, path, replacement in (
        ("switch include", SWITCHES, "\n".join((SWITCH_NOTE, *switches))),
        ("schematic DUT include", SCHEMATIC_DUT, f"{DUT_WRAPPER}\n{XDUT}"),
    ):
        target = f'"{path}"'
        found = targets.count(target)
        if found != 1:
            raise ValueError(
                f"Cannot identify the {what} in ../{BODY}: expected one active "
                f".include {target}, found {found}"
            )
        lines[targets.index(target)] = replacement
    template = "\n".join(lines)
    includes = [
        line for line in template.splitlines() if _include_target(line) is not None
    ]
    if includes != [DUT_WRAPPER]:
        raise ValueError(
            "The PEX body must carry exactly one .include, the DUT wrapper "
            f"{DUT_WRAPPER!r}, for `klt pex` to swap; it would carry {includes!r}"
        )
    return template


def main():
    # The schematic bench's manifest grades and times these requests too: its
    # klt/ directory is the PEX generator's parent.
    tb = klt_drive.manifest(HERE.parent)
    # Rendered before anything is written: a source it cannot derive from
    # refuses the run while no request has been written yet.
    body = pex_body()
    # The un-sharded 45 + 15 corner matrices at the plain spec/gate-driver.md Sec.3
    # bounds -- equal source and sink minimums, no corner-scoped exception. See the
    # module docstring for why the DR-0016 / DR-0020 shards are deliberately not used.
    for tier, supply, hosts in (
        ("nominal", klt_drive.nominal_supply_v(), 15),
        ("stretch", klt_drive.stretch_supply_v(), 5),
    ):
        req = klt_drive.schematic_request(
            tb,
            klt_drive.PROCESSES,
            klt_drive.TEMPS_C,
            supply["vsup_logic"],
            supply["vsup_drv"],
            tier,
        )
        req["netlist"] = BODY
        req["measurements"] = klt_drive.pex_measurements(req["measurements"])
        # klt pex has no --hosts flag; shard via the request so each job fits the
        # fleet's whole-job ceiling and survives a Spot reclaim.
        req.setdefault("remote", {})["hosts"] = hosts
        write_request(HERE / f"request-{tier}.json", req)
    (HERE / BODY).write_text(body)


if __name__ == "__main__":
    main()
