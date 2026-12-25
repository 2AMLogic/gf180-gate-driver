#!/usr/bin/env python3
"""Render the logic-rail record's tables from a run's klt sim reports.

Usage: python3 summarize.py REPORTS_DIR [--prefix P] [--requests DIR] [--points]

REPORTS_DIR holds each `request-<case>.json` report as `P<case>.json`: P is
empty for a run directory written with `--report-out DIR/<case>.json`, and
`<record-id>-` for the committed envelopes. DIR holds the requests the
reports came from (default: beside this script). A case without a report is
named, never skipped silently.
"""
import argparse
import json
import sys
from itertools import product
from pathlib import Path

from excursions import peak_interval

HERE = Path(__file__).resolve().parent
GRID = ("absent", "collapse-low", "collapse-high", "late-rise", "control")
SENSITIVITY = ("absent-fast", "absent-slow", "open")
CASES = GRID + SENSITIVITY
NODES = ("out", "in_drv", "nca", "ncb", "lockout")
PRETTY = {"out": "OUT", "in_drv": "IN_DRV", "nca": "nca", "ncb": "ncb", "lockout": "lockout"}
DRIFT = (("zero", "at zero"), ("hold_100us", "+0.1 ms"), ("hold_1ms", "+1 ms"),
         ("hold_10ms", "+10 ms"), ("hold_100ms", "+100 ms"), ("end", "end"))


def fmt(v, digits=3):
    if v is None:
        return "n/a"
    return f"{v:.{digits}g}"


def volts(v):
    return f"{v:.4f}" if abs(v) >= 1e-3 else f"{v * 1e6:.1f} µV"


def sequence_of(case):
    return case[: -len("-hold")] if case.endswith("-hold") else case


def corner_key(c):
    return c["process"], c["supply_v"]["vtarget"], c["temperature_c"]


def load(case, reports, requests, prefix):
    request = json.loads((requests / f"request-{case}.json").read_text())
    path = reports / f"{prefix}{case}.json"
    if not path.exists():
        return request, None
    report = json.loads(path.read_text())
    grid = request["corners"]
    expected = set(product((p["name"] for p in grid["process"]),
                           grid["temperature_c"], grid["supply_v"]["vtarget"]))
    points = [(c["process"], c["temperature_c"], c["supply_v"]["vtarget"])
              for c in report["corners"]]
    if len(points) != len(expected) or set(points) != expected:
        sys.exit(f"{case}: report does not cover the request's PVT points exactly once")
    return request, report


def rows_of(request, corner):
    rows = {m["name"]: m for m in corner["measurements"]}
    missing = [m["name"] for m in request["measurements"]
               if rows.get(m["name"], {}).get("value") is None]
    return rows, missing


def crossing_spec(request):
    return next(m["crossings"] for m in request["measurements"]
                if m["name"] == "out_crossings")


def excursion(request, corner):
    """(start s, stop s, duration s, open-ended, missing) of the peak's excursion."""
    rows, missing = rows_of(request, corner)
    spec = crossing_spec(request)
    start, stop, duration = peak_interval(rows, spec)
    open_ended = start is not None and (stop >= spec["to"] or start <= spec["from"])
    return start, stop, duration, open_ended, missing


def sequence_summary(request, report, case):
    corners = sorted(report["corners"], key=corner_key)
    statuses, missing, durations, open_ends, clamped = {}, [], [], 0, []
    worst = None
    for corner in corners:
        rows, miss = rows_of(request, corner)
        statuses[corner["status"]] = statuses.get(corner["status"], 0) + 1
        missing += [f"{corner['corner_id']}:{m}" for m in miss]
        start, stop, duration, open_ended, _ = excursion(request, corner)
        open_ends += open_ended
        if start is not None:
            durations.append(duration)
        if rows["lockout_end_v"]["value"] > 0.5:
            clamped.append(corner["corner_id"])
        peak = (rows["out_peak_v"]["value"], corner, rows, duration, open_ended)
        if worst is None or peak[0] > worst[0]:
            worst = peak
    return dict(case=case, statuses=statuses, missing=missing, durations=durations,
                open_ends=open_ends, clamped=clamped, worst=worst, corners=corners)


def summary_row(request, report, case):
    s = sequence_summary(request, report, case)
    peak, corner, rows, duration, open_ended = s["worst"]
    remote = report["environment"].get("remote") or {}
    if s["durations"]:
        dur = f"{min(s['durations']) * 1e3:.3g} to {max(s['durations']) * 1e3:.4g}"
    else:
        dur = "0"
    return (f"| `{case}` | {report['corner_count']} | {report['passed']}/{report['failed']}/"
            f"{report['errored']}/{report['inconclusive']} | {len(s['durations'])} | "
            f"{peak:.6f} | `{corner['corner_id']}` | {fmt(rows['out_peak_at_s']['value'] * 1e3, 4)} | "
            f"{dur} | {s['open_ends']} | `{remote.get('job_id', '?')}` |")


def drift_labels(request, node):
    names = {m["name"] for m in request["measurements"]}
    labels = [(label, head) for label, head in DRIFT if f"{node}_{label}_v" in names]
    stop_ms = float(request["analysis"]["args"].split()[1].rstrip("m")) * 1e3
    return labels[:-1] + [("end", f"end ({stop_ms:g} ms)")]


def drift_table(request, report, node, temperature):
    labels = drift_labels(request, node)
    lines = ["| Corner | " + " | ".join(head for _, head in labels) + " | OUT peak | OUT end | IN_DRV end |",
             "|---|" + "---:|" * (len(labels) + 3)]
    for corner in sorted(report["corners"], key=corner_key):
        if corner["temperature_c"] != temperature:
            continue
        rows, _ = rows_of(request, corner)
        cells = [f"{rows[f'{node}_{label}_v']['value']:.4f}" for label, _ in labels]
        lines.append(f"| `{corner['corner_id']}` | " + " | ".join(cells)
                     + f" | {rows['out_peak_v']['value']:.4f} | {volts(rows['out_end_v']['value'])} | "
                     f"{volts(rows['in_drv_end_v']['value'])} |")
    return "\n".join(lines)


def drift_node(request):
    """The latch node left undriven by a collapse sequence, or None."""
    stem = Path(request["netlist"]).stem
    if stem.startswith("collapse-"):
        return "ncb" if stem == "collapse-low" else "nca"
    return None


def points_table(request, report):
    node = drift_node(request)
    head = ["Corner", "Status", "Peak OUT (V)", "Peak at (ms)", "Duration (ms)", "Open-ended"]
    columns = []
    for label, text in (("before", "before"),):
        for name in ("out", "ncb"):
            if f"{name}_{label}_v" in {m["name"] for m in request["measurements"]}:
                columns.append((f"{name}_{label}_v", f"{PRETTY[name]} {text}"))
    if node:
        for label, text in drift_labels(request, node)[:-1]:
            columns.append((f"{node}_{label}_v", f"{PRETTY[node]} {text}"))
    for name in NODES:
        columns.append((f"{name}_end_v", f"{PRETTY[name]} end"))
    for label, text in (("logic_valid", "at logic valid"),):
        for name in ("out", "ncb"):
            if f"{name}_{label}_v" in {m["name"] for m in request["measurements"]}:
                columns.append((f"{name}_{label}_v", f"{PRETTY[name]} {text}"))
    lines = ["| " + " | ".join(head + [text for _, text in columns]) + " |",
             "|---|---|---:|---:|---:|:-:|" + "---:|" * len(columns)]
    for corner in sorted(report["corners"], key=corner_key):
        rows, _ = rows_of(request, corner)
        start, stop, duration, open_ended, _ = excursion(request, corner)
        cells = [volts(rows[name]["value"]) if name.startswith("lockout") else f"{rows[name]['value']:.4f}"
                 for name, _ in columns]
        lines.append(f"| `{corner['corner_id']}` | {corner['status']} | {rows['out_peak_v']['value']:.4f} | "
                     f"{rows['out_peak_at_s']['value'] * 1e3:.4f} | "
                     f"{'0' if start is None else fmt(duration * 1e3, 4)} | "
                     f"{'yes' if open_ended else 'no'} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def cases_in(requests):
    others = sorted(path.stem[len("request-"):] for path in requests.glob("request-*.json"))
    return CASES + tuple(case for case in others if case not in CASES)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", type=Path)
    parser.add_argument("--prefix", default="",
                        help="file-name prefix before <case>.json (a run directory: ''; the envelopes: '<record-id>-')")
    parser.add_argument("--requests", type=Path, default=HERE)
    parser.add_argument("--details", action="store_true",
                        help="also print each case's job, worst excursion and latch-node drift tables")
    parser.add_argument("--points", action="store_true",
                        help="also print a table of every PVT point per case")
    args = parser.parse_args()
    loaded = {case: load(case, args.reports, args.requests, args.prefix)
              for case in cases_in(args.requests)}
    print("| Sequence | Points | Pass/fail/error/inconclusive | Points above 0.5 V | Worst peak (V) | "
          "Worst corner | Peak at (ms) | Excursion duration (ms) | Open-ended | Job |")
    print("|---|---:|---|---:|---:|---|---:|---:|---:|---|")
    for case, (request, report) in loaded.items():
        print(f"| `{case}` | not run | | | | | | | | |" if report is None
              else summary_row(request, report, case))
    for section, flag in (("details", args.details), ("points", args.points)):
        if not flag:
            continue
        print(f"\n<!-- {section} -->\n")
        for case, (request, report) in loaded.items():
            if report is None:
                continue
            if section == "points":
                print(f"\n### {case}\n")
                print(points_table(request, report))
                continue
            s = sequence_summary(request, report, case)
            remote = report["environment"].get("remote") or {}
            diag = report["diagnostic_counts"]
            print(f"\n### {case}\n")
            counts = ", ".join(f"{s['statuses'][status]} {status}" for status in sorted(s["statuses"]))
            print(f"- Job `{remote.get('job_id')}`, {remote.get('instance_type')} {remote.get('lifecycle')}, "
                  f"launched {remote.get('client_launched_at', '?')[:19]}Z, {remote.get('elapsed_seconds')} s on "
                  f"{remote.get('worker_max_workers')} workers; report `{report['status']}`; {counts}; "
                  f"diagnostics {diag['by_code'] or 'none'}")
            peak, corner, rows, duration, open_ended = s["worst"]
            print(f"- Worst peak {peak:.6f} V at `{corner['corner_id']}`, {fmt(rows['out_peak_at_s']['value'] * 1e3, 4)} ms; "
                  f"excursion {fmt(duration * 1e3, 4)} ms{' (open-ended)' if open_ended else ''}")
            if s["missing"]:
                print(f"- MISSING: {s['missing']}")
            if s["clamped"]:
                print(f"- UVLO clamping OUT at the end: {', '.join(f'`{c}`' for c in s['clamped'])}")
            if drift_node(request):
                node = drift_node(request)
                for temperature in sorted({c["temperature_c"] for c in report["corners"]}):
                    label = f"{temperature:g}".replace("-", "\u2212")
                    print(f"\n`x1.{node}` at {label} °C (V):\n")
                    print(drift_table(request, report, node, temperature))


if __name__ == "__main__":
    main()
