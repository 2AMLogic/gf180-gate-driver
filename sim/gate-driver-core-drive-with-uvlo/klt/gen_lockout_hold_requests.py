#!/usr/bin/env python3
"""Generate the drive-rail current measurement for an asserted UVLO clamp.

Run with an output directory, e.g. sim/.work/lockout-hold. The circuit body
and both requests are written there; the DUT and the PDK switch include are
referenced in place, so klt stages and hashes their bytes.

The body is the schematic deck ``body.spice`` with its IN stimulus swapped:
the 300 ns pulse becomes a 5 us hold, and a DC source ``vhold`` (0 V unless
a step alters it) is added to the pulse so an operating point can be taken
with IN high. Rails, ground tie, 1 nF load and DUT are the deck's own.

Each corner runs three solves from a freshly parsed circuit: the operating
point with IN low, the operating point with IN high, and the hold transient.
The transient averages the drive-source current, its power, the load
current, OUT and the clamp gate over successive windows while IN is high and
again after it returns low. The two derived rows subtract each operating
point from the last window of its IN state: the windows sit in an ordered
high group and an ordered low group, and each derived row reads its operand
off the last entry of its group, so a window appended to a group carries the
comparison with it.

A step-scoped ``meas`` result is stored by ngspice to seven significant
digits, so the window averages and the two derived rows resolve no finer.
"""

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))  # sim/, for the harness package
from harness.klt_drive import paired_supply_v  # noqa: E402
from harness.klt_lockout_hold import hold_body, lockout_hold_request  # noqa: E402
from harness.klt_request import process_entries, write_request  # noqa: E402
from harness.schematic_deck import (  # noqa: E402
    DUT_INCLUDE,
    SWITCH_INCLUDE,
    relative_include,
    source_includes,
)

BODY = "body-lockout-hold.spice"
UNIT_TIMEOUT_S = 900

# Two locked cases and the released control, with rails in (logic V, drive V) pairs.
CASES = (
    ("ss-cold-low", "ss", -40.0, ((2.97, 4.5),)),
    ("tt-room", "tt", 27.0, ((3.3, 2.0), (3.3, 5.0))),
)


def request(process, temperature, rail_pairs):
    req = lockout_hold_request(
        BODY,
        {
            "process": process_entries([process]),
            "temperature_c": [temperature],
            "supply_v": paired_supply_v(rail_pairs),
        },
    )
    # A corner takes about two minutes; the shared 3000 s allowance would put
    # the two-corner job past the fleet's whole-job ceiling.
    req["options"]["timeout_s"] = UNIT_TIMEOUT_S
    return req


def generate(out):
    drive_lines = (HERE / "body.spice").read_text().split("\n")
    switch_at, dut_at = source_includes(drive_lines)
    drive_lines[switch_at] = relative_include(HERE / SWITCH_INCLUDE, out)
    drive_lines[dut_at] = relative_include(HERE / DUT_INCLUDE, out)
    body = hold_body(drive_lines)
    out.mkdir(parents=True, exist_ok=True)
    (out / BODY).write_text(body)
    for stem, *corner in CASES:
        write_request(out / f"request-{stem}.json", request(*corner))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("outdir", type=Path)
    try:
        generate(parser.parse_args().outdir.resolve())
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{parser.prog}: {exc}\n")
