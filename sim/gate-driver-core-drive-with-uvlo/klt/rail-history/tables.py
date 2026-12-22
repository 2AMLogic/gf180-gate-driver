#!/usr/bin/env python3
"""Render the rail-history tables in this directory's README from the envelopes.

Reads, and prints as Markdown on stdout, what the committed envelopes hold:
the rail-history envelopes beside this directory, the item-5 flat-rail
envelopes the sign-off manifest cites, and the December item-7 report for
the extracted leg's flat-rail values. Nothing is typed in here beyond the
file names, so a table cannot drift from the evidence it restates:

    python3 sim/gate-driver-core-drive-with-uvlo/klt/rail-history/tables.py

A lockout node above ``LOCKED_V`` is read as the clamp asserted. The node
sits within 60 mV of one rail or the other wherever it has settled, so the
level only separates the two states.
"""

import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
ENVELOPES = HERE.parent / "envelopes"
DECEMBER = (
    ROOT
    / "verification/signoff"
    / "pex-report-gate_driver_core-15fa5b645815-klt0.10.1.dev157-g08a0865f98be.json"
)
RAIL_HISTORY = "klt-sim-rail-history-"
FLAT = "20261028-d7a2b69-klt-sim-nominal-"
LOCKED_V = 1.0

CORNER = re.compile(r"(\w+)/vsup_drv=([\d.]+)_vsup_logic=([\d.]+)V/(-?\d+)C")
TIMING = ("trise_s", "tfall_s", "tpdlh_s", "tpdhl_s")
LOCKOUT, BEFORE, OUT = "uvlo_lockout_at_in_high", "uvlo_lockout_before_in_v", "uvlo_vout_at_in_high_v"
SOURCE, SINK = "ipeak_source_a", "ipeak_sink_a"
APPROACH = {"from-zero": "from 0 V", "from-stretch": "from 6.0 V"}


def latest(stem):
    """The newest envelope of one rail-history request; None before it exists."""
    found = sorted(ENVELOPES.glob(f"*-{RAIL_HISTORY}{stem}.json"))
    return found[-1] if found else None


def read(path):
    """``{corner_id: {measurement: value}}``, a missing value staying missing."""
    report = json.loads(Path(path).read_text())
    return {
        corner["corner_id"]: {m["name"]: m["value"] for m in corner["measurements"]}
        for corner in report["corners"]
    }


def jobs(stem):
    """The batch job ids one envelope ran under, in its own order."""
    path = latest(stem)
    if path is None:
        return "pending"
    remote = json.loads(path.read_text())["environment"].get("remote") or {}
    return ", ".join(remote.get("job_ids") or [])


def volts(value):
    if value is None:
        return "Absent"
    return f"{0.0 if abs(value) < 5e-4 else value:.4f}"


def amps(value):
    return "Absent" if value is None else f"{value:.4f}"


def ns(value):
    return "Absent" if value is None else f"{value * 1e9:.3f}"


def pair(row, first, second, fmt):
    return f"{fmt(row.get(first))} / {fmt(row.get(second))}"


def timing(row):
    return " / ".join(ns(row.get(name)) for name in TIMING)


def label(corner_id):
    process, drive, logic, temp = CORNER.match(corner_id).groups()
    return f"`{process}`, {temp} °C", f"{logic} / {drive}"


def locked(row, name=LOCKOUT):
    value = row.get(name)
    return None if value is None else value > LOCKED_V


def state(row):
    return "locked" if locked(row) else "released"


def flat_schematic():
    rows = {}
    for path in sorted(ENVELOPES.glob(f"{FLAT}*.json")):
        rows.update(read(path))
    return rows


def flat_december():
    """``{corner_id: {leg: {measurement: value}}}`` from the item-7 report."""
    rows = {}
    for delta in json.loads(DECEMBER.read_text())["delta"]:
        if delta["testbench"] != "request-nominal":
            continue
        corner = rows.setdefault(delta["corner_id"], {})
        for leg in ("schematic", "extracted"):
            corner.setdefault(leg, {})[delta["measurement"]] = delta[f"{leg}_value"]
    return rows


def grid_table(flat, zero, stretch, drive):
    """The 45-point schematic grid: state columns, or drive and timing columns."""
    head = ["Point", "Rail (V)"]
    for stem, title in (("flat", "Flat rail"), ("zero", "From 0 V"), ("stretch", "From 6.0 V")):
        if drive:
            head.append(f"{title}: source / sink (A)")
            head += [f"{title}: {name}" for name in ("rise (ns)", "fall (ns)", "tPDLH (ns)", "tPDHL (ns)")]
        else:
            head += [f"{title}: lockout (V)", f"{title}: OUT (V)"]
        if stem != "flat" and not drive:
            head.insert(len(head) - 2, f"{title}: lockout before IN (V)")
    print("| " + " | ".join(head) + " |")
    print("|---|" + "---|" * (len(head) - 1))
    for corner_id in zero:
        point, rail = label(corner_id)
        cells = [point, rail]
        for stem, rows in (("flat", flat), ("zero", zero), ("stretch", stretch)):
            row = rows.get(corner_id, {})
            if drive:
                cells.append(pair(row, SOURCE, SINK, amps))
                cells += [ns(row.get(name)) for name in TIMING]
            else:
                if stem != "flat":
                    cells.append(volts(row.get(BEFORE)))
                cells += [volts(row.get(LOCKOUT)), volts(row.get(OUT))]
        print("| " + " | ".join(cells) + " |")


def leg_table(flat, legs, points, drive):
    """One row per point and approach: state columns, or drive and timing columns."""
    head = ["Point", "Approach"]
    if drive:
        head.append("December, flat rail: source / sink (A)")
        head += [f"December, flat rail: {name}" for name in ("rise (ns)", "fall (ns)", "tPDLH (ns)", "tPDHL (ns)")]
        head.append("source / sink (A)")
        head += [f"{name} (ns)" for name in ("rise", "fall", "tPDLH", "tPDHL")]
    else:
        head += ["December, flat rail: OUT (V)", "lockout before IN (V)", "lockout (V)", "OUT (V)",
                 "Schematic: lockout (V)", "Schematic: OUT (V)"]
    print("| " + " | ".join(head) + " |")
    print("|---|" + "---|" * (len(head) - 1))
    for corner_id in points:
        point, rail = label(corner_id)
        for stem in ("from-zero", "from-stretch"):
            row = legs[f"extracted-{stem}"].get(corner_id)
            if row is None:
                continue
            cells = [f"{point}, {rail} V", APPROACH[stem]]
            was = flat.get(corner_id, {}).get("extracted", {})
            if drive:
                cells.append(pair(was, SOURCE, SINK, amps))
                cells += [ns(was.get(name)) for name in TIMING]
                cells.append(pair(row, SOURCE, SINK, amps))
                cells += [ns(row.get(name)) for name in TIMING]
            else:
                cells += [volts(was.get(OUT)), volts(row.get(BEFORE)), volts(row.get(LOCKOUT)), volts(row.get(OUT))]
                cells += [volts(legs["schematic-" + stem].get(corner_id, {}).get(LOCKOUT)),
                          volts(legs["schematic-" + stem].get(corner_id, {}).get(OUT))]
            print("| " + " | ".join(cells) + " |")


def rate_table(main, slow, points):
    head = ["Point", "Approach", "lockout before IN (V)", "lockout (V)", "OUT (V)",
            "slower ramp: lockout before IN (V)", "slower ramp: lockout (V)", "slower ramp: OUT (V)"]
    print("| " + " | ".join(head) + " |")
    print("|---|" + "---|" * (len(head) - 1))
    for corner_id in points:
        point, rail = label(corner_id)
        for stem in ("from-zero", "from-stretch"):
            row, rate = main[stem].get(corner_id), slow[stem].get(corner_id)
            if row is None or rate is None:
                continue
            cells = [f"{point}, {rail} V", APPROACH[stem]]
            cells += [volts(r.get(name)) for r in (row, rate) for name in (BEFORE, LOCKOUT, OUT)]
            print("| " + " | ".join(cells) + " |")


def main():
    flat = flat_schematic()
    december = flat_december()
    zero_path, stretch_path = latest("from-zero"), latest("from-stretch")
    zero = read(zero_path) if zero_path else {}
    stretch = read(stretch_path) if stretch_path else {}
    disagree = [c for c in zero if c in stretch and locked(zero[c]) != locked(stretch[c])]

    print("## Schematic grid: state\n")
    print("Nominal 45-point grid, lockout read before IN moves and 180 ns after IN rises. ")
    print(f"Points whose state depends on the approach: **{len(disagree)}**"
          + (" of 45: " + "; ".join(f"{label(c)[0]}, {label(c)[1]} V" for c in disagree) if disagree else "") + ".\n")
    grid_table(flat, zero, stretch, drive=False)
    print("\n## Schematic grid: drive and timing\n")
    print("Peak load current and crossings over the graded 700 ns window; the flat-rail columns are the item-5 envelopes the sign-off manifest cites.\n")
    grid_table(flat, zero, stretch, drive=True)

    legs = {
        "schematic-from-zero": zero,
        "schematic-from-stretch": stretch,
    }
    points = []
    for stem in ("from-zero", "from-stretch"):
        for name in ("ss-27c-low", "ss-27c-mid", "ss-m40c-mid", "ss-m40c-high"):
            path = latest(f"extracted-{stem}-{name}")
            if path is None:
                continue
            for corner_id, row in read(path).items():
                legs.setdefault(f"extracted-{stem}", {})[corner_id] = row
                if corner_id not in points:
                    points.append(corner_id)
    print("\n## Extracted leg: state\n")
    print("December extraction, the same approach as the grid, with the schematic grid's row beside it.\n")
    if points:
        leg_table(december, legs, points, drive=False)
    print("\n## Extracted leg: drive and timing\n")
    if points:
        leg_table(december, legs, points, drive=True)

    print("\n## Rate controls\n")
    slow_zero, slow_stretch = latest("slow-from-zero"), latest("slow-from-stretch")
    rate_points = [c for c in zero if "ss/" in c and (c in read(slow_zero) if slow_zero else False)] if slow_zero else []
    print("Schematic, 100 µs ramp against the grid's 2 µs:\n")
    if slow_zero and slow_stretch:
        rate_table({"from-zero": zero, "from-stretch": stretch},
                   {"from-zero": read(slow_zero), "from-stretch": read(slow_stretch)}, rate_points)
    print("\nExtracted, 10 µs ramp from 0 V against the 2 µs:\n")
    for name in ("ss-27c-low", "ss-m40c-mid"):
        path = latest(f"extracted-slow-from-zero-{name}")
        if path is None or f"extracted-from-zero" not in legs:
            continue
        for corner_id, row in read(path).items():
            was = legs["extracted-from-zero"].get(corner_id, {})
            print(f"- {label(corner_id)[0]}, {label(corner_id)[1]} V: lockout before IN "
                  f"{volts(was.get(BEFORE))} → {volts(row.get(BEFORE))} V, lockout "
                  f"{volts(was.get(LOCKOUT))} → {volts(row.get(LOCKOUT))} V, OUT "
                  f"{volts(was.get(OUT))} → {volts(row.get(OUT))} V (2 µs → 10 µs)")


if __name__ == "__main__":
    main()
