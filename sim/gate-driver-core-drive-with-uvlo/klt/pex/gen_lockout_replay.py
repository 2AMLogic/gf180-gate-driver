#!/usr/bin/env python3
"""Prepare the four one-corner UVLO probes for the December item 7 PEX report.

Extract the DUT to OUTDIR/extracted/dut.spice first (verification/signoff/README.md).
Both legs use the recorded bench body. Its one include resolves relative to
the original PEX directory on the schematic leg and extracted/ on the PEX leg.
"""

import argparse
import hashlib
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # sim/
from harness.klt_drive import paired_supply_v
from harness.klt_request import measurement, write_request
from harness.netlist_closure import sha256_file

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
REPORT = (
    ROOT
    / "verification/signoff"
    / "pex-report-gate_driver_core-15fa5b645815-klt0.10.1.dev157-g08a0865f98be.json"
)
SCHEMATIC_SHA256 = "1d44250367d95eaa935645036a80f682c2e31770f908b90b46b9cc7c26dcb83c"
OUT_PROBE = "uvlo_vout_at_in_high_v"
# The whole OUT row, with a literal number (and optional SPICE suffix) after AT=.
OUT_PROBE_SPICE = re.compile(
    rf"\.meas\s+tran\s+{OUT_PROBE}\s+FIND\s+v\(OUT\)\s+"
    r"(AT=(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?[a-z]*)\s*",
    re.IGNORECASE,
)


def check_digest(path, expected, actual):
    if actual != expected.removeprefix("sha256:"):
        raise ValueError(f"{path}: expected {expected}, got {actual}")


def read_checked(path, expected):
    """Return the bytes of an input the replay consumes, checked in memory."""
    data = path.read_bytes()
    check_digest(path, expected, hashlib.sha256(data).hexdigest())
    return data


def out_sample_time(request, path):
    """Return the ``AT=`` token of the request's one fixed-time OUT probe."""
    rows = [row for row in request["measurements"] if row["name"] == OUT_PROBE]
    match = len(rows) == 1 and OUT_PROBE_SPICE.fullmatch(rows[0].get("spice", ""))
    if not match:
        raise ValueError(
            f"{path}: expected exactly one {OUT_PROBE} measurement "
            "of the form 'FIND v(OUT) AT=<time>'"
        )
    return match.group(1)


def generate(out):
    report = json.loads(REPORT.read_text())
    nominal = HERE / "request-nominal.json"
    bench = next(
        tb
        for tb in report["testbenches"]
        if tb["request"]["path"] == nominal.relative_to(ROOT).as_posix()
    )
    body = HERE / "body.spice"
    extracted = out / "extracted"
    extracted_dut = extracted / "dut.spice"
    wrapper = HERE / "dut.spice"
    schematic = ROOT / "design/netlist/gate_driver_core.spice"
    check_digest(
        extracted_dut,
        report["extraction"]["netlist_sha256"],
        sha256_file(extracted_dut),
    )
    nominal_bytes = read_checked(nominal, bench["request_sha256"])
    body_bytes = read_checked(body, bench["netlist_sha256"])
    check_digest(wrapper, bench["schematic_netlist_sha256"], sha256_file(wrapper))
    check_digest(schematic, SCHEMATIC_SHA256, sha256_file(schematic))

    base = json.loads(nominal_bytes)
    at = out_sample_time(base, nominal)
    ss = next(
        process for process in base["corners"]["process"] if process["name"] == "ss"
    )
    # Each operating point is shared by both legs; only the DUT fields vary.
    corners = {
        point: {
            "process": [ss],
            "temperature_c": [27.0],
            "supply_v": paired_supply_v([(logic, drive)]),
        }
        for point, logic, drive in (("low", 2.97, 4.50), ("control", 3.30, 5.00))
    }
    (extracted / body.name).write_bytes(body_bytes)
    for leg, netlist, gate in (
        ("schematic", os.path.relpath(body, out), "xdut.x3.lockout"),
        ("extracted", f"extracted/{body.name}", "xdut.x3_lockout"),
    ):
        req = dict(base, netlist=netlist, remote={"hosts": 1})
        if leg == "extracted":
            req["netlist_source"] = "extracted"
        req["measurements"] = [
            *base["measurements"],
            measurement("uvlo_lockout_at_in_high", f"FIND v({gate}) {at}", "V"),
            measurement("uvlo_vdrv_at_in_high_v", f"FIND v(VDD_DRV) {at}", "V"),
        ]
        for point, corner in corners.items():
            path = out / f"request-{leg}-{point}.json"
            write_request(path, dict(req, corners=corner))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("outdir", type=Path)
    try:
        generate(parser.parse_args().outdir.resolve())
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{parser.prog}: {exc}\n")
