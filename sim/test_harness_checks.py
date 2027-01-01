#!/usr/bin/env python3
"""Regression tests for the harness's spec-check evaluation.

    python3 sim/test_harness_checks.py     # or: python3 -m unittest ...

Standard-library ``unittest`` only, and deliberately **PDK-free and
ngspice-free**: everything under test here is pure bound arithmetic over
already-collected measurements, so this suite runs on a bare runner (the
``test`` job in ``.github/workflows/ci.yml``) with nothing but ``python3``.
It follows ``sim/check_records.py``'s import convention -- put ``sim/`` on
``sys.path`` and import the ``harness`` package -- rather than requiring the
repo to be installed.

Why this file exists (issue #125)
---------------------------------

``spec/gate-driver.md`` §3 states two tiers for the same parameter:

    | Peak source/sink current | >= 0.5 A | 1 A stretch  |
    | Propagation delay        |  < 50 ns | < 25 ns      |

but ``report.evaluate_checks`` used to apply a single static ``min``/``max``
across the whole PVT grid. A testbench that opts into the 6 V ``vdrv``
stretch point (``"stretch": true``, ``extra_v``) therefore judged its
stretch corners against the *looser* nominal bound, and a point that misses
the stretch target was recorded PASS -- a failure mode that is invisible in
the record, because a loose check that passes looks exactly like a tight
check that passes.

The bug class is "a bound silently weaker than the one the record appears to
claim", so every test here pins an *observable* discrimination: the same
measured value must be judged differently at a stretch point than at a
nominal one, and the failure must name which bound it was judged against.
``test_recorded_6v_sink_currents_now_fail_the_stretch_target`` is the
regression proper -- it replays two real measurements from the committed
record ``sim/output-stage-drive/records/20260812-064304-03699ea.md`` that
were recorded PASS under the old single-bound behavior and must now fail.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SIM_DIR = Path(__file__).resolve().parent
REPO_ROOT = SIM_DIR.parent
sys.path.insert(0, str(SIM_DIR))

from harness import report, testbench as tb_mod  # noqa: E402
from harness.corners import CORNERS, PvtPoint, Rail, supply_points  # noqa: E402
from harness.runner import PointResult  # noqa: E402

#: The rail set the tests exercise: this repo's 5 V drive rail carrying
#: spec §3's 6 V stretch target as its opt-in ``extra_v`` point.
VDRV = Rail("vdrv", 5.0, 0.10, extra_v=(6.0,))
#: A second rail with no stretch point of its own, to prove a stretch bound
#: keys off ``extra_v`` and not merely off "some rail moved".
VLOGIC = Rail("vlogic", 3.3, 0.10)


def point(vdrv_v: float, temp_c: float = 125.0, corner: str = "ss") -> PvtPoint:
    return PvtPoint(corner=CORNERS[corner], temp_c=temp_c, supplies={"vdrv": vdrv_v})


def result(vdrv_v: float, measurements: dict, **kwargs) -> PointResult:
    return PointResult(point=point(vdrv_v, **kwargs), status="ok", measurements=measurements)


def outside(kind: str, limit: float | None) -> float:
    """A measurement just outside ``limit`` on its side.

    An unset side gets a value far outside every plausible bound: it must not
    fail even then.
    """
    if limit is None:
        return -1e9 if kind == "min" else 1e9
    return limit - 1.0 if kind == "min" else limit + 1.0


class SupplyPointsTests(unittest.TestCase):
    def test_zero_tolerance_yields_only_the_rounded_nominal(self) -> None:
        self.assertEqual(supply_points(3.30000049, 0.0), [3.3])

    def test_tolerance_is_required(self) -> None:
        with self.assertRaises(TypeError):
            supply_points(3.3)  # type: ignore[call-arg]


class IsStretchPointTests(unittest.TestCase):
    """Which grid points count as stretch points at all."""

    def test_extra_v_point_is_a_stretch_point(self):
        self.assertTrue(report.is_stretch_point(point(6.0), (VDRV,)))

    def test_nominal_and_tolerance_points_are_not(self):
        for volts in (4.5, 5.0, 5.5):
            with self.subTest(vdrv=volts):
                self.assertFalse(report.is_stretch_point(point(volts), (VDRV,)))

    def test_rail_without_extra_v_never_yields_a_stretch_point(self):
        # Same 6 V reading, but no rail declares 6 V as a stretch target:
        # nothing about the *value* makes a point a stretch point, only the
        # manifest's own opt-in extra_v.
        self.assertFalse(report.is_stretch_point(point(6.0), (Rail("vdrv", 5.0, 0.10),)))

    def test_unrelated_rail_is_ignored(self):
        pvt = PvtPoint(corner=CORNERS["tt"], temp_c=27.0, supplies={"vlogic": 3.3})
        self.assertFalse(report.is_stretch_point(pvt, (VDRV, VLOGIC)))

    def test_float_round_tripping_still_matches(self):
        # extra_v survives json -> float -> round(..., 6); the match must not
        # hinge on exact binary equality.
        self.assertTrue(report.is_stretch_point(point(round(6.0 * (1.0), 6)), (VDRV,)))


class NominalOnlyChecksTests(unittest.TestCase):
    """A check with no ``stretch`` key must behave exactly as it always did."""

    CHECKS = {"ipeak_sink_a": {"min": 0.5}}

    def test_passes_everywhere_when_above_the_nominal_bound(self):
        results = [result(v, {"ipeak_sink_a": 0.88}) for v in (4.5, 5.0, 5.5, 6.0)]
        failures = report.evaluate_checks(self.CHECKS, results, {}, (VDRV,))
        self.assertEqual(failures, [])

    def test_fails_at_a_stretch_point_too_when_below_the_nominal_bound(self):
        failures = report.evaluate_checks(
            self.CHECKS, [result(6.0, {"ipeak_sink_a": 0.4})], {}, (VDRV,)
        )
        self.assertEqual(len(failures), 1)
        self.assertEqual(failures[0]["bound"], "nominal")
        self.assertEqual(failures[0]["limit"], 0.5)

    def test_reading_equal_to_its_limit_passes(self):
        # Both per-point comparisons are strict: a reading fails only when it
        # is strictly outside its limit, on either side.
        checks = {"vout_v": {"min": 0.5, "max": 0.5}}

        def kinds(value):
            results = [result(5.0, {"vout_v": value})]
            return [f["kind"] for f in report.evaluate_checks(checks, results, {}, (VDRV,))]

        self.assertEqual(kinds(0.5), [])
        self.assertEqual(kinds(0.49), ["min"])
        self.assertEqual(kinds(0.51), ["max"])

    def test_measurement_absent_from_a_point_is_skipped(self):
        failures = report.evaluate_checks(self.CHECKS, [result(6.0, {})], {}, (VDRV,))
        self.assertEqual(failures, [])

    def test_non_ok_point_is_skipped(self):
        errored = PointResult(point=point(6.0), status="error", measurements={"ipeak_sink_a": 0.0})
        self.assertEqual(report.evaluate_checks(self.CHECKS, [errored], {}, (VDRV,)), [])


class StretchOverrideTests(unittest.TestCase):
    """The corner-scoped override: stricter bound at the stretch point only."""

    #: spec §3's peak-current row, as a testbench now states it.
    CURRENT = {"ipeak_sink_a": {"min": 0.5, "stretch": {"min": 1.0}}}
    #: spec §3's propagation-delay row.
    DELAY = {"tpdlh_s": {"max": 50e-9, "stretch": {"max": 25e-9}}}

    def test_same_value_passes_nominal_and_fails_stretch(self):
        """The discrimination this whole feature exists for."""
        value = {"ipeak_sink_a": 0.88}  # >= 0.5 A nominal, < 1 A stretch
        nominal_points = [result(v, value) for v in (4.5, 5.0, 5.5)]
        self.assertEqual(report.evaluate_checks(self.CURRENT, nominal_points, {}, (VDRV,)), [])

        failures = report.evaluate_checks(self.CURRENT, [result(6.0, value)], {}, (VDRV,))
        self.assertEqual(len(failures), 1)
        self.assertEqual(failures[0]["measurement"], "ipeak_sink_a")
        self.assertEqual(failures[0]["kind"], "min")
        self.assertEqual(failures[0]["bound"], "stretch")
        self.assertEqual(failures[0]["limit"], 1.0)
        self.assertEqual(failures[0]["value"], 0.88)
        self.assertEqual(failures[0]["at"], "ss_125c_vdrv6p00v")

    def test_stretch_point_meeting_the_stretch_bound_passes(self):
        failures = report.evaluate_checks(
            self.CURRENT, [result(6.0, {"ipeak_sink_a": 1.24})], {}, (VDRV,)
        )
        self.assertEqual(failures, [])

    def test_stretch_point_below_both_bounds_reports_the_stretch_limit(self):
        # Not two failures for one measurement at one point: the stretch bound
        # replaces the nominal one there, it does not stack with it.
        failures = report.evaluate_checks(
            self.CURRENT, [result(6.0, {"ipeak_sink_a": 0.2})], {}, (VDRV,)
        )
        self.assertEqual(len(failures), 1)
        self.assertEqual(failures[0]["limit"], 1.0)

    def test_max_side_override(self):
        value = {"tpdlh_s": 30e-9}  # < 50 ns nominal, > 25 ns stretch
        self.assertEqual(report.evaluate_checks(self.DELAY, [result(5.0, value)], {}, (VDRV,)), [])
        failures = report.evaluate_checks(self.DELAY, [result(6.0, value)], {}, (VDRV,))
        self.assertEqual(len(failures), 1)
        self.assertEqual(failures[0]["kind"], "max")
        self.assertEqual(failures[0]["bound"], "stretch")
        self.assertEqual(failures[0]["limit"], 25e-9)

    def test_omitted_side_falls_back_to_the_nominal_bound(self):
        checks = {"vout_max_v": {"min": 0.0, "max": 6.6, "stretch": {"min": 5.4}}}
        # At the stretch point the tightened min applies and the nominal max
        # is still enforced (it was not repeated in the override).
        failures = report.evaluate_checks(
            checks, [result(6.0, {"vout_max_v": 7.0})], {}, (VDRV,)
        )
        self.assertEqual(len(failures), 1)
        self.assertEqual(failures[0]["kind"], "max")
        self.assertEqual(failures[0]["limit"], 6.6)

        failures = report.evaluate_checks(
            checks, [result(6.0, {"vout_max_v": 5.0})], {}, (VDRV,)
        )
        self.assertEqual(len(failures), 1)
        self.assertEqual(failures[0]["kind"], "min")
        self.assertEqual(failures[0]["limit"], 5.4)

    def test_stretch_only_bound_leaves_nominal_points_unchecked(self):
        checks = {"ipeak_sink_a": {"stretch": {"min": 1.0}}}
        self.assertEqual(
            report.evaluate_checks(checks, [result(5.0, {"ipeak_sink_a": 0.1})], {}, (VDRV,)), []
        )
        self.assertEqual(
            len(report.evaluate_checks(checks, [result(6.0, {"ipeak_sink_a": 0.1})], {}, (VDRV,))),
            1,
        )

    def test_grid_spread_checks_are_unaffected(self):
        checks = {"ipeak_sink_a": {"min": 0.5, "stretch": {"min": 1.0}, "max_spread_pct": 10.0}}
        summary = {"ipeak_sink_a": {"n": 2, "spread_pct": 42.0}}
        failures = report.evaluate_checks(
            checks, [result(5.0, {"ipeak_sink_a": 1.5})], summary, (VDRV,)
        )
        self.assertEqual([f["kind"] for f in failures], ["max_spread_pct"])
        self.assertEqual(failures[0]["at"], "grid")

    def test_missing_spread_fails_each_configured_grid_bound_maximum_first(self):
        # A configured spread check with no spread to compare cannot be shown
        # to hold, so it fails. The order is the evaluator's own -- maximum
        # first -- whichever way round the manifest wrote the two keys.
        checks = {"vbias_drv": {"min_spread_pct": 3.0, "max_spread_pct": 10.0}}
        expected = [
            {"measurement": "vbias_drv", "kind": kind, "limit": limit, "value": None, "at": "grid"}
            for kind, limit in (("max_spread_pct", 10.0), ("min_spread_pct", 3.0))
        ]
        summaries = {
            "no summary entry": {},
            "no samples": report.summarize([], ["vbias_drv"]),
            # A zero mean leaves the relative spread undefined.
            "undefined spread": report.summarize(
                [result(5.0, {"vbias_drv": 0.0})], ["vbias_drv"]
            ),
        }
        for label, summary in summaries.items():
            with self.subTest(summary=label):
                self.assertIsNone((summary.get("vbias_drv") or {}).get("spread_pct"))
                self.assertEqual(
                    report.evaluate_checks(checks, [], summary, (VDRV,)), expected
                )

    def test_null_spread_limit_is_skipped_even_with_no_spread_to_compare(self):
        checks = {"vbias_drv": {"max_spread_pct": None, "min_spread_pct": 3.0}}
        failures = report.evaluate_checks(checks, [], {}, (VDRV,))
        self.assertEqual([f["kind"] for f in failures], ["min_spread_pct"])

    def test_spread_equal_to_its_limit_is_accepted(self):
        # Both grid comparisons are strict too: the spread fails only when it
        # is strictly over its maximum or strictly under its minimum.
        checks = {"vbias_drv": {"max_spread_pct": 10.0, "min_spread_pct": 10.0}}

        def kinds(spread_pct):
            summary = {"vbias_drv": {"n": 2, "spread_pct": spread_pct}}
            return [f["kind"] for f in report.evaluate_checks(checks, [], summary, (VDRV,))]

        self.assertEqual(kinds(10.0), [])
        self.assertEqual(kinds(10.5), ["max_spread_pct"])
        self.assertEqual(kinds(9.5), ["min_spread_pct"])

    def test_rails_argument_is_required(self):
        # Defaulting it would make every point look non-stretch, which is the
        # silent-loose-bound bug this feature closes. Keep it un-defaultable.
        with self.assertRaises(TypeError):
            report.evaluate_checks(self.CURRENT, [], {})  # type: ignore[call-arg]


class EffectiveLimitsTests(unittest.TestCase):
    """One resolver for a check's two tiers, read by every path (issue #733).

    ``testbench.effective_limits`` is the single interpretation of a check's
    ``min``/``max`` at one tier. ``report.evaluate_checks`` (the local
    evidence) and the KLT drive generators (the fleet requests) both call
    it, so the inheritance rule cannot be edited in one path and left behind
    in the other, grading a record and its request against different
    numbers. These tests pin the resolver's contract and that the
    evaluator's verdicts are exactly the limits it reads.
    """

    #: Per-point check shapes: those the committed manifests use, plus the
    #: two ways a side can be absent -- omitted (inherited from nominal) and
    #: explicit ``null`` (unset at that tier).
    SHAPES = {
        "nominal_only": {"min": 0.5},
        "both_sides": {"min": 0.0, "max": 6.6},
        "one_sided_override": {"min": 0.5, "stretch": {"min": 1.0}},
        "stretch_only": {"stretch": {"max": 25e-9}},
        "override_null_side": {"min": 0.5, "max": 2.0, "stretch": {"max": None}},
        "nominal_null_side": {"min": None, "max": 6.6, "stretch": {"min": 5.4}},
        "unbounded": {},
    }

    def test_omitted_side_inherits_the_nominal_bound(self):
        check = {"min": 0.5, "max": 2.0, "stretch": {"min": 1.0}}
        self.assertEqual(tb_mod.effective_limits(check, False), {"min": 0.5, "max": 2.0})
        self.assertEqual(tb_mod.effective_limits(check, True), {"min": 1.0, "max": 2.0})

    def test_explicit_null_is_an_unset_bound_not_an_inherited_one(self):
        # A side named as null is switched off at that tier; it does not fall
        # back to the nominal value the way an omitted side does.
        self.assertEqual(
            tb_mod.effective_limits({"min": 0.5, "max": 2.0, "stretch": {"max": None}}, True),
            {"min": 0.5},
        )
        self.assertEqual(tb_mod.effective_limits({"min": None, "max": 2.0}, False), {"max": 2.0})

    def test_only_per_point_bounds_resolve(self):
        # A stretch-only check is unbounded off the stretch tier, and the
        # grid-level spread keys are never per-point limits.
        self.assertEqual(tb_mod.effective_limits({"stretch": {"max": 25e-9}}, False), {})
        self.assertEqual(tb_mod.effective_limits({"stretch": {"max": 25e-9}}, True), {"max": 25e-9})
        for stretch in (False, True):
            self.assertEqual(tb_mod.effective_limits({"max_spread_pct": 10.0}, stretch), {})
            self.assertEqual(tb_mod.effective_limits({}, stretch), {})

    def test_evaluator_judges_each_point_at_the_resolved_limit(self):
        """Every shape at both tiers: the verdict is the resolver's number.

        A value just outside a bound the resolver reads fails with exactly
        that limit under the point's tier; a side the resolver leaves unset
        does not fail at all. 5.0 V is a nominal point, 6.0 V the stretch
        one -- where a check with an override is judged against, and
        tagged, its stretch tier, and a check without one keeps the nominal
        tier and its tag.
        """
        for name, check in self.SHAPES.items():
            for vdrv_v, stretch in ((5.0, False), (6.0, True)):
                sides = {"min": None, "max": None}
                sides.update(tb_mod.effective_limits(check, stretch))
                tier = "stretch" if stretch and check.get("stretch") else "nominal"
                for kind, limit in sides.items():
                    with self.subTest(shape=name, vdrv=vdrv_v, kind=kind):
                        failures = [
                            f
                            for f in report.evaluate_checks(
                                {name: check},
                                [result(vdrv_v, {name: outside(kind, limit)})],
                                {},
                                (VDRV,),
                            )
                            if f["kind"] == kind
                        ]
                        if limit is None:
                            self.assertEqual(failures, [])
                            continue
                        self.assertEqual(len(failures), 1)
                        self.assertEqual(failures[0]["limit"], limit)
                        self.assertEqual(failures[0]["bound"], tier)


class RecordedDataRegressionTests(unittest.TestCase):
    """Real measurements from a committed record, re-judged.

    ``sim/output-stage-drive/records/20260812-064304-03699ea.md`` recorded
    every point PASS. Two of its 6 V stretch points read below spec §3's 1 A
    stretch sink-current target and were passed by the 0.5 A nominal bound.
    """

    #: corner-id -> measured ipeak_sink_a, read off that record.
    RECORDED_6V_SINK = {
        ("ss", 125.0): 0.875334,
        ("sf", 125.0): 0.935921,
        ("tt", 27.0): 1.24179,
        ("ff", -40.0): 1.63609,
    }

    def setUp(self):
        self.tb = tb_mod.load(REPO_ROOT / "sim" / "output-stage-drive")

    def test_manifest_states_both_spec_tiers(self):
        checks = self.tb.checks
        for name in ("ipeak_source_a", "ipeak_sink_a"):
            self.assertEqual(checks[name]["min"], 0.5, name)
            self.assertEqual(checks[name]["stretch"]["min"], 1.0, name)
        for name in ("tpdlh_s", "tpdhl_s"):
            self.assertEqual(checks[name]["max"], 50e-9, name)
            self.assertEqual(checks[name]["stretch"]["max"], 25e-9, name)
        # spec §3's Rise/fall row has no stretch target ("—"), so trise/tfall
        # must NOT carry an invented one -- the nominal 50 ns bound applies
        # at the stretch corner too.
        for name in ("trise_s", "tfall_s"):
            self.assertEqual(checks[name]["max"], 50e-9, name)
            self.assertNotIn("stretch", checks[name], name)

    def test_recorded_6v_sink_currents_now_fail_the_stretch_target(self):
        results = [
            result(6.0, {"ipeak_sink_a": value}, temp_c=temp, corner=corner)
            for (corner, temp), value in self.RECORDED_6V_SINK.items()
        ]
        failures = report.evaluate_checks(self.tb.checks, results, {}, self.tb.rails)
        failed_at = {f["at"] for f in failures if f["measurement"] == "ipeak_sink_a"}
        self.assertEqual(failed_at, {"ss_125c_vdrv6p00v", "sf_125c_vdrv6p00v"})
        for failure in failures:
            self.assertEqual(failure["bound"], "stretch")
            self.assertEqual(failure["limit"], 1.0)

    def test_the_same_readings_pass_the_nominal_bound_at_a_non_stretch_point(self):
        # The old behavior, now confined to where it belongs: 0.875 A is a
        # legitimate PASS at 5.0 V and only at 5.0 V.
        results = [
            result(5.0, {"ipeak_sink_a": value}, temp_c=temp, corner=corner)
            for (corner, temp), value in self.RECORDED_6V_SINK.items()
        ]
        self.assertEqual(report.evaluate_checks(self.tb.checks, results, {}, self.tb.rails), [])


class ManifestValidationTests(unittest.TestCase):
    """A stretch bound that could never fire is a load error, not a no-op."""

    BASE = {
        "name": "unit-test",
        "netlist": "tb.spice",
        "rails": {"vdrv": {"nominal_v": 5.0, "tolerance": 0.1, "extra_v": [6.0]}},
        "stretch": True,
        "measure": {"ipeak_sink_a": "-minimum(i(vimeas))"},
        "checks": {"ipeak_sink_a": {"min": 0.5, "stretch": {"min": 1.0}}},
    }

    def load(self, **overrides):
        manifest = dict(self.BASE)
        manifest.update(overrides)
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            (directory / "tb.spice").write_text("* fragment\nR1 a 0 1k\n")
            (directory / "tb.json").write_text(json.dumps(manifest))
            return tb_mod.load(directory)

    def test_valid_manifest_loads(self):
        tb = self.load()
        self.assertEqual(tb.checks["ipeak_sink_a"]["stretch"], {"min": 1.0})

    def test_stretch_bound_without_an_opted_in_stretch_grid_is_rejected(self):
        with self.assertRaises(ValueError) as caught:
            self.load(stretch=False)
        self.assertIn("never runs a stretch point", str(caught.exception))

    def test_stretch_bound_without_a_rail_extra_v_is_rejected(self):
        with self.assertRaises(ValueError) as caught:
            self.load(rails={"vdrv": {"nominal_v": 5.0, "tolerance": 0.1}})
        self.assertIn("extra_v", str(caught.exception))

    def test_misspelled_check_key_is_rejected(self):
        with self.assertRaises(ValueError) as caught:
            self.load(checks={"ipeak_sink_a": {"minimum": 0.5}})
        self.assertIn("unknown key", str(caught.exception))
        self.assertTrue(
            str(caught.exception).endswith(
                "check 'ipeak_sink_a' has unknown key(s) 'minimum'; known keys: "
                "min, max, max_spread_pct, min_spread_pct, stretch, description"
            ),
            str(caught.exception),
        )

    def test_misspelled_stretch_key_is_rejected(self):
        with self.assertRaises(ValueError) as caught:
            self.load(checks={"ipeak_sink_a": {"min": 0.5, "stretch": {"minimum": 1.0}}})
        self.assertIn("unknown key", str(caught.exception))
        self.assertTrue(
            str(caught.exception).endswith(
                "check 'ipeak_sink_a''s 'stretch' has unknown key(s) 'minimum'; a stretch "
                "override may only scope the per-point bounds: min, max"
            ),
            str(caught.exception),
        )

    def test_spread_check_may_not_be_scoped_to_the_stretch_corner(self):
        for key in ("max_spread_pct", "min_spread_pct"):
            with self.subTest(key=key):
                with self.assertRaises(ValueError) as caught:
                    self.load(checks={"ipeak_sink_a": {"min": 0.5, "stretch": {key: 1.0}}})
                self.assertIn(f"'stretch' has unknown key(s) {key!r}", str(caught.exception))

    def test_empty_or_non_object_stretch_is_rejected(self):
        for bad in ({}, 1.0, "1.0", [1.0]):
            with self.subTest(stretch=bad):
                with self.assertRaises(ValueError):
                    self.load(checks={"ipeak_sink_a": {"min": 0.5, "stretch": bad}})

    def test_every_committed_manifest_still_loads(self):
        for directory in tb_mod.discover(REPO_ROOT / "sim"):
            with self.subTest(experiment=directory.name):
                tb_mod.load(directory)


class NamedRailToleranceTests(unittest.TestCase):
    """A named rail's implicit tolerance is the harness's shared default."""

    # The shared default is set before harness.testbench is first imported,
    # so the probe sees whatever that module binds at import time.
    PROBE = (
        "import json, sys\n"
        "sys.path.insert(0, sys.argv[1])\n"
        "from harness import corners\n"
        "corners.DEFAULT_SUPPLY_TOLERANCE = float(sys.argv[2])\n"
        "from harness import testbench\n"
        "rails = testbench.load(sys.argv[3]).rails\n"
        "print(json.dumps({r.name: r.tolerance for r in rails}))\n"
    )

    def tolerances(self, default):
        """Load a manifest in a fresh interpreter using ``default``."""
        manifest = {
            "name": "unit-test",
            "netlist": "tb.spice",
            "rails": {
                "omitted": {"nominal_v": 5.0},
                "zero": {"nominal_v": 5.0, "tolerance": 0},
                "override": {"nominal_v": 5.0, "tolerance": 0.2},
            },
            "measure": {"ipeak_sink_a": "-minimum(i(vimeas))"},
        }
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            (directory / "tb.spice").write_text("* fragment\nR1 a 0 1k\n")
            (directory / "tb.json").write_text(json.dumps(manifest))
            proc = subprocess.run(
                [sys.executable, "-c", self.PROBE, str(SIM_DIR), str(default), tmp],
                check=True,
                stdout=subprocess.PIPE,
                text=True,
            )
        return json.loads(proc.stdout)

    def test_omitted_tolerance_follows_the_shared_default(self):
        for default in (0.10, 0.05):
            with self.subTest(default=default):
                self.assertEqual(
                    self.tolerances(default),
                    {"omitted": default, "zero": 0.0, "override": 0.2},
                )


class RecordRenderingTests(unittest.TestCase):
    """The record must say which bound each point was judged against."""

    #: spec §3's peak-current row: the two tiers the record must tell apart.
    CURRENT = {"ipeak_sink_a": {"min": 0.5, "stretch": {"min": 1.0}}}

    def record_fragment(self, value: float, vdrv_v: float, checks: dict = CURRENT) -> str:
        results = [result(vdrv_v, {"ipeak_sink_a": value})]
        summary = report.summarize(results, ["ipeak_sink_a"])
        failures = report.evaluate_checks(checks, results, summary, (VDRV,))
        record = {
            "checks": {"spec": checks, "passed": not failures, "failures": failures},
            "summary": summary,
            "results": tuple(results),
            "status": "fail" if failures else "pass",
        }
        return "\n".join(report._result_lines(record))

    def test_stretch_failure_is_tagged_and_limits_column_shows_both_tiers(self):
        text = self.record_fragment(0.88, 6.0)
        self.assertIn("FAIL", text)
        self.assertIn("min [stretch]=1", text)
        self.assertIn("min=0.5, stretch min=1", text)

    def test_same_value_renders_pass_at_a_nominal_point(self):
        text = self.record_fragment(0.88, 5.0)
        self.assertIn("| PASS |", text)
        self.assertNotIn("FAIL", text)

    def test_limits_column_lists_every_bound_in_one_fixed_order(self):
        # Per-point bounds, then the grid spreads, then the stretch override
        # -- in that order however the manifest wrote the keys.
        check = {
            "description": "free text, not a limit",
            "min_spread_pct": 1.0,
            "stretch": {"max": 1.5, "min": 1.0},
            "max_spread_pct": 50.0,
            "max": 2.0,
            "min": 0.5,
        }
        text = self.record_fragment(1.2, 6.0, {"ipeak_sink_a": check})
        self.assertIn(
            "| min=0.5, max=2, max_spread_pct=50, min_spread_pct=1, stretch min=1, max=1.5 |",
            text,
        )
        self.assertNotIn("description", text)


class BoundDefinitionTests(unittest.TestCase):
    """A bound is defined once, for the validator, the evaluator and the record.

    ``testbench.POINT_BOUNDS`` and ``testbench.GRID_BOUNDS`` pair each bound
    with the comparison that fails it, and the accepted keys, the grading
    loops and the record's limits column are all read off those two mappings
    (issue #2374). Listed separately, an edit could leave a bound accepted at
    load time and printed in the limits column while nothing compared against
    it -- a record that reads as enforced and is not, which is the bug class
    this whole file exists for. So this pins the behavior, not the wiring:
    every key the validator accepts as a bound must fail a violating
    observation and appear in the record.
    """

    #: The keys of a ``checks`` entry that are not bounds.
    NOT_BOUNDS = ("stretch", "description")

    @staticmethod
    def observations(key: str) -> tuple[float, float]:
        """(violating, satisfying) observations for a bound of 1.0.

        Stated from the key's documented meaning rather than read from the
        mappings under test: a ``min*`` bound is a floor, a ``max*`` bound a
        ceiling.
        """
        return (0.5, 2.0) if key.startswith("min") else (2.0, 0.5)

    def grade(self, check: dict, observed: float, vdrv_v: float) -> tuple[list[dict], str]:
        """Failures and the record fragment with ``observed`` as both the
        one point's reading and the grid's spread, so a bound of either
        scope is judged against it."""
        checks = {"m": check}
        results = [result(vdrv_v, {"m": observed})]
        summary = report.summarize(results, ["m"])
        summary["m"]["spread_pct"] = observed
        failures = report.evaluate_checks(checks, results, summary, (VDRV,))
        record = {
            "checks": {"spec": checks, "failures": failures},
            "summary": summary,
            "results": tuple(results),
            "status": "fail" if failures else "pass",
        }
        return failures, "\n".join(report._result_lines(record))

    def test_accepted_keys_and_their_order_are_unchanged(self):
        # The order is user-visible: it is the "known keys" list in the load
        # error and the order of the record's limits column.
        self.assertEqual(
            tb_mod.CHECK_KEYS,
            ("min", "max", "max_spread_pct", "min_spread_pct", "stretch", "description"),
        )
        self.assertEqual(tb_mod.STRETCH_KEYS, ("min", "max"))

    def test_every_accepted_bound_is_graded_and_shown_on_the_record(self):
        bounds = [key for key in tb_mod.CHECK_KEYS if key not in self.NOT_BOUNDS]
        self.assertEqual(len(bounds), 4)
        for key in bounds:
            violating, satisfying = self.observations(key)
            with self.subTest(bound=key):
                failures, text = self.grade({key: 1.0}, violating, 5.0)
                self.assertEqual([f["kind"] for f in failures], [key])
                self.assertEqual(failures[0]["limit"], 1.0)
                self.assertEqual(failures[0]["value"], violating)
                self.assertIn(f"| {key}=1 |", text)
                self.assertIn(f"m {key}=1 (got {report.sigfig(violating, 6)})", text)

                failures, text = self.grade({key: 1.0}, satisfying, 5.0)
                self.assertEqual(failures, [])
                self.assertIn(f"| {key}=1 |", text)

    def test_every_accepted_stretch_bound_is_graded_and_shown_on_the_record(self):
        for key in tb_mod.STRETCH_KEYS:
            violating, satisfying = self.observations(key)
            with self.subTest(bound=key):
                failures, text = self.grade({"stretch": {key: 1.0}}, violating, 6.0)
                self.assertEqual([(f["kind"], f["bound"]) for f in failures], [(key, "stretch")])
                self.assertIn(f"| stretch {key}=1 |", text)
                self.assertIn(f"m {key} [stretch]=1 (got {report.sigfig(violating, 6)})", text)

                failures, _ = self.grade({"stretch": {key: 1.0}}, satisfying, 6.0)
                self.assertEqual(failures, [])


class WorkingTreeDirtyTests(unittest.TestCase):
    """``working_tree_dirty()`` vs the append-only evidence class (issue #516).

    Since #333 each run also writes an untracked evidence manifest to
    ``manifests/artifacts/<bench>-<rid>.manifest.json``. That manifest is run
    output, not an input, so the *second* of two back-to-back runs must not
    be flagged "taken against a dirty working tree" merely because the first
    run's manifest is sitting untracked in the tree. Each test builds a
    throwaway git repo so the pins are hermetic -- no checkout state, no
    commits, and (where a rename line is exercised) a local identity that
    does not depend on machine git config.
    """

    #: Commit identity passed inline so the fixture never reads machine git
    #: config (which may not exist on a bare CI runner).
    IDENTITY = ("-c", "user.name=t", "-c", "user.email=t@example.com")

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.repo = Path(self._tmp.name) / "repo"
        (self.repo / "sim" / "harness").mkdir(parents=True)
        (self.repo / "manifests" / "artifacts").mkdir(parents=True)
        (self.repo / "docs").mkdir(parents=True)
        self._git("init", "-q", ".")
        # The real repo tracks a skeleton under each of these directories
        # (manifests/artifacts/README.md among them), so ``git status
        # --porcelain`` lists later untracked files individually instead of
        # collapsing each wholly-untracked directory into one ``?? dir/``
        # line. Committing the same skeleton here keeps the fixture faithful
        # and the pins about individual paths.
        self._touch("manifests/artifacts/README.md", "# manifests\n")
        self._touch("sim/harness/.gitkeep")
        self._touch("docs/.gitkeep")
        self._git("add", "-A")
        self._git("commit", "-q", "-m", "fixture skeleton")

    def _git(self, *args: str) -> None:
        subprocess.run(
            ("git", *self.IDENTITY, *args),
            cwd=str(self.repo),
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

    def _touch(self, rel: str, text: str = "x\n") -> None:
        path = self.repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def test_untracked_manifest_alone_is_not_dirty(self):
        rel = "manifests/artifacts/level-shifter-20261116-080655-962d2d1.manifest.json"
        self._touch(rel)
        self.assertFalse(report.working_tree_dirty(self.repo))

    def test_manifest_readme_is_still_an_input(self):
        self._touch("manifests/artifacts/README.md", "edited prose\n")
        self.assertTrue(report.working_tree_dirty(self.repo))

    def test_manifest_subdirectory_is_not_evidence(self):
        self._touch("manifests/artifacts/sub/x.manifest.json")
        self.assertTrue(report.working_tree_dirty(self.repo))

    def test_manifest_elsewhere_outside_the_tree_root_is_dirty(self):
        self._touch("docs/manifests/artifacts/x.manifest.json")
        self.assertTrue(report.working_tree_dirty(self.repo))

    def test_non_evidence_file_is_dirty(self):
        self._touch("sim/harness/x.py")
        self.assertTrue(report.working_tree_dirty(self.repo))

    def test_per_bench_evidence_dirs_are_still_excluded(self):
        # A prior run's record is tracked, as it is in the real tree; the
        # next run's fresh evidence lands untracked alongside it.
        self._touch("sim/level-shifter-oxide-safety/records/prior-run.md")
        self._git("add", "-A")
        self._git("commit", "-q", "-m", "prior run")
        self._touch("sim/level-shifter-oxide-safety/records/20261116-080900-962d2d1.md")
        self._touch(
            "sim/level-shifter-oxide-safety/corners/"
            "20261116-080900-962d2d1/tt-27c-5v0-3v3.log"
        )
        self.assertFalse(report.working_tree_dirty(self.repo))

    def test_quoted_manifest_path_is_not_dirty(self):
        self._touch("manifests/artifacts/foo bar.manifest.json")
        self.assertFalse(report.working_tree_dirty(self.repo))

    def test_rename_into_manifests_artifacts_is_not_dirty(self):
        self._touch("sim/harness/moved.py")
        self._git("add", "-A")
        self._git("commit", "-q", "-m", "fixture")
        self._git("mv", "sim/harness/moved.py", "manifests/artifacts/moved.manifest.json")
        self.assertFalse(report.working_tree_dirty(self.repo))

    def test_rename_to_a_non_evidence_path_under_manifests_is_dirty(self):
        self._touch("sim/harness/moved.py")
        self._git("add", "-A")
        self._git("commit", "-q", "-m", "fixture")
        self._git("mv", "sim/harness/moved.py", "manifests/artifacts/notes.md")
        self.assertTrue(report.working_tree_dirty(self.repo))

    def test_unstaged_edit_to_tracked_record_is_not_dirty(self):
        # An unstaged edit's status line starts with a space (" M"); that
        # leading space must not be mistaken for padding and eat the first
        # character of the path.
        self._touch("sim/level-shifter-oxide-safety/records/prior-run.md")
        self._git("add", "-A")
        self._git("commit", "-q", "-m", "prior run")
        self._touch("sim/level-shifter-oxide-safety/records/prior-run.md", "edited\n")
        self.assertFalse(report.working_tree_dirty(self.repo))

    def test_first_untracked_record_in_new_bench_dir_is_not_dirty(self):
        # A wholly-untracked bench directory must not collapse into a single
        # "?? sim/<bench>/" entry that hides the records/ path inside it.
        self._touch("sim/brand-new-bench/records/20261123-080000-962d2d1.md")
        self.assertFalse(report.working_tree_dirty(self.repo))

    def test_literal_rename_arrow_in_input_path_is_dirty(self):
        # The " -> " inside this path is a literal directory name, not a
        # rename arrow; the file is an input under docs/, and the text after
        # the arrow merely looks like an evidence path.
        rel = "docs/refs -> sim/bench/records/run.md"
        self._touch(rel)
        self._git("add", "-A")
        self._git("commit", "-q", "-m", "fixture")
        self._touch(rel, "edited\n")
        self.assertTrue(report.working_tree_dirty(self.repo))


if __name__ == "__main__":
    unittest.main(verbosity=2)
