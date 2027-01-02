#!/usr/bin/env python3
"""Regression tests for ``sim/harness/runner.py``: deck composition and the
ordered batch loops.

    python3 sim/test_harness_runner.py     # or: python3 -m unittest ...

Standard-library ``unittest`` only, and deliberately **PDK-free and
ngspice-free**, matching ``sim/test_harness_checks.py``'s convention: put
``sim/`` on ``sys.path`` and import the ``harness`` package rather than
requiring the repo to be installed. ``compose_deck()`` is a pure function --
it takes a ``Testbench``/``Pdk``/``PvtPoint`` and returns a deck string, with
no ngspice invocation and no PDK install required (``Pdk.design_include`` and
``Pdk.model_lib`` are plain path properties; neither is read from disk by
``compose_deck`` itself) -- so this suite runs under the CI ``test`` job with
nothing but ``python3``, same as ``sim/test_harness_checks.py``.

Why this file exists (issue #146)
----------------------------------

A locally built, OpenMP-enabled ngspice reads its own ``spinit`` (or a
``.spiceinit``) for a default thread count. On a host whose ``spinit``
carries ``set num_threads=8``, every PVT point run through
``sim/run_corners.py -j N`` becomes pure oversubscription -- N harness
processes each *also* fanning out across 8 OpenMP threads on the same box --
measured at ~2000x slower for byte-identical measurements. The fix pins
``set num_threads=1`` in the generated deck's ``.control`` block so a run's
speed is independent of host ``spinit`` configuration; this test is the
regression guard that keeps it there.

Why ``ComposeDeckReltolDefaultTests`` exists (issue #156)
-----------------------------------------------------------

With no ``maxstep`` argument on ``tran`` and ngspice's own factory-default
``reltol`` (1e-3), local-truncation-error control is free to take timesteps
wide enough to straddle -- and skip the true peak of -- a sub-nanosecond
capacitive-coupling spike. Every recorded spec §2.3 gate-ceiling number so
far (decision records 0003-0006) is the peak of exactly that kind of spike,
so the harness-default deck was measuring a lower bound on the excursion,
not an upper one. ``compose_deck`` now appends a harness-wide
``.options reltol=1e-4`` default unless a testbench's own manifest already
opts into a ``reltol`` value (``sim/harness/README.md``'s
``"options": ["reltol=..."]`` syntax) -- a tighter ``reltol=1e-5`` was tried
first but rejected after a full 60-point PVT grid run aborted
("timestep too small") on 7 points it did not on a single-point test; these
tests pin the ``1e-4`` default staying in place, and that a manifest
override is honored rather than double-set.

Why ``RunGridTests`` / ``RunSamplesTests`` exist (issue #638)
-------------------------------------------------------------

``run_grid`` and ``run_samples`` carried two copies of the same
ordered-parallel loop -- pre-allocated result list, ``jobs <= 1`` sequential
vs. ``ThreadPoolExecutor`` + ``pool.map``, an ``on_result`` callback per
item -- differing only in the ``run_point`` keyword arguments. They now
share one private helper; these tests pin the contract the helper must keep
for each side: results in *input* order (not completion order) and one
``on_result`` per item whether ``jobs`` is 1 or more, plus the ``run_point``
arguments each wrapper passes -- ``log_dir`` for the grid, ``mc`` /
``keep_output=True`` / ``log_dir=None`` for the campaign. ``run_point`` is
stubbed, so like the rest of this suite they need no ngspice.

Why ``ParseScalarAssignmentsTests`` exists (issue #752)
--------------------------------------------------------

``runner.parse_measurements`` and ``sim/device-mv-fet``'s own parser each
carried a copy of ngspice's scalar-assignment numeric grammar and conversion
loop, so a correction to the grammar had to be made twice. Both now share one
grammar and one loop with two entry points that keep their own contract:
``parse_measurements`` reads only ``m_``-prefixed lines, strips the prefix
and *skips* a value ``float()`` rejects; ``parse_scalars`` reads bare
assignments under their exact names and *raises* on such a value.
``DeviceScalarsFromCommittedLogsTests`` replays the device record's 15
committed corner logs through the shared parser -- PDK-free, ngspice-free,
reading append-only evidence that never changes.
"""

from __future__ import annotations

import contextlib
import io
import json
import subprocess
import sys
import tempfile
import time
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

SIM_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SIM_DIR))

from harness import cli  # noqa: E402
from harness import report  # noqa: E402
from harness import runner as harness_runner  # noqa: E402
from harness.corners import CORNERS, PvtPoint, Rail  # noqa: E402
from harness.evidence_lint import parse_corner_id  # noqa: E402
from harness.montecarlo import (  # noqa: E402
    CONTROL_SAMPLE,
    MAX_SAMPLE,
    SEED_STRIDE,
    MismatchSample,
    mc_point,
    sample_seed,
)
from harness.pdk import Pdk  # noqa: E402
from harness.runner import (  # noqa: E402
    DEFAULT_TRAN_RELTOL,
    RELTOL_SOURCE_DEFAULT,
    RELTOL_SOURCE_MANIFEST,
    PointResult,
    compose_deck,
    effective_reltol,
)
from harness.testbench import Testbench  # noqa: E402

#: A minimal single-rail testbench -- enough to exercise every branch of
#: compose_deck() that doesn't require a real PDK checkout or netlist file
#: on disk (compose_deck only interpolates tb.netlist as a path string, it
#: never reads it).
_TB = Testbench(
    directory=SIM_DIR / "fake-experiment" / "testbench",
    name="fake-experiment",
    netlist=SIM_DIR / "fake-experiment" / "testbench" / "fake_tb.spice",
    rails=(Rail("vdrv", 5.0, 0.10),),
    analyses=("op",),
    measure={"vout": "v(vout)"},
)

#: A Pdk pointing at a nonexistent path -- fine, since Pdk.version() checks
#: Path.is_file() and falls back to "unknown" rather than raising, and
#: compose_deck only ever formats design_include/model_lib as path strings.
_PDK = Pdk(path=Path("/nonexistent/gf180mcuD"), variant="gf180mcuD", source="test")

_POINT = PvtPoint(corner=CORNERS["tt"], temp_c=27.0, supplies={"vdrv": 5.0})


def _record(*, options: tuple[str, ...] = (), **kwargs) -> dict:
    """A one-point PVT record for ``_TB`` carrying ``options``.

    Unlike ``compose_deck`` (which only interpolates ``_TB``'s paths),
    ``report.build_record`` reads the testbench's netlist/manifest bytes for
    their sha256 provenance, so the record is built while real files exist in
    a temporary directory. ``kwargs`` are forwarded to ``build_record`` on top
    of a complete set of valid arguments, so a keyword it does not accept is
    the only thing that can make the call raise.
    """
    with tempfile.TemporaryDirectory() as tmp:
        directory = Path(tmp) / "testbench"
        directory.mkdir()
        netlist = directory / "fake_tb.spice"
        netlist.write_text("* fake netlist fragment\n")
        (directory / "tb.json").write_text('{"netlist": "fake_tb.spice", "measure": {"vout": "v(vout)"}}\n')
        result = PointResult(point=_POINT, status="ok", measurements={"vout": 5.0})
        return report.build_record(
            tb=replace(_TB, directory=directory, netlist=netlist, options=options),
            pdk=_PDK,
            points=[_POINT],
            results=[result],
            ngspice="ngspice-47 : Circuit level simulation program",
            record_id="19700101-000000-0000000",
            started_utc="1970-01-01T00:00:00+00:00",
            wall_seconds=1.0,
            git={"commit": "0" * 40, "short": "0000000", "branch": "test", "dirty": False},
            **kwargs,
        )


class ComposeDeckThreadPinTests(unittest.TestCase):
    """The generated ``.control`` block must pin ngspice to one thread."""

    def test_deck_pins_num_threads_to_one(self):
        deck = compose_deck(_TB, _PDK, _POINT)
        self.assertIn("set num_threads=1", deck.splitlines())

    def test_num_threads_line_sits_in_the_control_block(self):
        # Guards against a future refactor accidentally emitting the line
        # outside .control/.endc, where ngspice would not apply it.
        deck_lines = compose_deck(_TB, _PDK, _POINT).splitlines()
        control_start = deck_lines.index(".control")
        control_end = deck_lines.index(".endc")
        self.assertIn("set num_threads=1", deck_lines[control_start:control_end])

    def test_alongside_the_existing_numdgt_and_noaskquit_pins(self):
        # compose_deck's own docstring/README describe num_threads=1 as
        # living "alongside" the pre-existing accuracy/prompt pins -- assert
        # all three survive together rather than one silently regressing.
        deck_lines = compose_deck(_TB, _PDK, _POINT).splitlines()
        for expected in ("set numdgt=10", "set noaskquit", "set num_threads=1"):
            with self.subTest(expected=expected):
                self.assertIn(expected, deck_lines)

    def test_shared_command_constant_is_the_literal_pin(self):
        # Issue #2539: NGSPICE_SINGLE_THREAD_CMD is the one spelling both
        # emitters read (here and script_helpers.control_preamble), so the
        # constant itself is pinned to the literal -- a typo introduced
        # while sharing it must fail here rather than propagate silently to
        # every deck through the tests below that compare against it.
        self.assertEqual(harness_runner.NGSPICE_SINGLE_THREAD_CMD, "set num_threads=1")

    def test_pin_is_the_last_set_line_before_the_analyses(self):
        # Issue #2539 left the other settings and their order alone: the pin
        # is the last ``set`` line, right after ``set noaskquit`` and
        # immediately before the first (indented) analysis line.
        deck_lines = compose_deck(_TB, _PDK, _POINT).splitlines()
        pin = deck_lines.index(harness_runner.NGSPICE_SINGLE_THREAD_CMD)
        self.assertEqual(deck_lines[pin - 1], "set noaskquit")
        self.assertEqual(deck_lines[pin + 1], "  op")

    def test_deck_reads_the_shared_command_constant(self):
        # A literal retyped into compose_deck would still compare equal to
        # the constant today, which is precisely the drift being guarded, so
        # the assertion is live: move the constant and the generated deck
        # must move with it, with no stale copy of the old spelling left.
        sentinel = "set num_threads=<shared>"
        with mock.patch.object(harness_runner, "NGSPICE_SINGLE_THREAD_CMD", sentinel):
            deck_lines = compose_deck(_TB, _PDK, _POINT).splitlines()
        self.assertIn(sentinel, deck_lines)
        self.assertNotIn("set num_threads=1", deck_lines)


class ComposeDeckReltolDefaultTests(unittest.TestCase):
    """The generated deck must default to the tightened transient tolerance."""

    def test_deck_gets_the_harness_default_reltol(self):
        deck = compose_deck(_TB, _PDK, _POINT)
        self.assertIn(f".options reltol={DEFAULT_TRAN_RELTOL}", deck.splitlines())

    def test_reltol_line_sits_before_the_dut_include(self):
        # Guards against a future refactor moving the default reltol .options
        # line after .include of the testbench/DUT, where it would still
        # apply (ngspice options are deck-global) but would misleadingly read
        # as testbench-specific rather than harness-wide. dut_sha256 reads
        # the DUT file's bytes, so it must exist on disk for this call.
        with tempfile.TemporaryDirectory() as tmp:
            dut = Path(tmp) / "fake_dut.spice"
            dut.write_text("* fake dut\n")
            tb = replace(_TB, dut=dut)
            deck_lines = compose_deck(tb, _PDK, _POINT).splitlines()
        reltol_idx = deck_lines.index(f".options reltol={DEFAULT_TRAN_RELTOL}")
        dut_idx = next(
            i for i, line in enumerate(deck_lines) if line.startswith(".include") and "fake_dut" in line
        )
        self.assertLess(reltol_idx, dut_idx)

    def test_manifest_reltol_override_is_honored_not_double_set(self):
        # A testbench that opts into its own reltol (sim/harness/README.md's
        # "options": ["reltol=..."] syntax) must see exactly that value in
        # the deck, with no harness-default line appended alongside it --
        # ngspice takes the *last* .options reltol= line, so a naive
        # unconditional append would silently overrule a deliberate choice.
        tb = replace(_TB, options=("reltol=1e-6",))
        deck_lines = compose_deck(tb, _PDK, _POINT).splitlines()
        reltol_lines = [line for line in deck_lines if "reltol" in line]
        self.assertEqual(reltol_lines, [".options reltol=1e-6"])

    def test_manifest_reltol_override_tolerates_whitespace_and_case(self):
        tb = replace(_TB, options=("RELTOL = 2e-6",))
        deck_lines = compose_deck(tb, _PDK, _POINT).splitlines()
        reltol_lines = [line for line in deck_lines if "reltol" in line.lower()]
        self.assertEqual(reltol_lines, [".options RELTOL = 2e-6"])

    def test_effective_reltol_reports_the_default_with_no_manifest_override(self):
        self.assertEqual(effective_reltol(_TB), (DEFAULT_TRAN_RELTOL, RELTOL_SOURCE_DEFAULT))

    def test_effective_reltol_reports_the_manifest_override(self):
        tb = replace(_TB, options=("reltol=3e-6",))
        self.assertEqual(effective_reltol(tb), ("3e-6", RELTOL_SOURCE_MANIFEST))

    def test_manifest_pinning_the_default_value_still_reads_as_an_override(self):
        # The source is a property of *where the value came from*, not of the
        # value itself: a manifest that deliberately pins the same string the
        # harness default currently happens to use is still an override. A
        # value comparison against DEFAULT_TRAN_RELTOL would mislabel it, and
        # would silently change every such manifest's label the day the
        # default moves.
        tb = replace(_TB, options=(f"reltol={DEFAULT_TRAN_RELTOL}",))
        self.assertEqual(effective_reltol(tb), (DEFAULT_TRAN_RELTOL, RELTOL_SOURCE_MANIFEST))


class RecordEnvironmentReltolTests(unittest.TestCase):
    """The record's Environment block must say which reltol convention ran.

    issue #156's "Suggested work" asks the harness to record the transient
    tolerance settings on each record, so a later reader can tell which
    convention produced a given number without cross-referencing this repo's
    git history.
    """

    def test_harness_default_reltol_is_reported(self):
        record = _record()
        self.assertEqual(record["environment"]["tran_reltol"], DEFAULT_TRAN_RELTOL)
        self.assertEqual(record["environment"]["tran_reltol_source"], RELTOL_SOURCE_DEFAULT)
        text = report.render_record(record, "fake-experiment")
        self.assertIn(
            f"Transient tolerance: reltol={DEFAULT_TRAN_RELTOL} (harness default)", text
        )

    def test_manifest_override_reltol_is_reported(self):
        record = _record(options=("reltol=1e-6",))
        self.assertEqual(record["environment"]["tran_reltol"], "1e-6")
        self.assertEqual(record["environment"]["tran_reltol_source"], RELTOL_SOURCE_MANIFEST)
        text = report.render_record(record, "fake-experiment")
        self.assertIn("Transient tolerance: reltol=1e-6 (manifest override)", text)

    def test_manifest_pinning_the_default_value_is_recorded_as_an_override(self):
        # Judge's review of PR #165: the source must not be inferred by
        # string-comparing the value against DEFAULT_TRAN_RELTOL -- a
        # manifest that explicitly pins the default's current value is an
        # override, and the record must say so.
        record = _record(options=(f"reltol={DEFAULT_TRAN_RELTOL}",))
        self.assertEqual(record["environment"]["tran_reltol"], DEFAULT_TRAN_RELTOL)
        self.assertEqual(record["environment"]["tran_reltol_source"], RELTOL_SOURCE_MANIFEST)
        text = report.render_record(record, "fake-experiment")
        self.assertIn(
            f"Transient tolerance: reltol={DEFAULT_TRAN_RELTOL} (manifest override)", text
        )


class StatisticalConventionIsFixedTests(unittest.TestCase):
    """A ``run_corners.py`` record is one measurement per PVT point, never a
    distribution claim (decision record 0017), so its Statistical convention
    line is a constant. Issue #2315: the CLI used to take a free-text
    ``--statistical-convention`` that let a corner-matrix record claim Monte
    Carlo draws that never ran.
    """

    N_A = "N/A (corner-matrix claim, not a distribution claim)"

    def test_record_carries_no_statistical_convention_key(self):
        self.assertNotIn("statistical_convention", _record())

    def test_rendered_line_is_the_constant(self):
        text = report.render_record(_record(), "fake-experiment")
        self.assertIn(f"- **Statistical convention**: {self.N_A}", text)
        self.assertEqual(text.count("**Statistical convention**"), 1)

    def test_build_record_rejects_the_parameter(self):
        # Every other argument is valid, so the TypeError can only come from
        # this keyword, and its message must name it.
        with self.assertRaisesRegex(TypeError, "statistical_convention"):
            _record(statistical_convention="N = 200 draws, 3 sigma")

    def test_cli_rejects_the_option(self):
        with self.assertRaises(SystemExit) as raised:
            cli.build_parser().parse_args(["--statistical-convention", "N = 200 draws", "fake-tb"])
        self.assertEqual(raised.exception.code, 2)


class CheckFailureOutputTests(unittest.TestCase):
    """One recorded run reports each check failure twice: a ``CHECK FAIL``
    line on the terminal and a verdict in the Markdown record. Issue #2530:
    both take the bound label and observed value from
    ``report.failure_detail``; these pin each output's exact wording around
    them, through the CLI, with the PVT run and artifact store stubbed.
    """

    MANIFEST = {
        "name": "fake-experiment",
        "netlist": "fake_tb.spice",
        "rails": {"vdrv": {"nominal_v": 5.0, "tolerance": 0.1, "extra_v": [6.0]}},
        "stretch": True,
        "corners": ["tt"],
        "temperatures_c": [27],
        "measure": {"ipeak_a": "i(vimeas)", "tdelay_s": "td", "voffset_v": "v(off)"},
        "checks": {
            "ipeak_a": {"min": 0.5, "stretch": {"min": 1.0}},
            "tdelay_s": {"max": 50e-9},
            # Every reading is zero, so the spread is undefined.
            "voffset_v": {"max_spread_pct": 10.0},
        },
        "subset_reason": "unit test",
    }

    @staticmethod
    def _run_grid(tb, pdk, points, *args, **kwargs):
        ipeak = {4.5: 0.41234567, 5.0: 0.88, 5.5: 0.88, 6.0: 0.88}
        return [
            PointResult(
                point=point,
                status="ok",
                measurements={
                    "ipeak_a": ipeak[point.supplies["vdrv"]],
                    "tdelay_s": 6e-8 if point.supplies["vdrv"] == 4.5 else 2e-8,
                    "voffset_v": 0.0,
                },
            )
            for point in points
        ]

    def test_terminal_and_record_wording(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.ExitStack() as stack:
            directory = Path(tmp) / "fake-experiment" / "testbench"
            directory.mkdir(parents=True)
            (directory / "fake_tb.spice").write_text("* fake netlist fragment\n")
            (directory / "tb.json").write_text(json.dumps(self.MANIFEST))
            stage = Path(tmp) / "stage"
            for target, name, value in (
                (cli, "find_pdk", mock.Mock(return_value=_PDK)),
                (cli.runner, "ngspice_version", mock.Mock(return_value="ngspice-47")),
                (cli.runner, "run_grid", self._run_grid),
                (cli.evidence_store, "preflight_or_exit", mock.Mock()),
                (cli.evidence_store, "stage_dir", mock.Mock(return_value=stage)),
            ):
                stack.enter_context(mock.patch.object(target, name, value))
            commit_run = stack.enter_context(mock.patch.object(cli.evidence_store, "commit_run"))
            stack.enter_context(contextlib.redirect_stderr(io.StringIO()))
            stdout = stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
            status = cli.main([str(directory), "--quiet"])

        self.assertEqual(status, cli.EXIT_CHECK_FAILED)
        low, stretch = (
            PvtPoint(corner=CORNERS["tt"], temp_c=27.0, supplies={"vdrv": volts}).corner_id
            for volts in (4.5, 6.0)
        )
        self.assertEqual(
            [line for line in stdout.getvalue().splitlines() if "CHECK FAIL" in line],
            [
                f"  CHECK FAIL ipeak_a min=0.5 got 0.412346 at {low}",
                f"  CHECK FAIL ipeak_a min [stretch]=1 got 0.88 at {stretch}",
                f"  CHECK FAIL tdelay_s max=5.000000e-08 got 6.000000e-08 at {low}",
                "  CHECK FAIL voffset_v max_spread_pct=10 got n/a at grid",
            ],
        )
        record_lines = commit_run.call_args.kwargs["record_text"].splitlines()
        self.assertEqual(
            [line for line in record_lines if "FAIL — " in line or "Grid-level" in line],
            [
                f"  | `{low}` | 0.412346 | 6.000000e-08 | 0 | FAIL — "
                "ipeak_a min=0.5 (got 0.412346); "
                "tdelay_s max=5.000000e-08 (got 6.000000e-08) |",
                f"  | `{stretch}` | 0.88 | 2.000000e-08 | 0 | FAIL — "
                "ipeak_a min [stretch]=1 (got 0.88) |",
                "  Grid-level check failures: voffset_v max_spread_pct=10 (got n/a).",
            ],
        )


class ComposeDeckMonteCarloTests(unittest.TestCase):
    """Deck composition for a Monte Carlo / local-mismatch draw (issue #204).

    The statistical block must land *after* the corner ``.lib`` sections:
    the PDK's own ``design.ngspice`` (included ahead of them) sets both
    ``sw_stat_global`` and ``sw_stat_mismatch`` to 0, and ngspice takes the
    last ``.param`` definition of a name -- so an override emitted with the
    other PVT parameters at the top of the deck would be silently undone by
    the PDK and every "Monte Carlo" run would quietly be a nominal run.
    """

    def _lines(self, mc):
        return compose_deck(_TB, _PDK, _POINT, mc=mc).splitlines()

    def test_no_mc_deck_is_unchanged(self):
        # Every non-Monte-Carlo run must be byte-identical to what the
        # harness produced before Monte Carlo support existed.
        deck = compose_deck(_TB, _PDK, _POINT)
        self.assertNotIn("sw_stat_mismatch", deck)
        self.assertNotIn("seed=", deck)

    def test_mismatch_switch_and_seed_are_emitted(self):
        lines = self._lines(MismatchSample(sample=7, seed=1234))
        self.assertIn(".param sw_stat_mismatch=1", lines)
        self.assertIn(".param sw_stat_global=0", lines)
        self.assertIn(".options seed=1234", lines)

    def test_control_sample_switches_mismatch_off(self):
        lines = self._lines(MismatchSample(sample=CONTROL_SAMPLE, seed=99))
        self.assertIn(".param sw_stat_mismatch=0", lines)
        self.assertIn(".options seed=99", lines)

    def test_statistical_block_follows_the_corner_lib_sections(self):
        lines = self._lines(MismatchSample(sample=1, seed=5))
        last_lib = max(i for i, line in enumerate(lines) if line.startswith(".lib "))
        switch = lines.index(".param sw_stat_mismatch=1")
        self.assertGreater(switch, last_lib)

    def test_global_skew_stays_off_even_for_a_mismatch_draw(self):
        # Double-counting guard: the deterministic .LIB process corner is the
        # harness's global-skew axis, so a Monte Carlo draw must never also
        # let the PDK draw a random global skew.
        for sample in (CONTROL_SAMPLE, 1, 250):
            with self.subTest(sample=sample):
                lines = self._lines(MismatchSample(sample=sample, seed=1))
                self.assertIn(".param sw_stat_global=0", lines)
                self.assertNotIn(".param sw_stat_global=1", lines)


class MonteCarloSampleTests(unittest.TestCase):
    """Sample identity, seeding and corner-id formation."""

    def test_control_sample_is_not_enabled(self):
        self.assertFalse(MismatchSample(sample=CONTROL_SAMPLE, seed=1).enabled)
        self.assertTrue(MismatchSample(sample=1, seed=1).enabled)

    def test_token_is_four_digits(self):
        self.assertEqual(MismatchSample(sample=0, seed=1).token, "mc0000")
        self.assertEqual(MismatchSample(sample=42, seed=1).token, "mc0042")

    def test_out_of_range_sample_is_refused(self):
        with self.assertRaises(ValueError):
            MismatchSample(sample=MAX_SAMPLE + 1, seed=1)

    def test_seed_derivation_is_collision_free_across_points(self):
        seeds = {
            sample_seed(1000, point, sample)
            for point in range(20)
            for sample in (0, 1, MAX_SAMPLE)
        }
        self.assertEqual(len(seeds), 60)

    def test_seed_derivation_is_deterministic(self):
        self.assertEqual(sample_seed(7, 3, 5), sample_seed(7, 3, 5))
        self.assertNotEqual(sample_seed(7, 3, 5), sample_seed(7, 3, 6))

    def test_seed_stride_exceeds_max_sample(self):
        self.assertGreater(SEED_STRIDE, MAX_SAMPLE)

    def test_mc_corner_id_parses_under_the_ratified_grammar(self):
        # The mc token rides in the *process* field precisely so the id stays
        # inside sim/README.md's corner-id grammar, which the evidence linter
        # enforces on every committed raw log filename.
        point = PvtPoint(
            corner=CORNERS["ss"], temp_c=125.0, supplies={"vlogic": 3.30, "vdrv": 6.00}
        )
        labelled = mc_point(point, MismatchSample(sample=42, seed=1))
        self.assertEqual(
            labelled.corner_id, "ss_mc0042_125c_vlogic3p30v-vdrv6p00v"
        )
        self.assertIsNone(parse_corner_id(labelled.corner_id))

    def test_mc_point_preserves_the_simulated_corner_sections(self):
        # Only the *label* changes; the .lib sections -- the actual process
        # skew simulated -- must survive untouched, or a "mismatch at ss"
        # record would silently be a mismatch-at-something-else record.
        point = PvtPoint(corner=CORNERS["ss"], temp_c=27.0, supplies={"vdrv": 5.0})
        labelled = mc_point(point, MismatchSample(sample=1, seed=1))
        self.assertEqual(labelled.corner.sections, CORNERS["ss"].sections)
        self.assertEqual(labelled.temp_c, point.temp_c)
        self.assertEqual(labelled.supplies, point.supplies)


class _RunPointStubbed(unittest.TestCase):
    """Swaps a recording stub in for ``runner.run_point`` for one test.

    ``run_grid``/``run_samples`` look ``run_point`` up on their module at
    call time, so replacing the attribute drives either batch loop with no
    ngspice. A subclass fills ``self.tags`` -- one distinct value per item,
    in input order -- and implements ``_tag`` to read an item's tag back off
    its ``run_point`` arguments. The stub answers with a ``PointResult``
    carrying ``vout = tag`` and sleeps longer for earlier tags, so under
    ``jobs > 1`` the last item finishes first: a loop that kept completion
    order instead of input order would hand its results back reversed.
    """

    #: Sleep gap between neighbouring tags; a stubbed batch of ``n`` items
    #: finishes in ``n * _STEP_S``.
    _STEP_S = 0.004

    def setUp(self):
        self.tags = []
        self.calls = []
        self.seen = []
        saved = harness_runner.run_point
        harness_runner.run_point = self._run_point
        self.addCleanup(setattr, harness_runner, "run_point", saved)

    def _tag(self, point, kwargs):
        raise NotImplementedError

    def _run_point(self, tb, pdk, point, workdir, **kwargs):
        tag = self._tag(point, kwargs)
        self.calls.append((point, kwargs))
        time.sleep(self._STEP_S * (len(self.tags) - self.tags.index(tag)))
        return PointResult(point=point, status="ok", measurements={"vout": tag})

    def assert_input_order_and_callbacks(self, results):
        self.assertEqual([r.measurements["vout"] for r in results], self.tags)
        # One on_result per item, each handed the very result returned --
        # never a copy, never the same one twice.
        self.assertEqual(
            sorted(r.measurements["vout"] for r in self.seen), sorted(self.tags)
        )
        self.assertEqual({id(r) for r in self.seen}, {id(r) for r in results})
        self.assertEqual(len(self.calls), len(self.tags))


class RunGridTests(_RunPointStubbed):
    """``run_grid``: results in grid order, one ``on_result`` per point."""

    def setUp(self):
        super().setUp()
        self.tags = [-40.0, 27.0, 125.0]
        self.points = [
            PvtPoint(corner=CORNERS["tt"], temp_c=temp, supplies={"vdrv": 5.0})
            for temp in self.tags
        ]

    def _tag(self, point, kwargs):
        return point.temp_c

    def _run(self, jobs):
        return harness_runner.run_grid(
            _TB, _PDK, self.points, Path("scratch"), jobs=jobs,
            on_result=self.seen.append,
        )

    def test_sequential_results_follow_grid_order(self):
        results = self._run(jobs=1)
        self.assert_input_order_and_callbacks(results)
        self.assertEqual([r.point for r in results], self.points)

    def test_parallel_results_follow_grid_order_not_completion_order(self):
        self.assert_input_order_and_callbacks(self._run(jobs=3))

    def test_on_result_is_optional(self):
        results = harness_runner.run_grid(_TB, _PDK, self.points, Path("scratch"))
        self.assertEqual([r.measurements["vout"] for r in results], self.tags)

    def test_every_point_runs_through_run_point_with_the_grid_arguments(self):
        # The plain grid hands run_point the evidence log_dir and the
        # timeout, nothing more -- selecting a mismatch draw and keeping the
        # raw text are run_samples's deliberate differences.
        log_dir = Path("evidence") / "corners" / "record"
        harness_runner.run_grid(
            _TB, _PDK, self.points, Path("scratch"), jobs=1,
            timeout_s=7, log_dir=log_dir,
        )
        self.assertEqual([point for point, _kwargs in self.calls], self.points)
        for _point, kwargs in self.calls:
            self.assertEqual(kwargs, {"timeout_s": 7, "log_dir": log_dir})


class RunSamplesTests(_RunPointStubbed):
    """``run_samples``: results in input order, one ``on_result`` per draw."""

    def setUp(self):
        super().setUp()
        self.tags = [1, 2, 3, 4, 5]
        self.samples = [
            (mc_point(_POINT, mc), mc)
            for mc in (MismatchSample(sample=s, seed=1000 + s) for s in self.tags)
        ]

    def _tag(self, point, kwargs):
        return kwargs["mc"].sample

    def _run(self, jobs):
        return harness_runner.run_samples(
            _TB, _PDK, self.samples, Path("scratch"), jobs=jobs,
            on_result=self.seen.append,
        )

    def test_sequential_results_follow_input_order(self):
        results = self._run(jobs=1)
        self.assert_input_order_and_callbacks(results)
        self.assertEqual(
            [r.point for r in results], [point for point, _mc in self.samples]
        )

    def test_parallel_results_follow_input_order_not_completion_order(self):
        self.assert_input_order_and_callbacks(self._run(jobs=3))

    def test_on_result_is_optional(self):
        results = harness_runner.run_samples(_TB, _PDK, self.samples, Path("scratch"))
        self.assertEqual([r.measurements["vout"] for r in results], self.tags)

    def test_every_draw_runs_through_run_point_with_the_campaign_arguments(self):
        # The campaign's two deliberate differences from the grid (see
        # run_samples's docstring): the raw text comes back on the result,
        # and logs stay in the scratch workdir rather than the evidence tree.
        harness_runner.run_samples(
            _TB, _PDK, self.samples, Path("scratch"), jobs=1, timeout_s=7
        )
        self.assertEqual(len(self.calls), len(self.samples))
        for (point, kwargs), (labelled, mc) in zip(self.calls, self.samples):
            self.assertIs(point, labelled)
            self.assertIs(kwargs["mc"], mc)
            self.assertEqual(
                kwargs,
                {"timeout_s": 7, "log_dir": None, "mc": mc, "keep_output": True},
            )


class RunPointFailureMessageTests(unittest.TestCase):
    """``run_point``'s message when a measurement is missing: the first full
    ngspice error line, else the exit code."""

    def _message(self, stdout):
        proc = subprocess.CompletedProcess([], 1, stdout=stdout, stderr="")
        with tempfile.TemporaryDirectory() as workdir:
            with mock.patch.object(harness_runner.subprocess, "run", return_value=proc):
                result = harness_runner.run_point(_TB, _PDK, _POINT, Path(workdir))
        self.assertEqual(result.status, "failed")
        return result.message

    def test_first_error_line_is_reported_whole(self):
        output = "banner\n  Error: first problem\nFatal: second problem\n"
        self.assertEqual(self._message(output), "Error: first problem")

    def test_exit_code_is_reported_without_an_error_line(self):
        self.assertEqual(
            self._message("banner\n"), "ngspice exit 1, no measurements parsed"
        )


class ParseScalarAssignmentsTests(unittest.TestCase):
    """``parse_measurements`` / ``parse_scalars``: one ngspice scalar-assignment
    grammar and conversion loop, two entry points that differ in what they
    read and in what they do with a malformed value."""

    def test_parse_measurements_keeps_prefixed_assignments_and_strips_the_prefix(self):
        text = (
            "m_vout = 6.9043645202e-01\n"
            "idsat_n06 = 5.6936940284e-03\n"
            " Reference value :  0.00000e+00\n"
            "Doing analysis at TEMP = 27.000000 and TNOM = 27.000000\n"
            "\n"
        )
        self.assertEqual(harness_runner.parse_measurements(text), {"vout": 0.69043645202})

    def test_parse_scalars_keeps_bare_assignments_under_their_exact_names(self):
        # Nothing is stripped here: a prefixed line is just another lowercase
        # name, and the ``m_`` filter belongs to ``parse_measurements`` alone.
        text = (
            "idsat_n06 = 5.6936940284e-03\n"
            "  \tcgd_n06 = -1.215032816e-18  \n"
            "m_vout = 6.9043645202e-01\n"
            "Doing analysis at TEMP = 27.000000 and TNOM = 27.000000\n"
        )
        self.assertEqual(
            harness_runner.parse_scalars(text),
            {
                "idsat_n06": 5.6936940284e-03,
                "cgd_n06": -1.215032816e-18,
                "m_vout": 0.69043645202,
            },
        )

    def test_signed_values_and_exponents_convert_through_both_entry_points(self):
        numbers = "x = -1.5e+00\nx2 = +2E-03\nx3 = 3\nx4 = .5\nx5 = 5.\nx6 = 1e-12\n"
        expected = {"x": -1.5, "x2": 0.002, "x3": 3.0, "x4": 0.5, "x5": 5.0, "x6": 1e-12}
        self.assertEqual(harness_runner.parse_scalars(numbers), expected)
        prefixed = "".join(f"m_{line}\n" for line in numbers.splitlines())
        self.assertEqual(harness_runner.parse_measurements(prefixed), expected)

    def test_parse_measurements_skips_a_malformed_value(self):
        text = "m_good = 3.0\nm_bad = 1..2\nm_other = 4.0\n"
        self.assertEqual(
            harness_runner.parse_measurements(text), {"good": 3.0, "other": 4.0}
        )

    def test_parse_scalars_raises_on_a_malformed_value(self):
        with self.assertRaises(ValueError):
            harness_runner.parse_scalars("idsat_n06 = 1..2\n")

    def test_last_assignment_of_a_name_wins_in_both_entry_points(self):
        self.assertEqual(harness_runner.parse_scalars("x = 1.0\nx = 2.0\n"), {"x": 2.0})
        self.assertEqual(
            harness_runner.parse_measurements("m_x = 1.0\nm_x = 2.0\n"), {"x": 2.0}
        )

    def test_bare_names_are_lowercase_only_unlike_measurement_names(self):
        text = "Idsat = 1.0\n_x = 1.0\n1x = 1.0\nidsat = 1.0\n"
        self.assertEqual(harness_runner.parse_scalars(text), {"idsat": 1.0})
        self.assertEqual(
            harness_runner.parse_measurements("m_Vout = 1.0\nm__x = 2.0\n"),
            {"Vout": 1.0, "_x": 2.0},
        )


#: The device record's committed corner logs: 5 process x 3 temperature
#: points, each printing the same 24 scalars.
_DEVICE_CORNERS = SIM_DIR / "device-mv-fet" / "corners" / "20260808-023237-61e0c25"

#: The ``idsat_*`` / ``ioff_*`` / ``cgg_*`` / ``cgd_*`` assignments of
#: ``typical_27c_nosupply.log`` -- the six devices x four quantities the device
#: deck prints at every corner, exactly as its ``extract()`` indexes them.
_DEVICE_SCALARS = {
    "idsat_n06": 5.6936940284e-03,
    "idsat_p06": -2.890415449e-03,
    "idsat_n05": 4.9858223960e-03,
    "idsat_p05": -2.339996494e-03,
    "idsat_n33": 5.0844381122e-03,
    "idsat_p33": -2.495778054e-03,
    "ioff_n06": 7.0391664308e-12,
    "ioff_p06": -8.333423067e-12,
    "ioff_n05": 6.4549649257e-12,
    "ioff_p05": -6.963588070e-12,
    "ioff_n33": 1.5606088895e-11,
    "ioff_p33": -5.520632327e-12,
    "cgg_n06": 9.5830358509e-15,
    "cgd_n06": -1.215032816e-18,
    "cgg_p06": 9.1873666080e-15,
    "cgd_p06": 2.0969794564e-17,
    "cgg_n05": 7.9943960748e-15,
    "cgd_n05": -1.193879497e-18,
    "cgg_p05": 8.4394996639e-15,
    "cgd_p05": 2.9168958383e-17,
    "cgg_n33": 6.9332026709e-15,
    "cgd_n33": 1.0691557830e-16,
    "cgg_p33": 9.5947370556e-15,
    "cgd_p33": 6.8002152264e-17,
}


class DeviceScalarsFromCommittedLogsTests(unittest.TestCase):
    """The device runner's entry point reads each committed corner log back as
    exactly the scalars its extractor consumes, and the harness entry point
    reads none of them."""

    def test_every_committed_corner_log_yields_exactly_the_24_device_scalars(self):
        logs = sorted(_DEVICE_CORNERS.glob("*.log"))
        self.assertEqual(len(logs), 15)
        for log in logs:
            with self.subTest(log=log.name):
                self.assertEqual(
                    set(harness_runner.parse_scalars(log.read_text())),
                    set(_DEVICE_SCALARS),
                )

    def test_committed_scalars_convert_verbatim_and_none_carry_the_harness_prefix(self):
        text = (_DEVICE_CORNERS / "typical_27c_nosupply.log").read_text()
        self.assertEqual(harness_runner.parse_scalars(text), _DEVICE_SCALARS)
        self.assertEqual(harness_runner.parse_measurements(text), {})


class PdkVersionTests(unittest.TestCase):
    """``Pdk.version`` reads ``SOURCES`` once per lookup (issue #1537)."""

    def test_precedence_and_one_read_per_lookup(self):
        cases = (
            ("open_pdks abc123\nopen_pdks later\n", "abc123"),
            ("magic 1\n\nopen_pdks abc123\n", "abc123"),
            ("\n  open_pdks  \r\nmagic 1\r\n", "open_pdks"),
            ("\n  magic 1  \nnetgen 2\n", "magic 1"),
            (" \n\n", "unknown"),
        )
        for text, expected in cases:
            with self.subTest(text=text), mock.patch.object(
                Path, "is_file", return_value=True
            ), mock.patch.object(Path, "read_text", return_value=text) as read:
                self.assertEqual(_PDK.version, expected)
                read.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
