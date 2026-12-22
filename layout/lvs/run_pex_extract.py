#!/usr/bin/env python3
"""Reproducible, append-only ``klt extract --parasitics`` run for ``layout/``.

Distinct from ``run_lvs.py``'s own (non-parasitic) extraction: that one
exists to compare against the LVS reference; this one exists to feed
``mk_extracted_dut.py``, which turns its report into a simulatable post-layout
DUT netlist for ``sim/`` (issue #105's post-layout-verification requirement).
Kept as a separate command/report series rather than folded into
``run_lvs.py`` because the two extractions serve different consumers and
``--parasitics`` measurably changes the extraction's output shape
(``docs/cli/extract.md``: "byte-identical to a schematic-equivalent
extraction" when omitted).

Stores ``layout/lvs/reports/<block>/<record-id>.pex-extract.json`` in the
artifact store (``layout/common/signoff_store.py``, issue #348); git keeps only
the manifest. Nothing here is committed bytes, so an extraction a DUT header
or CI step consumes must be *promoted* deliberately: copy the printed staged
file into ``layout/lvs/reports/<block>/`` under the same name, commit it, and
remove its entry from the run's manifest in the same PR -- the #333 gate
refuses a manifest that names a tracked path, and an empty one (issue #1270).
The steps are in ``layout/README.md``, "Stored vs committed signoff outputs".
Never overwritten, same append-only convention as ``run_drc.py``/``run_lvs.py``.

The extraction is a report-only run (issue #969): ``--no-netlist`` asks
``klt`` for the JSON report and no retained netlist, because the report is
the only thing this runner keeps -- ``mk_extracted_dut.py`` builds the
simulatable DUT from the JSON, and the raw klt deck used to be staged here
solely to be deleted before the store. A report-only run therefore records
``netlist_path`` / ``netlist_sha256`` / ``netlist_normalized_sha256`` as
``null`` instead of citing that discarded file, and ``klt`` refuses ``-o``
beside the flag. (``klt`` itself still renders the deck into a private
temporary directory under the flag and removes it: what the run drops is the
staged copy, not the write.) The exception is the batch backend: its
collector writes the netlist named by ``-o`` only after checking it against
the runner's ``netlist_sha256``, and collects nothing under ``--no-netlist``.
This runner passes no ``--backend``, so ``$KLT_EXTRACT_BACKEND`` is the only
way its invocation reaches that collector -- a run so routed keeps naming
the SPICE file, omits the flag, and stores the collected deck with the
report.

Like ``run_drc.py``/``run_erc.py``, it accepts ``--klt <path>`` so an
extraction can be produced from a specific pinned ``klt`` install without
touching the ``PATH`` pin -- see ``layout/README.md`` ("Reproducibility:
pin the ``klt`` install (#190)"). The extracted netlist it feeds into
``mk_extracted_dut.py`` names its klt build only through the report's own
``provenance`` -- pass ``--klt`` when reproducing a committed report's
deck build.

Usage (from the repo root)::

    python3 layout/lvs/run_pex_extract.py layout/gate_driver_core.gds

    # explicit block / deck / klt, if ever needed:
    python3 layout/lvs/run_pex_extract.py <path/to.gds> --block <name> \\
        --deck gf180mcu --klt /path/to/klt
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "layout" / "common"))

import klt_env  # noqa: E402
import klt_report  # noqa: E402
import signoff_store  # noqa: E402

REPORTS_ROOT = Path(__file__).resolve().parent / "reports"
BACKEND_ENV = "KLT_EXTRACT_BACKEND"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("gds", type=Path, help="path to the GDS/OASIS file")
    parser.add_argument("--block", help="report subdirectory (default: the GDS stem)")
    parser.add_argument("--deck", default="gf180mcu", help="extraction deck")
    parser.add_argument("--top", default=None, help="top cell (default: the GDS stem)")
    parser.add_argument(
        "--klt",
        help="path to the klt binary (default: 'klt' on PATH)",
    )
    return parser


def routed_to_batch() -> bool:
    """Whether ``klt`` will send this runner's invocation to the batch backend.

    Resolved the way ``klt extract`` resolves a command that carries no
    ``--backend`` of its own: ``$KLT_EXTRACT_BACKEND`` (:data:`BACKEND_ENV`),
    stripped, is ``batch`` -- otherwise the run is local. Reading the same
    variable with the same rule keeps the runner and ``klt`` from choosing
    different backends for the one invocation. A value ``klt`` refuses is
    ``klt``'s own error to raise.
    """
    return os.environ.get(BACKEND_ENV, "").strip() == "batch"


def build_extract_argv(
    klt: str, gds: Path, *, deck: str, top: str, spice_path: Path
) -> list[str]:
    """The ``klt extract`` command for one run: the JSON report, plus the raw
    deck only where the batch collector checks it.

    A local run passes ``--no-netlist`` and names no output (``klt`` refuses
    the two together). A batch-routed run names ``spice_path`` instead and
    omits the flag: the collector writes the deck there after matching it to
    the runner's ``netlist_sha256``, a check it skips under ``--no-netlist``.
    """
    argv = [
        klt, "extract", str(gds),
        "--deck", deck,
        "--top", top,
        "--parasitics",
        "--format", "json",
    ]
    if routed_to_batch():
        return [*argv, "-o", str(spice_path)]
    return [*argv, "--no-netlist"]


def main() -> int:
    args = build_parser().parse_args()

    klt = klt_env.require_klt(args.klt)
    signoff_store.preflight_or_exit(REPO_ROOT)

    gds_path = klt_env.resolve_existing(args.gds)

    block = args.block or gds_path.stem
    top = args.top or gds_path.stem
    reports_dir = REPORTS_ROOT / block
    bench = f"layout-pex-{block}"
    record_id = signoff_store.new_record_id(REPO_ROOT, bench, reports_dir)
    stage = signoff_store.stage_dir(REPO_ROOT, bench, record_id)
    gds_rel = gds_path.relative_to(REPO_ROOT)
    spice_path = stage / f"{record_id}.pex-extract.spice"

    try:
        proc = klt_report.run_klt(
            REPO_ROOT,
            build_extract_argv(
                klt, gds_rel, deck=args.deck, top=top, spice_path=spice_path),
        )
    except klt_report.KltRunError:
        return 1

    json_path = stage / f"{record_id}.pex-extract.json"
    json_path.write_text(proc.stdout)
    manifest = signoff_store.store_or_exit(
        stage, repo_root=REPO_ROOT, bench=bench, rid=record_id,
        name_prefix=str(reports_dir.relative_to(REPO_ROOT)),
    )

    print(f"record id : {record_id}")
    print(f"block     : {block}")
    print(f"staged    : {json_path.relative_to(REPO_ROOT)}")
    print(f"manifest  : {manifest.relative_to(REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
