#!/usr/bin/env python3
"""A sample set reads the same compressed as plain, in both scripts that open one.

    python3 sim/test_harness_klt_report.py

Standard-library ``unittest`` only, PDK-free and ngspice-free: both readers
are arithmetic over committed JSON, so this runs on the bare ``test`` runner
in ``.github/workflows/ci.yml``.

Why this file exists (issue #1371)
-----------------------------------

A seeded Monte Carlo campaign's sample set -- the ``klt sim`` report with one
entry per sample -- is about 25 MB as indented JSON. ``klt sim --report-out
<name>.json.gz`` writes the same envelope gzip-compressed, about 1.4 MB, and
new sample sets are committed in that form (the convention is stated beside
the file table of ``sim/uvlo-reference-study/README.md``). Two scripts open a
sample set, ``mirror_budget.py`` (``--compare``) and ``trip_budget.py`` (its
reference campaign), and both opened it as plain text.

No compressed fixture is committed: a committed sample set is compressed into
a temporary directory, with the gzip header the tool writes (klt's
``write_json_file``: no embedded file name, zero timestamp), and each reader
must return from it exactly what it returns from the plain file. The
tabulator is handed the compressed bytes under the ``.json`` name it pins and
the comparison under ``.json.gz``, so the two tests together hold the reader
to the tool's own rule: the gzip magic bytes, not the file name.

Each summary is read once (issue #2422)
---------------------------------------

Both scripts take a campaign's per-corner statistics from
``measurements[].monte_carlo.by_corner[]``, and each indexed those rows its
own way: ``mirror_budget.py`` by corner and then measurement,
``trip_budget.py`` by measurement and then corner. Each kept the last of two
summaries of one trip at one corner. The resized-mirror campaign's falling
summary at ``tt/novdd/27C``, added to the reference campaign's ahead of the
committed row and then after it, moved that corner's falling sigma in the
comparison from 0.505 V to 0.054 V and the tabulator's ``error_F_pct`` from
-0.89% to +828.56%, with nothing reported either way.

Both now take their rows from ``monte_carlo_summaries`` beside
``read_report``, which refuses a second summary of a trip it was asked for at
a corner it was asked for, whether a second row in the block or a second
block. The checks write the edited summaries to a scratch report and hand it
to both readers: the comparison by path, the tabulator through the same
sandbox the compressed campaign is read in.

One lookup selects a measurement by name (issue #2436)
------------------------------------------------------

The repeated-block half of that refusal is not particular to a campaign. A
report states its measurements in lists, its own and each corner's, and the
tabulator keyed two more of them by name in dictionaries that kept the last
of two entries: the trips read at each corner, and the window recorded for
each trip. ``measurements_by_name`` is that selection and its repeat check
on their own, and ``monte_carlo_summaries`` takes its blocks through it with
the refusal it always gave. The last class reads the lookup directly; what
it stops in the tabulator is checked in ``test_trip_budget.py``.
"""

from __future__ import annotations

import contextlib
import gzip
import io
import json
import pathlib
import re
import tempfile
import unittest
from unittest import mock

from test_mirror_budget import _load as _load_comparison
from test_trip_budget import ENVELOPES, PROBE, _load_tabulator

from harness.klt_report import measurements_by_name, monte_carlo_summaries

#: The #555 reference campaign: the one sample set ``trip_budget.py`` pins by
#: name, and a campaign envelope like any other to ``mirror_budget.py``.
SAMPLE_SET = ENVELOPES / "20261120-e1cfcba-klt-sim-uvlo-bandgap-pdk-r-mc.json"
#: The resized-mirror campaign: the reference's corners and seeds on a circuit
#: with about a tenth of its trip sigma, so a summary from it reads apart.
RESIZED = ENVELOPES / "20261222-9b1415b-klt-sim-uvlo-bandgap-pdk-r-bigmirror-mc.json"
TRIPS = ("falling_trip_v", "rising_trip_v")
CORNER = "tt/novdd/27C"


def _write_compressed(source: pathlib.Path, target: pathlib.Path) -> None:
    """``source`` gzip-compressed, headed as ``klt sim --report-out`` heads one."""
    with open(target, "wb") as raw, gzip.GzipFile(
        filename="", mode="wb", fileobj=raw, mtime=0
    ) as stream:
        stream.write(source.read_bytes())


@contextlib.contextmanager
def _reference_campaign(module, report: pathlib.Path):
    """The tabulator's reference envelopes, with ``report`` as the campaign.

    The tabulator opens the campaign by its pinned name under ``ENVELOPES``,
    so the sandbox holds a link to ``report`` under that ``.json`` name,
    beside a link to the committed nominal trip report.
    """
    trip, campaign = (f"{module.REFERENCE}{stem}.json" for stem in ("trip", "mc"))
    with tempfile.TemporaryDirectory() as tmp, mock.patch.object(
        module, "ENVELOPES", pathlib.Path(tmp)
    ):
        (pathlib.Path(tmp) / trip).symlink_to(ENVELOPES / trip)
        (pathlib.Path(tmp) / campaign).symlink_to(report)
        yield


class BothReadersTakeACompressedSampleSet(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        scratch = tempfile.TemporaryDirectory()
        cls.addClassCleanup(scratch.cleanup)
        cls.compressed = pathlib.Path(scratch.name) / (SAMPLE_SET.name + ".gz")
        _write_compressed(SAMPLE_SET, cls.compressed)

    def test_the_fixture_is_the_committed_sample_set_compressed(self) -> None:
        """What the readers are fed is gzip, and holds the committed bytes."""
        self.assertEqual(self.compressed.read_bytes()[:2], b"\x1f\x8b")
        with gzip.open(self.compressed) as stream:
            self.assertEqual(stream.read(), SAMPLE_SET.read_bytes())

    def test_the_comparison_reads_the_same_per_corner_statistics(self) -> None:
        """``mirror_budget.measured()``, the reader behind ``--compare``."""
        budget = _load_comparison()
        plain = budget.measured(SAMPLE_SET)
        self.assertEqual(len(plain), 15)
        self.assertEqual(budget.measured(self.compressed), plain)

    def test_the_tabulator_prints_the_same_tables_over_a_compressed_campaign(
        self,
    ) -> None:
        """``trip_budget.budget()`` with its reference campaign compressed.

        The sandbox holds the compressed bytes under the ``.json`` name the
        tabulator pins.
        """
        module = _load_tabulator()
        self.assertEqual(f"{module.REFERENCE}mc.json", SAMPLE_SET.name)
        committed = module.budget(PROBE)
        with _reference_campaign(module, self.compressed):
            compressed = module.budget(PROBE)
        self.assertEqual(compressed, committed)


def _block(measurements, name):
    """The one measurement block called ``name``."""
    (block,) = (m for m in measurements if m["name"] == name)
    return block


def _summary(block, corner_id=CORNER):
    """The one summary ``block`` holds at ``corner_id``."""
    rows = block["monte_carlo"]["by_corner"]
    (row,) = (r for r in rows if r["corner_id"] == corner_id)
    return row


def _with_rows(block, rows):
    """``block`` with ``rows`` as its per-corner summaries."""
    return {**block, "monte_carlo": {**block["monte_carlo"], "by_corner": rows}}


def _placed(items, extra, *, first):
    """``items`` with ``extra`` ahead of them when ``first``, after otherwise."""
    return [extra, *items] if first else [*items, extra]


class BothReadersTakeEachSummaryOnce(unittest.TestCase):
    """One summary of each trip at each corner, or neither reader prints.

    Each report here is the reference campaign's committed ``environment``,
    which holds the model hash the tabulator checks, and its measurement
    summaries after an edit. The 15,000 samples, which neither reader opens,
    are left out.
    """

    @classmethod
    def setUpClass(cls) -> None:
        cls.comparison = _load_comparison()
        cls.tabulator = _load_tabulator()
        reference = cls.comparison.read_report(SAMPLE_SET)
        cls.environment = reference["environment"]
        cls.measurements = reference["measurements"]
        cls.resized = cls.comparison.read_report(RESIZED)["measurements"]
        scratch = tempfile.TemporaryDirectory()
        cls.addClassCleanup(scratch.cleanup)
        cls.report = pathlib.Path(scratch.name) / "report.json"

    def _write(self, measurements) -> pathlib.Path:
        """A campaign report of ``measurements``, at the scratch path."""
        self.report.write_text(
            json.dumps({"environment": self.environment, "measurements": measurements})
        )
        return self.report

    def _with_block(self, block):
        """The committed measurements, with ``block`` in place of its namesake."""
        return [block if m["name"] == block["name"] else m for m in self.measurements]

    def _seconds(self, name):
        """A second summary of ``name`` at ``CORNER``: (label, row) pairs.

        The resized campaign's, which reads about a tenth of the committed
        sigma, and a copy of the committed one, which reads the same.
        """
        return (
            ("another campaign's", _summary(_block(self.resized, name))),
            ("an equal", dict(_summary(_block(self.measurements, name)))),
        )

    def _compare(self, report) -> str:
        """What ``mirror_budget.py --compare report`` prints."""
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            self.comparison.main(["--compare", str(report)])
        return printed.getvalue()

    def _replay(self, report):
        """``trip_budget.budget()`` with ``report`` as its reference campaign."""
        with _reference_campaign(self.tabulator, report):
            return self.tabulator.budget(PROBE)

    def _assert_both_refuse(self, measurements, message) -> None:
        """Both readers stop on ``measurements`` with exactly ``message``,
        the comparison before it prints its header."""
        report = self._write(measurements)
        refusal = f"^{re.escape(message)}$"
        printed = io.StringIO()
        with self.assertRaisesRegex(ValueError, refusal):
            with contextlib.redirect_stdout(printed):
                self.comparison.main(["--compare", str(report)])
        self.assertEqual(printed.getvalue(), "")
        with self.assertRaisesRegex(ValueError, refusal):
            self._replay(report)

    def test_a_second_summary_at_one_corner_stops_both_readers(self) -> None:
        """A trip summarized twice at ``tt/novdd/27C``, in either order.

        The second summary goes ahead of all fifteen committed rows, then
        after them. Both readers name the trip and the corner, whether the
        two summaries differ or agree.
        """
        for name in TRIPS:
            committed = _block(self.measurements, name)
            rows = committed["monte_carlo"]["by_corner"]
            for label, second in self._seconds(name):
                for first in (True, False):
                    with self.subTest(trip=name, second=label, first=first):
                        grown = _placed(rows, second, first=first)
                        ids = [row["corner_id"] for row in grown]
                        self.assertEqual((len(ids), ids.count(CORNER)), (16, 2))
                        self.assertIs(grown[0 if first else -1], second)
                        self._assert_both_refuse(
                            self._with_block(_with_rows(committed, grown)),
                            f"{name}: duplicate Monte Carlo summary at {CORNER}",
                        )

    def test_a_repeated_trip_measurement_stops_both_readers(self) -> None:
        """A second block under a trip's name, in either order.

        The second block is whole, all fifteen corners, so before the fix
        either reader tabulated it without complaint: it is the committed
        block with the resized campaign's summary at ``tt/novdd/27C``, and
        then an equal copy of the committed block.
        """
        for name in TRIPS:
            committed = _block(self.measurements, name)
            for label, second in self._seconds(name):
                block = _with_rows(
                    committed,
                    [
                        second if row["corner_id"] == CORNER else row
                        for row in committed["monte_carlo"]["by_corner"]
                    ],
                )
                for first in (True, False):
                    with self.subTest(trip=name, second=label, first=first):
                        grown = _placed(self.measurements, block, first=first)
                        names = [m["name"] for m in grown]
                        self.assertEqual((len(names), names.count(name)), (4, 2))
                        self.assertIs(grown[0 if first else -1], block)
                        self._assert_both_refuse(
                            grown, f"{name}: repeated Monte Carlo measurement"
                        )

    def test_a_repeat_neither_reader_selects_changes_nothing(self) -> None:
        """Only a summary a reader asked for has to be the only one.

        ``hysteresis_v`` is no trip and ``tt/novdd/27.5C`` is no study corner
        (issue #2376), so neither is read, however often it appears. The
        repeats sit on both sides of the committed entries, and reading one
        would show: the leading ``hysteresis_v`` block has no summaries to
        open, and the off-grid summaries are 0.1 V higher in the mean and
        twice the sigma.
        """
        hysteresis = _block(self.measurements, "hysteresis_v")
        off_grid = []
        for name in TRIPS:
            committed = _block(self.measurements, name)
            row = _summary(committed)
            stray = dict(
                row,
                corner_id="tt/novdd/27.5C",
                mean=row["mean"] + 0.1,
                stddev=row["stddev"] * 2,
            )
            rows = [stray, *committed["monte_carlo"]["by_corner"], dict(stray)]
            off_grid.append(_with_rows(committed, rows))
        edits = (
            (
                "an unrelated measurement three times",
                [{"name": "hysteresis_v"}, *self.measurements, hysteresis],
            ),
            ("an off-grid summary twice", [*off_grid, hysteresis]),
        )
        statistics = self.comparison.measured(SAMPLE_SET)
        printed = self._compare(SAMPLE_SET)
        tables = self.tabulator.budget(PROBE)
        self.assertIn("| `tt/27C` |", printed)
        for label, measurements in edits:
            with self.subTest(edit=label):
                report = self._write(measurements)
                self.assertEqual(self.comparison.measured(report), statistics)
                self.assertEqual(self._compare(report), printed)
                self.assertEqual(self._replay(report), tables)


class TheLookupReturnsSelectedRowsByCornerAndName(unittest.TestCase):
    """``monte_carlo_summaries`` itself, over a report short enough to read."""

    NAMES = ("fall", "rise")
    POINT = "tt/novdd/27C"

    def setUp(self) -> None:
        """Two measurements with summaries, and one between them with none."""

        def block(name, *corner_ids):
            rows = [{"corner_id": c, "stddev": f"{name} {c}"} for c in corner_ids]
            return {"name": name, "monte_carlo": {"by_corner": rows}}

        fall = block("fall", self.POINT, "tt/novdd/27.5C", "ss/novdd/27C")
        rise = block("rise", self.POINT, "tt/3.3V/27C")
        self.report = {"measurements": [fall, {"name": "unread"}, rise]}
        self.fall = fall["monte_carlo"]["by_corner"]
        self.rise = rise["monte_carlo"]["by_corner"]

    def test_each_selected_row_is_returned_as_the_report_holds_it(self) -> None:
        """By whole corner ID and then name. What was not asked for is not
        returned, and what the report lacks is absent, not an error."""
        selected = monte_carlo_summaries(
            self.report,
            (*self.NAMES, "absent"),
            (self.POINT, "ss/novdd/27C", "ff/novdd/27C"),
        )
        self.assertEqual(
            selected,
            {
                self.POINT: {"fall": self.fall[0], "rise": self.rise[0]},
                "ss/novdd/27C": {"fall": self.fall[2]},
            },
        )
        self.assertIs(selected[self.POINT]["rise"], self.rise[0])
        self.assertIs(selected["ss/novdd/27C"]["fall"], self.fall[2])

    def test_names_and_corner_ids_may_be_any_iterable(self) -> None:
        """A generator and a mapping's keys select what a tuple does."""
        wanted = {self.POINT: ("tt", 27), "ss/novdd/27C": ("ss", 27)}
        self.assertEqual(
            monte_carlo_summaries(self.report, (n for n in self.NAMES), wanted),
            monte_carlo_summaries(self.report, self.NAMES, tuple(wanted)),
        )

    def test_a_second_row_is_refused_only_where_it_is_selected(self) -> None:
        """The error names the measurement and the corner. The same report
        still reads for the other measurement and at the other corner."""
        self.rise.append(dict(self.rise[0]))
        with self.assertRaisesRegex(
            ValueError, f"^rise: duplicate Monte Carlo summary at {self.POINT}$"
        ):
            monte_carlo_summaries(self.report, self.NAMES, [self.POINT])
        self.assertEqual(
            monte_carlo_summaries(self.report, ["fall"], [self.POINT]),
            {self.POINT: {"fall": self.fall[0]}},
        )
        self.assertEqual(
            monte_carlo_summaries(self.report, self.NAMES, ["tt/3.3V/27C"]),
            {"tt/3.3V/27C": {"rise": self.rise[1]}},
        )

    def test_a_second_block_is_refused_only_where_it_is_selected(self) -> None:
        """The error names the measurement, whatever the second block holds.
        The same report still reads for the other measurement."""
        self.report["measurements"] += [{"name": "fall"}, {"name": "unread"}]
        with self.assertRaisesRegex(
            ValueError, "^fall: repeated Monte Carlo measurement$"
        ):
            monte_carlo_summaries(self.report, self.NAMES, [self.POINT])
        self.assertEqual(
            monte_carlo_summaries(self.report, ["rise"], [self.POINT]),
            {self.POINT: {"rise": self.rise[0]}},
        )

    def test_a_repeated_block_is_refused_before_any_row_is_read(self) -> None:
        """A report with both faults is refused for the repeated block.

        The blocks are selected by name first, so the second row in the
        leading block is not reached. Either fault alone keeps its error.
        """
        self.fall.append(dict(self.fall[0]))
        with self.assertRaisesRegex(
            ValueError, f"^fall: duplicate Monte Carlo summary at {self.POINT}$"
        ):
            monte_carlo_summaries(self.report, self.NAMES, [self.POINT])
        self.report["measurements"].append({"name": "fall"})
        with self.assertRaisesRegex(
            ValueError, "^fall: repeated Monte Carlo measurement$"
        ):
            monte_carlo_summaries(self.report, self.NAMES, [self.POINT])


class TheLookupReturnsSelectedMeasurementsByName(unittest.TestCase):
    """``measurements_by_name`` itself, over a list short enough to read."""

    NAMES = ("fall", "rise")
    REPEAT = "stated twice at the test corner"

    def setUp(self) -> None:
        """Two measurements to select, and one between them that is not."""
        self.fall = {"name": "fall", "value": 3.5}
        self.rise = {"name": "rise", "value": 4.0}
        self.unread = {"name": "unread", "value": 0.5}
        self.rows = [self.rise, self.unread, self.fall]

    def test_each_selected_entry_is_returned_as_the_list_holds_it(self) -> None:
        """By name, in the list's order. What was not asked for is not
        returned, and what the list lacks is absent, not an error."""
        selected = measurements_by_name(
            self.rows, (*self.NAMES, "absent"), self.REPEAT
        )
        self.assertEqual(list(selected), ["rise", "fall"])
        self.assertIs(selected["fall"], self.fall)
        self.assertIs(selected["rise"], self.rise)

    def test_names_and_measurements_may_be_any_iterable(self) -> None:
        """A generator and a mapping's keys select what a tuple does."""
        wanted = {"fall": "F", "rise": "R"}
        self.assertEqual(
            measurements_by_name(
                (row for row in self.rows), (n for n in self.NAMES), self.REPEAT
            ),
            measurements_by_name(self.rows, wanted, self.REPEAT),
        )

    def test_a_second_entry_is_refused_in_the_callers_words(self) -> None:
        """The error is the name and the caller's ``repeat``, whether the
        second entry differs, agrees or is the first one again, and on
        either side of it. The same list still reads for the other name."""
        seconds = (
            ("another value", {"name": "fall", "value": 3.3}),
            ("an equal copy", dict(self.fall)),
            ("the same entry", self.fall),
        )
        for label, second in seconds:
            for first in (True, False):
                with self.subTest(second=label, first=first):
                    rows = _placed(self.rows, second, first=first)
                    with self.assertRaisesRegex(
                        ValueError, "^fall: stated twice at the test corner$"
                    ):
                        measurements_by_name(rows, self.NAMES, self.REPEAT)
                    self.assertEqual(
                        measurements_by_name(rows, ["rise"], self.REPEAT),
                        {"rise": self.rise},
                    )

    def test_a_repeat_under_an_unselected_name_is_not_read(self) -> None:
        """Only a name that was asked for has to be the only one. The
        leading repeat has nothing but its name to open."""
        rows = [{"name": "unread"}, *self.rows, dict(self.unread)]
        self.assertEqual(
            measurements_by_name(rows, self.NAMES, self.REPEAT),
            {"fall": self.fall, "rise": self.rise},
        )


if __name__ == "__main__":
    unittest.main()
