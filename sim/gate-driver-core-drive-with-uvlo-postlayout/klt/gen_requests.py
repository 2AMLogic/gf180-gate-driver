#!/usr/bin/env python3
"""Emit the `klt sim` requests for gate-driver-core-drive-with-uvlo-postlayout
(issue #560). Deterministic.

    python3 sim/gate-driver-core-drive-with-uvlo-postlayout/klt/gen_requests.py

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
never re-typed (issue #686; 23 checks; four with a `stretch` override:
tpdlh_s, tpdhl_s, ipeak_source_a, ipeak_sink_a), including the nominal bounds
on the checks without an override, which keep their nominal bound in the
stretch request too. No corner-scoped decision record is imported: this
facet's tb.json carries none -- its ipeak_sink_a entry notes DR-0016 as
record-narrative context, not a bound -- so the stretch sink bound is 1 A
even at ss/sf 125 C, the same un-sharded policy as the PEX requests
(../../gate-driver-core-drive-with-uvlo/klt/pex/, signoff item 7).

Measurements follow the schematic-facet method signoff Item 5 records
(verification/signoff/README.md): crossings on the rail-normalised monitors
(vin_n, vout_n) rather than the harness's measured-swing thresholds, the IN
pulse built from a unit pulse scaled by v(VDD_LOGIC), and the flat extracted
probe names (v(x2_n1)..v(x2_n5), v(x3_lockout)) the deck-level DUT .include
preserves. The 16 voltage extrema -- the maximum and minimum of OUT, IN,
IN_DRV and the five taper nodes -- are the manifest's own `measure`
expressions (issue #1020): each `maximum(v(node))` / `minimum(v(node))` is
translated to KLT's `vecmax` / `vecmin`, and a row whose expression is
missing, under the other reduction or not one node's voltage fails the run,
naming the row. All three 200 ns probes of the harness bench are kept: they are
FIND-based (crossing-free), so unlike the timing rows they return a value at
every corner, UVLO-locked included -- that asymmetry is how a locked corner
is told apart from a switching one, and why a locked corner's rise/fall/
propagation rows report no value rather than a swing-relative score on a
glitch (signoff Item 5's honest-recording note; draft DR-0022 at the
schematic level). vin_max_v / vin_min_v are carried ungraded (informational
columns of this facet's records; no tb.json check). See this directory's
README.md.

The 20 base checks, the corner axes, the request builder, and the four-file
writer are not restated here (issues #584 and #760): all are
sim/harness/klt_drive.py's, and this script loads ../testbench/tb.json once
and passes its own directory and that one parsed manifest to that module's
writer, together with the three UVLO probes of the same module, shared with
the schematic drive generator, as ``extra_measurements`` -- appended after
the base set exactly where the committed request-*.json files carry them.
The probes are this facet's own manifest commands (issue #784):
``uvlo_probes`` takes each ``meas tran`` FIND line of ../testbench/tb.json --
the 200 ns samples, on the flat extracted ``x3_lockout`` -- through the
``measure`` alias of its fleet measurement name, the same lines the harness
renders into the local decks, so a sample time is edited in tb.json alone.
The probes carry no ``limits``: the shared writer reads every bound, these
three included, from this facet's own ../testbench/tb.json `checks` by name,
so editing the manifest and regenerating is enough to move these four
requests (issue #686). The manifest is read once per invocation (issue
#793) and the one parsed object feeds the probes and the writer alike:
until the writer reopened the file for itself, a manifest saved between the
two reads left these four requests mixing the first read's probes with the
second read's transient duration. Neither this script nor the plain drive
generator loads the other, so moving either cannot break the other's
regeneration. The process axis and the engine/models/batch/options envelope
likewise come from sim/harness/klt_request.py, shared with the other
generators (issue #441). sim/test_gen_requests.py pins that this script
still reproduces its committed request bytes from a sandbox holding the
harness package and this script alone, that the effective limits still
equal the tb.json checks, and that it loads its manifest once.
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))  # sim/, for the harness package
from harness.klt_drive import manifest, uvlo_probes, write_requests  # noqa: E402


def main():
    tb = manifest(HERE)
    write_requests(HERE, tb, uvlo_probes(tb))


if __name__ == "__main__":
    main()
