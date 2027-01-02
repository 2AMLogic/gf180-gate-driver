#!/usr/bin/env python3
"""Regression tests for ``sim/harness/campaign.py``.

    python3 sim/test_harness_campaign.py    # or: python3 -m unittest ...

Standard-library ``unittest`` only, and deliberately **PDK-free and
ngspice-free** (the convention ``sim/test_harness_checks.py`` and
``sim/test_harness_runner.py`` set): the campaign driver's only contact with
ngspice is through ``runner.run_point`` / ``runner.run_samples``, which these
tests stub, so the suite runs on a bare runner with nothing but ``python3``.

Why this file exists (issue #258)
---------------------------------

Three mismatch campaigns (``sim/gate-driver-indrv-mismatch``,
``sim/level-shifter-inb-mismatch``, ``sim/output-stage-taper-mismatch``) each
carried their own byte-identical copy of the campaign driver, the
``PointOutcome`` accessors and the evidence writers; ``harness/campaign.py``
is the single shared implementation they now call.

Those writers emit **committed evidence** -- ``sim/`` is append-only per
CLAUDE.md -- so the thing worth pinning is not "it runs" but the exact bytes:
a silently reformatted log banner or CSV sidecar would land in the evidence
tree looking like a new measurement rather than a formatting change. Every
assertion here is therefore on literal output, and on the leg structure
(1 plain baseline + 2 differently-seeded zero-sigma controls + N derived-seed
draws) that decision record 0017 ratifies.
"""

from __future__ import annotations

import contextlib
import csv
import datetime as _dt
import hashlib
import io
import os
import re
import statistics
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

SIM_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SIM_DIR))

import mismatch_body_fixture as fixture  # noqa: E402
from harness import campaign  # noqa: E402
from harness import cli as harness_cli  # noqa: E402
from harness import corners as corners_mod  # noqa: E402
from harness import montecarlo as harness_montecarlo  # noqa: E402
from harness import report as harness_report  # noqa: E402
from harness import runner as harness_runner  # noqa: E402
from harness import script_helpers  # noqa: E402
from harness.corners import CORNERS, PvtPoint, Rail  # noqa: E402
from harness.evidence_lint import parse_corner_id  # noqa: E402
from harness.montecarlo import CONTROL_SAMPLE, MismatchSample, sample_seed  # noqa: E402
from harness.pdk import Pdk  # noqa: E402
from harness.runner import PointResult  # noqa: E402
from harness.testbench import Testbench  # noqa: E402

_TB = Testbench(
    directory=SIM_DIR / "fake-experiment" / "testbench",
    name="fake-experiment",
    netlist=SIM_DIR / "fake-experiment" / "testbench" / "fake_tb.spice",
    rails=(Rail("vdrv", 5.0, 0.10),),
    analyses=("tran 10p 100n",),
    measure={"vout": "v(vout)"},
)

_PDK = Pdk(path=Path("/nonexistent/gf180mcuD"), variant="gf180mcuD", source="test")

_POINT = PvtPoint(corner=CORNERS["tt"], temp_c=27.0, supplies={"vdrv": 5.0})

_STAMP = _dt.datetime(2026, 1, 2, 3, 4, 5, tzinfo=_dt.timezone.utc)

_BASE_SEED = 20260101

_NGSPICE = "ngspice-47 : fake build for tests"


def _result(point, value, status="ok", output="raw\n") -> PointResult:
    return PointResult(
        point=point,
        status=status,
        measurements={"vout": value} if status == "ok" else {},
        message="" if status == "ok" else "aborted",
        output=output,
    )


def _outcome(values, control=5.0, baseline=5.0, statuses=None) -> campaign.PointOutcome:
    """A `PointOutcome` over synthetic draws, without running anything."""
    statuses = statuses or ["ok"] * len(values)
    def leg(sample, seed, value, status="ok"):
        mc = MismatchSample(sample=sample, seed=seed)
        return (mc, _result(harness_montecarlo.mc_point(_POINT, mc), value, status))

    controls = [leg(CONTROL_SAMPLE, 1, control), leg(CONTROL_SAMPLE, 2, control)]
    samples = [
        leg(i + 1, 100 + i, v, status)
        for i, (v, status) in enumerate(zip(values, statuses))
    ]
    return campaign.PointOutcome(_POINT, _result(_POINT, baseline), controls, samples)


class StubRunner:
    """Replaces ``runner.run_point``/``run_samples`` for the driver tests."""

    def __init__(self):
        self.point_calls = []
        self.sample_calls = []

    def run_point(self, tb, pdk, point, workdir, mc=None, keep_output=False, **kwargs):
        self.point_calls.append((point, mc, workdir, keep_output))
        return _result(point, 5.0 + 0.001 * len(self.point_calls))

    def run_samples(self, tb, pdk, samples, workdir, jobs=1, on_result=None, **kwargs):
        self.sample_calls.append((samples, jobs))
        results = []
        for index, (point, mc) in enumerate(samples):
            result = _result(point, 5.0 + 0.01 * index)
            results.append(result)
            if on_result is not None:
                on_result(result)
        return results


class _StubRunnerCase(unittest.TestCase):
    """Installs `StubRunner` over `runner.run_point`/`run_samples` for one test.

    Every class that drives the Testbench-based campaign driver stops it at
    the same boundary, so the patch/restore pair is wired once here; a
    subclass reads `self.stub` for the calls the driver made.
    """

    def setUp(self):
        self.stub = StubRunner()
        self._saved = (harness_runner.run_point, harness_runner.run_samples)
        harness_runner.run_point = self.stub.run_point
        harness_runner.run_samples = self.stub.run_samples
        self.addCleanup(self._restore)

    def _restore(self):
        harness_runner.run_point, harness_runner.run_samples = self._saved


class _ProgressAndOutcomeChecks:
    """Checks shared by both point campaign drivers. Each concrete class
    supplies `_run`. Not a `TestCase`, so it is never collected on its own."""

    def test_progress_is_called_once_per_run(self):
        _outcome, seen = self._run(n_samples=4)
        self.assertEqual(len(seen), 3 + 4)

    def test_outcome_cls_is_honored(self):
        class Custom(campaign.PointOutcome):
            pass

        outcome, _seen = self._run(outcome_cls=Custom)
        self.assertIsInstance(outcome, Custom)


class RunPointCampaignTests(_ProgressAndOutcomeChecks, _StubRunnerCase):
    """The ratified three-leg negative control + derived-seed draw structure."""

    def _run(self, index=3, n_samples=4, outcome_cls=campaign.PointOutcome):
        seen = []
        with tempfile.TemporaryDirectory() as tmp:
            outcome = campaign.run_point_campaign(
                _TB, _PDK, _POINT, index, n_samples, Path(tmp), 1, seen.append,
                base_seed=_BASE_SEED,
                outcome_cls=outcome_cls,
            )
        return outcome, seen

    def test_one_baseline_and_two_controls_run_as_single_points(self):
        self._run()
        # Leg 1 is the plain deck (mc=None); legs 2 and 3 are the zero-sigma
        # controls -- all three go through run_point, never run_samples.
        self.assertEqual(len(self.stub.point_calls), 3)
        self.assertIsNone(self.stub.point_calls[0][1])
        self.assertEqual(
            [call[1].sample for call in self.stub.point_calls[1:]],
            [CONTROL_SAMPLE, CONTROL_SAMPLE],
        )

    def test_the_two_controls_carry_different_seeds(self):
        # Two controls at the *same* seed would only show repeatability;
        # decision record 0017 wants determinism, so the seeds must differ.
        self._run()
        seeds = [call[1].seed for call in self.stub.point_calls[1:]]
        expected = sample_seed(_BASE_SEED, 3, CONTROL_SAMPLE)
        self.assertEqual(seeds, [expected, expected + campaign.CONTROL_SEED_OFFSET])

    def test_every_run_keeps_its_raw_output(self):
        # The campaign writes only the cited samples' logs, so it needs the
        # raw text back on the result rather than on disk per draw.
        self._run()
        self.assertTrue(all(call[3] for call in self.stub.point_calls))

    def test_draw_seeds_are_derived_from_base_seed_and_point_index(self):
        self._run(index=3, n_samples=4)
        (samples, _jobs) = self.stub.sample_calls[0]
        self.assertEqual([mc.sample for _, mc in samples], [1, 2, 3, 4])
        self.assertEqual(
            [mc.seed for _, mc in samples],
            [sample_seed(_BASE_SEED, 3, s) for s in (1, 2, 3, 4)],
        )


class RunDevicePointCampaignTests(_ProgressAndOutcomeChecks, unittest.TestCase):
    """The device-level driver (issue #276): the identical three-leg
    negative-control + derived-seed draw skeleton as `RunPointCampaignTests`
    above, but parameterized over a "run one sample" callable instead of
    `runner.run_point`/`run_samples` -- the shape
    `sim/low-side-power-switch-ronw-mismatch/run_ronw_mismatch.py` now
    reuses instead of carrying its own copy."""

    @staticmethod
    def _stub_run_sample(mc):
        """Deterministic in `mc` alone (no shared mutable state), so this is
        safe to call concurrently from the `jobs > 1` thread-pool path."""
        seed = 0 if mc is None else mc.seed
        return _result(_POINT, 5.0 + seed * 1e-6)

    def _run(self, index=3, n_samples=4, jobs=1, outcome_cls=campaign.PointOutcome):
        seen = []
        outcome = campaign.run_device_point_campaign(
            _POINT, index, n_samples, jobs, seen.append, self._stub_run_sample,
            base_seed=_BASE_SEED,
            outcome_cls=outcome_cls,
        )
        return outcome, seen

    def test_the_two_controls_carry_different_seeds(self):
        # Two controls at the *same* seed would only show repeatability;
        # decision record 0017 wants determinism, so the seeds must differ.
        outcome, _seen = self._run(index=3)
        seeds = [mc.seed for mc, _r in outcome.controls]
        expected = sample_seed(_BASE_SEED, 3, CONTROL_SAMPLE)
        self.assertEqual(seeds, [expected, expected + campaign.CONTROL_SEED_OFFSET])

    def test_draw_seeds_are_derived_from_base_seed_and_point_index(self):
        outcome, _seen = self._run(index=3, n_samples=4)
        self.assertEqual([mc.sample for mc, _r in outcome.samples], [1, 2, 3, 4])
        self.assertEqual(
            [mc.seed for mc, _r in outcome.samples],
            [sample_seed(_BASE_SEED, 3, s) for s in (1, 2, 3, 4)],
        )

    def test_baseline_is_run_with_mc_none(self):
        outcome, _seen = self._run()
        self.assertEqual(outcome.baseline.measurements["vout"], 5.0)

    def test_parallel_draws_preserve_input_order(self):
        # ThreadPoolExecutor.map returns results in the order the iterable
        # was given, not completion order -- a Monte Carlo record's seed
        # table must stay deterministic regardless of jobs > 1 scheduling.
        outcome, _seen = self._run(index=1, n_samples=6, jobs=3)
        expected_seeds = [sample_seed(_BASE_SEED, 1, s) for s in range(1, 7)]
        self.assertEqual([mc.seed for mc, _r in outcome.samples], expected_seeds)
        self.assertEqual(
            [round(r.measurements["vout"], 6) for _mc, r in outcome.samples],
            [round(5.0 + seed * 1e-6, 6) for seed in expected_seeds],
        )


class SharedSeedPolicyTests(_StubRunnerCase):
    """Both drivers derive one PVT point's seeds from a single shared plan
    (issue #578): whichever execution layer ran the point, a record must be
    able to reproduce any draw it cites from the same `base_seed`, `index`
    and `control_seed_offset`. A nondefault offset is the sharpest thing to
    pin -- it exercises the one argument the module default hides."""

    OFFSET = 123_456  # deliberately not campaign.CONTROL_SEED_OFFSET

    def test_both_drivers_seed_a_point_identically(self):
        with tempfile.TemporaryDirectory() as tmp:
            tb_outcome = campaign.run_point_campaign(
                _TB, _PDK, _POINT, 2, 2, Path(tmp), 1, lambda _r: None,
                base_seed=_BASE_SEED, control_seed_offset=self.OFFSET,
            )
        dev_outcome = campaign.run_device_point_campaign(
            _POINT, 2, 2, 1, lambda _r: None,
            RunDevicePointCampaignTests._stub_run_sample,
            base_seed=_BASE_SEED, control_seed_offset=self.OFFSET,
        )
        expected_control = sample_seed(_BASE_SEED, 2, CONTROL_SAMPLE)
        for outcome in (tb_outcome, dev_outcome):
            self.assertEqual(
                [mc.seed for mc, _r in outcome.controls],
                [expected_control, expected_control + self.OFFSET],
            )
            self.assertEqual(
                [mc.seed for mc, _r in outcome.samples],
                [sample_seed(_BASE_SEED, 2, s) for s in (1, 2)],
            )
        self.assertEqual(
            [mc.seed for mc, _r in tb_outcome.samples],
            [mc.seed for mc, _r in dev_outcome.samples],
        )


class PointOutcomeTests(unittest.TestCase):
    def test_non_converged_draws_are_excluded_from_ok(self):
        outcome = _outcome([5.1, 5.2, 5.3], statuses=["ok", "failed", "ok"])
        self.assertEqual(len(outcome.ok), 2)
        self.assertEqual(outcome.values("vout"), [5.1, 5.3])

    def test_worst_is_the_highest_converged_draw(self):
        outcome = _outcome([5.1, 5.9, 5.3])
        mc, result = outcome.worst("vout")
        self.assertEqual(result.measurements["vout"], 5.9)
        self.assertEqual(mc.sample, 2)

    def test_worst_is_none_when_nothing_converged(self):
        outcome = _outcome([5.1], statuses=["failed"])
        self.assertIsNone(outcome.worst("vout"))

    def test_controls_agree_and_match_baseline(self):
        outcome = _outcome([5.1], control=5.0, baseline=5.0)
        self.assertTrue(outcome.controls_agree)
        self.assertTrue(outcome.control_matches_baseline)

    def test_a_baseline_that_differs_from_the_control_is_reported(self):
        # The strong negative control: a mismatch-off deck that does not
        # reproduce the plain deck must not read as PASS.
        outcome = _outcome([5.1], control=5.0, baseline=5.000001)
        self.assertTrue(outcome.controls_agree)
        self.assertFalse(outcome.control_matches_baseline)

    def test_an_empty_measurement_set_never_counts_as_agreement(self):
        outcome = _outcome([5.1], statuses=["ok"])
        outcome.controls[0][1].measurements.clear()
        outcome.controls[1][1].measurements.clear()
        self.assertFalse(outcome.controls_agree)


class SigmaSummaryTests(unittest.TestCase):
    """The narrative's σ range, fed by the distribution table's sigmas."""

    @staticmethod
    def _sigmas(*outcomes):
        _rows, _worst, sigmas = campaign.distribution_table_rows(
            outcomes, "vout", metric_of=lambda hi: hi, within_of=lambda m: True,
        )
        return sigmas

    def test_reports_the_min_and_max_per_point_sigma_in_microvolts(self):
        tight = _outcome([5.000000, 5.000001, 5.000002])
        loose = _outcome([5.00000, 5.00001, 5.00002])
        summary = campaign.sigma_range_summary(self._sigmas(tight, loose))
        self.assertEqual(summary, "1–10 µV")

    def test_a_single_draw_per_point_has_no_sigma(self):
        sigmas = self._sigmas(_outcome([5.0]))
        self.assertEqual(sigmas, [])
        self.assertEqual(campaign.sigma_range_summary(sigmas), "n/a")

    def test_identical_draws_contribute_a_real_zero(self):
        sigmas = self._sigmas(_outcome([5.0, 5.0]), _outcome([5.0]))
        self.assertEqual(sigmas, [0.0])
        self.assertEqual(campaign.sigma_range_summary(sigmas), "0–0 µV")


class FormatterTests(unittest.TestCase):
    """`sigfig`/`mv` set the literal text of every recorded record table."""

    def test_sigfig_is_six_significant_figures_by_default(self):
        self.assertEqual(campaign.sigfig(6.002661234), "6.00266")

    def test_sigfig_honors_a_wider_digit_count(self):
        self.assertEqual(campaign.sigfig(6.002661234, 10), "6.002661234")

    def test_sigfig_switches_to_exponent_form_for_small_magnitudes(self):
        self.assertEqual(campaign.sigfig(1.2345e-06), "1.234500e-06")

    def test_sigfig_reports_a_missing_value_as_na(self):
        self.assertEqual(campaign.sigfig(None), "n/a")

    def test_mv_is_a_signed_millivolt_string_to_three_decimals(self):
        self.assertEqual(campaign.mv(0.0355), "+35.500")
        self.assertEqual(campaign.mv(-0.00266), "-2.660")
        self.assertEqual(campaign.mv(None), "n/a")

    def test_campaign_sigfig_is_the_report_formatter_re_exported(self):
        # One implementation (issue #640): `campaign` re-exports `report.sigfig`
        # rather than carrying a second copy of the same formatting rule.
        self.assertIs(campaign.sigfig, harness_report.sigfig)
        self.assertIn("sigfig", campaign.__all__)

    def test_report_sigfig_defaults_to_six_digits(self):
        for value in (None, 6.002661234, 1.2345e-06, 0.0, -0.0025, 123456.7,
                      42, "vout", 5.5, 1e5, 999.999):
            with self.subTest(value=value):
                self.assertEqual(harness_report.sigfig(value), harness_report.sigfig(value, 6))

    def test_report_sigfig_matches_the_former_campaign_copy(self):
        # The literal strings the old `campaign.sigfig` tests pinned.
        self.assertEqual(harness_report.sigfig(6.002661234), "6.00266")
        self.assertEqual(harness_report.sigfig(6.002661234, 10), "6.002661234")
        self.assertEqual(harness_report.sigfig(1.2345e-06), "1.234500e-06")
        self.assertEqual(harness_report.sigfig(None), "n/a")
        self.assertEqual(harness_report.sigfig(1.5e5), "1.500000e+05")
        self.assertEqual(harness_report.sigfig(7), "7")


class LogHeaderTests(unittest.TestCase):
    """The provenance banner prepended to every committed corner log."""

    def _baseline(self, **kwargs) -> str:
        return campaign.baseline_log_header(
            _PDK, _TB, _POINT, "20260102-030405-abcdef0", _STAMP, "ngspice-46",
            source_experiment="fake-experiment", **kwargs,
        )

    def test_baseline_header_is_exact(self):
        self.assertEqual(
            self._baseline(),
            "* ====================================================================\n"
            "* record-id : 20260102-030405-abcdef0\n"
            "* testbench : sim/fake-experiment/testbench/fake_tb.spice\n"
            f"* dut       : {_TB.dut_path} ({_TB.dut_provenance_class})\n"
            "* corner    : tt_27c_vdrv5p00v\n"
            "* mismatch  : none -- plain harness deck (runner.compose_deck(mc=None)),\n"
            "*             byte-identical to what sim/run_corners.py generates.\n"
            "* pdk       : gf180mcuD (/nonexistent/gf180mcuD)\n"
            "* ngspice   : ngspice-46\n"
            "* run (UTC) : 2026-01-02T03:04:05Z\n"
            "* ====================================================================\n",
        )

    def test_extra_note_lines_are_indented_into_the_mismatch_block(self):
        header = self._baseline(extra_note_lines=("first note", "second note"))
        lines = header.splitlines()
        start = lines.index(
            "*             byte-identical to what sim/run_corners.py generates."
        )
        self.assertEqual(
            lines[start + 1:start + 3],
            ["*             first note", "*             second note"],
        )
        # ... and land before the pdk line, not after it.
        self.assertTrue(lines[start + 3].startswith("* pdk"))

    def test_draw_header_records_the_switch_the_sample_and_the_seed(self):
        header = campaign.log_header(
            _PDK, _TB, MismatchSample(sample=7, seed=12345), _POINT,
            "20260102-030405-abcdef0", _STAMP, "ngspice-46",
            source_experiment="fake-experiment",
        )
        self.assertIn(
            "* mismatch  : sw_stat_mismatch=1 (sample 7), sw_stat_global=0\n", header
        )
        self.assertIn("* seed      : 12345\n", header)

    def test_a_control_draw_header_records_the_switch_as_off(self):
        header = campaign.log_header(
            _PDK, _TB, MismatchSample(sample=CONTROL_SAMPLE, seed=9), _POINT,
            "20260102-030405-abcdef0", _STAMP, "ngspice-46",
            source_experiment="fake-experiment",
        )
        self.assertIn(
            f"* mismatch  : sw_stat_mismatch=0 (sample {CONTROL_SAMPLE}), "
            "sw_stat_global=0\n",
            header,
        )

    def test_draw_mismatch_lines_record_the_switch_the_sample_and_the_seed(self):
        # The two-line MC draw block both `campaign.log_header` and the ronw
        # runner's `write_logs` prepend, maintained once (issue #640).
        self.assertEqual(
            campaign.draw_mismatch_lines(MismatchSample(sample=7, seed=12345)),
            "* mismatch  : sw_stat_mismatch=1 (sample 7), sw_stat_global=0\n"
            "* seed      : 12345\n",
        )
        self.assertEqual(
            campaign.draw_mismatch_lines(MismatchSample(sample=CONTROL_SAMPLE, seed=9)),
            f"* mismatch  : sw_stat_mismatch=0 (sample {CONTROL_SAMPLE}), "
            "sw_stat_global=0\n"
            "* seed      : 9\n",
        )
        self.assertIn("draw_mismatch_lines", campaign.__all__)


class LogBannerTests(unittest.TestCase):
    """`report.log_banner` is the one provenance frame every committed corner
    log opens with (issue #640): `report.device_log_header`,
    `campaign._log_banner` and the ronw runner's `_header` all render through
    it, so the record-id / testbench / pdk / ngspice / UTC stamp lines cannot
    drift apart between the device, testbench and deck-only flavours.
    """

    def test_frame_is_exact(self):
        self.assertEqual(
            harness_report.log_banner(
                record="20260102-030405-abcdef0",
                testbench="fake_tb.spice",
                body="* corner    : tt_27c\n* temp      : 27 C\n",
                pdk=_PDK,
                ngspice="ngspice-46",
                stamp=_STAMP,
            ),
            "* ====================================================================\n"
            "* record-id : 20260102-030405-abcdef0\n"
            "* testbench : fake_tb.spice\n"
            "* corner    : tt_27c\n"
            "* temp      : 27 C\n"
            "* pdk       : gf180mcuD (/nonexistent/gf180mcuD)\n"
            "* ngspice   : ngspice-46\n"
            "* run (UTC) : 2026-01-02T03:04:05Z\n"
            "* ====================================================================\n",
        )

    def test_frame_closes_cleanly_over_an_empty_body(self):
        header = harness_report.log_banner(
            record="r", testbench="t", body="", pdk=_PDK, ngspice="n", stamp=_STAMP,
        )
        self.assertEqual(
            header.splitlines(),
            [
                "* ====================================================================",
                "* record-id : r",
                "* testbench : t",
                "* pdk       : gf180mcuD (/nonexistent/gf180mcuD)",
                "* ngspice   : n",
                "* run (UTC) : 2026-01-02T03:04:05Z",
                "* ====================================================================",
            ],
        )

    def test_device_log_header_is_the_frame_with_the_device_body(self):
        deck = SIM_DIR / "fake-experiment" / "testbench" / "fake_tb.spice"
        header = harness_report.device_log_header(
            _PDK, deck, "tt", 27.0, "20260102-030405-abcdef0", _STAMP, "ngspice-46",
        )
        self.assertEqual(
            header,
            harness_report.log_banner(
                record="20260102-030405-abcdef0",
                testbench="fake_tb.spice",
                body=(
                    "* corner    : tt\n"
                    "* temp      : 27 C\n"
                    "* supply    : n/a (no supply rail in this device-level testbench)\n"
                ),
                pdk=_PDK,
                ngspice="ngspice-46",
                stamp=_STAMP,
            ),
        )
        # ... and still the exact bytes `run_device_main` has always written.
        self.assertEqual(
            header,
            "* ====================================================================\n"
            "* record-id : 20260102-030405-abcdef0\n"
            "* testbench : fake_tb.spice\n"
            "* corner    : tt\n"
            "* temp      : 27 C\n"
            "* supply    : n/a (no supply rail in this device-level testbench)\n"
            "* pdk       : gf180mcuD (/nonexistent/gf180mcuD)\n"
            "* ngspice   : ngspice-46\n"
            "* run (UTC) : 2026-01-02T03:04:05Z\n"
            "* ====================================================================\n",
        )

    def test_campaign_banner_is_the_frame_with_the_testbench_body(self):
        banner = campaign._log_banner(
            _PDK, _TB, _POINT, "20260102-030405-abcdef0", _STAMP, "ngspice-46",
            source_experiment="fake-experiment", body="* mismatch  : x\n",
        )
        self.assertEqual(
            banner,
            harness_report.log_banner(
                record="20260102-030405-abcdef0",
                testbench="sim/fake-experiment/testbench/fake_tb.spice",
                body=(
                    f"* dut       : {_TB.dut_path} ({_TB.dut_provenance_class})\n"
                    "* corner    : tt_27c_vdrv5p00v\n"
                    "* mismatch  : x\n"
                ),
                pdk=_PDK,
                ngspice="ngspice-46",
                stamp=_STAMP,
            ),
        )


class EvidenceWriterTests(unittest.TestCase):
    def test_device_snapshot_preserves_the_first_deck_verbatim(self):
        with tempfile.TemporaryDirectory() as tmp:
            deck = Path(tmp) / "device.spice"
            snapshots = Path(tmp) / "netlist-snapshots"
            original = b"* device\r\n.end\n"
            deck.write_bytes(original)

            result = harness_report.write_device_netlist_snapshot(snapshots, "rec", deck)
            self.assertIsNone(result)

            deck.write_bytes(b"* replacement\n")
            with self.assertRaises(harness_report.RecordExists):
                harness_report.write_device_netlist_snapshot(snapshots, "rec", deck)
            self.assertEqual((snapshots / "rec.spice").read_bytes(), original)

    def test_snapshot_hashes_and_renders_each_source_from_the_same_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            experiment = Path(tmp) / "repo" / "sim" / "bench"
            directory = experiment / "testbench"
            directory.mkdir(parents=True)
            netlist = directory / "tb.spice"
            dut = directory / "dut.spice"
            sources = {netlist: b"* bench\r\n.end\n", dut: b"* dut\r.ends\r\n"}
            for path, raw in sources.items():
                path.write_bytes(raw)
            tb = Testbench(directory=directory, name="bench", netlist=netlist, dut=dut)

            original_open = Path.open
            reads = []

            @contextlib.contextmanager
            def replace_after_read(path, *args, **kwargs):
                with original_open(path, *args, **kwargs) as handle:
                    yield handle
                if path in sources:
                    reads.append(path)
                    with original_open(path, "wb") as handle:
                        handle.write(b"* replacement\n")

            with mock.patch.object(Path, "open", replace_after_read):
                snapshot = harness_report.write_netlist_snapshot(
                    tb, "rec", out_dir=Path(tmp) / "stage" / "netlist-snapshots"
                )
            frozen = snapshot.read_bytes().replace(os.linesep.encode(), b"\n")
            bench_section, dut_section = frozen.split(b"* DUT netlist included")
            self.assertIn(
                b"* source     : sim/bench/testbench/tb.spice", bench_section.splitlines()
            )
            self.assertIn(
                hashlib.sha256(sources[netlist]).hexdigest().encode(), bench_section
            )
            self.assertIn(b"* bench\n.end\n", bench_section)
            self.assertIn(
                hashlib.sha256(sources[dut]).hexdigest().encode(), dut_section
            )
            self.assertIn(b"* dut\n.ends\n", dut_section)
            self.assertCountEqual(reads, sources)

    def test_sample_csv_layout_is_exact(self):
        outcome = _outcome([5.1, 5.2], control=5.0, baseline=5.0)
        with tempfile.TemporaryDirectory() as tmp:
            path = campaign.write_sample_csv(
                Path(tmp), "20260102-030405-abcdef0", outcome, ["vout"]
            )
            self.assertEqual(path.name, "samples-tt_27c_vdrv5p00v.csv")
            # Committed evidence: LF line endings, not csv's default CRLF.
            raw = path.read_bytes()
            self.assertNotIn(b"\r\n", raw)
            self.assertEqual(
                raw.decode(),
                "sample,seed,sw_stat_mismatch,status,vout\n"
                "baseline,,unset (plain harness deck),ok,5.0\n"
                "0,1,0,ok,5.0\n"
                "0,2,0,ok,5.0\n"
                "1,100,1,ok,5.1\n"
                "2,101,1,ok,5.2\n",
            )

    def test_sample_csv_leaves_a_non_converged_draws_cells_empty(self):
        outcome = _outcome([5.1, 5.2], statuses=["ok", "failed"])
        with tempfile.TemporaryDirectory() as tmp:
            path = campaign.write_sample_csv(
                Path(tmp), "20260102-030405-abcdef0", outcome, ["vout"]
            )
            self.assertEqual(path.read_text().splitlines()[-1], "2,101,1,failed,")

    def test_write_log_prepends_the_header_to_the_raw_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = campaign.write_log(
                Path(tmp), "20260102-030405-abcdef0", "tt_27c_vdrv5p00v",
                "* header\n", "raw ngspice text\n",
            )
            self.assertEqual(path.name, "tt_27c_vdrv5p00v.log")
            self.assertEqual(path.parent.name, "20260102-030405-abcdef0")
            self.assertEqual(path.read_text(), "* header\nraw ngspice text\n")

    def test_write_outcome_logs_writes_csv_baseline_control_and_worst(self):
        outcome = _outcome([5.1, 5.2])
        worst = outcome.worst("vout")
        with tempfile.TemporaryDirectory() as tmp:
            campaign.write_outcome_logs(
                Path(tmp), "rec", outcome, _PDK, _TB, _STAMP, "ngspice-45",
                source_experiment="fake-experiment", worst=worst,
                baseline_note_lines=["extra note"],
            )
            files = sorted(p.name for p in (Path(tmp) / "rec").iterdir())
            self.assertEqual(len(files), 4)
            self.assertIn("samples-tt_27c_vdrv5p00v.csv", files)
            base = (Path(tmp) / "rec" / "tt_27c_vdrv5p00v.log").read_text()
            self.assertIn("*             extra note\n", base)
            self.assertIn("plain harness deck", base)
            logs = [f for f in files if f.endswith(".log") and f != "tt_27c_vdrv5p00v.log"]
            self.assertEqual(len(logs), 2)

    def test_write_outcome_logs_without_a_worst_draw_skips_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            campaign.write_outcome_logs(
                Path(tmp), "rec", _outcome([5.1]), _PDK, _TB, _STAMP, "ngspice-45",
                source_experiment="fake-experiment", worst=None,
            )
            self.assertEqual(len(list((Path(tmp) / "rec").iterdir())), 3)

    # -- the `ronw` runner's own log writer (issue #634) --------------------
    #
    # `write_outcome_logs` assumes a `Testbench` and a supply rail, so the
    # device-level `ronw` runner keeps its own banner -- but its writes go
    # through the same `campaign.write_log`. This writer had no unit test: its
    # bytes were only ever checked by being committed. Pin the filenames and
    # the exact bytes so a rerouted write or a reformatted banner cannot land
    # in the evidence tree looking like a new measurement.

    RONW_RECORD = "20260102-030405-abcdef0"
    #: The per-log banner's one varying block, for the baseline and the
    #: seed-A control; the worst draw's block is spelled out where it is used.
    RONW_BASELINE_BLOCK = (
        "* mismatch  : none -- plain deck (sw_stat_mismatch=0 by the "
        "gf180mcu design.ngspice default). This is negative-control leg "
        "1: the zero-sigma control logged alongside it must match this "
        "run exactly.\n"
    )
    RONW_CONTROL_BLOCK = (
        "* mismatch  : sw_stat_mismatch=0 (sample 0), sw_stat_global=0\n"
        "* seed      : 11\n"
    )

    def _ronw_outcome(self, module, *, converged):
        """A `ronw` `PointOutcome` at the grid's first point (`tt`, -40 C),
        every leg's raw output distinct so a log written from the wrong leg
        shows. `converged=False`: every draw failed, so there is no worst."""
        corner, temp = module.GRID[0]
        point = PvtPoint(corner=corner, temp_c=temp, supplies={})

        def leg(sample, seed, value):
            status = "failed" if value is None else "ok"
            mc = MismatchSample(sample=sample, seed=seed)
            return (mc, PointResult(
                point=harness_montecarlo.mc_point(point, mc), status=status,
                measurements={"ronw_n06_3.6": value} if value is not None else {},
                message="" if value is not None else "aborted",
                output=f"raw: sample {sample} seed {seed}\n" if value is not None else "aborted\n",
            ))

        baseline = PointResult(
            point=point, status="ok", measurements={"ronw_n06_3.6": 2.0},
            message="", output="raw: baseline\n",
        )
        draws = (
            [leg(1, 101, 2.1), leg(2, 102, 2.3), leg(3, 103, 2.2)]
            if converged else [leg(1, 101, None), leg(2, 102, None)]
        )
        return campaign.PointOutcome(
            point, baseline, [leg(CONTROL_SAMPLE, 11, 2.0), leg(CONTROL_SAMPLE, 12, 2.0)], draws
        )

    def _write_ronw_logs(self, *, converged):
        """`write_logs` over `_ronw_outcome`, as `{filename: text-on-disk}`."""
        module = fixture.load_runner("ronw")
        outcome = self._ronw_outcome(module, converged=converged)
        with tempfile.TemporaryDirectory() as tmp:
            module.write_logs(Path(tmp), self.RONW_RECORD, _STAMP, _PDK, _NGSPICE, outcome)
            return {
                path.name: path.read_text(encoding="utf-8")
                for path in (Path(tmp) / self.RONW_RECORD).iterdir()
            }

    def _ronw_banner(self, corner_id, block):
        return (
            "* ====================================================================\n"
            f"* record-id : {self.RONW_RECORD}\n"
            "* testbench : tb_low_side_power_switch.spice "
            "(sim/low-side-power-switch, reused verbatim)\n"
            f"* corner    : {corner_id}\n"
            "* supply    : n/a (no supply rail in this device-level testbench)\n"
            f"{block}"
            f"* pdk       : {_PDK.variant} ({_PDK.path})\n"
            f"* ngspice   : {_NGSPICE}\n"
            "* run (UTC) : 2026-01-02T03:04:05Z\n"
            "* ====================================================================\n"
        )

    def test_ronw_write_logs_writes_the_baseline_control_and_worst_draw(self):
        logs = self._write_ronw_logs(converged=True)
        # Exactly three: the seed-B control is byte-identical to seed-A and
        # only the CSV sidecar carries both seeds. The worst draw is singled
        # out on the primary row (`ronw_n06_3.6`), here sample 2.
        self.assertEqual(logs, {
            "tt_-40c_nosupply.log":
                self._ronw_banner("tt_-40c_nosupply", self.RONW_BASELINE_BLOCK)
                + "raw: baseline\n",
            "tt_mc0000_-40c_nosupply.log":
                self._ronw_banner("tt_mc0000_-40c_nosupply", self.RONW_CONTROL_BLOCK)
                + "raw: sample 0 seed 11\n",
            "tt_mc0002_-40c_nosupply.log":
                self._ronw_banner(
                    "tt_mc0002_-40c_nosupply",
                    "* mismatch  : sw_stat_mismatch=1 (sample 2), sw_stat_global=0\n"
                    "* seed      : 102\n",
                ) + "raw: sample 2 seed 102\n",
        })

    def test_ronw_write_logs_without_a_worst_draw_skips_it(self):
        logs = self._write_ronw_logs(converged=False)
        converged = self._write_ronw_logs(converged=True)
        self.assertEqual(sorted(logs), ["tt_-40c_nosupply.log", "tt_mc0000_-40c_nosupply.log"])
        # ... and the two legs that do exist are byte-identical to a
        # converged point's: no "no worst draw" wording creeps in.
        for name, text in logs.items():
            self.assertEqual(text, converged[name], name)


class RecordBodyGoldenTests(unittest.TestCase):
    """The mismatch runners' `build_record_body` output is pinned byte for byte
    (issue #344). The goldens in ``sim/testdata/mismatch_record_body/`` were
    captured from the runners *before* the shared section builders moved into
    ``campaign.py``; ``sim/`` records are append-only evidence, so the refactor
    must not change a single byte of generated markdown.

    The ``indrv-*`` goldens have been regenerated since: issue #2321 removed
    the shared helpers' ``dash`` argument, so the text they contribute to an
    IN_DRV body now reads ``--`` where #344 had preserved that runner's ``—``.
    Nothing else in them changed, and committed records are not edited.

    The ``ronw-*`` goldens were captured the same way for issue #442, which
    replaced that runner's private copy of ``control_table_rows`` with the
    shared helper plus a format override. They are rendered with the committed
    reference record present at every point, so they are exactly the "same text
    as today" case the refactor had to preserve.

    A ``--smoke`` body has no golden file of its own (issue #1357). All
    ``--smoke`` does to a record body is append ``SMOKE_NOTE``, so the smoke
    render is pinned to the same scenario's golden followed by that note. If a
    runner's smoke body ever differs anywhere else, these tests fail on the
    difference and that runner needs a smoke golden of its own again.
    """

    GOLDEN_DIR = SIM_DIR / "testdata" / "mismatch_record_body"

    #: What `--smoke` appends to a record body: a blank line and the
    #: disclaimer. Spelled out here, not read from `campaign.trailer_lines`,
    #: so that rewording or dropping the note there fails these tests.
    SMOKE_NOTE = (
        "\n> **NOTE**: produced by a `--smoke` run -- a deliberately thin "
        "sample set for pipeline debugging, not evidence.\n"
    )

    def pinned_body(self, key: str, scenario: str, smoke: bool) -> str:
        """The bytes runner `key`'s `scenario` render must equal: the
        scenario's golden, followed under `--smoke` by the smoke note."""
        body = (self.GOLDEN_DIR / f"{key}-{scenario}.md").read_text()
        if smoke:
            body += self.SMOKE_NOTE
        return body

    def test_every_runner_scenario_matches_its_golden(self):
        for key in fixture.RUNNERS:
            for scenario in fixture.SCENARIOS:
                for smoke in (False, True):
                    if smoke and scenario != "mixed":
                        continue
                    with self.subTest(golden=f"{key}-{scenario}.md", smoke=smoke):
                        self.assertEqual(
                            fixture.render(key, scenario, smoke),
                            self.pinned_body(key, scenario, smoke),
                        )

    def test_table_runners_compute_each_point_sigma_once(self):
        # One call per eligible point, shared by the distribution table's row
        # and the narrative (issues #1496, #1718).
        for key in ("indrv", "inb"):
            for scenario, calls in (("clean", 4), ("mixed", 3), ("error", 0)):
                with self.subTest(key=key, scenario=scenario), mock.patch(
                    "statistics.stdev", wraps=statistics.stdev
                ) as stdev:
                    fixture.render(key, scenario, False)
                    self.assertEqual(stdev.call_count, calls)

    def test_ronw_runner_scenarios_match_their_goldens(self):
        for scenario, smoke in (
            ("mixed", False),
            ("clean", False),
            ("error", False),
            ("mixed", True),
        ):
            with self.subTest(golden=f"ronw-{scenario}.md", smoke=smoke):
                self.assertEqual(
                    fixture.render_ronw(scenario, smoke),
                    self.pinned_body("ronw", scenario, smoke),
                )

    def test_ronw_body_states_the_per_family_mismatch_coverage(self):
        # Issue #681: the coverage paragraph extended the thick-oxide nFET's
        # threshold-only exception to `pfet_06v0` ("for both families"), which
        # decision record 0017 contradicts (`par_k` 0.0000 for `nfet_06v0`,
        # 0.00517 for `pfet_06v0`). The goldens compare *output* and had
        # faithfully pinned that wrong text, so this asserts the rendered
        # claim itself: it fails on the old joint claim even if the goldens
        # are updated to match it.
        for scenario, smoke in (
            ("clean", False),
            ("mixed", False),
            ("error", False),
            ("mixed", True),
        ):
            with self.subTest(scenario=scenario, smoke=smoke):
                body = fixture.render_ronw(scenario, smoke)
                self.assertNotIn("for both families", body)
                self.assertIsNone(
                    re.search(
                        r"`nfet_06v0`(?:/| and )`pfet_06v0`.*?threshold mismatch only",
                        body,
                    ),
                    "threshold-only mismatch is attributed to both 6 V families jointly",
                )
                self.assertIn(
                    "`nfet_06v0` gets **threshold mismatch only** "
                    "(`par_k = 0.0000` in `.lib fets_mm`, hence `mulu0 ≡ 1` -- no β mismatch)",
                    body,
                )
                self.assertIn(
                    "`pfet_06v0` gets both threshold and β (current-factor) mismatch "
                    "(`par_k = 0.00517`)",
                    body,
                )

    def test_ronw_golden_actually_exercises_the_reference_cross_check(self):
        # Guards the guard: a golden full of `n/a` rows would pin the *skipped*
        # path and silently stop protecting the compared one (#442).
        body = fixture.render_ronw("mixed", False)
        self.assertNotIn("| n/a |", body)
        self.assertIn("cross-checked against the committed corner-matrix", body)
        self.assertNotIn("was **not performed**", body)

    def test_taper_body_carries_one_accurate_device_coverage_claim(self):
        for scenario, smoke in (
            ("clean", False),
            ("mixed", False),
            ("error", False),
            ("mixed", True),
        ):
            with self.subTest(scenario=scenario, smoke=smoke):
                body = fixture.render("taper", scenario, smoke)
                self.assertNotIn("carry threshold mismatch only", body)
                self.assertIn(
                    "`nfet_06v0` gets **no** β mismatch (`par_k = 0.0000`)", body
                )
                self.assertIn("`pfet_06v0` does (`par_k = 0.00517`)", body)

    def test_ronw_material_excursion_triggers_a_decision_record(self):
        module = fixture.load_runner("ronw")
        outcomes = fixture.build_ronw_outcomes(module, "clean")
        point = outcomes[0]
        name = "ronw_n06_3.6"
        point.samples[0][1].measurements[name] = point.control_value(name) + 0.2

        body, verdict, anomalies = module.build_record_body(
            "20260102-030405-abcdef0", fixture.STAMP, fixture.PDK, fixture.NGSPICE,
            outcomes, 5, 123.0, SimpleNamespace(smoke=False),
        )
        self.assertEqual((verdict, anomalies), ("FAIL", []))
        self.assertIn("**Overall: FAIL**", body)
        self.assertIn("**200.000 mΩ·mm** (7.445 %", body)
        self.assertIn("at or above the 5 %-of-window materiality threshold", body)
        self.assertIn("**A new decision record is triggered.**", body)
        self.assertIn("100.000 mΩ·mm", body)  # adjacent-temperature step
        self.assertNotIn("well under", body)
        self.assertNotIn("noticeably less", body)
        self.assertNotIn("already absorbs the measured local-mismatch spread", body)

    def test_ronw_adjacent_temperature_step_respects_grid_adjacency(self):
        module = fixture.load_runner("ronw")
        name = "ronw_n06_3.6"

        def body_with(edit):
            outcomes = fixture.build_ronw_outcomes(module, "clean")
            self.assertEqual(
                [(o.point.corner.name, o.point.temp_c) for o in outcomes[:3]],
                [("tt", -40), ("tt", 27), ("tt", 125)],
            )
            edit(outcomes)
            body, _, _ = module.build_record_body(
                "20260102-030405-abcdef0", fixture.STAMP, fixture.PDK, fixture.NGSPICE,
                outcomes, 5, 123.0, SimpleNamespace(smoke=False),
            )
            return body

        # Without 27 C, -40 C and 125 C are not adjacent.
        body = body_with(lambda o: o[1].baseline.measurements.pop(name))
        self.assertIn("No same-corner pair of adjacent temperatures", body)

        # A zero step is a measurement, not the empty case.
        body = body_with(
            lambda o: o[1].baseline.measurements.update({name: o[0].baseline.measurements.get(name)})
        )
        self.assertIn("at the same process corner is 0.000 mΩ·mm.", body)

    _SYNTHETIC_FAMILIES = ("fake_nfet", "fake_pfet")

    def test_indrv_item1_re_types_none_of_the_mismatch_families(self):
        # Output guard (issue #464, moved from a source scan to the render by
        # #852): the goldens compare *output*, so an edit that re-typed a
        # family name as a literal in the item-1 record paragraph would
        # render identical bytes and still pass them -- silently restoring
        # the second source of truth the interpolation removes. Swap the
        # shared tuple for names no literal could contain and read the
        # wrapper clause back from the render: it must list exactly those,
        # in order, however the paragraph is built.
        with mock.patch.object(
            harness_montecarlo, "MISMATCH_FAMILIES", self._SYNTHETIC_FAMILIES
        ):
            body = fixture.render("indrv", "clean", smoke=False)
        clause = re.search(r"wrappers named (.+?) whose MOS instance line", body)
        self.assertIsNotNone(clause, "could not locate the item-1 wrapper clause")
        self.assertEqual(
            clause.group(1),
            ", ".join(f"`{name}`" for name in self._SYNTHETIC_FAMILIES),
            "the item-1 wrapper clause does not follow "
            "harness.montecarlo.MISMATCH_FAMILIES; interpolate it instead of "
            "re-typing the family names so the record prose cannot drift "
            "from the families a run perturbs.",
        )

    # Issue #725: each transient runner's verdict sentence typed "inside ...
    # with N mV of the bound still unspent" next to a verdict word computed
    # from `within`, so an over-bound draw read "FAIL ... inside the bound".
    # Only the `inb` goldens reach that branch (their fixture values sit over
    # the rail); these pin the words rather than the bytes, so the FAIL branch
    # is covered for `taper` and `indrv` too and a re-pinned golden cannot
    # bring the clause back.
    _OVER_BOUND_BUMP_V = 3.5

    def _over_bound_render(self, key, measurement):
        """`render(key, "clean", False)` with one draw pushed well over the bound."""
        module = fixture.load_runner(key)
        outcomes = fixture.build_outcomes(module, "clean")
        outcomes[0].samples[0][1].measurements[measurement] += self._OVER_BOUND_BUMP_V
        return fixture.render_outcomes(module, outcomes)

    def _assert_over_bound_verdict_line_carries_no_conclusion(self, key, measurement):
        text = self._over_bound_render(key, measurement)
        verdict_line = next(line for line in text.splitlines() if "**Overall:" in line)
        self.assertIn("**Overall: FAIL**", verdict_line)
        for word in ("inside", "unspent", "absorbs"):
            self.assertNotIn(word, verdict_line, f"{key}: {verdict_line}")
        return text

    def test_inb_over_bound_verdict_line_carries_no_conclusion(self):
        self._assert_over_bound_verdict_line_carries_no_conclusion("inb", "vinb_max_v")

    def test_taper_over_bound_verdict_line_carries_no_conclusion(self):
        self._assert_over_bound_verdict_line_carries_no_conclusion("taper", "n3_max_v")

    def test_indrv_over_bound_verdict_line_carries_no_conclusion(self):
        text = self._assert_over_bound_verdict_line_carries_no_conclusion(
            "indrv", "indrv_max_v"
        )
        self.assertNotIn("absorbs", text)


class IndrvFindingQuotesTheVerdictMargin(unittest.TestCase):
    """The `indrv` finding's margin is the number its verdict was read from.

    Issue #2344: the verdict took the distribution table's metric at the
    highest `IN_DRV` peak, while the "Worst draw vs. the ratified bound"
    finding minimised the same metric a second time in `_campaign_stats`. The
    two agree for today's metric, so the goldens pin the same bytes either
    way; these pin the wiring the goldens cannot see.
    """

    FINDING = "**Worst draw vs. the ratified bound**"

    def _line(self, text, opening):
        lines = [line for line in text.splitlines() if opening in line]
        self.assertEqual(len(lines), 1, f"expected exactly one {opening!r} line")
        return lines[0]

    def test_the_finding_quotes_the_table_metric_the_verdict_used(self):
        # A metric no second pass over the draws could reproduce: only a
        # finding that reads the table's own result can quote it.
        table_rows = campaign.distribution_table_rows

        def with_marked_metric(*args, **kwargs):
            rows, (outcome, hi, _), sigmas = table_rows(*args, **kwargs)
            return rows, (outcome, hi, -0.004321), sigmas

        with mock.patch.object(campaign, "distribution_table_rows", with_marked_metric):
            text = fixture.render("indrv", "clean", False)
        self.assertIn("(margin -4.321 mV)", self._line(text, "**Overall:"))
        finding = self._line(text, self.FINDING)
        self.assertIn(": -4.321 mV of margin", finding)
        self.assertIn("leaving +5.679 mV unspent", finding)

    def test_taper_only_draws_leave_the_finding_on_its_no_data_fallback(self):
        # No draw carries `indrv_max_v`, but every draw keeps its taper
        # readings, so the taper table just above the verdict renders rows
        # with real margins. None of them may reach the `IN_DRV` finding: it
        # reads exactly as it does when no draw completed at all.
        module = fixture.load_runner("indrv")
        outcomes = fixture.build_outcomes(module, "clean")
        for outcome in outcomes:
            for _, result in outcome.samples:
                del result.measurements["indrv_max_v"]
        text = fixture.render_outcomes(module, outcomes)

        self.assertTrue(text.startswith("verdict=ERROR\n"))
        self.assertIn("| `x2.n5` |", text)  # guards the guard: taper rows exist
        finding = self._line(text, self.FINDING)
        self.assertIn(": +0.000 mV of margin", finding)
        self.assertEqual(
            finding, self._line(fixture.render("indrv", "error", False), self.FINDING)
        )


class MismatchRunnerAxesHaveOneDefinition(unittest.TestCase):
    """The three transient mismatch runners sweep the harness's own two axes.

    Issue #1168: ``indrv``, ``inb`` and ``taper`` each re-typed the five MOS
    corner names and the three temperatures, and used the same two module
    constants to build the grid and to report it -- so an edit to
    ``harness/corners.py`` would have left a runner on a private grid that
    its record still called the harness axes. Worse, ``sample_seed`` indexes
    a point's position in the full grid, so a reorder would have silently
    reassigned every Monte Carlo seed the committed sample CSVs carry. All
    three now read the ordered ``mos`` set and ``DEFAULT_TEMPERATURES_C``
    through their existing harness import, naming the set explicitly so a
    change to the harness's default corner-set selector cannot move them;
    supply points, base seeds and smoke corner ids stay each runner's own.

    The structure is pinned the way issue #745 pinned the UVLO sweep's: the
    axes equal the harness's; every archived seed is the seed plan at its
    CSV's position in the runner's own grid; an edit to the harness's axes
    reaches each grid; and an edit to its default selector does not. A
    runner reads the axes at import, so each edited case loads it afresh
    under the patch rather than re-reading a module loaded before it.
    """

    # What every committed record and sample CSV was measured over, typed
    # out on purpose: the expected axes must not be read off the harness.
    MOS = ("tt", "ff", "ss", "fs", "sf")
    TEMPS = (-40.0, 27.0, 125.0)
    # The edited harness axes: the ``mos`` set reversed, and default
    # temperatures that leave 27 C out, so a runner still on a literal
    # cannot match either by agreeing with the committed values.
    EDITED_MOS = ("sf", "fs", "ss", "ff", "tt")
    EDITED_TEMPS = (-40.0, 0.0, 150.0)
    #: A corner set the harness's default selector is pointed at instead.
    OTHER_DEFAULT_SET = "tt"

    @staticmethod
    def _grid(module):
        """The runner's grid as ``[(corner name, temperature, supplies)]``."""
        return [[p.corner.name, p.temp_c, p.supplies] for p in module.build_points()]

    def _expected(self, key, mos, temps):
        """``mos x temps`` in that order, over the runner's own supply point."""
        supplies = fixture.load_runner(key).build_points()[0].supplies
        return [[name, temp, supplies] for name in mos for temp in temps]

    def test_each_runners_axes_are_the_harness_definitions(self):
        for key in fixture.RUNNERS:
            with self.subTest(runner=key):
                module = fixture.load_runner(key)
                self.assertEqual(module.PROCESS_CORNERS, corners_mod.CORNER_SETS["mos"])
                self.assertEqual(
                    module.TEMPERATURES_C, corners_mod.DEFAULT_TEMPERATURES_C
                )
                self.assertEqual(module.PROCESS_CORNERS, self.MOS)
                self.assertEqual(module.TEMPERATURES_C, self.TEMPS)
                self.assertEqual(
                    self._grid(module), self._expected(key, self.MOS, self.TEMPS)
                )

    def test_every_archived_seed_is_the_plan_at_its_grids_position(self):
        """Each tracked sample CSV's seed column is what ``sample_seed``
        derives at that corner id's position in the runner's own grid, so
        the committed evidence stays reproducible from the grid."""
        for key in fixture.RUNNERS:
            directory = fixture.RUNNERS[key][0]
            module = fixture.load_runner(key)
            grid = [point.corner_id for point in module.build_points()]
            csvs = sorted((SIM_DIR / directory / "corners").glob("*/samples-*.csv"))
            self.assertTrue(csvs, directory)
            for path in csvs:
                corner_id = path.name[len("samples-"):-len(".csv")]
                with self.subTest(csv=f"{path.parent.name}/{path.name}"):
                    self.assertIn(corner_id, grid)
                    index = grid.index(corner_id)
                    control_seed = sample_seed(module.BASE_SEED, index, CONTROL_SAMPLE)
                    control_seeds = (
                        control_seed, control_seed + campaign.CONTROL_SEED_OFFSET,
                    )
                    with path.open(newline="") as handle:
                        rows = [
                            row
                            for row in csv.DictReader(handle)
                            if row["sample"] != "baseline"
                        ]
                    self.assertEqual(len(rows), module.DEFAULT_SAMPLES + 2)
                    for row in rows:
                        sample, seed = int(row["sample"]), int(row["seed"])
                        if int(row["sw_stat_mismatch"]) == 0:
                            self.assertEqual(sample, CONTROL_SAMPLE)
                            self.assertIn(seed, control_seeds)
                        else:
                            self.assertEqual(
                                seed, sample_seed(module.BASE_SEED, index, sample)
                            )

    def test_a_harness_axis_edit_reaches_every_grid(self):
        """The one check that tells an axis read off the harness from a
        re-typed copy that happens to agree with it today."""
        edited_sets = {**corners_mod.CORNER_SETS, "mos": self.EDITED_MOS}
        for key in fixture.RUNNERS:
            expected = self._expected(key, self.EDITED_MOS, self.EDITED_TEMPS)
            with self.subTest(runner=key):
                with mock.patch.object(corners_mod, "CORNER_SETS", edited_sets):
                    with mock.patch.object(
                        corners_mod, "DEFAULT_TEMPERATURES_C", self.EDITED_TEMPS
                    ):
                        module = fixture.load_runner(key)
                self.assertEqual(self._grid(module), expected)

    def test_the_default_corner_set_selector_does_not_reach_the_grid(self):
        """``CORNER_SETS["mos"]`` is named, not ``DEFAULT_CORNER_SET``
        followed: pointing the default at another set moves no grid."""
        for key in fixture.RUNNERS:
            expected = self._expected(key, self.MOS, self.TEMPS)
            with self.subTest(runner=key):
                with mock.patch.object(
                    corners_mod, "DEFAULT_CORNER_SET", self.OTHER_DEFAULT_SET
                ):
                    module = fixture.load_runner(key)
                self.assertEqual(self._grid(module), expected)


class ExceptionBoundRenderTests(unittest.TestCase):
    """The mismatch runners' record prose follows the configured exception
    bound (issue #520, re-worked by #878).

    #509 replaced the `≤ <n> mV` ceilings and `−<n>.mmm mV` margin thresholds
    re-typed into the runners' `build_record_body` prose with interpolations
    of the shared `EXCEPTION*_BOUND_V` constants in
    ``sim/harness/script_helpers.py``. The goldens in
    ``RecordBodyGoldenTests`` compare *output*, so an edit that re-types one
    of those interpolations back into its default literal renders the same
    bytes and passes them.

    #520 closed that blind spot by scanning the runners' source for the
    literal shapes, which also flagged prose #509 had deliberately left
    literal. These tests instead render the PDK-free fixtures with the bound
    patched to a non-default value and read the figures off each live-bound
    line: a re-typed literal keeps the default figure and fails here, while a
    byte-preserving edit to literal prose changes no output and passes. The
    default renders, literal prose included, stay pinned by the goldens.

    ``LIVE_BOUND_LINES`` is one row per line #509 interpolated: the runner,
    the opening of the line, and whether it also carries the signed margin
    threshold (``inb`` states its bound as an over-rail ceiling only, and
    ``indrv``'s spread line carries the ceiling only). Each varied limit sits
    close enough to its default that every verdict stays on the branch the
    default render takes, so only the bound prose moves.
    """

    BOUND_MV = {"inb": 44, "taper": 185, "indrv": 12}

    BOUND_NAME = {
        "inb": "EXCEPTION1_BOUND_V",
        "taper": "EXCEPTION2_BOUND_V",
        "indrv": "EXCEPTION3_BOUND_V",
    }

    LIVE_BOUND_LINES = (
        ("inb", "**Overall:", False),
        ("inb", "**Worst draw vs. the ratified bound**", False),
        ("taper", "**Overall:", True),
        ("taper", "**Worst draw vs. the ratified bound**", True),
        ("indrv", "**Spread**", False),
        ("indrv", "**Overall:", True),
        ("indrv", "**Worst draw vs. the ratified bound**", True),
    )

    def _render_with_bound_mv(self, key, bound_mv):
        """`fixture.render(key, "clean", False)` under a patched shared bound.

        `fixture.render` loads a fresh runner module on every call, and each
        runner aliases its `EXCEPTION*_BOUND_V` from `script_helpers` at
        import, so the patch reaches the record prose through the runner's
        own name.
        """
        with mock.patch.object(script_helpers, self.BOUND_NAME[key], bound_mv / 1000):
            return fixture.render(key, "clean", False)

    def test_live_bound_lines_follow_the_configured_exception_bound(self):
        for key, opening, has_threshold in self.LIVE_BOUND_LINES:
            with self.subTest(runner=key, line=opening):
                bound_mv = self.BOUND_MV[key]
                default_mv = getattr(script_helpers, self.BOUND_NAME[key]) * 1000
                text = self._render_with_bound_mv(key, bound_mv)
                lines = [line for line in text.splitlines() if opening in line]
                self.assertEqual(len(lines), 1, f"expected exactly one {opening!r} line")
                self.assertIn(f"≤ {bound_mv} mV", lines[0])
                self.assertNotIn(f"≤ {default_mv:.0f} mV", lines[0])
                if has_threshold:
                    self.assertIn(f"−{bound_mv:.3f} mV", lines[0])
                    self.assertNotIn(f"−{default_mv:.3f} mV", lines[0])


class RonwNoConvergedDrawTests(unittest.TestCase):
    """What the `ronw` runner writes when the Monte Carlo campaign produced
    nothing to report (issue #446).

    `build_record_body` used to raise `TypeError` here: the verdict block
    handled the zero-converged-draw state, but the narrative below it
    dereferenced the same `None` worst-excursion tuple unconditionally. The
    `error` scenario in `test_ronw_runner_scenarios_match_their_goldens` pins
    the whole record; these tests pin the specific claims it must *not* make,
    and the one state the goldens cannot reach.
    """

    def test_a_smoke_run_with_no_converged_draw_still_renders(self):
        # The crash was independent of `--smoke`, so both paths are covered;
        # only the non-smoke body has a committed golden, matching the
        # siblings' golden sets.
        body = fixture.render_ronw("error", True)
        self.assertTrue(body.startswith("verdict=ERROR"))
        self.assertIn("No Monte Carlo draw converged at any PVT point", body)

    def test_it_does_not_assert_a_conclusion_it_cannot_support(self):
        body = fixture.render_ronw("error", False)
        self.assertNotIn("already absorbs the measured local-mismatch spread", body)
        self.assertNotIn("does **not** narrow it", body)
        self.assertIn("neither supports nor contradicts", body)

    def test_it_reports_no_measurement_rather_than_a_zero_one(self):
        body = fixture.render_ronw("error", False)
        # Context tables: a fabricated `0.000 mΩ·mm` / `0.000 %` excursion is
        # indistinguishable from a measured zero excursion.
        self.assertNotIn("| 0.000 | 0.000 % |", body)
        self.assertEqual(5, len([
            line for line in body.splitlines()
            if line.rstrip().endswith("| no data | |")
        ]))
        # Sigma: likewise `0.000–0.000 mΩ·mm`.
        self.assertNotIn("0.000\u20130.000", body)
        self.assertIn("\u03c3 on this row is n/a", body)

    def test_one_converged_draw_per_point_reports_sigma_as_absent(self):
        # Reachable without the crash and not covered by any fixture scenario:
        # a worst excursion exists, so the measured narrative renders, but no
        # point has the two draws a standard deviation needs. `sigma_lo`/`hi`
        # defaulted to 0.0, so the record claimed a measured zero spread.
        module = fixture.load_runner("ronw")
        outcomes = [
            campaign.PointOutcome(o.point, o.baseline, o.controls, o.samples[:1])
            for o in fixture.build_ronw_outcomes(module, "clean")
        ]
        body, verdict, _ = module.build_record_body(
            "20260102-030405-abcdef0", fixture.STAMP, fixture.PDK, fixture.NGSPICE,
            outcomes, 1, 123.0, SimpleNamespace(smoke=False),
        )
        self.assertNotEqual("ERROR", verdict)
        self.assertIn("| 1/1 | 2.0000 | 1.9990 | n/a |", body)
        self.assertNotIn("0.000\u20130.000 m\u03a9\u00b7mm", body)
        self.assertIn("\u03c3 on this row is n/a", body)


class RonwMissingControlTests(unittest.TestCase):
    """What the `ronw` runner writes when the draws measured the primary row
    but the deterministic controls did not (issue #674).

    A PVT point feeds `worst_excursion` only when it has both a measured draw
    and a control value, so a missing control measurement used to drop the
    verdict into the zero-convergence disclosure -- which then contradicted the
    "all 20 mismatch draws completed" line a few sections above it.
    """

    PRIMARY = "ronw_n06_3.6"

    def _render(self, module, outcomes):
        body, verdict, _ = module.build_record_body(
            "20260102-030405-abcdef0", fixture.STAMP, fixture.PDK, fixture.NGSPICE,
            outcomes, 5, 123.0, SimpleNamespace(smoke=False),
        )
        lines = body.splitlines()
        start = next(i for i, line in enumerate(lines) if "**Overall:" in line)
        return verdict, lines[start], lines[start + 2]

    def _without_control(self, module, scenario="clean", lacking=(0, 1, 2, 3)):
        outcomes = fixture.build_ronw_outcomes(module, scenario)
        for index in lacking:
            outcomes[index].controls[0][1].measurements.pop(self.PRIMARY)
        return outcomes

    def test_measured_draws_without_a_control_report_error_and_the_missing_measurement(self):
        module = fixture.load_runner("ronw")
        verdict, line, finding = self._render(module, self._without_control(module))
        self.assertEqual("ERROR", verdict)
        self.assertIn("20 of 20 local-mismatch draws measured `ronw_n06_3.6`", line)
        self.assertIn("the deterministic controls lack `ronw_n06_3.6`", line)
        self.assertIn("primary excursion and its materiality cannot be determined", line)
        self.assertIn("20 measured draws", finding)
        self.assertIn("no `ronw_n06_3.6` value", finding)
        self.assertIn("neither supports nor contradicts", finding)

    def test_the_verdict_and_finding_do_not_call_the_measured_draws_failed(self):
        module = fixture.load_runner("ronw")
        _, line, finding = self._render(module, self._without_control(module))
        for text in (line, finding):
            self.assertNotIn("no Monte Carlo sample completed", text)
            self.assertNotIn("No Monte Carlo draw converged", text)
            self.assertNotIn("non-converged-draws table", text)
            self.assertNotIn("decision record is triggered", text)
            self.assertNotIn("materiality threshold", text)

    def test_the_reported_count_is_the_measured_draws_not_those_run(self):
        module = fixture.load_runner("ronw")
        verdict, line, finding = self._render(
            module, self._without_control(module, "mixed", lacking=(0, 1, 3))
        )
        self.assertEqual("ERROR", verdict)
        self.assertIn("14 of 20 local-mismatch draws measured `ronw_n06_3.6`", line)
        self.assertIn("at every PVT point with a measured draw", line)
        self.assertIn("14 measured draws", finding)

    def test_converged_draws_that_did_not_measure_the_row_blame_the_draws_not_the_control(self):
        module = fixture.load_runner("ronw")
        outcomes = fixture.build_ronw_outcomes(module, "clean")
        for point in outcomes:
            for _, result in point.samples:
                result.measurements.pop(self.PRIMARY)
        verdict, line, finding = self._render(module, outcomes)
        self.assertEqual("ERROR", verdict)
        self.assertIn(
            "20 of 20 local-mismatch draws converged, but none measured `ronw_n06_3.6`", line
        )
        for text in (line, finding):
            self.assertNotIn("deterministic controls lack", text)
            self.assertNotIn("No Monte Carlo draw converged", text)

    def test_the_zero_convergence_disclosure_stays_reserved_for_zero_converged_draws(self):
        module = fixture.load_runner("ronw")
        verdict, line, _ = self._render(module, fixture.build_ronw_outcomes(module, "error"))
        self.assertEqual("ERROR", verdict)
        self.assertEqual("  - **Overall: ERROR** -- no Monte Carlo sample completed.", line)


class SkippedReferenceCrossCheckTests(unittest.TestCase):
    """What every mismatch runner writes when it found no reference log.

    Before issue #442 the aggregate fed to the verdict prose defaulted to
    `0.0`, so a cross-check that never ran was reported as a measured residual
    of zero -- which, for the `ronw` campaign, is also the *expected* value, so
    a skipped check read as a clean pass.
    """

    def test_no_runner_reports_a_residual_it_did_not_measure(self):
        for key in fixture.RUNNERS:
            with self.subTest(runner=key):
                body = fixture.render_without_reference(key)
                self.assertIn("was **not performed**", body)
                self.assertIn("not zero residuals", body)
                self.assertNotIn("differs by up to 0 \u00b5V", body)

    def test_ronw_does_not_report_a_residual_it_did_not_measure(self):
        body = fixture.render_ronw_without_reference()
        self.assertIn("was **not performed**", body)
        self.assertNotIn("worst residual of 0.00 \u00b5\u03a9\u00b7mm", body)

    def test_a_full_run_without_a_reference_does_not_read_pass(self):
        for key in fixture.RUNNERS:
            with self.subTest(runner=key):
                self.assertTrue(
                    fixture.render_without_reference(key).startswith("verdict=FAIL")
                )
        ronw = fixture.render_ronw_without_reference()
        self.assertTrue(ronw.startswith("verdict=FAIL"))
        self.assertIn("reference cross-check against", ronw)

    def test_a_smoke_run_without_a_reference_does_not_change_the_verdict(self):
        # A `--smoke` run legitimately visits a corner the reference never did;
        # the per-point `n/a` stays, is disclosed, and must not move the
        # verdict the same run reaches with the reference present (#442).
        def verdict(body):
            return body.splitlines()[0]

        for key in fixture.RUNNERS:
            with self.subTest(runner=key):
                body = fixture.render_without_reference(key, smoke=True)
                self.assertEqual(
                    verdict(body), verdict(fixture.render(key, "clean", True))
                )
                self.assertIn("| n/a |", body)
                self.assertIn("was **not performed**", body)
        ronw = fixture.render_ronw_without_reference(smoke=True)
        self.assertEqual(verdict(ronw), verdict(fixture.render_ronw("clean", True)))
        self.assertIn("anomalies=[]", ronw)
        self.assertIn("| n/a |", ronw)

    def test_indrv_drops_its_reference_cross_check_finding_without_a_residual(self):
        # The finding states a measured reference delta, so with no point
        # compared there is nothing for it to report; the disclosure that the
        # cross-check did not run stands in its place.
        body = fixture.render_without_reference("indrv")
        self.assertNotIn("### Finding: the committed-reference cross-check\n", body)
        self.assertIn("the committed-reference cross-check did not run", body)
        self.assertIn(
            "makes **no** claim about the ngspice-46 \u2192 ngspice-47 difference",
            body,
        )
        # ...and it is there when a residual *was* measured.
        self.assertIn(
            "### Finding: the committed-reference cross-check\n",
            fixture.render("indrv", "clean", False),
        )


class _IndrvReferenceFindingCase(unittest.TestCase):
    FINDING = "### Finding: the committed-reference cross-check\n"
    NEXT_SECTION = "### What the open PDK does and does not model"

    def finding_section(self, body):
        """Just the reference-cross-check Finding section, so an assertion about
        its own disclosure cannot be satisfied by the Overall verdict line's."""
        self.assertIn(self.FINDING, body)
        start = body.index(self.FINDING)
        return body[start:body.index(self.NEXT_SECTION, start)]


class PartialReferenceCrossCheckTests(_IndrvReferenceFindingCase):
    """What the `indrv` record writes when the cross-check reached *some* points.

    Issue #442 closed the `compared == 0` end: a cross-check that never ran no
    longer reports a residual. `0 < compared < total` still reports a subset
    residual, so the finding built from it must disclose its own coverage --
    the Overall verdict line's copy is not enough, because the section
    restates the residual (#447).

    Since #670 the finding states that residual, the mismatch spread and the
    coverage and nothing more: the sigma ratio, the attribution to the ngspice
    version and the claims about the binding corner are gone at every
    coverage, and each compared corner's own delta stays in the control table.

    `SkippedReferenceCrossCheckTests` above covers the two ends; these pin the
    middle, the only case where the section is built from an incomplete
    sample.
    """

    def setUp(self):
        self.module = fixture.load_runner("indrv")
        self.binding = self.module.BINDING_CORNER_ID
        # The fixture's default four-point subset is the head of the grid and
        # does not contain the binding corner, so the prose about it could
        # never be exercised. Swap the fourth point for it.
        self.corners = [
            point.corner_id for point in self.module.build_points()[:3]
        ] + [self.binding]

    def control_table(self, body):
        start = body.index("### Deterministic negative control")
        return body[start:body.index("### `IN_DRV` peak under local mismatch", start)]

    def render(self, compared):
        return fixture.render_with_partial_reference(
            "indrv", compared, corners=self.corners
        )

    def test_the_finding_section_discloses_its_own_partial_coverage(self):
        body = self.render({self.corners[0]})
        self.assertEqual(body.count("| n/a |"), 3)
        section = self.finding_section(body)
        # The residual is stated, and the coverage it covers with it -- the
        # Overall line's copy is not enough, because this section restates the
        # residual.
        self.assertIn("covers 1 of 4 PVT points only", section)
        self.assertIn("were not cross-checked", section)
        # ...and the residual it states is scoped, not grid-wide.
        self.assertNotIn("at the worst point", section)
        self.assertRegex(
            section,
            r"differs from that record by up to \*\*-?\d+ µV\*\* at the only point "
            r"it could compare\. That residual covers 1 of 4 PVT points only",
        )

    def test_a_multi_point_partial_residual_is_scoped_to_those_points(self):
        section = self.finding_section(self.render({self.corners[0], self.binding}))
        self.assertRegex(
            section,
            r"differs from that record by up to \*\*-?\d+ µV\*\* at the worst of the 2 "
            r"points it could compare\. That residual covers 2 of 4 PVT points only",
        )

    def test_no_binding_corner_claim_is_made_whether_compared_or_not(self):
        # The dropped sentence cited a row that read `n/a` when the corner was
        # not compared, and rested a threat-to-the-bound claim on it when it
        # was; neither is the record's to make (#670). The corner's own delta
        # stays readable in the control table either way.
        for compared in ({self.corners[0]}, {self.corners[0], self.binding}):
            with self.subTest(compared=sorted(compared)):
                body = self.render(compared)
                section = self.finding_section(body)
                self.assertNotIn(self.binding, section)
                self.assertNotIn("reproduces the reference record", section)
                self.assertNotIn("see the control table above", section)
                self.assertNotIn("Exception 3's bound", section)
                row = next(
                    line for line in self.control_table(body).splitlines()
                    if line.startswith(f"  | `{self.binding}` |")
                )
                if self.binding in compared:
                    self.assertRegex(row, r"\| [+-]\d+\.\d+ \|$")
                else:
                    self.assertTrue(row.endswith("| n/a |"), row)

    def test_a_partial_cross_check_does_not_read_pass(self):
        # The coverage anomaly fires on any uncompared point; this pins that a
        # partial run keeps failing rather than being talked into a pass by the
        # new disclosure (#442's guarantee).
        self.assertTrue(self.render({self.corners[0]}).startswith("verdict=FAIL"))

    def test_a_fully_compared_run_carries_no_coverage_qualifier(self):
        body = self.render(self.corners)
        self.assertNotIn("| n/a |", body)
        section = self.finding_section(body)
        self.assertIn("at the worst point", section)
        self.assertIn(
            "The largest per-point mismatch σ this campaign measured is **", section
        )
        self.assertNotIn("PVT points only", section)
        self.assertNotIn("it could compare", section)
        self.assertNotIn(self.binding, section)

    def test_an_explicit_all_compared_render_is_byte_identical_to_the_default(self):
        # The coverage qualifiers are all no-ops at full coverage: patching
        # every point as compared must render exactly what the unpatched
        # runner does, which the committed goldens pin.
        corners = [point.corner_id for point in self.module.build_points()[:4]]
        self.assertEqual(
            fixture.render_with_partial_reference("indrv", corners),
            fixture.render("indrv", "clean", False),
        )

    def test_a_smoke_run_at_the_binding_corner_is_complete_not_partial(self):
        # A `--smoke` run visits the binding corner and nothing else, so it is
        # either fully compared or fully skipped -- never partial. Neither end
        # may pick up the partial wording.
        smoke = fixture.render_with_partial_reference(
            "indrv", {self.binding}, smoke=True, corners=[self.binding]
        )
        self.assertNotIn("| n/a |", smoke)
        self.assertNotIn("PVT points only", smoke)
        self.assertIn("at the worst point", self.finding_section(smoke))
        skipped = fixture.render_without_reference("indrv", smoke=True)
        self.assertNotIn("PVT points only", skipped)
        self.assertIn("the committed-reference cross-check did not run", skipped)


class IndrvReferenceCrossCheckFindingTests(_IndrvReferenceFindingCase):
    """What the `indrv` reference-cross-check finding states once a residual was
    measured (issue #670).

    It used to divide the residual by the largest per-point mismatch σ
    through a `1e-12` floor and, whenever any point had been compared, call
    the simulator version change the larger perturbation: a 0 µV residual
    against a 63,246 µV σ still read as "larger", and a run with no converged
    draw printed a ratio near three trillion. The finding now states the two
    measured quantities and the coverage, says when the spread cannot be
    estimated, and leaves the interpretation to the historical record.
    """

    RESIDUAL = "differs from that record by up to **3000124 µV** at the worst point."
    SPREAD = "The largest per-point mismatch σ this campaign measured is **63246 µV**."
    NOT_ESTIMABLE = (
        "The per-point mismatch σ is **not estimable** from this run: no PVT "
        "point has more than one converged draw."
    )

    def setUp(self):
        self.module = fixture.load_runner("indrv")

    def assert_reported_without_interpretation(self, section):
        self.assertNotIn("×", section)
        self.assertNotRegex(section, r"\d+(?:\.\d+)? %")
        for phrase in (
            "larger perturbation",
            "isolated to the simulator",
            "ngspice binary",
            "threaten",
            "±1 mV",
            "states both as measured",
            self.module.BINDING_CORNER_ID,
        ):
            self.assertNotIn(phrase, section)

    def test_a_measured_residual_is_reported_next_to_the_spread(self):
        section = self.finding_section(fixture.render("indrv", "clean", False))
        self.assertIn(f"{self.RESIDUAL} {self.SPREAD}", section)
        self.assertTrue(section.rstrip().endswith(self.SPREAD))
        self.assert_reported_without_interpretation(section)

    def test_a_zero_residual_is_not_called_larger_than_the_spread(self):
        section = self.finding_section(fixture.render_with_zero_residual("indrv"))
        self.assertIn(
            "differs from that record by up to **0 µV** at the worst point. "
            f"{self.SPREAD}",
            section,
        )
        self.assert_reported_without_interpretation(section)

    def test_the_spread_is_not_estimable_when_no_draw_converged(self):
        body = fixture.render("indrv", "error", False)
        section = self.finding_section(body)
        self.assertIn(f"{self.RESIDUAL} {self.NOT_ESTIMABLE}", section)
        self.assertTrue(section.rstrip().endswith(self.NOT_ESTIMABLE))
        self.assertNotIn("3000123956900", section)
        self.assert_reported_without_interpretation(section)
        self.assertTrue(body.startswith("verdict=ERROR"))

    def test_the_spread_is_not_estimable_with_one_converged_draw_per_point(self):
        # A sample standard deviation needs two converged draws at a point.
        outcomes = fixture.build_outcomes(self.module, "error")
        for outcome in outcomes:
            mc, failed = outcome.samples[0]
            outcome.samples[0] = (
                mc,
                PointResult(
                    point=failed.point,
                    status="ok",
                    measurements=dict(outcome.controls[0][1].measurements),
                ),
            )
        section = self.finding_section(fixture.render_outcomes(self.module, outcomes))
        self.assertIn(f"{self.RESIDUAL} {self.NOT_ESTIMABLE}", section)
        self.assertTrue(section.rstrip().endswith(self.NOT_ESTIMABLE))
        self.assertNotIn(self.SPREAD, section)
        self.assert_reported_without_interpretation(section)

    def test_the_verdict_line_does_not_attribute_the_residual_either(self):
        for body in (
            fixture.render("indrv", "clean", False),
            fixture.render_with_zero_residual("indrv"),
        ):
            with self.subTest(verdict=body.splitlines()[0]):
                self.assertNotIn("ngspice-47 effect", body)
                self.assertIn("not folded into this claim", body)


class RecordSectionHelperTests(unittest.TestCase):
    def test_statistical_convention_counts_actual_draws_and_completes_reference(self):
        outcomes = [_outcome([5.1, 5.2], statuses=["ok", "failed"]), _outcome([5.3])]
        line, drawn, converged = campaign.statistical_convention_line(
            outcomes, n_samples=2, base_seed=73, source_experiment="source",
            reference_record="ref", detail="Per-draw detail.",
            reference_suffix="'s raw value.",
        )
        self.assertEqual((drawn, converged), (3, 2))
        self.assertIn("N = 2 independent draws per PVT point, 2 PVT point(s), 3 mismatch samples", line)
        self.assertIn("1 of 3 draws did not converge and is excluded", line)
        self.assertIn("3 σ corner pull**; Per-draw detail. `sw_stat_global = 0`", line)
        self.assertIn("`seed = 73 + point_index", line)
        self.assertTrue(line.endswith("`sim/source/records/ref.md`'s raw value."))

    def test_run_budget_includes_two_controls_and_a_baseline_per_point(self):
        self.assertEqual(
            campaign.run_budget_line(3, 4, 100, scope="full grid"),
            "  - 3 PVT point(s) (full grid), each carrying 4 Monte Carlo mismatch draws "
            "plus 2 zero-sigma controls and 1 plain-deck baseline -- 21 ngspice runs, 1.7 min wall.",
        )

    def test_netlist_provenance_includes_both_hashes_and_runner_detail(self):
        self.assertEqual(
            campaign.netlist_provenance_line(
                fixture.TB, source_experiment="source", reference_record="ref",
                detail=", with the same stimulus.",
            ),
            f"- **Netlist provenance**: design -- DUT `design/fake.spice` (sha256 `{'d' * 64}`), "
            f"driven by `sim/source/testbench/fake_tb.spice` (sha256 `{'n' * 64}`) -- "
            "byte-for-byte the testbench and netlist that produced `ref`, loaded through its own "
            "`tb.json` rather than copied, with the same stimulus.",
        )

    def test_verdict_control_tail_distinguishes_measured_and_skipped_references(self):
        for ok, delta, note, reference in (
            (True, 2.7e-6, " Partial coverage.", "Measured 3 µV. Partial coverage."),
            (False, 0.0, "", "Measured 0 µV."),
            (True, None, " Skipped.", "Skipped."),
        ):
            with self.subTest(control_ok=ok, delta=delta):
                self.assertEqual(
                    campaign.verdict_control_tail(
                        control_ok=ok, worst_ref_delta=delta,
                        residual_clause="Measured {residual}.", ref_note=note,
                    ),
                    "The three-leg deterministic negative control holds at "
                    f"{'every' if ok else '**not every**'} PVT point (baseline = seed-A control "
                    f"= seed-B control, bit-for-bit, on every measurement). {reference} "
                    "No ratified bound is amended by this record.",
                )

    def test_dropped_note_pluralises_and_reports_none(self):
        self.assertEqual(campaign.dropped_note(10, 10), " All 10 draws converged; none is excluded.")
        one = campaign.dropped_note(10, 9)
        self.assertIn("1 of 10 draws did not converge and is excluded", one)
        self.assertIn("leaving 9 in the distribution.", one)
        self.assertIn("2 of 10 draws did not converge and are excluded", campaign.dropped_note(10, 8))

    def test_verdict_for_requires_bound_and_control(self):
        self.assertEqual(campaign.verdict_for(True, True), "PASS")
        self.assertEqual(campaign.verdict_for(True, False), "FAIL")
        self.assertEqual(campaign.verdict_for(False, True), "FAIL")

    def test_verdict_for_fails_when_the_reference_check_did_not_run(self):
        # A campaign that advertises a committed-reference cross-check must not
        # read PASS when that check never ran (#442).
        self.assertEqual(campaign.verdict_for(True, True, False), "FAIL")
        self.assertEqual(campaign.verdict_for(True, True, True), "PASS")

    def test_control_table_rows_flags_disagreement(self):
        good = _outcome([5.1])
        bad = _outcome([5.1], baseline=5.5)
        rows, ok, worst, compared = campaign.control_table_rows(
            [good, bad], lambda o: (None, o.control_value("vout"), o.control_value("vout") - 2e-6)
        )
        self.assertFalse(ok)
        self.assertAlmostEqual(worst, 2e-6)
        self.assertEqual(compared, 2)
        self.assertIn("| yes | yes | +2.00 |", rows[0])
        self.assertIn("| **NO** | yes | +2.00 |", rows[1])

    def test_control_table_rows_reports_no_reference_as_none_not_zero(self):
        # The defect this guards: with no reference log at any point the
        # aggregate used to default to 0.0, indistinguishable from "every point
        # matched the reference exactly" (#442).
        rows, ok, worst, compared = campaign.control_table_rows(
            [_outcome([5.1]), _outcome([5.2])],
            lambda o: (None, o.control_value("vout"), None),
        )
        self.assertTrue(ok)
        self.assertIsNone(worst)
        self.assertEqual(compared, 0)
        self.assertNotEqual(worst, 0.0)
        for row in rows:
            self.assertIn("| n/a |", row)

    def test_control_table_rows_counts_a_partial_reference_comparison(self):
        outcomes = [_outcome([5.1]), _outcome([5.2]), _outcome([5.3])]
        # `_outcome`'s control is 5.0 at every point.
        references = iter([5.0 - 3e-6, None, 5.0 + 1e-6])
        rows, _ok, worst, compared = campaign.control_table_rows(
            outcomes, lambda o: (None, o.control_value("vout"), next(references))
        )
        self.assertAlmostEqual(worst, 3e-6)
        self.assertEqual(compared, 2)
        self.assertIn("| +3.00 |", rows[0])
        self.assertIn("| n/a |", rows[1])
        self.assertIn("| -1.00 |", rows[2])

    def test_control_table_rows_does_not_compare_a_missing_control_value(self):
        rows, _ok, worst, compared = campaign.control_table_rows(
            [_outcome([5.1])], lambda o: (None, o.control_value("absent"), 5.0)
        )
        self.assertIsNone(worst)
        self.assertEqual(compared, 0)
        self.assertIn("| n/a |", rows[0])

    def test_control_table_rows_honours_a_campaign_specific_format(self):
        rows, _ok, _worst, _compared = campaign.control_table_rows(
            [_outcome([5.1], control=0.123456789)],
            lambda o: (None, o.control_value("vout"), 0.123456789 - 1.2344e-6),
            value_fmt=lambda value: f"{value:.6f}",
            delta_fmt="+.3f",
        )
        self.assertIn("| 0.123457 |", rows[0])
        self.assertIn("| +1.234 |", rows[0])

    def test_distribution_table_rows_pins_the_ten_column_row(self):
        # The `IN_DRV` flavour (issue #640): metric = ceiling - peak, bound is
        # a floor on the margin. Every cell byte-identical to the loop the
        # indrv and inb runners each used to carry.
        outcome = _outcome([5.1, 5.3, 5.2], control=5.0)
        rows, worst, _sigmas = campaign.distribution_table_rows(
            [outcome], "vout",
            metric_of=lambda hi: 6.0 - hi,
            within_of=lambda metric: metric >= -0.01,
        )
        self.assertEqual(rows, [
            "  | `tt_27c_vdrv5p00v` | 3/3 | 5 | 5.2 | 100.0000 | 5.1 | 5.3 "
            "| +700.000 | +300.000 | PASS |"
        ])
        self.assertIs(worst[0], outcome)
        self.assertEqual(worst[1], 5.3)
        self.assertAlmostEqual(worst[2], 0.7)

    def test_distribution_table_rows_honours_a_bound_that_fails(self):
        rows, worst, _sigmas = campaign.distribution_table_rows(
            [_outcome([5.99, 5.5])], "vout",
            metric_of=lambda hi: 6.0 - hi,
            within_of=lambda metric: metric >= 0.05,
        )
        self.assertIn("| **FAIL** |", rows[0])
        self.assertAlmostEqual(worst[2], 0.01)

    def test_distribution_table_rows_over_rail_flavour_passes_a_ceiling_bound(self):
        # The `inb` flavour: metric = peak - rail, bound is a ceiling.
        rows, worst, _sigmas = campaign.distribution_table_rows(
            [_outcome([3.31, 3.32], control=3.3)], "vout",
            metric_of=lambda hi: hi - 3.3,
            within_of=lambda metric: metric <= 0.04,
        )
        self.assertIn("| PASS |", rows[0])
        self.assertIn("| 2/2 | 3.3 | 3.315 | 7.0711 | 3.31 | 3.32 | +20.000 | +20.000 | PASS |", rows[0])
        self.assertAlmostEqual(worst[2], 3.32 - 3.3)

    def test_distribution_table_rows_reports_a_no_data_point(self):
        empty = _outcome([], control=5.0)
        rows, worst, _sigmas = campaign.distribution_table_rows(
            [empty], "vout", metric_of=lambda hi: 6.0 - hi, within_of=lambda m: True,
        )
        self.assertEqual(
            rows, ["  | `tt_27c_vdrv5p00v` | 0/0 | 5 | no data | | | | | | |"]
        )
        # A point with nothing to measure is never the worst draw.
        self.assertIsNone(worst)

    def test_distribution_table_rows_counts_only_converged_draws(self):
        # One of two draws did not converge: it is excluded from every
        # statistic and disclosed by the `draws used` cell, never dropped.
        rows, worst, _sigmas = campaign.distribution_table_rows(
            [_outcome([5.1, 5.9], statuses=["ok", "failed"])], "vout",
            metric_of=lambda hi: 6.0 - hi, within_of=lambda m: True,
        )
        self.assertIn("| 1/2 | 5 | 5.1 | 0.0000 | 5.1 | 5.1 |", rows[0])
        self.assertEqual(worst[1], 5.1)

    def test_distribution_table_rows_selects_the_highest_peak_across_points(self):
        low = _outcome([5.1, 5.2])
        high = _outcome([5.8, 5.9])
        rows, worst, _sigmas = campaign.distribution_table_rows(
            [low, high], "vout", metric_of=lambda hi: 6.0 - hi, within_of=lambda m: True,
        )
        self.assertEqual(len(rows), 2)
        self.assertIs(worst[0], high)
        self.assertEqual(worst[1], 5.9)

    def test_distribution_table_rows_with_no_outcomes_has_no_worst(self):
        rows, worst, _sigmas = campaign.distribution_table_rows(
            [], "vout", metric_of=lambda hi: hi, within_of=lambda m: True
        )
        self.assertEqual(rows, [])
        self.assertIsNone(worst)

    def test_distribution_table_rows_is_exported(self):
        self.assertIn("distribution_table_rows", campaign.__all__)

    def test_reference_coverage_is_silent_only_when_complete(self):
        for smoke in (False, True):
            with self.subTest(smoke=smoke):
                self.assertEqual(
                    campaign.reference_coverage("rec", 3, 3, smoke=smoke), ("", None)
                )
                self.assertEqual(
                    campaign.reference_coverage("rec", 0, 0, smoke=smoke), ("", None)
                )

    def test_reference_coverage_discloses_a_wholly_skipped_cross_check(self):
        note, anomaly = campaign.reference_coverage("rec", 0, 3, smoke=False)
        self.assertIn("was **not performed**", note)
        self.assertIn("any of the 3 PVT points", note)
        self.assertIn("not zero residuals", note)
        self.assertIn("did not run at 3 of 3 PVT points", anomaly)

    def test_reference_coverage_discloses_a_partial_cross_check(self):
        note, anomaly = campaign.reference_coverage("rec", 2, 3, smoke=False)
        self.assertIn("covers 2 of 3 PVT points only", note)
        self.assertIn("1 point had no reference log in `rec`", note)
        self.assertIn("did not run at 1 of 3 PVT point", anomaly)

    def test_reference_coverage_on_a_smoke_run_keeps_the_note_without_an_anomaly(self):
        for compared in (0, 1, 2):
            with self.subTest(compared=compared):
                note, _ = campaign.reference_coverage("rec", compared, 3, smoke=False)
                self.assertNotEqual(note, "")
                self.assertEqual(
                    campaign.reference_coverage("rec", compared, 3, smoke=True),
                    (note, None),
                )

    def test_non_converged_section_lists_failed_draws(self):
        outcome = _outcome([5.1, 5.2], statuses=["ok", "failed"])
        lines = campaign.non_converged_section([outcome], 2, ", why.", "closing")
        text = "\n".join(lines)
        self.assertIn("**1 of 2 draws** did not complete and is excluded", text)
        self.assertIn("| `tt_27c_vdrv5p00v` | 2 | 101 |", text)
        self.assertEqual(lines[-2], "closing")
        none = campaign.non_converged_section([_outcome([5.1])], 1, "", "")
        self.assertIn("None -- all 1 mismatch draws completed", "\n".join(none))


class _PatchedEnvCase(unittest.TestCase):
    """Shared fixture for the driver tests: a scratch repo root, the
    outside-world stubs every driver head touches, and the recorders the
    assertions read back.

    `RunEnvelopeTests`, `RunDeviceMainTests` and `CliDisclosureTests` all stop
    their driver at the same boundary -- PDK/ngspice discovery, the
    evidence-store entry points, git provenance and the record-id mint -- so
    the patch/restore wiring, the fake git provenance and the commit recorder
    live here once. A subclass builds its layout off `self.root`, then hands
    `_patch` the `(module, name, replacement)` entries it needs. `dirty` is
    read when the fake is *called*, so a test can flip it first.
    """

    RECORD = "20260102-030405-abc1234"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.dirty = False
        self.preflighted = []
        self.committed = []

    def _patch(self, patches):
        """Swap each ``(module, name, replacement)``; restored on cleanup."""
        for module, name, replacement in patches:
            saved = getattr(module, name)
            setattr(module, name, replacement)
            self.addCleanup(setattr, module, name, saved)

    def _fake_git(self, repo_root):
        return {
            "commit": "abc1234" + "0" * 33, "short": "abc1234",
            "branch": "main", "dirty": self.dirty,
        }

    def _record_commit(
        self, stage, *, repo_root, bench, rid, record_text, record_path
    ):
        """Stands in for `evidence_store.commit_run_or_exit`. A subclass that
        patches it in defines `MANIFEST`, the path this hands back."""
        self.committed.append({
            "stage": stage, "repo_root": repo_root, "bench": bench,
            "rid": rid, "record_text": record_text, "record_path": record_path,
        })
        return self.MANIFEST


class RunEnvelopeTests(_PatchedEnvCase):
    """The shared run envelope: `campaign.start_run` / `finish_run` (issue #483).

    The head and tail every recorded run's `main()` shares: the
    `-n/-j/--smoke/--no-write` parser, PDK/ngspice discovery, the
    evidence-store preflight, the record-id mint + stamp parse, the
    dirty-tree disclosure, the closing commit and the record/manifest/
    staged/status report. PDK-free and ngspice-free like the rest of this
    suite -- the outside world is stubbed exactly as `RunDeviceMainTests`
    stubs it.
    """

    MANIFEST = Path("sim/.evidence/manifests/fake-envelope/fake.json")

    def setUp(self):
        super().setUp()
        self.here = self.root / "sim" / "fake-envelope"
        (self.here / "records").mkdir(parents=True)
        self.stage = self.root / "stage"
        self.stage.mkdir()
        self._patch((
            (campaign.harness_pdk, "find_pdk", lambda: _PDK),
            (campaign.harness_runner, "ngspice_version", lambda: _NGSPICE),
            (campaign.evidence_store, "preflight_or_exit", self.preflighted.append),
            (campaign.evidence_store, "commit_run_or_exit", self._record_commit),
            (campaign.report, "git_provenance", self._fake_git),
            (campaign.report, "allocate_record_id", lambda *a, **k: self.RECORD),
        ))

    def _start(self, *argv, **kwargs):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            run = campaign.start_run(
                list(argv), here=self.here, repo_root=self.root, **kwargs
            )
        return run, buf.getvalue()

    # -- the shared parser and the head ------------------------------------

    def test_the_four_flags_are_parsed_and_the_preflight_runs(self):
        run, _ = self._start("-n", "7", "--smoke")
        self.assertEqual(run.args.samples, 7)
        self.assertTrue(run.args.smoke)
        self.assertFalse(run.args.no_write)
        self.assertEqual(self.preflighted, [self.root])

    def test_no_write_skips_the_preflight_but_still_mints_a_record_id(self):
        run, _ = self._start("--no-write")
        self.assertEqual(self.preflighted, [])
        self.assertEqual(run.record, self.RECORD)

    def test_a_driver_without_a_cli_gets_no_args_but_the_same_head(self):
        # The device-characterization drivers take no flags; they get the
        # same discovery/preflight/mint/disclosure head, with args=None.
        run, _ = self._start(parse_cli=False)
        self.assertIsNone(run.args)
        self.assertEqual(self.preflighted, [self.root])
        self.assertEqual((run.pdk, run.ngspice), (_PDK, _NGSPICE))

    def test_the_stamp_is_parsed_from_the_record_id(self):
        run, _ = self._start()
        self.assertEqual(run.stamp, _STAMP)
        self.assertEqual(run.git["short"], "abc1234")

    # -- the dirty-tree disclosure ----------------------------------------

    def test_a_dirty_input_tree_is_disclosed_by_the_envelope(self):
        self.dirty = True
        _, out = self._start()
        self.assertIn(
            "warning: input tree (design/testbench/harness/docs) is dirty; "
            f"record {self.RECORD} will not be reproducible from commit "
            "abc1234 alone\n",
            out,
        )

    def test_a_clean_input_tree_prints_no_warning(self):
        _, out = self._start()
        self.assertNotIn("dirty", out)

    # -- the closing tail --------------------------------------------------

    def _finish(self, **kwargs):
        params = dict(
            stage=self.stage, repo_root=self.root, here=self.here,
            record=self.RECORD, body="# body\n", verdict="PASS",
        )
        params.update(kwargs)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = campaign.finish_run(**params)
        return code, buf.getvalue()

    def test_the_closing_block_commits_and_reports_the_four_lines(self):
        code, out = self._finish()
        self.assertEqual(code, 0)
        self.assertEqual(len(self.committed), 1)
        commit = self.committed[0]
        self.assertEqual(commit["bench"], "fake-envelope")
        self.assertEqual(commit["rid"], self.RECORD)
        self.assertEqual(commit["record_text"], "# body\n")
        self.assertEqual(commit["record_path"], self.here / "records" / f"{self.RECORD}.md")
        self.assertEqual(out, (
            f"record    : {self.here / 'records' / (self.RECORD + '.md')}\n"
            f"manifest  : {self.MANIFEST}\n"
            f"staged    : {self.stage}\n"
            "status    : PASS\n"
        ))

    def test_a_failing_verdict_is_a_nonzero_exit(self):
        code, out = self._finish(verdict="ERROR")
        self.assertEqual(code, 1)
        self.assertIn("status    : ERROR\n", out)

    def test_supplied_anomalies_are_printed_after_the_status_line(self):
        _, out = self._finish(verdict="PASS", anomalies=["one", "two"])
        self.assertEqual(out.splitlines()[-3:], ["anomalies : 2", "  - one", "  - two"])

    def test_no_anomalies_prints_no_anomaly_channel(self):
        _, out = self._finish()
        self.assertNotIn("anomalies", out)


class RunDeviceMainTests(_PatchedEnvCase):
    """The device-characterization runners' shared `main()` (issue #450).

    `sim/device-mv-fet`, `sim/low-side-power-switch` and
    `sim/uvlo-trip-verification` each carried their own near-identical copy of
    this driver; `campaign.run_device_main` is the single shared
    implementation, the device-family counterpart of `run_mismatch_main`.

    PDK-free and ngspice-free like the rest of this suite: the driver's only
    contact with the outside world is `pdk.find_pdk`,
    `runner.ngspice_version` and the three `evidence_store` entry points, all
    stubbed here. What is pinned is the grid traversal order (corner outer,
    temperature inner -- the order every existing record was written in), the
    evidence layout, the literal log banner, and the fact that *every* runner
    now discloses a dirty working tree rather than only
    `run_low_side_power_switch.py`.
    """

    MANIFEST = Path("sim/.evidence/manifests/fake-device/fake.json")

    def setUp(self):
        super().setUp()
        self.here = self.root / "sim" / "fake-device"
        (self.here / "records").mkdir(parents=True)
        self.stage = self.root / "stage"
        self.stage.mkdir()
        self.deck = self.here / "testbench" / "tb_fake.spice"
        self.deck.parent.mkdir(parents=True)
        self.deck.write_text("* fake device deck\n.end\n", encoding="utf-8")
        self._patch((
            (campaign.harness_pdk, "find_pdk", lambda: _PDK),
            (campaign.harness_runner, "ngspice_version", lambda: _NGSPICE),
            (campaign.evidence_store, "preflight_or_exit", self.preflighted.append),
            (campaign.evidence_store, "stage_dir", lambda *a, **k: self.stage),
            (campaign.evidence_store, "commit_run_or_exit", self._record_commit),
            (campaign.report, "git_provenance", self._fake_git),
            (campaign.report, "allocate_record_id", lambda *a, **k: self.RECORD),
        ))

    def _run(self, **overrides):
        """Drive `run_device_main` over a 2x2 grid; return what it did."""
        points = []
        bodies = []

        def run_point(pdk, corner, temp_c):
            points.append((pdk, corner, temp_c))
            name = getattr(corner, "name", corner)
            return (
                f"raw log for {name} @ {temp_c:g} C\n",
                {"index": len(points)},
            )

        def build_record_body(record, stamp, pdk, ngspice, results):
            bodies.append((record, stamp, pdk, ngspice, results))
            return f"# Record {record}\n", results

        kwargs = dict(
            here=self.here,
            repo_root=self.root,
            deck=self.deck,
            process_corners=["typical", "ss"],
            temperatures_c=[-40.0, 27.0],
            run_point=run_point,
            build_record_body=build_record_body,
            summarize=lambda summary: [f"points: {len(summary)}"],
        )
        kwargs.update(overrides)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = campaign.run_device_main(**kwargs)
        return SimpleNamespace(
            code=code, out=buf.getvalue(), points=points, bodies=bodies
        )

    # -- grid traversal ---------------------------------------------------

    def test_the_grid_is_traversed_corner_outer_temperature_inner(self):
        run = self._run()
        self.assertEqual(
            [(corner, temp) for _, corner, temp in run.points],
            [("typical", -40.0), ("typical", 27.0), ("ss", -40.0), ("ss", 27.0)],
        )

    def test_run_point_is_handed_the_discovered_pdk(self):
        run = self._run()
        self.assertEqual([pdk for pdk, _, _ in run.points], [_PDK] * 4)

    def test_results_are_keyed_by_corner_and_temperature_in_grid_order(self):
        run = self._run()
        results = run.bodies[0][4]
        self.assertEqual(
            list(results),
            [("typical", -40.0), ("typical", 27.0), ("ss", -40.0), ("ss", 27.0)],
        )
        self.assertEqual([r["index"] for r in results.values()], [1, 2, 3, 4])

    def test_corner_key_maps_a_corner_object_to_the_name_records_use(self):
        # sim/low-side-power-switch iterates `corners.Corner` objects but keys
        # its results -- and labels its log banner -- by `corner.name`.
        corners = [SimpleNamespace(name="tt"), SimpleNamespace(name="ff")]
        run = self._run(
            process_corners=corners,
            temperatures_c=[27.5],
            corner_key=lambda corner: corner.name,
        )
        self.assertEqual(list(run.bodies[0][4]), [("tt", 27.5), ("ff", 27.5)])
        log = (self.stage / "corners" / self.RECORD / "tt_27.5c_nosupply.log").read_text()
        self.assertIn("* corner    : tt\n", log)
        self.assertIn("  tt_27.5c_nosupply: ok\n", run.out)

    def test_the_point_count_header_is_the_full_grid_size(self):
        self.assertIn(f"record {self.RECORD}: 4 corner points\n", self._run().out)

    # -- evidence ---------------------------------------------------------

    def test_every_point_log_lands_under_corners_record_cid(self):
        self._run()
        written = sorted(p.name for p in (self.stage / "corners" / self.RECORD).iterdir())
        self.assertEqual(written, [
            "ss_-40c_nosupply.log", "ss_27c_nosupply.log",
            "typical_-40c_nosupply.log", "typical_27c_nosupply.log",
        ])

    def test_a_point_log_is_the_device_banner_then_the_raw_output(self):
        self._run()
        path = self.stage / "corners" / self.RECORD / "typical_27c_nosupply.log"
        self.assertEqual(
            path.read_text(encoding="utf-8"),
            "* ====================================================================\n"
            f"* record-id : {self.RECORD}\n"
            "* testbench : tb_fake.spice\n"
            "* corner    : typical\n"
            "* temp      : 27 C\n"
            "* supply    : n/a (no supply rail in this device-level testbench)\n"
            "* pdk       : gf180mcuD (/nonexistent/gf180mcuD)\n"
            f"* ngspice   : {_NGSPICE}\n"
            "* run (UTC) : 2026-01-02T03:04:05Z\n"
            "* ====================================================================\n"
            "raw log for typical @ 27 C\n",
        )

    def test_the_deck_is_frozen_as_this_records_netlist_snapshot(self):
        self._run()
        snapshot = self.stage / "netlist-snapshots" / f"{self.RECORD}.spice"
        self.assertEqual(snapshot.read_text(encoding="utf-8"), self.deck.read_text())

    def test_the_record_body_and_path_are_handed_to_the_evidence_store(self):
        run = self._run()
        self.assertEqual(len(self.committed), 1)
        commit = self.committed[0]
        self.assertEqual(commit["stage"], self.stage)
        self.assertEqual(commit["repo_root"], self.root)
        self.assertEqual(commit["bench"], "fake-device")
        self.assertEqual(commit["rid"], self.RECORD)
        self.assertEqual(commit["record_text"], f"# Record {self.RECORD}\n")
        self.assertEqual(
            commit["record_path"], self.here / "records" / f"{self.RECORD}.md"
        )
        self.assertIn(
            f"wrote {self.here / 'records' / (self.RECORD + '.md')} "
            f"(evidence manifest {self.MANIFEST})\n",
            run.out,
        )

    def test_preflight_refuses_the_run_before_a_record_id_is_minted(self):
        self._run()
        self.assertEqual(self.preflighted, [self.root])

    def test_build_record_body_gets_the_stamp_parsed_from_the_record_id(self):
        run = self._run()
        record, stamp, pdk, ngspice, _ = run.bodies[0]
        self.assertEqual(record, self.RECORD)
        self.assertEqual(stamp, _STAMP)
        self.assertEqual(pdk, _PDK)
        self.assertEqual(ngspice, _NGSPICE)

    # -- dirty-tree disclosure (the behaviour this driver unifies) --------

    def test_a_dirty_input_tree_is_disclosed_by_every_runner(self):
        self.dirty = True
        self.assertIn(
            "warning: input tree (design/testbench/harness/docs) is dirty; "
            f"record {self.RECORD} will not be reproducible from commit "
            "abc1234 alone\n",
            self._run().out,
        )

    def test_a_clean_input_tree_prints_no_warning(self):
        self.assertNotIn("dirty", self._run().out)

    # -- per-runner hooks -------------------------------------------------

    def test_a_progress_line_reads_ok_unless_the_runner_says_otherwise(self):
        out = self._run().out
        self.assertIn("  typical_27c_nosupply: ok\n", out)

    def test_progress_detail_replaces_the_text_after_the_corner_id(self):
        out = self._run(
            progress_detail=lambda cid, extracted: f"index={extracted['index']}"
        ).out
        self.assertIn("  typical_-40c_nosupply: index=1\n", out)
        self.assertNotIn(": ok\n", out)

    def test_summarize_lines_are_printed_verbatim_after_the_manifest(self):
        out = self._run(
            summarize=lambda summary: ["anomalies: 1", "  - something drifted"]
        ).out
        tail = out.splitlines()[-3:]
        self.assertTrue(tail[0].startswith("wrote "))
        self.assertEqual(tail[1:], ["anomalies: 1", "  - something drifted"])

    def test_a_completed_run_exits_zero(self):
        self.assertEqual(self._run().code, 0)


class MismatchSelectionTests(_PatchedEnvCase):
    """One indexed point list feeds the printed counts and the dispatch.

    Issue #1415. `run_mismatch_main` and the ronw runner's own `main()` each
    built a set of selected indices, walked the grid a second time for the
    count they printed, and consulted the set a third time on dispatch --
    three traversals a future selection change had to keep in agreement. Each
    now filters the enumerated full grid once into ``(index, point)`` pairs:
    the length of that one list is every printed count, and iterating it is
    the dispatch. The index is the point's position in the *full* grid --
    `sample_seed` derives every recorded seed from it -- so a `--smoke` subset
    keeps the numbering the full run would have used rather than being
    re-enumerated after filtering.

    PDK-free and ngspice-free like the rest of this suite. The outside world
    is stubbed exactly as `RunEnvelopeTests` stubs it, and the two per-point
    campaign drivers are replaced by a recorder that runs nothing: it notes
    the ``(index, corner id, n_samples)`` it was handed and reports one
    converged result per leg to `progress`, so the printed totals are driven
    the way a real run's are.
    """

    #: Appears twice in the synthetic grid below, at indices 1 and 4.
    SMOKE = "ss_125c_vdrv5p00v"
    #: Each real runner's smoke point, by its position in the runner's own
    #: 5-corner x 3-temperature grid (corner outer, temperature inner).
    REAL_SMOKE_POINT = (("indrv", 8), ("inb", 8), ("taper", 6), ("ronw", 8))

    def setUp(self):
        super().setUp()
        self.dispatched = []
        self._patch((
            (campaign.harness_pdk, "find_pdk", lambda: _PDK),
            (campaign.harness_runner, "ngspice_version", lambda: _NGSPICE),
            (campaign.evidence_store, "preflight_or_exit", self.preflighted.append),
            (campaign.report, "git_provenance", self._fake_git),
            (campaign.report, "allocate_record_id", lambda *a, **k: self.RECORD),
            (campaign.tb_mod, "load", lambda path: _TB),
        ))

    def _record_point(self, point, index, n_samples, progress, outcome_cls):
        self.dispatched.append((index, point.corner_id, n_samples))
        # The `vinb_max_v` alias and the raw `mq6` line it must equal: what
        # the inb runner's `check_result` reads back from every converged run.
        result = PointResult(
            point=point, status="ok", measurements={"vinb_max_v": 5.0},
            message="", output="mq6 = 5.0\n",
        )
        for _ in range(n_samples + 3):
            progress(result)
        controls = [(MismatchSample(sample=CONTROL_SAMPLE, seed=s), result) for s in (1, 2)]
        samples = [(MismatchSample(sample=s, seed=s), result) for s in range(1, n_samples + 1)]
        return outcome_cls(point, result, controls, samples)

    def _stub_campaign_drivers(self):
        def run_point_campaign(
            tb, pdk, point, index, n_samples, workdir, jobs, progress,
            *, base_seed, outcome_cls=campaign.PointOutcome, **kwargs,
        ):
            return self._record_point(point, index, n_samples, progress, outcome_cls)

        def run_device_point_campaign(
            point, index, n_samples, jobs, progress, run_sample,
            *, base_seed, outcome_cls=campaign.PointOutcome, **kwargs,
        ):
            return self._record_point(point, index, n_samples, progress, outcome_cls)

        self._patch((
            (campaign, "run_point_campaign", run_point_campaign),
            (campaign, "run_device_point_campaign", run_device_point_campaign),
        ))

    @staticmethod
    def _grid():
        return [
            PvtPoint(corner=CORNERS[name], temp_c=temp, supplies={"vdrv": 5.0})
            for name, temp in (
                ("tt", 27.0), ("ss", 125.0), ("ff", -40.0), ("fs", 27.0), ("ss", 125.0),
            )
        ]

    def _mismatch_main(self, grid, *argv):
        self._stub_campaign_drivers()
        here = self.root / "sim" / "fake-mismatch"
        (here / "records").mkdir(parents=True)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = campaign.run_mismatch_main(
                list(argv), description="fake mismatch campaign",
                here=here, repo_root=self.root,
                source_experiment="fake-experiment", default_samples=5,
                base_seed=_BASE_SEED, outcome_cls=campaign.PointOutcome,
                build_points=lambda: grid,
                build_record_body=lambda *a, **k: ("# body\n", "PASS"),
                smoke_corner_id=self.SMOKE,
                progress_detail=lambda result: "detail",
                corner_width=len("ff_-40c_vdrv5p00v"),
                worst_sample=lambda outcome: None,
            )
        return SimpleNamespace(code=code, out=buf.getvalue(), dispatched=self.dispatched)

    @staticmethod
    def _points_header(count, n_samples):
        return (
            f"points     : {count} PVT x ({n_samples} draws + 1 baseline "
            f"+ 2 controls) = {count * (n_samples + 3)} runs\n"
        )

    # -- `run_mismatch_main` over a synthetic grid -------------------------

    def test_completion_counts_failures_in_baseline_controls_and_draws(self):
        outcome = _outcome([5.0] * 3, statuses=["ok", "failed", "ok"])
        outcome.baseline.status = "failed"
        outcome.controls[1][1].status = "error"
        with mock.patch.object(self, "_record_point", return_value=outcome):
            run = self._mismatch_main([_POINT], "-n", "3", "--no-write")
        self.assertIn("completed 3/6 runs", run.out)

    def test_a_full_run_dispatches_every_indexed_point_in_grid_order(self):
        run = self._mismatch_main(self._grid(), "-n", "7", "--no-write")
        self.assertEqual(run.dispatched, [
            (0, "tt_27c_vdrv5p00v", 7), (1, "ss_125c_vdrv5p00v", 7),
            (2, "ff_-40c_vdrv5p00v", 7), (3, "fs_27c_vdrv5p00v", 7),
            (4, "ss_125c_vdrv5p00v", 7),
        ])
        self.assertEqual(run.code, 0)
        self.assertIn(self._points_header(5, 7), run.out)
        self.assertIn("completed 50/50 runs", run.out)
        self.assertIn("[   50/50] ok     ss_125c_vdrv5p00v detail\n", run.out)

    def test_a_smoke_run_keeps_the_selected_points_full_grid_indices(self):
        run = self._mismatch_main(self._grid(), "-n", "7", "--smoke", "--no-write")
        self.assertEqual(run.dispatched, [(1, "ss_125c_vdrv5p00v", 3), (4, "ss_125c_vdrv5p00v", 3)])
        self.assertEqual(run.code, 0)
        self.assertIn(self._points_header(2, 3), run.out)
        self.assertIn("completed 12/12 runs", run.out)
        self.assertIn("[   12/12] ok     ss_125c_vdrv5p00v detail\n", run.out)

    def test_a_smoke_corner_absent_from_the_grid_runs_nothing(self):
        run = self._mismatch_main(self._grid()[:1], "--smoke", "--no-write")
        self.assertEqual(run.dispatched, [])
        self.assertEqual(run.code, 0)
        self.assertIn(self._points_header(0, 3), run.out)
        self.assertIn("completed 0/0 runs", run.out)

    # -- the four runners, over their own grids ----------------------------

    @staticmethod
    def _point_id(module, index):
        if hasattr(module, "build_points"):
            return module.build_points()[index].corner_id
        return PvtPoint(*module.GRID[index], supplies={}).corner_id

    def _drive(self, module, *argv):
        body = ("# body\n", "PASS", ()) if hasattr(module, "FLATTEN_NAMES") else ("# body\n", "PASS")
        self._patch(((module, "build_record_body", lambda *a, **k: body),))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = module.main(list(argv))
        return SimpleNamespace(code=code, out=buf.getvalue(), dispatched=self.dispatched)

    def test_every_runner_dispatches_the_full_grid_in_order(self):
        self._stub_campaign_drivers()
        for key in ("indrv", "inb", "taper", "ronw"):
            with self.subTest(runner=key):
                self.dispatched.clear()
                module = fixture.load_runner(key)
                n = module.DEFAULT_SAMPLES
                run = self._drive(module, "--no-write")
                self.assertEqual(run.code, 0)
                self.assertEqual(
                    run.dispatched,
                    [(i, self._point_id(module, i), n) for i in range(15)],
                )
                self.assertIn(self._points_header(15, n), run.out)
                if key != "ronw":
                    self.assertIn(f"completed {15 * (n + 3)}/{15 * (n + 3)} runs", run.out)

    def test_a_smoke_run_reports_six_runs_at_each_selected_point(self):
        self._stub_campaign_drivers()
        for key, index in self.REAL_SMOKE_POINT:
            with self.subTest(runner=key):
                self.dispatched.clear()
                module = fixture.load_runner(key)
                run = self._drive(module, "--no-write", "--smoke")
                self.assertEqual(run.code, 0)
                self.assertEqual(run.dispatched, [(index, self._point_id(module, index), 3)])
                self.assertIn(self._points_header(1, 3), run.out)
                if key != "ronw":
                    self.assertIn("completed 6/6 runs", run.out)


class DeviceCornerIdTests(unittest.TestCase):
    """`corners.device_corner_id` mints ids the evidence linter accepts.

    Issue #998. The helper's port from gf180-bandgap (#12) spelled a
    fractional temperature `27p5c`, but `evidence_lint.parse_corner_id`,
    which checks every raw corner-log filename, accepts only a decimal point
    there -- so a device runner sweeping one staged a log the linter rejects,
    and the standalone UVLO trip runner (retired by issue #1284) carried two
    hand-built copies of the rule. The helper's temperature field is now the
    evidence grammar's own, which
    `PvtPoint.corner_id` already spelled that way; integer temperatures,
    every committed log among them, are unchanged.
    """

    def test_integer_temperatures_keep_their_spelling(self):
        for temp, expected in ((-40.0, "-40c"), (27.0, "27c"), (125.0, "125c")):
            with self.subTest(temp_c=temp):
                self.assertEqual(
                    corners_mod.device_corner_id("typical", temp),
                    f"typical_{expected}_nosupply",
                )

    def test_every_committed_nosupply_log_name_is_what_the_helper_mints(self):
        """The three existing callers' records stay as recorded: each
        `<process>_<temp>c_nosupply` log is the helper's id for the process
        section and temperature its own name carries."""
        tracked = sorted(SIM_DIR.glob("*/corners/*/*_nosupply.log"))
        self.assertTrue(tracked, "no committed nosupply corner logs found")
        for path in tracked:
            stem = path.name[: -len(".log")]
            process, temp, supply = stem.rsplit("_", 2)
            with self.subTest(log=stem):
                self.assertEqual(supply, corners_mod.NO_SUPPLY)
                self.assertEqual(
                    corners_mod.device_corner_id(process, float(temp[:-1])), stem
                )

    def test_a_fractional_temperature_keeps_its_decimal_point_and_parses(self):
        for temp, expected in ((-27.5, "-27.5c"), (27.5, "27.5c")):
            with self.subTest(temp_c=temp):
                cid = corners_mod.device_corner_id("typical", temp)
                self.assertEqual(cid, f"typical_{expected}_nosupply")
                self.assertIsNone(parse_corner_id(cid))
                # ... spelled the way the PVT formatter spells the same field.
                pvt = PvtPoint(corner=CORNERS["tt"], temp_c=temp, supplies={})
                self.assertEqual(
                    pvt.corner_id, corners_mod.device_corner_id("tt", temp)
                )

    def test_the_supply_argument_still_names_the_supply_field(self):
        self.assertEqual(
            corners_mod.device_corner_id("typical", 27.5, "nwell2p97v"),
            "typical_27.5c_nwell2p97v",
        )
        self.assertIsNone(
            parse_corner_id(corners_mod.device_corner_id("typical", 27.5, "nwell2p97v"))
        )


class CliMatrixTests(_PatchedEnvCase):
    MANIFEST = Path("manifest.json")

    def test_completed_runs_check_the_matrix_once(self):
        bench = self.root / "sim" / "matrix-test" / "testbench"
        bench.mkdir(parents=True)
        (bench / "bench.spice").write_text("* test bench\n")
        (bench / "tb.json").write_text('{"netlist": "bench.spice", "measure": {"vout": "v(out)"}}')
        self._patch((
            (harness_cli, "REPO_ROOT", self.root),
            (harness_cli, "WORK_DIR", self.root / ".work"),
            (harness_cli, "find_pdk", lambda: _PDK),
            (harness_runner, "ngspice_version", lambda: _NGSPICE),
            (harness_runner, "run_point", StubRunner().run_point),
            (harness_report, "git_provenance", self._fake_git),
            (harness_cli.evidence_store, "preflight_or_exit", self.preflighted.append),
            (harness_cli.evidence_store, "commit_run", self._record_commit),
        ))

        for options in (["--subset-reason", "room-temperature sweep"], ["--no-write"]):
            with self.subTest(options=options), mock.patch.object(
                harness_report, "matrix_conformance", wraps=harness_report.matrix_conformance
            ) as check, contextlib.redirect_stdout(io.StringIO()):
                code = harness_cli.main([
                    str(bench), "--quiet", "--corners", "tt", "--temps", "27", "-j", "1", *options,
                ])
                self.assertEqual(code, harness_cli.EXIT_OK)
                check.assert_called_once()
        self.assertEqual(len(self.committed), 1)
        self.assertIn(
            "Gaps: temperature: missing -40 C, 125 C; process: only 1 corner(s) (tt); "
            "at least 3 expected.\n  - Justification: room-temperature sweep",
            self.committed[0]["record_text"],
        )


class CliDisclosureTests(_PatchedEnvCase):
    """`run_corners.py` discloses a dirty input tree like the envelope (#541).

    `harness/cli.py` does not sit on the envelope (measured, issue #541: its
    `--no-write` is offline debugging and must keep skipping the evidence
    preflight, which `start_run` cannot express for a driver with its own
    parser), so it calls the shared disclosure helper directly. These tests
    stop `cli.run()` at the head: everything past the record-id mint is
    stubbed, `runner.run_grid` raises `NgspiceMissing`, and `run()` reports
    and returns -- so the assertion only sees what the head printed.
    """

    def setUp(self):
        super().setUp()
        (self.root / "records").mkdir()

        fake_tb = SimpleNamespace(
            corners=["tt"], temperatures_c=[27.0],
            experiment="fake-tb", description=None, dut=None,
            experiment_dir=self.root, rails=corners_mod.DEFAULT_RAILS,
            stretch=None, subset_reason="",
        )

        def _run_grid(*args, **kwargs):
            raise harness_runner.NgspiceMissing("stub: no ngspice in this test")

        self._patch((
            (harness_cli, "_load_testbench", lambda argument, dut: fake_tb),
            (harness_cli, "find_pdk", lambda: SimpleNamespace()),
            (harness_cli.runner, "ngspice_version", lambda: "ngspice stub"),
            (harness_cli.report, "matrix_conformance",
             lambda tb, points: {"full": True, "missing": []}),
            (harness_cli.report, "git_provenance", self._fake_git),
            (harness_cli.report, "allocate_record_id", lambda *a, **k: self.RECORD),
            (harness_cli.evidence_store, "preflight_or_exit", self.preflighted.append),
            (harness_cli.evidence_store, "stage_dir", lambda *a, **k: self.root / "stage"),
            (harness_cli.runner, "run_grid", _run_grid),
        ))

    def _run(self, *extra):
        buf, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err):
            code = harness_cli.main(["--quiet", *extra, "fake-tb"])
        return code, buf.getvalue()

    def test_a_dirty_input_tree_is_disclosed_by_run_corners(self):
        self.dirty = True
        code, out = self._run("--no-write")
        self.assertIn(
            "warning: input tree (design/testbench/harness/docs) is dirty; "
            f"record {self.RECORD} will not be reproducible from commit "
            "abc1234 alone\n",
            out,
        )
        self.assertEqual(self.preflighted, [])

    def test_a_clean_input_tree_prints_no_warning(self):
        _, out = self._run("--no-write")
        self.assertNotIn("dirty", out)

    def test_no_write_still_discloses(self):
        self.dirty = True
        _, out = self._run("--no-write")
        self.assertIn("is dirty", out)

    def test_a_recording_run_discloses_too(self):
        self.dirty = True
        code, out = self._run("--corners", "tt", "--temps", "27",
                              "--subset-reason", "test", "-j", "2")
        self.assertIn("is dirty", out)
        self.assertEqual(self.preflighted, [harness_cli.REPO_ROOT])

    def test_the_warning_prints_once(self):
        self.dirty = True
        _, out = self._run("--no-write")
        self.assertEqual(out.count("is dirty"), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
