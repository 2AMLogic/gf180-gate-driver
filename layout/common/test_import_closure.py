#!/usr/bin/env python3
"""Unit tests for ``import_closure.common_import_closure``.

Stdlib-only, no ``klt``, no PDK: pins the one import walk that both halves
of the layout provenance chain share since issue #966 -- the generator's
``generator_deps`` writer and ``check_layout_provenance.py`` each call this
module, so a rule pinned here reaches both. The contract: the transitive
closure of a generator's absolute imports that resolve to a
``common/<name>.py`` beside it, module name -> path, sorted by module name.
Everything else on an import line -- stdlib and third-party names, relative
imports, a dotted name without a local top-level file -- contributes
nothing; a file that does not parse contributes no imports without dropping
out of the closure it was already reached through; and no file is parsed
twice.
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import import_closure  # noqa: E402  (path set above)


def tree(tmp: str, files: dict[str, str]) -> Path:
    """Write ``files`` (paths relative to the scratch root) under ``tmp``."""
    root = Path(tmp)
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


class CommonImportClosure(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name).resolve()

    def closure(self, generator: str | Path) -> dict[str, Path]:
        return import_closure.common_import_closure(generator)

    def test_closure_is_transitive_and_sorted_by_module(self):
        # zeta is reached only through the generator, alpha only through
        # zeta; `unused` sits beside them unimported.
        tree(
            self._tmp.name,
            {
                "gen.py": "import argparse\nimport zeta\nfrom alpha import thing\n",
                "common/zeta.py": "import json\nimport alpha\n",
                "common/alpha.py": "import os\n",
                "common/unused.py": "pass\n",
            },
        )
        closure = self.closure(self.root / "gen.py")
        self.assertEqual(list(closure), ["alpha", "zeta"])
        self.assertEqual(closure["alpha"], self.root / "common" / "alpha.py")
        self.assertEqual(closure["zeta"], self.root / "common" / "zeta.py")

    def test_non_local_and_relative_imports_contribute_nothing(self):
        tree(
            self._tmp.name,
            {
                "gen.py": (
                    "import os\n"
                    "import json.decoder\n"
                    "import third_party.tool\n"
                    "from missing import thing\n"
                    "from . import sibling\n"
                    "from .mod import name\n"
                ),
                "common/sibling.py": "pass\n",
            },
        )
        self.assertEqual(self.closure(self.root / "gen.py"), {})

    def test_dotted_import_resolves_by_its_top_level_name(self):
        tree(self._tmp.name, {"gen.py": "import pkg.sub\n", "common/pkg.py": "pass\n"})
        closure = self.closure(self.root / "gen.py")
        self.assertEqual(list(closure), ["pkg"])

    def test_accepts_a_str_and_resolves_common_beside_the_target(self):
        # The writer hands over an os.path string; ``common/`` is the one
        # beside *that* file, wherever the target sits.
        tree(
            self._tmp.name,
            {
                "deep/gen.py": "import helper\n",
                "deep/common/helper.py": "pass\n",
                "common/helper.py": "pass\n",
            },
        )
        target = os.path.join(str(self.root), "deep", "gen.py")
        closure = self.closure(target)
        self.assertEqual(closure, {"helper": self.root / "deep" / "common" / "helper.py"})

    def test_unparseable_dependency_stays_reached_but_contributes_no_imports(self):
        tree(
            self._tmp.name,
            {
                "gen.py": "import broken\n",
                "common/broken.py": "def (:\nimport reached\n",
                "common/reached.py": "pass\n",
            },
        )
        self.assertEqual(list(self.closure(self.root / "gen.py")), ["broken"])

    def test_unreadable_or_unparseable_generator_yields_nothing(self):
        tree(
            self._tmp.name,
            {"gen.py": "def (:\n", "common/x.py": "pass\n"},
        )
        self.assertEqual(self.closure(self.root / "gen.py"), {})
        self.assertEqual(self.closure(self.root / "absent.py"), {})

    def test_no_file_is_parsed_twice(self):
        # gen -> {left, right}, left -> right, right -> leaf: four files,
        # four parses, however many routes reach a module.
        tree(
            self._tmp.name,
            {
                "gen.py": "import left\nimport right\n",
                "common/left.py": "import right\n",
                "common/right.py": "import leaf\n",
                "common/leaf.py": "pass\n",
            },
        )
        real_parse = import_closure.ast.parse
        with mock.patch.object(
            import_closure.ast, "parse", wraps=real_parse
        ) as parse:
            self.closure(self.root / "gen.py")
        self.assertEqual(parse.call_count, 4)


if __name__ == "__main__":
    unittest.main()
