#!/usr/bin/env python3
"""The UVLO guaranteed-off closure test is one bench whose grades answer the
false passes recorded on PR #1259 (issue #1387, decision record 0036).

``gate-driver-core-uvlo-closure-test/klt/gen_requests.py`` renders two
staircase decks and emits six requests. The byte comparison in
``test_gen_requests.py`` holds each committed file to the generator's bytes;
this reads what the documents and the decks say, so a deliberate re-pin
cannot move a grade, a stimulus or a window on its own:

* both staircase decks carry a pull-up on OUT from a fixed source, and the
  control deck differs from the DUT's by the one card that holds the clamp
  off, so the negative control is the same driver with a floating output;
* the graded rows are the clamp's own drain current and OUT's voltage, over
  both directions' whole windows, and the current limit is the current the
  pull-up delivers into OUT at OUT's low proxy;
* the DUT and the control carry the same rows and limits: a floating output
  must fail what the pull-down has to pass;
* the rail visits every level from 0 V to the 3.3 V bound going up and coming
  down, every graded window lies inside the stimulus, and the two trip legs
  grade the settled start state and the lockout crossing.
"""

from __future__ import annotations

import json
import pathlib
import re
import sys
import unittest

SIM = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(SIM))

from gen_requests_testlib import (  # noqa: E402
    _load_by_path,
    _load_harness_corners,
    _load_harness_klt_drive,
    _load_harness_uvlo_levels,
    _load_harness_uvlo_limits,
)

CLOSURE_KLT = SIM / "gate-driver-core-uvlo-closure-test" / "klt"
STAIRCASE = "request-closure-staircase.json"
CONTROL = "request-closure-staircase-control.json"
FALLING = "request-closure-trip-falling.json"
RISING = "request-closure-trip-rising.json"
DEMO = {
    "request-closure-demo-ff125c-dut.json": ("ff", 125.0, "body-closure-staircase.spice"),
    "request-closure-demo-ff125c-control.json": (
        "ff",
        125.0,
        "body-closure-staircase-control.spice",
    ),
    "request-closure-demo-tt27c-dut.json": ("tt", 27.0, "body-closure-staircase.spice"),
    "request-closure-demo-tt27c-control.json": (
        "tt",
        27.0,
        "body-closure-staircase-control.spice",
    ),
}
GRADED = (
    "ipd_min_up_a",
    "ipd_min_down_a",
    "out_max_up_v",
    "out_max_down_v",
)
_PWL = re.compile(r"pwl\((.*)\)")
_WINDOW = re.compile(r"FROM=(\S+) TO=(\S+)")
_AT = re.compile(r"AT=(\S+)")
_SCALE = {"n": 1e-9, "u": 1e-6, "m": 1e-3}


def _seconds(literal: str) -> float:
    return float(literal[:-1]) * _SCALE[literal[-1]]


class ClosureTestGradesTheClampNotOnlyTheVoltage(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.gen = _load_by_path(CLOSURE_KLT / "gen_requests.py", "closure_gen_for_test")
        cls.levels = _load_harness_uvlo_levels()
        cls.limits = _load_harness_uvlo_limits()
        cls.corners = _load_harness_corners()
        cls.drive = _load_harness_klt_drive()
        cls.requests = {
            name: json.loads((CLOSURE_KLT / name).read_text())
            for name in (STAIRCASE, CONTROL, FALLING, RISING, *DEMO)
        }
        cls.decks = {
            name: (CLOSURE_KLT / name).read_text()
            for name in (
                "body-closure-staircase.spice",
                "body-closure-staircase-control.spice",
                "body-closure-trip.spice",
            )
        }

    def _rows(self, name: str) -> dict:
        rows = [row["name"] for row in self.requests[name]["measurements"]]
        self.assertEqual(len(rows), len(set(rows)), name)
        return {row["name"]: row for row in self.requests[name]["measurements"]}

    def test_the_control_is_the_dut_deck_and_the_one_card_holding_the_clamp_off(self) -> None:
        dut = self.decks["body-closure-staircase.spice"].splitlines()
        control = self.decks["body-closure-staircase-control.spice"].splitlines()
        self.assertEqual(control[: len(dut)], dut)
        self.assertEqual(
            [line for line in control[len(dut) :] if not line.startswith("*")],
            [self.gen.CONTROL_CARD],
        )
        self.assertIn("vclamphold x3.lockout GND_DRV 0 dc 0", self.gen.CONTROL_CARD)
        self.assertEqual(self.requests[STAIRCASE]["netlist"], "body-closure-staircase.spice")
        self.assertEqual(
            self.requests[CONTROL]["netlist"], "body-closure-staircase-control.spice"
        )

    def test_every_deck_stimulates_out_from_a_source_the_rail_does_not_collapse(self) -> None:
        for name, deck in self.decks.items():
            with self.subTest(deck=name):
                self.assertIn("rpull outpull OUT 100k", deck)
                self.assertIn("vpull outpull 0 dc 5.0", deck)
                self.assertIn(".save @m.x3.xmpd.m0[id]", deck)
                self.assertIn('cload outcap GND_DRV 1n', deck)

    def test_the_current_limit_is_the_pull_up_current_at_out_s_low_proxy(self) -> None:
        self.assertAlmostEqual(
            self.gen.IPD_MIN_A, (5.0 - self.levels.OUT_LOW_V) / 100e3, places=15
        )
        self.assertEqual(self.gen.WINDOW_EDGE_V, self.limits.FALLING_RANGE[0])

    def test_both_staircases_grade_the_clamp_current_and_out_over_whole_windows(self) -> None:
        times = self.gen.staircase_times()
        stop = times["stop"]
        for name in (STAIRCASE, CONTROL):
            rows = self._rows(name)
            with self.subTest(request=name):
                for row in GRADED:
                    self.assertEqual(rows[row].get("spec_row"), "uvlo", row)
                for row in ("ipd_min_up_a", "ipd_min_down_a"):
                    self.assertEqual(rows[row]["limits"], {"min": self.gen.IPD_MIN_A}, row)
                    self.assertIn("MIN @m.x3.xmpd.m0[id]", rows[row]["spice"])
                for row in ("out_max_up_v", "out_max_down_v"):
                    self.assertEqual(rows[row]["limits"], {"max": self.levels.OUT_LOW_V}, row)
                self.assertEqual(
                    rows["ipd_min_up_a"]["spice"],
                    f".meas tran ipd_min_up_a MIN @m.x3.xmpd.m0[id] FROM=500u TO=21.3m",
                )
                self.assertEqual(
                    rows["ipd_min_down_a"]["spice"],
                    f".meas tran ipd_min_down_a MIN @m.x3.xmpd.m0[id] FROM=21.3m TO=41.6m",
                )
                args = self.requests[name]["analysis"]
                self.assertEqual(args["kind"], "tran")
                step, stop_literal = args["args"].split()
                self.assertEqual(step, "1u")
                self.assertAlmostEqual(_seconds(stop_literal), stop, places=12)
                self.assertLess(times["up"][0], times["up"][1])
                self.assertLess(times["up"][1], stop)
                self.assertEqual(times["down"][0], times["up"][1])
                self.assertAlmostEqual(times["down"][1], stop, places=12)
                for row in rows.values():
                    for start, end in _WINDOW.findall(row["spice"]):
                        self.assertLess(_seconds(start), _seconds(end), row["name"])
                        self.assertLessEqual(_seconds(end), stop, row["name"])
                        self.assertGreaterEqual(_seconds(start), 0.0, row["name"])
                    for at in _AT.findall(row["spice"]):
                        self.assertLess(_seconds(at), stop, row["name"])
            self.assertEqual(rows["v_low_up_v"].get("on_unreached"), "null")
            self.assertEqual(rows["v_low_down_v"].get("on_unreached"), "null")
            self.assertNotIn("limits", rows["v_low_up_v"])
            self.assertNotIn("limits", rows["v_low_down_v"])

    def test_the_dut_and_the_control_carry_the_same_rows_and_limits(self) -> None:
        self.assertEqual(
            self.requests[STAIRCASE]["measurements"], self.requests[CONTROL]["measurements"]
        )
        for field in ("engine", "models", "batch", "analysis", "options"):
            self.assertEqual(self.requests[STAIRCASE][field], self.requests[CONTROL][field])
        self.assertEqual(self.requests[STAIRCASE]["corners"], self.requests[CONTROL]["corners"])

    def test_every_request_runs_every_corner_and_the_logic_rail_s_own_points(self) -> None:
        names = [entry["name"] for entry in self.requests[STAIRCASE]["corners"]["process"]]
        self.assertEqual(names, list(self.corners.CORNER_SETS[self.corners.DEFAULT_CORNER_SET]))
        vlogic = next(rail for rail in self.drive.DEFAULT_RAILS if rail.name == "vlogic")
        rails = sorted(
            round(vlogic.nominal_v * (1.0 + sign * vlogic.tolerance), 6)
            for sign in (-1.0, 0.0, 1.0)
        )
        self.assertEqual(sorted(self.requests[STAIRCASE]["corners"]["params"]["v_logic"]), rails)
        self.assertEqual(rails, [2.97, 3.3, 3.63])
        for name in (STAIRCASE, CONTROL):
            corners = self.requests[name]["corners"]
            self.assertEqual(
                corners["temperature_c"], list(self.corners.DEFAULT_TEMPERATURES_C)
            )
            self.assertNotIn("supply_v", corners)
        self.assertIn("dc {v_logic}", self.decks["body-closure-staircase.spice"])
        self.assertEqual(
            self.decks["body-closure-staircase.spice"].count("dc {v_logic}"), 2
        )

    def test_the_rail_visits_every_level_to_the_bound_going_up_and_coming_down(self) -> None:
        pwl = _PWL.search(self.decks["body-closure-staircase.spice"]).group(1).split()
        points = [(float(pwl[i][:-1]), float(pwl[i + 1])) for i in range(0, len(pwl), 2)]
        levels = [volt for _, volt in points]
        up = levels[: levels.index(self.gen.WINDOW_EDGE_V) + 1]
        down = levels[levels.index(self.gen.WINDOW_EDGE_V) :]
        expected = [round(index * self.gen.STEP_V, 6) for index in range(34)]
        self.assertEqual(sorted(set(up)), expected)
        self.assertEqual(sorted(set(down)), expected)
        self.assertEqual(up, sorted(up))
        self.assertEqual(down, sorted(down, reverse=True))
        self.assertEqual(points[0], (0.0, 0.0))
        self.assertEqual(points[-1][1], 0.0)
        times = [t for t, _ in points]
        self.assertEqual(times, sorted(times))
        self.assertEqual(len(set(times)), len(times))

    def test_each_trip_leg_grades_a_settled_start_and_the_lockout_crossing(self) -> None:
        for name, start, edge in ((FALLING, 5.0, "RISE=1"), (RISING, 2.0, "FALL=1")):
            rows = self._rows(name)
            params = self.requests[name]["corners"]["params"]
            with self.subTest(request=name):
                self.assertEqual(set(params["v_start"]), {start})
                self.assertEqual(set(params["v_hold"]), {self.gen.WINDOW_EDGE_V})
                self.assertEqual(len(params["v_start"]), len(params["v_logic"]))
                self.assertEqual(
                    rows["crossing_v"]["spice"],
                    f".meas tran crossing_v FIND v(VDD_DRV) WHEN v(x3.lockout)={self.levels.LOCKOUT_LEVEL_V:g} {edge}",
                )
                self.assertEqual(rows["crossing_v"]["limits"], {"min": self.gen.WINDOW_EDGE_V})
                self.assertEqual(rows["crossing_v"]["on_unreached"], "null")
                for row in ("lockout_start_pp", "out_start_pp"):
                    self.assertEqual(rows[row]["limits"], {"max": 0.001}, row)
                self.assertEqual(rows["ipd_hold_min_a"]["limits"], {"min": self.gen.IPD_MIN_A})
                self.assertEqual(rows["out_hold_max_v"]["limits"], {"max": self.levels.OUT_LOW_V})
        falling, rising = self._rows(FALLING), self._rows(RISING)
        self.assertEqual(falling["lockout_start_v"]["limits"], {"max": self.levels.LOCKOUT_LEVEL_V})
        self.assertEqual(falling["out_start_v"]["limits"], {"min": 4.5})
        self.assertEqual(rising["lockout_start_v"]["limits"], {"min": self.levels.LOCKOUT_LEVEL_V})
        self.assertEqual(rising["out_start_v"]["limits"], {"max": self.levels.OUT_LOW_V})
        self.assertEqual(rising["ipd_start_a"]["limits"], {"min": self.gen.IPD_MIN_A})
        self.assertNotIn("limits", falling["ipd_start_a"])

    def test_a_missing_assert_crossing_cannot_pass_on_a_released_start(self) -> None:
        """A clamp already asserted at the start fails the start grade, and a
        clamp that never asserts on the way down but reads locked at the hold
        fails the hold rows: the crossing's skipped limit is never the only
        thing standing between such a run and a pass."""
        rows = self._rows(FALLING)
        self.assertLessEqual(
            rows["lockout_start_v"]["limits"]["max"], self.levels.LOCKOUT_LEVEL_V
        )
        self.assertGreaterEqual(
            rows["lockout_hold_min_v"]["limits"]["min"], self.levels.LOCKOUT_LEVEL_V
        )
        self.assertEqual(
            rows["lockout_hold_min_v"]["spice"],
            ".meas tran lockout_hold_min_v MIN v(x3.lockout) FROM=30u TO=59u",
        )

    def test_the_demo_requests_are_the_staircase_and_its_control_at_one_corner(self) -> None:
        """Each is one unit -- the DUT and the control at the same corner over
        the same rows -- so a reader compares the clamp current of the two."""
        for name, (process, temperature, netlist) in DEMO.items():
            request = self.requests[name]
            with self.subTest(request=name):
                self.assertEqual(request["netlist"], netlist)
                self.assertEqual(
                    request["measurements"], self.requests[STAIRCASE]["measurements"]
                )
                self.assertEqual(request["analysis"], self.requests[STAIRCASE]["analysis"])
                self.assertEqual(
                    [entry["name"] for entry in request["corners"]["process"]], [process]
                )
                self.assertEqual(request["corners"]["temperature_c"], [temperature])
                self.assertEqual(request["corners"]["params"], {"v_logic": [3.3]})

if __name__ == "__main__":
    unittest.main()
