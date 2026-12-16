#!/usr/bin/env python3
"""Shared ``layout/common/`` import walk for the layout provenance chain.

The generator's provenance writer (``gen_gate_driver_core.py``, the
``generator_deps`` block, issue #528) and the freshness checker
(``check_layout_provenance.py``) both need the same answer to one question:
which ``layout/common/`` modules does the generator's execution read? Until
issue #966 each carried its own AST traversal over the same rule, so a change
to what the pinned closure means had to be made twice, and nothing tied the
two copies together. :func:`common_import_closure` below is the one
implementation; the writer records what it returns (repository-relative path
and sha256 per module) and the checker re-derives the same closure from the
live tree and compares it with the record.

Stdlib only, and it reads source -- it never imports or executes the files it
walks, so the checker runs on the PDK-free signoff runner however heavy the
generator's own imports are.

Usage from an entry point::

    REPO_ROOT = Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(REPO_ROOT / "layout" / "common"))

    import import_closure  # noqa: E402

    closure = import_closure.common_import_closure(generator_path)
    # -> {"klt_env": Path(".../layout/common/klt_env.py"), ...}, sorted by name
"""

from __future__ import annotations

import ast
from pathlib import Path


def common_import_closure(generator_path: str | Path) -> dict[str, Path]:
    """The ``layout/common/`` import closure of ``generator_path``.

    Absolute ``import X`` / ``from X import ...`` statements are kept when a
    ``common/X.py`` exists beside ``generator_path``, and those files' own
    imports are walked the same way (``klt_report`` imports ``klt_env``), so
    the result is the transitive closure of local modules the generator's
    execution reads: module name -> path, sorted by module name. A file that
    does not parse contributes no imports; that cannot hide a drift, because
    the generator's own bytes are pinned by the ``generator`` block and a
    dependency's by its ``generator_deps`` entry.

    This module is itself in the closure once the generator imports it, so
    its bytes are pinned like any other dependency's.
    """
    generator = Path(generator_path)
    common = generator.parent / "common"
    closure: dict[str, Path] = {}
    pending = [generator]
    seen: set[Path] = set()
    while pending:
        current = pending.pop()
        if current in seen:
            continue
        seen.add(current)
        try:
            tree = ast.parse(current.read_text(encoding="utf-8"))
        except (OSError, SyntaxError, ValueError):
            continue
        names: list[str] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                names.append(node.module)
        for name in names:
            top = name.split(".")[0]
            candidate = common / f"{top}.py"
            if top not in closure and candidate.is_file():
                closure[top] = candidate
                pending.append(candidate)
    return dict(sorted(closure.items()))
