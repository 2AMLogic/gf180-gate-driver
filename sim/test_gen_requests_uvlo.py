#!/usr/bin/env python3
"""The UVLO generators, decks and records read one definition.

    python3 sim/test_gen_requests_uvlo.py    # or: python3 -m unittest ...

The per-area sibling of ``sim/test_gen_requests.py`` (issue #1266), which
holds the byte comparison every generator is held to. The byte comparison
cannot see a value typed twice within one path move in one place and not the
other, so the classes here read those parities off the committed requests,
decks and records instead: the standalone runner
(``uvlo-trip-verification/run_uvlo_trip.py``) and the record it renders, the
KLT trip generator beside it, the reference study's trip and response
requests, and the guaranteed-off probe -- each held to the grading limits,
levels, sweep axes and transient arguments of the harness module it shares
with the others. An edit goes into a sandbox input and the requests, decks or
record are read back; a check reads what a path writes or renders, never how
its source imports or spells a constant (the operator's ruling, #796). Each
class's docstring carries its own rationale.

Standard-library ``unittest`` only, PDK-free and klt-free, like the byte
comparison; the sandbox, loader and regression helpers are
``sim/gen_requests_testlib.py``'s, and nothing under ``sim/`` is written.
"""

from __future__ import annotations

import datetime
import importlib.util
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import uuid
from collections.abc import Callable
from functools import partial
from types import SimpleNamespace
from unittest import mock


SIM = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(SIM))

from gen_requests_testlib import (  # noqa: E402
    _AT_RE,
    _PWL_RE,
    _RAMP_RE,
    _WINDOW,
    GUARANTEED_OFF_BELOW_WINDOW,
    GUARANTEED_OFF_KLT,
    GUARANTEED_OFF_RELEASED_CONTROL,
    LMOS_CAMPAIGN_LENGTHS,
    STARTUP_KLT,
    UVLO_KLT,
    UVLO_RECORDS,
    _at_suffix,
    _committed_uvlo_dut,
    _json_number,
    _load_guaranteed_off_generator,
    _load_harness_corners,
    _load_harness_klt_uvlo,
    _load_harness_uvlo_levels,
    _load_harness_uvlo_limits,
    _load_harness_uvlo_transient,
    _load_run_uvlo_trip,
    _load_startup_generator,
    _load_uvlo_trip_generator,
    _mirror_generators,
    _parse_request,
    _regenerate_under_edit,
    _run_generator,
    _run_in_sandbox,
    _stage_generator,
    _tracked_campaigns,
    _tracked_files,
    _tracked_requests,
    _twins,
    _written_requests,
)


class UvloRequestsRestateTheHarnessScript(unittest.TestCase):
    """The UVLO requests still score what ``run_uvlo_trip.py`` scores.

    ``uvlo-trip-verification/klt/gen_requests.py``'s bounds are the ones
    ``../run_uvlo_trip.py`` grades against. Both import the three scored
    bounds from ``harness/uvlo_limits.py`` rather than each re-typing them
    (``klt`` wants plain numbers in ``limits`` and in the ``.meas`` strings,
    which is why the generator derives its ``{"min", "max"}`` dicts from the
    shared tuples rather than serializing them). This class is the byte-side
    half of the check -- read off the committed requests, which are what the
    sign-off grader actually sees -- while
    ``UvloGradingLimitsHaveOneDefinition`` follows an edit to the shared
    module through the runner's verdicts and both generators' limits.

    ``uvlo-reference-study/klt/gen_startup_requests.py`` grades the DR-0024
    startup grid against the same ratified falling-trip floor, lockout level
    and OUT-low proxy; it imports them from the harness modules the trip
    request is built from rather than re-typing them, and its ramp and hold
    requests are read here the same way.
    """

    @classmethod
    def setUpClass(cls) -> None:
        cls.script = _load_run_uvlo_trip()
        cls.trip = json.loads((UVLO_KLT / "request-trip.json").read_text())
        cls.response = json.loads((UVLO_KLT / "request-response.json").read_text())
        cls.startup_ramp = json.loads(
            (STARTUP_KLT / "request-startup-ramp-slow.json").read_text()
        )
        cls.startup_hold = json.loads(
            (STARTUP_KLT / "request-startup-hold-2v0.json").read_text()
        )

    @staticmethod
    def _measurement(request, name):
        for meas in request["measurements"]:
            if meas["name"] == name:
                return meas
        raise AssertionError(f"no measurement named {name!r}")

    def test_trip_limits_match_run_uvlo_trip_ranges(self) -> None:
        falling_lo, falling_hi = self.script.FALLING_RANGE
        rising_lo, rising_hi = self.script.RISING_RANGE
        self.assertEqual(
            self._measurement(self.trip, "falling_trip_v")["limits"],
            {"min": falling_lo, "max": falling_hi},
        )
        self.assertEqual(
            self._measurement(self.trip, "rising_trip_v")["limits"],
            {"min": rising_lo, "max": rising_hi},
        )
        # Decision record 0001 Decision 4 gives hysteresis a typical value only,
        # so the request must keep reporting it ungraded.
        self.assertNotIn("limits", self._measurement(self.trip, "hysteresis_v"))

    def test_response_limit_matches_run_uvlo_trip_max(self) -> None:
        self.assertEqual(
            self._measurement(self.response, "response_s")["limits"],
            {"max": self.script.RESPONSE_MAX_S},
        )

    def test_measurement_thresholds_match_run_uvlo_trip(self) -> None:
        """The levels baked into the ``.meas`` strings, not just the bounds."""
        lockout = f"v(lockout)={self.script.LOCKOUT_LEVEL_V:g}"
        for name in ("falling_trip_v", "rising_trip_v"):
            self.assertIn(lockout, self._measurement(self.trip, name)["spice"])

        response = self._measurement(self.response, "response_s")["spice"]
        # Timed from the ratified typical falling trip to the shared OUT-low
        # proxy -- see the generator's module docstring for the ~1 ns difference
        # from the harness, which times from each corner's own measured trip.
        self.assertIn(f"VAL={self.script.FALLING_TYP:g} FALL=1", response)
        self.assertIn(f"VAL={self.script.OUT_LOW_V:g} FALL=1", response)

    def test_temperature_axis_matches_run_uvlo_trip(self) -> None:
        for request in (self.trip, self.response):
            self.assertEqual(request["corners"]["temperature_c"], self.script.TEMPS)

    def test_startup_ramp_and_hold_restate_run_uvlo_trip(self) -> None:
        """The DR-0024 startup grid grades against the same ratified numbers.

        Read off a slow ramp (release crossing graded against the falling-trip
        window floor, its WHEN thresholds at the lockout level) and a stuck
        2.0 V rail (asserted state graded against the lockout level and the
        OUT-low proxy): gen_startup_requests.py's release floor, lockout
        level, OUT-low proxy and temperature axis are the ones
        run_uvlo_trip.py scores with.
        """
        lockout = f"v(lockout)={self.script.LOCKOUT_LEVEL_V:g}"
        self.assertEqual(
            self._measurement(self.startup_ramp, "release_v")["limits"],
            {"min": self.script.FALLING_RANGE[0]},
        )
        for name in ("release_v", "assert_v"):
            self.assertIn(
                lockout, self._measurement(self.startup_ramp, name)["spice"]
            )
        self.assertEqual(
            self._measurement(self.startup_hold, "lockout_min")["limits"],
            {"min": self.script.LOCKOUT_LEVEL_V},
        )
        self.assertEqual(
            self._measurement(self.startup_hold, "out_max")["limits"],
            {"max": self.script.OUT_LOW_V},
        )
        for request in (self.startup_ramp, self.startup_hold):
            self.assertEqual(
                request["corners"]["temperature_c"], self.script.TEMPS
            )


class UvloGradingLimitsHaveOneDefinition(unittest.TestCase):
    """The runner's verdicts and both generators' limits read one definition.

    ``run_uvlo_trip.py`` and ``klt/gen_requests.py`` both import
    ``harness/uvlo_limits.py``. A literal copy of DR-0001's scored bounds in
    each would agree only because ``UvloRequestsRestateTheHarnessScript``
    compared the committed request bytes with the runner's constants -- a
    check that fires after the two sources have already diverged. That class
    stays as the byte-side half; this one holds every use site to
    the shared module from what it grades: the standalone runner's three
    per-corner verdicts, the trip limits both generators' requests carry
    (``harness/klt_uvlo.py``'s, the shared trip builder both bind), the
    response maximum the sign-off request and the study's candidate
    response requests carry (the shared response builder's) and the
    reference study's release floor.

    The one behavioural test edits the shared limits and reads the verdicts
    and the requests back -- the committed limits read off the same use
    sites first, so the ratified figures stay held -- and is the one check
    that can tell a limit *read* off the harness from a stale copy that agrees
    with it today.

    ``test_the_response_deck_target_follows_the_shared_limit`` makes the same
    edit and reads the rendered deck's ``<500ns`` target back: the deck
    comment reads the shared limit, so a ratified change moves the record's
    target paragraph and the deck statement together.
    """

    # The generated JSON must reflect a change to both ends of each trip window
    # as well as the response maximum.
    PATCHED = {
        "FALLING_RANGE": (3.7, 4.0),
        "RISING_RANGE": (4.0, 4.3),
        "RESPONSE_MAX_S": 100e-9,
    }
    # One synthetic corner: inside all three committed windows -- the figures
    # ``UvloRecordStatesThisRunsVerdict`` renders -- so it passes as committed
    # and fails on whichever limit is edited.
    RESULT = {
        "hysteresis": {"falling_v": 3.6, "rising_v": 3.9, "hysteresis_v": 0.3},
        "response": {"response_s": 150e-9, "note": ""},
    }
    @classmethod
    def setUpClass(cls) -> None:
        cls.limits = _load_harness_uvlo_limits()
        cls.uvlo = _load_harness_klt_uvlo()
        cls.script = _load_run_uvlo_trip()

    def _verdicts(self, script) -> dict:
        """``build_record``'s per-metric verdict on the synthetic corner.

        The record needs a result at every corner of the runner's grid, so
        the same one stands at each; one corner's verdicts are read.
        """
        results = {
            (section, temp): self.RESULT
            for section in script.SECTIONS
            for temp in script.TEMPS
        }
        _, verdicts = script.build_record(
            "20260102-030405-abcdef0",
            datetime.datetime(2026, 1, 2, 3, 4, 5, tzinfo=datetime.timezone.utc),
            SimpleNamespace(variant="gf180mcuD", path="/nonexistent/gf180mcuD"),
            "ngspice-47 : fake",
            results,
        )
        return verdicts[(script.SECTIONS[0], script.TEMPS[0])]

    def _assert_written_limits(self, limits) -> None:
        """Read the graded limits from the files each generator's main writes."""
        falling_min, falling_max = limits.FALLING_RANGE
        rising_min, rising_max = limits.RISING_RANGE
        trip = {
            "falling_trip_v": {"min": falling_min, "max": falling_max},
            "rising_trip_v": {"min": rising_min, "max": rising_max},
        }
        response = {"response_s": {"max": limits.RESPONSE_MAX_S}}
        signoff = {
            "request-trip.json": trip,
            "request-response.json": response,
        }
        study = {
            "request-trip.json": trip,
            "request-bandgap-trip.json": trip,
            "request-bandgap-pdk-r-trip.json": trip,
            "request-bandgap-pdk-r-budget.json": trip,
            "request-bandgap-pdk-r-mirror.json": trip,
            "request-bandgap-pdk-r-trip-mc0.json": trip,
            "request-bandgap-pdk-r-bigpair-trip.json": trip,
            "request-bandgap-pdk-r-bigpair-trip-mc0.json": trip,
            "request-bandgap-pdk-r-bigmirror-trip.json": trip,
            "request-bandgap-pdk-r-bigmirror-trip-mc0.json": trip,
            "request-bandgap-pdk-r-bigmirror-headroom.json": trip,
            **{
                f"request-bandgap-pdk-r-bigmirror-lmos{length}-{kind}.json": trip
                for length in LMOS_CAMPAIGN_LENGTHS
                for kind in ("trip", "trip-mc0")
            },
            "request-bandgap-pdk-r-trip-slow.json": trip,
            "request-bandgap-response.json": response,
            "request-bandgap-pdk-r-response.json": response,
            "request-startup-ramp-slow.json": {"release_v": {"min": falling_min}},
            "request-startup-brownout.json": {"rerelease_v": {"min": falling_min}},
        }
        for generator, requests in (
            (_load_uvlo_trip_generator(), signoff),
            (_load_startup_generator(), study),
        ):
            with tempfile.TemporaryDirectory() as tmpdir:
                output = pathlib.Path(tmpdir)
                with mock.patch.object(generator, "HERE", output):
                    generator.main()
                for filename, expected in requests.items():
                    with self.subTest(generator=generator.__name__, request=filename):
                        rows = json.loads((output / filename).read_text())["measurements"]
                        actual = {
                            row["name"]: row.get("limits")
                            for row in rows
                            if row["name"] in expected
                        }
                        self.assertEqual(actual, expected)

    def test_shared_limits_move_the_verdicts_and_the_requests(self) -> None:
        passing = {
            "falling": "PASS",
            "rising": "PASS",
            "response": "PASS",
            "overall": "PASS",
        }
        self.assertEqual(self._verdicts(self.script), passing)

        # Move one endpoint at a time past the reading. In each maximum case
        # the committed minimum still admits the reading.
        falling_min, falling_max = self.limits.FALLING_RANGE
        rising_min, rising_max = self.limits.RISING_RANGE
        cases = (
            ("FALLING_RANGE", "falling", "min", (3.7, falling_max)),
            ("FALLING_RANGE", "falling", "max", (falling_min, 3.5)),
            ("RISING_RANGE", "rising", "min", (4.0, rising_max)),
            ("RISING_RANGE", "rising", "max", (rising_min, 3.8)),
            ("RESPONSE_MAX_S", "response", "max", self.PATCHED["RESPONSE_MAX_S"]),
        )
        for name, metric, bound, value in cases:
            with self.subTest(verdict=metric, bound=bound):
                with mock.patch.object(self.limits, name, value):
                    moved = self._verdicts(_load_run_uvlo_trip())
                self.assertEqual(
                    moved,
                    {**passing, metric: "FAIL", "overall": "FAIL"},
                    f"editing {name} to {value!r} should fail only the {metric} verdict",
                )

        with self.subTest(limits="committed"):
            self._assert_written_limits(self.limits)
        patched = SimpleNamespace(**self.PATCHED)
        for name in ("FALLING_RANGE", "RISING_RANGE"):
            for committed_bound, patched_bound in zip(
                getattr(self.limits, name), getattr(patched, name)
            ):
                self.assertNotEqual(committed_bound, patched_bound, name)
        with mock.patch.multiple(self.limits, **self.PATCHED):
            # klt_uvlo binds the trip limits and the response maximum at
            # import, as the study binds its release floor, so the shared
            # builder is re-loaded on top of the patched module before the
            # generators that import it. The cleanup reload puts the
            # committed limits back once the patch is undone.
            self.addCleanup(importlib.reload, self.uvlo)
            importlib.reload(self.uvlo)
            with self.subTest(limits="patched"):
                self._assert_written_limits(patched)

    def test_the_response_deck_target_follows_the_shared_limit(self) -> None:
        """The target ``_response_deck``'s comment states is ``RESPONSE_MAX_S``.

        The comment is rendered from the shared limit the way the record's
        target paragraph renders it, in nanoseconds. Checked by output, as
        the verdicts above are: the limit is changed on the shared module,
        the runner is re-loaded on top of it and the response deck rendered
        again -- the target comment moves, and nothing else in the deck does.
        The default deck's bytes are ``UvloStimulusWaveformsHaveOneDefinition``'s
        to pin.
        """
        committed = self.script._response_deck(_committed_uvlo_dut())
        patched = self.PATCHED["RESPONSE_MAX_S"]

        def target(limit: float) -> str:
            return (
                f"* record 0001 Decision 5's <{limit * 1e9:g}ns response-time "
                "target.\n"
            )

        old, new = target(self.limits.RESPONSE_MAX_S), target(patched)
        self.assertNotEqual(new, old)
        self.assertEqual(committed.count(old), 1, old)
        with mock.patch.object(self.limits, "RESPONSE_MAX_S", patched):
            rendered = _load_run_uvlo_trip()._response_deck(_committed_uvlo_dut())
        self.assertEqual(
            rendered,
            committed.replace(old, new),
            f"editing RESPONSE_MAX_S to {patched!r} did not move the response "
            f"deck's target comment to {new!r}, and nothing else",
        )


class SyntheticUvloRecord(unittest.TestCase):
    """The shared fixture of the classes that render the standalone UVLO record.

    ``_render`` is ``build_record`` over ``script``'s whole grid of passing
    synthetic corners (3.6 V falling / 3.9 V rising / 0.3 V hysteresis /
    150 ns), ``rising_v_by_corner`` replacing the rising voltage at the
    corners it names; ``_targets_paragraph`` reads the DR-0001 Decision 4/5
    targets back off the rendered body, the copy a reader sees, and
    requires them exactly once. The record tests read the paragraph off the
    record ``build_record`` renders, never the runner's private renderer: a
    dropped line that inserts the paragraph into ``build_record``'s results
    section must fail them. ``_sites`` renders the hysteresis deck, the
    response deck and the record over the committed DUT -- the three places
    that state a setting both decks and the record share. A fixture, not a
    test: no ``test_*`` method is defined here.
    """

    RECORD_ID = "20260102-030405-abcdef0"
    TARGETS_PREFIX = "Decision record 0001 Decision 4:"

    @classmethod
    def setUpClass(cls) -> None:
        cls.script = _load_run_uvlo_trip()

    def _render(
        self, rising_v_by_corner: dict | None = None, script=None
    ) -> tuple[str, dict]:
        """``build_record``'s ``(body, verdicts)``; ``script`` is the runner to render."""
        s = self.script if script is None else script
        results = {}
        for section in s.SECTIONS:
            for temp in s.TEMPS:
                results[(section, temp)] = {
                    "hysteresis": {
                        "falling_v": 3.6,
                        "rising_v": (rising_v_by_corner or {}).get((section, temp), 3.9),
                        "hysteresis_v": 0.3,
                    },
                    "response": {"response_s": 150e-9, "note": ""},
                }
        return s.build_record(
            self.RECORD_ID,
            datetime.datetime(2026, 1, 2, 3, 4, 5, tzinfo=datetime.timezone.utc),
            SimpleNamespace(variant="gf180mcuD", path="/nonexistent/gf180mcuD"),
            "ngspice-47 : fake",
            results,
        )

    def _targets_paragraph(self, body: str) -> str:
        """The DR-0001 Decision 4/5 target paragraph a record body carries once."""
        lines = body.split("\n")
        starts = [
            index for index, line in enumerate(lines) if line.startswith(self.TARGETS_PREFIX)
        ]
        self.assertEqual(
            len(starts),
            1,
            f"expected exactly one DR-0001 target paragraph, found {len(starts)} "
            f"lines starting {self.TARGETS_PREFIX!r}",
        )
        start = starts[0]
        end = start + 1
        while end < len(lines) and lines[end].strip(" \t"):
            end += 1
        return "\n".join(lines[start:end])

    def _sites(self, script=None) -> dict[str, str]:
        """The hysteresis deck, the response deck and the record ``script`` renders."""
        s = self.script if script is None else script
        body, _ = self._render(script=s)
        dut = _committed_uvlo_dut()
        return {
            "hysteresis deck": s._hysteresis_deck(dut),
            "response deck": s._response_deck(dut),
            "record": body,
        }


class UvloTypicalFallingTripHasOneDefinition(SyntheticUvloRecord):
    """The runner prose and KLT response trigger read one ``FALLING_TYP``.

    ``run_uvlo_trip.py``'s ``DR0001_TARGETS_PROSE`` and
    ``harness/klt_uvlo.py``'s ``RESPONSE_TRIG_V`` for the response requests'
    ``.meas`` trigger both read ``FALLING_TYP`` from
    ``harness/uvlo_limits.py``: the ratified DR-0001 Decision 4 typical
    falling trip has one definition, while the documented
    response-extraction distinction stays -- the standalone runner times
    from each corner's own measured falling trip, and KLT times from the
    fixed typical value.

    Verified by output rather than source shape: editing
    ``harness/uvlo_limits.py``'s ``FALLING_TYP`` from 3.6 V to 3.7 V moves
    the runner's target paragraph -- read off the record
    ``SyntheticUvloRecord`` renders under the edit -- and
    ``request-response.json``'s one ``.meas`` trigger clause alone, the
    committed phrase and the committed trigger each required exactly once,
    while the runner's ``extract_response`` and the other three UVLO
    requests keep their committed results. The sandbox run and its
    comparison are ``_regenerate_under_edit``'s; what the test reads back
    off the response document stays its own.

    The study's candidate response requests are the same builder's over
    their own bodies, and their report-only divider-tap delay is timed from
    the same trigger: under the same edit both rows of each move in that one
    clause, and every other study request keeps its bytes.
    """

    PATCHED = 3.7
    GENERATOR = "uvlo-trip-verification/klt/gen_requests.py"
    DIRECTORY = "uvlo-trip-verification/klt"
    RESPONSE = "request-response.json"
    STUDY_GENERATOR = "uvlo-reference-study/klt/gen_startup_requests.py"
    STUDY_DIRECTORY = "uvlo-reference-study/klt"
    STUDY_RESPONSES = (
        "request-bandgap-response.json",
        "request-bandgap-pdk-r-response.json",
    )
    # The two rows of a candidate response request timed from the trigger:
    # the graded delay and the report-only divider-tap delay.
    TRIGGERED = ("response_s", "tap_cross_s")

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.limits = _load_harness_uvlo_limits()
        cls.levels = _load_harness_uvlo_levels()

    def test_editing_shared_falling_typ_moves_runner_prose_not_extraction(self) -> None:
        typ = self.limits.FALLING_TYP
        body, _ = self._render()
        committed_prose = self._targets_paragraph(body)
        old_clause = f"falling typ {typ:g}V"
        new_clause = f"falling typ {self.PATCHED:g}V"
        self.assertEqual(committed_prose.count(old_clause), 1)

        resp_log = UvloMeasurementLevelsHaveOneDefinition._response_log()
        corner_falling_v = 3.1
        committed_resp = self.script.extract_response(resp_log, corner_falling_v)

        with mock.patch.object(self.limits, "FALLING_TYP", self.PATCHED):
            moved = _load_run_uvlo_trip()
            moved_body, _ = self._render(script=moved)
            moved_prose = self._targets_paragraph(moved_body)
            moved_resp = moved.extract_response(resp_log, corner_falling_v)

        self.assertEqual(moved_prose, committed_prose.replace(old_clause, new_clause))
        self.assertEqual(moved_resp, committed_resp)
        self.assertAlmostEqual(
            moved_resp["response_s"] * 1e9,
            UvloMeasurementLevelsHaveOneDefinition._expected_response_ns(
                corner_falling_v, self.levels.OUT_LOW_V
            ),
            places=6,
        )

    def test_editing_shared_falling_typ_moves_klt_response_trigger_only(self) -> None:
        typ = self.limits.FALLING_TYP

        def append_typ(tmp: pathlib.Path) -> None:
            shared = tmp / "harness" / "uvlo_limits.py"
            shared.write_text(shared.read_text() + f"\nFALLING_TYP = {self.PATCHED!r}\n")

        committed, regenerated = _regenerate_under_edit(
            self, self.GENERATOR, self.DIRECTORY, append_typ, (self.RESPONSE,)
        )[self.RESPONSE]

        old_trig = f"TRIG v(VDD_DRV) VAL={typ:g} FALL=1"
        new_trig = f"TRIG v(VDD_DRV) VAL={self.PATCHED:g} FALL=1"
        with self.subTest(request=self.RESPONSE):
            (comm_meas,) = committed["measurements"]
            (regen_meas,) = regenerated["measurements"]
            self.assertEqual(comm_meas["spice"].count(old_trig), 1)
            self.assertEqual(
                regen_meas["spice"], comm_meas["spice"].replace(old_trig, new_trig)
            )
            restored = {
                **regenerated,
                "measurements": [{**regen_meas, "spice": comm_meas["spice"]}],
            }
            self.assertEqual(restored, committed)

    def test_editing_shared_falling_typ_moves_the_study_response_triggers(self) -> None:
        """The study generator under the same edit: in each candidate
        response request the graded delay and the divider-tap delay move in
        their one trigger clause -- the two are subtracted in the study, so
        they must start at one instant -- every other row and field stays as
        committed, and every other study request keeps its bytes."""
        typ = self.limits.FALLING_TYP

        def append_typ(tmp: pathlib.Path) -> None:
            shared = tmp / "harness" / "uvlo_limits.py"
            shared.write_text(shared.read_text() + f"\nFALLING_TYP = {self.PATCHED!r}\n")

        documents = _regenerate_under_edit(
            self,
            self.STUDY_GENERATOR,
            self.STUDY_DIRECTORY,
            append_typ,
            self.STUDY_RESPONSES,
        )
        old_trig = f"TRIG v(VDD_DRV) VAL={typ:g} FALL=1"
        new_trig = f"TRIG v(VDD_DRV) VAL={self.PATCHED:g} FALL=1"
        for name, (committed, regenerated) in documents.items():
            with self.subTest(request=name):
                triggered = [
                    row["name"]
                    for row in committed["measurements"]
                    if old_trig in row["spice"]
                ]
                self.assertEqual(triggered, list(self.TRIGGERED))
                self.assertEqual(
                    regenerated["measurements"],
                    [
                        {**row, "spice": row["spice"].replace(old_trig, new_trig)}
                        for row in committed["measurements"]
                    ],
                )
                self.assertEqual(
                    {**regenerated, "measurements": committed["measurements"]},
                    committed,
                )


class UvloMeasurementLevelsHaveOneDefinition(unittest.TestCase):
    """The runner, the KLT generator and the study measure at the same levels.

    ``run_uvlo_trip.py``'s lockout crossing and OUT-low proxy,
    ``klt/gen_requests.py``'s ``.meas`` thresholds and graded limits, and the
    study's startup measurement rows all read ``harness/uvlo_levels.py``.
    This class holds them to it from what they extract and emit, not from
    how their source is written: a one-sided edit would move the crossing in
    one path and leave the other on the old definition -- and, through the
    generator's names, split the standalone sweep from both sets of requests.

    The behavioural checks replace the shared module's levels (1.5 V -> 1.2 V,
    0.5 V -> 0.4 V), load the shared builder and the entry points on top of
    that, and check that the standalone extractors, the trip and response
    requests and every startup measurement row that depends on the levels --
    slow-ramp assert and release, settled lockout, 5 V hold lockout, brownout
    OUT and re-release, graded dead-init, and the two graded states of the
    candidate response requests -- move while the shared builder's own
    response trigger stays where it was. The trip and response builders are
    ``harness/klt_uvlo.py``'s and bind the lockout level and the OUT-low
    proxy for every KLT trip and response request, so the KLT test re-loads
    the shared builder on top of the patched module before the generators
    that import it.
    """

    PATCHED = {"LOCKOUT_LEVEL_V": 1.2, "OUT_LOW_V": 0.4}

    @classmethod
    def setUpClass(cls) -> None:
        cls.levels = _load_harness_uvlo_levels()
        cls.uvlo = _load_harness_klt_uvlo()
        cls.script = _load_run_uvlo_trip()
        cls.gen = _load_uvlo_trip_generator()
        cls.startup = _load_startup_generator()

    @staticmethod
    def _table(header, rows) -> str:
        """One ngspice ``print`` table in the batch-mode ASCII shape
        ``script_helpers.parse_dc_tables`` reads."""
        body = "\n".join(
            f"{i}   " + "   ".join(f"{value:.9e}" for value in row)
            for i, row in enumerate(rows)
        )
        return "Index   " + "   ".join(header) + "\n" + "-" * 72 + "\n" + body + "\n"

    @classmethod
    def _hysteresis_log(cls) -> str:
        """The two print blocks of ``_hysteresis_deck`` over a synthetic corner.

        VDD_DRV is the 0 -> 6 -> 0 V triangle over 40 us; ``lockout`` is a 5 V
        node ramping down through every level in (0, 5) V across 8..12 us (the
        release) and back up across 31..35 us (the trip), so each crossing is
        a linear interpolation with the closed form ``_expected_trips`` states.
        """
        us = 1e-6
        times = [i * us for i in range(41)]
        vdd = [0.3 * (t / us if t <= 20 * us else 40 - t / us) for t in times]
        lockout = []
        for t in times:
            if t <= 8 * us:
                lockout.append(5.0)
            elif t < 12 * us:
                lockout.append(1.25 * (12 - t / us))
            elif t <= 31 * us:
                lockout.append(0.0)
            elif t < 35 * us:
                lockout.append(1.25 * (t / us - 31))
            else:
                lockout.append(5.0)
        return (
            cls._table(
                ("time", "v(vdd_drv)", "v(ndiv)", "v(nref)"),
                [(t, v, v / 2, 1.2) for t, v in zip(times, vdd)],
            )
            + "\n"
            + cls._table(
                ("time", "v(lockout)", "v(uvlo_ok)", "v(out)"),
                [(t, lk, 5.0 - lk, lk) for t, lk in zip(times, lockout)],
            )
        )

    @classmethod
    def _response_log(cls) -> str:
        """The print block of ``_response_deck`` over the same corner.

        VDD_DRV steps 6 -> 1.8 V across the 500..501 ns edge; OUT is a 5 V node
        falling linearly to 0 V across 600..700 ns.
        """
        ns = 1e-9
        times = [i * ns for i in range(2001)]
        rows = [
            (t, 6.0 if t <= 500 * ns else 1.8, 0.0, 5.0 * max(0.0, (700 - t / ns) / 100))
            for t in times
        ]
        return cls._table(("time", "v(vdd_drv)", "v(lockout)", "v(out)"), rows)

    @staticmethod
    def _expected_trips(lockout_level: float) -> tuple[float, float]:
        """``extract_hysteresis`` over ``_hysteresis_log`` at ``lockout_level``:
        VDD_DRV moves 0.3 V per us, ``lockout`` 1.25 V per us, so the release
        crossing sits 0.8 us per volt before 12 us and the trip crossing 0.8 us
        per volt after 31 us."""
        return (0.3 * (12.0 - 0.8 * lockout_level), 0.3 * (9.0 - 0.8 * lockout_level))

    @staticmethod
    def _expected_response_ns(falling_v: float, out_low: float) -> float:
        """``extract_response`` over ``_response_log``, in ns: VDD_DRV falls
        through ``falling_v`` (6 - falling_v) / 4.2 ns into its edge; OUT falls
        through ``out_low`` 20 ns per volt before 700 ns."""
        return (700.0 - 20.0 * out_low) - (500.0 + (6.0 - falling_v) / 4.2)

    def test_shared_levels_move_the_standalone_extraction(self) -> None:
        """``extract_hysteresis`` and ``extract_response`` read the shared levels.

        The synthetic corner is extracted by two copies of the runner: the one
        bound to the committed levels, and one loaded with the shared module
        saying 1.2 V / 0.4 V. Each lands on the closed form of its own levels,
        so it is the levels, not the waveforms, that moved the numbers. The
        response deck is triggered from the corner's own measured falling trip,
        exactly as ``_run_point`` does, so the lockout level reaches it too.
        """
        log, resp_log = self._hysteresis_log(), self._response_log()
        committed = self.script.extract_hysteresis(log)
        committed_resp = self.script.extract_response(resp_log, committed["falling_v"])
        with mock.patch.multiple(self.levels, **self.PATCHED):
            replaced = _load_run_uvlo_trip()
            moved = replaced.extract_hysteresis(log)
            moved_resp = replaced.extract_response(resp_log, moved["falling_v"])

        for extracted, level in (
            (committed, self.levels.LOCKOUT_LEVEL_V),
            (moved, self.PATCHED["LOCKOUT_LEVEL_V"]),
        ):
            rising_v, falling_v = self._expected_trips(level)
            self.assertAlmostEqual(extracted["rising_v"], rising_v, places=9)
            self.assertAlmostEqual(extracted["falling_v"], falling_v, places=9)
        self.assertNotEqual(committed["rising_v"], moved["rising_v"])
        self.assertNotEqual(committed["falling_v"], moved["falling_v"])

        for response, trip_v, out_low in (
            (committed_resp, committed["falling_v"], self.levels.OUT_LOW_V),
            (moved_resp, moved["falling_v"], self.PATCHED["OUT_LOW_V"]),
        ):
            self.assertAlmostEqual(
                response["response_s"] * 1e9,
                self._expected_response_ns(trip_v, out_low),
                places=6,
            )
        self.assertNotEqual(committed_resp["response_s"], moved_resp["response_s"])

    def test_shared_levels_move_the_klt_requests(self) -> None:
        """The trip, response and startup requests all read the shared levels.

        The shared builder, the generator and the reference-study generator are
        loaded with the shared module saying 1.2 V / 0.4 V and asked for their
        measurements. Every ``.meas`` threshold and graded limit that names a
        level moves -- trip, response, below-window holds, slow-ramp assert
        and release, settled lockout, 5 V hold lockout, brownout OUT and
        re-release, graded dead-init, and the candidate response requests'
        released and locked-out states -- while the response trigger
        (``harness/klt_uvlo.py``'s own ``RESPONSE_TRIG_V``, deliberately not
        a shared level) and the non-level limits stay put.
        """
        def by_name(rows):
            return {m["name"]: m for m in rows}

        def snapshot(gen, startup):
            return {
                "trip": by_name(gen.trip()["measurements"]),
                "response": by_name(gen.response()["measurements"]),
                "hold_below": by_name(startup.hold_below("0", "1n")),
                "ramp_slow": by_name(startup.ramp_slow("0", "1n")),
                "hold_5v": by_name(startup.hold_5v("0", "1n")),
                "brownout": by_name(startup.brownout("1n")),
                "deadinit": by_name(startup.deadinit(True, "1n")),
                "response_state": by_name(startup.response_state()),
            }

        committed = snapshot(self.gen, self.startup)
        with mock.patch.multiple(self.levels, **self.PATCHED):
            # klt_uvlo binds the lockout level at import like every other
            # entry point, so the shared builder is re-loaded on top of the
            # patched module before the generators that import it. The cleanup
            # reload puts the committed levels back once the patch is undone.
            self.addCleanup(importlib.reload, self.uvlo)
            importlib.reload(self.uvlo)
            moved = snapshot(_load_uvlo_trip_generator(), _load_startup_generator())

        lockout, out_low = self.PATCHED["LOCKOUT_LEVEL_V"], self.PATCHED["OUT_LOW_V"]
        old_lockout_clause = f"v(lockout)={self.levels.LOCKOUT_LEVEL_V:g}"
        new_lockout_clause = f"v(lockout)={lockout:g}"

        for group, names in (
            ("trip", ("falling_trip_v", "rising_trip_v")),
            ("ramp_slow", ("release_v", "assert_v")),
            ("brownout", ("rerelease_v",)),
        ):
            for name in names:
                with self.subTest(group=group, row=name):
                    self.assertIn(new_lockout_clause, moved[group][name]["spice"])
                    self.assertEqual(
                        moved[group][name]["spice"],
                        committed[group][name]["spice"].replace(
                            old_lockout_clause, new_lockout_clause
                        ),
                    )
                    self.assertNotEqual(
                        moved[group][name]["spice"],
                        committed[group][name]["spice"],
                    )

        response = moved["response"]["response_s"]["spice"]
        committed_response = committed["response"]["response_s"]["spice"]
        self.assertIn(f"TARG v(OUT) VAL={out_low:g} FALL=1", response)
        self.assertNotEqual(response, committed_response)
        self.assertEqual(
            response.partition(" TARG")[0],
            committed_response.partition(" TARG")[0],
            "the response trigger moved with the levels; it is the shared "
            "builder's own (the fixed typical trip), not a shared level",
        )

        for group, row, expected in (
            ("hold_below", "lockout_min", {"min": lockout}),
            ("hold_below", "out_max", {"max": out_low}),
            ("ramp_slow", "lockout_settled", {"max": lockout}),
            ("hold_5v", "lockout_max", {"max": lockout}),
            ("brownout", "hold_out_max", {"max": out_low}),
            ("deadinit", "lockout_min", {"min": lockout}),
            ("deadinit", "out_max", {"max": out_low}),
            ("response_state", "start_lockout_max", {"max": lockout}),
            ("response_state", "end_out_max", {"max": out_low}),
        ):
            with self.subTest(group=group, row=row):
                self.assertEqual(moved[group][row]["limits"], expected)
                self.assertNotEqual(
                    moved[group][row]["limits"],
                    committed[group][row]["limits"],
                )

        for group, row in (
            ("ramp_slow", "release_v"),
            ("brownout", "rerelease_v"),
            ("hold_below", "nvref_settled"),
            ("ramp_slow", "nvref_settled"),
            ("hold_5v", "nvref_settled"),
            ("brownout", "nvref_settled"),
            ("deadinit", "nvref_settled"),
        ):
            with self.subTest(unchanged_limits=(group, row)):
                self.assertEqual(
                    moved[group][row]["limits"],
                    committed[group][row]["limits"],
                )


class UvloSweepAxesHaveOneDefinition(unittest.TestCase):
    """The runner and the KLT generators sweep the harness's own two axes.

    A re-typed axis agrees with ``harness/corners.py`` only until one copy
    is edited, and an edit to one would silently change which corners the
    standalone or the sign-off path exercised. Both entry points read
    the axes off the harness: the process axis as the MOS section of each
    corner in the ordered ``mos`` set, the temperature axis as
    ``DEFAULT_TEMPERATURES_C``; the KLT side's one ``TEMPS`` is
    ``harness/klt_uvlo.py``'s, the UVLO envelope both generators build on.
    This class pins the structure -- both entry points' axes equal the
    harness's, the runner hands exactly those to its campaign, and a harness
    axis edit reaches that campaign and every request both generators write
    -- while the committed-byte comparison still pins the rendered requests.
    """

    # What every committed record and request was measured over: the order is
    # the one the records' corner ids (`typical_-40c_nosupply`, ...) carry.
    SECTIONS = ["typical", "ff", "ss", "fs", "sf"]
    TEMPS = [-40.0, 27.0, 125.0]

    # The edited sandbox fixture's axes, typed out on purpose: the expected
    # axes must not be read off the very sandbox under test. The ordered
    # `mos` set reversed -- as the requests name their corners, and as the
    # runner's first section of each bundle -- and default temperatures that
    # leave 27 C out, so that the study control's single 27 C point is
    # demonstrably its own. `tt`'s first MOS section is replaced by a name no
    # bundle carries: `tt` is last in the reversed order, so a runner that
    # takes the order off the harness but its sections out of a private table
    # hands over the committed `typical` there and fails.
    EDITED_MOS = ["sf", "fs", "ss", "ff", "tt"]
    EDITED_TT_SECTION = "typical-edited"
    EDITED_SECTIONS = ["sf", "fs", "ss", "ff", EDITED_TT_SECTION]
    EDITED_TEMPS = [-40.0, 0.0, 150.0]
    # The two UVLO generators, relative to sim/, whose every written request
    # is read back under the edited fixture.
    GENERATORS = (
        "uvlo-trip-verification/klt/gen_requests.py",
        "uvlo-reference-study/klt/gen_startup_requests.py",
    )
    # The study's negative control: the one request that names its point
    # (`process=["tt"], temps=[27.0]`) and must keep it -- and its twin on the
    # 1k-flavour candidate's grid (issue #1234), the same single point.
    CONTROL = "uvlo-reference-study/klt/request-startup-deadinit-2v0-nokick.json"
    CONTROLS = (
        CONTROL,
        *(
            "uvlo-reference-study/klt/" + twin
            for twin in _twins(pathlib.Path(CONTROL).name)
        ),
    )

    @classmethod
    def setUpClass(cls) -> None:
        cls.corners = _load_harness_corners()
        cls.uvlo = _load_harness_klt_uvlo()
        cls.script = _load_run_uvlo_trip()
        cls.gen = _load_uvlo_trip_generator()

    def _campaign_axes(self, sim: pathlib.Path) -> dict:
        """The two grid axes the runner at ``sim`` hands its campaign.

        Loaded in a subprocess beside ``sim``'s own harness, never in this
        process: ``harness.*`` here is the ``sys.modules``-cached object of
        the real ``sim/`` (``_load_harness``), so a runner loaded from a
        sandbox in-process would still bind the real ``harness.corners`` and
        read the committed axes -- the sandbox edit would never reach it.
        The driver puts the sandbox first on ``sys.path``, replaces
        ``campaign.run_device_main`` and calls the runner's ``main()``. It
        also points the runner's ``DUT`` at a scratch netlist inside the
        sandbox: ``main()`` reads the DUT once before it hands the axes over,
        and the sandbox is ``sim/`` itself, so the path the runner resolves
        from its own place lies outside it.
        """
        driver = """
import importlib.util
import json
import pathlib
import sys
from unittest import mock

sim = pathlib.Path(sys.argv[1]).resolve()
sys.path.insert(0, str(sim))
from harness import campaign

spec = importlib.util.spec_from_file_location(
    "run_uvlo_trip_in_sandbox", sim / "uvlo-trip-verification" / "run_uvlo_trip.py"
)
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)

dut = sim / "scratch-uvlo.spice"
dut.write_text("* scratch DUT for the axis check")
runner.DUT = dut

captured = {}


def fake(**kwargs):
    captured.update(kwargs)
    return 0


with mock.patch.object(campaign, "run_device_main", fake):
    code = runner.main()
print(json.dumps(
    {
        "code": code,
        "process_corners": captured["process_corners"],
        "temperatures_c": captured["temperatures_c"],
    }
))
"""
        proc = subprocess.run(
            [sys.executable, "-c", driver, str(sim)],
            capture_output=True,
            text=True,
            # same isolation stance as _run_in_sandbox
            cwd=sim,
        )
        self.assertEqual(
            proc.returncode,
            0,
            "run_uvlo_trip.py failed to load in its sandbox:\n"
            f"{proc.stdout}\n{proc.stderr}",
        )
        return json.loads(proc.stdout)

    def test_process_axis_is_the_mos_section_of_each_mos_corner(self) -> None:
        """``sections[0]`` -- the MOS-first order the harness documents -- of
        every corner in the ordered ``mos`` set: the standalone deck varies
        the devices, not the passives the full bundles also carry."""
        mos = self.corners.CORNER_SETS["mos"]
        self.assertEqual(
            self.script.SECTIONS,
            [self.corners.CORNERS[name].sections[0] for name in mos],
        )
        self.assertEqual(self.script.SECTIONS, self.SECTIONS)
        # ... and the sign-off requests name the same five corners, so the
        # standalone record and the graded request cover one grid.
        process = self.gen.trip()["corners"]["process"]
        self.assertEqual([entry["name"] for entry in process], list(mos))
        self.assertEqual(
            [entry["sections"][0] for entry in process], self.script.SECTIONS
        )

    def test_temperature_axis_is_the_harness_default_in_both_entry_points(self) -> None:
        self.assertEqual(self.corners.DEFAULT_TEMPERATURES_C, tuple(self.TEMPS))
        for temps in (self.script.TEMPS, self.uvlo.TEMPS):
            self.assertEqual(temps, self.TEMPS)
            self.assertEqual(tuple(temps), self.corners.DEFAULT_TEMPERATURES_C)
        # ... and every sign-off request carries the KLT side's one axis,
        # supply-swept or not.
        for request in (
            self.gen.trip(),
            self.gen.response(),
            self.gen.rail([6.0], {"min": 6.0, "max": 6.0}),
        ):
            self.assertEqual(request["corners"]["temperature_c"], self.uvlo.TEMPS)

    def test_runner_hands_the_harness_axes_to_its_campaign(self) -> None:
        """What reaches ``campaign.run_device_main`` is the ordered pair of
        axes, unchanged by the read."""
        captured: dict = {}

        def fake(**kwargs) -> int:
            captured.update(kwargs)
            return 0

        with mock.patch.object(self.script.harness_campaign, "run_device_main", fake):
            self.assertEqual(self.script.main(), 0)
        self.assertEqual(captured["process_corners"], self.SECTIONS)
        self.assertEqual(captured["temperatures_c"], self.TEMPS)

    def test_a_harness_axis_edit_reaches_the_runner_and_every_request(self) -> None:
        """The one check that tells an axis read off the harness from a
        re-typed copy: change the harness, and every consumer moves.

        At run time ``["typical", "ff", "ss", "fs", "sf"]`` and
        ``[-40.0, 27.0, 125.0]`` compare equal to the derived lists, so the
        checks above cannot tell a derived axis from a re-typed one that
        happens to agree today. The sandbox harness gets both axes edited, its
        default temperatures replaced and its ordered ``mos`` set reversed,
        and its ``tt`` bundle's first MOS section replaced; the three
        consumers run out of that tree: the standalone runner with its
        campaign replaced, and both UVLO generators, whose every written
        request is read back. The runner's process axis is the first section
        of each reversed bundle, so a runner handing over the whole bundle,
        another of its sections or the corner's *name* (``tt``, not
        ``typical``) fails here -- and so does one that takes the order off
        the harness but the sections out of a private table of the committed
        values: ``tt`` comes last in the reversed order, and its section is
        the edited one only if read off the bundle. The study's negative
        control names its ``tt`` / 27 C point explicitly, 27 C being outside
        the edited axis, and keeps it; its ``tt`` entry carries the edited
        section like every other request's.
        """
        tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(tmpdir.cleanup)
        tmp = pathlib.Path(tmpdir.name)
        _mirror_generators(tmp, self.GENERATORS)
        # The runner is no generator, so the mirror does not carry it.
        runner = "uvlo-trip-verification/run_uvlo_trip.py"
        shutil.copy2(SIM / runner, tmp / runner)

        corners = tmp / "harness" / "corners.py"
        corners.write_text(
            corners.read_text()
            + f"\nDEFAULT_TEMPERATURES_C = {tuple(self.EDITED_TEMPS)!r}\n"
            f"\nCORNER_SETS['mos'] = {tuple(self.EDITED_MOS)!r}\n"
            "\nimport dataclasses\n"
            "CORNERS['tt'] = dataclasses.replace(\n"
            "    CORNERS['tt'],\n"
            f"    sections=({self.EDITED_TT_SECTION!r},) + CORNERS['tt'].sections[1:],\n"
            ")\n"
        )

        with self.subTest(consumer="run_uvlo_trip.py"):
            axes = self._campaign_axes(tmp)
            self.assertEqual(axes["code"], 0)
            self.assertEqual(axes["process_corners"], self.EDITED_SECTIONS)
            self.assertEqual(axes["temperatures_c"], self.EDITED_TEMPS)

        tracked = _tracked_requests()
        for script in self.GENERATORS:
            directory = pathlib.Path(script).parent.as_posix()
            with self.subTest(generator=script):
                proc = _run_generator(tmp, script)
                self.assertEqual(
                    proc.returncode,
                    0,
                    f"{script} failed to run:\n{proc.stdout}\n{proc.stderr}",
                )
                written = _written_requests(tmp, directory)
                self.assertEqual(written, tracked[directory])
                for rel in written:
                    with self.subTest(request=rel):
                        if rel in self.CONTROLS:
                            names, temps = ["tt"], [27.0]
                        elif rel == "uvlo-reference-study/klt/request-bandgap-pdk-r-mirror.json":
                            names, temps = ["ss"], [-40.0]
                        else:
                            names, temps = self.EDITED_MOS, self.EDITED_TEMPS
                        grid = json.loads((tmp / rel).read_text())["corners"]
                        self.assertEqual(
                            [entry["name"] for entry in grid["process"]], names
                        )
                        self.assertEqual(grid["temperature_c"], temps)
                        self.assertEqual(
                            [
                                entry["sections"][0]
                                for entry in grid["process"]
                                if entry["name"] == "tt"
                            ],
                            [self.EDITED_TT_SECTION] if "tt" in names else [],
                        )


class UvloGeneratorsShareTheTripRequest(unittest.TestCase):
    """The two UVLO generators build on one trip builder, one response
    builder and one grid.

    The builders live in ``harness/klt_uvlo.py`` and each generator imports
    it directly: a study generator that reached the sign-off trip request by
    loading its sibling testbench's ``klt/gen_requests.py`` by file path, and
    re-implemented the grid to add its own overrides to it, broke study
    regeneration whenever the sign-off script moved or changed what it
    imported at import time.

    The committed-byte comparison runs each generator from a sandbox holding
    the harness and its own script alone, which is what refuses a by-path
    load. This class pins what those bytes cannot show -- that every request
    a generator writes comes from the shared builders, that the study's
    trip requests are the sign-off trip request over each earlier
    candidate's body, and that its response requests are the sign-off
    response request over each ``Vbe``/``dVbe`` candidate's body with the
    study's rows appended -- and reads the optional supply axis off the
    committed sign-off requests. The study's own optional axes -- its process /
    temperature overrides and its initial conditions -- are read off the
    committed startup requests by
    ``StartupDeadInitPairSharesOneRequestDefinition``, not off a ``base()``
    call built here to agree with one of them.

    The two seeded mismatch campaigns (issues #555 and #1183) are read the
    same two ways: off the committed documents, each held to the study's
    trip request over the same body under the campaign's typed fields; and
    in a sandbox, where an edit to the shared trip builder's measurement
    must reach both campaigns as it reaches the trip requests, leaving the
    campaign's own fields and the difference between the two campaigns --
    the DUT -- as committed.

    The shared-builder check wraps ``base``, ``trip`` and ``response`` in
    each sandbox's copy of ``harness/klt_uvlo.py`` and reads the markers off
    every request
    the two CLIs write -- the campaigns among them -- which holds each
    request to the shared builders
    without constraining import style: an identity check on the bound
    objects fails a generator that delegates through a forwarding function
    and passes one that writes the trip requests beside an unused ``trip``
    import. Every comparison reads the committed documents rather than an
    in-process rendering -- a second two-space formatter beside
    ``harness/klt_request.py``'s writer, which the isolated CLI test already
    holds to every committed request byte for byte -- so a generator and an
    expectation built from the same wrapper cannot agree with each other.
    The class loads no builder or generator.
    """

    # Each UVLO generator runs in a sandbox where ``harness/klt_uvlo.py``
    # stamps markers into the generated requests. The sign-off and study trip
    # requests carry the ``trip`` marker alongside ``base``, including the
    # slow-ramp grid, the mismatch diagnostics, the two mismatch campaigns
    # and the 1k-flavour candidate's trip requests (issue #1234). The sign-off
    # and study response requests carry the ``response`` marker. The study's
    # ``over_1k_candidate()`` helper generates the startup twins over the 1k
    # decks.
    GENERATORS = (
        "uvlo-trip-verification/klt/gen_requests.py",
        "uvlo-reference-study/klt/gen_startup_requests.py",
    )
    TRIP_REQUESTS = frozenset(
        {
            "uvlo-trip-verification/klt/request-trip.json",
            "uvlo-reference-study/klt/request-trip.json",
            "uvlo-reference-study/klt/request-bandgap-trip.json",
            "uvlo-reference-study/klt/request-bandgap-pdk-r-trip.json",
            "uvlo-reference-study/klt/request-bandgap-pdk-r-budget.json",
            "uvlo-reference-study/klt/request-bandgap-pdk-r-mirror.json",
            "uvlo-reference-study/klt/request-bandgap-pdk-r-trip-mc0.json",
            "uvlo-reference-study/klt/request-bandgap-pdk-r-bigpair-trip.json",
            "uvlo-reference-study/klt/request-bandgap-pdk-r-bigpair-trip-mc0.json",
            "uvlo-reference-study/klt/request-bandgap-pdk-r-trip-slow.json",
            "uvlo-reference-study/klt/campaign-bandgap-pdk-r.json",
            "uvlo-reference-study/klt/campaign-bandgap-pdk-r-bigpair.json",
            "uvlo-reference-study/klt/campaign-bandgap-pdk-r-bigmirror.json",
            "uvlo-reference-study/klt/request-bandgap-pdk-r-1k-trip.json",
            "uvlo-reference-study/klt/request-bandgap-pdk-r-1k-trip-slow.json",
            "uvlo-reference-study/klt/request-bandgap-pdk-r-bigmirror-trip.json",
            "uvlo-reference-study/klt/request-bandgap-pdk-r-bigmirror-trip-mc0.json",
            "uvlo-reference-study/klt/request-bandgap-pdk-r-bigmirror-headroom.json",
            # The intermediate mirror lengths' campaigns, trip requests and
            # determinism controls (issue #1317).
            *(
                f"uvlo-reference-study/klt/{name}"
                for length in LMOS_CAMPAIGN_LENGTHS
                for name in (
                    f"campaign-bandgap-pdk-r-bigmirror-lmos{length}.json",
                    f"request-bandgap-pdk-r-bigmirror-lmos{length}-trip.json",
                    f"request-bandgap-pdk-r-bigmirror-lmos{length}-trip-mc0.json",
                )
            ),
        }
    )
    STUDY_RESPONSES = (
        ("request-bandgap-response.json", "body-bandgap-response.spice"),
        ("request-bandgap-pdk-r-response.json", "body-bandgap-pdk-r-response.spice"),
    )
    RESPONSE_REQUESTS = frozenset(
        {"uvlo-trip-verification/klt/request-response.json"}
        | {f"uvlo-reference-study/klt/{name}" for name, _ in STUDY_RESPONSES}
    )
    # The two mismatch campaigns, each beside the study's trip request over
    # the same body, and the campaign's own fields: the scheduling its
    # reproduce commands name, the Monte Carlo draws and negative control
    # the README records, and the yield analysis's confidence and sample
    # criteria. Typed here rather than read off the generator's builder, so
    # an edit to the campaign fields and a regeneration cannot agree with
    # each other.
    CAMPAIGNS = (
        ("campaign-bandgap-pdk-r.json", "request-bandgap-pdk-r-trip.json"),
        (
            "campaign-bandgap-pdk-r-bigpair.json",
            "request-bandgap-pdk-r-bigpair-trip.json",
        ),
        (
            "campaign-bandgap-pdk-r-bigmirror.json",
            "request-bandgap-pdk-r-bigmirror-trip.json",
        ),
        *(
            (
                f"campaign-bandgap-pdk-r-bigmirror-lmos{length}.json",
                f"request-bandgap-pdk-r-bigmirror-lmos{length}-trip.json",
            )
            for length in LMOS_CAMPAIGN_LENGTHS
        ),
    )
    CAMPAIGN_FIELDS = {
        "remote": {"hosts": _json_number(4)},
        "backend": "batch",
        "monte_carlo": {
            "n": _json_number(1000),
            "seed": _json_number(20261120),
            "vary": "mismatch",
            "seed_scope": "point",
            "mismatch_scale": _json_number(1),
            "k_sigma": _json_number(3),
            "window_scope": "per_corner",
        },
        "negative_control": {
            "description": (
                "2.5x per-instance mismatch sigma (mismatch_scale 2.5), "
                "independently seeded"
            ),
            "monte_carlo": {
                "mismatch_scale": _json_number("2.5"),
                "seed": _json_number(20261121),
            },
        },
        "confidence": _json_number("0.95"),
        "target_ci_halfwidth": _json_number("0.01"),
        "min_samples": _json_number(2),
    }
    BASE_MARKER = "_test_shared_base"
    TRIP_MARKER = "_test_shared_trip"
    RESPONSE_MARKER = "_test_shared_response"

    @classmethod
    def _mark_builders(
        cls,
        base_marker: str,
        trip_marker: str,
        response_marker: str,
        tmp: pathlib.Path,
    ) -> None:
        """Wrap ``base``, ``trip`` and ``response`` in the sandbox's
        ``harness/klt_uvlo.py``.

        The ``edit`` ``_run_in_sandbox`` applies before the generator runs.
        Each wrapper returns the shared builder's request with its marker
        stamped into ``options``. The original ``trip()`` and ``response()``
        look ``base`` up in their module when they run, so each reaches the
        wrapped one and a trip or response request carries both markers.
        """
        module = tmp / "harness" / "klt_uvlo.py"
        module.write_text(
            module.read_text()
            + "\n_unmarked_base, _unmarked_trip = base, trip\n"
            "_unmarked_response = response\n"
            "\n"
            "\n"
            "def base(*args, **kwargs):\n"
            "    request = _unmarked_base(*args, **kwargs)\n"
            f"    request['options'][{cls.BASE_MARKER!r}] = {base_marker!r}\n"
            "    return request\n"
            "\n"
            "\n"
            "def trip(*args, **kwargs):\n"
            "    request = _unmarked_trip(*args, **kwargs)\n"
            f"    request['options'][{cls.TRIP_MARKER!r}] = {trip_marker!r}\n"
            "    return request\n"
            "\n"
            "\n"
            "def response(*args, **kwargs):\n"
            "    request = _unmarked_response(*args, **kwargs)\n"
            f"    request['options'][{cls.RESPONSE_MARKER!r}] = {response_marker!r}\n"
            "    return request\n"
        )

    def test_every_written_request_comes_from_the_shared_builders(self) -> None:
        """The one check that tells a request the shared builders built from
        one that only reproduces their bytes: mark the builders, and read
        the marks off what each CLI writes.

        The byte comparison holds the committed requests still,
        and the parity comparisons below hold the study's trip and response
        requests to the committed sign-off ones -- neither can see whether a
        CLI reached its request through the shared builders or through a
        builder of its own that agrees with them today. Each generator runs
        in its sandbox with the sandbox copy of ``harness/klt_uvlo.py``
        wrapping ``base``, ``trip`` and ``response``, each wrapper stamping a
        marker drawn for this run into the ``options`` of the request it
        returns: a generator that keeps the
        import but builds a request elsewhere leaves the marker off, and one
        that reaches the builder through a forwarding function carries it.
        Every written request must carry ``base``'s marker -- ``trip()`` and
        ``response()`` are built on ``base()``, so the trip and response
        requests carry two each -- and no other request may carry
        ``trip``'s or ``response``'s.
        """
        base_marker, trip_marker, response_marker = (
            uuid.uuid4().hex for _ in range(3)
        )
        tracked = _tracked_requests()
        campaigns = _tracked_campaigns()
        owned = {
            rel
            for script in self.GENERATORS
            for rel in (
                *tracked[pathlib.Path(script).parent.as_posix()],
                *campaigns.get(pathlib.Path(script).parent.as_posix(), ()),
            )
        }
        self.assertLessEqual(
            self.TRIP_REQUESTS, owned, "a trip request named above is no generator's"
        )
        self.assertLessEqual(
            self.RESPONSE_REQUESTS,
            owned,
            "a response request named above is no generator's",
        )
        for script in self.GENERATORS:
            directory = pathlib.Path(script).parent.as_posix()
            with self.subTest(generator=script):
                tmp = _run_in_sandbox(
                    self,
                    script,
                    partial(
                        self._mark_builders, base_marker, trip_marker, response_marker
                    ),
                )
                written = _written_requests(tmp, directory)
                self.assertEqual(written, tracked[directory])
                for rel in (*written, *campaigns.get(directory, ())):
                    options = json.loads((tmp / rel).read_text())["options"]
                    with self.subTest(request=rel):
                        self.assertEqual(
                            options.get(self.BASE_MARKER),
                            base_marker,
                            f"{rel} was not built by harness/klt_uvlo.py's base()",
                        )
                        self.assertEqual(
                            options.get(self.TRIP_MARKER),
                            trip_marker if rel in self.TRIP_REQUESTS else None,
                            f"{rel} must be built by harness/klt_uvlo.py's "
                            + ("trip()" if rel in self.TRIP_REQUESTS else "base() alone"),
                        )
                        self.assertEqual(
                            options.get(self.RESPONSE_MARKER),
                            response_marker if rel in self.RESPONSE_REQUESTS else None,
                            f"{rel} must "
                            + ("" if rel in self.RESPONSE_REQUESTS else "not ")
                            + "be built by harness/klt_uvlo.py's response()",
                        )

    def test_every_committed_trip_request_is_the_signoff_request_over_its_body(
        self,
    ) -> None:
        """The ``request-*trip*.json`` beside the startup grid share the
        sign-off trip request. The study's ``request-trip.json`` matches it
        byte for byte. The bandgap, PDK-resistor and enlarged-pair requests
        change the ``netlist``. The slow-ramp grid also starts its falling
        search at the 200 us peak and ends its window at 400 us. Each mc0
        control uses its candidate's request with the 600 s capacity wait, the
        README's reproduce command's ``--wait-for-capacity 600``, with the
        Monte Carlo settings recorded for it -- the README's "Controls" and
        the committed envelope's ``environment.monte_carlo`` -- typed here
        rather than read off the generator's wrapper, so an edit to the
        control and a regeneration cannot agree with each other. The
        enlarged-pair control carries the PDK-resistor control's settings, so
        the two candidates are held to one determinism check. The parsed
        comparisons distinguish JSON booleans from numbers at every depth and
        accept equivalent numeric spellings such as 0 and 0.0.
        """
        signoff_bytes = (UVLO_KLT / "request-trip.json").read_bytes()
        self.assertEqual(
            (STARTUP_KLT / "request-trip.json").read_bytes(), signoff_bytes
        )

        signoff = _parse_request(signoff_bytes)
        for name, netlist in (
            ("request-bandgap-trip.json", "body-bandgap-trip.spice"),
            ("request-bandgap-pdk-r-trip.json", "body-bandgap-pdk-r-trip.spice"),
            (
                "request-bandgap-pdk-r-bigpair-trip.json",
                "body-bandgap-pdk-r-bigpair-trip.spice",
            ),
            (
                "request-bandgap-pdk-r-bigmirror-trip.json",
                "body-bandgap-pdk-r-bigmirror-trip.spice",
            ),
            # The intermediate mirror lengths (issue #1317): each length's
            # trip request over its own body, the committed trip request's.
            *(
                (
                    f"request-bandgap-pdk-r-bigmirror-lmos{length}-trip.json",
                    f"body-bandgap-pdk-r-bigmirror-lmos{length}-trip.spice",
                )
                for length in LMOS_CAMPAIGN_LENGTHS
            ),
            (
                "request-bandgap-pdk-r-1k-trip.json",
                "body-bandgap-pdk-r-1k-trip.spice",
            ),
        ):
            with self.subTest(request=name):
                self.assertEqual(
                    _parse_request((STARTUP_KLT / name).read_text()),
                    {**signoff, "netlist": netlist},
                )
        for name, netlist in (
            ("request-bandgap-pdk-r-trip-mc0.json", "body-bandgap-pdk-r-trip.spice"),
            (
                "request-bandgap-pdk-r-bigpair-trip-mc0.json",
                "body-bandgap-pdk-r-bigpair-trip.spice",
            ),
            (
                "request-bandgap-pdk-r-bigmirror-trip-mc0.json",
                "body-bandgap-pdk-r-bigmirror-trip.spice",
            ),
            *(
                (
                    f"request-bandgap-pdk-r-bigmirror-lmos{length}-trip-mc0.json",
                    f"body-bandgap-pdk-r-bigmirror-lmos{length}-trip.spice",
                )
                for length in LMOS_CAMPAIGN_LENGTHS
            ),
        ):
            with self.subTest(request=name):
                self.assertEqual(
                    _parse_request((STARTUP_KLT / name).read_text()),
                    {
                        **signoff,
                        "netlist": netlist,
                        "batch": {
                            **signoff["batch"],
                            "capacity_wait_s": _json_number(600),
                        },
                        "monte_carlo": {
                            "n": _json_number(4),
                            "seed": _json_number(20261122),
                            "vary": "mismatch",
                            "seed_scope": "point",
                            "mismatch_scale": _json_number(0),
                        },
                    },
                )
        slow = STARTUP_KLT / "request-bandgap-pdk-r-trip-slow.json"
        with self.subTest(request=slow.name):
            # The issue's own move: the slow deck's triangle peaks at 200 us
            # and returns to zero at 400 us, so the falling search starts
            # there and the window runs to there -- the committed 10 ns step
            # and every row, limit and corner of the 20 us grid kept.
            falling = signoff["measurements"][0]
            self.assertIn(" TD=20u", falling["spice"])
            self.assertEqual(
                _parse_request(slow.read_text()),
                {
                    **signoff,
                    "netlist": "body-bandgap-pdk-r-trip-slow.spice",
                    "analysis": {"kind": "tran", "args": "10n 400u"},
                    "measurements": [
                        {
                            **falling,
                            "spice": falling["spice"].replace(" TD=20u", " TD=200u"),
                        },
                        *signoff["measurements"][1:],
                    ],
                },
            )
        # The 1k-flavour candidate's slow grid (issue #1234) is that document
        # over its own deck, and nothing else.
        slow_1k = STARTUP_KLT / "request-bandgap-pdk-r-1k-trip-slow.json"
        with self.subTest(request=slow_1k.name):
            self.assertEqual(
                _parse_request(slow_1k.read_text()),
                {
                    **_parse_request(slow.read_text()),
                    "netlist": "body-bandgap-pdk-r-1k-trip-slow.spice",
                },
            )

    def test_each_committed_campaign_is_the_trip_request_under_its_campaign_fields(
        self,
    ) -> None:
        """The two mismatch campaigns are the study's trip requests under
        the campaign's fields, read off the committed documents: each,
        parsed, is the trip request over the same body -- the PDK, the
        engine, the corner grid, the transient and the three measurement
        rows with their limits -- carrying the campaign's scheduling (the
        600 s capacity wait and 2400 s job timeout beside the envelope's
        runner check, four hosts, the batch backend and a 300 s unit
        timeout), its Monte Carlo draws and negative control as the README
        records them, and the yield analysis's confidence and sample
        criteria, all typed in ``CAMPAIGN_FIELDS``. So a campaign grades the
        grid its candidate's trip request is graded on, which is what makes
        study 4 study 3's campaign with the DUT changed; the two campaigns
        differ in the DUT alone, as
        ``test_the_enlarged_pair_experiment_differs_in_the_input_pair_alone``
        reads. The parsed comparisons distinguish JSON booleans from
        numbers at every depth and accept equivalent numeric spellings.
        """
        for campaign, request in self.CAMPAIGNS:
            with self.subTest(campaign=campaign):
                trip = _parse_request((STARTUP_KLT / request).read_text())
                self.assertEqual(
                    _parse_request((STARTUP_KLT / campaign).read_text()),
                    {
                        **trip,
                        **self.CAMPAIGN_FIELDS,
                        "batch": {
                            **trip["batch"],
                            "capacity_wait_s": _json_number(600),
                            "job_timeout_s": _json_number(2400),
                        },
                        "options": {**trip["options"], "timeout_s": _json_number(300)},
                    },
                )

    def test_a_shared_trip_measurement_edit_reaches_both_campaigns(self) -> None:
        """The falling-trip row renamed on the sandbox's shared trip
        builder -- ``FALLING_TRIP_NAME``, the edit
        ``UvloTripAndResponseMeasurementsCarryOneName`` applies -- and the
        study generator run once: in each campaign the three rows are the
        regenerated trip request's over the same body, the row's JSON name
        is the new one and the old one is gone from the document; every
        other field of the campaign -- its scheduling, draws, negative
        control and criteria -- is as committed; and the campaigns
        still differ in ``netlist`` alone. A campaign typed out beside the
        trip contract would have kept the old measurement here while the
        trip requests moved.
        """

        def rename(tmp: pathlib.Path) -> None:
            module = tmp / "harness" / "klt_uvlo.py"
            module.write_text(
                module.read_text() + "\nFALLING_TRIP_NAME = 'falling_v'\n"
            )

        tmp = _run_in_sandbox(
            self, "uvlo-reference-study/klt/gen_startup_requests.py", rename
        )
        klt = tmp / "uvlo-reference-study" / "klt"
        documents = []
        for campaign, request in self.CAMPAIGNS:
            with self.subTest(campaign=campaign):
                committed = json.loads((STARTUP_KLT / campaign).read_text())
                self.assertNotIn("falling_v", json.dumps(committed))
                regenerated = json.loads((klt / campaign).read_text())
                documents.append((committed, regenerated))
                trip = json.loads((klt / request).read_text())
                self.assertEqual(regenerated["measurements"], trip["measurements"])
                self.assertEqual(regenerated["measurements"][0]["name"], "falling_v")
                self.assertNotIn("falling_trip_v", json.dumps(regenerated))
                self.assertEqual(
                    {**regenerated, "measurements": committed["measurements"]},
                    committed,
                )
        (_, baseline), *variants = documents
        for (committed, variant) in variants:
            with self.subTest(campaign=committed["netlist"]):
                self.assertEqual(
                    variant, {**baseline, "netlist": committed["netlist"]}
                )

    def test_the_enlarged_pair_experiment_differs_in_the_input_pair_alone(
        self,
    ) -> None:
        """The input-pair sizing experiment changes one thing, read off the
        committed files: the variant DUT is the PDK-resistor candidate with
        the loop amplifier's two input devices resized at the baseline's
        W/L and nothing else below its header; its trip body is the
        candidate's body including that DUT; and its mismatch campaign is
        the candidate's campaign -- draws, seeds, corner sections, ramp,
        limits and negative control -- over that body. A second edit to the
        variant, or a campaign that drifted from the baseline's, would make
        the comparison the study reports a comparison of two things.
        """
        study = STARTUP_KLT.parent

        def dut_lines(name: str) -> list[str]:
            # Below the header: from the commented ``.subckt`` card on.
            lines = (study / name).read_text().splitlines()
            (start,) = [
                index
                for index, line in enumerate(lines)
                if line.startswith("*.subckt uvlo ")
            ]
            return lines[start:]

        baseline = dut_lines("uvlo_bandgap_ref_pdk_r.spice")
        variant = dut_lines("uvlo_bandgap_ref_pdk_r_bigpair.spice")
        self.assertEqual(len(variant), len(baseline))
        changed = [
            (old, new) for old, new in zip(baseline, variant) if old != new
        ]
        self.assertEqual(
            [old.split()[0] for old, _ in changed], ["XMAMP1", "XMAMP2"]
        )
        geometry = re.compile(r" L=(\d+)u W=(\d+)u ")
        for old, new in changed:
            with self.subTest(device=old.split()[0]):
                (old_l, old_w), = geometry.findall(old)
                (new_l, new_w), = geometry.findall(new)
                self.assertEqual((old_l, old_w), ("2", "10"))
                self.assertEqual((new_l, new_w), ("10", "50"))
                self.assertEqual(
                    geometry.sub(" L=<l>u W=<w>u ", old),
                    geometry.sub(" L=<l>u W=<w>u ", new),
                )
                self.assertEqual(
                    int(new_w) * int(old_l), int(old_w) * int(new_l), "W/L moved"
                )

        def body_cards(name: str) -> list[str]:
            return [
                line
                for line in (STARTUP_KLT / name).read_text().splitlines()
                if line and not line.startswith("*")
            ]

        include = '.include "../uvlo_bandgap_ref_pdk_r.spice"'
        baseline_body = body_cards("body-bandgap-pdk-r-trip.spice")
        self.assertEqual(baseline_body.count(include), 1)
        self.assertEqual(
            body_cards("body-bandgap-pdk-r-bigpair-trip.spice"),
            [
                '.include "../uvlo_bandgap_ref_pdk_r_bigpair.spice"'
                if line == include
                else line
                for line in baseline_body
            ],
        )

        campaign = json.loads(
            (STARTUP_KLT / "campaign-bandgap-pdk-r.json").read_text()
        )
        self.assertEqual(campaign["netlist"], "body-bandgap-pdk-r-trip.spice")
        self.assertEqual(
            json.loads(
                (STARTUP_KLT / "campaign-bandgap-pdk-r-bigpair.json").read_text()
            ),
            {**campaign, "netlist": "body-bandgap-pdk-r-bigpair-trip.spice"},
        )

    def test_every_committed_response_request_is_the_signoff_request_over_its_body(
        self,
    ) -> None:
        """The study's response requests are the sign-off response
        request, read off the committed documents: each, parsed, is that
        request with its own ``netlist`` and five rows appended after the
        graded one -- so the stimulus's analysis, the grid, the batch and
        ngspice options and the one graded delay with its DR-0001 Decision 5
        maximum are the sign-off request's, and a candidate's response is
        graded on the row the present UVLO's is.

        The appended rows are typed here rather than read off the
        generator, so an edit to them and a regeneration cannot agree with
        each other: the released state before the step and the locked-out
        state at its end, each graded at one node and reported at the
        other, over windows that end where the step starts (500 ns, the
        body's own source card) and where the shared analysis stops; and
        the report-only divider-tap delay, timed from the graded row's own
        trigger.
        """
        signoff = json.loads((UVLO_KLT / "request-response.json").read_text())
        (graded,) = signoff["measurements"]
        trigger, target = graded["spice"].split(" TARG ")
        self.assertEqual(target, "v(OUT) VAL=0.5 FALL=1")
        _, stop = signoff["analysis"]["args"].split()
        self.assertEqual(stop, "2000n")
        appended = [
            {
                "name": "start_lockout_max",
                "unit": "V",
                "spec_row": "uvlo",
                "spice": ".meas tran start_lockout_max MAX v(lockout) FROM=0 TO=500n",
                "limits": {"max": 1.5},
            },
            {
                "name": "start_out_min",
                "unit": "V",
                "spice": ".meas tran start_out_min MIN v(OUT) FROM=0 TO=500n",
            },
            {
                "name": "end_out_max",
                "unit": "V",
                "spec_row": "uvlo",
                "spice": f".meas tran end_out_max MAX v(OUT) FROM=1900n TO={stop}",
                "limits": {"max": 0.5},
            },
            {
                "name": "end_lockout_min",
                "unit": "V",
                "spice": f".meas tran end_lockout_min MIN v(lockout) FROM=1900n TO={stop}",
            },
            {
                "name": "tap_cross_s",
                "unit": "s",
                "spice": trigger.replace(graded["name"], "tap_cross_s", 1)
                + " TARG par('v(ndiv)-v(nvref)') VAL=0 FALL=1",
                "on_unreached": "null",
            },
        ]
        for name, netlist in self.STUDY_RESPONSES:
            with self.subTest(request=name):
                self.assertEqual(
                    json.loads((STARTUP_KLT / name).read_text()),
                    {
                        **signoff,
                        "netlist": netlist,
                        "measurements": [graded, *appended],
                    },
                )
                # ... over a body that is the sign-off body but for its
                # header and the one DUT include.
                signoff_body = (UVLO_KLT / signoff["netlist"]).read_text().splitlines()
                body = (STARTUP_KLT / netlist).read_text().splitlines()
                differing = [
                    (ours, theirs)
                    for ours, theirs in zip(body[-len(signoff_body):], signoff_body)
                    if ours != theirs
                ]
                self.assertEqual(len(differing), 1, differing)
                ((ours, theirs),) = differing
                self.assertTrue(theirs.startswith('.include "'), theirs)
                self.assertTrue(ours.startswith('.include "../uvlo_bandgap_ref'), ours)
                self.assertTrue(
                    all(
                        line.startswith("*")
                        for line in body[: len(body) - len(signoff_body)]
                    ),
                    "the lines a candidate body adds above the sign-off body "
                    "are not all comments",
                )

    def test_the_supply_axis_still_rides_the_shared_envelope(self) -> None:
        """The drive-rail rows' tied ``supply_v`` axis lands after the two
        default axes in the committed requests, over the nominal points and
        the stretch point and each graded against Sec.3's own limits; the
        trip and response rows carry no supply axis.

        Read off the four committed sign-off requests, each as it stands in
        the working tree -- a whole-document comparison against an in-process
        rendering would pass a supply axis added to the response request and
        its generator together.
        """
        for name, points, limits in (
            ("request-rail-nominal.json", [4.5, 5.0, 5.5], {"min": 4.5, "max": 5.5}),
            ("request-rail-stretch.json", [6.0], {"min": 6.0, "max": 6.0}),
        ):
            with self.subTest(request=name):
                request = json.loads((UVLO_KLT / name).read_text())
                self.assertEqual(
                    list(request["corners"]), ["process", "temperature_c", "supply_v"]
                )
                self.assertEqual(request["corners"]["supply_v"], {"vsup_drv": points})
                self.assertEqual(request["measurements"][0]["limits"], limits)
        for name in ("request-trip.json", "request-response.json"):
            with self.subTest(request=name):
                request = json.loads((UVLO_KLT / name).read_text())
                self.assertNotIn("supply_v", request["corners"])


class UvloRailRequestsTakeTheHarnessRailStimulus(unittest.TestCase):
    """The drive-rail requests sweep the harness's own ``vdrv`` rail.

    ``test_the_supply_axis_still_rides_the_shared_envelope`` reads the supply
    axis off the two committed rail requests, and the byte comparison re-runs
    the generator -- neither can tell a generator that *reads* the rail
    stimulus off ``harness/corners.py`` from one that restates it. The
    generator takes the named rail's nominal points through
    ``corners.supply_points`` and its stretch values from ``extra_v``, so
    this edits the sandbox rail, regenerates, and reads the stimulus back off
    the two rail requests -- with the limits and the supply-free trip and
    response requests held where the committed bytes have them -- and
    removes the stretch point to see generation refuse.

    The passing case's tree, launch, tracked-set check and byte comparison
    of the supply-free requests are ``_regenerate_under_edit``'s, with
    ``_override_vdrv`` as its edit; the refusal case stages the generator
    alone through ``_stage_generator`` and launches it for the unchecked
    exit. What each test reads back -- the stimulus and the limits off the
    two rail documents, the diagnostic, the empty listing -- stays the
    test's own, and the two runs stay in sandboxes of their own.
    """

    GENERATOR = "uvlo-trip-verification/klt/gen_requests.py"
    DIRECTORY = "uvlo-trip-verification/klt"
    # request file -- the stimulus the edited rail yields -- the Sec.3 limit
    # it must keep (the nominal band; the exact stretch point).
    RAIL_REQUESTS = (
        ("request-rail-nominal.json", {"vsup_drv": [4.4, 5.0, 5.6]}, {"min": 4.5, "max": 5.5}),
        ("request-rail-stretch.json", {"vsup_drv": [6.1]}, {"min": 6.0, "max": 6.0}),
    )

    def _override_vdrv(self, **vdrv_fields) -> Callable[[pathlib.Path], None]:
        """An ``_run_in_sandbox`` ``edit``: the ``vdrv`` rail of the sandbox's
        ``harness/corners.py`` carrying ``vdrv_fields``.

        The override is appended to the mirrored module, as
        ``UvloTransientArgumentsHaveOneDefinition`` appends its step sizes:
        it rebuilds ``DEFAULT_RAILS`` with ``dataclasses.replace`` for the
        rail named ``vdrv`` and every other rail as it stands, so the
        sandbox copy is edited without regard to how the module spells,
        formats or annotates the rail, and keeps the fields not named here.
        """
        fields = ", ".join(f"{name}={value!r}" for name, value in vdrv_fields.items())

        def override(tmp: pathlib.Path) -> None:
            corners = tmp / "harness" / "corners.py"
            corners.write_text(
                corners.read_text()
                + "\nimport dataclasses\n"
                "\nDEFAULT_RAILS = tuple(\n"
                f"    dataclasses.replace(rail, {fields}) if rail.name == 'vdrv' else rail\n"
                "    for rail in DEFAULT_RAILS\n"
                ")\n"
            )

        return override

    def test_a_harness_rail_edit_moves_the_stimulus_and_only_the_stimulus(self) -> None:
        # A +/-12 % vdrv and a 6.1 V stretch point: both leave Sec.3's band at
        # the top end, so the grading limits must not follow them.
        documents = _regenerate_under_edit(
            self,
            self.GENERATOR,
            self.DIRECTORY,
            self._override_vdrv(tolerance=0.12, extra_v=(6.1,)),
            tuple(name for name, _, _ in self.RAIL_REQUESTS),
        )
        for name, supply, limits in self.RAIL_REQUESTS:
            committed, regenerated = documents[name]
            with self.subTest(request=name):
                self.assertEqual(regenerated["corners"]["supply_v"], supply)
                self.assertEqual(regenerated["measurements"][0]["limits"], limits)
                # Nothing else moved: but for the stimulus axis, the request
                # is its committed bytes.
                self.assertEqual(
                    {
                        **regenerated,
                        "corners": {
                            **regenerated["corners"],
                            "supply_v": committed["corners"]["supply_v"],
                        },
                    },
                    committed,
                )

    def test_a_rail_without_a_stretch_point_fails_generation_before_a_write(self) -> None:
        """No ``extra_v``: no stretch voltage to assert, so the generator says
        so rather than emitting a stretch request with an empty axis."""
        tmp = _stage_generator(self, self.GENERATOR)
        self._override_vdrv(extra_v=())(tmp)
        proc = _run_generator(tmp, self.GENERATOR)
        self.assertNotEqual(
            proc.returncode,
            0,
            "a vdrv rail without a stretch point must fail generation, but it "
            f"exited 0:\n{proc.stdout}\n{proc.stderr}",
        )
        self.assertIn("vdrv", proc.stderr)
        self.assertIn("stretch", proc.stderr)
        written = _written_requests(tmp)
        self.assertEqual(written, [], "a refused generator must write nothing")


class UvloTransientArgumentsHaveOneDefinition(unittest.TestCase):
    """The standalone decks and the KLT requests run one ``tran`` command each.

    ``run_uvlo_trip.py``'s two control blocks and ``harness/klt_uvlo.py``'s
    trip and response builders -- behind the sign-off trip request and the
    reference study's, and behind the sign-off response request and
    the study's -- all read ``harness/uvlo_transient.py``. The byte
    comparison holds the requests against their committed bytes and never
    sees a standalone deck. This class checks that the rendered decks and
    requests follow the same timing edits.

    The committed-output check is what stands today: each deck's one ``tran``
    line and the requests that restate the two decks carry the shared
    strings. Both slow-ramp trip grids (issues #1201 and #1234) carry the
    shared trip step at their respective decks' 400 us stop. The behavioural
    tests edit the shared step sizes (10 ns to 12 ns and 0.05 ns to 0.08 ns)
    and check that the change reaches both standalone decks
    and every committed UVLO request: the two decks and the requests
    that restate them move in that one line or field and nowhere else.
    The startup grids and drive-rail requests keep their bytes. A comment
    quoting the default command changes no deck or request, and a render site
    hardcoded to today's value fails one of the two behavioural tests, which
    do not care how a module imports or documents the command; the overrides
    are appended to the sandbox copy rather than matched against the literal
    text of the assignments, so a change of quote style moves nothing.

    The trip step and stop are the module's ``TRIP_STEP_S`` and
    ``TRIP_STOP_S``, in seconds, and ``trip_tran_args`` is their one
    rendering -- the step in nanoseconds, the stop the later of the shared
    window and the ramp end a caller hands it -- read at the point of use, so
    both entry points follow an edit of either number without the module's
    source being re-run. The step edit moves the number and reads the command
    back off both decks and every committed UVLO request as the formatter renders
    it; a stop edit at 2500 ns moves only the low hold endpoint and the two
    analysis stops of the response deck and request; the trip stop edit
    moves the hysteresis deck and the trip request together; the ramp ending
    before, at and after the stop is ``UvloStimulusWaveformsHaveOneDefinition``'s.

    ``_regenerate`` hands ``_regenerate_under_edit`` the two appended steps
    and the requests of that directory which restate a deck; what is read
    back off their documents -- ``analysis`` alone moved, every other field
    as committed -- and the restating-request count across the two generators,
    each in a sandbox of its own, stay this class's.
    """

    # Move both step sizes in seconds and keep the default analysis stops.
    PATCHED = {"TRIP_STEP_S": 12e-9, "RESPONSE_STEP_S": 0.08e-9}
    # What each shared command says under the step edit: the trip command,
    # and the same step at the slow trip deck's own stop (its 200 us edge's
    # return to zero, issue #1201).
    EDITED = {"trip": "12n 40u", "trip_slow": "12n 400u", "response": "0.08n 2000n"}
    # The slow trip deck's triangle end, in seconds (issue #1201): twice the
    # 200 us edge its vsup card ramps at, the one the committed request runs to.
    SLOW_TRIP_END_S = 400e-6
    # The response stop edit (#993): 2000 ns -> 2500 ns, with the step sizes
    # as committed.
    MOVED_STOP_S = 2500e-9
    MOVED_STOP = "2500n"
    # The trip stop edit (#1006): 40 us -> 50 us, with the step as committed.
    MOVED_TRIP_STOP_S = 50e-6
    MOVED_TRIP_STOP = "50u"
    # The trip edge edit (issue #1201): 20 us -> 30 us, the step and the stop
    # as committed, so the edited triangle's 60 us return to zero outlasts
    # the default window and moves the stop too.
    MOVED_TRIP_EDGE_S = 30e-6
    # The standalone decks, by the runner's own tag -- the shared command each
    # control block's one `tran` line carries.
    DECKS = {"hysteresis": "trip", "response": "response"}
    # The two UVLO generators, relative to sim/, and the request files that
    # restate a standalone deck -- the shared command each carries, keyed by
    # the tag of the command it restates: the study's slow-ramp trip grid
    # restates the trip step at its own deck's stop (issue #1201). Every
    # other committed request of theirs is its own experiment: the study's
    # startup analyses and the op drive-rail rows.
    SHARED = {
        "uvlo-trip-verification/klt": (
            "gen_requests.py",
            {
                "request-trip.json": "trip",
                "request-response.json": "response",
            },
        ),
        "uvlo-reference-study/klt": (
            "gen_startup_requests.py",
            {
                "request-trip.json": "trip",
                "request-bandgap-trip.json": "trip",
                "request-bandgap-pdk-r-trip.json": "trip",
                "request-bandgap-pdk-r-budget.json": "trip",
                "request-bandgap-pdk-r-mirror.json": "trip",
                "request-bandgap-pdk-r-trip-mc0.json": "trip",
                "request-bandgap-pdk-r-bigpair-trip.json": "trip",
                "request-bandgap-pdk-r-bigpair-trip-mc0.json": "trip",
                "request-bandgap-pdk-r-trip-slow.json": "trip_slow",
                "request-bandgap-pdk-r-1k-trip.json": "trip",
                "request-bandgap-pdk-r-1k-trip-slow.json": "trip_slow",
                "request-bandgap-pdk-r-bigmirror-trip.json": "trip",
                "request-bandgap-pdk-r-bigmirror-trip-mc0.json": "trip",
                "request-bandgap-pdk-r-bigmirror-headroom.json": "trip_slow",
                # The intermediate mirror lengths (issue #1317): each
                # length's trip request and determinism control restate the
                # trip deck on its own body.
                **{
                    f"request-bandgap-pdk-r-bigmirror-lmos{length}-{kind}.json": "trip"
                    for length in LMOS_CAMPAIGN_LENGTHS
                    for kind in ("trip", "trip-mc0")
                },
                "request-bandgap-response.json": "response",
                "request-bandgap-pdk-r-response.json": "response",
            },
        ),
    }

    @classmethod
    def setUpClass(cls) -> None:
        cls.transient = _load_harness_uvlo_transient()
        cls.uvlo = _load_harness_klt_uvlo()
        cls.script = _load_run_uvlo_trip()
        cls.gen = _load_uvlo_trip_generator()

    def _decks(self) -> dict:
        """Render both standalone decks from the committed DUT."""
        dut = _committed_uvlo_dut()
        return {
            tag: getattr(self.script, f"_{tag}_deck")(dut) for tag in self.DECKS
        }

    def _tran_args(self) -> dict[str, str]:
        return {
            "trip": self.transient.trip_tran_args(),
            "trip_slow": self.transient.trip_tran_args(self.SLOW_TRIP_END_S),
            "response": self.transient.response_tran_args(),
        }

    def test_committed_bytes_carry_the_shared_arguments(self) -> None:
        """What stands today: each deck's one ``tran`` line and the
        requests that restate the two decks carry the shared commands -- the
        trip one ``10n 40u``, the formatter's rendering of the committed step
        and stop, and the two slow-ramp trip grids the same step at their own
        deck's ``400u`` stop -- no other committed UVLO request does, and the
        response source card holds its low level to the stop that deck's
        ``tran`` line names -- the shared stop in nanoseconds there, in
        seconds on the card."""
        shared = self._tran_args()
        self.assertEqual(
            shared,
            {"trip": "10n 40u", "trip_slow": "10n 400u", "response": "0.05n 2000n"},
        )
        decks = self._decks()
        for tag, key in self.DECKS.items():
            self.assertEqual(decks[tag].count(f"tran {shared[key]}\n"), 1, tag)
        _, stop = shared["response"].split()
        stop_s = self.transient.RESPONSE_STOP_S
        self.assertEqual(stop, f"{stop_s * 1e9:g}n")
        self.assertEqual(
            decks["response"].count(f" {stop_s:g} {self.script.STEP_LOW_V:g})\n"), 1
        )
        self.assertEqual(self.uvlo.trip()["analysis"], {"kind": "tran", "args": shared["trip"]})
        self.assertEqual(
            self.gen.response()["analysis"],
            {"kind": "tran", "args": shared["response"]},
        )
        restating = 0
        for directory, (_, files) in self.SHARED.items():
            committed = [pathlib.Path(rel).name for rel in _tracked_requests()[directory]]
            self.assertEqual(
                set(files) - set(committed),
                set(),
                f"{directory}: a restating request is no longer committed",
            )
            for name in committed:
                request = json.loads((SIM / directory / name).read_text())
                with self.subTest(request=f"{directory}/{name}"):
                    if name not in files:
                        self.assertNotIn(request["analysis"].get("args"), set(shared.values()))
                        continue
                    restating += 1
                    self.assertEqual(
                        request["analysis"], {"kind": "tran", "args": shared[files[name]]}
                    )
        self.assertEqual(restating, sum(len(files) for _, files in self.SHARED.values()))

    def test_a_shared_step_size_edit_moves_both_standalone_decks(self) -> None:
        """Each deck changes only its ``tran`` step when rendered again."""
        committed = self._decks()
        original = self._tran_args()
        with mock.patch.multiple(self.transient, **self.PATCHED):
            edited = self._tran_args()
            moved = self._decks()
        self.assertEqual(edited, self.EDITED)
        for tag, key in self.DECKS.items():
            with self.subTest(deck=tag):
                line = f"tran {original[key]}\n"
                self.assertEqual(committed[tag].count(line), 1)
                self.assertEqual(moved[tag], committed[tag].replace(line, f"tran {edited[key]}\n"))

    def test_a_shared_stop_edit_moves_the_response_deck_and_request_together(self) -> None:
        """``RESPONSE_STOP_S`` ends the source card and the ``tran``.

        At 2500 ns, only the low hold endpoint and the two analysis stops
        change. Compare both decks and the entire response request.
        """
        committed = self._decks()
        committed_request = self.gen.response()
        with mock.patch.object(self.transient, "RESPONSE_STOP_S", self.MOVED_STOP_S):
            decks = self._decks()
            request = self.gen.response()

        step, stop = committed_request["analysis"]["args"].split()
        low = self.script.STEP_LOW_V
        old_tran = f"tran {step} {stop}\n"
        new_tran = f"tran {step} {self.MOVED_STOP}\n"
        old_hold = f" {self.transient.RESPONSE_STOP_S:g} {low:g})\n"
        new_hold = f" {self.MOVED_STOP_S:g} {low:g})\n"
        self.assertEqual(new_hold, " 2.5e-06 1.8)\n")
        self.assertEqual(committed["response"].count(old_tran), 1)
        self.assertEqual(committed["response"].count(old_hold), 1)
        self.assertEqual(
            decks["response"],
            committed["response"].replace(old_tran, new_tran).replace(old_hold, new_hold),
        )
        self.assertEqual(decks["hysteresis"], committed["hysteresis"])
        self.assertEqual(
            request["analysis"], {"kind": "tran", "args": f"{step} {self.MOVED_STOP}"}
        )
        self.assertEqual({**request, "analysis": committed_request["analysis"]}, committed_request)

    def test_a_shared_trip_stop_edit_moves_the_hysteresis_deck_and_trip_request(self) -> None:
        """``TRIP_STOP_S`` ends the window of the hysteresis deck and of
        every trip request.

        With the shared stop at 50 us, the standalone hysteresis deck is its
        committed rendering with the ``tran`` stop (``40u`` -> ``50u``) moved
        and nothing else, the response deck keeps its bytes, and the trip
        request is its committed analysis with the stop moved.
        """
        committed = self._decks()
        committed_request = self.uvlo.trip()
        with mock.patch.object(self.transient, "TRIP_STOP_S", self.MOVED_TRIP_STOP_S):
            moved = self._decks()
            request = self.uvlo.trip()
            self.assertEqual(
                self.transient.trip_tran_args(), f"10n {self.MOVED_TRIP_STOP}"
            )
        old_tran = f"tran {self.transient.trip_tran_args()}\n"
        new_tran = f"tran 10n {self.MOVED_TRIP_STOP}\n"
        self.assertEqual(old_tran, "tran 10n 40u\n")
        self.assertEqual(committed["hysteresis"].count(old_tran), 1)
        self.assertEqual(moved["hysteresis"], committed["hysteresis"].replace(old_tran, new_tran))
        self.assertEqual(moved["response"], committed["response"])
        self.assertEqual(
            request["analysis"], {"kind": "tran", "args": f"10n {self.MOVED_TRIP_STOP}"}
        )
        self.assertEqual({**request, "analysis": committed_request["analysis"]}, committed_request)

    def _regenerate(self, directory: str, script: str) -> int:
        """Run ``script`` in a sandbox whose ``harness/uvlo_transient.py``
        carries ``PATCHED``; return how many of its committed requests
        restate a deck.

        The two overrides are appended to the mirrored module, as
        ``UvloTypicalFallingTripHasOneDefinition`` appends its ``FALLING_TYP``,
        so the sandbox copy is edited without regard to how the module
        spells, annotates or quotes either assignment. The run and its
        comparison are ``_regenerate_under_edit``'s: the launcher's one run
        is the edited one, it must write exactly the requests tracked beside
        it, and every request that restates no deck keeps its committed
        bytes -- an edit that reaches one fails there, naming it. Each
        restating request is its committed document but for ``analysis``,
        which says ``EDITED``; that check, and the count this returns, stay
        here.
        """
        generator = f"{directory}/{script}"

        def append_steps(tmp: pathlib.Path) -> None:
            shared = tmp / "harness" / "uvlo_transient.py"
            shared.write_text(
                shared.read_text()
                + "".join(f"\n{name} = {value!r}\n" for name, value in self.PATCHED.items())
            )

        files = self.SHARED[directory][1]
        documents = _regenerate_under_edit(
            self, generator, directory, append_steps, tuple(files)
        )
        for name, (committed, regenerated) in documents.items():
            with self.subTest(request=f"{directory}/{name}"):
                self.assertEqual(
                    regenerated["analysis"],
                    {"kind": "tran", "args": self.EDITED[files[name]]},
                )
                self.assertEqual({**regenerated, "analysis": committed["analysis"]}, committed)
        return len(documents)

    def test_a_shared_step_size_edit_moves_the_restatement_requests_only(
        self,
    ) -> None:
        """Both UVLO generators, regenerated at 12 ns / 0.08 ns: the trip and
        response requests move in ``analysis.args`` alone. Both slow-ramp trip
        grids move to ``12n 400u``, keeping their original stop. The startup grids
        and drive-rail requests keep their committed bytes."""
        restating = 0
        for directory, (script, _) in self.SHARED.items():
            restating += self._regenerate(directory, script)
        self.assertEqual(restating, sum(len(files) for _, files in self.SHARED.values()))

    def test_a_shared_edge_edit_moves_the_default_trips_search_and_window(self) -> None:
        """``TRIP_EDGE_S`` starts the falling-crossing search and, doubled,
        ends the window (issue #1201): both UVLO generators, regenerated once
        with the sandbox module's edge at 30 us -- each of the default
        trip requests (the sign-off one and the study's) moves in
        ``analysis`` to ``10n 60u``, the edited edge's return to zero
        outlasting the 40 us stop, and in the falling row's ``TD`` to
        ``30u``, and nothing else in it does. Both slow-ramp grids use the
        study generator's 200 us edge and keep their committed bytes, as do
        the response, rail and startup requests.

        The parity off the committed slow request holds its two timings to
        the sign-off request's; this is the proof, which the bytes cannot
        show, that they are one number on the default path as well."""
        for directory, (script, files) in self.SHARED.items():
            default_trips = tuple(name for name, tag in files.items() if tag == "trip")
            documents = _regenerate_under_edit(
                self,
                f"{directory}/{script}",
                directory,
                self._append_edge,
                default_trips,
            )
            for name, (before, after) in documents.items():
                with self.subTest(request=f"{directory}/{name}"):
                    self.assertEqual(
                        after["analysis"], {"kind": "tran", "args": "10n 60u"}
                    )
                    falling, *rest = before["measurements"]
                    self.assertIn(" TD=20u", falling["spice"])
                    self.assertEqual(
                        after["measurements"],
                        [
                            {
                                **falling,
                                "spice": falling["spice"].replace(
                                    " TD=20u", f" TD={self.MOVED_TRIP_EDGE_S * 1e6:g}u"
                                ),
                            },
                            *rest,
                        ],
                    )
                    self.assertEqual(
                        {
                            **after,
                            "analysis": before["analysis"],
                            "measurements": before["measurements"],
                        },
                        before,
                    )

    def _append_edge(self, tmp: pathlib.Path) -> None:
        """The edge edit, appended to the sandbox's ``harness/uvlo_transient.py``
        the way the step edit is: the builder reads the edge off its module
        when it runs."""
        shared = tmp / "harness" / "uvlo_transient.py"
        shared.write_text(
            shared.read_text() + f"\nTRIP_EDGE_S = {self.MOVED_TRIP_EDGE_S!r}\n"
        )


class UvloBuildersReturnFreshContainers(unittest.TestCase):
    """``harness/klt_uvlo.py``'s builders hand out containers of their own.

    The module's docstring promises that every builder returns
    freshly-built containers, "as ``envelope`` does", but ``klt_request._request``
    only shallow-copies the mapping (``dict(corners)``), so a builder that
    put the module-level ``TEMPS`` straight into ``corners`` -- a caller's
    ``temps`` and ``supply_v`` likewise -- would have every request built in
    one process share the one temperature-axis list, and an in-place edit to
    one request's axis would silently move every other request's, and
    ``klt_uvlo.TEMPS`` with it: both generators build their whole emitted set
    in one ``main()``.

    Nothing mutated a request's ``corners``, so the byte comparison could
    not see the alias, and still cannot: the copy is behaviour-preserving for
    every current caller (JSON renders a copied list identically). This class
    pins what those bytes cannot show: no request's axis *is* the module's or
    the caller's object, an in-place edit to one request reaches neither the
    module, the caller nor another request, and ``trip()``'s graded
    ``limits`` dicts stay per-request.

    The same shallow semantics ``envelope`` keeps: a copied ``supply_v``
    mapping still holds the caller's own per-supply lists, as ``envelope``'s
    ``list(measurements)`` holds the caller's row dicts.
    """

    ANALYSIS = {"kind": "op", "args": ""}

    @classmethod
    def setUpClass(cls) -> None:
        cls.uvlo = _load_harness_klt_uvlo()

    def setUp(self) -> None:
        temps = self.uvlo.TEMPS
        self.addCleanup(temps.__setitem__, slice(None), list(temps))

    def test_no_request_temperature_axis_is_the_modules(self) -> None:
        """``base()`` over the default grid and ``trip()`` copy ``TEMPS``."""
        for label, request in (
            ("base()", self.uvlo.base("body.spice", self.ANALYSIS, [])),
            ("trip()", self.uvlo.trip()),
        ):
            self.assertEqual(request["corners"]["temperature_c"], self.uvlo.TEMPS)
            self.assertIsNot(
                request["corners"]["temperature_c"],
                self.uvlo.TEMPS,
                f"{label}'s temperature axis is harness/klt_uvlo.py's own "
                "TEMPS list; copy it",
            )

    def test_editing_one_requests_axis_reaches_no_other_request(self) -> None:
        """The blast radius the issue describes: requests built in one process
        must not share an axis, whatever one of them does to it afterwards."""
        analysis = self.ANALYSIS
        first = self.uvlo.base("body.spice", analysis, [])
        second = self.uvlo.base("body.spice", analysis, [])
        trip = self.uvlo.trip()
        before = list(self.uvlo.TEMPS)
        first["corners"]["temperature_c"].append(999.0)
        self.assertEqual(self.uvlo.TEMPS, before)
        self.assertEqual(second["corners"]["temperature_c"], before)
        self.assertEqual(trip["corners"]["temperature_c"], before)

    def test_the_callers_axis_containers_are_not_the_requests(self) -> None:
        """A caller's ``temps`` list and ``supply_v`` mapping are copied in, so
        an edit to the request's does not reach the caller's."""
        temps = [27.0]
        supply_v = {"vsup_drv": [6.0]}
        overridden = self.uvlo.base("body.spice", self.ANALYSIS, [], temps=temps)
        swept = self.uvlo.base("body.spice", self.ANALYSIS, [], supply_v=supply_v)
        self.assertEqual(overridden["corners"]["temperature_c"], temps)
        self.assertIsNot(overridden["corners"]["temperature_c"], temps)
        self.assertEqual(swept["corners"]["supply_v"], supply_v)
        self.assertIsNot(swept["corners"]["supply_v"], supply_v)
        overridden["corners"]["temperature_c"].append(999.0)
        swept["corners"]["supply_v"]["vsup_logic"] = [3.3]
        self.assertEqual(temps, [27.0])
        self.assertEqual(supply_v, {"vsup_drv": [6.0]})

    def test_the_trip_limits_are_per_request_dicts(self) -> None:
        """``trip()``'s graded ``limits`` are copies of the module's: the care
        ``base()`` was missing, pinned here so both builders keep it."""
        def limits() -> dict:
            return {
                m["name"]: m["limits"]
                for m in self.uvlo.trip()["measurements"]
                if "limits" in m
            }

        first, second = limits(), limits()
        for row, module_dict in (
            ("falling_trip_v", self.uvlo.FALLING_LIMITS),
            ("rising_trip_v", self.uvlo.RISING_LIMITS),
        ):
            self.assertEqual(first[row], module_dict)
            self.assertIsNot(first[row], module_dict)
            self.assertIsNot(first[row], second[row])
            first[row]["min"] = 0.0
            self.assertEqual(module_dict, second[row], row)


class UvloTripAndResponseMeasurementsCarryOneName(unittest.TestCase):
    """Each UVLO trip and response measurement's row name is its own SPICE label.

    ``harness/klt_uvlo.py``'s trip builder and its response builder are
    built on ``harness/klt_request.measurement``, so each row's ``.meas``
    label is written from its JSON name, and the trip builder's two names
    are module constants the hysteresis expression reads too; the response
    row's name is one as well. The byte comparison above holds each request
    to what its
    generator writes today, and the classes that read a trip or response
    row read it by its JSON name, so a ``.meas`` label or a hysteresis
    operand typed apart from that name could be edited, regenerated and
    committed to leave a request whose rows no longer answer to their own
    names with every test green: the falling-trip name changed at the one
    argument would let both CLIs exit and keep the label and the operand on
    the old name.

    The parity off the committed requests, which survives a deliberate
    re-pin, and the edit in a sandbox, which the bytes cannot show.

    The measurement renames run once per generator: the study generator
    takes the ``t_alive`` rename beside the trip and response renames, and
    the sign-off generator the response row's beside the trip one -- two
    launches, each ``_regenerate_under_edit``'s, every request the edits do
    not name
    held to its committed bytes and each one they name returned as
    documents for the assertions here. Within a generator the edits name
    disjoint requests; the proof, per edit, that it leaves the other edits'
    requests byte-identical is given up. ``StartupMeasurementsCarryOneName``'s
    committed-file check stays its own; its sandbox run is this class's.
    """

    SIGNOFF = "uvlo-trip-verification/klt"
    STUDY = "uvlo-reference-study/klt"
    TRIP_GENERATOR = "uvlo-trip-verification/klt/gen_requests.py"
    STARTUP_GENERATOR = "uvlo-reference-study/klt/gen_startup_requests.py"
    # The sign-off trip and the study's trip grids, controls and diagnostics
    # all use the shared trip builder.
    SIGNOFF_TRIP = "uvlo-trip-verification/klt/request-trip.json"
    STUDY_TRIPS = (
        "uvlo-reference-study/klt/request-trip.json",
        "uvlo-reference-study/klt/request-bandgap-trip.json",
        "uvlo-reference-study/klt/request-bandgap-pdk-r-trip.json",
        "uvlo-reference-study/klt/request-bandgap-pdk-r-budget.json",
        "uvlo-reference-study/klt/request-bandgap-pdk-r-mirror.json",
        "uvlo-reference-study/klt/request-bandgap-pdk-r-trip-mc0.json",
        "uvlo-reference-study/klt/request-bandgap-pdk-r-bigpair-trip.json",
        "uvlo-reference-study/klt/request-bandgap-pdk-r-bigpair-trip-mc0.json",
        "uvlo-reference-study/klt/request-bandgap-pdk-r-trip-slow.json",
        "uvlo-reference-study/klt/request-bandgap-pdk-r-1k-trip.json",
        "uvlo-reference-study/klt/request-bandgap-pdk-r-1k-trip-slow.json",
        "uvlo-reference-study/klt/request-bandgap-pdk-r-bigmirror-trip.json",
        "uvlo-reference-study/klt/request-bandgap-pdk-r-bigmirror-trip-mc0.json",
        "uvlo-reference-study/klt/request-bandgap-pdk-r-bigmirror-headroom.json",
        # The intermediate mirror lengths' trip requests and determinism
        # controls (issue #1317).
        *(
            f"uvlo-reference-study/klt/request-bandgap-pdk-r-bigmirror-lmos{length}-{kind}.json"
            for length in LMOS_CAMPAIGN_LENGTHS
            for kind in ("trip", "trip-mc0")
        ),
    )
    TRIP_REQUESTS = frozenset((SIGNOFF_TRIP, *STUDY_TRIPS))
    RESPONSE_REQUEST = "uvlo-trip-verification/klt/request-response.json"
    # The requests ``harness/klt_uvlo.py``'s ``response()`` builds for
    # the study, one per ``Vbe``/``dVbe`` candidate.
    STUDY_RESPONSES = (
        "uvlo-reference-study/klt/request-bandgap-response.json",
        "uvlo-reference-study/klt/request-bandgap-pdk-r-response.json",
    )
    RESPONSE_REQUESTS = frozenset((RESPONSE_REQUEST, *STUDY_RESPONSES))
    # The eight study stimuli that carry the report-only ``t_alive``
    # crossing: the 1 ns ramp, as its extra row, and the three dead-init
    # runs, on each of the two startup grids -- the committed one and the
    # 1k-flavour candidate's (issue #1234), which is its twin with the deck
    # swapped and carries the same rows.
    STARTUP_CARRYING = tuple(
        name
        for committed in (
            "request-startup-ramp-1ns.json",
            "request-startup-deadinit-2v0.json",
            "request-startup-deadinit-2v0-nokick.json",
            "request-startup-deadinit-5v0.json",
        )
        for name in (committed, *_twins(committed))
    )
    # The edits are the issues' own: the falling-trip row's name,
    # falling_trip_v -> falling_v; the startup ``t_alive`` row's,
    # t_alive -> time_alive; the response row's, response_s -> out_low_s.
    ROW = "falling_trip_v"
    PATCHED = "falling_v"
    STARTUP_ROW = "t_alive"
    STARTUP_PATCHED = "time_alive"
    RESPONSE_ROW = "response_s"
    RESPONSE_PATCHED = "out_low_s"
    # Reported rows a trip request carries beside its two graded trips: the
    # mirror-length sweep's headroom request (issue #1219) adds the rails at
    # which nvref crosses the gate-3 core-alive floor.
    REPORTED_BESIDE_THE_TRIPS = {
        "uvlo-reference-study/klt/request-bandgap-pdk-r-bigmirror-headroom.json": (
            "regulation_entry_v",
            "regulation_exit_v",
        ),
    }

    def test_every_row_is_labelled_by_its_own_name(self) -> None:
        """Off the committed files: the trip requests and the response
        requests each carry rows, and every one of them opens ``.meas tran``
        with its own ``name``; each trip request's hysteresis row reads the
        two other rows of its own request by name."""
        for rel in sorted(self.TRIP_REQUESTS | self.RESPONSE_REQUESTS):
            with self.subTest(request=rel):
                rows = json.loads((SIM / rel).read_text())["measurements"]
                self.assertTrue(rows, f"{rel} carries no measurement")
                for row in rows:
                    self.assertTrue(
                        row["spice"].startswith(f".meas tran {row['name']} "),
                        f"{rel}: {row['name']} is not its row's SPICE "
                        f"label: {row['spice']}",
                    )
                if rel in self.TRIP_REQUESTS:
                    (hysteresis,) = [row for row in rows if "PARAM='" in row["spice"]]
                    operands = (
                        hysteresis["spice"].split("PARAM='")[1].rstrip("'").split("-")
                    )
                    others = [row["name"] for row in rows if row is not hysteresis]
                    # The mirror-length sweep's headroom request (issue
                    # #1219) is a trip request with two reported rows after
                    # the graded ones; everywhere else the hysteresis reads
                    # the request's two other rows.
                    self.assertCountEqual(
                        operands,
                        [
                            name
                            for name in others
                            if name not in self.REPORTED_BESIDE_THE_TRIPS.get(rel, ())
                        ],
                    )
                    self.assertTrue(
                        set(self.REPORTED_BESIDE_THE_TRIPS.get(rel, ()))
                        <= set(others),
                        f"{rel}: a reported row named here is not in the request",
                    )

    def test_one_study_run_moves_the_startup_rows_and_the_trip_rows(self) -> None:
        """The study generator, run once with the ``t_alive`` row's name at
        ``time_alive``, the falling-trip row's name at ``falling_v`` on
        the sandbox's shared trip builder and the response row's name at
        ``out_low_s`` on its shared response builder: in each of the four
        requests that
        carry the ``t_alive`` row -- the 1 ns ramp and the three dead-init
        runs -- the JSON name and the ``.meas`` label move together, the
        row's unit and ``on_unreached`` and everything else in the request
        stay as committed; in each of the study's trip requests the
        JSON name, the ``.meas`` label and the hysteresis operand move
        together, the old name is gone from the request and nothing else in
        it changes; in each of the candidate response requests the
        graded row's JSON name and ``.meas`` label move together and the
        study's five appended rows stay as committed; every other study
        request keeps its committed bytes.

        The ``t_alive`` name is an argument of ``_t_alive()``, so there is
        no module name to rebind the way the step and stop edits do: that
        edit is applied by value -- the name's one quoted literal in the
        sandbox script. On two typed copies it would move the JSON name
        alone, and the SPICE label would stay ``t_alive``. The three edits
        name disjoint requests, so every request shows one rename alone."""

        def rename_all(tmp: pathlib.Path) -> None:
            self._rename_startup_row(tmp)
            self._rename_falling_trip(tmp)
            self._rename_response(tmp)

        trips = tuple(pathlib.Path(rel).name for rel in self.STUDY_TRIPS)
        responses = tuple(pathlib.Path(rel).name for rel in self.STUDY_RESPONSES)
        documents = _regenerate_under_edit(
            self,
            self.STARTUP_GENERATOR,
            self.STUDY,
            rename_all,
            self.STARTUP_CARRYING + trips + responses,
        )
        for name, (before, after) in documents.items():
            with self.subTest(request=name):
                if name in self.STARTUP_CARRYING:
                    self._assert_renamed_row(
                        before, after, name, self.STARTUP_ROW, self.STARTUP_PATCHED
                    )
                elif name in responses:
                    self._assert_renamed_row(
                        before, after, name, self.RESPONSE_ROW, self.RESPONSE_PATCHED
                    )
                else:
                    self._assert_renamed_trip(before, after, name)

    def test_one_signoff_run_moves_the_response_row_and_the_trip_row(self) -> None:
        """The sign-off generator, run once with the response row's name at
        ``out_low_s`` on the sandbox's shared response builder and the
        falling-trip row's name at ``falling_v`` on its shared trip builder:
        in ``request-response.json`` the
        JSON name and the ``.meas`` label move together and the unit, the
        grading and everything else in the request stay as committed; in
        ``request-trip.json`` the JSON name, the ``.meas`` label and the
        hysteresis operand move together, the old name is gone from the
        request and nothing else in it changes; the two rail requests keep
        their committed bytes."""

        def rename_both(tmp: pathlib.Path) -> None:
            self._rename_response(tmp)
            self._rename_falling_trip(tmp)

        response = pathlib.Path(self.RESPONSE_REQUEST).name
        documents = _regenerate_under_edit(
            self,
            self.TRIP_GENERATOR,
            self.SIGNOFF,
            rename_both,
            (pathlib.Path(self.SIGNOFF_TRIP).name, response),
        )
        for name, (before, after) in documents.items():
            with self.subTest(request=name):
                if name == response:
                    self._assert_renamed_row(
                        before, after, name, self.RESPONSE_ROW, self.RESPONSE_PATCHED
                    )
                else:
                    self._assert_renamed_trip(before, after, name)

    def _assert_renamed_trip(self, before: dict, after: dict, rel: str) -> None:
        """The one trip request under the edit: the old name's three
        occurrences -- the JSON name, the ``.meas`` label and the hysteresis
        operand -- are the new name's, and nothing else in the request
        moves. The documents are as ``_regenerate_under_edit`` returns them,
        parsed, so the occurrences are counted over each serialized anew: a
        row's name is nothing JSON escapes, and the count is the file's."""
        committed, regenerated = json.dumps(before), json.dumps(after)
        self.assertEqual(committed.count(self.ROW), 3, rel)
        self.assertNotIn(self.PATCHED, committed)
        self.assertEqual(regenerated.count(self.ROW), 0, rel)
        self.assertEqual(regenerated.count(self.PATCHED), 3, rel)
        self.assertEqual(
            after["measurements"],
            [
                {
                    **row,
                    "spice": row["spice"].replace(self.ROW, self.PATCHED),
                    **({"name": self.PATCHED} if row["name"] == self.ROW else {}),
                }
                for row in before["measurements"]
            ],
        )
        self.assertEqual({**after, "measurements": before["measurements"]}, before)

    def _assert_renamed_row(
        self, before: dict, after: dict, rel: str, row: str, patched: str
    ) -> None:
        """The one request under a row's rename -- the ``t_alive`` row's in
        each of the four startup requests, the response row's in
        ``request-response.json`` and in the study's candidate response
        requests: the committed request carries the one row
        by that name, the renamed row opens ``.meas tran`` with its new
        name, every row is as committed but for that row's name and label,
        and nothing else in the request moves."""
        carrying = [entry["name"] for entry in before["measurements"]].count(row)
        self.assertEqual(carrying, 1, rel)
        (moved,) = [
            entry for entry in after["measurements"] if entry["name"] == patched
        ]
        self.assertTrue(
            moved["spice"].startswith(f".meas tran {patched} "),
            f"{rel}: the row's name moved to {patched} but its SPICE label "
            f"did not: {moved['spice']}",
        )
        self.assertEqual(
            after["measurements"],
            [
                {
                    **entry,
                    "name": patched,
                    "spice": entry["spice"].replace(
                        f".meas tran {row} ", f".meas tran {patched} ", 1
                    ),
                }
                if entry["name"] == row
                else entry
                for entry in before["measurements"]
            ],
        )
        self.assertEqual({**after, "measurements": before["measurements"]}, before)

    def _rename_falling_trip(self, tmp: pathlib.Path) -> None:
        """The edit, appended to the sandbox's ``harness/klt_uvlo.py`` the
        way the transient-argument and sweep-axis edits are to their copies:
        the builder reads the name off its module when it runs."""
        module = tmp / "harness" / "klt_uvlo.py"
        module.write_text(module.read_text() + f"\nFALLING_TRIP_NAME = {self.PATCHED!r}\n")

    def _rename_response(self, tmp: pathlib.Path) -> None:
        """The response row's rename, appended to the sandbox's
        ``harness/klt_uvlo.py`` as the falling-trip one is: the shared
        response builder reads the name off its module when it runs, for
        the sign-off request and the study's alike."""
        module = tmp / "harness" / "klt_uvlo.py"
        module.write_text(
            module.read_text() + f"\nRESPONSE_NAME = {self.RESPONSE_PATCHED!r}\n"
        )

    def _rename_startup_row(self, tmp: pathlib.Path) -> None:
        """The ``t_alive`` rename: the name is an argument of ``_t_alive()``,
        so there is no module name to rebind -- by value, the name's one
        quoted literal in the sandbox's study script."""
        script = tmp / self.STARTUP_GENERATOR
        script.write_text(
            script.read_text().replace(
                f'"{self.STARTUP_ROW}"', f'"{self.STARTUP_PATCHED}"', 1
            )
        )


class UvloRecordProseRendersTheRatifiedTargets(SyntheticUvloRecord):
    """The DR-0001 figures in a UVLO record come from the script's own block.

    ``run_uvlo_trip.py``'s ``# decision record 0001 Decision 4/5 targets.``
    block is the named home for DR-0001's ratified numbers, but the
    paragraph that opens each record's results section is the copy that
    becomes append-only evidence: a hand-typed copy of ``3.6V`` / ``3.9V`` /
    ``300mV`` / ``500ns`` in it would let an amendment to DR-0001 move the
    grading without moving the prose that *states* what was graded.

    The paragraph is rendered from those constants (``_dr0001_targets_prose()``,
    the function ``build_record`` calls), and the byte comparison is the
    check that the rendering equals, byte for byte, what the committed
    record already says. That equality is the whole test the
    issue asks for: wiring the constants up must not reword cited evidence by
    so much as a character.

    The class's other check edits each target on the runner and renders
    again -- read off the record ``SyntheticUvloRecord`` renders, through
    ``_targets_paragraph``, which requires it exactly once -- rather than
    reading the paragraph's source for a re-typed figure, which an ordinary
    type annotation would fail while the rendered paragraph is unchanged;
    and rather than off the private renderer, which a ``build_record`` that
    stops inserting the paragraph into its results section would satisfy.

    Pinned against the **newest** committed record rather than all of them: if
    DR-0001 is ever amended, the constants change, a fresh run supersedes, and
    the newest record is again what the script renders -- while the superseded
    records correctly keep stating the figures they were measured against.
    """

    @staticmethod
    def _newest_record() -> pathlib.Path:
        """The newest record git tracks under ``records/``, as a working-tree path.

        Taken off the index (``_tracked_files``) rather than globbed off the
        working directory, so a draft record a fresh local sweep drops
        untracked beside the committed one is not a fixture; one staged is,
        and is what this returns. Record filenames are
        ``<UTC stamp>-<sha>.md``, so lexicographic order is chronological
        order (sim/README.md's record-ID convention).
        """
        records = _tracked_files(UVLO_RECORDS, ".md")
        if not records:
            raise AssertionError(f"no committed record under {UVLO_RECORDS}")
        return records[-1]

    def test_prose_matches_the_newest_committed_record_byte_for_byte(self) -> None:
        record = self._newest_record()
        committed = self._targets_paragraph(record.read_text())
        body, _ = self._render()
        self.assertEqual(
            self._targets_paragraph(body),
            committed,
            "run_uvlo_trip.py no longer renders the DR-0001 Decision 4/5 paragraph "
            f"into its record as {record.name} states it. Either the rendering "
            "regressed (fix the f-string -- the committed record is cited, "
            "append-only evidence and does not move), or DR-0001 itself was "
            "amended, in which case the new figures belong in the constants, the "
            "claim must be re-run, and the superseding record is what this pins "
            "against.",
        )

    def test_editing_a_target_moves_only_its_own_phrases(self) -> None:
        """Each ratified figure in the paragraph is read off its constant.

        Guards the direction the byte comparison cannot: an edit that re-typed
        ``3.9V`` back into the paragraph would still equal the committed record
        today, and would still be a second source of truth. So each target is
        changed on the runner and the paragraph rendered again: the change
        must move every phrase stating that figure -- the response limit is
        stated twice -- and nothing else. Checked by output: the paragraph's
        source is never read, so the renderer may carry an annotation or any
        other spelling that renders the same text.

        Each phrase is derived from the runner's value, so the test follows a
        later ratified amendment without an edit. The typical falling trip is
        ``UvloTypicalFallingTripHasOneDefinition``'s: the runner binds it from
        ``harness/uvlo_limits.py`` at import.
        """
        s = self.script
        body, _ = self._render()
        committed = self._targets_paragraph(body)
        falling_lo, falling_hi = s.FALLING_RANGE
        rising_lo, rising_hi = s.RISING_RANGE

        def volts(value: float) -> str:
            return f"{value:g}V"

        def millivolts(value: float) -> str:
            return f"{value * 1e3:g}mV"

        def nanoseconds(value: float) -> str:
            return f"{value * 1e9:g}ns"

        def corner_range(bounds: tuple[float, float]) -> str:
            low, high = bounds
            return f"{low:g}-{high:g}V"

        range_label = "worst-case corner range "
        edits = (
            ("RISING_TYP", s.RISING_TYP + 0.1, volts, "rising typ "),
            ("HYST_TYP", s.HYST_TYP + 0.1, millivolts, "hysteresis typ "),
            ("FALLING_RANGE", (falling_lo + 0.1, falling_hi), corner_range, range_label),
            ("FALLING_RANGE", (falling_lo, falling_hi + 0.1), corner_range, range_label),
            ("RISING_RANGE", (rising_lo + 0.1, rising_hi), corner_range, range_label),
            ("RISING_RANGE", (rising_lo, rising_hi + 0.1), corner_range, range_label),
            (
                "RESPONSE_MAX_S",
                s.RESPONSE_MAX_S + 100e-9,
                nanoseconds,
                "response time < ",
                "response time is under ",
            ),
        )
        for name, patched, figure, *labels in edits:
            original = getattr(s, name)
            old, new = figure(original), figure(patched)
            with self.subTest(target=name, original=original, patched=patched):
                expected = committed
                for label in labels:
                    self.assertEqual(committed.count(label + old), 1, label + old)
                    expected = expected.replace(label + old, label + new)
                with mock.patch.object(s, name, patched):
                    moved_body, _ = self._render()
                    self.assertEqual(
                        self._targets_paragraph(moved_body),
                        expected,
                        f"editing {name} from {original!r} to {patched!r} did not move "
                        f"{[label + old for label in labels]} to {new} and nothing else: "
                        "a figure left behind is re-typed in the paragraph instead of "
                        "read off the constant",
                    )


class UvloRecordStatesThisRunsVerdict(SyntheticUvloRecord):
    """The UVLO trip record's closing verdict is computed from this run's rows.

    A ``build_record`` that ended every record with the original campaign's
    interpretation -- a "Finding" paragraph naming a slow/cold false-trip
    risk, and an ``Overall`` line deferring to decision record 0018 for "the
    honest disposition of the failing corners" -- whether the run had
    measured 4/15 or 15/15 passing corners would let a record whose fifteen
    corners all passed still announce a finding its own table did not
    contain.

    That interpretation is decision record 0018's, about record
    ``20260826-013053-6299c36``; the generator only cites it as history and
    states the status and count it computed. The two renders are every corner
    at 3.6 V falling / 3.9 V rising / 0.3 V hysteresis / 150 ns, then the same
    with only the slow/cold (``ss_-40c``) rising voltage raised to the
    original campaign's 5.115 V -- both off ``SyntheticUvloRecord``, whose
    ``rising_v_by_corner`` is that slow/cold override.
    """

    ANALYSIS = "spec/decision-records/0018-uvlo-comparator-pvt-measurement.md"
    ANALYSIS_LINK = "../../../" + ANALYSIS
    ORIGINAL_RECORD = (
        "sim/uvlo-trip-verification/records/20260826-013053-6299c36.md"
    )
    SLOW_COLD = ("ss", -40.0)
    ORIGINAL_FINDING = (
        ANALYSIS,
        ORIGINAL_RECORD,
        "slow/cold",
        "5.115",
        "false-trip",
        "low-line",
    )

    @staticmethod
    def _corner_row(body: str, corner_id: str) -> list[str]:
        (row,) = [
            line for line in body.splitlines() if line.startswith(f"| `{corner_id}` |")
        ]
        return [cell.strip() for cell in row.strip("|").split("|")]

    def test_uniform_passing_corners_render_15_of_15(self) -> None:
        body, verdicts = self._render()
        self.assertEqual(len(verdicts), 15)
        self.assertEqual({v["overall"] for v in verdicts.values()}, {"PASS"})
        self.assertIn("**15/15 corners PASS**", body)
        self.assertIn(
            "- **Overall: PASS** (15/15 corners pass all three checks)", body
        )

    def test_slow_cold_rising_threshold_fails_that_rows_rising_verdict(self) -> None:
        body, verdicts = self._render({self.SLOW_COLD: 5.115})
        self.assertEqual(
            verdicts[self.SLOW_COLD],
            {"falling": "PASS", "rising": "FAIL", "response": "PASS", "overall": "FAIL"},
        )
        self.assertEqual(sum(v["overall"] == "PASS" for v in verdicts.values()), 14)
        row = self._corner_row(body, "ss_-40c_nosupply")
        self.assertEqual(row[2], "5.1150")
        self.assertEqual(row[5:], ["PASS", "FAIL", "PASS", "FAIL"])
        self.assertIn("**14/15 corners PASS**", body)
        self.assertIn(
            "- **Overall: FAIL** (14/15 corners pass all three checks)", body
        )

    def test_the_original_finding_is_only_cited_as_history(self) -> None:
        for case, rising_v_by_corner in (
            ("all corners pass", None),
            ("slow/cold rising at 5.115 V", {self.SLOW_COLD: 5.115}),
        ):
            with self.subTest(case=case):
                body, _ = self._render(rising_v_by_corner)
                self.assertNotIn("Finding (recorded honestly", body)
                # A real Markdown link whose destination resolves from the
                # records/ directory the report is written into.
                self.assertIn(f"]({self.ANALYSIS_LINK})", body)
                records_dir = pathlib.PurePosixPath(
                    "sim/uvlo-trip-verification/records"
                )
                self.assertEqual(
                    pathlib.PurePosixPath(
                        os.path.normpath(records_dir / self.ANALYSIS_LINK)
                    ),
                    pathlib.PurePosixPath(self.ANALYSIS),
                )
                self.assertIn(self.ORIGINAL_RECORD, body)
                prose = (line for line in body.splitlines() if not line.startswith("|"))
                cited = [
                    line
                    for line in prose
                    if any(token in line for token in self.ORIGINAL_FINDING)
                ]
                for line in cited:
                    self.assertIn("historical", line.lower(), line)


class UvloDecksAndRecordReuseTheHarnessReltol(SyntheticUvloRecord):
    """The UVLO trip decks and their record run and disclose one ``reltol``.

    ``run_uvlo_trip.py`` stages two transient decks per corner (hysteresis,
    response) through ``_run_corner``, and ``build_record`` discloses the
    tolerance. Both read ``runner.DEFAULT_TRAN_RELTOL`` and
    ``runner.RELTOL_SOURCE_DEFAULT`` at call time: the script bypasses
    ``runner.compose_deck`` and has no ``tb.json`` deck for ``effective_reltol``
    to consult, so a re-typed ``.options reltol=1e-4`` would leave these
    measurements on the old setting after a change to
    ``runner.DEFAULT_TRAN_RELTOL``, and updating only the deck would leave the
    record describing a setting that did not run.

    The equality check is against the **newest committed record**, as
    ``UvloRecordProseRendersTheRatifiedTargets`` does: wiring the constants
    up must not reword cited, append-only evidence by so much as a character.
    The record is ``SyntheticUvloRecord``'s, rendered over the passing grid
    the verdict and target classes use.

    The decks' option cards are collected as whole lines and compared against
    the one literal the script writes -- no card parsing: a comment
    documenting the default, or a line merely mentioning ``reltol``, can never
    equal the card.
    """

    LINE_PREFIX = "  - Transient tolerance: reltol="
    MOVED_VALUE = "2e-4"
    MOVED_SOURCE = "moved default (test)"

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        # The load above put sim/ on sys.path; stdlib-only like the script.
        from harness import runner as harness_runner

        cls.runner = harness_runner

    @staticmethod
    def _card_count(deck: str, card: str) -> int:
        """How many physical lines of ``deck``, stripped, equal ``card``.

        Nothing is parsed: a card is the line as written, so prose that
        mentions the setting or a different option card is not counted.
        """
        return sum(1 for line in deck.splitlines() if line.strip() == card)

    def _staged_decks(self) -> dict[str, str]:
        """Both decks ``_run_corner`` stages, read before the simulator call."""
        decks: dict[str, str] = {}

        def fake_run_ngspice(work, deck_name, label):
            decks[pathlib.Path(deck_name).stem] = (work / deck_name).read_text(
                encoding="utf-8"
            )
            return ""

        pdk = SimpleNamespace(
            design_include="/pdk/design.ngspice",
            model_lib="/pdk/sm141064.ngspice",
        )
        with mock.patch.object(self.script, "_run_ngspice", fake_run_ngspice):
            dut = _committed_uvlo_dut()
            for tag, deck in (
                ("hysteresis", self.script._hysteresis_deck(dut)),
                ("response", self.script._response_deck(dut)),
            ):
                self.script._run_corner(deck, pdk, "typical", 27.0, tag)
        return decks

    def _tolerance_line(self, body: str) -> str:
        lines = [
            line for line in body.splitlines() if line.startswith(self.LINE_PREFIX)
        ]
        self.assertEqual(len(lines), 1, body)
        return lines[0]

    def _assert_convention(
        self, decks: dict[str, str], body: str, value: str, source: str
    ) -> None:
        """Each deck carries the tolerance card exactly once; the record agrees."""
        card = f".options reltol={value}"
        self.assertEqual(
            {tag: self._card_count(deck, card) for tag, deck in decks.items()},
            {"hysteresis": 1, "response": 1},
        )
        self.assertEqual(
            self._tolerance_line(body),
            f"{self.LINE_PREFIX}{value} ({source}, applied by hand -- see module "
            "docstring)",
        )

    def test_both_decks_and_the_record_carry_the_harness_default(self) -> None:
        body, _ = self._render()
        self._assert_convention(
            self._staged_decks(),
            body,
            self.runner.DEFAULT_TRAN_RELTOL,
            self.runner.RELTOL_SOURCE_DEFAULT,
        )

    def test_the_record_line_matches_the_newest_committed_record(self) -> None:
        record = UvloRecordProseRendersTheRatifiedTargets._newest_record()
        committed = [
            line
            for line in record.read_text().splitlines()
            if line.startswith(self.LINE_PREFIX)
        ]
        body, _ = self._render()
        self.assertEqual(
            committed,
            [self._tolerance_line(body)],
            f"run_uvlo_trip.py no longer renders the transient-tolerance line as "
            f"{record.name} states it. Either the rendering regressed (fix the "
            "f-string -- the committed record is cited, append-only evidence and "
            "does not move), or the harness default itself moved, in which case "
            "the claim must be re-run and the superseding record is what this "
            "pins against.",
        )

    def test_moving_the_canonical_default_moves_decks_and_record(self) -> None:
        with mock.patch.object(
            self.runner, "DEFAULT_TRAN_RELTOL", self.MOVED_VALUE
        ), mock.patch.object(self.runner, "RELTOL_SOURCE_DEFAULT", self.MOVED_SOURCE):
            body, _ = self._render()
            self._assert_convention(
                self._staged_decks(), body, self.MOVED_VALUE, self.MOVED_SOURCE
            )

    def test_the_card_is_counted_as_a_whole_stripped_line(self) -> None:
        """Only a line equal to the card counts.

        Prose mentioning ``reltol`` and unrelated option cards neither count
        nor hide a missing or duplicated tolerance card.
        """
        card = ".options reltol=1e-4"
        for case, lines, expected in (
            ("the card alone", [card], 1),
            ("indented card", [f"  {card}  "], 1),
            (
                "a comment documenting the default",
                [card, "* reltol=1e-4 is the default"],
                1,
            ),
            ("the card only in a comment", [f"* {card}"], 0),
            ("an unrelated option card", [card, ".options method=gear"], 1),
            ("a wrong literal", [".options reltol=1e-3"], 0),
            ("an exact duplicate", [card, card], 2),
            ("a second conflicting card", [card, ".options reltol=1e-3"], 1),
            ("a setting sharing its card", [".options abstol=1e-9 reltol=1e-4"], 0),
        ):
            with self.subTest(case=case):
                self.assertEqual(self._card_count("\n".join(lines), card), expected)


class UvloStimulusWaveformsHaveOneDefinition(SyntheticUvloRecord):
    """The standalone UVLO decks and their record state one set of waveforms.

    The triangle's peak and per-edge duration are ``RAMP_PEAK_V`` and
    ``RAMP_EDGE_S``, read by the ``_hysteresis_deck`` PWL card, the comment
    above it and every line of ``build_record`` that states them, and the
    record's response edge is derived from the same two timestamps as the
    deck comment -- a figure typed per copy would take a separate prose edit
    per copy to keep the record true, and a step endpoint moved from 501 ns
    to 502 ns would give a 2 ns edge in the deck and a record that still said
    1 ns.

    What stands today: the default decks are pinned as literals (no committed
    artifact holds a standalone deck), and the record's extraction-method and
    supply lines render byte for byte as the newest committed record states
    them. The behavioural half is what those bytes cannot show: each of the
    four stimulus settings is changed on the runner and both decks and the
    record are rendered again. Every phrase stating that setting's figure
    moves, and nothing else in the three renderings does. The response
    hold's end is not a setting of the runner's: it is
    ``harness/uvlo_transient.py``'s ``RESPONSE_STOP_S``, the number that
    module also formats into ``tran`` arguments, and ``_phrases`` reads it
    from there; the edit of that stop is
    ``UvloTransientArgumentsHaveOneDefinition``'s, and the four settings here
    stay the runner's own. The hysteresis deck's ``tran`` line is the shared
    formatter's -- ``uvlo_transient.trip_tran_args`` given the triangle's
    end -- so its stop is the shared stop (``TRIP_STOP_S``) or the ramp's
    end, whichever is later, and ``_phrases`` reads the shared step and stop
    for that line; a ramp ending before, at and after the stop is read off
    the deck at the committed step and stop and at an edited pair.
    """

    EXTRACTION_PREFIX = "- **Extraction method**: "
    SUPPLY_PREFIX = "  - Supply: "
    COMMITTED_STIMULI = {
        "hysteresis": (
            "* Triangle-wave VDD_DRV ramp: 0V -> 6V over 20us, then back to 0V\n"
            "* over another 20us -- quasi-static relative to the comparator's own\n"
            "* bandwidth (see module docstring for why a transient ramp, not a\n"
            "* .dc sweep).\n"
            "vsup VDD_DRV 0 pwl(0 0 20u 6 40u 0)\n"
        ),
        "response": (
            "* Fast VDD_DRV step: 6.0V (released at every measured\n"
            "* corner) held until 500ns, then a 1ns edge down to\n"
            "* 1.8V (locked out at every measured corner) -- decision\n"
            "* record 0001 Decision 5's <500ns response-time target.\n"
            "vsup VDD_DRV 0 pwl(0 6 5e-07 6 5.01e-07 1.8 2e-06 1.8)\n"
        ),
    }
    SETTINGS = ("RAMP_PEAK_V", "RAMP_EDGE_S", "STEP_EDGE_START_S", "STEP_EDGE_END_S")

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.transient = _load_harness_uvlo_transient()

    @staticmethod
    def _line(text: str, prefix: str) -> str:
        """The one line of ``text`` that starts with ``prefix``."""
        (line,) = [line for line in text.splitlines() if line.startswith(prefix)]
        return line

    def test_default_decks_keep_their_stimulus_bytes(self) -> None:
        """The comment and ``vsup`` card each deck stages at the default settings."""
        sites = self._sites()
        for tag, stimulus in self.COMMITTED_STIMULI.items():
            with self.subTest(deck=tag):
                deck = sites[f"{tag} deck"]
                self.assertEqual(
                    deck[: len(stimulus)],
                    stimulus,
                    f"the default {tag} deck no longer opens with the stimulus it has "
                    "always staged; rendering the waveform from settings must leave "
                    "the deck as it was at those settings",
                )

    def test_the_record_lines_match_the_newest_committed_record(self) -> None:
        record = UvloRecordProseRendersTheRatifiedTargets._newest_record()
        committed = record.read_text()
        body, _ = self._render()
        for prefix in (self.EXTRACTION_PREFIX, self.SUPPLY_PREFIX):
            with self.subTest(line=prefix.strip()):
                self.assertEqual(
                    self._line(body, prefix),
                    self._line(committed, prefix),
                    f"run_uvlo_trip.py no longer renders this line as {record.name} "
                    "states it. Either the rendering regressed (fix the f-string -- "
                    "the committed record is cited, append-only evidence and does not "
                    "move), or the stimulus itself moved, in which case the claim must "
                    "be re-run and the superseding record is what this pins against.",
                )

    def _phrases(self, **settings) -> dict[str, tuple[str, ...]]:
        """Every phrase in the three renderings that states a waveform figure,
        rendered at ``settings`` -- the runner's four stimulus constants, with
        the shared trip step and stop and the response stop as committed."""
        peak, edge_s, start_s, end_s = (settings[name] for name in self.SETTINGS)
        edge_us = edge_s * 1e6
        edge_ns = (end_s - start_s) * 1e9
        high = self.script.STEP_HIGH_V
        low = self.script.STEP_LOW_V
        stop = self.transient.RESPONSE_STOP_S
        step_ns = self.transient.TRIP_STEP_S * 1e9
        window_us = self.transient.TRIP_STOP_S * 1e6
        return {
            "hysteresis deck": (
                f"* Triangle-wave VDD_DRV ramp: 0V -> {peak:g}V over {edge_us:g}us, "
                f"then back to 0V\n* over another {edge_us:g}us -- quasi-static",
                f"vsup VDD_DRV 0 pwl(0 0 {edge_us:g}u {peak:g} {2 * edge_us:g}u 0)\n",
                f"tran {step_ns:g}n {max(window_us, 2 * edge_us):g}u\n",
            ),
            "response deck": (
                f"* corner) held until {start_s * 1e9:g}ns, then a {edge_ns:g}ns edge "
                "down to\n",
                f"vsup VDD_DRV 0 pwl(0 {high:g} {start_s:g} {high:g} {end_s:g} "
                f"{low:g} {stop:g} {low:g})\n",
            ),
            "record": (
                f"ramp of VDD_DRV (0V -> {peak:g}V over {edge_us:g}us, then back to "
                f"0V over another {edge_us:g}us;",
                f"** (0V -> {peak:g}V internal transient ramp per corner point)",
                f"V -> {low:g}V at {start_s * 1e9:g}ns)",
                f"a fast ({edge_ns:g}ns) VDD_DRV step",
            ),
        }

    def test_editing_a_stimulus_setting_moves_every_line_that_states_it(self) -> None:
        s = self.script
        defaults = {name: getattr(s, name) for name in self.SETTINGS}
        moved = {
            "RAMP_PEAK_V": defaults["RAMP_PEAK_V"] + 1.0,
            "RAMP_EDGE_S": defaults["RAMP_EDGE_S"] * 1.5,
            "STEP_EDGE_START_S": defaults["STEP_EDGE_START_S"] - 1e-9,
            "STEP_EDGE_END_S": defaults["STEP_EDGE_END_S"] + 1e-9,
        }
        committed = self._sites()
        committed_phrases = self._phrases(**defaults)
        for name, value in moved.items():
            with self.subTest(setting=name, patched=value):
                moved_phrases = self._phrases(**{**defaults, name: value})
                self.assertNotEqual(moved_phrases, committed_phrases)
                with mock.patch.object(s, name, value):
                    rendered = self._sites()
                for site, committed_site in committed.items():
                    expected = committed_site
                    for old, new in zip(committed_phrases[site], moved_phrases[site]):
                        self.assertEqual(
                            committed_site.count(old), 1, f"{site}: {old!r}"
                        )
                        expected = expected.replace(old, new)
                    self.assertEqual(
                        rendered[site],
                        expected,
                        f"editing {name} did not move every phrase stating it in the "
                        f"{site}, and nothing else",
                    )

    def test_ramp_extends_only_the_shared_stop_it_outlasts(self) -> None:
        """The runner hands the shared formatter its triangle's end, and the
        formatter keeps the shared stop for a ramp ending before it or at it
        and moves the stop alone for one that outlasts it -- at the committed
        10 ns / 40 us, and with the shared step and stop edited to 12 ns /
        50 us."""
        for step_s, stop_s, cases in (
            (10e-9, 40e-6, ((10e-6, "10n 40u"), (20e-6, "10n 40u"), (30e-6, "10n 60u"))),
            (
                12e-9,
                50e-6,
                ((15e-6, "12n 50u"), (20e-6, "12n 50u"), (25e-6, "12n 50u"), (30e-6, "12n 60u")),
            ),
        ):
            with mock.patch.multiple(self.transient, TRIP_STEP_S=step_s, TRIP_STOP_S=stop_s):
                for edge_s, expected in cases:
                    with self.subTest(step_s=step_s, stop_s=stop_s, edge_s=edge_s):
                        with mock.patch.object(self.script, "RAMP_EDGE_S", edge_s):
                            deck = self.script._hysteresis_deck(_committed_uvlo_dut())
                            self.assertEqual(self._line(deck, "tran "), f"tran {expected}")


class UvloOutLoadHasOneDefinition(SyntheticUvloRecord):
    """The standalone UVLO decks and their record state one OUT load.

    ``OUT_PULLUP`` / ``OUT_LOAD_CAP``, spelled as their ``rpu`` and ``cload``
    cards state them, are read by the deck and by ``build_record``'s
    extraction-method line alike: a value typed into each would let editing
    the deck move the load the run used and leave the append-only record
    describing the old one.

    What stands: the boundary-condition block each deck stages -- its comment
    and the two cards in order -- is pinned as a literal, once and directly
    before the DUT, in both decks (no committed artifact holds a standalone
    deck), and the record's extraction-method line renders byte for byte as
    the newest committed record states it -- the comparison
    ``UvloStimulusWaveformsHaveOneDefinition`` already makes for that line.
    The behavioural half is what those bytes cannot show: each value is
    changed on the runner and both decks and the record are rendered again.
    The card stating it moves in each deck and the phrase stating it in the
    record -- the other value's card and phrase stay -- and nothing else in
    the three renderings does.

    Each default deck's layout -- the load block, the DUT once and the
    ``.control`` block, contiguous in that order -- is read off one rendering
    of that deck, against the whole load-block literal.
    """

    LOAD_BLOCK = (
        "* Minimal OUT boundary condition (see testbench/uvlo_trip_tb.spice's\n"
        "* header for why): a weak attempt to hold OUT high, plus a small\n"
        "* gate-load-scale capacitance.\n"
        "rpu VDD_DRV OUT 100k\n"
        "cload OUT GND_DRV 6f\n"
    )
    # Per setting: the phrase stating it in each deck and in the record, as
    # the template its value fills.
    PHRASES = {
        "OUT_PULLUP": {"deck": "rpu VDD_DRV OUT {}\n", "record": "with a weak ({}) pull-up"},
        "OUT_LOAD_CAP": {"deck": "cload OUT GND_DRV {}\n", "record": "a small ({}F) load "},
    }
    MOVED = {"OUT_PULLUP": "120k", "OUT_LOAD_CAP": "8f"}

    def test_default_decks_stage_the_load_block_then_the_dut_then_the_control_block(self) -> None:
        """The comment and the two cards, in order, once each and directly
        before the DUT; the DUT once, directly before the ``.control`` block."""
        dut = _committed_uvlo_dut()
        for tag, deck in (
            ("hysteresis", self.script._hysteresis_deck(dut)),
            ("response", self.script._response_deck(dut)),
        ):
            with self.subTest(deck=tag):
                self.assertEqual(deck.count(self.LOAD_BLOCK), 1, deck)
                self.assertEqual(deck.count(dut), 1, deck)
                self.assertEqual(
                    deck.count(self.LOAD_BLOCK + dut + "\n.control\n"),
                    1,
                    "the OUT boundary condition, the DUT and the .control block "
                    "no longer sit contiguous, in that order",
                )

    def _phrases(self, setting: str, value: str) -> dict[str, str]:
        """The phrase in each rendering that states ``setting`` at ``value``."""
        templates = self.PHRASES[setting]
        return {
            "hysteresis deck": templates["deck"].format(value),
            "response deck": templates["deck"].format(value),
            "record": templates["record"].format(value),
        }

    def test_editing_a_load_value_moves_its_cards_and_its_record_phrase(self) -> None:
        s = self.script
        committed = self._sites()
        for setting, value in self.MOVED.items():
            with self.subTest(setting=setting, patched=value):
                old = self._phrases(setting, getattr(s, setting))
                new = self._phrases(setting, value)
                self.assertNotEqual(old, new)
                with mock.patch.object(s, setting, value):
                    rendered = self._sites()
                for site, committed_site in committed.items():
                    self.assertEqual(committed_site.count(old[site]), 1, f"{site}: {old[site]!r}")
                    self.assertEqual(
                        rendered[site],
                        committed_site.replace(old[site], new[site]),
                        f"editing {setting} did not move exactly the phrase stating it in "
                        f"the {site}, and nothing else",
                    )


class UvloDecksAreRenderedFromOneDutRead(unittest.TestCase):
    """The standalone UVLO decks are rendered from a DUT text handed to them.

    ``_deck`` splices the ``dut`` text it is given, and ``main`` captures
    that text once, before the first corner, rather than each render reading
    ``design/netlist/uvlo.spice`` itself -- once per leg, 30 times a sweep --
    and the campaign copying the live file into the record's snapshot after
    the grid.

    What stands: ``_dut_text`` of the committed netlist's bytes is exactly
    what ``Path.read_text`` made of them, so the body each deck renders for
    the committed DUT is byte for byte the one the per-leg reads staged --
    for CRLF and CR line endings too -- and a deck's whole dependence on the
    DUT is that splice, so rendering from another DUT moves exactly it and
    nothing else. The DUT's place in the deck -- once, between the OUT
    boundary condition and the ``.control`` block -- is
    ``UvloOutLoadHasOneDefinition``'s layout check. The sweep-level
    consequence -- an edit after the first leg reaching neither a deck nor
    the snapshot -- is ``UvloRunnerFreezesOneDutTests`` in
    ``test_harness_campaign.py``.
    """

    @classmethod
    def setUpClass(cls) -> None:
        cls.script = _load_run_uvlo_trip()
        cls.dut = _committed_uvlo_dut()

    def test_dut_text_is_what_read_text_made_of_the_same_bytes(self) -> None:
        self.assertEqual(self.script._dut_text(self.script.DUT.read_bytes()), self.dut)
        for raw in (
            b"* crlf\n.subckt a\r\nr1 1 0 1k\r\n.ends a\r\n",
            b"* lone cr\n.subckt a\r\nr1 1 0 1k\rends a\n",
            b"* nothing to normalize\n.subckt a\n.ends a\n",
        ):
            with self.subTest(raw=raw), tempfile.TemporaryDirectory() as tmp:
                path = pathlib.Path(tmp) / "uvlo.spice"
                path.write_bytes(raw)
                self.assertNotIn("\r", self.script._dut_text(raw))
                self.assertEqual(
                    self.script._dut_text(raw), path.read_text(encoding="utf-8")
                )

    def test_the_dut_splice_is_a_deck_s_only_dependence_on_the_dut(self) -> None:
        """Rendering from another DUT moves exactly the splice: the committed
        file on disk is not consulted for either rendering."""
        other = ".subckt scratch_uvlo_for_test\n.ends scratch_uvlo_for_test\n"
        self.assertNotIn(other, self.dut)
        for tag, render in (
            ("hysteresis", self.script._hysteresis_deck),
            ("response", self.script._response_deck),
        ):
            with self.subTest(deck=tag):
                committed = render(self.dut)
                self.assertEqual(committed.count(self.dut), 1)
                self.assertEqual(render(other), committed.replace(self.dut, other))


class UvloPrintOrderIsSharedWithTheLogParser(unittest.TestCase):
    """The standalone UVLO decks' ``print`` blocks and their parser share one
    definition of each block's vectors.

    Each block's vectors are one tuple -- ``HYSTERESIS_RAMP_VECTORS``,
    ``HYSTERESIS_STATE_VECTORS``, ``RESPONSE_VECTORS`` -- and the deck renders
    its command from it while the parser derives the lookup header from the
    same tuple (ngspice's leading ``time`` column, then the vectors lowercased)
    and reads the columns it needs by name through ``script_helpers.column``:
    with ``print`` commands and ``_merged_series`` lookup keys typed by hand
    and the voltages taken out of each row by position (``r[1]``, ``r[3]``),
    reordering a block for diagnostics would take a matching lookup-key and
    index edit, and a missed one would reach the standalone campaign as a
    ``KeyError`` when it extracted the live corner output.

    What stands: the default decks still stage the print bytes they always
    did, and the committed evidence still parses -- across the fifteen
    committed corner logs the ``Index`` headers are exactly the three the
    tuples derive, and re-extracting each paginated log reproduces its row of
    the newest committed record's table. The behavioural half is what those
    bytes cannot show: with each tuple reversed, each deck's print commands
    move and nothing else in the deck does, and a log printed in the new order
    -- refused with a ``KeyError`` at the committed order -- measures exactly
    what the committed log does.
    """

    PRINTS = {
        "hysteresis": (
            "print v(VDD_DRV) v(ndiv) v(nref)\n"
            "print v(lockout) v(uvlo_ok) v(OUT)\n"
        ),
        "response": "print v(VDD_DRV) v(lockout) v(OUT)\n",
    }
    REVERSED_PRINTS = {
        "hysteresis": (
            "print v(nref) v(ndiv) v(VDD_DRV)\n"
            "print v(OUT) v(uvlo_ok) v(lockout)\n"
        ),
        "response": "print v(OUT) v(lockout) v(VDD_DRV)\n",
    }
    BLOCKS = ("HYSTERESIS_RAMP_VECTORS", "HYSTERESIS_STATE_VECTORS", "RESPONSE_VECTORS")

    @classmethod
    def setUpClass(cls) -> None:
        cls.script = _load_run_uvlo_trip()
        cls.dut = _committed_uvlo_dut()

    def _decks(self) -> dict[str, str]:
        return {
            "hysteresis": self.script._hysteresis_deck(self.dut),
            "response": self.script._response_deck(self.dut),
        }

    @staticmethod
    def _legs(text: str) -> tuple[str, str]:
        """A corner log split into the two legs ``_run_point`` concatenated."""
        hysteresis, _, response = text.partition("\n\n==== response-time (step) deck ====\n")
        return hysteresis.removeprefix("==== hysteresis (triangle-wave) deck ====\n"), response

    @staticmethod
    def _committed_table(record: pathlib.Path) -> dict[str, list[str]]:
        """The record's per-corner table rows: corner id -> its cells."""
        table = {}
        for line in record.read_text().splitlines():
            cells = [cell.strip() for cell in line.split("|")[1:-1]]
            if cells and cells[0].startswith("`") and cells[0].endswith("`"):
                table[cells[0].strip("`")] = cells[1:]
        return table

    def _reprinted(self, log: str, *blocks: tuple[str, ...]) -> str:
        """``log`` as ngspice prints it once each of its tables' ``print``
        commands lists its block's vectors in that order: ``time`` stays the
        leading column, the rest follow the block. A block must name the
        table's own vectors, or the log is not that block's output."""
        out: list[str] = []
        pending = iter(blocks)
        order: list[int] | None = None
        for line in log.splitlines():
            parts = line.split()
            if parts[:1] == ["Index"]:
                header = parts[1:]
                want = ("time", *(f"v({name.lower()})" for name in next(pending)))
                self.assertEqual(sorted(want), sorted(header))
                order = [header.index(name) for name in want]
                out.append("Index   " + "   ".join(want))
            elif order is not None and parts and parts[0].isdigit():
                values = parts[1:]
                out.append(parts[0] + "\t" + "\t".join(values[i] for i in order))
            else:
                out.append(line)
        return "\n".join(out) + "\n"

    def test_default_decks_keep_their_print_bytes(self) -> None:
        """Each deck still closes its control block with the commands it has
        always staged -- diagnostic vectors (``ndiv``, ``nref``, ``uvlo_ok``)
        and the committed spellings included."""
        for tag, deck in self._decks().items():
            with self.subTest(deck=tag):
                tail = self.PRINTS[tag] + "quit\n.endc\n"
                self.assertTrue(deck.endswith(tail), deck[-len(tail) :])

    def test_the_committed_corner_logs_parse_to_the_committed_record(self) -> None:
        """The tuples derive the committed logs' headers, and each committed
        log -- its tables paginated into repeated-header chunks -- still
        extracts the row its record states."""
        record = UvloRecordProseRendersTheRatifiedTargets._newest_record()
        table = self._committed_table(record)
        logs = _tracked_files(UVLO_RECORDS.parent / "corners" / record.stem, ".log")
        self.assertEqual([log.stem for log in logs], sorted(table))
        headers = set()
        for log in logs:
            with self.subTest(corner=log.stem):
                text = log.read_text()
                headers.update(
                    tuple(line.split()[1:])
                    for line in text.splitlines()
                    if line.startswith("Index")
                )
                hysteresis, response = self._legs(text)
                trips = self.script.extract_hysteresis(hysteresis)
                delay = self.script.extract_response(response, trips["falling_v"])["response_s"]
                self.assertEqual(
                    [
                        self.script.fixed(trips["falling_v"]),
                        self.script.fixed(trips["rising_v"]),
                        self.script.fixed(trips["hysteresis_v"]),
                        self.script.fixed(None if delay is None else delay * 1e9, 1),
                    ],
                    table[log.stem][:4],
                )
        self.assertEqual(
            headers,
            {self.script._table_header(getattr(self.script, name)) for name in self.BLOCKS},
        )

    def test_hysteresis_extraction_still_requires_matching_time_axes(self) -> None:
        """The check between the two hysteresis blocks reads each block's own
        ``time`` column: a state table one sample short is still refused."""
        lines = UvloMeasurementLevelsHaveOneDefinition._hysteresis_log().splitlines()
        del lines[-1]
        with self.assertRaisesRegex(RuntimeError, "mismatched time axes"):
            self.script.extract_hysteresis("\n".join(lines) + "\n")

    def test_reversing_a_block_moves_its_print_commands_and_its_parser_together(self) -> None:
        """One edit per block: the deck's print commands and the parser's
        lookup follow the tuple, nothing else in the deck moves, and a log
        printed in the new order measures what the committed order does."""
        levels = UvloMeasurementLevelsHaveOneDefinition
        out_low = _load_harness_uvlo_levels().OUT_LOW_V
        log, resp_log = levels._hysteresis_log(), levels._response_log()
        committed = self.script.extract_hysteresis(log)
        committed_resp = self.script.extract_response(resp_log, committed["falling_v"])
        reversed_blocks = {
            name: tuple(reversed(getattr(self.script, name))) for name in self.BLOCKS
        }
        moved_log = self._reprinted(
            log,
            reversed_blocks["HYSTERESIS_RAMP_VECTORS"],
            reversed_blocks["HYSTERESIS_STATE_VECTORS"],
        )
        moved_resp_log = self._reprinted(resp_log, reversed_blocks["RESPONSE_VECTORS"])
        # The reordered output is a different table at the committed order.
        with self.assertRaises(KeyError):
            self.script.extract_hysteresis(moved_log)
        with self.assertRaises(KeyError):
            self.script.extract_response(moved_resp_log, committed["falling_v"])

        committed_decks = self._decks()
        with mock.patch.multiple(self.script, **reversed_blocks):
            for tag, deck in self._decks().items():
                with self.subTest(deck=tag):
                    self.assertEqual(committed_decks[tag].count(self.PRINTS[tag]), 1)
                    self.assertEqual(
                        deck,
                        committed_decks[tag].replace(
                            self.PRINTS[tag], self.REVERSED_PRINTS[tag]
                        ),
                    )
            moved = self.script.extract_hysteresis(moved_log)
            moved_resp = self.script.extract_response(moved_resp_log, moved["falling_v"])

        self.assertEqual(moved, committed)
        self.assertEqual(moved_resp, committed_resp)
        self.assertAlmostEqual(
            moved_resp["response_s"] * 1e9,
            levels._expected_response_ns(moved["falling_v"], out_low),
            places=6,
        )


class GuaranteedOffProbeApproachesOneHoldFromBothSides(unittest.TestCase):
    """The guaranteed-off probe is one bench whose cases, grades and windows agree.

    ``gate-driver-core-uvlo-guaranteed-off/klt/gen_requests.py`` emits two
    requests over one deck, ``body-guaranteed-off.spice``: the current full
    schematic at fast/fast, 125 C with 3.30 V logic, IN held high and the 1 nF
    reference load, the drive rail's supply history as a ``corners.params``
    case axis -- ``v_start``, the settled level a case opens at, and
    ``v_hold``, the level it is then ramped to and held. The below-window
    request holds decision record 0001 Decision 4's guaranteed-off claim
    (lockout asserted, OUT low) on every case parked under the 3.3 V window
    floor; the released control holds the opposite state at 5.0 V. ``klt``
    limits are min/max and apply to every corner of a request, which is why
    the two grades are two requests and not one.

    The byte comparison holds both requests to their committed bytes; this
    reads what the two documents and the deck say, so a deliberate re-pin
    cannot move a case, a grade or a window on its own.
    """

    # What stands today, in ``corners.params`` row order: (v_start, v_hold).
    BELOW_WINDOW_CASES = [(2.0, 2.0), (2.0, 3.2), (5.0, 3.2)]
    RELEASED_CONTROL_CASES = [(5.0, 5.0)]
    # The settled-window rows a request's grade is written on.
    STATE_ROWS = (
        "lockout_hold_min",
        "lockout_hold_max",
        "out_hold_min",
        "out_hold_max",
    )
    # The ramp crossings of the lockout level, reported alone.
    CROSSINGS = (("release_v", "FALL=1"), ("assert_v", "RISE=1"))

    @classmethod
    def setUpClass(cls) -> None:
        cls.levels = _load_harness_uvlo_levels()
        cls.limits = _load_harness_uvlo_limits()
        cls.transient = _load_harness_uvlo_transient()
        cls.gen = _load_guaranteed_off_generator()
        cls.committed = {
            name: json.loads((GUARANTEED_OFF_KLT / name).read_text())
            for name in (
                GUARANTEED_OFF_BELOW_WINDOW,
                GUARANTEED_OFF_RELEASED_CONTROL,
            )
        }
        cls.deck = (GUARANTEED_OFF_KLT / "body-guaranteed-off.spice").read_text()

    def _cases(self, name: str) -> list[tuple[float, float]]:
        params = self.committed[name]["corners"]["params"]
        return list(zip(params["v_start"], params["v_hold"]))

    def test_the_probe_hold_is_under_the_floor_and_reached_from_both_sides(
        self,
    ) -> None:
        """The below-window request parks under the 3.3 V floor only, and
        reaches its probe level from the known locked state and from the
        known released state; the released control is the 5.0 V state alone.
        Both name one process and one temperature -- the corner with the
        lowest measured standalone thresholds -- and carry no ``supply_v``:
        the drive rail is the quantity under test."""
        for name, cases in (
            (GUARANTEED_OFF_BELOW_WINDOW, self.BELOW_WINDOW_CASES),
            (GUARANTEED_OFF_RELEASED_CONTROL, self.RELEASED_CONTROL_CASES),
        ):
            corners = self.committed[name]["corners"]
            self.assertEqual(self._cases(name), cases, name)
            self.assertEqual([entry["name"] for entry in corners["process"]], ["ff"], name)
            self.assertEqual(corners["temperature_c"], [125.0], name)
            self.assertNotIn("supply_v", corners, name)
        floor = self.limits.FALLING_RANGE[0]
        below = self._cases(GUARANTEED_OFF_BELOW_WINDOW)
        for _, hold in below:
            self.assertLess(hold, floor, hold)
        probe = max(hold for _, hold in below)
        starts = sorted({start for start, hold in below if hold == probe})
        self.assertEqual(len(starts), 2, "the probe level is approached from one side only")
        self.assertLess(starts[0], probe)
        self.assertGreater(starts[1], probe)
        flat = [
            case
            for name in self.committed
            for case in self._cases(name)
            if case[0] == case[1]
        ]
        for start in starts:
            self.assertIn((start, start), flat)

    def test_the_two_requests_are_one_bench_with_opposite_grades(self) -> None:
        """Both requests run the same deck, corner, analysis and rows; only
        the four settled-window state rows differ, each carrying the grade of
        its side of the guaranteed-off claim at the ratified levels, on the
        ``uvlo`` row."""
        below = self.committed[GUARANTEED_OFF_BELOW_WINDOW]
        released = self.committed[GUARANTEED_OFF_RELEASED_CONTROL]
        for field in ("netlist", "engine", "models", "batch", "analysis", "options"):
            self.assertEqual(below[field], released[field], field)
        self.assertEqual(below["netlist"], "body-guaranteed-off.spice")
        for axis in ("process", "temperature_c"):
            self.assertEqual(below["corners"][axis], released["corners"][axis], axis)
        rows = {}
        for name, request in self.committed.items():
            names = [row["name"] for row in request["measurements"]]
            self.assertEqual(len(names), len(set(names)), name)
            rows[name] = {row["name"]: row for row in request["measurements"]}
        self.assertEqual(
            list(rows[GUARANTEED_OFF_BELOW_WINDOW]),
            list(rows[GUARANTEED_OFF_RELEASED_CONTROL]),
        )

        grades = {
            GUARANTEED_OFF_BELOW_WINDOW: {
                "lockout_hold_min": {"min": self.levels.LOCKOUT_LEVEL_V},
                "out_hold_max": {"max": self.levels.OUT_LOW_V},
            },
            GUARANTEED_OFF_RELEASED_CONTROL: {
                "lockout_hold_max": {"max": self.levels.LOCKOUT_LEVEL_V},
                "out_hold_min": {"min": 0.9 * 5.0},
            },
        }
        for name in self.committed:
            for row in self.STATE_ROWS:
                expected = grades[name].get(row)
                with self.subTest(request=name, row=row):
                    self.assertEqual(rows[name][row].get("limits"), expected)
                    self.assertEqual(
                        rows[name][row].get("spec_row"), "uvlo" if expected else None
                    )
        others = [
            name for name in rows[GUARANTEED_OFF_BELOW_WINDOW] if name not in self.STATE_ROWS
        ]
        self.assertEqual(
            {name: rows[GUARANTEED_OFF_BELOW_WINDOW][name] for name in others},
            {name: rows[GUARANTEED_OFF_RELEASED_CONTROL][name] for name in others},
        )

    def test_a_case_without_a_ramp_crossing_reports_it_as_data(self) -> None:
        """The two lockout-level crossings are reported, never graded, and a
        case whose ramp never crosses the level is ``not_reached`` data: a
        control parked on one level, or a hold that keeps the clamp's state,
        must not turn its corner into an error."""
        level = f"v(x3.lockout)={self.levels.LOCKOUT_LEVEL_V:g}"
        for name, request in self.committed.items():
            rows = {row["name"]: row for row in request["measurements"]}
            for crossing, edge in self.CROSSINGS:
                row = rows[crossing]
                with self.subTest(request=name, row=crossing):
                    self.assertEqual(
                        row["spice"],
                        f".meas tran {crossing} FIND v(VDD_DRV) WHEN {level} {edge}",
                    )
                    self.assertNotIn("limits", row)
                    self.assertEqual(row["on_unreached"], "null")
            self.assertEqual(
                [name for name, row in rows.items() if "on_unreached" in row],
                [crossing for crossing, _ in self.CROSSINGS],
                name,
            )

    def test_every_window_lies_inside_a_plateau_of_the_decks_own_stimulus(self) -> None:
        """The deck states its supply history once, in ``vsup_drv``'s PWL and
        ``t_ramp``; the requests read their windows off times that lie inside
        it: the start window and sample inside the first plateau, the settled
        window and the hold samples after the latest ramp end and before the
        stop. The transient runs at the shared step out to the deck's stop."""
        pwl, ramp = _PWL_RE.search(self.deck), _RAMP_RE.search(self.deck)
        self.assertIsNotNone(pwl, "the deck's vsup_drv PWL")
        self.assertIsNotNone(ramp, "the deck's t_ramp")
        plateau_end = _at_suffix(pwl.group(1))
        stop = _at_suffix(pwl.group(3))
        self.assertEqual(pwl.group(2), f"{{{pwl.group(1)}+t_ramp}}")
        spans = [
            abs(hold - start)
            for cases in (self.BELOW_WINDOW_CASES, self.RELEASED_CONTROL_CASES)
            for start, hold in cases
        ]
        latest_ramp_end = plateau_end + max(
            max(spans) / _at_suffix(ramp.group(1)), _at_suffix(ramp.group(2))
        )
        self.assertLess(latest_ramp_end, stop)
        args = self.committed[GUARANTEED_OFF_BELOW_WINDOW]["analysis"]["args"].split()
        self.assertEqual(
            (_at_suffix(args[0]), _at_suffix(args[1])), (self.transient.TRIP_STEP_S, stop)
        )
        for name, request in self.committed.items():
            for row in request["measurements"]:
                opening = row["name"].endswith("_start_pp")
                for window in _WINDOW.findall(row["spice"]):
                    start, end = (
                        _at_suffix(token)
                        for token in window.removeprefix("FROM=").split(" TO=")
                    )
                    with self.subTest(request=name, row=row["name"], window=window):
                        self.assertGreaterEqual(start, 0 if opening else latest_ramp_end)
                        self.assertLessEqual(end, plateau_end if opening else stop)
                for sample in _AT_RE.findall(row["spice"]):
                    at = _at_suffix(sample)
                    with self.subTest(request=name, row=row["name"], at=sample):
                        if row["name"].endswith("_start_v"):
                            self.assertLess(at, plateau_end)
                        else:
                            self.assertGreaterEqual(at, latest_ramp_end)
                            self.assertLessEqual(at, stop)

    def test_the_grades_follow_the_shared_levels_and_the_floor_gates_the_cases(
        self,
    ) -> None:
        """Loaded with the shared levels at 1.2 V / 0.4 V, the generator
        writes them into the graded state rows and the crossing thresholds
        and nothing else. With the window floor moved under the probe level
        it refuses the below-window request, naming the case parked above the
        floor; with the floor raised it still writes the committed bytes."""

        def by_name(request: dict) -> dict[str, dict]:
            return {row["name"]: row for row in request["measurements"]}

        built = (self.gen.below_window(), self.gen.released_control())
        for request, name in zip(built, self.committed):
            self.assertEqual(request, self.committed[name], name)

        moved_limits = {
            GUARANTEED_OFF_BELOW_WINDOW: {
                "lockout_hold_min": {"min": 1.2},
                "out_hold_max": {"max": 0.4},
            },
            GUARANTEED_OFF_RELEASED_CONTROL: {"lockout_hold_max": {"max": 1.2}},
        }
        committed_level = f"v(x3.lockout)={self.levels.LOCKOUT_LEVEL_V:g}"
        with mock.patch.multiple(self.levels, LOCKOUT_LEVEL_V=1.2, OUT_LOW_V=0.4):
            moved = _load_guaranteed_off_generator()
            rewritten = (moved.below_window(), moved.released_control())
        for name, before, after in zip(self.committed, built, rewritten):
            was_rows, now_rows = by_name(before), by_name(after)
            for row, was in was_rows.items():
                now = now_rows[row]
                with self.subTest(request=name, row=row):
                    if row in dict(self.CROSSINGS):
                        self.assertEqual(
                            now["spice"],
                            was["spice"].replace(committed_level, "v(x3.lockout)=1.2"),
                        )
                    elif row in moved_limits[name]:
                        self.assertEqual(now, {**was, "limits": moved_limits[name][row]})
                    else:
                        self.assertEqual(now, was)

        with mock.patch.object(self.limits, "FALLING_RANGE", (3.0, 3.9)):
            gated = _load_guaranteed_off_generator()
            with self.assertRaises(SystemExit) as refused:
                gated.below_window()
            self.assertIn("3.2", str(refused.exception))
            self.assertEqual(
                gated.released_control(),
                self.committed[GUARANTEED_OFF_RELEASED_CONTROL],
            )
        with mock.patch.object(self.limits, "FALLING_RANGE", (3.5, 3.9)):
            self.assertEqual(
                _load_guaranteed_off_generator().below_window(),
                self.committed[GUARANTEED_OFF_BELOW_WINDOW],
            )

if __name__ == "__main__":
    unittest.main()
