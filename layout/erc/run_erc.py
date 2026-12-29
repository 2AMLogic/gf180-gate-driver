#!/usr/bin/env python3
"""Reproducible, append-only ``klt erc`` invocation for ``layout/``.

Runs ``klt erc <gds> <spec> --deck gf180mcu`` (both ``--format json`` and
``--format text``) and writes the output under
``layout/erc/reports/<fixture>/<record-id>.erc.json``; the text twin goes to the
artifact store (``layout/common/signoff_store.py``, issue #348) and only its
manifest is committed. Fails closed if it cannot be stored.

``<record-id>`` is ``<YYYYMMDD>-<HHMMSS>-<short-git-sha>``, matching the
convention ``sim/README.md`` documents for ``sim/`` evidence (shared
implementation: ``signoff_store.new_record_id`` in
``layout/common/signoff_store.py``). This script never overwrites
an existing report -- CLAUDE.md: "``sim/`` results are append-only
evidence", and this repo applies the same rule to ``layout/`` reports (see
``layout/README.md``).

``--deck`` is load-bearing for this spec (issue #238): the curved-deck
device-marker subtraction it enables is what keeps the uvlo bias strings'
drawn ``ppolyf_u`` bodies from reading as wires in the device-blind
connectivity graph. ``--deck`` requires a klayout-tools build that has it
(klayout-tools#2217); the runner accepts ``--klt <path>`` so a report can be
produced from a specific install without touching the PATH pin, and every
committed report's ``provenance.klt_version`` records the exact build that
produced it.

klt erc exit codes are NOT pass/fail (docs/cli/erc.md: "Gate on `status`,
not the exit code"): 0 (clean/clean_partial), 3 (violations), and 4
(antenna `not_checked`) are all successful runs and all record a report;
only exit 1/2 (failed to run / usage) are errors.

The ``klt erc`` call itself is the ``run_erc_check`` function below -- the
one place the command and the accepted exit codes are defined -- so the ERC
negative control (``layout/erc/erc_negative_control.py``) grades its arms
through the same code, with the same resolved ``klt`` and the same deck
default, instead of keeping a second copy that its clean arm could drift
from (issue #1054).

Usage (from the repo root):

    python3 layout/erc/run_erc.py layout/gate_driver_core.gds

    # explicit fixture / spec / deck / klt, if ever needed:
    python3 layout/erc/run_erc.py <path/to.gds> --fixture <name> \\
        --spec layout/erc-supply-spec.json --deck gf180mcu --klt /path/to/klt
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "layout" / "common"))

import klt_env  # noqa: E402
import klt_report  # noqa: E402
import signoff_store  # noqa: E402

REPORTS_ROOT = Path(__file__).resolve().parent / "reports"
DEFAULT_SPEC = REPO_ROOT / "layout" / "erc-supply-spec.json"

#: The curated deck every ``klt erc`` run in this directory grades with unless
#: a caller names another: this CLI's ``--deck`` default and the negative
#: control's deck-enabled arms both read it here (issue #1054).
DEFAULT_DECK = "gf180mcu"

#: klt erc exit codes that mean "the run succeeded" -- 0 (clean), 3
#: (violations) and 4 (antenna not_checked); only 1/2 (failed to run / usage)
#: are errors. The one definition the runner and the control grade through.
OK_EXITS = (0, 3, 4)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("gds", type=Path, help="path to the GDS/OASIS file to check")
    parser.add_argument(
        "--fixture",
        help="report subdirectory name (default: the GDS file's stem)",
    )
    parser.add_argument(
        "--spec",
        type=Path,
        default=DEFAULT_SPEC,
        help="klt erc spec file (default: layout/erc-supply-spec.json)",
    )
    parser.add_argument(
        "--deck", default=DEFAULT_DECK, help="curated deck (default: gf180mcu)"
    )
    parser.add_argument(
        "--klt",
        help="path to the klt binary (default: 'klt' on PATH)",
    )
    return parser


def run_erc_check(
    klt: str, gds: Path, spec: Path, *, deck: str | None = DEFAULT_DECK
) -> klt_report.KltReport:
    """Run the one ``klt erc`` invocation the runner and the control share.

    ``klt`` is the resolved binary (``klt_env.require_klt``). ``gds`` and
    ``spec`` are the GDS and the supply spec as repo-relative paths: the
    command runs from ``REPO_ROOT``, so the report's ``file`` and ``spec``
    fields are reproducible regardless of the caller's cwd. ``deck`` names the
    curated deck (``DEFAULT_DECK`` unless given); ``None`` omits ``--deck``
    outright, which only the control's ``no-deck`` arm wants.

    Assembles the argv and calls ``klt_report.run_klt_report`` with
    ``OK_EXITS``, so the command and klt erc's exit contract each have one
    definition and the control's clean arm cannot grade a different check
    than this runner does (issue #1054). Raises
    :class:`klt_report.KltRunError` on an exit outside that contract; where
    the report's bytes go stays the caller's decision
    (``signoff_store.store_report``).
    """
    argv = [klt, "erc", str(gds), str(spec)]
    if deck is not None:
        argv += ["--deck", deck]
    return klt_report.run_klt_report(REPO_ROOT, argv, ok_codes=OK_EXITS)


def main() -> int:
    args = build_parser().parse_args()

    klt = klt_env.require_klt(args.klt)
    signoff_store.preflight_or_exit(REPO_ROOT)

    gds_path = klt_env.resolve_existing(args.gds)

    spec_path = klt_env.resolve_existing(args.spec)

    fixture = args.fixture or gds_path.stem
    reports_dir = REPORTS_ROOT / fixture
    bench = f"layout-erc-{fixture}"
    record_id = signoff_store.new_record_id(REPO_ROOT, bench, reports_dir)

    # Relative paths from the repo root, so the committed report's "file"
    # and "spec" fields are reproducible regardless of invocation cwd.
    gds_rel = gds_path.relative_to(REPO_ROOT)
    spec_rel = spec_path.relative_to(REPO_ROOT)

    try:
        report = run_erc_check(klt, gds_rel, spec_rel, deck=args.deck)
    except klt_report.KltRunError:
        return 1

    # The text twin is stored; the json envelope is what the tier report cites
    # from the tree, so it is committed -- but only after the store succeeded.
    stage = signoff_store.stage_dir(REPO_ROOT, bench, record_id)
    manifest, json_path = signoff_store.store_report(
        report, stage=stage, repo_root=REPO_ROOT, bench=bench, rid=record_id,
        reports_dir=reports_dir, suffix="erc",
    )

    payload = report.payload
    print(f"record id        : {record_id}")
    print(f"fixture          : {fixture}")
    print(f"klt              : {payload['provenance']['klt_version']}")
    print(f"erc_status       : {payload['erc_status']}")
    print(f"status (antenna) : {payload['status']}")
    print(f"erc_finding_count : {payload['erc_finding_count']}")
    print(f"report (json)    : {json_path.relative_to(REPO_ROOT)}")
    print(f"manifest         : {manifest.relative_to(REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
