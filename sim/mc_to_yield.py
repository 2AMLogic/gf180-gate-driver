#!/usr/bin/env python3
"""Convert a committed mismatch campaign's `samples-*.csv` into a `klt yield`
sample-set document (issue #368, T1 item 6).

The four `sim/*-mismatch` campaigns already commit every Monte Carlo draw as
one `samples-<pvt>.csv` per PVT point. This turns them into the sample-set
shape `klt yield` reads (docs/cli/yield.md, "Sample-set document") without
re-simulating anything and without touching the campaign scripts or records.

`CAMPAIGNS` below maps the three campaigns whose bound is a fixed ratified
value, and `build_sample_set` assembles their whole document. The fourth,
`low-side-power-switch-ronw-mismatch`, is graded against a per-PVT
control-relative bound (decision record 0021) and is assembled by
`verification/signoff/derive_ronw_bound.py` -- but that script selects its rows
through `sample_csvs`, `load_csv`, `select_draws` and `select_control` here, so
"which CSV rows are samples" is defined once, in this file, for all four campaigns.

Conventions (each one is a claim about the evidence, so they are explicit):

* Each PVT point is its own population -> one measurement per point, named
  `<measurement>@<pvt>`. Nothing is pooled across points.
* Only mismatch draws are samples: rows with `sw_stat_mismatch == 1`. The
  `baseline` row (plain deck) and the `sw_stat_mismatch == 0` zero-sigma
  control rows are excluded; they are the harness's bit-for-bit
  reproducibility check, not draws from a distribution, and not a
  `klt yield` negative control (which must be a seeded-defect campaign).
* A draw whose `status` is not `ok` (non-converged) is kept as a `null`
  sample, so `klt yield` counts it as `errored` rather than it vanishing.
* The deterministic control, where a bound is relative to one, is the
  `baseline` row (`select_control`). It is a control, never a sample.
* Limits are the ratified bounds, never adjusted here (spec/gate-driver.md
  section 5 Exceptions 1-3).

Usage:
    sim/mc_to_yield.py CAMPAIGN CORNERS_DIR [-o OUT.json]
    sim/mc_to_yield.py --list
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections.abc import Iterable, Sequence
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from harness import script_helpers  # noqa: E402

SCHEMA = "gf180-gate-driver/mc-sample-set/1"

#: the `sample` cell of the deterministic control row (plain deck, mismatch off)
BASELINE_SAMPLE = "baseline"

#: The ratified bounds the three fixed-bound campaigns convert against -- one
#: home (`harness/script_helpers.py`), read rather than restated here; the
#: provenance comments and the home's criterion are recorded there. A change
#: to any of them needs its own decision record (CLAUDE.md), and reaches this
#: table through these names.
EXCEPTION1_BOUND_V = script_helpers.EXCEPTION1_BOUND_V
EXCEPTION2_BOUND_V = script_helpers.EXCEPTION2_BOUND_V
EXCEPTION3_BOUND_V = script_helpers.EXCEPTION3_BOUND_V
GATE_CEILING_V = script_helpers.GATE_CEILING_V
VDD_LOGIC_V = script_helpers.VDD_LOGIC_V

#: campaign -> the claim it backs. `columns` is one CSV column or several
#: (the draw's value is the max of them: the worst of the node set the
#: exception bounds); `max` is the ratified upper bound in `unit`.
CAMPAIGNS: dict[str, dict] = {
    "gate-driver-indrv-mismatch": {
        "spec_row": (
            "spec/gate-driver.md section 5, Exception 3 "
            f"(IN_DRV <= {EXCEPTION3_BOUND_V * 1000:.0f} mV over the "
            f"{GATE_CEILING_V:.1f} V gate ceiling)"
        ),
        "measurement": "indrv_max_v",
        "columns": ["indrv_max_v"],
        "unit": "V",
        "max": GATE_CEILING_V + EXCEPTION3_BOUND_V,
    },
    "level-shifter-inb-mismatch": {
        "spec_row": (
            "spec/gate-driver.md section 5, Exception 1 "
            f"(inb <= {EXCEPTION1_BOUND_V * 1000:.0f} mV over "
            f"VDD_LOGIC = {VDD_LOGIC_V:.2f} V)"
        ),
        "measurement": "vinb_max_v",
        "columns": ["vinb_max_v"],
        "unit": "V",
        "max": VDD_LOGIC_V + EXCEPTION1_BOUND_V,
    },
    "output-stage-taper-mismatch": {
        "spec_row": (
            "spec/gate-driver.md section 5, Exception 2 "
            f"(taper nodes n1..n5 <= {EXCEPTION2_BOUND_V * 1000:.0f} mV over "
            f"the {GATE_CEILING_V:.1f} V gate ceiling)"
        ),
        "measurement": "taper_max_v",
        "columns": list(script_helpers.TAPER_MEASUREMENTS),
        "unit": "V",
        "max": GATE_CEILING_V + EXCEPTION2_BOUND_V,
    },
}


class ConversionError(Exception):
    pass


def load_csv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    """Return (header, rows) from a single read of one samples CSV.

    For a caller that needs both the draws and the control: handing one
    snapshot to both selectors keeps them on the same revision of the file.
    """
    with path.open(newline="") as fh:
        reader = csv.DictReader(fh)
        return list(reader.fieldnames or []), list(reader)


def read_draws(path: Path, columns: list[str]) -> tuple[list[float | None], list[int]]:
    """`select_draws` over one samples CSV, streamed (draws only, no control)."""
    with path.open(newline="") as fh:
        reader = csv.DictReader(fh)
        return select_draws(path, reader.fieldnames or [], reader, columns)


def select_draws(
    path: Path, header: Sequence[str], rows: Iterable[dict[str, str]], columns: list[str]
) -> tuple[list[float | None], list[int]]:
    """Return (samples, seeds) for the mismatch draws among one CSV's rows.

    A non-`ok` draw becomes a `None` sample (counted as errored downstream).
    `path` only names the file in errors; it is not opened.
    """
    samples: list[float | None] = []
    seeds: list[int] = []
    missing = [c for c in ["sw_stat_mismatch", "status", "seed", *columns] if c not in header]
    if missing:
        raise ConversionError(f"{path}: missing column(s) {missing}")
    for row in rows:
        if row["sw_stat_mismatch"].strip() != "1":
            continue  # baseline / zero-sigma control row
        seeds.append(int(row["seed"]))
        if row["status"].strip() != "ok":
            samples.append(None)
            continue
        try:
            samples.append(max(float(row[c]) for c in columns))
        except ValueError as exc:
            raise ConversionError(f"{path}: sample {row['sample']}: {exc}") from exc
    if not samples:
        raise ConversionError(f"{path}: no mismatch draws (sw_stat_mismatch == 1)")
    return samples, seeds


def select_control(
    path: Path, header: Sequence[str], rows: Iterable[dict[str, str]], columns: list[str]
) -> float:
    """Return the deterministic control value among one CSV's rows.

    The control is the `baseline` row (plain deck, mismatch off) -- the same
    row `select_draws` excludes. Its value is the max over `columns`, so it is
    comparable with the draws for a control-relative bound (decision record
    0021). The `baseline` row's `sw_stat_mismatch` cell is prose, not a
    number, so it is found by `sample`, never by parsing that column.
    `path` only names the file in errors; it is not opened.
    """
    missing = [c for c in ["sample", *columns] if c not in header]
    if missing:
        raise ConversionError(f"{path}: missing column(s) {missing}")
    for row in rows:
        if row["sample"].strip() != BASELINE_SAMPLE:
            continue
        try:
            return max(float(row[c]) for c in columns)
        except ValueError as exc:
            raise ConversionError(f"{path}: baseline row: {exc}") from exc
    raise ConversionError(f"{path}: no {BASELINE_SAMPLE!r} control row")


def pvt_of(path: Path) -> str:
    stem = path.stem
    if not stem.startswith("samples-"):
        raise ConversionError(f"{path}: not a samples-<pvt>.csv file")
    return stem[len("samples-"):]


def sample_csvs(corners_dir: Path | str) -> list[Path]:
    """Return the `samples-*.csv` files in `corners_dir`, sorted; at least one."""
    csvs = sorted(Path(corners_dir).glob("samples-*.csv"))
    if not csvs:
        raise ConversionError(f"{corners_dir}: no samples-*.csv")
    return csvs


def build_sample_set(campaign: str, corners_dir: Path) -> dict:
    if campaign not in CAMPAIGNS:
        raise ConversionError(f"no yield mapping for {campaign!r}; known: {sorted(CAMPAIGNS)}")
    spec = CAMPAIGNS[campaign]
    measurements = []
    for path in sample_csvs(corners_dir):
        pvt = pvt_of(path)
        samples, seeds = read_draws(path, spec["columns"])
        measurements.append({
            "name": f"{spec['measurement']}@{pvt}",
            "unit": spec["unit"],
            "samples": samples,
            "limits": {"max": spec["max"]},
            "source_corners": [pvt],
            "seeds": {"first": min(seeds), "last": max(seeds), "n": len(seeds)},
        })
    return {
        "schema": SCHEMA,
        "campaign": campaign,
        "spec_row": spec["spec_row"],
        "source": str(corners_dir),
        "measurements": measurements,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("campaign", nargs="?")
    ap.add_argument("corners_dir", nargs="?", type=Path)
    ap.add_argument("-o", "--output", type=Path)
    ap.add_argument("--list", action="store_true", help="list convertible campaigns")
    args = ap.parse_args(argv)
    if args.list:
        for name, spec in CAMPAIGNS.items():
            print(f"{name}\t{spec['measurement']}\tmax {spec['max']}")
        return 0
    if not args.campaign or not args.corners_dir:
        ap.error("CAMPAIGN and CORNERS_DIR are required")
    try:
        doc = build_sample_set(args.campaign, args.corners_dir)
    except ConversionError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    text = json.dumps(doc, indent=2) + "\n"
    if args.output:
        args.output.write_text(text)
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
