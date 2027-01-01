"""The schematic drive deck's source includes and nominal IN pulse.

The item-7 generators render a circuit body from the schematic drive deck,
``gate-driver-core-drive-with-uvlo/klt/body.spice`` -- the item-5 bench's
`klt sim` body -- and each swaps the deck's two includes for cards of its
own:

* ``klt/pex/gen_pex_requests.py`` renders the `klt pex` body (issue #1057):
  the PDK switch include becomes the switch deck's active cards inlined
  under a note, and the schematic DUT include gives way to the DUT wrapper
  `klt pex` re-points;
* ``klt/gen_attribution_requests.py`` renders the four attribution
  controls: the switch include becomes a ``.global`` declaring the logic
  ground beside the switch deck's path, and the DUT include each leg's own
  DUT.

Until issue #1078 only the first found the two by their cards. It read the
deck for its active lines and required exactly one ``.include`` naming each
source; the attribution generator counted and replaced the two literal
strings, so one edit to the deck split the two outcomes. A comment
repeating the switch include failed attribution after it had written its
derived DUT while the PEX body rendered; the DUT include commented out let
attribution write four controls with no active DUT include while the PEX
generator refused; and a switch directive spelled ``.inc`` rendered the PEX
body and failed attribution. Both now locate the two cards here, by the one
lookup, and put their own cards at the lines it returns.

The rail-history generator uses the same lookup for the schematic deck
and locates the PEX deck's single DUT include with ``include_indices``.
Both rail history and lockout hold use ``in_pulse`` to match the source
card and render their replacement.

The card model is the one the PEX generator has read since #1069: a line is
a comment when its first character is ``*``, and an include card is one
whose first word is ``.include`` or ``.inc``, in any case, followed by one
operand. What stays with each caller is what it puts in place of a card and
its own verdict on the result: the PEX generator's final check that the
body it rendered carries exactly the one ``.include`` `klt pex` re-points,
and the attribution generator's logic-ground declaration and per-leg DUT
paths.

``relative_include`` spells the card for a generator that points one at a
file from the directory its deck is written into; the target and that
directory are the caller's. ``relocated_source_lines`` is for the lockout-hold
and rail-history generators, which keep both of the schematic deck's targets
and only respell them for another directory.

The attribution generator and the UVLO override study also open the
schematic DUT fragment itself: the first includes it in one control and
derives another control's DUT from its text, the second includes it in one
arm and renders the other arm's variant from it. Each validates the deck's
DUT include here and then needs that same file, so both take it from
``DUT_REPO_PATH``, the string ``DUT_INCLUDE`` is spelled from (issue #2303).
A path kept in either generator would go on naming the old file, still on
disk, after the deck and the expected card had moved to another.

The UVLO closure test and the IN pull-down study read neither the deck nor
the fragment: each renders its decks from a template of its own, into a
``klt/`` directory at the schematic deck's depth. Their include card is
``DUT_INCLUDE`` and the path their headers name is ``DUT_REPO_PATH``
(issue #2325); typed into the two templates, it left all eleven decks
including and describing the old file once this one string had moved.

Constants, parsers and card renderers only, importing nothing beyond the
standard library: the generators run on the PDK-free CI runner, so this
module must not pull in ``pdk.py``, ``klt``, ngspice or a located PDK.
"""

import os

#: The PDK switch deck the schematic deck includes, as its card names it:
#: relative to the deck's own directory, where the file sits beside it.
SWITCH_INCLUDE = "design.ngspice"
#: The schematic DUT fragment, relative to the repository root: the one
#: spelling of the file (issue #2303). The deck's card below is derived from
#: it, and so is the path of a generator that opens the fragment itself, so
#: the file such a generator reads is the one ``source_includes`` found the
#: deck to name.
DUT_REPO_PATH = "design/netlist/gate_driver_core.spice"
#: The fragment as the deck's card names it: from the deck's own directory,
#: three levels below the repository root.
DUT_INCLUDE = f"../../../{DUT_REPO_PATH}"

# Nominal IN timing shared by the schematic and PEX drive decks.
IN_DELAY_NS = 20
IN_EDGE_NS = 1
IN_HIGH_NS = 300
IN_PERIOD_NS = 700


def in_pulse(*, delay_ns=IN_DELAY_NS, high_ns=IN_HIGH_NS, period_ns=IN_PERIOD_NS):
    """Render the drive deck's unit pulse with its nominal rise and fall times."""
    return f"vpls pls 0 pulse(0 1 {delay_ns}n {IN_EDGE_NS}n {IN_EDGE_NS}n {high_ns}n {period_ns}n)"


def replace_card(lines, card, replacement, *, name=None):
    """Replace the single line matching the stimulus card exactly."""
    found = lines.count(card)
    if found != 1:
        if name is not None:
            raise ValueError(
                f"Cannot identify the {name} in body.spice: expected the card "
                f"{card!r} exactly once, found {found}"
            )
        raise ValueError(f"Cannot identify the card {card!r} in the deck: found {found}")
    lines[lines.index(card)] = replacement


def cards(deck):
    """The active cards of a deck, in order: its lines that are neither
    blank nor comments."""
    return [
        line
        for line in deck.splitlines()
        if line.strip() and not line.lstrip().startswith("*")
    ]


def include_target(line):
    """Return the include operand, or None for other SPICE cards."""
    fields = line.strip().split(maxsplit=1)
    if fields and fields[0].lower() in (".include", ".inc"):
        return fields[1] if len(fields) == 2 else ""
    return None


def relative_include(path, directory):
    """The quoted include card for ``path``, relative to ``directory``."""
    return f'.include "{os.path.relpath(path, directory)}"'


def include_indices(lines, deck, *includes):
    """Locate one active card per (description, path) pair, in the given order."""
    targets = [include_target(line) for line in lines]
    found_at = []
    for what, path in includes:
        target = f'"{path}"'
        found = targets.count(target)
        if found != 1:
            raise ValueError(
                f"Cannot identify the {what} in the {deck}: expected "
                f"one active .include {target}, found {found}"
            )
        found_at.append(targets.index(target))
    return tuple(found_at)


def source_includes(lines):
    """Return the indices of the schematic deck's unique switch and DUT includes."""
    return include_indices(
        lines,
        "schematic deck gate-driver-core-drive-with-uvlo/klt/body.spice",
        ("switch include", SWITCH_INCLUDE),
        ("schematic DUT include", DUT_INCLUDE),
    )


def relocated_source_lines(deck_path, directory):
    """The schematic deck's lines, its two includes respelled for ``directory``.

    Both targets are resolved from the parent of ``deck_path``, the deck read.
    """
    lines = deck_path.read_text().split("\n")
    switch_at, dut_at = source_includes(lines)
    lines[switch_at] = relative_include(deck_path.parent / SWITCH_INCLUDE, directory)
    lines[dut_at] = relative_include(deck_path.parent / DUT_INCLUDE, directory)
    return lines
