#!/usr/bin/env python3
"""The UVLO guaranteed-off closure test is one bench whose grades answer the
false passes recorded on PR #1259 (issue #1387, decision record 0036).

``gate-driver-core-uvlo-closure-test/klt/gen_requests.py`` renders all three
circuit decks and emits eight requests. The byte comparison in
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
  grade the settled start state and the lockout crossing;
* the staircase, its control and each trip leg sweep one grid: the harness's
  default corners and temperatures at each of the logic rail's three
  voltages, a trip leg's start and hold listed once per voltage.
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
    _WINDOW,
    _is_comment,
    _load_by_path,
    _seconds,
)
from harness import corners as harness_corners  # noqa: E402
from harness import uvlo_levels, uvlo_limits  # noqa: E402

CLOSURE_KLT = SIM / "gate-driver-core-uvlo-closure-test" / "klt"
STAIRCASE = "request-closure-staircase.json"
CONTROL = "request-closure-staircase-control.json"
FALLING = "request-closure-trip-falling.json"
RISING = "request-closure-trip-rising.json"
# Each demonstration request: its corner, and the full grid it is one unit of.
DEMO = {
    "request-closure-demo-ff125c-dut.json": ("ff", 125.0, STAIRCASE),
    "request-closure-demo-ff125c-control.json": ("ff", 125.0, CONTROL),
    "request-closure-demo-tt27c-dut.json": ("tt", 27.0, STAIRCASE),
    "request-closure-demo-tt27c-control.json": ("tt", 27.0, CONTROL),
}
_PWL = re.compile(r"pwl\((.*)\)")
_AT = re.compile(r"AT=(\S+)")


class ClosureTestGradesTheClampNotOnlyTheVoltage(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.gen = _load_by_path(CLOSURE_KLT / "gen_requests.py", "closure_gen_for_test")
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
        """The card is pinned here as a literal, not read off the generator.

        Until issue #2492 the expectation was the generator's own
        ``CONTROL_CARD``, so a ``PULSE`` appended to that string reached the
        control deck and passed every case: this equality compared the deck
        to the mutated string, and the byte comparison regenerates from the
        same source. Only what ngspice skips is filtered out, and that is
        ``_is_comment``: ngspice runs a ``*#`` line as a command, in or out
        of a control block, so a ``*#alter`` on the clamp source is an
        executable card and must fail the one-line expectation here instead
        of hiding behind ``startswith("*")``.
        """
        dut = self.decks["body-closure-staircase.spice"].splitlines()
        control = self.decks["body-closure-staircase-control.spice"].splitlines()
        self.assertEqual(control[: len(dut)], dut)
        self.assertEqual(
            [line for line in control[len(dut) :] if not _is_comment(line)],
            ["vclamphold x3.lockout GND_DRV 0 dc 0"],
        )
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
            self.gen.IPD_MIN_A, (5.0 - uvlo_levels.OUT_LOW_V) / 100e3, places=15
        )
        self.assertEqual(self.gen.WINDOW_EDGE_V, uvlo_limits.FALLING_RANGE[0])

    def test_both_staircases_grade_the_clamp_current_and_out_over_whole_windows(self) -> None:
        windows = (
            ("up", "FROM=500u TO=21.3m"),
            ("down", "FROM=21.3m TO=41.6m"),
        )
        for name in (STAIRCASE, CONTROL):
            rows = self._rows(name)
            for direction, window in windows:
                for key, probe, limits in (
                    (f"ipd_min_{direction}_a", "MIN @m.x3.xmpd.m0[id]", {"min": self.gen.IPD_MIN_A}),
                    (f"out_max_{direction}_v", "MAX v(OUT)", {"max": uvlo_levels.OUT_LOW_V}),
                ):
                    with self.subTest(request=name, row=key):
                        row = rows[key]
                        self.assertEqual(row["spice"], f".meas tran {key} {probe} {window}")
                        self.assertEqual(row["limits"], limits)
                        self.assertEqual(row.get("spec_row"), "uvlo")

            deck = self.decks[self.requests[name]["netlist"]]
            # The last (time, volts) pair of the deck's PWL ends the transient.
            stop = _seconds(_PWL.search(deck).group(1).split()[-2])
            with self.subTest(request=name):
                args = self.requests[name]["analysis"]
                self.assertEqual(args["kind"], "tran")
                step, stop_literal = args["args"].split()
                self.assertEqual(step, "1u")
                self.assertAlmostEqual(_seconds(stop_literal), stop, places=12)
                for row in rows.values():
                    for start, end in _WINDOW.findall(row["spice"]):
                        self.assertLess(_seconds(start), _seconds(end), row["name"])
                        self.assertLessEqual(_seconds(end), stop, row["name"])
                        self.assertGreaterEqual(_seconds(start), 0, row["name"])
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
        """The staircase, its control and each trip leg carry the whole grid.

        ``corners.params`` lists are tied by index, one case per position, so
        a leg that loses a logic voltage loses a third of its cases while
        every list still has one length. Each request's whole ``corners``
        object is compared: the ``v_logic`` points may come in any order, and
        nothing else may differ."""
        vlogic = next(rail for rail in harness_corners.DEFAULT_RAILS if rail.name == "vlogic")
        rails = harness_corners.supply_points(vlogic.nominal_v, vlogic.tolerance)
        self.assertEqual(rails, [2.97, 3.3, 3.63])
        grid = {
            "process": [
                {"name": corner.name, "sections": list(corner.sections)}
                for corner in harness_corners.resolve_corners(None)
            ],
            "temperature_c": list(harness_corners.DEFAULT_TEMPERATURES_C),
        }
        hold = self.gen.WINDOW_EDGE_V
        for name, fixed in (
            (STAIRCASE, {}),
            (CONTROL, {}),
            (FALLING, {"v_start": 5.0, "v_hold": hold}),
            (RISING, {"v_start": 2.0, "v_hold": hold}),
        ):
            with self.subTest(request=name):
                corners = self.requests[name]["corners"]
                v_logic = corners["params"]["v_logic"]
                self.assertCountEqual(v_logic, rails)
                params = {key: [volts] * len(rails) for key, volts in fixed.items()}
                self.assertEqual(corners, {**grid, "params": {**params, "v_logic": v_logic}})
        self.assertIn("dc {v_logic}", self.decks["body-closure-staircase.spice"])
        self.assertEqual(
            self.decks["body-closure-staircase.spice"].count("dc {v_logic}"), 2
        )

    def test_the_rail_visits_every_level_to_the_bound_going_up_and_coming_down(self) -> None:
        pwl = _PWL.search(self.decks["body-closure-staircase.spice"]).group(1).split()
        points = [(_seconds(pwl[i]), float(pwl[i + 1])) for i in range(0, len(pwl), 2)]
        levels = [volt for _, volt in points]
        up = levels[: levels.index(self.gen.WINDOW_EDGE_V) + 1]
        down = levels[levels.index(self.gen.WINDOW_EDGE_V) :]
        expected = [round(index * self.gen.STEP_V, 6) for index in range(34)]
        self.assertEqual(sorted(set(up)), expected)
        self.assertEqual(sorted(set(down)), expected)
        self.assertEqual(up, sorted(up))
        self.assertEqual(down, sorted(down, reverse=True))
        self.assertEqual(points[0], (0, 0.0))
        self.assertEqual(points[-1][1], 0.0)
        for (start, _), (end, _) in zip(points, points[1:]):
            self.assertLess(start, end)

    def test_each_trip_leg_grades_its_start_the_lockout_crossing_and_the_hold(self) -> None:
        """Each leg's graded rows, whole, against decision record 0036.

        The limits and windows are stated here, not read off the generator,
        so a regenerated request cannot bring its own expectation. The legs
        share the settling and hold rows; they differ in the state they open
        in and the direction the lockout node would cross its level.

        An unreached crossing skips its limit, so the falling leg also has to
        open released and read locked throughout the hold: a clamp asserted
        from the start, or one that never asserts, fails one of those rows.
        Its start current is reported, not graded: the clamp is released.
        """
        level, low = uvlo_levels.LOCKOUT_LEVEL_V, uvlo_levels.OUT_LOW_V
        edge = uvlo_limits.FALLING_RANGE[0]
        ipd = 45e-6
        # The deck's first plateau ends at 20 us, its latest ramp at 26 us and
        # the transient at 60 us.
        at_start, start, hold = "AT=19u", "FROM=10u TO=19u", "FROM=30u TO=59u"
        lockout, out, current = "v(x3.lockout)", "v(OUT)", "@m.x3.xmpd.m0[id]"

        def row(name: str, unit: str, probe: str, limits: dict | None, **fields: str) -> dict:
            graded = {} if limits is None else {"limits": limits}
            spice = f".meas tran {name} {probe}"
            return {"name": name, "unit": unit, "spice": spice, **graded, **fields}

        uvlo = {"spec_row": "uvlo"}
        shared = [
            row("lockout_start_pp", "V", f"PP {lockout} {start}", {"max": 0.001}),
            row("out_start_pp", "V", f"PP {out} {start}", {"max": 0.001}),
            row("ipd_hold_min_a", "A", f"MIN {current} {hold}", {"min": ipd}, **uvlo),
            row("out_hold_max_v", "V", f"MAX {out} {hold}", {"max": low}, **uvlo),
            row("lockout_hold_min_v", "V", f"MIN {lockout} {hold}", {"min": level}, **uvlo),
        ]
        for request, lockout_start, out_start, ipd_start, direction in (
            (FALLING, {"max": level}, {"min": 4.5}, None, "RISE=1"),
            (RISING, {"min": level}, {"max": low}, {"min": ipd}, "FALL=1"),
        ):
            crossing = f"FIND v(VDD_DRV) WHEN {lockout}={level:g} {direction}"
            expected = [
                row("lockout_start_v", "V", f"FIND {lockout} {at_start}", lockout_start),
                row("out_start_v", "V", f"FIND {out} {at_start}", out_start),
                row("ipd_start_a", "A", f"FIND {current} {at_start}", ipd_start),
                row("crossing_v", "V", crossing, {"min": edge}, on_unreached="null", **uvlo),
                *shared,
            ]
            names = {entry["name"] for entry in expected}
            # A row added with a limit is compared too, whatever its name.
            actual = [
                entry
                for entry in self.requests[request]["measurements"]
                if "limits" in entry or entry["name"] in names
            ]
            with self.subTest(request=request):
                self.assertCountEqual(actual, expected)

    def test_the_demo_requests_are_the_staircase_and_its_control_at_one_corner(self) -> None:
        """Each is one unit -- the DUT and the control at the same corner over
        the same rows -- so a reader compares the clamp current of the two.

        The expectation is the whole full-grid request with its corner axes
        narrowed to that unit, so the process entry is the grid's own: the
        name and every model section it selects."""
        for name, (process, temperature, parent) in DEMO.items():
            full = self.requests[parent]
            with self.subTest(request=name):
                entry = next(p for p in full["corners"]["process"] if p["name"] == process)
                corners = {
                    "process": [entry],
                    "temperature_c": [temperature],
                    "params": {"v_logic": [3.3]},
                }
                self.assertEqual(self.requests[name], {**full, "corners": corners})

if __name__ == "__main__":
    unittest.main()
