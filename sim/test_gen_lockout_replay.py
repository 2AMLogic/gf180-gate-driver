"""Regression tests for the December PEX replay generator (issue #1583).

Each test runs the generator on a scratch copy of the committed inputs, with a
synthetic extracted DUT whose digest is pinned in the scratch report.
"""

import builtins
import hashlib
import importlib.util
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SIM = Path(__file__).resolve().parent
ROOT = SIM.parent
PEX = SIM / "gate-driver-core-drive-with-uvlo/klt/pex"

spec = importlib.util.spec_from_file_location(
    "gen_lockout_replay", PEX / "gen_lockout_replay.py"
)
gen = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gen)


class GenLockoutReplayTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        here = root / PEX.relative_to(ROOT)
        self.nominal = here / "request-nominal.json"
        self.body = here / "body.spice"
        self.wrapper = here / "dut.spice"
        self.schematic = root / "design/netlist/gate_driver_core.spice"
        for path in (self.nominal, self.body, self.wrapper, self.schematic):
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / path.relative_to(root), path)
        self.out = root / "out"
        self.extracted = self.out / "extracted/dut.spice"
        self.extracted.parent.mkdir(parents=True)
        self.extracted.write_bytes(b"* synthetic extracted DUT\n")

        report = json.loads(gen.REPORT.read_text())
        report["extraction"]["netlist_sha256"] = (
            "sha256:" + hashlib.sha256(self.extracted.read_bytes()).hexdigest()
        )
        report_path = root / "report.json"
        report_path.write_text(json.dumps(report))
        patcher = mock.patch.multiple(gen, ROOT=root, HERE=here, REPORT=report_path)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_consumed_inputs_are_opened_once(self):
        opened = []
        real_open = io.open

        def recording_open(file, *args, **kwargs):
            opened.append(str(file))
            return real_open(file, *args, **kwargs)

        with mock.patch.object(io, "open", recording_open), mock.patch.object(
            builtins, "open", recording_open
        ):
            gen.generate(self.out)

        self.assertEqual(opened.count(str(self.nominal)), 1)
        self.assertEqual(opened.count(str(self.body)), 1)
        self.assertEqual(
            (self.out / "extracted/body.spice").read_bytes(), self.body.read_bytes()
        )
        self.assertEqual(
            sorted(path.name for path in self.out.glob("request-*.json")),
            [
                "request-extracted-control.json",
                "request-extracted-low.json",
                "request-schematic-control.json",
                "request-schematic-low.json",
            ],
        )

    def test_changed_input_is_refused_before_any_output(self):
        # In check order: with every later input also changed, the earlier
        # one is still the one reported.
        inputs = (
            self.extracted,
            self.nominal,
            self.body,
            self.wrapper,
            self.schematic,
        )
        for path in reversed(inputs):
            with self.subTest(path=path.name):
                path.write_bytes(path.read_bytes() + b"\n")
                actual = hashlib.sha256(path.read_bytes()).hexdigest()
                with self.assertRaises(ValueError) as caught:
                    gen.generate(self.out)
                message = str(caught.exception)
                self.assertTrue(message.startswith(f"{path}: expected "), message)
                self.assertTrue(message.endswith(f", got {actual}"), message)
                self.assertEqual(len(list(self.out.rglob("*"))), 2)


if __name__ == "__main__":
    unittest.main()
