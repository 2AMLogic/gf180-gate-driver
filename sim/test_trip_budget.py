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
RISING = "rising_trip_v"
#: The reading the replay looks up first, and the one single readings edit.
FIRST = "tt/novdd/-40C/params:probe=-33"
CASE = "tt/novdd/27C/params:probe=1"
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
