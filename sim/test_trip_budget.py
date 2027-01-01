#!/usr/bin/env python3
"""The UVLO trip budget replays against the limits its evidence was graded with.

    python3 sim/test_trip_budget.py

Standard-library ``unittest`` only, PDK-free and ngspice-free: the tabulator
is arithmetic over committed JSON, so this runs on the bare ``test`` runner
in ``.github/workflows/ci.yml``.

Why this file exists (issue #1262)
-----------------------------------

``uvlo-reference-study/klt/trip_budget.py`` tabulates the signed probe
envelope against the trip and MC grids it pins by name, but took the falling
and rising windows of its measured-placement allowance from
``sim/harness/uvlo_limits.py`` -- the *live* DR-0001 targets a new simulation
request is graded against. The pinned nominal trip envelope already records
both windows under each trip's ``limits``. A later edit to the shared limits
therefore silently moved the published sizing factors of an unchanged
evidence set: raising the live falling floor by 10 mV moved 15 of 15 corner
rows and 19 of 75 pair rows, from the same committed envelope.

The checks read output, not source shape (the operator's ruling, #796), the
way ``test_gen_requests_uvlo.py`` reads what a generator binds: the shared limits
are changed in memory and the tabulator re-loaded on top of them, and the
recorded windows are edited in a sandbox copy of the reference envelopes to
read the placement back. The first class pins today's bytes -- the README's
three replay commands against the committed probe envelope reproduce both
committed CSVs byte for byte -- which the change must leave intact.

Each probe is read by its whole identity (issue #2397)
------------------------------------------------------

The probe deck takes a second sweep parameter, ``mirror_delta``, beside
``probe``. The tabulator grouped the probe envelope by the part of each
corner ID before ``/params:`` and by ``params["probe"]`` alone, so a reading
that also moved the mirror was tabulated as the one-device probe whose index
it carried, with the zero control and the axis check both satisfied. Each
reading is now looked up by its complete corner ID and must carry exactly
that probe as its parameter map. The checks edit a private copy of the
committed probe envelope the way ``klt sim`` names a two-parameter corner
(``.../params:mirror_delta=0.001,probe=1``) and require the replay to stop;
the checks that a missing, repeated or extra reading stops it, and that row
order does not matter, hold the rewritten lookup to what the grouping did.

Each trip is stated once where it is read (issue #2436)
-------------------------------------------------------

A unique corner ID still left each reading's own ``measurements`` list, and
the nominal report's, keyed by name into a dictionary, which keeps the last
of two entries under one name. The falling reading of ``probe=-1`` at
``tt/novdd/27C``, stated again after ``probe=1``'s own, made the two signed
steps equal: MP1's falling slope and sigma read zero, and the corner's
falling budget fell from 0.500 V to 0.363 V, -28.15% against Monte Carlo
where the committed tables read -0.89%. Stated ahead of it, the same entry
changed nothing. All three commands succeeded either way.

The two trips at a corner, probe or nominal, and each trip's window are now
taken through ``measurements_by_name`` in ``sim/harness/klt_report.py``,
which refuses a second entry under a name it is asked for. The checks state
a trip twice in private copies of the committed reports, with another value
and as an equal copy, ahead of the committed entries and after them, and
require the replay to name the trip and, for a reading, its corner. An entry
the replay never reads, ``hysteresis_v``, may repeat, and the order of
unique entries does not move the tables.
"""

from __future__ import annotations

import contextlib
import importlib
import json
import pathlib
import re
import subprocess
import sys
import tempfile
import unittest
from itertools import product
from operator import setitem
from unittest import mock

SIM = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(SIM))
from gen_requests_testlib import _load_by_path  # noqa: E402

STUDY_KLT = SIM / "uvlo-reference-study" / "klt"
ENVELOPES = STUDY_KLT.parent / "envelopes"
SCRIPT = STUDY_KLT / "trip_budget.py"
PROBE = ENVELOPES / "20261221-2048ac5-klt-sim-uvlo-bandgap-pdk-r-budget.json"
COMMITTED = {
    "devices": ENVELOPES / "20261221-2048ac5-uvlo-trip-device-budget.csv",
    "pairs": ENVELOPES / "20261221-2048ac5-uvlo-trip-pair-budget.csv",
}
TABLES = ("corners", "devices", "pairs")
FALLING = "falling_trip_v"
RISING = "rising_trip_v"
#: What the replay reads, and a measurement beside them that it never does.
TRIP_NAMES = (FALLING, RISING)
UNREAD = "hysteresis_v"
#: The reading the replay looks up first, and the one single readings edit.
FIRST = "tt/novdd/-40C/params:probe=-33"
CASE = "tt/novdd/27C/params:probe=1"
#: ``CASE``'s signed step the other way, its nominal point, and another one.
OPPOSITE = "tt/novdd/27C/params:probe=-1"
POINT = "tt/novdd/27C"
OTHER_POINT = "tt/novdd/-40C"
#: ``CASE`` as ``klt sim`` names it with ``mirror_delta`` swept beside it.
TWO_PARAMETER = "tt/novdd/27C/params:mirror_delta=0.001,probe=1"


def _load_tabulator():
    """A fresh ``trip_budget.py``, never a cached module.

    Each is bound from whatever ``harness.uvlo_limits`` holds at the moment
    it is loaded, so a test patches that module first and reads the tables
    back. Loaded with the script's own directory on ``sys.path``, as
    ``python3 trip_budget.py`` puts it, so the bare ``gen_startup_requests``
    import resolves. Stdlib-only at import, so this stays a PDK-free test.
    """
    for entry in (STUDY_KLT, SIM):
        if str(entry) not in sys.path:
            sys.path.insert(0, str(entry))
    return _load_by_path(SCRIPT, "trip_budget_for_test")


def _shared_limits():
    """The ``harness.uvlo_limits`` in ``sys.modules``, which ``from`` imports bind."""
    if str(SIM) not in sys.path:
        sys.path.insert(0, str(SIM))
    return importlib.import_module("harness.uvlo_limits")


def _tables(module):
    """The three tables the README's replay commands print, from committed inputs."""
    budget = module.budget(PROBE)
    return {table: budget[table] for table in TABLES}


def _trip(report, name):
    """The first entry ``report``, or one of its corners, states under ``name``."""
    return next(m for m in report["measurements"] if m["name"] == name)


@contextlib.contextmanager
def _edited_reference(module, edit, *, include_campaign=True):
    """The tabulator's reference envelopes, with ``edit`` applied to the trip one.

    The tabulator's ``ENVELOPES`` points to a temporary directory holding
    a private copy of the trip report mutated by ``edit``. When included,
    the campaign is a link to the committed file.
    """
    with tempfile.TemporaryDirectory() as tmp, mock.patch.object(
        module, "ENVELOPES", pathlib.Path(tmp)
    ):
        trip, campaign = (f"{module.REFERENCE}{stem}.json" for stem in ("trip", "mc"))
        report = json.loads((ENVELOPES / trip).read_text())
        edit(report)
        (pathlib.Path(tmp) / trip).write_text(json.dumps(report))
        if include_campaign:
            (pathlib.Path(tmp) / campaign).symlink_to(ENVELOPES / campaign)
        yield


@contextlib.contextmanager
def _edited_probe(edit):
    """The path of a private copy of the committed probe envelope after ``edit``."""
    report = json.loads(PROBE.read_text())
    edit(report)
    with tempfile.TemporaryDirectory() as tmp:
        path = pathlib.Path(tmp) / PROBE.name
        path.write_text(json.dumps(report))
        yield path


def _case(report, corner_id=CASE):
    return next(c for c in report["corners"] if c["corner_id"] == corner_id)


def _state_twice(rows, second, *, first):
    """``second`` added to ``rows``: ahead of its entries when ``first``, else after."""
    rows.insert(0 if first else len(rows), second)


def _restated_reading(corner_id, source_id, name, *, first):
    """An edit stating ``source_id``'s ``name`` reading again at ``corner_id``."""

    def edit(report):
        second = dict(_trip(_case(report, source_id), name))
        _state_twice(_case(report, corner_id)["measurements"], second, first=first)

    return edit


def _restated_window(name, *, moved, first):
    """An edit stating ``name``'s window again, 10 mV up its floor when ``moved``."""

    def edit(report):
        second = dict(_trip(report, name))
        if moved:
            limits = second["limits"]
            second["limits"] = {**limits, "min": limits["min"] + 0.01}
        _state_twice(report["measurements"], second, first=first)

    return edit


def _repeat_unread(holder):
    """``hysteresis_v`` stated three times in ``holder``, around its other entries."""
    entry = _trip(holder, UNREAD)
    holder["measurements"].insert(0, dict(entry))
    holder["measurements"].append(dict(entry))


def _with_mirror_offset(case, delta=0.001):
    """``case`` as ``klt sim`` records it with ``mirror_delta`` swept beside it."""
    point = case["corner_id"].split("/params:")[0]
    probe = case["params"]["probe"]
    case["params"] = {"mirror_delta": delta, "probe": probe}
    case["corner_id"] = f"{point}/params:mirror_delta={delta},probe={probe}"


def _mirror_column(report):
    """The issue's request: a ``mirror_delta`` column beside the signed steps."""
    for case in report["corners"]:
        probe = case["params"]["probe"]
        _with_mirror_offset(case, probe * 0.001 if abs(probe) == 1 else 0)


class ReplayReproducesCommittedTables(unittest.TestCase):
    def test_the_readme_commands_reproduce_both_committed_csvs(self) -> None:
        """Today's bytes: the README's three commands, run as the README runs them.

        From ``klt/`` against the committed probe envelope, one interpreter
        per table. The device and pair tables are held to the committed CSVs
        byte for byte; the corners table, which has no committed CSV, only
        has to run.
        """
        for table in TABLES:
            with self.subTest(table=table):
                proc = subprocess.run(
                    [sys.executable, "trip_budget.py", str(PROBE), "--table", table],
                    cwd=STUDY_KLT,
                    capture_output=True,
                    check=False,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr.decode())
                if table in COMMITTED:
                    self.assertEqual(proc.stdout, COMMITTED[table].read_bytes())


class ASecondSweptParameterIsRefused(unittest.TestCase):
    EDITS = (
        ("one reading", lambda r: _with_mirror_offset(_case(r)), CASE),
        ("the whole column", _mirror_column, FIRST),
        (
            "parameter map only",
            lambda r: _case(r)["params"].update(mirror_delta=0.001),
            CASE,
        ),
        (
            "corner ID only",
            lambda r: setitem(_case(r), "corner_id", TWO_PARAMETER),
            CASE,
        ),
    )

    def test_a_reading_that_moves_more_than_its_probe_stops_the_replay(self) -> None:
        """A two-parameter reading is not tabulated as a one-device probe.

        The trips are left as committed, so before the fix every edit here
        returned the committed tables: the second parameter went unread. The
        replay names the probe it could not find varied alone.
        """
        module = _load_tabulator()
        for label, edit, refused in self.EDITS:
            with (
                self.subTest(edit=label),
                _edited_probe(edit) as path,
                self.assertRaisesRegex(
                    ValueError, re.escape(f"{refused}: missing or mismatched probe")
                ),
            ):
                module.budget(path)

    def test_the_command_prints_no_table_for_a_two_parameter_sweep(self) -> None:
        """The README command stops before its header, naming the probe."""
        with _edited_probe(_mirror_column) as path:
            proc = subprocess.run(
                [sys.executable, "trip_budget.py", str(path), "--table", "devices"],
                cwd=STUDY_KLT,
                capture_output=True,
                check=False,
            )
        self.assertNotEqual(proc.returncode, 0)
        self.assertEqual(proc.stdout, b"")
        self.assertIn(f"{FIRST}: missing or mismatched probe", proc.stderr.decode())


class EveryReadingIsTakenOnce(unittest.TestCase):
    EDITS = (
        (
            "reading removed",
            lambda r: r["corners"].remove(_case(r)),
            "expected 1005 probe readings, found 1004",
        ),
        (
            "reading repeated",
            lambda r: r["corners"].append(dict(_case(r))),
            f"{CASE}: duplicate probe reading",
        ),
        (
            "probe beyond the axis",
            lambda r: r["corners"].append(
                {
                    **_case(r),
                    "corner_id": "tt/novdd/27C/params:probe=34",
                    "params": {"probe": 34},
                }
            ),
            "expected 1005 probe readings, found 1006",
        ),
    )

    def test_a_missing_repeated_or_extra_reading_stops_the_replay(self) -> None:
        """The envelope is the 15 points by the 67-step axis, each read once."""
        module = _load_tabulator()
        for label, edit, message in self.EDITS:
            with (
                self.subTest(edit=label),
                _edited_probe(edit) as path,
                self.assertRaisesRegex(ValueError, re.escape(message)),
            ):
                module.budget(path)

    def test_row_order_does_not_move_the_tables(self) -> None:
        """Readings are found by ID, so a reversed envelope tabulates the same."""
        module = _load_tabulator()
        with _edited_probe(lambda r: r["corners"].reverse()) as path:
            reordered = module.budget(path)
        self.assertEqual(reordered, module.budget(PROBE))


class EachTripIsStatedOnce(unittest.TestCase):
    """A trip stated twice where the replay reads it stops the replay.

    The second entry carries another value and then is an equal copy, and
    goes ahead of the committed entries and then after them. Nothing chooses
    between the two: each of the four is refused, by the trip's name.
    """

    @classmethod
    def setUpClass(cls) -> None:
        cls.module = _load_tabulator()

    def test_a_second_reading_at_a_probe_stops_the_replay(self) -> None:
        """The issue's edit: ``probe=-1``'s reading stated again at ``probe=1``.

        After the committed reading it was the one kept, so both signed
        steps read alike and the slope was zero. Ahead of it, and as an
        equal copy on either side, it went unread.
        """
        committed = json.loads(PROBE.read_text())
        for name, source, first in product(
            TRIP_NAMES, (OPPOSITE, CASE), (True, False)
        ):
            if source != CASE:
                self.assertNotEqual(
                    _trip(_case(committed, source), name)["value"],
                    _trip(_case(committed), name)["value"],
                )
            with (
                self.subTest(trip=name, second_from=source, first=first),
                _edited_probe(
                    _restated_reading(CASE, source, name, first=first)
                ) as path,
                self.assertRaisesRegex(
                    ValueError,
                    f"^{re.escape(f'{name}: repeated reading at {CASE}')}$",
                ),
            ):
                self.module.budget(path)

    def test_a_second_nominal_reading_stops_the_replay(self) -> None:
        """A nominal point stating a trip twice is refused the same way.

        The second reading is the ``-40C`` point's, 1 mV or more from the
        ``27C`` one, and then an equal copy. Before the fix only the
        different reading placed last stopped the replay, and as a zero
        probe that differed from nominal.
        """
        nominal = f"{self.module.REFERENCE}trip.json"
        committed = json.loads((ENVELOPES / nominal).read_text())
        for name, source, first in product(
            TRIP_NAMES, (OTHER_POINT, POINT), (True, False)
        ):
            if source != POINT:
                self.assertGreater(
                    abs(
                        _trip(_case(committed, source), name)["value"]
                        - _trip(_case(committed, POINT), name)["value"]
                    ),
                    1e-3,
                )
            with (
                self.subTest(trip=name, second_from=source, first=first),
                _edited_reference(
                    self.module, _restated_reading(POINT, source, name, first=first)
                ),
                self.assertRaisesRegex(
                    ValueError,
                    f"^{re.escape(f'{name}: repeated reading at {POINT}')}$",
                ),
            ):
                self.module.budget(PROBE)

    def test_a_second_window_stops_the_replay_before_the_campaign(self) -> None:
        """A trip with two recorded windows has no placement allowance.

        The second window's floor is 10 mV higher, and then it is an equal
        copy. The sandbox holds no campaign, so the refusal comes, like an
        incomplete window's, before the replay opens one.
        """
        for name, moved, first in product(TRIP_NAMES, (True, False), (True, False)):
            with (
                self.subTest(trip=name, moved=moved, first=first),
                _edited_reference(
                    self.module,
                    _restated_window(name, moved=moved, first=first),
                    include_campaign=False,
                ),
                self.assertRaisesRegex(
                    ValueError, f"^{re.escape(f'{name}: repeated trip window')}$"
                ),
            ):
                self.module.budget(PROBE)

    def test_the_commands_print_no_table_for_a_repeated_reading(self) -> None:
        """Each README command stops before its header, naming trip and corner.

        The issue's edit with the second reading last, where it was the one
        kept. Before the fix all three commands exited zero and printed
        their table, MP1's falling sigma at ``tt/27C`` reading zero.
        """
        edit = _restated_reading(CASE, OPPOSITE, FALLING, first=False)
        with _edited_probe(edit) as path:
            for table in TABLES:
                with self.subTest(table=table):
                    proc = subprocess.run(
                        [sys.executable, "trip_budget.py", str(path), "--table", table],
                        cwd=STUDY_KLT,
                        capture_output=True,
                        check=False,
                    )
                    self.assertNotEqual(proc.returncode, 0)
                    self.assertEqual(proc.stdout, b"")
                    self.assertIn(
                        f"{FALLING}: repeated reading at {CASE}", proc.stderr.decode()
                    )

    def test_a_repeat_the_replay_does_not_read_changes_nothing(self) -> None:
        """Only a trip has to be stated once.

        ``hysteresis_v`` is the difference of the two trips and the replay
        reads it nowhere, so it may stand three times at a probe, at a
        nominal point and beside the windows.
        """

        def edit_reference(report):
            _repeat_unread(report)
            _repeat_unread(_case(report, POINT))

        committed = self.module.budget(PROBE)
        with (
            _edited_probe(lambda r: _repeat_unread(_case(r))) as path,
            _edited_reference(self.module, edit_reference),
        ):
            repeated = self.module.budget(path)
        self.assertEqual(repeated, committed)

    def test_the_order_of_unique_entries_does_not_move_the_tables(self) -> None:
        """Each entry is found by name, so reversed lists tabulate the same.

        Every probe's and every nominal point's measurements are reversed,
        and the nominal report's own, which puts each trip's window last.
        """

        def reverse_readings(report):
            for case in report["corners"]:
                case["measurements"].reverse()

        def reverse_reference(report):
            report["measurements"].reverse()
            reverse_readings(report)

        committed = self.module.budget(PROBE)
        with (
            _edited_probe(reverse_readings) as path,
            _edited_reference(self.module, reverse_reference),
        ):
            reordered = self.module.budget(path)
        self.assertEqual(reordered, committed)


class TablesIgnoreTheLiveHarnessLimits(unittest.TestCase):
    PATCHED = {"FALLING_RANGE": (3.31, 3.9), "RISING_RANGE": (3.6, 4.21)}

    def test_no_table_moves_when_the_shared_limits_do(self) -> None:
        """The tables come from the pinned envelopes, not ``harness.uvlo_limits``.

        The issue's perturbation -- the live falling floor raised by 10 mV,
        and the rising ceiling by the same -- on the shared module, with the
        tabulator re-loaded on top so a direct import would bind the patched
        range. Before the fix this moved 15 corner and 19 pair rows.
        """
        limits = _shared_limits()
        for name, patched in self.PATCHED.items():
            self.assertNotEqual(getattr(limits, name), patched, name)
        committed = _tables(_load_tabulator())
        with mock.patch.multiple(limits, **self.PATCHED):
            moved = _tables(_load_tabulator())
        self.assertEqual(moved, committed)


class PlacementReadsTheRecordedWindows(unittest.TestCase):
    EDITED = {"falling_trip_v": (3.31, 3.9), RISING: (3.6, 4.19)}

    def _edit(self, report):
        for name, (lo, hi) in self.EDITED.items():
            _trip(report, name)["limits"] = {"min": lo, "max": hi}

    def test_the_allowance_and_placed_factors_follow_the_envelope(self) -> None:
        """Editing the nominal envelope's ``limits`` moves the placement with them.

        A sandbox copy of the reference envelopes has the falling floor and
        the rising ceiling each raised by 10 mV. Each corner's allowance is
        the README's nearer-edge rule over the edited windows -- the first
        corner's falling allowance is the issue's 59.140 mV -- and the pair
        table's placed factors move. The device table has no placement and
        the pair table's DR-0025 centred factors keep the fixed 98 mV: those
        are unchanged.
        """
        module = _load_tabulator()
        committed = _tables(module)
        with _edited_reference(module, self._edit):
            moved = _tables(module)

        header, corners = moved["corners"]
        column = {name: i for i, name in enumerate(header.split())}
        for row in corners:
            for side, (lo, hi) in zip("FR", self.EDITED.values()):
                with self.subTest(corner=row[:2], trip=side):
                    zero = row[column[f"zero_{side}_V"]]
                    self.assertAlmostEqual(
                        row[column[f"allowance_{side}_V"]],
                        min(zero - lo, hi - zero) / 3,
                        places=12,
                    )
        self.assertEqual(f"{corners[0][column['allowance_F_V']]:.9g}", "0.0591395126")

        self.assertEqual(moved["devices"], committed["devices"])

        columns = moved["pairs"][0].split()
        centred = [i for i, c in enumerate(columns) if c.startswith("centred_")]
        placed = [i for i, c in enumerate(columns) if c.startswith("placed_")]
        self.assertEqual((len(centred), len(placed)), (2, 2), columns)
        for row, before in zip(moved["pairs"][1], committed["pairs"][1]):
            self.assertEqual(
                [row[i] for i in centred], [before[i] for i in centred], row[:3]
            )
        self.assertNotEqual(
            [[row[i] for i in placed] for row in moved["pairs"][1]],
            [[row[i] for i in placed] for row in committed["pairs"][1]],
        )


class IncompleteWindowsAreRefused(unittest.TestCase):
    EDITS = (
        ("measurement removed", lambda r: r["measurements"].remove(_trip(r, RISING))),
        ("limits null", lambda r: setitem(_trip(r, RISING), "limits", None)),
        ("limits empty", lambda r: setitem(_trip(r, RISING), "limits", {})),
        ("min absent", lambda r: _trip(r, RISING)["limits"].pop("min")),
        ("max null", lambda r: setitem(_trip(r, RISING)["limits"], "max", None)),
        ("min nan", lambda r: setitem(_trip(r, RISING)["limits"], "min", float("nan"))),
        (
            "max infinite",
            lambda r: setitem(_trip(r, RISING)["limits"], "max", float("inf")),
        ),
        ("min a string", lambda r: setitem(_trip(r, RISING)["limits"], "min", "3.6")),
    )

    def test_a_trip_without_finite_min_and_max_stops_the_replay(self) -> None:
        """Each incomplete window raises the window error before opening the campaign."""
        module = _load_tabulator()
        for label, edit in self.EDITS:
            with (
                self.subTest(edit=label),
                _edited_reference(module, edit, include_campaign=False),
                self.assertRaisesRegex(
                    ValueError, f"{RISING}: expected finite min/max limits"
                ),
            ):
                module.budget(PROBE)


if __name__ == "__main__":
    unittest.main()
