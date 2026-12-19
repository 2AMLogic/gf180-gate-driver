"""The schematic drive deck's two source includes, located by their active
cards (issue #1078).

Two generators render a circuit body from the schematic drive deck,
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

The card model is the one the PEX generator has read since #1069: a line is
a comment when its first character is ``*``, and an include card is one
whose first word is ``.include`` or ``.inc``, in any case, followed by one
operand. What stays with each caller is what it puts in place of a card and
its own verdict on the result: the PEX generator's final check that the
body it rendered carries exactly the one ``.include`` `klt pex` re-points,
and the attribution generator's logic-ground declaration and per-leg DUT
paths.

Constants and parsers only, importing nothing at all -- the same boundary
``uvlo_levels.py``, ``uvlo_limits.py`` and ``klt_request.py`` keep: both
generators run on the PDK-free CI runner, so this module must not pull in
``pdk.py``, ``klt``, ngspice or a located PDK.
"""

#: The PDK switch deck the schematic deck includes, as its card names it:
#: relative to the deck's own directory, where the file sits beside it.
SWITCH_INCLUDE = "design.ngspice"
#: The schematic DUT fragment the deck includes, as its card names it.
DUT_INCLUDE = "../../../design/netlist/gate_driver_core.spice"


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


def source_includes(deck):
    """The lines of the deck's switch and DUT includes: ``(switch, dut)``.

    ``deck`` is ``klt/body.spice`` read whole. Each value is the index, into
    ``deck.split("\\n")``, of the one active card including
    :data:`SWITCH_INCLUDE` and :data:`DUT_INCLUDE` respectively -- the
    lines a caller re-joins with ``"\\n".join`` once it has put its own
    cards there. A card that is missing, or not unique, raises
    ``ValueError`` naming it: the deck moved, and a body rendered from it
    by a guess would not be the deck it claims to restate.
    """
    targets = [include_target(line) for line in deck.split("\n")]
    found_at = []
    for what, path in (
        ("switch include", SWITCH_INCLUDE),
        ("schematic DUT include", DUT_INCLUDE),
    ):
        target = f'"{path}"'
        found = targets.count(target)
        if found != 1:
            raise ValueError(
                f"Cannot identify the {what} in the schematic deck "
                f"gate-driver-core-drive-with-uvlo/klt/body.spice: expected "
                f"one active .include {target}, found {found}"
            )
        found_at.append(targets.index(target))
    return tuple(found_at)
