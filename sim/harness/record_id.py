"""The append-only evidence ``<record-id>`` format shared by ``sim/`` and ``layout/``.

Stdlib only, so ``layout/`` can use it without loading the simulation runners.
"""

from __future__ import annotations

import datetime as _dt


def format_record_id(short_sha: str, when: _dt.datetime) -> str:
    """``<YYYYMMDD>-<HHMMSS>-<short-git-sha>`` -- see ``sim/README.md``.

    The git sha is the *only* provenance carried in the id; a dirty tree is
    reported inside the record body instead, so the id keeps the exact shape
    the ratified convention specifies. Says nothing about whether the id is
    free: each writer's allocator checks for collisions itself.
    """
    return f"{when.strftime('%Y%m%d-%H%M%S')}-{short_sha}"
