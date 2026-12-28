#!/usr/bin/env python3
"""Shared evidence-id helpers for the ``layout/`` run scripts.

Every ``layout/`` signoff entry point mints its own append-only
``<record-id>``, per the convention ``sim/README.md`` documents for ``sim/``
evidence: ``<YYYYMMDD>-<HHMMSS>-<short-git-sha>``, advancing by one second on a
collision rather than ever overwriting an existing record. This module holds
the format and the git sha lookup; the search for a free id is
``signoff_store.new_record_id``, which knows every place that can claim one.
Originally ported from ``2AMLogic/gf180-bandgap``'s
``layout/common/report_id.py`` (CLAUDE.md: "Harness bootstrap: copy the
sim-harness pattern from 2AMLogic/gf180-bandgap rather than reinventing it"),
and since diverged from it.

Usage from a ``run_*.py`` entry point::

    REPO_ROOT = Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(REPO_ROOT / "layout" / "common"))

    import signoff_store  # noqa: E402

    ...
    record_id = signoff_store.new_record_id(REPO_ROOT, bench, reports_dir)
"""

from __future__ import annotations

import datetime as _dt
import subprocess
from pathlib import Path


def _git(repo_root: Path, *args: str) -> str:
    out = subprocess.run(
        ["git", *args], cwd=repo_root, capture_output=True, text=True, check=False
    )
    return out.stdout.strip()


def short_sha(repo_root: Path) -> str:
    """The current commit's short (7-char) sha, or ``"unknown"`` if git fails."""
    commit = _git(repo_root, "rev-parse", "HEAD")
    return commit[:7] if commit else "unknown"


def format_record_id(when: _dt.datetime, short_sha: str) -> str:
    """``<date>-<time>-<sha>``; says nothing about whether the id is free."""
    return f"{when.strftime('%Y%m%d-%H%M%S')}-{short_sha}"
