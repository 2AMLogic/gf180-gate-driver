#!/usr/bin/env python3
"""The UVLO request generators read one definition.

    python3 sim/test_gen_requests_uvlo.py    # or: python3 -m unittest ...

The per-area sibling of ``sim/test_gen_requests.py`` (issue #1266), which
holds the byte comparison every generator is held to. The byte comparison
cannot see a value typed twice within one path move in one place and not the
other, so the classes here read those parities off the committed and
generated requests instead: the sign-off trip generator
(``uvlo-trip-verification/klt/gen_requests.py``), the reference study's trip
and response requests, and the guaranteed-off probe -- each held to the
grading limits, levels, sweep axes and transient arguments of the harness
module it shares with the others. An edit goes into a sandbox input and the
requests are read back; a check reads what a path writes, never how its
source imports or spells a constant (the operator's ruling, #796). Each
class's docstring carries its own rationale.

The standalone runner the sign-off requests once restated
(``uvlo-trip-verification/run_uvlo_trip.py``) was retired by issue #1284.
The classes that held its decks, extractors and record rendering to the same
harness modules went with it; the record it produced stays as committed
evidence, and the requests are now the one way to reproduce its rows.

Standard-library ``unittest`` only, PDK-free and klt-free, like the byte
comparison; the sandbox, loader and regression helpers are
``sim/gen_requests_testlib.py``'s, and nothing under ``sim/`` is written.
"""

from __future__ import annotations

import importlib.util
import json
import pathlib
import re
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
    _at_suffix,
    _json_number,
    _load_guaranteed_off_generator,
    _load_harness_corners,
    _load_harness_klt_uvlo,
    _load_harness_uvlo_levels,
    _load_harness_uvlo_limits,
    _load_harness_uvlo_transient,
    _load_startup_generator,
    _load_uvlo_trip_generator,
    _mirror_generators,
    _parse_request,
    _regenerate_under_edit,
    _run_generator,
    _run_in_sandbox,
    _stage_generator,
    _tracked_campaigns,
    _tracked_requests,
    _twins,
    _written_requests,
)

# The reference study's trip requests, by file name beside its startup
# grid: each is built by ``harness/klt_uvlo.py``'s ``trip()``, and typed
# here rather than read off the generator. The marker check in
# ``UvloGeneratorsShareTheTripRequest`` holds the list in both directions --
# a request named here must be built by ``trip()``, and one left out must
# not -- so the transient-argument, row-name and grading-limit checks read
# the same names off it instead of restating them.
STUDY_TRIP_REQUESTS = (
    "request-trip.json",
    "request-bandgap-trip.json",
    "request-bandgap-pdk-r-trip.json",
    "request-bandgap-pdk-r-budget.json",
    "request-bandgap-pdk-r-mirror.json",
    "request-bandgap-pdk-r-trip-mc0.json",
    "request-bandgap-pdk-r-bigpair-trip.json",
    "request-bandgap-pdk-r-bigpair-trip-mc0.json",
    "request-bandgap-pdk-r-trip-slow.json",
    "request-bandgap-pdk-r-1k-trip.json",
    "request-bandgap-pdk-r-1k-trip-slow.json",
    "request-bandgap-pdk-r-bigmirror-trip.json",
    "request-bandgap-pdk-r-bigmirror-trip-mc0.json",
    "request-bandgap-pdk-r-bigmirror-headroom.json",
    # The intermediate mirror lengths' trip requests and determinism
    # controls (issue #1317).
    *(
        f"request-bandgap-pdk-r-bigmirror-lmos{length}-{kind}.json"
        for length in LMOS_CAMPAIGN_LENGTHS
        for kind in ("trip", "trip-mc0")
    ),
)
# The three over a 200 us ramp edge: each restates the shared trip step at
# its own deck's 400 us stop (issues #1201, #1219 and #1234).
STUDY_SLOW_TRIP_REQUESTS = frozenset(
    {
        "request-bandgap-pdk-r-trip-slow.json",
        "request-bandgap-pdk-r-1k-trip-slow.json",
        "request-bandgap-pdk-r-bigmirror-headroom.json",
    }
)


class UvloCommittedRequestsCarryTheSharedTargets(unittest.TestCase):
    """The committed UVLO requests grade against the shared modules' figures.

    ``uvlo-trip-verification/klt/gen_requests.py``'s bounds are the three
    scored ones of ``harness/uvlo_limits.py`` (``klt`` wants plain numbers in
    ``limits`` and in the ``.meas`` strings, which is why the shared builder
    derives its ``{"min", "max"}`` dicts from the shared tuples rather than
    serializing them), its two measurement levels are
    ``harness/uvlo_levels.py``'s and its temperature axis is
    ``harness/corners.py``'s default. This class is the byte-side half of
    the check -- read off the committed requests, which are what the
    sign-off grader actually sees -- while
    ``UvloGradingLimitsHaveOneDefinition`` follows an edit to the shared
    module through both generators' limits.

    ``uvlo-reference-study/klt/gen_startup_requests.py`` grades the DR-0024
    startup grid against the same ratified falling-trip floor, lockout level
    and OUT-low proxy; it imports them from the harness modules the trip
    request is built from rather than re-typing them, and its ramp and hold
    requests are read here the same way.

    Until issue #1284 the comparison was against the constants of the
    standalone runner these requests restated (``run_uvlo_trip.py``, since
    retired), which bound the same three modules; the requests are now read
    against the modules themselves.
    """

    @classmethod
    def setUpClass(cls) -> None:
        cls.limits = _load_harness_uvlo_limits()
        cls.levels = _load_harness_uvlo_levels()
        cls.temps = list(_load_harness_corners().DEFAULT_TEMPERATURES_C)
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

    def test_trip_limits_are_the_shared_ranges(self) -> None:
        falling_lo, falling_hi = self.limits.FALLING_RANGE
        rising_lo, rising_hi = self.limits.RISING_RANGE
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

    def test_response_limit_is_the_shared_max(self) -> None:
        self.assertEqual(
            self._measurement(self.response, "response_s")["limits"],
            {"max": self.limits.RESPONSE_MAX_S},
        )

    def test_measurement_thresholds_are_the_shared_levels(self) -> None:
        """The levels baked into the ``.meas`` strings, not just the bounds."""
        lockout = f"v(lockout)={self.levels.LOCKOUT_LEVEL_V:g}"
        for name in ("falling_trip_v", "rising_trip_v"):
            self.assertIn(lockout, self._measurement(self.trip, name)["spice"])

        response = self._measurement(self.response, "response_s")["spice"]
        # Timed from the ratified typical falling trip to the shared OUT-low
        # proxy -- see ``harness/klt_uvlo.py``'s ``RESPONSE_TRIG_V`` for the
        # ~1 ns difference from the harness record, which timed from each
        # corner's own measured trip.
        self.assertIn(f"VAL={self.limits.FALLING_TYP:g} FALL=1", response)
        self.assertIn(f"VAL={self.levels.OUT_LOW_V:g} FALL=1", response)

    def test_temperature_axis_is_the_harness_default(self) -> None:
        for request in (self.trip, self.response):
            self.assertEqual(request["corners"]["temperature_c"], self.temps)

    def test_startup_ramp_and_hold_carry_the_shared_targets(self) -> None:
        """The DR-0024 startup grid grades against the same ratified numbers.

        Read off a slow ramp (release crossing graded against the falling-trip
        window floor, its WHEN thresholds at the lockout level) and a stuck
        2.0 V rail (asserted state graded against the lockout level and the
        OUT-low proxy): gen_startup_requests.py's release floor, lockout
        level, OUT-low proxy and temperature axis are the ones the sign-off
        trip and response requests are graded with.
        """
        lockout = f"v(lockout)={self.levels.LOCKOUT_LEVEL_V:g}"
        self.assertEqual(
            self._measurement(self.startup_ramp, "release_v")["limits"],
            {"min": self.limits.FALLING_RANGE[0]},
        )
        for name in ("release_v", "assert_v"):
            self.assertIn(
                lockout, self._measurement(self.startup_ramp, name)["spice"]
            )
        self.assertEqual(
            self._measurement(self.startup_hold, "lockout_min")["limits"],
            {"min": self.levels.LOCKOUT_LEVEL_V},
        )
        self.assertEqual(
            self._measurement(self.startup_hold, "out_max")["limits"],
            {"max": self.levels.OUT_LOW_V},
        )
        for request in (self.startup_ramp, self.startup_hold):
            self.assertEqual(request["corners"]["temperature_c"], self.temps)


class UvloGradingLimitsHaveOneDefinition(unittest.TestCase):
    """Both generators' limits read one definition.

    ``harness/klt_uvlo.py`` -- the trip and response builders both UVLO
    generators bind -- and the reference study's release floor read
    ``harness/uvlo_limits.py``. A literal copy of DR-0001's scored bounds in
    a generator would agree with the shared module only because
    ``UvloCommittedRequestsCarryTheSharedTargets`` compares the committed
    request bytes with the shared constants -- a check that fires after the
    two sources have already diverged. That class stays as the byte-side
    half; this one holds every use site to the shared module from what it
    grades: the trip limits both generators' requests carry
    (``harness/klt_uvlo.py``'s, the shared trip builder both bind), the
    response maximum the sign-off request and the study's candidate
    response requests carry (the shared response builder's) and the
    reference study's release floor.

    The one behavioural test edits the shared limits and reads the requests
    back -- the committed limits read off the same use sites first, so the
    ratified figures stay held -- and is the one check that can tell a limit
    *read* off the harness from a stale copy that agrees with it today.
    """

    # The generated JSON must reflect a change to both ends of each trip window
    # as well as the response maximum.
    PATCHED = {
        "FALLING_RANGE": (3.7, 4.0),
        "RISING_RANGE": (4.0, 4.3),
        "RESPONSE_MAX_S": 100e-9,
    }

    @classmethod
    def setUpClass(cls) -> None:
        cls.limits = _load_harness_uvlo_limits()
        cls.uvlo = _load_harness_klt_uvlo()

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
            **dict.fromkeys(STUDY_TRIP_REQUESTS, trip),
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

    def test_shared_limits_move_the_requests(self) -> None:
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

class UvloTypicalFallingTripHasOneDefinition(unittest.TestCase):
    """The KLT response trigger reads the shared ``FALLING_TYP``.

    ``harness/klt_uvlo.py``'s ``RESPONSE_TRIG_V`` for the response requests'
    ``.meas`` trigger reads ``FALLING_TYP`` from
    ``harness/uvlo_limits.py``: the ratified DR-0001 Decision 4 typical
    falling trip has one definition, and every response request times from
    that fixed typical value.

    Verified by output rather than source shape: editing
    ``harness/uvlo_limits.py``'s ``FALLING_TYP`` from 3.6 V to 3.7 V moves
    ``request-response.json``'s one ``.meas`` trigger clause alone, the
    committed trigger required exactly once, while the other three UVLO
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
        cls.limits = _load_harness_uvlo_limits()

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
    """The KLT generator and the study measure at the same levels.

    ``klt/gen_requests.py``'s ``.meas`` thresholds and graded limits and the
    study's startup measurement rows all read ``harness/uvlo_levels.py``.
    This class holds them to it from what they emit, not from how their
    source is written: a one-sided edit would move the crossing in one
    generator's requests and leave the other's on the old definition.

    The behavioural check replaces the shared module's levels (1.5 V -> 1.2 V,
    0.5 V -> 0.4 V), loads the shared builder and the entry points on top of
    that, and checks that the trip and response requests and every startup
    measurement row that depends on the levels -- slow-ramp assert and
    release, settled lockout, 5 V hold lockout, brownout OUT and re-release,
    graded dead-init, and the two graded states of the candidate response
    requests -- move while the shared builder's own response trigger stays
    where it was. The trip and response builders are
    ``harness/klt_uvlo.py``'s and bind the lockout level and the OUT-low
    proxy for every KLT trip and response request, so the test re-loads the
    shared builder on top of the patched module before the generators that
    import it.
    """

    PATCHED = {"LOCKOUT_LEVEL_V": 1.2, "OUT_LOW_V": 0.4}

    @classmethod
    def setUpClass(cls) -> None:
        cls.levels = _load_harness_uvlo_levels()
        cls.uvlo = _load_harness_klt_uvlo()
        cls.gen = _load_uvlo_trip_generator()
        cls.startup = _load_startup_generator()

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
    """The KLT generators sweep the harness's own two axes.

    A re-typed axis agrees with ``harness/corners.py`` only until one copy
    is edited, and an edit to one would silently change which corners the
    sign-off path exercised. Both generators read the axes off the harness:
    the process axis as the corners of the ordered ``mos`` set, each with
    its section bundle, the temperature axis as ``DEFAULT_TEMPERATURES_C``;
    the KLT side's one ``TEMPS`` is ``harness/klt_uvlo.py``'s, the UVLO
    envelope both generators build on. This class pins the structure -- the
    requests' axes equal the harness's, and a harness axis edit reaches
    every request both generators write -- while the committed-byte
    comparison still pins the rendered requests.
    """

    # What every committed request was measured over, and the committed
    # harness record before them: the first (MOS) section of each corner in
    # the ordered `mos` set, the order that record's corner ids
    # (`typical_-40c_nosupply`, ...) carry.
    SECTIONS = ["typical", "ff", "ss", "fs", "sf"]
    TEMPS = [-40.0, 27.0, 125.0]

    # The edited sandbox fixture's axes, typed out on purpose: the expected
    # axes must not be read off the very sandbox under test. The ordered
    # `mos` set reversed -- as the requests name their corners -- and default
    # temperatures that leave 27 C out, so that the study control's single
    # 27 C point is demonstrably its own. `tt`'s first MOS section is
    # replaced by a name no bundle carries, so a request whose `tt` entry
    # took its sections out of a private table of the committed values would
    # carry `typical` there and fail.
    EDITED_MOS = ["sf", "fs", "ss", "ff", "tt"]
    EDITED_TT_SECTION = "typical-edited"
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
        cls.gen = _load_uvlo_trip_generator()

    def test_process_axis_is_each_mos_corner_led_by_its_mos_section(self) -> None:
        """The sign-off requests name the five corners of the ordered ``mos``
        set, and each entry's first section -- the MOS-first order the
        harness documents -- is that corner's MOS section: the grid the
        committed harness record's corner ids carry."""
        mos = self.corners.CORNER_SETS["mos"]
        process = self.gen.trip()["corners"]["process"]
        self.assertEqual([entry["name"] for entry in process], list(mos))
        sections = [entry["sections"][0] for entry in process]
        self.assertEqual(
            sections, [self.corners.CORNERS[name].sections[0] for name in mos]
        )
        self.assertEqual(sections, self.SECTIONS)

    def test_temperature_axis_is_the_harness_default(self) -> None:
        self.assertEqual(self.corners.DEFAULT_TEMPERATURES_C, tuple(self.TEMPS))
        self.assertEqual(self.uvlo.TEMPS, self.TEMPS)
        # ... and every sign-off request carries the KLT side's one axis,
        # supply-swept or not.
        for request in (
            self.gen.trip(),
            self.gen.response(),
            self.gen.rail([6.0], {"min": 6.0, "max": 6.0}),
        ):
            self.assertEqual(request["corners"]["temperature_c"], self.uvlo.TEMPS)

    def test_a_harness_axis_edit_reaches_every_request(self) -> None:
        """The one check that tells an axis read off the harness from a
        re-typed copy: change the harness, and every request moves.

        At run time the committed corner names, their sections and
        ``[-40.0, 27.0, 125.0]`` compare equal to the derived lists, so the
        checks above cannot tell a derived axis from a re-typed one that
        happens to agree today. The sandbox harness gets both axes edited, its
        default temperatures replaced and its ordered ``mos`` set reversed,
        and its ``tt`` bundle's first MOS section replaced; both UVLO
        generators run out of that tree and every request they write is read
        back. The study's negative control names its ``tt`` / 27 C point
        explicitly, 27 C being outside the edited axis, and keeps it; its
        ``tt`` entry carries the edited section like every other request's.
        """
        tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(tmpdir.cleanup)
        tmp = pathlib.Path(tmpdir.name)
        _mirror_generators(tmp, self.GENERATORS)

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
        {"uvlo-trip-verification/klt/request-trip.json"}
        | {f"uvlo-reference-study/klt/{name}" for name in STUDY_TRIP_REQUESTS}
        | {
            "uvlo-reference-study/klt/campaign-bandgap-pdk-r.json",
            "uvlo-reference-study/klt/campaign-bandgap-pdk-r-bigpair.json",
            "uvlo-reference-study/klt/campaign-bandgap-pdk-r-bigmirror.json",
            # The intermediate mirror lengths' campaigns (issue #1317).
            *(
                f"uvlo-reference-study/klt/campaign-bandgap-pdk-r-bigmirror-lmos{length}.json"
                for length in LMOS_CAMPAIGN_LENGTHS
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
    """The KLT trip and response requests run one ``tran`` command each.

    ``harness/klt_uvlo.py``'s trip and response builders -- behind the
    sign-off trip request and the reference study's, and behind the sign-off
    response request and the study's -- read ``harness/uvlo_transient.py``.
    The byte comparison holds the requests against their committed bytes;
    this class checks that the requests follow the shared module's timing
    edits.

    The committed-output check is what stands today: the trip and response
    requests of both generators carry the shared strings. Both slow-ramp trip
    grids (issues #1201 and #1234) carry the shared trip step at their
    respective decks' 400 us stop. The behavioural tests edit the shared step
    sizes (10 ns to 12 ns and 0.05 ns to 0.08 ns) and check that the change
    reaches every committed UVLO request built on a shared command: each
    moves in that one field and nowhere else. The startup grids and
    drive-rail requests keep their bytes. A comment quoting the default
    command changes no request, and a render site hardcoded to today's value
    fails one of the behavioural tests, which do not care how a module
    imports or documents the command; the overrides are appended to the
    sandbox copy rather than matched against the literal text of the
    assignments, so a change of quote style moves nothing.

    The trip step and stop are the module's ``TRIP_STEP_S`` and
    ``TRIP_STOP_S``, in seconds, and ``trip_tran_args`` is their one
    rendering -- the step in nanoseconds, the stop the later of the shared
    window and the ramp end a caller hands it -- read at the point of use, so
    the builders follow an edit of either number without the module's
    source being re-run. The step edit moves the number and reads the command
    back off every committed UVLO request as the formatter renders it; a stop
    edit at 2500 ns moves only the response request's analysis stop; the
    trip stop edit moves the trip request's; and a trip edge whose ramp ends
    before, at and after the stop is read off the trip builder at the
    committed step and stop and at an edited pair.

    ``_regenerate`` hands ``_regenerate_under_edit`` the two appended steps
    and the requests of that directory which run a shared command; what is
    read back off their documents -- ``analysis`` alone moved, every other
    field as committed -- and the count of such requests across the two
    generators, each in a sandbox of its own, stay this class's.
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
    # The two UVLO generators, relative to sim/, and the request files that
    # run a shared command -- the command each carries, keyed by its tag:
    # the study's slow-ramp trip grid runs the trip step at its own deck's
    # stop (issue #1201). Every other committed request of theirs is its own
    # experiment: the study's startup analyses and the op drive-rail rows.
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
                **{
                    name: "trip_slow" if name in STUDY_SLOW_TRIP_REQUESTS else "trip"
                    for name in STUDY_TRIP_REQUESTS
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
        cls.gen = _load_uvlo_trip_generator()

    def _tran_args(self) -> dict[str, str]:
        return {
            "trip": self.transient.trip_tran_args(),
            "trip_slow": self.transient.trip_tran_args(self.SLOW_TRIP_END_S),
            "response": self.transient.response_tran_args(),
        }

    def test_committed_bytes_carry_the_shared_arguments(self) -> None:
        """What stands today: the requests built on a shared command carry
        it -- the trip one ``10n 40u``, the formatter's rendering of the
        committed step and stop, and the two slow-ramp trip grids the same
        step at their own deck's ``400u`` stop -- no other committed UVLO
        request does, and the response command's stop is the shared stop in
        nanoseconds."""
        shared = self._tran_args()
        self.assertEqual(
            shared,
            {"trip": "10n 40u", "trip_slow": "10n 400u", "response": "0.05n 2000n"},
        )
        _, stop = shared["response"].split()
        self.assertEqual(stop, f"{self.transient.RESPONSE_STOP_S * 1e9:g}n")
        self.assertEqual(self.uvlo.trip()["analysis"], {"kind": "tran", "args": shared["trip"]})
        self.assertEqual(
            self.gen.response()["analysis"],
            {"kind": "tran", "args": shared["response"]},
        )
        sharing = 0
        for directory, (_, files) in self.SHARED.items():
            committed = [pathlib.Path(rel).name for rel in _tracked_requests()[directory]]
            self.assertEqual(
                set(files) - set(committed),
                set(),
                f"{directory}: a request built on a shared command is no longer committed",
            )
            for name in committed:
                request = json.loads((SIM / directory / name).read_text())
                with self.subTest(request=f"{directory}/{name}"):
                    if name not in files:
                        self.assertNotIn(request["analysis"].get("args"), set(shared.values()))
                        continue
                    sharing += 1
                    self.assertEqual(
                        request["analysis"], {"kind": "tran", "args": shared[files[name]]}
                    )
        self.assertEqual(sharing, sum(len(files) for _, files in self.SHARED.values()))

    def test_a_shared_stop_edit_moves_the_response_request(self) -> None:
        """``RESPONSE_STOP_S`` ends the response request's ``tran``.

        At 2500 ns only the analysis stop changes: the entire response
        request is compared.
        """
        committed_request = self.gen.response()
        with mock.patch.object(self.transient, "RESPONSE_STOP_S", self.MOVED_STOP_S):
            request = self.gen.response()

        step, stop = committed_request["analysis"]["args"].split()
        self.assertNotEqual(stop, self.MOVED_STOP)
        self.assertEqual(
            request["analysis"], {"kind": "tran", "args": f"{step} {self.MOVED_STOP}"}
        )
        self.assertEqual({**request, "analysis": committed_request["analysis"]}, committed_request)

    def test_a_shared_trip_stop_edit_moves_the_trip_request(self) -> None:
        """``TRIP_STOP_S`` ends the window of every trip request.

        With the shared stop at 50 us, the trip request is its committed
        analysis with the stop moved (``40u`` -> ``50u``) and nothing else.
        """
        committed_request = self.uvlo.trip()
        with mock.patch.object(self.transient, "TRIP_STOP_S", self.MOVED_TRIP_STOP_S):
            request = self.uvlo.trip()
            self.assertEqual(
                self.transient.trip_tran_args(), f"10n {self.MOVED_TRIP_STOP}"
            )
        self.assertEqual(
            committed_request["analysis"], {"kind": "tran", "args": "10n 40u"}
        )
        self.assertEqual(
            request["analysis"], {"kind": "tran", "args": f"10n {self.MOVED_TRIP_STOP}"}
        )
        self.assertEqual({**request, "analysis": committed_request["analysis"]}, committed_request)

    def test_a_trip_edge_extends_only_the_shared_stop_it_outlasts(self) -> None:
        """The trip builder hands the shared formatter its triangle's end --
        twice the edge -- and the formatter keeps the shared stop for a ramp
        ending before it or at it and moves the stop alone for one that
        outlasts it -- at the committed 10 ns / 40 us, and with the shared
        step and stop edited to 12 ns / 50 us."""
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
                        self.assertEqual(
                            self.uvlo.trip(edge_s=edge_s)["analysis"],
                            {"kind": "tran", "args": expected},
                        )

    def _regenerate(self, directory: str, script: str) -> int:
        """Run ``script`` in a sandbox whose ``harness/uvlo_transient.py``
        carries ``PATCHED``; return how many of its committed requests
        run a shared command.

        The two overrides are appended to the mirrored module, as
        ``UvloTypicalFallingTripHasOneDefinition`` appends its ``FALLING_TYP``,
        so the sandbox copy is edited without regard to how the module
        spells, annotates or quotes either assignment. The run and its
        comparison are ``_regenerate_under_edit``'s: the launcher's one run
        is the edited one, it must write exactly the requests tracked beside
        it, and every request that runs no shared command keeps its committed
        bytes -- an edit that reaches one fails there, naming it. Each
        request that does is its committed document but for ``analysis``,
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

    def test_a_shared_step_size_edit_moves_the_trip_and_response_requests_only(
        self,
    ) -> None:
        """Both UVLO generators, regenerated at 12 ns / 0.08 ns: the trip and
        response requests move in ``analysis.args`` alone. Both slow-ramp trip
        grids move to ``12n 400u``, keeping their original stop. The startup grids
        and drive-rail requests keep their committed bytes."""
        sharing = 0
        for directory, (script, _) in self.SHARED.items():
            sharing += self._regenerate(directory, script)
        self.assertEqual(sharing, sum(len(files) for _, files in self.SHARED.values()))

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
    STUDY_TRIPS = tuple(
        f"uvlo-reference-study/klt/{name}" for name in STUDY_TRIP_REQUESTS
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
