#!/usr/bin/env python3
"""Pins the offline projection behind proposed decision record 0027 (issue #1200).

Stdlib only; no klt, no PDK, nothing simulated. The committed-tree cases read
the December `klt pex` report by name -- it is append-only history, so these
numbers are the record's numbers for as long as the record stands -- together
with the two PEX requests that report hashed and item 5's hot/slow stretch
shard. The synthetic cases build their own rows and show what the proposed rule
cannot do: reach another corner, another measurement or the nominal bench,
excuse a leg below the floor, or stand in for a leg that produced no value.
"""

from __future__ import annotations

import contextlib
import copy
import hashlib
import io
import json
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest import mock

import item7_dr0016_projection as p

REPO_ROOT = Path(__file__).resolve().parents[2]
SIGNOFF = REPO_ROOT / "verification" / "signoff"
DECEMBER_REPORT = SIGNOFF / "pex-report-gate_driver_core-15fa5b645815-klt0.10.1.dev157-g08a0865f98be.json"
ITEM5_KLT = REPO_ROOT / "sim" / "gate-driver-core-drive-with-uvlo" / "klt"

SS_HOT = "ss/vsup_drv=6.000_vsup_logic=3.300V/125C"
SF_HOT = "sf/vsup_drv=6.000_vsup_logic=3.300V/125C"
SINK = "request-stretch.ipeak_sink_a"
TIMING = ("trise_s", "tfall_s", "tpdlh_s", "tpdhl_s")

OFFICIAL = {"pass": 403, "fail": 5, "error": 12}
PROJECTED = {"pass": 405, "fail": 3, "error": 12}


def row(testbench, measurement, corner_id, schematic, extracted):
    return {
        "spec_row": f"{testbench}.{measurement}",
        "testbench": testbench,
        "measurement": measurement,
        "corner_id": corner_id,
        "schematic_value": schematic,
        "extracted_value": extracted,
    }


#: The bounds the December requests carry for the rows the synthetic cases use.
LIMITS = {
    ("request-stretch", "ipeak_sink_a"): {"min": 1.0},
    ("request-stretch", "ipeak_source_a"): {"min": 1.0},
    ("request-nominal", "ipeak_sink_a"): {"min": 0.5},
    ("request-nominal", "ipeak_source_a"): {"min": 0.5},
}


def report_of(delta):
    """A synthetic report whose declared totals are its rows' own."""
    totals = p.counts(delta)
    return {
        "delta": delta,
        "passed": totals["pass"],
        "failed": totals["fail"],
        "errored": totals["error"],
        "provenance": {"klt_version": "synthetic"},
    }


def projected_status(testbench, measurement, corner_id, schematic, extracted):
    """The status `project()` gives a row first recorded at the `LIMITS` bounds."""
    unrecorded = row(testbench, measurement, corner_id, schematic, extracted)
    statuses = p.grade(unrecorded, LIMITS[(testbench, measurement)])
    report = report_of([{**unrecorded, **statuses}])
    _, now = p.project(report, LIMITS)["rows"][0]
    return now["status"]


class DecemberReport(unittest.TestCase):
    """The record's numbers, from the committed report and the requests it hashed."""

    @classmethod
    def setUpClass(cls):
        cls.report = json.loads(DECEMBER_REPORT.read_text())
        cls.limits = p.recorded_limits(cls.report, REPO_ROOT)
        cls.projection = p.project(cls.report, cls.limits)
        cls.projected = [now for _, now in cls.projection["rows"]]
        cls.rows = {(was["spec_row"], was["corner_id"]): (was, now) for was, now in cls.projection["rows"]}

    def test_limits_come_from_the_requests_the_report_hashed(self):
        self.assertEqual(len(self.limits), 14)  # 7 measurements x 2 requests
        self.assertEqual(self.limits[("request-stretch", "ipeak_sink_a")], {"min": 1.0})
        self.assertEqual(self.limits[("request-nominal", "ipeak_source_a")], {"min": 0.5})

    def test_offline_regrade_reproduces_the_official_classification(self):
        self.assertEqual(len(self.report["delta"]), 420)
        self.assertEqual(self.projection["official"], OFFICIAL)
        self.assertEqual(
            self.projection["official"],
            {"pass": self.report["passed"], "fail": self.report["failed"], "error": self.report["errored"]},
        )
        for recorded in self.report["delta"]:
            regraded = p.grade(recorded, self.limits[(recorded["testbench"], recorded["measurement"])])
            for key in ("status", "schematic_status", "extracted_status"):
                self.assertEqual(regraded[key], recorded[key], (recorded["spec_row"], recorded["corner_id"], key))

    def test_four_current_values_against_both_limits(self):
        values = {
            (corner, leg): self.rows[(SINK, corner)][0][f"{leg}_value"]
            for corner in (SS_HOT, SF_HOT)
            for leg in ("schematic", "extracted")
        }
        self.assertEqual(
            values,
            {
                (SS_HOT, "schematic"): 0.87758759402,
                (SS_HOT, "extracted"): 0.8667596473,
                (SF_HOT, "schematic"): 0.92210457656,
                (SF_HOT, "extracted"): 0.91995916291,
            },
        )
        for value in values.values():
            self.assertLess(value, 1.0)  # every leg misses the 1.00 A target
            self.assertGreaterEqual(value, p.FLOOR_A)  # and clears DR-0016's floor

    def test_projection_moves_exactly_the_two_named_rows(self):
        self.assertEqual(self.projection["projected"], PROJECTED)
        moved = [(w["spec_row"], w["corner_id"], w["status"], n["status"]) for w, n in self.projection["moved"]]
        self.assertEqual(moved, [(SINK, SS_HOT, "fail", "pass"), (SINK, SF_HOT, "fail", "pass")])
        unchanged = [(was, now) for was, now in self.projection["rows"] if now["status"] == was["status"]]
        self.assertEqual(len(unchanged), 418)
        self.assertTrue(all(now is was for was, now in unchanged))  # out of scope: one row, not a copy
        self.assertEqual([was for was, _ in self.projection["rows"]], self.report["delta"])

    def test_three_failures_remain_and_none_is_a_stretch_row(self):
        failing = [r for r in self.projected if r["status"] == "fail"]
        still_failing = sorted((r["spec_row"], r["corner_id"]) for r in failing)
        self.assertEqual(
            still_failing,
            [
                ("request-nominal.ipeak_sink_a", "ss/vsup_drv=4.500_vsup_logic=2.970V/27C"),
                ("request-nominal.ipeak_source_a", "ss/vsup_drv=4.500_vsup_logic=2.970V/-40C"),
                ("request-nominal.ipeak_source_a", "ss/vsup_drv=4.500_vsup_logic=2.970V/27C"),
            ],
        )

    def test_nominal_cold_source_row_keeps_its_fail(self):
        # Both legs sit above DR-0020's 0.45 A floor. This record does not
        # propose DR-0020 for item 7, so the row is graded at 0.5 A as recorded.
        cold, projected = self.rows[("request-nominal.ipeak_source_a", "ss/vsup_drv=4.500_vsup_logic=2.970V/-40C")]
        self.assertEqual((cold["schematic_value"], cold["extracted_value"]), (0.49943587739, 0.46547893927))
        self.assertEqual((cold["status"], projected["status"]), ("fail", "fail"))

    def test_every_timing_row_keeps_its_recorded_classification(self):
        timing = [(was, now) for was, now in self.projection["rows"] if was["measurement"] in TIMING]
        self.assertEqual(len(timing), 240)  # 4 rows x 60 corners
        self.assertTrue(all(now["status"] == was["status"] for was, now in timing))
        errors = Counter(r["corner_id"] for r in self.projected if r["status"] == "error")
        self.assertEqual(
            errors,
            {
                "ss/vsup_drv=4.500_vsup_logic=2.970V/-40C": 4,
                "ss/vsup_drv=4.500_vsup_logic=2.970V/27C": 4,
                "sf/vsup_drv=4.500_vsup_logic=2.970V/-40C": 4,
            },
        )
        self.assertTrue(all(r["measurement"] in TIMING for r in self.projected if r["status"] == "error"))

    def test_other_stretch_corners_keep_their_recorded_classification(self):
        stretch = [(was, now) for was, now in self.projection["rows"] if was["testbench"] == "request-stretch"]
        self.assertEqual(len(stretch), 105)  # 7 measurements x 15 corners
        others = [(w, n) for w, n in stretch if not (w["spec_row"] == SINK and w["corner_id"] in (SS_HOT, SF_HOT))]
        self.assertEqual(len(others), 103)
        self.assertTrue(all(n["status"] == w["status"] == "pass" for w, n in others))
        # The other 13 sink rows pass at 1.00 A on both legs, with no help from the floor.
        other_sink = [w for w, _ in others if w["measurement"] == "ipeak_sink_a"]
        self.assertEqual(len(other_sink), 13)
        self.assertGreaterEqual(min(min(r["schematic_value"], r["extracted_value"]) for r in other_sink), 1.0)

    def test_rule_is_the_one_item_5_already_grades_with(self):
        shard = json.loads((ITEM5_KLT / "request-stretch-hot-slow.json").read_text())
        sink = next(m for m in shard["measurements"] if m["name"] == p.MEASUREMENT)
        self.assertEqual(sink["limits"], {"min": p.FLOOR_A})
        envelope = json.loads((ITEM5_KLT / "envelopes" / "20261028-d7a2b69-klt-sim-stretch-hot-slow.json").read_text())
        self.assertEqual({c["corner_id"] for c in envelope["corners"]}, set(p.CORNERS))
        self.assertEqual(set(p.CORNERS), {SS_HOT, SF_HOT})

    def test_cli_prints_the_projection_beside_the_official_result(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(p.main(["--report", str(DECEMBER_REPORT)]), 0)
        text = out.getvalue()
        official = next(line for line in text.splitlines() if line.startswith("official"))
        projected = next(line for line in text.splitlines() if line.startswith("PROJECTION"))
        self.assertEqual(official.split()[-3:], ["403", "5", "12"])
        self.assertEqual(projected.split()[-3:], ["405", "3", "12"])
        self.assertLess(text.index(official), text.index(projected))
        self.assertIn("not a grading result", text)


class RuleScope(unittest.TestCase):
    """What the proposed rule cannot do, on rows built for the purpose."""

    def test_both_legs_at_or_above_the_floor_pass(self):
        self.assertEqual(projected_status("request-stretch", "ipeak_sink_a", SS_HOT, 0.8776, 0.8668), "pass")
        self.assertEqual(projected_status("request-stretch", "ipeak_sink_a", SF_HOT, 0.85, 0.85), "pass")

    def test_either_leg_below_the_floor_fails_the_row(self):
        self.assertEqual(projected_status("request-stretch", "ipeak_sink_a", SS_HOT, 0.8776, 0.8499), "fail")
        self.assertEqual(projected_status("request-stretch", "ipeak_sink_a", SF_HOT, 0.8499, 0.92), "fail")

    def test_a_leg_with_no_value_stays_an_error(self):
        self.assertEqual(projected_status("request-stretch", "ipeak_sink_a", SS_HOT, 0.8776, None), "error")
        self.assertEqual(projected_status("request-stretch", "ipeak_sink_a", SF_HOT, None, None), "error")

    def test_floor_reaches_no_other_corner(self):
        for corner in (
            "ss/vsup_drv=6.000_vsup_logic=3.300V/27C",
            "ss/vsup_drv=6.000_vsup_logic=3.300V/-40C",
            "sf/vsup_drv=6.000_vsup_logic=3.300V/27C",
            "tt/vsup_drv=6.000_vsup_logic=3.300V/125C",
        ):
            self.assertEqual(projected_status("request-stretch", "ipeak_sink_a", corner, 0.95, 0.95), "fail", corner)

    def test_floor_reaches_no_other_measurement_or_bench(self):
        self.assertEqual(projected_status("request-stretch", "ipeak_source_a", SS_HOT, 0.95, 0.95), "fail")
        self.assertEqual(projected_status("request-nominal", "ipeak_sink_a", SS_HOT, 0.45, 0.45), "fail")
        # DR-0020's 0.45 A floor is not part of the proposed rule.
        cold = "ss/vsup_drv=4.500_vsup_logic=2.970V/-40C"
        self.assertEqual(projected_status("request-nominal", "ipeak_source_a", cold, 0.4994, 0.4655), "fail")

    def test_without_the_proposal_the_named_rows_fail_at_one_amp(self):
        unrecorded = row("request-stretch", "ipeak_sink_a", SS_HOT, 0.8776, 0.8668)
        graded = p.grade(unrecorded, LIMITS[("request-stretch", "ipeak_sink_a")])
        self.assertEqual(graded, {"schematic_status": "fail", "extracted_status": "fail", "status": "fail"})


class LegTable(unittest.TestCase):
    """The table prints the leg statuses the control and the projection graded with."""

    def table(self, limits, ss_values):
        delta = []
        for corner, values in ((SS_HOT, ss_values), (SF_HOT, (0.92, 0.92))):
            unrecorded = row("request-stretch", "ipeak_sink_a", corner, *values)
            statuses = p.grade(unrecorded, limits[("request-stretch", "ipeak_sink_a")])
            delta.append({**unrecorded, **statuses})
        report = report_of(delta)
        lines = p.render(report, limits, p.project(report, limits), "synthetic").splitlines()
        heading = next(line for line in lines if line.startswith("corner"))
        legs = {line.split()[1]: line.split()[2:] for line in lines if line.startswith(SS_HOT)}
        return heading, legs

    def test_leg_above_the_maximum_fails_under_both_minimums(self):
        limits = {("request-stretch", "ipeak_sink_a"): {"min": 1.0, "max": 1.1}}
        heading, legs = self.table(limits, (1.2, 1.05))
        self.assertIn(">= 1.00 A, <= 1.10 A", heading)
        self.assertIn(">= 0.85 A, <= 1.10 A", heading)
        self.assertEqual(legs["schematic"], ["1.2", "fail", "fail"])
        self.assertEqual(legs["extracted"], ["1.05", "pass", "pass"])

    def test_headings_do_not_round_the_request_bounds(self):
        # At two decimals the 1.099 A leg would read as inside "<= 1.10 A".
        limits = {("request-stretch", "ipeak_sink_a"): {"min": 0.996, "max": 1.096}}
        heading, legs = self.table(limits, (1.099, 0.997))
        self.assertIn(">= 0.996 A, <= 1.096 A", heading)
        self.assertIn(">= 0.85 A, <= 1.096 A", heading)
        self.assertEqual(legs["schematic"], ["1.099", "fail", "fail"])
        self.assertEqual(legs["extracted"], ["0.997", "pass", "pass"])

    def test_absent_leg_is_an_error_under_both_minimums(self):
        heading, legs = self.table(LIMITS, (None, 0.8668))
        self.assertNotIn("<=", heading)
        self.assertEqual(legs["schematic"], ["absent", "error", "error"])
        self.assertEqual(legs["extracted"], ["0.8668", "fail", "pass"])


class LegOrder(unittest.TestCase):
    def test_leg_statuses_follow_their_names_not_the_table_order(self):
        unrecorded = row("request-stretch", "ipeak_sink_a", SS_HOT, 0.8, 0.9)
        with mock.patch.object(p, "LEGS", p.LEGS[::-1]):
            graded = p.grade(unrecorded, {"min": 0.85})
        self.assertEqual(
            (graded["schematic_status"], graded["extracted_status"], graded["status"]), ("fail", "pass", "fail")
        )


class Refusals(unittest.TestCase):
    """The projection refuses inputs it cannot vouch for instead of guessing."""

    @classmethod
    def setUpClass(cls):
        cls.report = json.loads(DECEMBER_REPORT.read_text())
        cls.limits = p.recorded_limits(cls.report, REPO_ROOT)

    def test_report_the_regrade_cannot_reproduce_is_refused(self):
        tampered = copy.deepcopy(self.report)
        target = next(r for r in tampered["delta"] if r["spec_row"] == SINK and r["corner_id"] == SS_HOT)
        # Accumulate mismatches to check which one the control reports first.
        for key in ("status", "extracted_status", "schematic_status"):
            target[key] = "pass"  # both recorded values still fail at 1.00 A
            message = f"gives {key} fail, which does not reproduce"
            with self.subTest(key=key), self.assertRaisesRegex(p.ProjectionError, message):
                p.project(tampered, self.limits)

    def test_request_that_no_longer_matches_the_report_hash_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            request = root / "bench" / "request-stretch.json"
            request.parent.mkdir()
            request.write_text(json.dumps({"measurements": [{"name": "ipeak_sink_a", "limits": {"min": 0.85}}]}))
            report = {
                "testbenches": [
                    {
                        "request": {"path": "bench/request-stretch.json", "scope": "repo"},
                        "request_sha256": "sha256:" + "0" * 64,
                    }
                ]
            }
            with self.assertRaisesRegex(p.ProjectionError, "request_sha256"):
                p.recorded_limits(report, root)
            report["testbenches"][0]["request_sha256"] = "sha256:" + hashlib.sha256(request.read_bytes()).hexdigest()
            self.assertEqual(p.recorded_limits(report, root), {("request-stretch", "ipeak_sink_a"): {"min": 0.85}})

    def test_default_report_is_the_one_the_manifest_cites_for_item_7(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest = root / "manifest.json"
            manifest.write_text(json.dumps({"evidence": {"7": {"file": "evidence/pex.json"}}}))
            self.assertEqual(p.cited_report_path(manifest, root), root / "evidence" / "pex.json")
            manifest.write_text(json.dumps({"evidence": {"5": []}}))
            with self.assertRaisesRegex(p.ProjectionError, "item 7"):
                p.cited_report_path(manifest, root)


if __name__ == "__main__":
    unittest.main()
