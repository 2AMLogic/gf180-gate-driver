#!/usr/bin/env python3
"""Offline projection for proposed decision record 0027 (issue #1200).

    python3 -I verification/signoff/item7_dr0016_projection.py

Reads the `klt pex` report `manifest.json` cites for T1 item 7 and answers one
question: if item 7 graded peak sink current at decision record 0016's 0.85 A
floor on both legs at the two hot, slow-NMOS stretch corners -- the bound
item 5 already grades those corners with -- which of the recorded rows would
change classification?

**This grades nothing.** It runs no simulation and writes no file. The result
of record stays the report's own `passed` / `failed` / `errored`, rendered by
`klt signoff` into `tier-report.json`; what this prints beside it is a
projection for the operator who decides the record.

How the projection is kept honest:

1. **The limits are the ones the report graded with.** They are read from the
   two requests the report names, and each request must still hash to the
   `request_sha256` the report recorded. A request edited since is refused.
2. **Control before projection.** Every row is first re-graded at those limits
   alone. The projection is refused unless that reproduces all three recorded
   statuses of every row and the report's own counts, so a report this script
   does not grade the way `klt pex` did cannot be projected by it.
3. **One bound moves.** `ipeak_sink_a` of `request-stretch` at the two corners
   in `CORNERS` is graded at `FLOOR_A`; every other row keeps the
   classification the control verified and is not graded again.

A leg passes when it has a value inside its limits (bounds inclusive), fails
when the value is outside, and is an error when it has no value. A row takes
the worse of its two legs, error over fail over pass. The control checks that
reading against the recorded rows; the report holds no fail/error pair.

Stdlib only. `--report PATH` projects a report other than the cited one (the
requests it names are still resolved from the repository root).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

SIGNOFF_DIR = Path(__file__).resolve().parent
REPO_ROOT = SIGNOFF_DIR.parents[1]
MANIFEST = SIGNOFF_DIR / "manifest.json"

#: The proposed rule: decision record 0016's bound, in the one cell of the item-7
#: grid it was ratified for. `test_item7_dr0016_projection.py` pins the floor and
#: the corner set to item 5's hot/slow stretch shard.
TESTBENCH = "request-stretch"
MEASUREMENT = "ipeak_sink_a"
FLOOR_A = 0.85
CORNERS = (
    "ss/vsup_drv=6.000_vsup_logic=3.300V/125C",
    "sf/vsup_drv=6.000_vsup_logic=3.300V/125C",
)

STATUSES = ("pass", "fail", "error")
LEGS = ("schematic", "extracted")


class ProjectionError(Exception):
    """The inputs cannot support a projection; nothing is printed as a result."""


def cited_report_path(manifest: Path = MANIFEST, repo_root: Path = REPO_ROOT) -> Path:
    """The report `manifest.json` cites as T1 item 7's evidence."""
    citation = json.loads(Path(manifest).read_text()).get("evidence", {}).get("7")
    if not isinstance(citation, dict) or not isinstance(citation.get("file"), str):
        raise ProjectionError(f"{manifest}: no single file is cited for item 7")
    return repo_root / citation["file"]


def recorded_limits(report: dict, repo_root: Path = REPO_ROOT) -> dict:
    """Limits per (testbench, measurement), from the requests the report hashed."""
    limits = {}
    for bench in report["testbenches"]:
        path = repo_root / bench["request"]["path"]
        data = path.read_bytes()
        digest = "sha256:" + hashlib.sha256(data).hexdigest()
        if digest != bench["request_sha256"]:
            raise ProjectionError(
                f"{bench['request']['path']} is {digest}, not the request_sha256 the report "
                f"recorded ({bench['request_sha256']}): its limits are not the ones this report graded with"
            )
        for measurement in json.loads(data)["measurements"]:
            limits[(path.stem, measurement["name"])] = measurement.get("limits") or {}
    return limits


def in_proposed_scope(row: dict) -> bool:
    return row["testbench"] == TESTBENCH and row["measurement"] == MEASUREMENT and row["corner_id"] in CORNERS


def grade(row: dict, limits: dict, proposed: bool) -> dict:
    """`row` with its three statuses re-derived; `proposed` applies the floor in scope."""
    bounds = limits[(row["testbench"], row["measurement"])]
    if proposed and in_proposed_scope(row):
        bounds = {**bounds, "min": FLOOR_A}

    def leg(value):
        if value is None:
            return "error"
        if "min" in bounds and value < bounds["min"]:
            return "fail"
        if "max" in bounds and value > bounds["max"]:
            return "fail"
        return "pass"

    statuses = [leg(row[f"{name}_value"]) for name in LEGS]
    worst = next(s for s in reversed(STATUSES) if s in statuses)
    return {**row, "schematic_status": statuses[0], "extracted_status": statuses[1], "status": worst}


def counts(rows: list, key: str) -> dict:
    return {status: sum(1 for row in rows if row[key] == status) for status in STATUSES}


def project(report: dict, limits: dict) -> dict:
    """Official counts, projected counts and every row with both classifications."""
    recorded = report["delta"]
    for was in recorded:
        now = grade(was, limits, proposed=False)
        for key in ("schematic_status", "extracted_status", "status"):
            if was[key] != now[key]:
                raise ProjectionError(
                    f"control: re-grading {was['spec_row']} at {was['corner_id']} gives {key} {now[key]}, "
                    f"which does not reproduce the recorded {was[key]}"
                )
    official = counts(recorded, "status")
    declared = {"pass": report["passed"], "fail": report["failed"], "error": report["errored"]}
    if official != declared:
        raise ProjectionError(f"control: the rows count {official}, which does not reproduce the report's {declared}")
    # The control vouches for every recorded classification, so only rows the proposal names are graded again.
    rows = [
        {**(grade(was, limits, proposed=True) if in_proposed_scope(was) else was), "recorded_status": was["status"]}
        for was in recorded
    ]
    return {
        "official": official,
        "projected": counts(rows, "status"),
        "moved": [row for row in rows if row["status"] != row["recorded_status"]],
        "rows": rows,
    }


def amps(bound: float) -> str:
    """A heading's bound: two decimals, or every digit when two would round it."""
    short = f"{bound:.2f}"
    return short if float(short) == bound else str(bound)


def render(report: dict, limits: dict, projection: dict, source: str) -> str:
    bounds = limits[(TESTBENCH, MEASUREMENT)]
    ceiling = f", <= {amps(bounds['max'])} A" if "max" in bounds else ""
    at_spec = f">= {amps(bounds['min'])} A{ceiling}"
    at_floor = f">= {amps(FLOOR_A)} A{ceiling}"
    width = max(10, len(at_spec))
    # `project()` keeps the report's row order, and its control has verified the recorded leg statuses.
    pairs = {
        was["corner_id"]: (was, now)
        for was, now in zip(report["delta"], projection["rows"])
        if in_proposed_scope(was)
    }
    kept = [row for row in projection["rows"] if row["status"] == row["recorded_status"]]
    out = [
        "T1 item 7, offline projection for proposed decision record 0027",
        f"report: {source}",
        f"klt {report['provenance']['klt_version']}, {len(report['delta'])} delta rows",
        "",
        "Control: re-grading every row at the limits of the requests this report",
        "hashed reproduces all three recorded statuses of every row.",
        "",
        f"{TESTBENCH}.{MEASUREMENT}, both legs against both limits",
        f"{'corner':<42} {'leg':<10} {'value (A)':<14} {at_spec:<{width}} {at_floor}",
    ]
    for corner in CORNERS:
        was, now = pairs[corner]
        for name in LEGS:
            value = was[f"{name}_value"]
            shown = "absent" if value is None else f"{value:.11g}"
            status = f"{name}_status"
            out.append(f"{corner:<42} {name:<10} {shown:<14} {was[status]:<{width}} {now[status]}")
    out += ["", f"{'':<30} {'pass':>5} {'fail':>5} {'error':>5}"]
    for label, key in (("official (recorded)", "official"), ("PROJECTION (record 0027)", "projected")):
        out.append(f"{label:<30} " + " ".join(f"{projection[key][status]:>5}" for status in STATUSES))
    out += ["", f"Rows the proposed rule would move: {len(projection['moved'])}"]
    out += [
        f"  {row['spec_row']}  {row['corner_id']}  {row['recorded_status']} -> {row['status']}"
        for row in projection["moved"]
    ]
    out.append(f"Rows that keep their recorded classification: {len(kept)}")
    for status in ("fail", "error"):
        for row in (r for r in kept if r["status"] == status):
            out.append(f"  still {status}: {row['spec_row']}  {row['corner_id']}")
    remaining = projection["projected"]
    out += [
        "",
        "PROJECTION ONLY: this is not a grading result. The result of record is the",
        "report's own official line above.",
        f"{remaining['fail']} failed and {remaining['error']} errored rows remain under the projection.",
    ]
    return "\n".join(out)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--report", type=Path, help="project this report instead of the one manifest.json cites")
    args = parser.parse_args(argv)
    try:
        path = args.report.resolve() if args.report else cited_report_path()
        report = json.loads(path.read_text())
        limits = recorded_limits(report)
        projection = project(report, limits)
    except ProjectionError as exc:
        print(f"item7_dr0016_projection: refused: {exc}", file=sys.stderr)
        return 1
    source = str(path.relative_to(REPO_ROOT)) if path.is_relative_to(REPO_ROOT) else str(path)
    if not args.report:
        source += ' (cited by manifest.json evidence."7")'
    print(render(report, limits, projection, source))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
