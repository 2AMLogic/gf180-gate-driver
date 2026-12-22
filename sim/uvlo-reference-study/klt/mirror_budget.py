#!/usr/bin/env python3
"""Predict the resized-mirror variant's trip sigma from the per-device trip
budget, and set the seeded campaign's measured sigma beside it (issue #1219).

    python3 mirror_budget.py
    python3 mirror_budget.py --compare ../envelopes/<...>-bigmirror-mc.json

The #1214 device budget gives, per corner and MOS instance, the trip's
signed slope to a threshold (`delvto`) or mobility (`mulu0`) step and the
model's per-instance sigma, the trip sigma of each term being |slope| x
sigma and the corner's their root-sum-square. The variant
(../uvlo_bandgap_ref_pdk_r_bigmirror.spice) resizes five of those devices
and carries the #1183 input pair. Its predicted trip sigma is the same sum
with, for each resized device, the model sigma recomputed at the new
geometry (the deck's Pelgrom form) and the slope scaled by the ratio of
its gm/Id at the leg current, because a threshold error in a device
reaches the trip as a current error, gm/Id times the error. The ratios are
the ones measured in one local operating point at 5 V, tt, 27 C (not fleet
evidence) and recorded here; `--area-only` holds every slope at the
budget's and scales the sigmas alone, which is what the added area buys
without the transconductance change.

`--compare` reads the campaign envelope's per-corner mean and sigma
(`measurements[].monte_carlo.by_corner[]`) and prints each beside the
prediction. Standard library only; PDK-free and ngspice-free.
"""

import argparse
import csv
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ENVELOPES = HERE.parent / "envelopes"
BUDGET = ENVELOPES / "20261221-2048ac5-uvlo-trip-device-budget.csv"

# Installed sm141064.ngspice, .lib fets_mm: par_vth [V um], par_k [um],
# par_l / par_w [um].
PELGROM = {
    "nfet_06v0": (0.01155, 0.0, 0.4, -0.5),
    "pfet_06v0": (0.01051, 0.00517, 0.3, -0.4),
}
TRIPS = ("F", "R")
# The variant's resized devices: the model, the committed and the new
# (length, width) in um, and the ratio gm/Id new over committed at the leg
# current. The input pair's slope is held at the budget's: study 4 could
# not resolve a change in the trip's sensitivity to the pair across its
# enlargement, so the pair is credited with its area alone.
RESIZED = {
    "MP1": ("pfet_06v0", (2, 5), (20, 5), 0.2843),
    "MP2": ("pfet_06v0", (2, 5), (20, 5), 0.2843),
    "MP3": ("pfet_06v0", (2, 5), (20, 5), 0.2843),
    "MALP1": ("pfet_06v0", (2, 5), (20, 5), 0.3075),
    "MALP2": ("pfet_06v0", (2, 5), (20, 5), 0.3075),
    "MAMP1": ("nfet_06v0", (2, 10), (10, 50), 1.0),
    "MAMP2": ("nfet_06v0", (2, 10), (10, 50), 1.0),
}
GROUPS = (
    ("mirror", ("MP1", "MP2", "MP3")),
    ("pair", ("MAMP1", "MAMP2")),
    ("load", ("MALP1", "MALP2")),
    ("comparator", ("MINP", "MINN", "MLOADP", "MLOADN", "MTAIL")),
)
ORDER = ("tt", "ff", "ss", "fs", "sf")


def model_sigma(model, length, width, term):
    """The deck's per-instance sigma: ``0.7071 * par / sqrt((l - dl)(w - dw))``."""
    vth, par_k, dl, dw = PELGROM[model]
    return 0.7071 * (vth if term == "delvto" else par_k) / math.sqrt(
        (length - dl) * (width - dw)
    )


def group(device):
    if device in RESIZED:
        return "pair" if device.startswith("MAMP") else "load" if device.startswith(
            "MALP"
        ) else "mirror"
    if device in GROUPS[3][1]:
        return "comparator"
    return "other"


def rows(budget=BUDGET):
    """The device budget's MOS rows, by (process, temperature)."""
    corners = defaultdict(list)
    with open(budget, newline="") as handle:
        for row in csv.DictReader(handle):
            if row["parameter"] in ("delvto", "mulu0"):
                corners[(row["process"], int(row["temp_C"]))].append(row)
    if len(corners) != 15:
        raise ValueError(f"{budget}: expected the 15-corner device budget")
    return dict(corners)


def terms(corner_rows, area_only=False):
    """Per corner: the budget's, the area-only and the predicted trip sigma
    F/R, and the predicted terms by group in V."""
    budget = [0.0, 0.0]
    area = [0.0, 0.0]
    predicted = [0.0, 0.0]
    groups = defaultdict(lambda: [0.0, 0.0])
    for row in corner_rows:
        device, term = row["device"], row["parameter"]
        committed = [float(row[f"sigma_{t}_V"]) ** 2 for t in TRIPS]
        slope = [abs(float(row[f"slope_{t}"])) for t in TRIPS]
        for i in range(2):
            budget[i] += committed[i]
        if device not in RESIZED:
            for i in range(2):
                area[i] += committed[i]
                predicted[i] += committed[i]
                groups[group(device)][i] += committed[i]
            continue
        model, old, new, ratio = RESIZED[device]
        # The budget's own committed sigma is the denominator, so the
        # prediction scales exactly the term the budget published.
        scale = model_sigma(model, *new, term) / float(row["model_sigma"])
        for i in range(2):
            sigma = slope[i] * float(row["model_sigma"])
            area[i] += (sigma * scale) ** 2
            kept = sigma * scale * (1.0 if area_only else ratio)
            predicted[i] += kept**2
            groups[group(device)][i] += kept**2
    return {
        "budget": tuple(math.sqrt(v) for v in budget),
        "area": tuple(math.sqrt(v) for v in area),
        "predicted": tuple(math.sqrt(v) for v in predicted),
        "groups": {name: tuple(math.sqrt(v) for v in values) for name, values in groups.items()},
    }


def predicted(budget=BUDGET, area_only=False):
    """Every corner's prediction, in the study's corner order."""
    table = rows(budget)
    return [
        (process, temp, terms(table[(process, temp)], area_only))
        for process in ORDER
        for temp in (-40, 27, 125)
    ]


def measured(envelope):
    """The campaign's per-corner falling and rising mean and sigma."""
    with open(envelope) as handle:
        report = json.load(handle)
    stats = {}
    for measurement in report["measurements"]:
        name = measurement["name"]
        if name not in ("falling_trip_v", "rising_trip_v"):
            continue
        for row in measurement["monte_carlo"]["by_corner"]:
            point = row["corner_id"].split("/mc")[0]
            process, _, rest = point.partition("/")
            stats.setdefault((process, int(float(rest.split("/")[-1].rstrip("C")))), {})[name] = (
                row["mean"],
                row["stddev"],
            )
    return stats


def _corners(stats):
    return {
        (process, temp): (
            stats[(process, temp)]["falling_trip_v"],
            stats[(process, temp)]["rising_trip_v"],
        )
        for process in ORDER
        for temp in (-40, 27, 125)
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--area-only", action="store_true")
    parser.add_argument("--compare", type=Path, help="a campaign envelope")
    args = parser.parse_args(argv)
    stats = _corners(measured(args.compare)) if args.compare else None
    header = ["Corner", "Budget F/R (V)", "Area only F/R (V)", "Predicted F/R (V)"]
    if stats:
        header += [
            "Measured mean ± sigma falling (V)",
            "Measured mean ± sigma rising (V)",
            "Measured / predicted F/R",
        ]
    print("| " + " | ".join(header) + " |")
    print("|---" * len(header) + "|")
    for process, temp, row in predicted(area_only=args.area_only):
        cells = [
            f"`{process}/{temp}C`",
            *(f"{a:.3f} / {b:.3f}" for a, b in (row["budget"], row["area"], row["predicted"])),
        ]
        if stats:
            (fm, fs), (rm, rs) = stats[(process, temp)]
            pf, pr = row["predicted"]
            cells += [
                f"{fm:.3f} ± {fs:.3f}", f"{rm:.3f} ± {rs:.3f}", f"{fs / pf:.2f} / {rs / pr:.2f}",
            ]
        print("| " + " | ".join(cells) + " |")
    if not args.area_only:
        print()
        print("| Corner | Mirror (mV) | Input pair (mV) | Amplifier load (mV) | Comparator (mV) | Other (mV) |")
        print("|---|---|---|---|---|---|")
        for process, temp, row in predicted():
            g = row["groups"]
            print(
                f"| `{process}/{temp}C` | "
                + " | ".join(
                    f"{g[name][0] * 1e3:.1f} / {g[name][1] * 1e3:.1f}"
                    for name in ("mirror", "pair", "load", "comparator", "other")
                )
                + " |"
            )
    return 0


if __name__ == "__main__":
    sys.exit(main())
