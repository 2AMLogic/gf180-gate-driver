#!/usr/bin/env python3
"""Render the rail-history tables in this directory's README from the envelopes.

Reads, and prints as Markdown on stdout, what the committed envelopes hold:
the rail-history envelopes beside this directory, the item-5 flat-rail
envelopes the sign-off manifest cites, and the December item-7 report for
the extracted leg's flat-rail values. Nothing is typed in here beyond the
file names, so a table cannot drift from the evidence it restates:

    python3 sim/gate-driver-core-drive-with-uvlo/klt/rail-history/tables.py

``--envelopes DIR`` reads the rail-history envelopes from DIR instead (a
replay); the flat-rail and item-7 values still come from the committed files.
Each section first checks its envelopes against the corners its requests ask
for, and says what is missing instead of counting over what happens to exist.

A lockout node above ``LOCKED_V`` is read as the clamp asserted. The node
sits within 60 mV of one rail or the other wherever it has settled, so the
level only separates the two states.
"""

import argparse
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


def latest(stem, envelopes=ENVELOPES):
    """The newest envelope of one rail-history request; None before it exists."""
    found = sorted(envelopes.glob(f"*-{RAIL_HISTORY}{stem}.json"))
    return found[-1] if found else None


def read(path):
    """``{corner_id: {measurement: value}}``, a missing value staying missing."""
    report = json.loads(Path(path).read_text())
    return {
        corner["corner_id"]: {m["name"]: m["value"] for m in corner["measurements"]}
        for corner in report["corners"]
    }


def load(stem, envelopes):
    """One rail-history envelope's rows; empty when there is no envelope."""
    path = latest(stem, envelopes)
    return read(path) if path else {}


def expected(stem):
    """The corner ids one committed request asks for, supplies tied by index."""
    corners = json.loads((HERE / f"request-{stem}.json").read_text())["corners"]
    supplies = corners["supply_v"]
    return [
        f"{process['name']}/vsup_drv={drive:.3f}_vsup_logic={logic:.3f}V/{temp:.0f}C"
        for process in corners["process"]
        for drive, logic in zip(supplies["vsup_drv"], supplies["vsup_logic"])
        for temp in corners["temperature_c"]
    ]


def measured(rows, corner_id):
    return rows.get(corner_id, {}).get(LOCKOUT) is not None


def point_name(corner_id):
    point, rail = label(corner_id)
    return f"{point}, {rail} V"


def coverage(wanted):
    """Print every run with no lockout reading; ``wanted`` is (name, rows, ids)."""
    for name, rows, ids in wanted:
        missing = [point_name(c) for c in ids if not measured(rows, c)]
        if missing:
            print(f"**Missing coverage** ({name}): no lockout reading for "
                  f"{len(missing)} of {len(ids)} points: {'; '.join(missing)}.\n")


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


def grid_table(flat, points, zero, stretch, drive):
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
    for corner_id in points:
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
    head = ["Point", "Approach", "lockout before IN (V)", "lockout (V)", "OUT (V)", "source / sink (A)",
            "slower ramp: lockout before IN (V)", "slower ramp: lockout (V)", "slower ramp: OUT (V)",
            "slower ramp: source / sink (A)"]
    print("| " + " | ".join(head) + " |")
    print("|---|" + "---|" * (len(head) - 1))
    for corner_id in points:
        point, rail = label(corner_id)
        for stem in ("from-zero", "from-stretch"):
            row, rate = main[stem].get(corner_id), slow[stem].get(corner_id)
            if row is None or rate is None:
                continue
            cells = [f"{point}, {rail} V", APPROACH[stem]]
            for r in (row, rate):
                cells += [volts(r.get(name)) for name in (BEFORE, LOCKOUT, OUT)]
                cells.append(pair(r, SOURCE, SINK, amps))
            print("| " + " | ".join(cells) + " |")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--envelopes", type=Path, default=ENVELOPES,
                        help="directory holding the rail-history envelopes (default: the committed ones)")
    envelopes = parser.parse_args().envelopes
    flat = flat_schematic()
    december = flat_december()
    grid = expected("from-zero")
    zero, stretch = load("from-zero", envelopes), load("from-stretch", envelopes)
    compared = [c for c in grid if measured(zero, c) and measured(stretch, c)]
    disagree = [c for c in compared if locked(zero[c]) != locked(stretch[c])]

    print("## Schematic grid: state\n")
    print("Nominal 45-point grid, lockout read before IN moves and 180 ns after IN rises. ")
    of = f"{len(grid)}" if len(compared) == len(grid) else (
        f"the {len(compared)} points with both approaches (**incomplete**: the grid has {len(grid)})")
    print(f"Points whose state depends on the approach: **{len(disagree)}** of {of}"
          + (": " + "; ".join(point_name(c) for c in disagree) if disagree else "") + ".\n")
    coverage([("from 0 V", zero, grid), ("from 6.0 V", stretch, grid)])
    grid_table(flat, grid, zero, stretch, drive=False)
    print("\n## Schematic grid: drive and timing\n")
    print("Peak load current and crossings over the graded 700 ns window; the flat-rail columns are the item-5 envelopes the sign-off manifest cites.\n")
    coverage([("from 0 V", zero, grid), ("from 6.0 V", stretch, grid)])
    grid_table(flat, grid, zero, stretch, drive=True)

    legs = {
        "schematic-from-zero": zero,
        "schematic-from-stretch": stretch,
    }
    points = []
    wanted = []
    for stem in ("from-zero", "from-stretch"):
        leg = legs.setdefault(f"extracted-{stem}", {})
        ids = []
        for name in ("ss-27c-low", "ss-27c-mid", "ss-m40c-mid", "ss-m40c-high"):
            request = f"extracted-{stem}-{name}"
            leg.update(load(request, envelopes))
            ids += expected(request)
        wanted.append((f"extracted, {APPROACH[stem]}", leg, ids))
        points += [c for c in ids if c not in points]
    print("\n## Extracted leg: state\n")
    print("December extraction, the same approach as the grid, with the schematic grid's row beside it.\n")
    coverage(wanted)
    leg_table(december, legs, points, drive=False)
    print("\n## Extracted leg: drive and timing\n")
    coverage(wanted)
    leg_table(december, legs, points, drive=True)

    print("\n## Rate controls\n")
    main_rows = {"from-zero": zero, "from-stretch": stretch}
    slow = {stem: load(f"slow-{stem}", envelopes) for stem in main_rows}
    slow_ids = expected("slow-from-zero")
    rate_points = [c for c in grid if c in slow_ids]
    print("Schematic, 100 µs ramp against the grid's 2 µs:\n")
    coverage([(f"{ramp}, {APPROACH[stem]}", rows[stem], rate_points)
              for stem in main_rows for ramp, rows in (("2 µs", main_rows), ("100 µs", slow))])
    rate_table(main_rows, slow, rate_points)
    print("\nExtracted, 10 µs ramp from 0 V against the 2 µs:\n")
    for name in ("ss-27c-low", "ss-m40c-mid"):
        request = f"extracted-slow-from-zero-{name}"
        rows = load(request, envelopes)
        ids = expected(request)
        coverage([("2 µs, from 0 V", legs["extracted-from-zero"], ids), ("10 µs, from 0 V", rows, ids)])
        for corner_id in ids:
            was, row = legs["extracted-from-zero"].get(corner_id), rows.get(corner_id)
            if was is None or row is None:
                continue
            print(f"- {point_name(corner_id)}: lockout before IN "
                  f"{volts(was.get(BEFORE))} → {volts(row.get(BEFORE))} V, lockout "
                  f"{volts(was.get(LOCKOUT))} → {volts(row.get(LOCKOUT))} V, OUT "
                  f"{volts(was.get(OUT))} → {volts(row.get(OUT))} V, source / sink "
                  f"{pair(was, SOURCE, SINK, amps)} → {pair(row, SOURCE, SINK, amps)} A, "
                  f"rise / fall / tPDLH / tPDHL {timing(was)} → {timing(row)} ns (2 µs → 10 µs)")


if __name__ == "__main__":
    main()
