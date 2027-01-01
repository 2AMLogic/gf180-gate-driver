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
HOLD = {"collapse-low": (["ff", "sf", "ss"], [27, 125], [4.5, 5, 5.5])}
HOLD_CASES = tuple(f"{sequence}-hold" for sequence in HOLD)
# VDD_LOGIC breakpoints in collapse-low.spice and collapse-high.spice.
COLLAPSE_START_US = 100
COLLAPSE_ZERO_US = 200
DRIFT_OFFSETS_MS = (("zero", 0), ("hold_100us", 0.1), ("hold_1ms", 1), ("hold_10ms", 10))
HOLD_DRIFT_OFFSETS_MS = DRIFT_OFFSETS_MS + (("hold_100ms", 100),)


def request(case, *, nominal=False):
    hold = case in HOLD_CASES
    sequence = case[: -len("-hold")] if hold else case
    collapse = sequence.startswith("collapse-")
    if collapse:
        start = COLLAPSE_START_US / 1e6
        hold_us = 1_000_000 if hold else 100_000
        stop = (COLLAPSE_ZERO_US + hold_us) / 1e6
        step = "2u"
    else:
        start, stop, step = 0, 0.002, "100n"
    window = f"FROM={start:g} TO={stop:g}"
    control_limit = {"max": OUT_LOW_V} if sequence == "control" else None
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
        samples["before"] = start
        offsets = HOLD_DRIFT_OFFSETS_MS if hold else DRIFT_OFFSETS_MS
        for label, offset_ms in offsets:
            samples[label] = (COLLAPSE_ZERO_US + offset_ms * 1000) / 1e6
    if sequence == "late-rise":
        samples.update(before=1e-3, logic_valid=1.1e-3)
    for label, at in samples.items():
        for name, node in NODES.items():
            rows.append(measurement(f"{name}_{label}_v", f"FIND v({node}) AT={at:g}", "V"))

    if hold:
        processes, temperatures, rails = HOLD[sequence]
    else:
        single = nominal or sequence in SENSITIVITY
        processes = ["tt"] if single else None
        temperatures = [27] if single else list(DEFAULT_TEMPERATURES_C)
        rails = [5] if single else [4.5, 5, 5.5]
    corners = {
        "process": process_entries(processes),
        "temperature_c": temperatures,
        "supply_v": {"vtarget": rails},
    }
    result = envelope(f"{sequence}.spice", corners,
                      {"kind": "tran", "args": f"{step} {stop:g} 0 {step}"}, rows)
    result["backend"] = "batch"
    result["options"]["timeout_s"] = 180 if hold else 120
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
    for case in GRID + SENSITIVITY + (() if nominal else HOLD_CASES):
        req = request(case, nominal=nominal)
        if nominal:
            req["netlist"] = "../" + req["netlist"]
        write_request(directory / f"request-{case}.json", req)
