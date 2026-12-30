"""The repo-scoped selection and live-file hashing of a ``klt sim`` envelope's
``environment.netlist_closure`` (issue #887).

A ``klt sim`` report records, under ``environment.netlist_closure``, one
``{"path", "scope", "sha256"}`` entry per netlist file it actually simulated:
the body netlist the request names and every file it ``.include``s. A manifest
pin is graded against the envelope's own recorded
``provenance.input.content_hash`` -- two committed values that still agree
after a netlist has been edited -- so the closure is what ties a committed
report to the netlist bytes it ran against. Two commands re-hash it against
the live tree to guard the T1 item 5 evidence (issue #370):

* ``verification/signoff/check_tier_report.py`` -- the freshness gate behind
  the ``signoff`` CI job, which anchors every manifest citation and, for a
  ``sim`` envelope, every closure file with it;
* ``sim/gate-driver-core-drive-with-uvlo/klt/cold_lockout_regression.py`` --
  the ``report`` half of the three-point cold-lockout replay (issue #807),
  which re-hashes the replay's and the baseline's envelopes before it reads a
  measurement.

Until this module each carried its own copy of the same two steps -- pick the
entries whose ``scope`` is ``repo``, resolve each ``path`` against the repo
root and stream its SHA-256 -- so a change to which files count, or to how a
recorded file is read, had to be made twice, and nothing compared the two.
Both now import this module. What stays with each caller is its own verdict
and diagnostic: the signoff checker reports under the manifest item label and
compares the ``sha256:``-prefixed digests its pins and inventory listings
carry, and the cold-lockout report labels every message with its input slot,
checks each slot's recorded paths against the expected bench, and compares
the bare hex digest the envelope records.

The streaming read itself (:func:`sha256_file_with_size`) also serves the
evidence writer, ``evidence_store``, which needs the byte count as well.

Stdlib-only and import-cheap on purpose: ``hashlib`` to digest and
``pathlib`` to name a file, and nothing from the simulator side (``pdk.py``,
``klt``, ngspice or a located PDK) -- the same boundary ``uvlo_levels.py``,
``uvlo_limits.py`` and ``klt_request.py`` keep, because both consumers run on
the PDK-free CI runner.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

REPO_SCOPE = "repo"


def repo_scoped_entries(envelope: dict[str, Any]) -> list[dict[str, Any]] | None:
    """The repo-scoped closure entries an envelope records, in recorded order.

    ``None`` when the envelope records no ``environment.netlist_closure`` at
    all -- absent, not a list, or empty -- so there is nothing to anchor the
    report to. A closure that is recorded but names no repository file
    returns ``[]``: something was recorded, and only the caller knows whether
    that is the expected bench.
    """
    closure = (envelope.get("environment") or {}).get("netlist_closure")
    if not isinstance(closure, list) or not closure:
        return None
    return [
        entry
        for entry in closure
        if isinstance(entry, dict) and entry.get("scope") == REPO_SCOPE
    ]


def live_file(repo_root: Path, entry: dict[str, Any]) -> Path | None:
    """The live file a repo-scoped entry names under ``repo_root``, or ``None``.

    ``None`` when ``path`` is not a string or names nothing that is a file
    under the repo root. The path is taken as recorded -- joined to the repo
    root, never resolved or searched for -- so an entry is read at the one
    location the envelope names.
    """
    rel = entry.get("path")
    if not isinstance(rel, str):
        return None
    target = repo_root / rel
    return target if target.is_file() else None


def sha256_file_with_size(path: Path) -> tuple[str, int]:
    """Streamed SHA-256 digest of a file's bytes, and how many were read.

    Both come from the same pass, so the count is of the bytes digested.
    The evidence writer (``evidence_store``) checks a manifest against both.
    """
    digest = hashlib.sha256()
    size = 0
    with open(path, "rb") as handle:
        while chunk := handle.read(1 << 20):
            digest.update(chunk)
            size += len(chunk)
    return digest.hexdigest(), size


def sha256_file(path: Path) -> str:
    """Streamed SHA-256 digest of a file's bytes: 64 hex characters, no prefix.

    The form ``netlist_closure[].sha256`` records, so a caller compares the
    result to the recorded value as it is; a caller whose pins carry the
    ``sha256:`` prefix adds it to the result.
    """
    return sha256_file_with_size(path)[0]
