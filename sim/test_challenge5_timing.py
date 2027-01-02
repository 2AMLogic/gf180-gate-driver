#!/usr/bin/env python3
"""Tests for the Challenge #5 rail timing disposition
(``gate-driver-core-drive-with-uvlo-postlayout/klt/challenge5/challenge5_timing.py``).

    python3 sim/test_challenge5_timing.py

The script turns a `klt sim` report of the 45-point Challenge rail request
into the per-rail statement the brief's two timing rows make. What it must
not do is what the swing-relative bench did: score a delay at a point whose
OUT never reached the threshold. The synthetic reports below hold one point
of each kind and check that a point without a crossing enters no range and
no "within target" count, that a lockout is told apart from a drive failure,
and that the committed record still carries the script's output for the
committed reports. Stdlib only; needs no PDK, ngspice or klt.
"""
import json
import math
import pathlib
import re
import sys
import unittest

SIM = pathlib.Path(__file__).resolve().parent
FACET = SIM / "gate-driver-core-drive-with-uvlo-postlayout"
SCRIPT = FACET / "klt" / "challenge5" / "challenge5_timing.py"
ENVELOPES = FACET / "klt" / "envelopes"
RECORDS = FACET / "records"

sys.path.insert(0, str(SIM))
from gen_requests_testlib import _load_by_path, _tracked_paths  # noqa: E402
from harness.evidence_lint import parse_corner_id  # noqa: E402

timing = _load_by_path(SCRIPT, "challenge5_timing")

TARGET_S = 50e-9
SWITCHING_NS = (5.0, 4.5, 12.0, 9.0)  # trise, tfall, tpdlh, tpdhl


def unit(process, temp_c, vlogic, vdrv, times_ns, lockout_v=0.0, peak_v=None):
    """One report unit. ``times_ns`` is four values, ``None`` for no value."""
    rows = [
        {"name": name, "value": None if t is None else t * 1e-9, "unit": "s"}
        for name, t in zip(timing.TIMING_ROWS, times_ns)
    ]
    rows += [
        {"name": "uvlo_lockout_at_in_high", "value": lockout_v, "unit": "V"},
        {"name": "vout_max_v", "value": vdrv if peak_v is None else peak_v, "unit": "V"},
    ]
    return {
        "corner_id": f"{process}/vsup_drv={vdrv:.3f}_vsup_logic={vlogic:.3f}V/{temp_c:g}C",
        "process": process,
        "temperature_c": temp_c,
        "supply_v": {"vsup_logic": vlogic, "vsup_drv": vdrv},
        "measurements": rows,
    }


def report(units, target_s=TARGET_S):
    return {
        "measurements": [
            {"name": name, "limits": {"max": target_s}} for name in timing.TIMING_ROWS
        ]
        + [{"name": "vout_max_v", "limits": {"max": 6.6}}],
        "corners": units,
    }


def locked(process, temp_c, vlogic, vdrv, peak_v):
    return unit(process, temp_c, vlogic, vdrv, (None,) * 4, lockout_v=vdrv, peak_v=peak_v)


class PointsWithoutACrossingGetNoTimingCredit(unittest.TestCase):
    def test_a_locked_point_enters_no_range_and_no_within_target_count(self):
        (rail,) = timing.rail_summaries(
            report(
                [
                    unit("tt", 27.0, 3.3, 4.15, SWITCHING_NS),
                    locked("sf", 27.0, 3.3, 4.15, peak_v=0.350584),
                ]
            )
        )
        self.assertEqual(rail["points"], 2)
        self.assertEqual(rail["switching"], 1)
        self.assertEqual(rail["within_target"], 1)
        self.assertEqual(rail["inhibited"], ["sf_27c_vlogic3p30v-vdrv4p15v"])
        self.assertEqual(rail["no_crossing"], [])
        for name, t_ns in zip(timing.TIMING_ROWS, SWITCHING_NS):
            entry = rail["ranges"][name]
            self.assertEqual((entry["valid"], entry["absent"]), (1, 1), name)
            self.assertEqual(entry["min"], entry["max"], name)
            self.assertEqual(entry["min"][1], "tt_27c_vlogic3p30v-vdrv4p15v", name)
            self.assertAlmostEqual(entry["min"][0], t_ns * 1e-9, places=15)
        self.assertAlmostEqual(rail["inhibited_out_peak_fraction"], 0.350584 / 4.15)

    def test_a_rail_where_nothing_switches_states_no_range(self):
        (rail,) = timing.rail_summaries(
            report([locked("ss", -40.0, 2.97, 3.3, peak_v=0.16)])
        )
        self.assertEqual((rail["switching"], rail["within_target"]), (0, 0))
        for name in timing.TIMING_ROWS:
            self.assertEqual(rail["ranges"][name]["valid"], 0)
            self.assertIsNone(rail["ranges"][name]["min"])
        text = "\n".join(timing.render(report([locked("ss", -40.0, 2.97, 3.3, 0.16)])))
        self.assertIn("no value at any point", text)

    def test_a_value_that_cannot_be_an_interval_is_not_a_crossing(self):
        for bad in (-3e-9, 0.0, math.nan, math.inf, True, "1e-9"):
            with self.subTest(value=bad):
                corner = unit("tt", 27.0, 3.3, 4.15, SWITCHING_NS)
                corner["measurements"][2]["value"] = bad  # tpdlh_s
                (rail,) = timing.rail_summaries(report([corner]))
                self.assertEqual(rail["ranges"]["tpdlh_s"]["valid"], 0)
                self.assertEqual(rail["switching"], 0)
                self.assertEqual(rail["within_target"], 0)
                self.assertEqual(rail["partial"], ["tt_27c_vlogic3p30v-vdrv4p15v"])


class ALockoutIsToldApartFromADriveFailure(unittest.TestCase):
    def test_no_crossing_with_the_pulldown_released_is_not_inhibited(self):
        (rail,) = timing.rail_summaries(
            report([unit("ss", 125.0, 3.3, 4.15, (None,) * 4, lockout_v=1e-7, peak_v=1.2)])
        )
        self.assertEqual(rail["inhibited"], [])
        self.assertEqual(rail["no_crossing"], ["ss_125c_vlogic3p30v-vdrv4p15v"])

    def test_some_crossings_only_is_partial_and_counts_per_row(self):
        (rail,) = timing.rail_summaries(
            report([unit("ss", 125.0, 3.3, 4.15, (None, None, 30.0, None), peak_v=2.5)])
        )
        self.assertEqual(rail["partial"], ["ss_125c_vlogic3p30v-vdrv4p15v"])
        self.assertEqual((rail["switching"], rail["within_target"]), (0, 0))
        self.assertEqual(rail["ranges"]["tpdlh_s"]["valid"], 1)
        self.assertEqual(rail["ranges"]["trise_s"]["absent"], 1)

    def test_a_slow_edge_is_switching_but_outside_the_target(self):
        (rail,) = timing.rail_summaries(
            report([unit("ss", 125.0, 3.3, 4.15, (5.0, 4.5, 61.0, 9.0))])
        )
        self.assertEqual((rail["switching"], rail["within_target"]), (1, 0))
        self.assertEqual(rail["inhibited"] + rail["no_crossing"] + rail["partial"], [])

    def test_the_target_is_the_reports_own_limit(self):
        units = [unit("tt", 27.0, 3.3, 4.15, SWITCHING_NS)]
        (met,) = timing.rail_summaries(report(units, target_s=50e-9))
        (missed,) = timing.rail_summaries(report(units, target_s=10e-9))
        self.assertEqual((met["within_target"], missed["within_target"]), (1, 0))
        unbounded = report(units)
        del unbounded["measurements"][0]["limits"]
        with self.assertRaises(SystemExit):
            timing.rail_summaries(unbounded)


class RailPairsAreReportedSeparately(unittest.TestCase):
    def test_each_pair_is_its_own_row_low_drive_rail_first(self):
        summaries = timing.rail_summaries(
            report(
                [
                    unit("tt", 27.0, 3.63, 5.0, SWITCHING_NS),
                    locked("tt", 27.0, 2.97, 3.3, peak_v=0.2),
                    unit("tt", 27.0, 3.3, 4.15, SWITCHING_NS),
                    unit("ff", 125.0, 2.97, 3.3, (9.0, 7.7, 20.0, 14.1)),
                ]
            )
        )
        self.assertEqual(
            [(s["vlogic"], s["vdrv"], s["points"]) for s in summaries],
            [(2.97, 3.3, 2), (3.3, 4.15, 1), (3.63, 5.0, 1)],
        )
        low = summaries[0]
        self.assertEqual((low["switching"], len(low["inhibited"])), (1, 1))
        lines = timing.render(
            report(
                [
                    unit("tt", 27.0, 3.63, 5.0, SWITCHING_NS),
                    locked("tt", 27.0, 2.97, 3.3, peak_v=0.2),
                ]
            )
        )
        self.assertIn("| 2.97 / 3.30 V | 1 | 0 | 0 | 1 | 0 | 0 |", lines)
        self.assertIn("| 3.63 / 5.00 V | 1 | 1 | 1 | 0 | 0 | 0 |", lines)
        self.assertIn("| all pairs | 2 | 1 | 1 | 1 | 0 | 0 |", lines)

    def test_corner_ids_follow_the_record_grammar(self):
        for corner, expected in (
            (unit("sf", 27.0, 3.3, 4.15, SWITCHING_NS), "sf_27c_vlogic3p30v-vdrv4p15v"),
            (unit("tt", -40.0, 2.97, 3.3, SWITCHING_NS), "tt_-40c_vlogic2p97v-vdrv3p30v"),
            (unit("ss", 125.0, 3.63, 5.0, SWITCHING_NS), "ss_125c_vlogic3p63v-vdrv5p00v"),
        ):
            self.assertEqual(timing.corner_id(corner), expected)
            self.assertIsNone(parse_corner_id(expected))


def crossing(name, level, times):
    return {
        "name": name,
        "value": len(times),
        "crossings": {"times": list(times), "count": len(times), "level": level},
    }


class TheTwoPointCheckComparesPinCrossingsWithTheCards(unittest.TestCase):
    def test_intervals_come_from_the_pin_crossings(self):
        corner = unit("tt", 27.0, 3.3, 4.15, (6.0, 5.0, 13.5, 10.25))
        for row in corner["measurements"][:4]:
            row["status"] = "pass"
        corner["measurements"] += [
            crossing("in_rise_50pct", 1.65, [20.5e-9]),
            crossing("in_fall_50pct", 1.65, [321.5e-9]),
            crossing("out_rise_10pct", 0.415, [31.0e-9]),
            crossing("out_rise_50pct", 2.075, [34.0e-9, 80.0e-9]),
            crossing("out_rise_90pct", 3.735, [37.0e-9]),
            crossing("out_fall_90pct", 3.735, [329.0e-9]),
            crossing("out_fall_50pct", 2.075, [331.75e-9]),
            crossing("out_fall_10pct", 0.415, [334.0e-9]),
        ]
        lines = timing.render_crossings(report([corner]))
        self.assertIn("| `out_rise_50pct` | 2.0750 V | 2 | 34.0000 ns |", lines)
        self.assertIn("| `trise_s` | 6.0000 ns | 6.0000 ns | +0.00 ps |", lines)
        self.assertIn("| `tfall_s` | 5.0000 ns | 5.0000 ns | +0.00 ps |", lines)
        self.assertIn("| `tpdlh_s` | 13.5000 ns | 13.5000 ns | +0.00 ps |", lines)
        self.assertIn("| `tpdhl_s` | 10.2500 ns | 10.2500 ns | +0.00 ps |", lines)

    def test_missing_endpoints_leave_present_crossings_in_interval_order(self):
        corner = unit("tt", 27.0, 3.3, 4.15, SWITCHING_NS)
        corner["measurements"] += [
            crossing("in_rise_50pct", 1.65, [20.5e-9]),
            crossing("out_rise_90pct", 3.735, [37.0e-9]),
            crossing("out_rise_10pct", 0.415, [31.0e-9]),
        ]
        lines = timing.render_crossings(report([corner]))
        self.assertEqual(
            [line.split("`")[1] for line in lines if line.startswith("| `")],
            [
                "out_rise_10pct", "out_rise_90pct", "in_rise_50pct",
                "trise_s", "tfall_s", "tpdlh_s", "tpdhl_s",
            ],
        )
        self.assertIn("| `trise_s` | 6.0000 ns | 5.0000 ns | +1000.00 ps |", lines)
        self.assertIn("| `tpdlh_s` | no crossing pair | 12.0000 ns | n/a |", lines)

    def test_a_point_that_never_crosses_reports_no_pair_and_no_value(self):
        corner = locked("sf", 27.0, 3.3, 4.15, peak_v=0.350584)
        for row in corner["measurements"][:4]:
            row["status"] = "not_reached"
        corner["measurements"] += [
            crossing("in_rise_50pct", 1.65, [20.5e-9]),
            crossing("in_fall_50pct", 1.65, [321.5e-9]),
        ] + [
            crossing(name, level, [])
            for name, level in (
                ("out_rise_10pct", 0.415),
                ("out_rise_50pct", 2.075),
                ("out_rise_90pct", 3.735),
                ("out_fall_90pct", 3.735),
                ("out_fall_50pct", 2.075),
                ("out_fall_10pct", 0.415),
            )
        ]
        lines = timing.render_crossings(report([corner]))
        self.assertIn("| `out_rise_10pct` | 0.4150 V | 0 | none |", lines)
        self.assertIn("| `out_rise_50pct` | 2.0750 V | 0 | none |", lines)
        for name in timing.TIMING_ROWS:
            self.assertIn(
                f"| `{name}` | no crossing pair | no value (not_reached) | n/a |", lines
            )
        self.assertTrue(any("8.4 % of the drive rail" in line for line in lines), lines)


def _tracked(directory, suffix):
    paths = _tracked_paths(directory.relative_to(SIM).as_posix())
    return sorted(SIM / path for path in paths if path.endswith(suffix))


class TheCommittedRecordCarriesTheScriptsOutput(unittest.TestCase):
    """Each committed Challenge rail report is restated by a record, verbatim.

    The record's per-point table, its per-rail counts and ranges, and its
    two-point check are this script's output for the committed reports. Each
    rendering must still stand whole and in order in every record that cites
    the report, so neither the record's figures nor the script's reading of a
    report can move without the other, and no row can stand in for another.
    """

    # Envelope name suffix of each report family -> the script's functions
    # whose output for a report of that family a record restates.
    RENDERERS = {
        "-klt-sim-challenge5-rc.json": ("render", "render_table"),
        "-klt-sim-challenge5-rc-crossings.json": ("render_crossings",),
    }

    def test_each_rendering_is_one_block_of_every_citing_record(self):
        envelopes = _tracked(ENVELOPES, ".json")
        # A record nests the script's output in a list item, two spaces in.
        records = {
            path.name: re.sub(r"(?m)^  ", "", path.read_text())
            for path in _tracked(RECORDS, ".md")
        }
        # One block: the rendered lines in order with nothing between them,
        # and a blank line or the file's edge on both sides, so a rendering
        # that lost a row at either end is not found inside the whole one.
        for suffix, renderers in self.RENDERERS.items():
            family = [path for path in envelopes if path.name.endswith(suffix)]
            with self.subTest(family=suffix):
                self.assertTrue(family, f"no committed *{suffix} report")
            for envelope in family:
                with self.subTest(envelope=envelope.name):
                    citing = [name for name in records if envelope.name in records[name]]
                    self.assertTrue(citing, f"no committed record cites {envelope.name}")
                    report = json.loads(envelope.read_text())
                    for renderer in renderers:
                        lines = getattr(timing, renderer)(report)
                        block = "\n".join(lines).strip("\n")
                        for name in citing:
                            with self.subTest(renderer=renderer, record=name):
                                self.assertTrue(block, f"{renderer} printed nothing")
                                self.assertTrue(
                                    f"\n\n{block}\n\n" in f"\n\n{records[name]}\n\n",
                                    f"{name} no longer restates {renderer} of "
                                    f"{envelope.name} as one block",
                                )


if __name__ == "__main__":
    unittest.main()
