#!/usr/bin/env python3
"""Print the 0.5 V excursion containing each corner's peak, clipped to the run."""
import argparse
import csv
import json
import sys
from itertools import product
from pathlib import Path


def rows_of(corner):
    return {m["name"]: m for m in corner["measurements"]}


def crossing_spec(request):
    return next(m["crossings"] for m in request["measurements"]
                if m["name"] == "out_crossings")


def peak_interval(rows, crossing_spec):
    """Pair interpolated edges around the peak, including boundary-clipped pulses."""
    series = rows["out_crossings"]["crossings"]
    if series["truncated"]:
        raise ValueError("incomplete crossing series")
    if rows["out_peak_v"]["value"] <= crossing_spec["level"]:
        return None, None, 0.0

    peak_at = rows["out_peak_at_s"]["value"]
    start, stop = crossing_spec["from"], crossing_spec["to"]
    if len(series["times"]) != len(series["edges"]):
        raise ValueError("inconsistent crossing times and edge directions")
    for at, edge in zip(series["times"], series["edges"]):
        if at <= peak_at:
            if edge == "rise":
                start = at
            else:
                start = None
        else:
            if edge != "fall":
                raise ValueError("missing falling edge after peak")
            stop = at
            break
    if start is None or not start <= peak_at <= stop:
        raise ValueError("peak outside the measured high interval")
    return start, stop, stop - start


def corner_key(corner):
    return corner["process"], corner["supply_v"]["vtarget"], corner["temperature_c"]


def validate_report(request, report):
    """Check the deck and exact PVT coverage before interpreting measurements."""
    if Path(report["netlist"]["path"]).name != Path(request["netlist"]).name:
        raise ValueError("report names a different sequence deck")
    grid = request["corners"]
    expected = set(product((p["name"] for p in grid["process"]),
                           grid["supply_v"]["vtarget"], grid["temperature_c"]))
    points = [corner_key(corner) for corner in report["corners"]]
    if len(points) != len(expected) or set(points) != expected:
        raise ValueError("report does not cover the request's PVT points exactly once")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("request", type=Path)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    request = json.loads(args.request.read_text())
    report = json.loads(args.report.read_text())
    try:
        validate_report(request, report)
    except ValueError as exc:
        parser.error(str(exc))
    spec = crossing_spec(request)
    ends = [m["name"] for m in request["measurements"] if m["name"].endswith("_end_v")]
    out = csv.writer(sys.stdout)
    out.writerow(["case", "corner_id", "status", "out_peak_v", "peak_at_s",
                  "start_s", "stop_s", "duration_s", *ends])
    for corner in report["corners"]:
        rows = rows_of(corner)
        if any(rows[m["name"]]["value"] is None for m in request["measurements"]):
            raise ValueError(f"{corner['corner_id']}: missing measurement")
        interval = peak_interval(rows, spec)
        out.writerow([Path(request["netlist"]).stem, corner["corner_id"], corner["status"],
                      rows["out_peak_v"]["value"], rows["out_peak_at_s"]["value"],
                      *interval, *(rows[name]["value"] for name in ends)])


if __name__ == "__main__":
    main()
