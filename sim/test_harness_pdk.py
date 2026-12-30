#!/usr/bin/env python3
"""PDK discovery validates candidates through ``Pdk.model_lib``.

Filesystem fixtures only: no PDK installation, ngspice or klt needed.
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))

from harness import pdk  # noqa: E402

ALTERNATE = "alternate-models.ngspice"


class DiscoveryFollowsModelLib(unittest.TestCase):
    """Move the property to another file; every discovery route must follow."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.variant_dir = self.root / pdk.DEFAULT_VARIANT
        self.variant_dir.mkdir()
        (self.variant_dir / ALTERNATE).touch()

        for patcher in (
            patch.object(
                pdk.Pdk, "model_lib", property(lambda self: self.path / ALTERNATE)
            ),
            patch.object(pdk, "BUILTIN_SEARCH_ROOTS", ()),
            patch.object(pdk, "_load_config", lambda: {}),
            patch.dict(os.environ, clear=True),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def assert_found(self, source):
        found = pdk.find_pdk()
        self.assertEqual(found, pdk.Pdk(self.variant_dir, pdk.DEFAULT_VARIANT, source))

    def test_explicit_path(self):
        os.environ["GF180_PDK_PATH"] = str(self.variant_dir)
        self.assert_found("GF180_PDK_PATH")

    def test_pdk_root(self):
        os.environ["PDK_ROOT"] = str(self.root)
        self.assert_found("PDK_ROOT")

    def test_search_root(self):
        with patch.object(pdk, "BUILTIN_SEARCH_ROOTS", (str(self.root),)):
            self.assert_found(f"search_root:{self.root}")

    def test_explicit_path_diagnostic_keeps_relative_rendering(self):
        os.environ["GF180_PDK_PATH"] = "."
        (self.variant_dir / ALTERNATE).unlink()
        previous = os.getcwd()
        os.chdir(self.variant_dir)
        self.addCleanup(os.chdir, previous)
        with self.assertRaises(pdk.PdkNotFound) as caught:
            pdk.find_pdk()
        self.assertIn(f"(expected ./{ALTERNATE}).", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
