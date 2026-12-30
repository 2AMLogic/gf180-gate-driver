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


def check_digest(path, expected, actual=None):
    actual = actual or sha256_file(path)
    if actual != expected.removeprefix("sha256:"):
        raise ValueError(f"{path}: expected {expected}, got {actual}")


def read_checked(path, expected):
    """Return the bytes of an input the replay consumes, checked in memory."""
    data = path.read_bytes()
    check_digest(path, expected, hashlib.sha256(data).hexdigest())
    return data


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
    check_digest(extracted / "dut.spice", report["extraction"]["netlist_sha256"])
    nominal_bytes = read_checked(nominal, bench["request_sha256"])
    body_bytes = read_checked(body, bench["netlist_sha256"])
    check_digest(HERE / "dut.spice", bench["schematic_netlist_sha256"])
    check_digest(ROOT / "design/netlist/gate_driver_core.spice", SCHEMATIC_SHA256)

    base = json.loads(nominal_bytes)
    ss = next(
        process for process in base["corners"]["process"] if process["name"] == "ss"
    )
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
            measurement("uvlo_lockout_at_in_high", f"FIND v({gate}) AT=200n", "V"),
            measurement("uvlo_vdrv_at_in_high_v", "FIND v(VDD_DRV) AT=200n", "V"),
        ]
        for point, logic, drive in (("low", 2.97, 4.50), ("control", 3.30, 5.00)):
            req["corners"] = {
                "process": [ss],
                "temperature_c": [27.0],
                "supply_v": paired_supply_v([(logic, drive)]),
            }
            write_request(out / f"request-{leg}-{point}.json", req)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("outdir", type=Path)
    try:
        generate(parser.parse_args().outdir.resolve())
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{parser.prog}: {exc}\n")
