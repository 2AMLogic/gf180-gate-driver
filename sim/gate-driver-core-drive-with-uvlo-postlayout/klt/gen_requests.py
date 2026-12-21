#!/usr/bin/env python3
"""Emit the `klt sim` requests for gate-driver-core-drive-with-uvlo-postlayout
(issue #560). Deterministic.

    python3 sim/gate-driver-core-drive-with-uvlo-postlayout/klt/gen_requests.py

Writes four requests beside this script: two tiers, each at its own bounds
and against both extracted DUTs (body.spice, no-RC, and body-rc.spice, RC):

  * request-nominal.json / request-nominal-rc.json: the 45-point +/-10 %
    tied-rail matrix (5 processes x 3 temperatures x 3 rail points);
  * request-stretch.json / request-stretch-rc.json: the 15-point 6 V stretch
    rail (5 x 3 x 1).

This facet adds its manifest's three UVLO probes (``uvlo_probes``), passed to
the writer as extra measurements. The requests are built and written by
sim/harness/klt_drive.py: see that module and this directory's README.md.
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
