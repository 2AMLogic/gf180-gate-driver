#!/usr/bin/env python3
"""Reproducible, append-only ``klt drc`` invocation for ``layout/``.

Runs ``klt drc <gds> --deck gf180mcu`` and writes the JSON output under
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

**The PDK's own runset is opt-in** (``--engine klayout`` / ``--engine both``).
The default run is the curated deck, and the default invocation is exactly
``klt drc <gds> --deck <deck>``: the committed verdict and the deck negative
control depend on it. ``--engine both`` runs the curated deck and the PDK's
native DRC runset on the same stream; ``--engine klayout`` runs the native
runset alone (and is the only engine ``--repeat N`` applies to). Both are one
``klt drc`` invocation per record (``--format text -o <scratch.json>``), so
the committed JSON and the stored text twin are the same run -- with
``--repeat N``, N runset runs, not 2N. Either one:

* needs ``--pdk <variant>`` -- the PDK whose runset ran is named by the
  command, never inherited from ``$PDK``;
* takes every runset option as an explicit ``--deck-var NAME=VALUE``, which
  ``klt`` records under ``provenance.deck.options``. The gf180mcu runset's
  ``threads`` defaults to the host's core count, so pass ``threads=<n>`` both
  to keep the record host-independent and to stay inside a shared host's
  budget;
* is passed ``--portable-paths``, so the committed envelope carries no host
  paths (the KLayout binary is still identified by its sha256);
* is recorded as ``<record-id>.drc-<engine>.json``, apart from a curated
  verdict's ``<record-id>.drc.json``. It is evidence about the layout under
  the PDK's rules; it is not the signoff citation
  (``verification/signoff/README.md``, item 3).

Options the curated engine would silently ignore (``--pdk``, ``--deck-var``,
``--repeat``) are refused without a native engine, and a cross-check whose
native half did not run is not stored.

Usage (from the repo root):

    python3 layout/drc/run_drc.py layout/gate_driver_core.gds

    # explicit fixture name / deck / klt, if ever needed:
    python3 layout/drc/run_drc.py <path/to.gds> --fixture <name> \\
        --deck gf180mcu --klt /path/to/klt

    # curated deck and the PDK's own runset, side by side:
    python3 layout/drc/run_drc.py layout/gate_driver_core.gds \\
        --engine both --pdk gf180mcuD --deck-var threads=2
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import NamedTuple

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "layout" / "common"))

import klt_env  # noqa: E402
import klt_report  # noqa: E402
import signoff_store  # noqa: E402

REPORTS_ROOT = Path(__file__).resolve().parent / "reports"

#: ``klt drc --engine`` values. ``curated`` is the default and the only one the
#: signoff citation is produced with; the other two run the PDK's own runset.
ENGINES = ("curated", "klayout", "both")
CURATED = "curated"

#: ``klt drc``'s success contract per engine. 0 clean and 3 violations are
#: successful runs everywhere. Native runs also accept 4 for diagnostics:
#: ``coverage_unknown`` means rule execution could not be established, and
#: ``not_checked`` records known zero checked work.
CURATED_OK_CODES = (0, 3)
NATIVE_OK_CODES = (0, 3, 4)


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
    parser.add_argument(
        "--engine",
        choices=ENGINES,
        default=CURATED,
        help="'curated' (default): the curated deck alone. 'both': the curated "
        "deck and the PDK's own runset, cross-checked. 'klayout': the PDK's own "
        "runset alone. The last two need --pdk",
    )
    parser.add_argument(
        "--pdk",
        help="PDK variant whose native runset to run, e.g. gf180mcuD "
        "(--engine klayout/both only, and required there)",
    )
    parser.add_argument(
        "--deck-var",
        action="append",
        default=[],
        metavar="NAME=VALUE",
        dest="deck_vars",
        help="runset option passed to the native deck, repeatable "
        "(--engine klayout/both only), e.g. --deck-var threads=2",
    )
    parser.add_argument(
        "--repeat",
        type=int,
        metavar="N",
        help="run the native deck N times and record whether the marker set "
        "was stable (--engine klayout only)",
    )
    return parser


def check_engine_args(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    """Refuse option combinations that would not do what the record claims.

    ``klt drc`` silently ignores native-engine options under the curated
    engine, and resolves a missing ``--pdk`` from ``$PDK``. A record whose
    command line names an option that had no effect, or leaves the PDK to the
    environment, is not reproducible from that command line -- so both are
    usage errors here (argparse exit 2), before ``klt`` runs.
    """
    native = args.engine != CURATED
    if native and not args.pdk:
        parser.error(
            f"--engine {args.engine} needs --pdk <variant>: the report must name "
            "the PDK whose runset ran"
        )
    if not native:
        for flag, value in (("--pdk", args.pdk), ("--deck-var", args.deck_vars),
                            ("--repeat", args.repeat)):
            if value:
                parser.error(
                    f"{flag} only affects the PDK-native runset; add --engine "
                    "klayout or --engine both (the curated engine ignores it)"
                )
    if args.repeat is not None and args.engine != "klayout":
        parser.error("--repeat needs --engine klayout")
    for entry in args.deck_vars:
        name, sep, _value = entry.partition("=")
        if not sep or not name.strip():
            parser.error(f"--deck-var takes NAME=VALUE, got {entry!r}")


def drc_argv(
    klt: str,
    gds_rel: Path,
    *,
    deck: str,
    engine: str = CURATED,
    pdk: str | None = None,
    deck_vars: Sequence[str] = (),
    repeat: int | None = None,
) -> list[str]:
    """The ``klt drc`` command for one run, without ``--format``.

    The curated command is exactly ``klt drc <gds> --deck <deck>``. A native
    engine appends its own options in a fixed order, so two runs with the same
    arguments issue the same command.
    """
    argv = [klt, "drc", str(gds_rel)]
    if engine != "klayout":  # klt ignores --deck for --engine klayout
        argv += ["--deck", deck]
    if engine == CURATED:
        return argv
    argv += ["--engine", engine, "--pdk", str(pdk)]
    for entry in deck_vars:
        argv += ["--deck-var", entry]
    if repeat is not None:
        argv += ["--repeat", str(repeat)]
    argv.append("--portable-paths")
    return argv


def _engine_line(report: dict) -> str:
    """``<status>, <n> violations in <k> rule ids`` for one engine's report."""
    return (
        f"{report['status']}, {report['violation_count']} violations in "
        f"{len(report.get('rule_counts', {}))} rule ids"
    )


def summary_lines(engine: str, payload: dict) -> list[str]:
    """The status part of the run summary (between ``fixture`` and the paths)."""
    if engine == CURATED:
        return [
            f"status         : {payload['status']}",
            f"violation_count: {payload['violation_count']}",
        ]
    lines = [f"engine         : {engine}", f"status         : {payload['status']}"]
    if engine == "both":
        lines += [
            f"curated        : {_engine_line(payload['reports']['curated'])}",
            f"native         : {_engine_line(payload['reports']['native'])}",
            f"comparison     : {payload['comparison']['state']}",
        ]
    else:
        lines.append(f"native         : {_engine_line(payload)}")
    return lines


def _run_single_invocation(argv: Sequence[str]) -> klt_report.KltReport:
    """Capture the JSON file and text stdout from one native ``klt drc`` run.

    ``--format text`` goes to stdout while ``-o`` writes the same run's
    envelope, so the committed JSON and the stored text twin are one
    measurement. :func:`klt_report.run_klt_report` would run the runset twice
    and check each leg on its own, which lets a JSON leg of ``3`` (violations)
    pair with a text leg that exited with ``4``. That text could report
    ``coverage_unknown`` (rule execution could not be established) or
    ``not_checked`` (known zero checked work).
    """
    try:
        with tempfile.TemporaryDirectory(prefix="klt-drc-") as output_dir:
            json_path = Path(output_dir) / "native.json"
            proc = klt_report.run_klt(
                REPO_ROOT, [*argv, "--format", "text", "-o", str(json_path)],
                ok_codes=NATIVE_OK_CODES,
            )
            envelope = json_path.read_text(encoding="utf-8")
            payload = json.loads(envelope)
            if not proc.stdout.strip():
                raise ValueError("empty text report")
    except (OSError, ValueError) as exc:
        print(f"error: could not capture both klt DRC reports: {exc}; nothing was stored",
              file=sys.stderr)
        raise klt_report.KltRunError("drc") from exc
    return klt_report.KltReport(json=envelope, text=proc.stdout, payload=payload)


def run_drc(
    klt: str,
    gds_path: Path,
    *,
    fixture: str | None = None,
    deck: str = "gf180mcu",
    store_envelope: bool = False,
    engine: str = CURATED,
    pdk: str | None = None,
    deck_vars: Sequence[str] = (),
    repeat: int | None = None,
) -> DrcRecord:
    """Run ``klt drc`` with the resolved binary ``klt`` on ``gds_path``, store
    the report, print the summary and return what was stored.

    ``gds_path`` is an existing file under the repo root. ``fixture``,
    ``deck`` and ``store_envelope`` are the CLI's flags: the report
    subdirectory (default: the GDS stem), the deck, and whether the JSON
    envelope is stored rather than committed (``--store-envelope``).
    ``engine``, ``pdk``, ``deck_vars`` and ``repeat`` select the PDK's own
    runset (module docstring); their defaults are the curated run. A native
    engine is captured by :func:`_run_single_invocation`; the curated run
    keeps ``klt_report.run_klt_report``, which the deck negative control
    stubs.

    Raises :class:`klt_report.KltRunError` when ``klt drc`` exits outside its
    success contract (0 clean, 3 violations; a native engine adds 4), when a
    native run cannot produce both formats from its one invocation, or when
    an ``--engine both`` run comes back without a native report. A report
    that cannot be stored exits ``EXIT_NOT_STORED`` before the summary or the
    return, so nothing is summarized or graded that was not stored
    (``signoff_store``, fail closed).
    """
    fixture = fixture or gds_path.stem
    reports_dir = REPORTS_ROOT / fixture
    bench = f"layout-drc-{fixture}"
    record_id = signoff_store.new_record_id(REPO_ROOT, bench, reports_dir)

    # Relative path from the repo root, so the committed report's "file"
    # field is reproducible regardless of invocation cwd.
    gds_rel = gds_path.relative_to(REPO_ROOT)

    native = engine != CURATED
    argv = drc_argv(
        klt, gds_rel, deck=deck, engine=engine, pdk=pdk,
        deck_vars=deck_vars, repeat=repeat,
    )
    if native:
        report = _run_single_invocation(argv)
    else:
        report = klt_report.run_klt_report(REPO_ROOT, argv, ok_codes=CURATED_OK_CODES)
    payload = report.payload

    # `klt drc --engine both` still answers (status not_checked, exit 4) when
    # the native deck could not run. That is half of what was asked for, so it
    # is not stored as if it were the cross-check.
    if engine == "both" and payload["reports"].get("native") is None:
        state = payload.get("comparison", {}).get("state")
        print(
            f"error: klt drc --engine both returned no native report "
            f"(comparison.state {state!r}); nothing was stored",
            file=sys.stderr,
        )
        raise klt_report.KltRunError("drc")

    # The text twin is stored. The json envelope is what the tier report (or,
    # for a native run, the triage note) cites from the tree, so it is
    # committed -- but only after the store succeeded.
    stage = signoff_store.stage_dir(REPO_ROOT, bench, record_id)
    manifest, json_path = signoff_store.store_report(
        report, stage=stage, repo_root=REPO_ROOT, bench=bench, rid=record_id,
        reports_dir=reports_dir, suffix=f"drc-{engine}" if native else "drc",
        store_envelope=store_envelope,
    )

    print(f"record id      : {record_id}")
    print(f"fixture        : {fixture}")
    for line in summary_lines(engine, payload):
        print(line)
    print(f"report (json)  : {json_path.relative_to(REPO_ROOT)}")
    print(f"manifest       : {manifest.relative_to(REPO_ROOT)}")
    return DrcRecord(record_id, fixture, manifest, json_path, payload)


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    check_engine_args(parser, args)

    klt = klt_env.require_klt(args.klt)
    signoff_store.preflight_or_exit(REPO_ROOT)

    gds_path = klt_env.resolve_existing(args.gds)

    try:
        run_drc(
            klt, gds_path, fixture=args.fixture, deck=args.deck,
            store_envelope=args.store_envelope, engine=args.engine, pdk=args.pdk,
            deck_vars=args.deck_vars, repeat=args.repeat,
        )
    except klt_report.KltRunError:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
