#!/usr/bin/env python3
"""The lockout-hold generator's body and requests, read from what it writes.

Stdlib-only, no ``klt``, no PDK, no ngspice. The generator writes into the
directory it is handed, so nothing under ``sim/`` is written here.
"""

from __future__ import annotations

import json
import pathlib
import re
import shutil
import sys
import tempfile
import unittest
from decimal import Decimal
from unittest import mock

SIM = pathlib.Path(__file__).resolve().parent
KLT = pathlib.Path("gate-driver-core-drive-with-uvlo") / "klt"
SCRIPT = KLT / "gen_lockout_hold_requests.py"
BODY = "body-lockout-hold.spice"
PULSE = re.compile(
    r"^vpls pls 0 pulse\(0 1 (\d+)n (\d+)n (\d+)n (\d+)n (\d+)n\)$", re.MULTILINE
)
WINDOW = re.compile(r"\.meas tran (\w+)_([hl])\d_\w AVG \S+ FROM=(\d+)n TO=(\d+)n")
# The hold width as the header and then the stimulus comment state it.
HOLD_US = re.compile(
    r"^\* (?:below\. Its IN pulse is replaced by a|IN held high for) (\S+) us\b",
    re.MULTILINE,
)
# The files the documented replay submits, each with the points it carries:
# process, temperature in C, logic rail in V, drive rails in V.
REPLAY = {
    "request-ss-cold-low.json": ("ss", -40.0, 2.97, (4.5,)),
    "request-tt-room.json": ("tt", 27.0, 3.3, (2.0, 5.0)),
}

sys.path.insert(0, str(SIM))
from gen_requests_testlib import _load_by_path, run_output_generator  # noqa: E402
from harness import klt_lockout_hold as bench  # noqa: E402
from harness.corners import CORNERS  # noqa: E402
from harness.schematic_deck import (  # noqa: E402
    DUT_INCLUDE,
    SWITCH_INCLUDE,
    cards,
    include_target,
    relocated_source_lines,
)


def derived_exprs(request: dict) -> list[str]:
    return [row["expr"] for row in request["measurements"]]


class LockoutHoldRequests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls._tmp.cleanup)
        cls.out = pathlib.Path(cls._tmp.name) / "out"
        run = run_output_generator(SIM, SCRIPT, cls.out)
        assert run.returncode == 0, run.stderr
        cls.body = (cls.out / BODY).read_text()
        cls.requests = {
            path.name: json.loads(path.read_text())
            for path in sorted(cls.out.glob("request-*.json"))
        }

    def test_body_is_the_schematic_deck_with_only_its_stimulus_swapped(self) -> None:
        def circuit(deck: str) -> list[str]:
            return [
                card
                for card in cards(deck)
                if include_target(card) is None
                and not card.startswith(("vpls ", "vhold ", "bin IN "))
            ]

        schematic = (SIM / KLT / "body.spice").read_text()
        self.assertEqual(circuit(self.body), circuit(schematic))
        self.assertEqual(
            [
                card
                for card in cards(self.body)
                if card.startswith(("vhold ", "bin IN "))
            ],
            [
                "vhold hold 0 dc 0",
                "bin IN GND_LOGIC V='v(VDD_LOGIC)*(v(pls)+v(hold))'",
            ],
        )

    def test_body_includes_resolve_to_the_committed_switch_deck_and_dut(self) -> None:
        included = [
            (self.out / target.strip('"')).resolve()
            for target in map(include_target, cards(self.body))
            if target is not None
        ]
        self.assertEqual(
            included,
            [
                (SIM / KLT / "design.ngspice").resolve(),
                (SIM.parent / "design/netlist/gate_driver_core.spice").resolve(),
            ],
        )

    def test_requests_are_the_two_locked_cases_and_the_released_control(self) -> None:
        self.assertEqual(set(self.requests), set(REPLAY))
        for name, (process, temperature, logic, drives) in REPLAY.items():
            with self.subTest(request=name):
                request = self.requests[name]
                self.assertEqual(request["netlist"], BODY)
                axes = request["corners"]
                self.assertEqual(set(axes), {"process", "temperature_c", "supply_v"})
                self.assertEqual(
                    axes["process"],
                    [{"name": process, "sections": list(CORNERS[process].sections)}],
                )
                self.assertEqual(axes["temperature_c"], [temperature])
                supply = axes["supply_v"]
                self.assertEqual(set(supply), {"vsup_logic", "vsup_drv"})
                # One logic voltage per file, so only the drive rails may reorder.
                self.assertEqual(supply["vsup_logic"], [logic] * len(drives))
                self.assertCountEqual(supply["vsup_drv"], drives)

    def test_windows_are_adjacent_within_each_input_state(self) -> None:
        self.assert_windows(self.out, bench.HOLD_HIGH_NS)

    def test_windows_follow_a_shorter_hold(self) -> None:
        sim = self.stage_generator("short-hold")
        # The pulse and window table are both built when the bench is imported.
        source = sim / "harness/klt_lockout_hold.py"
        width = f"HOLD_HIGH_NS = {bench.HOLD_HIGH_NS}"
        source.write_text(source.read_text().replace(width, "HOLD_HIGH_NS = 4900"))
        out = sim.parent / "out"
        run = run_output_generator(sim, SCRIPT, out)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assert_windows(out, 4900)

    def assert_windows(self, out: pathlib.Path, high_ns: int) -> None:
        body = (out / BODY).read_text()
        delay, rise, fall, high, _period = map(int, PULSE.search(body).groups())
        self.assertEqual(high, high_ns)
        # Both comments spell the pulse's own width: "5" at 5000n, "4.9" at 4900n.
        self.assertEqual(HOLD_US.findall(body), [str(Decimal(high) / 1000)] * 2)
        high_from, high_to = delay + rise, delay + rise + high
        low_from = high_to + fall
        for name in self.requests:
            request = json.loads((out / name).read_text())
            low, high_op, hold = request["analysis_steps"]
            self.assertEqual(
                [(step["name"], step["alter"]) for step in (low, high_op)],
                [("op_low", {"vhold": 0}), ("op_high", {"vhold": 1})],
            )
            self.assertNotIn("alter", hold)
            self.assertTrue(all(step["reset"] for step in (low, high_op, hold)))
            step_ns, stop_ns = hold["analysis"]["args"].split()
            self.assertEqual(step_ns, "0.1n")
            stop = int(stop_ns.removesuffix("n"))
            windows = {
                (state, int(start), int(end))
                for row in hold["measurements"]
                for _signal, state, start, end in WINDOW.findall(row.get("spice", ""))
            }
            self.assertEqual(len(windows), 7, name)
            previous_end = {}
            for state, start, end in sorted(windows):
                with self.subTest(request=name, state=state, start=start, end=end):
                    if state in previous_end:
                        self.assertEqual(start, previous_end[state])
                    previous_end[state] = end
                    self.assertLess(start, end)
                    if state == "h":
                        self.assertGreater(start, high_from)
                        self.assertLessEqual(end, high_to)
                    else:
                        self.assertGreater(start, low_from)
                        self.assertLessEqual(end, stop)
            h5_stops = [
                row["spice"].split()[-1] for row in hold["measurements"] if "_h5_" in row["name"]
            ]
            self.assertEqual(h5_stops, [f"TO={high}n"] * 5, name)
            last_low_end = max(end for state, _start, end in windows if state == "l")
            self.assertEqual(last_low_end, stop, name)

    def test_derived_operands_follow_the_last_window_and_operating_point(self) -> None:
        generator = _load_by_path(SIM / SCRIPT, "lockout_hold_requests_for_test")
        operating_point = bench.operating_point

        def renamed_op(name, level):
            return operating_point(f"dc_{name}", level)

        split = {
            "HIGH_WINDOWS": bench.HIGH_WINDOWS[:-1]
            + (("h5", 4000, 4500), ("h6", 4500, 5000)),
            "LOW_WINDOWS": bench.LOW_WINDOWS[:-1]
            + (("l2", 5600, 5800), ("l3", 5800, 6000)),
        }
        out = (pathlib.Path(self._tmp.name) / "split").resolve()
        with mock.patch.multiple(bench, operating_point=renamed_op, **split):
            generator.generate(out)
        for name, request in self.requests.items():
            with self.subTest(request=name):
                self.assertEqual(
                    derived_exprs(request),
                    [
                        "hold.idrv_h5_a - op_high.idrv_a",
                        "hold.idrv_l2_a - op_low.idrv_a",
                    ],
                )
                after = json.loads((out / name).read_text())
                self.assertEqual(
                    derived_exprs(after),
                    [
                        "hold.idrv_h6_a - dc_op_high.idrv_a",
                        "hold.idrv_l3_a - dc_op_low.idrv_a",
                    ],
                )
                _, _, hold = after["analysis_steps"]
                emitted = {row["name"] for row in hold["measurements"]}
                self.assertLessEqual({"idrv_h6_a", "idrv_l3_a"}, emitted)

    def test_requests_do_not_depend_on_the_output_directory(self) -> None:
        other = pathlib.Path(self._tmp.name) / "nested" / "elsewhere"
        self.assertEqual(
            run_output_generator(SIM, SCRIPT, other).returncode, 0
        )
        for name in self.requests:
            self.assertEqual(
                (other / name).read_bytes(), (self.out / name).read_bytes(), name
            )

    def test_relocated_includes_follow_the_source_deck(self) -> None:
        root = pathlib.Path(self._tmp.name) / "moved"
        deck = root / "a" / "b" / "c" / "deck.spice"
        deck.parent.mkdir(parents=True)
        deck.write_text(f'.include "{SWITCH_INCLUDE}"\n.include "{DUT_INCLUDE}"\n')
        self.assertEqual(
            relocated_source_lines(deck, root / "out"),
            [
                '.include "../a/b/c/design.ngspice"',
                '.include "../design/netlist/gate_driver_core.spice"',
                "",
            ],
        )

    def stage_generator(self, name: str) -> pathlib.Path:
        sim = pathlib.Path(self._tmp.name) / name / "sim"
        shutil.copytree(
            SIM / "harness", sim / "harness", ignore=shutil.ignore_patterns("__pycache__")
        )
        (sim / KLT).mkdir(parents=True)
        shutil.copy(SIM / SCRIPT, sim / SCRIPT)
        shutil.copy(SIM / KLT / "body.spice", sim / KLT)
        return sim

    def test_a_moved_stimulus_card_refuses_before_anything_is_written(self) -> None:
        sim = self.stage_generator("edited")
        deck = sim / KLT / "body.spice"
        deck.write_text(deck.read_text().replace("300n 700n", "200n 700n"))
        out = sim.parent / "out"
        run = run_output_generator(sim, SCRIPT, out)
        self.assertEqual(run.returncode, 1)
        self.assertIn("IN pulse", run.stderr)
        self.assertFalse(out.exists())


if __name__ == "__main__":
    unittest.main()
