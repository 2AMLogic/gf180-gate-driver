#!/usr/bin/env python3
"""Timing disposition of a Challenge #5 rail `klt sim` report, per rail pair.

    python3 sim/gate-driver-core-drive-with-uvlo-postlayout/klt/challenge5/challenge5_timing.py \\
        sim/gate-driver-core-drive-with-uvlo-postlayout/klt/envelopes/<grid report>.json \\
        [--crossings sim/gate-driver-core-drive-with-uvlo-postlayout/klt/envelopes/<check report>.json]

Reads the report of ``request-challenge5-rc.json`` and prints, as Markdown,
what the brief's two timing rows may say: for each rail pair, how many of
its points produced all four rail-relative crossings, how many of those are
inside the target, how many produced none, and the range of each timing row
over the points that produced it.

A timing row counts at a point only when the report carries a finite,
positive value for it there. A row with no value -- the 10 / 50 / 90 %
threshold of the applied rail was never reached -- is counted as absent and
enters no range, no margin and no "within target" count.

The three crossing-free readings of the same report say why a point is
absent. Each point is given one disposition:

  switching    all four timing rows have a value
  inhibited    no timing row has a value and the UVLO pulldown enable
               (``x3_lockout``) is asserted mid-way through IN's high pulse:
               the block is holding OUT low on purpose
  no-crossing  no timing row has a value although the pulldown enable is
               released: a drive failure, not a lockout
  partial      some timing rows have a value and some do not

With ``--crossings`` it also prints the two-point check: the times klt
interpolated for the IN and OUT pins crossing the same fractions of each
point's own supplies, the four intervals those times give, and each
interval's difference from the timing card's value.

``--table`` prints the per-point table instead: every measurement of the
report at every point, the point's disposition, and the report's verdict
with the rows behind it.

The target is not typed here: it is each timing row's ``limits.max`` in the
report, which the request took from ``../../testbench/tb.json``. Stdlib and
the harness's number and corner-id formatters only.
"""
import argparse
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # sim/, for the harness
from harness.corners import format_corner_id  # noqa: E402
from harness.report import sigfig  # noqa: E402

LOCKOUT_ROW = "uvlo_lockout_at_in_high"
OUT_PEAK_ROW = "vout_max_v"
LOGIC_SUPPLY = "vsup_logic"
DRIVE_SUPPLY = "vsup_drv"

SWITCHING = "switching"
INHIBITED = "inhibited"
NO_CROSSING = "no-crossing"
PARTIAL = "partial"

# Each timing row as (start crossing, end crossing) of the two-point check.
CHECK_INTERVALS = {
    "trise_s": ("out_rise_10pct", "out_rise_90pct"),
    "tfall_s": ("out_fall_90pct", "out_fall_10pct"),
    "tpdlh_s": ("in_rise_50pct", "out_rise_50pct"),
    "tpdhl_s": ("in_fall_50pct", "out_fall_50pct"),
}
TIMING_ROWS = tuple(CHECK_INTERVALS)


def corner_id(corner):
    """The record corner-id of one report unit: ``sf_27c_vlogic3p30v-vdrv4p15v``."""
    supply = corner["supply_v"]
    rails = {"vlogic": supply[LOGIC_SUPPLY], "vdrv": supply[DRIVE_SUPPLY]}
    return format_corner_id(corner["process"], corner["temperature_c"], rails)


def valid_time(value):
    """A crossing interval the report measured: a finite, positive number."""
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
        and value > 0
    )


def report_bounds(report):
    """The report's own limits, read once: ``(limits, target)``.

    ``limits`` maps every measurement name to its bounds, ``{}`` when the
    report states none. ``target`` is each timing row's upper bound; a
    timing row without one ends the run.
    """
    limits = {row["name"]: row.get("limits") or {} for row in report["measurements"]}
    missing = [name for name in TIMING_ROWS if "max" not in limits.get(name, {})]
    if missing:
        raise SystemExit(f"report states no limits.max for: {', '.join(missing)}")
    return limits, {name: limits[name]["max"] for name in TIMING_ROWS}


def point(corner, target):
    """Raw measurements and timing disposition for one report corner."""
    values = {row["name"]: row.get("value") for row in corner["measurements"]}
    vdrv = corner["supply_v"][DRIVE_SUPPLY]
    timing = {
        name: values.get(name) if valid_time(values.get(name)) else None
        for name in TIMING_ROWS
    }
    present = [name for name in TIMING_ROWS if timing[name] is not None]
    lockout = values.get(LOCKOUT_ROW)
    locked = isinstance(lockout, (int, float)) and lockout > 0.5 * vdrv
    if len(present) == len(TIMING_ROWS):
        disposition = SWITCHING
    elif present:
        disposition = PARTIAL
    elif locked:
        disposition = INHIBITED
    else:
        disposition = NO_CROSSING
    peak = values.get(OUT_PEAK_ROW)
    return {
        "corner_id": corner_id(corner),
        "vlogic": corner["supply_v"][LOGIC_SUPPLY],
        "vdrv": vdrv,
        "values": values,
        "timing": timing,
        "disposition": disposition,
        "within_target": disposition == SWITCHING
        and all(timing[name] <= target[name] for name in TIMING_ROWS),
        "out_peak_fraction": peak / vdrv if isinstance(peak, (int, float)) else None,
    }


def rail_summaries(report, target=None):
    """One summary per rail pair, low drive rail first.

    ``target`` is the timing maxima from ``report_bounds(report)`` when the
    caller already holds them.
    """
    if target is None:
        _, target = report_bounds(report)
    grouped = {}
    for corner in report["corners"]:
        entry = point(corner, target)
        grouped.setdefault((entry["vdrv"], entry["vlogic"]), []).append(entry)
    summaries = []
    for (vdrv, vlogic), entries in sorted(grouped.items()):
        by = {
            name: [e for e in entries if e["disposition"] == name]
            for name in (SWITCHING, INHIBITED, NO_CROSSING, PARTIAL)
        }
        ranges = {}
        for name in TIMING_ROWS:
            measured = [
                (e["timing"][name], e["corner_id"])
                for e in entries
                if e["timing"][name] is not None
            ]
            ranges[name] = {
                "valid": len(measured),
                "absent": len(entries) - len(measured),
                "min": min(measured) if measured else None,
                "max": max(measured) if measured else None,
            }
        inhibited_peaks = [
            e["out_peak_fraction"]
            for e in by[INHIBITED]
            if e["out_peak_fraction"] is not None
        ]
        summaries.append(
            {
                "vlogic": vlogic,
                "vdrv": vdrv,
                "points": len(entries),
                "switching": len(by[SWITCHING]),
                "within_target": sum(e["within_target"] for e in entries),
                "inhibited": [e["corner_id"] for e in by[INHIBITED]],
                "no_crossing": [e["corner_id"] for e in by[NO_CROSSING]],
                "partial": [e["corner_id"] for e in by[PARTIAL]],
                "inhibited_out_peak_fraction": max(inhibited_peaks, default=None),
                "ranges": ranges,
            }
        )
    return summaries


def ns(seconds, places=2):
    return f"{seconds * 1e9:.{places}f}"


def range_cell(entry):
    if not entry["valid"]:
        return "no value at any point"
    (low, low_id), (high, high_id) = entry["min"], entry["max"]
    return f"{ns(low)}–{ns(high)} ns (`{low_id}` – `{high_id}`)"


def ids_cell(ids):
    return ", ".join(f"`{name}`" for name in ids) if ids else "none"


def render(report):
    """The per-rail disposition as Markdown lines.

    Only the timing maxima of ``report_bounds(report)`` are used here.
    """
    _, target = report_bounds(report)
    summaries = rail_summaries(report, target)
    bound = ", ".join(f"`{name}` ≤ {ns(target[name])} ns" for name in TIMING_ROWS)
    lines = [
        f"Target read from the report's limits: {bound}.",
        "",
        "| rail pair (logic / drive) | points | all four crossings valid | of those, within target "
        "| no crossing, UVLO pulldown asserted | no crossing, pulldown released | some crossings only |",
        "|---|---|---|---|---|---|---|",
    ]
    for s in summaries:
        lines.append(
            f"| {s['vlogic']:.2f} / {s['vdrv']:.2f} V | {s['points']} | {s['switching']} "
            f"| {s['within_target']} | {len(s['inhibited'])} | {len(s['no_crossing'])} "
            f"| {len(s['partial'])} |"
        )
    total = {
        key: sum(len(s[key]) if isinstance(s[key], list) else s[key] for s in summaries)
        for key in ("points", "switching", "within_target", "inhibited", "no_crossing", "partial")
    }
    lines.append(
        f"| all pairs | {total['points']} | {total['switching']} | {total['within_target']} "
        f"| {total['inhibited']} | {total['no_crossing']} | {total['partial']} |"
    )
    lines += [
        "",
        "Timing ranges over the points with a valid crossing (valid / absent counted per row):",
        "",
        "| rail pair (logic / drive) | row | valid | absent | range, fastest – slowest point |",
        "|---|---|---|---|---|",
    ]
    for s in summaries:
        for name in TIMING_ROWS:
            entry = s["ranges"][name]
            lines.append(
                f"| {s['vlogic']:.2f} / {s['vdrv']:.2f} V | `{name}` | {entry['valid']} "
                f"| {entry['absent']} | {range_cell(entry)} |"
            )
    lines += ["", "Points with no valid crossing:", ""]
    for s in summaries:
        peak = s["inhibited_out_peak_fraction"]
        reach = (
            f" (peak OUT at most {peak * 100:.1f} % of the applied drive rail)"
            if peak is not None
            else ""
        )
        lines.append(
            f"- {s['vlogic']:.2f} / {s['vdrv']:.2f} V -- UVLO pulldown asserted{reach}: "
            f"{ids_cell(s['inhibited'])}; pulldown released: {ids_cell(s['no_crossing'])}; "
            f"some crossings only: {ids_cell(s['partial'])}"
        )
    return lines


def verdict(corner, limits):
    """The report's verdict at one point, with the rows behind it."""
    problems = []
    for row in corner["measurements"]:
        name, value = row["name"], row.get("value")
        if row.get("status") in ("error", "not_reached") or value is None:
            problems.append(f"{name} no value")
            continue
        bound = limits.get(name, {})
        if "min" in bound and value < bound["min"]:
            problems.append(f"{name} min={sigfig(bound['min'])} (got {sigfig(value)})")
        if "max" in bound and value > bound["max"]:
            problems.append(f"{name} max={sigfig(bound['max'])} (got {sigfig(value)})")
    label = {"pass": "PASS", "fail": "FAIL", "error": "ERROR"}.get(
        corner["status"], corner["status"]
    )
    return f"{label} — {'; '.join(problems)}" if problems else label


def render_table(report):
    """The per-point table as Markdown lines, in the report's corner order.

    Disposition and verdict text share one ``report_bounds(report)`` reading.
    """
    names = [row["name"] for row in report["measurements"]]
    limits, target = report_bounds(report)
    lines = [
        "| corner-id | " + " | ".join(names) + " | timing disposition | report verdict |",
        "|---|" + "---|" * (len(names) + 2),
    ]
    for corner in report["corners"]:
        entry = point(corner, target)
        cells = [sigfig(entry["values"].get(name)) for name in names]
        lines.append(
            f"| `{entry['corner_id']}` | "
            + " | ".join(cells)
            + f" | {entry['disposition']} | {verdict(corner, limits)} |"
        )
    return lines


def crossing_times(row):
    """The crossing times klt reported for one `crossings` row, and its level."""
    series = row.get("crossings") or {}
    return list(series.get("times") or []), series.get("level")


def render_crossings(report):
    """The two-point check as Markdown lines: pin crossings against the cards."""
    lines = []
    # Each distinct interval endpoint once, in order of first appearance.
    crossings = dict.fromkeys(name for pair in CHECK_INTERVALS.values() for name in pair)
    for corner in report["corners"]:
        rows = {row["name"]: row for row in corner["measurements"]}
        supply = corner["supply_v"]
        lines += [
            f"`{corner_id(corner)}` (logic {supply[LOGIC_SUPPLY]:.2f} V, "
            f"drive {supply[DRIVE_SUPPLY]:.2f} V):",
            "",
            "| pin crossing | level | crossings found | first crossing |",
            "|---|---|---|---|",
        ]
        first = {}
        for name in crossings:
            if name not in rows:
                continue
            times, level = crossing_times(rows[name])
            first[name] = times[0] if times else None
            level_cell = f"{level:.4f} V" if isinstance(level, (int, float)) else "n/a"
            when = f"{ns(times[0], 4)} ns" if times else "none"
            lines.append(f"| `{name}` | {level_cell} | {len(times)} | {when} |")
        lines += [
            "",
            "| timing row | from the pin crossings | timing card | difference |",
            "|---|---|---|---|",
        ]
        for name, (start, end) in CHECK_INTERVALS.items():
            card = rows.get(name, {})
            value = card.get("value")
            card_cell = (
                f"{ns(value, 4)} ns"
                if valid_time(value)
                else f"no value ({card.get('status')})"
            )
            if first.get(start) is None or first.get(end) is None:
                lines.append(f"| `{name}` | no crossing pair | {card_cell} | n/a |")
                continue
            interval = first[end] - first[start]
            # Adding 0.0 turns a rounded -0.0 into 0.0, so it prints "+0.00".
            delta = (
                f"{round((interval - value) * 1e12, 2) + 0.0:+.2f} ps"
                if valid_time(value)
                else "n/a"
            )
            lines.append(f"| `{name}` | {ns(interval, 4)} ns | {card_cell} | {delta} |")
        peak = rows.get(OUT_PEAK_ROW, {}).get("value")
        lockout = rows.get(LOCKOUT_ROW, {}).get("value")
        if isinstance(peak, (int, float)) and isinstance(lockout, (int, float)):
            lines += [
                "",
                f"Peak OUT {peak:.6g} V = {peak / supply[DRIVE_SUPPLY] * 100:.1f} % of the "
                f"drive rail; UVLO pulldown enable at 200 ns {lockout:.6g} V.",
            ]
        lines.append("")
    return lines


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("report", type=Path, help="report of request-challenge5-rc.json")
    parser.add_argument(
        "--crossings",
        type=Path,
        help="report of request-challenge5-rc-crossings.json, for the two-point check",
    )
    parser.add_argument(
        "--table",
        action="store_true",
        help="print the per-point table instead of the per-rail disposition",
    )
    args = parser.parse_args(argv)
    report = json.loads(args.report.read_text())
    lines = render_table(report) if args.table else render(report)
    if args.crossings:
        lines += ["", *render_crossings(json.loads(args.crossings.read_text()))]
    print("\n".join(lines).rstrip())
    return 0


if __name__ == "__main__":
    sys.exit(main())
