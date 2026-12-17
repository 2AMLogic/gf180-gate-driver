#!/usr/bin/env python3
"""Emit the `klt sim` requests for gate-driver-core-drive-postlayout (issue #560). Deterministic.

    python3 sim/gate-driver-core-drive-postlayout/klt/gen_requests.py

Writes four requests -- nominal and 6 V stretch, each against both extracted
DUTs (body.spice -> layout/lvs/gate_driver_core.extracted.spice, body-rc.spice
-> layout/lvs/gate_driver_core.extracted-rc.spice):

  * request-nominal.json / request-nominal-rc.json: the 45-point +/-10 %
    tied-rail matrix (5 processes x 3 temperatures x 3 rail points), nominal
    bounds.
  * request-stretch.json / request-stretch-rc.json: the 15-point 6 V stretch
    rail (5 x 3 x 1), stretch bounds. `measurements[].limits` is min/max only
    and applies to every corner of a request, so the 6 V rows -- the only
    points the stretch tier applies to (sim/README.md "Two-tier checks") --
    get their own request; the union of the two requests is exactly the
    harness grid's 45 + 15 points, each once.

Every bound is read from ../testbench/tb.json's `checks` at generate time,
never re-typed (issue #686): each measurement's min and max are selected by
its own name, a check's `stretch` override replaces only the sides it names
(an omitted side inherits the nominal bound), and a check without an override
keeps its nominal bound in the stretch request too (20 checks; four with a
`stretch` override: tpdlh_s, tpdhl_s, ipeak_source_a, ipeak_sink_a). A check
no measurement carries fails the run rather than leaving the request one
bound short of its manifest. No corner-scoped decision record is imported:
unlike the schematic item-5 shards (../../gate-driver-core-drive-with-uvlo/klt/),
DR-0016 / DR-0020 live in that facet's record narrative, not in this facet's
tb.json -- so the stretch sink bound is 1 A even at ss/sf 125 C and the
nominal source bound is 0.5 A even at ss / -40 C / low line, the same
un-sharded policy as the PEX requests
(../../gate-driver-core-drive-with-uvlo/klt/pex/, signoff item 7).

The transient command is read from the same manifest (issue #761): its one
`analyses` `tran` line -- the command the harness runs for the local sweep --
becomes the request's `analysis` through harness.klt_drive.transient_analysis,
taken from the manifest of the facet being written, so the two cannot run for
different durations.

Measurements follow the schematic-facet method signoff Item 5 records
(verification/signoff/README.md): crossings on the rail-normalised monitors
(vin_n, vout_n) rather than the harness's measured-swing thresholds, the IN
pulse built from a unit pulse scaled by v(VDD_LOGIC), and the flat extracted
probe names (v(x2_n1)..v(x2_n5)) the deck-level DUT .include preserves.
The 16 voltage extrema -- the maximum and minimum of OUT, IN, IN_DRV and
the five taper nodes -- are the manifest's own `measure` expressions (issue
#1020): each `maximum(v(node))` / `minimum(v(node))` is translated to KLT's
`vecmax` / `vecmin`, and a row whose expression is missing, under the other
reduction or not one node's voltage fails the run, naming the row.
vin_max_v / vin_min_v are carried ungraded (informational columns of this
facet's records; no tb.json check). See this directory's README.md.

No corner axis is defined here: the process set is the harness's own MOS
corner set and the engine/models/batch/options envelope is shared with the
other generators (both sim/harness/klt_request.py, issue #441), and the
temperatures and the tied nominal and 6 V stretch rail points are the
harness grid too, read through sim/harness/klt_drive.py (issue #731) so a
grid change is made in sim/harness/corners.py alone. sim/test_gen_requests.py
pins that this script still reproduces its committed request bytes, that the
effective limits still equal the tb.json checks, and that a harness grid edit
moves the requests.

The measurement assembly, request builder and four-file writer are not
defined here either (issue #760): all three are sim/harness/klt_drive.py's,
built on that module's corner axes, base measurement table and manifest
loader, and this script loads ../testbench/tb.json once through that loader
and passes its own directory and the parsed manifest to the shared writer,
with no extra measurements (issue #793): the writer reads nothing itself,
so a manifest saved mid-run cannot leave a request mixing two revisions of
the testbench.
../../gate-driver-core-drive-with-uvlo-postlayout/klt/gen_requests.py imports
that writer too and appends its three 200 ns UVLO probes as extra
measurements: neither CLI loads the other, so moving this script cannot break
with-UVLO regeneration. The six timing and peak-current rows come from
sim/harness/klt_drive.py, shared with the schematic drive generator, and
each tier's bounds resolve through sim/harness/testbench.py's
``effective_limits`` -- the function the harness evaluator grades local
results with (issue #733).
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))  # sim/, for the harness package
from harness.klt_drive import manifest, write_requests  # noqa: E402


def main():
    write_requests(HERE, manifest(HERE))


if __name__ == "__main__":
    main()
