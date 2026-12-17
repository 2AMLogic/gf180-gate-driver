#!/usr/bin/env python3
"""Reproducible, append-only ``klt extract`` + ``klt lvs`` run for ``layout/``.

The LVS half of the flow ``layout/drc/run_drc.py`` starts. Given a GDS it:

1. regenerates the reference netlist (``layout/lvs/make_reference.py``) so a
   stale, hand-edited reference can never quietly pass;
2. runs ``klt extract --deck gf180mcu`` and keeps the extracted netlist;
3. runs ``klt lvs`` against the reference (engine: ``klayout``, the only
   comparator this deck ships that needs no external binary);
4. commits ``layout/lvs/reports/<block>/<record-id>.lvs.json`` (the envelope
   the tier report cites) and stores everything else the run wrote -- the
   extracted netlist, ``extract.json``, the request record, the text twin --
   in the artifact store (``layout/common/signoff_store.py``, issue #348);
   git keeps the manifest. Fails closed if the store is unavailable.

Steps 3 and 4 are the ``run_lvs_comparison`` function below -- the request
write, the ``klt lvs`` call and the report storage -- so the negative control
(``layout/lvs/lvs_negative_control.py``) runs the identical comparison through
the same code with the same resolved ``klt`` and grades the record it
returns, instead of keeping a second copy of the request write, the accepted
exit codes and the store call (issue #1022).

``<record-id>`` is ``<YYYYMMDD>-<HHMMSS>-<short-git-sha>``, the same
convention ``sim/README.md`` documents for ``sim/`` evidence and
``layout/drc/run_drc.py`` uses for DRC reports. **Reports are never
overwritten** -- CLAUDE.md: "``sim/`` results are append-only evidence", and
this repo applies the same rule to ``layout/`` reports.

Ported and adapted from ``2AMLogic/gf180-bandgap``'s ``layout/lvs/run_lvs.py``
(CLAUDE.md: "Harness bootstrap: copy the sim-harness pattern from
2AMLogic/gf180-bandgap rather than reinventing it") -- this repo's single
top cell has no analog to that repo's ``--engine netgen`` cross-check need
yet, so the engine selector is dropped rather than carried unused.

Like ``run_drc.py``/``run_erc.py``, it accepts ``--klt <path>`` so a report
can be produced from a specific pinned ``klt`` install without touching the
``PATH`` pin -- see ``layout/README.md`` ("Reproducibility: pin the
``klt`` install (#190)").

Usage (from the repo root)::

    python3 layout/lvs/run_lvs.py layout/gate_driver_core.gds

    # explicit block / deck / klt, if ever needed:
    python3 layout/lvs/run_lvs.py <path/to.gds> --block <name> \\
        --deck gf180mcu --klt /path/to/klt
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "layout" / "common"))

import klt_env  # noqa: E402
import klt_report  # noqa: E402
import signoff_store  # noqa: E402

REPORTS_ROOT = Path(__file__).resolve().parent / "reports"
REFERENCE = Path(__file__).resolve().parent / "gate_driver_core.ref.spice"
MAKE_REFERENCE = Path(__file__).resolve().parent / "make_reference.py"


class LvsRecord(NamedTuple):
    """One ``klt lvs`` comparison whose report is stored: where it went, what it said."""

    manifest: Path
    json_path: Path
    payload: dict


def build_request(*, gds_path: Path, reports_dir: Path, reference: Path, deck: str, top: str) -> dict:
    """Build the ``klt lvs`` request document.

    `klt lvs` resolves every relative path inside a request document against
    the **request file's own directory**, not the process cwd -- the request
    lives under ``layout/lvs/reports/<block>/``, so repo-root-relative paths
    would resolve to nonexistent files. Emit paths relative to the request
    directory instead -- machine-independent (unlike absolute paths), so the
    committed request document stays reproducible on any checkout.
    """
    return {
        "layout": {
            "file": os.path.relpath(gds_path, reports_dir),
            "deck": deck,
            "top": top,
        },
        "reference": {
            "netlist": os.path.relpath(reference.resolve(), reports_dir),
            "top": top,
        },
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("gds", type=Path, help="path to the GDS/OASIS file")
    parser.add_argument("--block", help="report subdirectory (default: the GDS stem)")
    parser.add_argument("--deck", default="gf180mcu", help="extraction deck")
    parser.add_argument("--top", default=None, help="top cell (default: the GDS stem)")
    parser.add_argument(
        "--reference",
        type=Path,
        default=REFERENCE,
        help="reference netlist (regenerated before the run)",
    )
    parser.add_argument(
        "--klt",
        help="path to the klt binary (default: 'klt' on PATH)",
    )
    return parser


def run_lvs_comparison(
    klt: str,
    *,
    stage: Path,
    record_id: str,
    gds_path: Path,
    reference: Path,
    deck: str,
    top: str,
    bench: str,
    reports_dir: Path,
    store_envelope: bool = False,
) -> LvsRecord:
    """Write the ``klt lvs`` request, run the comparison, store the report.

    The one ``klt lvs`` invocation in the repo: this runner's own CLI and the
    negative control (``layout/lvs/lvs_negative_control.py``) both call it, so
    the control's "identical comparison" (``layout/README.md``, "Is ``match``
    a real verdict?") is a shared call rather than a second copy of the
    request write, the accepted exit codes and the store call (issue #1022).

    ``stage`` and ``record_id`` are the caller's run (``signoff_store``):
    ``<record-id>.lvs-request.json`` is written into ``stage`` and every path
    inside it is relative to that file (:func:`build_request`).
    ``gds_path``, ``reference``, ``deck`` and ``top`` name the comparison;
    ``bench`` and ``reports_dir`` are the record's identity in the store.
    ``store_envelope`` selects :func:`signoff_store.store_report`'s placement
    rule: ``False`` commits the JSON envelope under ``reports_dir`` once the
    store succeeded, ``True`` stores it with everything else (the control).

    Returns the manifest, the envelope's path and the parsed payload. Raises
    :class:`klt_report.KltRunError` when ``klt lvs`` exits outside its success
    contract (0 match, 3 mismatch) -- nothing is stored. A report that cannot
    be stored exits ``EXIT_NOT_STORED`` before the return, so nothing is
    summarized or graded that was not stored (fail closed).
    """
    request = build_request(
        gds_path=gds_path,
        reports_dir=stage,
        reference=reference,
        deck=deck,
        top=top,
    )
    request_path = stage / f"{record_id}.lvs-request.json"
    request_path.write_text(json.dumps(request, indent=2) + "\n")
    request_arg = str(request_path.relative_to(REPO_ROOT))

    # exit 0 (match) and exit 3 (mismatch) are both successful runs.
    report = klt_report.run_klt_report(
        REPO_ROOT, [klt, "lvs", request_arg], ok_codes=(0, 3)
    )

    # The json envelope is committed only after the store succeeded
    # (check_tier_report.py reads it).
    manifest, json_path = signoff_store.store_report(
        report, stage=stage, repo_root=REPO_ROOT, bench=bench, rid=record_id,
        reports_dir=reports_dir, suffix="lvs", store_envelope=store_envelope,
    )
    return LvsRecord(manifest, json_path, report.payload)


def main() -> int:
    args = build_parser().parse_args()

    klt = klt_env.require_klt(args.klt)
    signoff_store.preflight_or_exit(REPO_ROOT)

    gds_path = klt_env.resolve_existing(args.gds)

    block = args.block or gds_path.stem
    top = args.top or gds_path.stem
    reports_dir = REPORTS_ROOT / block
    bench = f"layout-lvs-{block}"

    # 1. Regenerate the reference so it can never be stale relative to the
    #    schematic netlist or the layout generator's own device parsing.
    regen = subprocess.run(
        [sys.executable, str(MAKE_REFERENCE), "-o", str(args.reference)],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if regen.returncode != 0:
        print(regen.stdout, regen.stderr, file=sys.stderr)
        print("error: could not regenerate the reference netlist", file=sys.stderr)
        return 1

    record_id = signoff_store.new_record_id(REPO_ROOT, bench, reports_dir)
    stage = signoff_store.stage_dir(REPO_ROOT, bench, record_id)
    gds_rel = gds_path.relative_to(REPO_ROOT)
    extracted = stage / f"{record_id}.extracted.spice"

    # 2. Extract.
    try:
        extract_proc = klt_report.run_klt(
            REPO_ROOT,
            [
                klt, "extract", str(gds_rel),
                "--deck", args.deck,
                "--top", top,
                "--format", "json",
                "-o", str(extracted),
            ],
        )
    except klt_report.KltRunError:
        return 1
    (stage / f"{record_id}.extract.json").write_text(extract_proc.stdout)

    # 3. Compare.
    try:
        record = run_lvs_comparison(
            klt,
            stage=stage,
            record_id=record_id,
            gds_path=gds_path,
            reference=args.reference,
            deck=args.deck,
            top=top,
            bench=bench,
            reports_dir=reports_dir,
        )
    except klt_report.KltRunError:
        return 1

    extract_payload = json.loads(extract_proc.stdout)
    lvs_payload = record.payload
    print(f"record id        : {record_id}")
    print(f"block            : {block}")
    print(f"extracted devices: {extract_payload['device_count']} {extract_payload['device_counts']}")
    print(f"lvs status       : {lvs_payload['status']}")
    print(f"mismatch_count   : {lvs_payload['mismatch_count']}")
    print(f"devices matched  : {lvs_payload['counts']['devices']['matched']} / "
          f"{lvs_payload['counts']['devices']['reference']}")
    print(f"nets matched     : {lvs_payload['counts']['nets']['matched']} / "
          f"{lvs_payload['counts']['nets']['reference']}")
    print(f"manifest         : {record.manifest.relative_to(REPO_ROOT)}")
    print(f"report (json)    : {record.json_path.relative_to(REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
