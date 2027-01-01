"""Tabulate the signed probe envelope against the committed #555 trip and MC grids."""

import argparse
import csv
import hashlib
import math
import sys

from gen_startup_requests import HERE, mismatch_probes, probe_axis
from harness.klt_report import (
    measurements_by_name,
    monte_carlo_summaries,
    read_report,
)
from harness.klt_uvlo import FALLING_TRIP_NAME, RISING_TRIP_NAME

ENVELOPES = HERE.parent / "envelopes"
REFERENCE = "20261120-e1cfcba-klt-sim-uvlo-bandgap-pdk-r-"
MODEL_HASH = "f6f4a96e18fc5ad11270ad3451aaecc7ac37fc81eb61e15b0d7d94c7bc594a24"
TRIPS = (FALLING_TRIP_NAME, RISING_TRIP_NAME)
PAIRS = (
    ("MP1", "MP2"),
    ("MAMP1", "MAMP2"),
    ("MALP1", "MALP2"),
    ("MINP", "MINN"),
    ("MLOADP", "MLOADN"),
)
CENTRED = 0.098  # DR-0025 equivalent trip sigma in V


def read(path):
    report = read_report(path)
    if report["environment"]["models_lib_sha256"] != MODEL_HASH:
        raise ValueError(f"{path}: model differs from the fets_mm coefficient source")
    return report


def values(corner):
    """Both trips read at ``corner``, in TRIPS order.

    A signed slope is the difference of one reading per trip at each of two
    steps, so a corner that states a trip twice stops the replay. Keeping
    either reading can make the two steps equal and the slope zero.
    """
    rows = measurements_by_name(
        corner["measurements"], TRIPS, f"repeated reading at {corner['corner_id']}"
    )
    trips = tuple(rows[name]["value"] for name in TRIPS)
    if not all(v is not None and math.isfinite(v) for v in trips):
        raise ValueError(f"{corner['corner_id']}: missing trip")
    return trips


def combined_sigma(terms):
    """Root sum of squares of (device, variances) terms, one per TRIPS entry."""
    return [
        math.sqrt(sum(variances[i] for _, variances in terms))
        for i in range(len(TRIPS))
    ]


def reduction(pair, floor, limits):
    """Smallest factor >=1 dividing the pair's sigmas that fits both windows."""
    factors = [1.0]
    for sigma, residual, limit in zip(pair, floor, limits):
        if residual >= limit:
            return "impossible"
        factors.append(sigma / math.sqrt(limit**2 - residual**2))
    return max(factors)


def trip_windows(nominal):
    """(low, high) window each trip was graded against, in TRIPS order.

    Each trip has one recorded window: a second stops the replay.
    """
    rows = measurements_by_name(nominal["measurements"], TRIPS, "repeated trip window")
    windows = []
    for name in TRIPS:
        limit = rows.get(name, {}).get("limits") or {}
        pair = tuple(limit.get(k) for k in ("min", "max"))
        if not all(isinstance(v, (int, float)) and math.isfinite(v) for v in pair):
            raise ValueError(f"{name}: expected finite min/max limits")
        windows.append(pair)
    return windows


def budget(path):
    probes, deck = mismatch_probes()
    grid = read(path)
    if grid["errored"] or grid["inconclusive"]:
        raise ValueError("incomplete probe measurements")
    if (
        grid["environment"]["netlist_sha256"]
        != hashlib.sha256(deck.encode()).hexdigest()
    ):
        raise ValueError("probe envelope and generated deck differ")
    nominal = read(ENVELOPES / (REFERENCE + "trip.json"))
    windows = trip_windows(nominal)
    points = [corner["corner_id"] for corner in nominal["corners"]]
    # One summary per trip at each nominal point: a repeat stops the replay.
    mc = monte_carlo_summaries(read(ENVELOPES / (REFERENCE + "mc.json")), TRIPS, points)
    # Each reading is taken by its complete corner ID and parameter map, so
    # one that varies anything beside its probe is never read as that probe.
    by_id = {}
    for row in grid["corners"]:
        if row["corner_id"] in by_id:
            raise ValueError(f"{row['corner_id']}: duplicate probe reading")
        by_id[row["corner_id"]] = row
    if len(points) != 15 or len(set(points)) != 15:
        raise ValueError("expected the nominal 15-point grid")
    axis = probe_axis(probes)
    if len(by_id) != len(points) * len(axis):
        raise ValueError(
            f"expected {len(points) * len(axis)} probe readings, found {len(by_id)}"
        )

    devices, pairs, corners = [], [], []
    for corner in nominal["corners"]:
        point = corner["corner_id"]
        cases = {}
        for index in axis:
            probe_id = f"{point}/params:probe={index}"
            row = by_id.get(probe_id)
            if row is None or row.get("params") != {"probe": index}:
                raise ValueError(f"{probe_id}: missing or mismatched probe")
            cases[index] = values(row)
        control = cases[0]
        if max(abs(a - b) for a, b in zip(control, values(corner))) > 1e-6:
            raise ValueError(f"{point}: zero probe differs from nominal by >1 uV")
        key = (corner["process"], corner["temperature_c"])
        placed = [
            min(v - lo, hi - v) / 3
            for v, (lo, hi) in zip(control, windows)
        ]
        terms = []
        for index, probe in enumerate(probes, 1):
            slopes = [
                (hi - lo) / (2 * probe.step)
                for hi, lo in zip(cases[index], cases[-index])
            ]
            plus = [hi - zero for hi, zero in zip(cases[index], control)]
            sigmas = ("", "")
            if probe.sigma is not None:
                sigmas = tuple(abs(slope) * probe.sigma for slope in slopes)
                terms.append((probe.device, tuple(s**2 for s in sigmas)))
            devices.append(
                (
                    *key,
                    index,
                    probe.device,
                    probe.parameter,
                    probe.step,
                    probe.sigma,
                    *plus,
                    *slopes,
                    *sigmas,
                )
            )

        total = combined_sigma(terms)
        measured = [mc[point][name]["stddev"] for name in TRIPS]
        errors = [(a / b - 1) * 100 for a, b in zip(total, measured)]
        corners.append((*key, *control, *placed, *total, *measured, *errors))
        for pair in PAIRS:
            members, others = [], []
            for term in terms:
                (members if term[0] in pair else others).append(term)
            contribution = combined_sigma(members)
            residual = combined_sigma(others)
            share = [100 * (s / t) ** 2 for s, t in zip(contribution, total)]
            pairs.append(
                (
                    *key,
                    "/".join(pair),
                    *contribution,
                    *share,
                    *residual,
                    reduction(contribution, (0, 0), (CENTRED, CENTRED)),
                    reduction(contribution, (0, 0), placed),
                    reduction(contribution, residual, (CENTRED, CENTRED)),
                    reduction(contribution, residual, placed),
                )
            )
    return {
        "devices": (
            (
                "process temp_C probe device parameter step model_sigma "
                "plus_F_V plus_R_V slope_F slope_R sigma_F_V sigma_R_V"
            ),
            devices,
        ),
        "pairs": (
            (
                "process temp_C pair sigma_F_V sigma_R_V share_F_pct share_R_pct "
                "other_F_V other_R_V centred_pair_alone placed_pair_alone "
                "centred_others_fixed placed_others_fixed"
            ),
            pairs,
        ),
        "corners": (
            (
                "process temp_C zero_F_V zero_R_V allowance_F_V allowance_R_V "
                "budget_F_V budget_R_V mc_F_V mc_R_V error_F_pct error_R_pct"
            ),
            corners,
        ),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("envelope")
    parser.add_argument(
        "--table", choices=("corners", "devices", "pairs"), default="corners"
    )
    args = parser.parse_args()
    header, rows = budget(args.envelope)[args.table]
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(header.split())
    for row in rows:
        writer.writerow(f"{v:.9g}" if isinstance(v, float) else v for v in row)
