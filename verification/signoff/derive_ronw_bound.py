#!/usr/bin/env python3
"""Derive the proposed Ron*W statistical bound from the committed MC samples.

Input is the `samples-*.csv` sidecars of sim record 20260821-134653-804155b;
nothing is re-simulated. For each PVT point the control is the baseline row
(plain deck, mismatch off), a draw is a mismatch row, and the proposed bound is
`control + 5 % of the ratified 3:1 window width`.

Which CSV files are read and which of their rows are samples is **not** defined
here. File discovery, draws and the control come from `sim/mc_to_yield.py`
(`sample_csvs` / `load_csv` / `select_draws` / `select_control`), the converter
`sim/test_mc_to_yield.py` pins and CI runs, so this campaign and the three in
`mc_to_yield.CAMPAIGNS` share one definition. In particular a non-converged
draw is kept as a `null` sample -- counted `errored` by `klt yield` -- instead
of vanishing from the population and silently shrinking it.

Usage: derive_ronw_bound.py [--emit-samples OUT.json]

--emit-samples writes a `klt yield` sample-set document (one measurement per
PVT point, with the proposed `max` limit and `target_yield`) so the sample-size
verdict can be read with `klt yield OUT.json`.
"""
import argparse
import json
import os
import statistics
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CORNERS = os.path.join(
    REPO, "sim/low-side-power-switch-ronw-mismatch/corners/20260821-134653-804155b"
)
CAMPAIGN = "low-side-power-switch-ronw-mismatch"
COLUMN = "ronw_n06_3.6"  # worst design row: Vgs = 3.6 V (spec 2.1)
UNIT = "ohm*mm"
WINDOW_LO, WINDOW_HI = 1.8855, 4.5719  # ratified 2.1 window, ohm*mm
MATERIALITY = 0.05  # fraction of window width; the sim record's own threshold
TARGET_YIELD = 0.98  # N = 200 zero-failure gives a CP low end of 0.9817

# Located relative to this file: decision record 0021 reproduces this script
# with `python3 -I`, which ignores PYTHONPATH.
sys.path.insert(0, os.path.join(REPO, "sim"))
import mc_to_yield as mc  # noqa: E402


def allowed_excursion() -> float:
    """The materiality allowance over a point's own control, in ohm*mm."""
    return MATERIALITY * (WINDOW_HI - WINDOW_LO)


def build_rows(corners_dir) -> list[dict]:
    """One record per PVT point: control, limit, samples, and the table stats.

    `samples` is the shared converter's population, so it may contain `None`
    for a non-converged draw. The statistics below are over the converged
    draws only (a `None` has no value to compare), but `n` stays the full
    population size and `n_converged` records the difference.
    """
    allowed = allowed_excursion()
    rows = []
    for path in mc.sample_csvs(corners_dir):
        header, csv_rows = mc.load_csv(path)  # one read: draws and control agree
        samples, _seeds = mc.select_draws(path, header, csv_rows, [COLUMN])
        converged = [s for s in samples if s is not None]
        if len(converged) < 2:
            raise mc.ConversionError(
                f"{path}: fewer than two converged mismatch draws"
            )
        control = mc.select_control(path, header, csv_rows, [COLUMN])
        limit = control + allowed
        rows.append(
            {
                "pvt": mc.pvt_of(path),
                "control": control,
                "limit": limit,
                "samples": samples,
                "n": len(samples),
                "n_converged": len(converged),
                "sigma": statistics.stdev(converged),
                "excursion": max(converged) - control,
                "fails": sum(d > limit for d in converged),
            }
        )
    return rows


def sample_set(rows: list[dict]) -> dict:
    """The `klt yield` sample-set document for the per-PVT bound."""
    return {
        "schema": mc.SCHEMA,
        "campaign": CAMPAIGN,
        "measurements": [
            {
                "name": f"{COLUMN}@{r['pvt']}",
                "unit": UNIT,
                "samples": r["samples"],
                "limits": {"max": r["limit"], "target_yield": TARGET_YIELD},
            }
            for r in rows
        ],
    }


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--emit-samples")
    args = ap.parse_args(argv)

    allowed = allowed_excursion()
    rows = build_rows(CORNERS)
    print(f"allowed excursion over own control: {allowed * 1e3:.3f} mOhm*mm")
    print("pvt                  n   control   sigma_mOhm*mm  max_exc_mOhm*mm  fails")
    for r in rows:
        print(
            f"{r['pvt']:20s} {r['n']:3d} {r['control']:9.4f} "
            f"{r['sigma'] * 1e3:13.3f} {r['excursion'] * 1e3:16.3f} {r['fails']:6d}"
        )
    worst = max(r["excursion"] for r in rows)
    n_min = min(r["n_converged"] for r in rows)
    floor = 0.025 ** (1.0 / n_min)  # two-sided 95 % Clopper-Pearson low end, zero failures
    print(f"worst excursion {worst * 1e3:.3f} mOhm*mm = {worst / allowed:.1%} of allowed")
    print(f"zero-failure yield floor (two-sided 95 % CP) with n={n_min}: {floor:.4f}")
    errored = sum(r["n"] - r["n_converged"] for r in rows)
    if errored:
        print(
            f"note: {errored} non-converged draw(s) are kept as null samples; "
            "`klt yield` counts them errored, and the floor above uses the "
            "converged draws only"
        )
    if args.emit_samples:
        with open(args.emit_samples, "w") as f:
            json.dump(sample_set(rows), f)
    return 0


if __name__ == "__main__":
    sys.exit(main())
