"""Filesystem regressions for testbench selection in run_corners and the loader."""

from __future__ import annotations

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import patch

from harness import cli, testbench


class ManifestLookupTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(temp.name)
        self.sim = Path.cwd() / "sim"
        sim_dir = patch.object(cli, "SIM_DIR", self.sim)
        sim_dir.start()
        self.addCleanup(sim_dir.stop)

    def manifest(self, directory):
        directory.mkdir(parents=True)
        path = directory / "tb.json"
        manifest = {
            "netlist": "bench.spice",
            "dut": "dut.spice",
            "measure": {"v": "v(out)"},
        }
        path.write_text(json.dumps(manifest))
        (directory / "bench.spice").touch()
        (directory / "dut.spice").touch()
        return path

    def cli_error(self, argument):
        stderr = io.StringIO()
        pdk = patch.object(cli, "find_pdk", side_effect=cli.PdkNotFound("PDK stub"))
        with redirect_stderr(stderr), pdk:
            self.assertEqual(cli.main([str(argument)]), cli.EXIT_ENVIRONMENT)
        return stderr.getvalue().strip()

    def test_provenance_class_uses_the_recorded_dut_path(self):
        tb = testbench.load(self.manifest(Path("drive")))
        # Model a symlink switching from an external frozen copy to a layout.
        frozen = Path.cwd() / "frozen" / "dut.spice"
        targets = (frozen, self.sim / "layout" / "extracted.spice")
        with patch.object(testbench, "REPO_ROOT", self.sim):
            with patch.object(Path, "resolve", autospec=True, side_effect=targets) as resolve:
                record = tb.provenance()
        self.assertEqual(record["dut"], str(frozen))
        self.assertEqual(record["dut_provenance_class"], "frozen schematic")
        resolve.assert_called_once_with(tb.dut)

    def test_local_nested_match_owns_loading_errors(self):
        flat = self.manifest(Path("drive"))
        nested = self.manifest(flat.parent / "testbench")
        self.manifest(self.sim / "drive" / "testbench")
        for candidate in (flat.parent, flat, nested.parent, nested):
            with self.subTest(candidate=candidate):
                self.assertEqual(
                    testbench.load(candidate).directory, nested.parent.resolve()
                )
        for fragment in ("bench.spice", "dut.spice"):
            with self.subTest(fragment=fragment):
                path = nested.with_name(fragment)
                path.unlink()
                self.assertIn(str(path.absolute()), self.cli_error("drive"))
                path.touch()
        nested.write_text("invalid JSON")
        self.assertIn("Expecting value", self.cli_error("drive"))

    def test_directory_and_explicit_manifest_symlinks_use_their_own_bases(self):
        target = self.manifest(Path("source"))
        directory = Path("drive/testbench")
        directory.mkdir(parents=True)
        link = directory / "tb.json"
        link.symlink_to(target.resolve())
        for candidate in (directory.parent, directory):
            with self.subTest(candidate=candidate):
                self.assertIn(
                    str(directory.absolute() / "bench.spice"), self.cli_error(candidate)
                )
        explicit = testbench.load(link)
        self.assertEqual(explicit.netlist, target.resolve().with_name("bench.spice"))
        self.assertEqual(explicit.dut, target.resolve().with_name("dut.spice"))
        self.assertEqual(self.cli_error(link), "error: PDK stub")

    def test_cli_and_direct_load_keep_their_explicit_symlink_name_rules(self):
        target = self.manifest(Path("source"))
        alias = Path("alias.json")
        alias.symlink_to(target.resolve())
        self.assertEqual(testbench.load(alias).directory, target.resolve().parent)
        self.assertIn("no experiment 'alias.json'", self.cli_error(alias))

        renamed = target.rename(target.with_name("data.json"))
        Path("tb.json").symlink_to(renamed.resolve())
        self.manifest(self.sim / "tb.json" / "testbench")
        self.assertEqual(
            self.cli_error("tb.json"), f"error: no tb.json in {renamed.resolve()}"
        )


if __name__ == "__main__":
    unittest.main()
