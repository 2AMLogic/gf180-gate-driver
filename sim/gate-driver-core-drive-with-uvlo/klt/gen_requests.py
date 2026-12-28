#!/usr/bin/env python3
"""Emit the `klt sim` requests for T1 item 5 (issues #367, #376). Deterministic.

    python3 sim/gate-driver-core-drive-with-uvlo/klt/gen_requests.py

`measurements[].limits` is min/max only and applies to every corner of a request,
so the ratified exceptions are encoded by sharding each corner matrix into
product-shaped requests: the excepted corners get their own request carrying the
ratified bound, every other corner keeps the spec/gate-driver.md Sec.3 bound.
The union of the shards is exactly the original 45 nominal + 15 stretch corners.

Writes request-nominal-*.json (the +/-10 % tied-rail matrix, TARGET bounds) and
request-stretch-*.json (the 6 V stretch rail, STRETCH bounds for the rows that
have one). The drive bounds come from ../testbench/tb.json at the request's
tier, read through harness.testbench.effective_limits -- the resolver the
harness evaluator grades local results with, so a request and its record read
a check the same way (issue #733). Two decision records override a single
bound on their respective shards:

  * DR-0016: stretch ipeak_sink_a >= 0.85 A (not 1.0 A) at ss_125c and sf_125c
    (request-stretch-hot-slow.json).
  * DR-0020: nominal ipeak_source_a >= 0.45 A (not 0.5 A) at the ss / -40 C /
    low-line (2.97 V logic, 4.5 V drive) corner (request-nominal-ss-cold-low.json).

DR-0020 excepts only that source-current bound. Rise/fall/propagation at that
corner stay at Sec.3 and still error; that, and the sf / -40 C low-line corner,
have no ratified exception (issue #378).

The process axis and the engine/models/batch/options envelope are not defined
here: both come from sim/harness/klt_request.py, which derives the five MOS
corner bundles from the harness's own corners.CORNERS (issue #441). The
request itself is not built here either (issue #778):
harness.klt_drive.schematic_request assembles it -- the netlist, the two UVLO
probes the schematic netlist samples, the six drive rows at the shard's tier,
and the transient command read from ../testbench/tb.json at generate time,
whose one `analyses` `tran` line (the command the harness runs locally) becomes
the request's `analysis` (issue #761), so a facet that edits its sweep length
moves its requests with it. Nor are the seven shards defined here (issue
#1416): harness.klt_drive.item5_shard_requests holds their corner selections
and the decision records' overrides once and hands each request stem a
freshly built request, so the UVLO override study's drive bench
(sim/uvlo-override-study/klt/gen_requests.py) runs these same shards and
cannot drift from them. Only the invocation lives in this file.
pex/gen_pex_requests.py and gen_attribution_requests.py import that request
builder directly with this bench's manifest; neither imports this script, so
a change here cannot break item-7 regeneration (#424). sim/test_gen_requests.py
pins that every generator still reproduces its committed request bytes.
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))  # sim/, for the harness package
from harness.klt_drive import item5_shard_requests, manifest  # noqa: E402
from harness.klt_request import write_request  # noqa: E402


def main():
    tb = manifest(HERE)
    for stem, req in item5_shard_requests(tb):
        write_request(HERE / f"request-{stem}.json", req)


if __name__ == "__main__":
    main()
