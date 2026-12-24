#!/usr/bin/env python3
"""Generate the assembled-block rail sequencing requests for klt sim."""
import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

from harness.corners import DEFAULT_TEMPERATURES_C
from harness.klt_request import envelope, measurement, process_entries, write_request
from harness.uvlo_levels import OUT_LOW_V

NODES = {
    "out": "out", "in_drv": "in_drv", "nca": "x1.nca", "ncb": "x1.ncb",
    "lockout": "x3.lockout", "logic": "vdd_logic", "drive": "vdd_drv", "input": "in",
}
GRID = ("absent", "collapse-low", "collapse-high", "late-rise", "control")
SENSITIVITY = ("absent-fast", "absent-slow", "open")


def request(case, *, nominal=False):
    collapse = case.startswith("collapse-")
    start = 100e-6 if collapse else 0
    stop = 0.1002 if collapse else 0.002
    step = "2u" if collapse else "100n"
    window = f"FROM={start:g} TO={stop:g}"
    control_limit = {"max": OUT_LOW_V} if case == "control" else None
    rows = [
        measurement("out_peak_v", f"MAX v(out) {window}", "V", control_limit),
        measurement("out_peak_at_s", f"MAX_AT v(out) {window}", "s"),
        {
            "name": "out_crossings",
            "crossings": {"signal": "v(out)", "level": OUT_LOW_V, "edge": "either",
                          "from": start, "to": stop},
        },
    ]
    samples = {"end": stop}
    if collapse:
        # Establish the driven state, then sample both latch nodes over four
        # decades after the logic rail reaches zero at 200 us.
        samples.update(before=100e-6, zero=200e-6, hold_100us=300e-6,
                       hold_1ms=1.2e-3, hold_10ms=10.2e-3)
    if case == "late-rise":
        samples.update(before=1e-3, logic_valid=1.1e-3)
    for label, at in samples.items():
        for name, node in NODES.items():
            rows.append(measurement(f"{name}_{label}_v", f"FIND v({node}) AT={at:g}", "V"))

    single = nominal or case in SENSITIVITY
    corners = {
        "process": process_entries(["tt"] if single else None),
        "temperature_c": [27] if single else list(DEFAULT_TEMPERATURES_C),
        "supply_v": {"vtarget": [5] if single else [4.5, 5, 5.5]},
    }
    result = envelope(f"{case}.spice", corners,
                      {"kind": "tran", "args": f"{step} {stop:g} 0 {step}"}, rows)
    result["backend"] = "batch"
    result["options"]["timeout_s"] = 120
    result["options"]["ngspice_init"].append("set num_threads=1")
    result["batch"]["max_units_per_job"] = 15
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--nominal", action="store_true",
                        help="write the tt / 27 C / 5 V debug requests under .klt/")
    nominal = parser.parse_args().nominal
    directory = HERE / ".klt" if nominal else HERE
    directory.mkdir(exist_ok=True)
    for case in GRID + SENSITIVITY:
        req = request(case, nominal=nominal)
        if nominal:
            req["netlist"] = "../" + req["netlist"]
        write_request(directory / f"request-{case}.json", req)
