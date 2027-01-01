#!/usr/bin/env python3
"""Predict the resized-mirror variant's trip sigma from the per-device trip
budget, and set the seeded campaign's measured sigma beside it (issue #1219).

    python3 mirror_budget.py
    python3 mirror_budget.py --compare ../envelopes/<...>-bigmirror-mc.json
    python3 mirror_budget.py --length 6 --compare ../envelopes/<...>-bigmirror-lmos6-mc.json

The #1214 budget measures signed trip slopes on the original PDK-resistor
candidate's 20 us ramp. For resized devices, evaluate each mismatch sigma at
the new geometry. Scale threshold slopes by the gm/Id ratio at the leg
current. For fractional mobility, retain the budget slope as a first-order
estimate of the response to a fractional current change. Keep the enlarged
input pair's threshold slopes at the budget values (study 4).

With --pre-run, reproduce the 20 um estimate recorded in the netlist
header, which applied the gm/Id factor to both mechanisms. With --area-only,
hold all slopes fixed. --length-sweep tabulates the corrected estimate
across the startup sweep. --length selects the PMOS length the per-corner
table estimates and the --compare envelope was measured at (default 20, the
variant's; the 6 um and 8 um campaigns of issue #1317 are read with it).
--compare reads the campaign's per-corner mean and sigma. All calculations
use committed inputs and the standard library.
"""

import argparse
import csv
import math
import sys
from collections import defaultdict
from itertools import product
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))  # sim/, for the harness package
from harness.klt_report import read_report  # noqa: E402
from harness.klt_uvlo import FALLING_TRIP_NAME, RISING_TRIP_NAME  # noqa: E402
from harness.uvlo_mismatch import model_sigma  # noqa: E402

ENVELOPES = HERE.parent / "envelopes"
BUDGET = ENVELOPES / "20261221-2048ac5-uvlo-trip-device-budget.csv"

TRIPS = ("F", "R")
# gm/Id at each PMOS length divided by its value at 2 um, for MP1 and
# MALP1 respectively. Local .op, 5 V, tt, 27 C on the lmos deck with the
# study-4 input pair. The README gives the operating-point readout.
GM_ID_RATIOS = {
    2:  (1.0000, 1.0000),
    4:  (0.6824, 0.7146),
    6:  (0.5463, 0.5805),
    8:  (0.4671, 0.4994),
    10: (0.4138, 0.4440),
    12: (0.3749, 0.4032),
    14: (0.3449, 0.3716),
    16: (0.3209, 0.3462),
    18: (0.3010, 0.3252),
    20: (0.2843, 0.3075),
}
# (key, report heading, devices), in report order. Devices listed nowhere
# fall back to "other".
GROUPS = (
    ("mirror", "Mirror", ("MP1", "MP2", "MP3")),
    ("pair", "Input pair", ("MAMP1", "MAMP2")),
    ("load", "Amplifier load", ("MALP1", "MALP2")),
    ("comparator", "Comparator", ("MINP", "MINN", "MLOADP", "MLOADN", "MTAIL")),
    ("other", "Other", ()),
)
DEVICE_GROUP = {device: key for key, _, devices in GROUPS for device in devices}
# The study's (process, temp_C) corner keys, in table order.
CORNERS = tuple(product(("tt", "ff", "ss", "fs", "sf"), (-40, 27, 125)))


def rows(budget=BUDGET):
    """The device budget's MOS rows, by (process, temperature)."""
    corners = defaultdict(list)
    with open(budget, newline="") as handle:
        for row in csv.DictReader(handle):
            if row["parameter"] in ("delvto", "mulu0"):
                corners[(row["process"], int(row["temp_C"]))].append(row)
    if len(corners) != len(CORNERS):
        raise ValueError(f"{budget}: expected the {len(CORNERS)}-corner device budget")
    return dict(corners)


def terms(corner_rows, area_only=False, *, length=20, pre_run=False):
    """Sum MOS variances for each trip, including the terms left at baseline."""
    mirror_ratio, load_ratio = GM_ID_RATIOS[length]
    budget = [0.0, 0.0]
    area = [0.0, 0.0]
    predicted = [0.0, 0.0]
    groups = defaultdict(lambda: [0.0, 0.0])
    for row in corner_rows:
        device, term = row["device"], row["parameter"]
        group = DEVICE_GROUP.get(device, "other")
        model_sigma_new = None
        slope_ratio = 1.0
        if group in ("mirror", "load"):
            model_sigma_new = model_sigma("pfet_06v0", length, 5, term)
            if not area_only and (term == "delvto" or pre_run):
                slope_ratio = mirror_ratio if group == "mirror" else load_ratio
        elif group == "pair":
            model_sigma_new = model_sigma("nfet_06v0", 10, 50, term)
        for i, trip in enumerate(TRIPS):
            sigma = float(row[f"sigma_{trip}_V"])
            budget[i] += sigma**2
            if model_sigma_new is not None:
                sigma = float(row[f"slope_{trip}"]) * model_sigma_new
            area[i] += sigma**2
            variance = (sigma * slope_ratio) ** 2
            predicted[i] += variance
            groups[group][i] += variance
    return {
        "budget": tuple(math.sqrt(v) for v in budget),
        "area": tuple(math.sqrt(v) for v in area),
        "predicted": tuple(math.sqrt(v) for v in predicted),
        "groups": {name: tuple(math.sqrt(v) for v in values) for name, values in groups.items()},
    }


def predicted(corners, area_only=False, *, length=20, pre_run=False):
    """Every corner's prediction from ``rows()``, in the study's corner order."""
    return [
        (process, temp, terms(corners[(process, temp)], area_only, length=length, pre_run=pre_run))
        for process, temp in CORNERS
    ]


def measured(envelope):
    """The campaign's falling and rising mean and sigma at the study's corners.

    A summary is taken by its whole ``corner_id``. The stimulus drives the
    rail, so the study grid has no supply axis and klt spells that field
    ``novdd``. A summary at any other point is not a study corner's and is
    left out, as is a study corner the report does not summarize.
    """
    report = read_report(envelope)
    by_id = {f"{process}/novdd/{temp}C": (process, temp) for process, temp in CORNERS}
    stats = {}
    for measurement in report["measurements"]:
        name = measurement["name"]
        if name not in (FALLING_TRIP_NAME, RISING_TRIP_NAME):
            continue
        for row in measurement["monte_carlo"]["by_corner"]:
            key = by_id.get(row["corner_id"])
            if key is not None:
                stats.setdefault(key, {})[name] = (row["mean"], row["stddev"])
    return stats


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--area-only", action="store_true", help="hold all trip slopes fixed")
    mode.add_argument("--pre-run", action="store_true", help="replay the original 20 um estimate")
    mode.add_argument("--length-sweep", action="store_true", help="show sigma ranges by PMOS length")
    parser.add_argument(
        "--length",
        type=int,
        choices=sorted(GM_ID_RATIOS),
        help="the PMOS channel length (um) the per-corner table estimates and a "
        "--compare envelope was measured at (default: 20, the variant's; the "
        "campaigns at other lengths are issue #1317's)",
    )
    parser.add_argument("--compare", type=Path, help="a campaign envelope")
    args = parser.parse_args(argv)
    if args.length_sweep:
        if args.compare:
            parser.error("the mismatch campaign covers a single length")
        if args.length is not None:
            parser.error("--length-sweep tabulates every length; --length is for the per-corner table")
        print("| Length (um) | MP1 gm/Id ratio | MALP1 gm/Id ratio | Estimated sigma F / R (V) |")
        print("|---|---|---|---|")
        corners = rows()
        for length, (mirror, load) in GM_ID_RATIOS.items():
            sigmas = [row["predicted"] for _, _, row in predicted(corners, length=length)]
            ranges = [f"{min(values):.3f}-{max(values):.3f}" for values in zip(*sigmas)]
            print(f"| {length} | {mirror:.4f} | {load:.4f} | {' / '.join(ranges)} |")
        return 0
    length = 20 if args.length is None else args.length
    stats = measured(args.compare) if args.compare else None
    header = [
        "Corner", "Budget F/R (V)", "Area only F/R (V)", f"Predicted F/R at {length} um (V)"
    ]
    if stats is not None:
        header += [
            "Measured mean ± sigma falling (V)",
            "Measured mean ± sigma rising (V)",
            "Measured / predicted F/R",
        ]
    table = predicted(
        rows(), area_only=args.area_only, pre_run=args.pre_run, length=length
    )
    lines = []
    for process, temp, row in table:
        cells = [
            f"`{process}/{temp}C`",
            *(f"{a:.3f} / {b:.3f}" for a, b in (row["budget"], row["area"], row["predicted"])),
        ]
        if stats is not None:
            point = stats[(process, temp)]
            fm, fs = point[FALLING_TRIP_NAME]
            rm, rs = point[RISING_TRIP_NAME]
            pf, pr = row["predicted"]
            cells += [
                f"{fm:.3f} ± {fs:.3f}", f"{rm:.3f} ± {rs:.3f}", f"{fs / pf:.2f} / {rs / pr:.2f}",
            ]
        lines.append("| " + " | ".join(cells) + " |")
    print("| " + " | ".join(header) + " |")
    print("|---" * len(header) + "|")
    print("\n".join(lines))
    if not args.area_only:
        print()
        headings = ["Corner", *(f"{label} (mV)" for _, label, _ in GROUPS)]
        print("| " + " | ".join(headings) + " |")
        print("|---" * len(headings) + "|")
        for process, temp, row in table:
            g = row["groups"]
            print(
                f"| `{process}/{temp}C` | "
                + " | ".join(
                    f"{g[key][0] * 1e3:.1f} / {g[key][1] * 1e3:.1f}" for key, _, _ in GROUPS
                )
                + " |"
            )
    return 0


if __name__ == "__main__":
    sys.exit(main())
