#!/usr/bin/env python3
"""Reproducible, append-only ``klt drc`` invocation for ``layout/``.

Runs ``klt drc <gds> --deck gf180mcu`` (both ``--format json`` and
``--format text``) and writes the output under
``layout/drc/reports/<fixture>/<record-id>.drc.json``; the text twin goes to the
artifact store (``layout/common/signoff_store.py``, issue #348) and only its
manifest is committed. Fails closed if it cannot be stored.

``<record-id>`` is ``<YYYYMMDD>-<HHMMSS>-<short-git-sha>``, matching the
convention ``sim/README.md`` documents for ``sim/`` evidence. This script
never overwrites an existing report -- CLAUDE.md: "``sim/`` results are
append-only evidence", and this repo applies the same rule to ``layout/``
DRC reports (see ``layout/README.md``). On a same-second collision it
advances the timestamp by one second rather than clobbering.

Ported from ``2AMLogic/gf180-bandgap``'s ``layout/drc/run_drc.py`` (CLAUDE.md:
"Harness bootstrap: copy the sim-harness pattern from 2AMLogic/gf180-bandgap
rather than reinventing it").

The run itself is the ``run_drc`` function below -- the ``klt drc`` call, the
storage and the summary -- so the deck negative control
(``layout/drc/deck_negative_control.py``) runs the same deck through the same
code with the same resolved ``klt`` and grades the record it returns, instead
of re-invoking this script and reading its stdout (issue #1012).

Requires ``klt`` on ``PATH`` -- see ``layout/README.md`` for the pinned
install; ``--klt <path>`` selects the binary directly, so a report can be
produced from a specific pinned ``klt`` install without touching the
``PATH`` pin.

Usage (from the repo root):

    python3 layout/drc/run_drc.py layout/gate_driver_core.gds

    # explicit fixture name / deck / klt, if ever needed:
    python3 layout/drc/run_drc.py <path/to.gds> --fixture <name> \\
        --deck gf180mcu --klt /path/to/klt
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import NamedTuple

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "layout" / "common"))

import klt_env  # noqa: E402
import klt_report  # noqa: E402
import signoff_store  # noqa: E402

REPORTS_ROOT = Path(__file__).resolve().parent / "reports"


class DrcRecord(NamedTuple):
    """One ``klt drc`` run whose report is stored: where it went, what it said."""

    record_id: str
    fixture: str
    manifest: Path
    json_path: Path
    payload: dict


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("gds", type=Path, help="path to the GDS/OASIS file to check")
    parser.add_argument(
        "--fixture",
        help="report subdirectory name (default: the GDS file's stem)",
    )
    parser.add_argument("--deck", default="gf180mcu", help="DRC deck (default: gf180mcu)")
    parser.add_argument(
        "--store-envelope",
        action="store_true",
        help="store the json envelope too instead of committing it (negative controls)",
    )
    parser.add_argument(
        "--klt",
        help="path to the klt binary (default: 'klt' on PATH)",
    )
    return parser


def run_drc(
    klt: str,
    gds_path: Path,
    *,
    fixture: str | None = None,
    deck: str = "gf180mcu",
    store_envelope: bool = False,
) -> DrcRecord:
    """Run ``klt drc`` with the resolved binary ``klt`` on ``gds_path``, store
    the report, print the summary and return what was stored.

    ``gds_path`` is an existing file under the repo root. ``fixture``,
    ``deck`` and ``store_envelope`` are the CLI's flags: the report
    subdirectory (default: the GDS stem), the deck, and whether the JSON
    envelope is stored rather than committed (``--store-envelope``).

    Raises :class:`klt_report.KltRunError` when ``klt drc`` exits outside its
    success contract (0 clean, 3 violations). A report that cannot be stored
    exits ``EXIT_NOT_STORED`` before the summary or the return, so nothing is
    summarized or graded that was not stored (``signoff_store``, fail closed).
    """
    fixture = fixture or gds_path.stem
    reports_dir = REPORTS_ROOT / fixture
    bench = f"layout-drc-{fixture}"
    record_id = signoff_store.new_record_id(REPO_ROOT, bench, reports_dir)

    # Relative path from the repo root, so the committed report's "file"
    # field is reproducible regardless of invocation cwd.
    gds_rel = gds_path.relative_to(REPO_ROOT)

    # exit 0 (clean) and exit 3 (violations found) are both successful runs
    # per klt drc's documented exit-code contract; only exit 1/2 are errors.
    report = klt_report.run_klt_report(
        REPO_ROOT,
        [klt, "drc", str(gds_rel), "--deck", deck],
        ok_codes=(0, 3),
    )

    # The text twin is stored. The json envelope is what the tier report cites
    # from the tree, so it is committed -- but only after the store succeeded.
    stage = signoff_store.stage_dir(REPO_ROOT, bench, record_id)
    manifest, json_path = signoff_store.store_report(
        report, stage=stage, repo_root=REPO_ROOT, bench=bench, rid=record_id,
        reports_dir=reports_dir, suffix="drc", store_envelope=store_envelope,
    )

    payload = report.payload
    print(f"record id      : {record_id}")
    print(f"fixture        : {fixture}")
    print(f"status         : {payload['status']}")
    print(f"violation_count: {payload['violation_count']}")
    print(f"report (json)  : {json_path.relative_to(REPO_ROOT)}")
    print(f"manifest       : {manifest.relative_to(REPO_ROOT)}")
    return DrcRecord(record_id, fixture, manifest, json_path, payload)


def main() -> int:
    args = build_parser().parse_args()

    klt = klt_env.require_klt(args.klt)
    signoff_store.preflight_or_exit(REPO_ROOT)

    gds_path = klt_env.resolve_existing(args.gds)

    try:
        run_drc(
            klt, gds_path, fixture=args.fixture, deck=args.deck,
            store_envelope=args.store_envelope,
        )
    except klt_report.KltRunError:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
