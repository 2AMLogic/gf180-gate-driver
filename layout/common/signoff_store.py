#!/usr/bin/env python3
"""Send storable ``layout/`` signoff outputs through the fleet artifact store (issue #348).

The ``layout/{drc,lvs,erc}`` runners and negative controls used to commit every
byte they wrote under ``layout/<tool>/reports/``. Most of those bytes are
write-only: nothing in the tree reads them back. They now go to the artifact
store through ``sim/harness/evidence_store.py`` (``klt artifact put``, the same
writer ``sim/`` uses since #333) and git keeps one manifest per run,
``manifests/artifacts/<bench>-<record-id>.manifest.json``.

Which kinds stay in git is a decision, not a default (``layout/README.md``,
"Stored vs committed signoff outputs"):

* **committed**: the ``drc.json`` / ``lvs.json`` / ``erc.json`` envelopes of a
  block's own run, which ``verification/signoff/check_tier_report.py`` opens by
  path from the tree. The runners write these exactly as before, but only
  *after* the store succeeded.
* **stored**: everything else a run writes (text twins, request records,
  per-run extracted netlists, extraction JSON, negative-control output).

A runner stages the stored kinds under ``layout/build/evidence/<bench>/<rid>/``
(git-ignored) laid out as they would sit under ``reports/``, calls
:func:`store_or_exit`, and only then writes the committed envelope.

**Fail closed**, as in ``evidence_store``: no broker, no ``klt artifact``, a
put that fails, a manifest that does not match the bytes -- all raise
``StoreError`` here, the runner exits ``EXIT_NOT_STORED`` and nothing is
committed. There is no fallback that commits the bytes instead. The staged
bytes stay in the scratch tree, which is also where a deliberate *promotion*
copies a file from when an extraction becomes an input (a DUT header or a CI
step names it): copy it to ``reports/`` under the same name and commit it.
"""

from __future__ import annotations

import datetime as _dt
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "sim"))

from harness import evidence_store as es  # noqa: E402
from harness.record_id import format_record_id  # noqa: E402

StoreError = es.StoreError
EXIT_NOT_STORED = es.EXIT_NOT_STORED
preflight_or_exit = es.preflight_or_exit
STAGE_ROOT = Path("layout") / "build" / "evidence"


def stage_dir(repo_root: Path, bench: str, rid: str) -> Path:
    """Fresh git-ignored scratch dir for one run (``layout/build/`` is ignored)."""
    return es.stage_dir(repo_root, bench, rid, root=STAGE_ROOT)


def _short_sha(repo_root: Path) -> str:
    """The current commit's short (7-char) sha, or ``"unknown"`` if git fails."""
    out = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=False,
    )
    commit = out.stdout.strip()
    return commit[:7] if commit else "unknown"


def new_record_id(repo_root: Path, bench: str, reports_dir: Path,
                  when: _dt.datetime | None = None, sha: str | None = None) -> str:
    """First record id that no report, manifest or stage dir claims.

    The report probe is over ``<record-id>.*`` rather than one hardcoded
    suffix, so it holds however many file extensions a caller writes. A run
    whose outputs are all stored leaves nothing in ``reports_dir``, hence the
    manifest and stage checks.
    """
    when = when or _dt.datetime.now(_dt.timezone.utc)
    sha = sha or _short_sha(repo_root)
    while True:
        rid = format_record_id(short_sha=sha, when=when)
        if (next(reports_dir.glob(f"{rid}.*"), None) is None
                and not es.manifest_path(repo_root, bench, rid).exists()
                and not (repo_root / STAGE_ROOT / bench / rid).exists()):
            return rid
        when += _dt.timedelta(seconds=1)


def store(stage: Path, *, repo_root: Path, bench: str, rid: str,
          reports_dir: Path, put=None) -> Path:
    """Put every staged file and install the run's manifest; return its path.

    ``reports_dir`` is the logical destination of the staged files. Each
    manifest ``name`` joins its path relative to ``repo_root`` (e.g.
    ``layout/lvs/reports/<block>``) with the file's path relative to ``stage``.
    Raises :class:`StoreError` on storage failure, with nothing installed.

    The refuse-if-exists / put / install-manifest core is
    :func:`evidence_store.store_manifest_only` -- the same code ``store_files``
    runs, so "fail closed, as in ``evidence_store``" is a call here and cannot
    drift from it. There is no ``also_refuse``: a signoff run commits only the
    manifest, so the manifest is the only path to guard.
    """
    files = es.stage_files(stage, str(reports_dir.relative_to(repo_root)))
    mpath, _manifest, _empty = es.store_manifest_only(
        files, repo_root=repo_root, bench=bench, rid=rid, put=put)
    return mpath


def store_or_exit(stage: Path, *, repo_root: Path, bench: str, rid: str,
                  reports_dir: Path, put=None) -> Path:
    """:func:`store`, but a failure reports and exits ``EXIT_NOT_STORED``."""
    try:
        return store(stage, repo_root=repo_root, bench=bench, rid=rid,
                     reports_dir=reports_dir, put=put)
    except StoreError as exc:
        print(es.not_stored_message(exc, stage, subject="SIGNOFF OUTPUT"), file=sys.stderr)
        raise SystemExit(EXIT_NOT_STORED) from None


def store_report(report, *, stage: Path, repo_root: Path, bench: str, rid: str,
                 reports_dir: Path, suffix: str, store_envelope: bool = False,
                 put=None) -> tuple[Path, Path]:
    """Stage a klt report's text twin, store it, and place its JSON envelope.

    Returns ``(manifest, json_path)``. The fail-closed ordering lives here once:

    * ``store_envelope=True`` (negative controls, ``--store-envelope``): the JSON
      is staged next to the text twin *before* :func:`store_or_exit`, so both are
      stored and ``reports_dir`` is never touched.
    * ``store_envelope=False``: only the text twin is stored; the committed JSON
      envelope is written under ``reports_dir`` strictly *after* the store
      succeeded, so a failed store (``EXIT_NOT_STORED``) commits nothing.
    """
    (stage / f"{rid}.{suffix}.txt").write_text(report.text)
    json_path = (stage if store_envelope else reports_dir) / f"{rid}.{suffix}.json"
    if store_envelope:
        json_path.write_text(report.json)
    manifest = store_or_exit(
        stage, repo_root=repo_root, bench=bench, rid=rid,
        reports_dir=reports_dir, put=put,
    )
    if not store_envelope:
        reports_dir.mkdir(parents=True, exist_ok=True)
        json_path.write_text(report.json)
    return manifest, json_path
