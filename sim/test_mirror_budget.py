#!/usr/bin/env python3
"""The resized-mirror prediction is the #1214 budget under two scalings.

    python3 sim/test_mirror_budget.py

Check the pre-run prediction, the threshold and mobility estimates, and
the sweep against the committed device budget, that no corner lists a term
twice, and that the comparison pairs each estimate with the campaign
summary at its own corner. The tests run without a PDK.
"""

from __future__ import annotations

import contextlib
import io
import json
import math
import pathlib
import sys
import tempfile
import unittest

SIM = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(SIM))
from gen_requests_testlib import _load_by_path  # noqa: E402

STUDY_KLT = SIM / "uvlo-reference-study" / "klt"
SCRIPT = STUDY_KLT / "mirror_budget.py"
ENVELOPES = STUDY_KLT.parent / "envelopes"
STUDY4 = ENVELOPES / "20261221-bbe0897-klt-sim-uvlo-bandgap-pdk-r-bigpair-mc.json"
TRIPS = ("F", "R")
# The variant's model and drawn L and W (um): the mirror and load at 20 um and
# study 4's input pair. Then gm/Id at 20 um over its value at 2 um, for the
# mirror and for the load.
PMOS, PAIR = ("pfet_06v0", 20, 5), ("nfet_06v0", 10, 50)
MIRROR_GM_ID, LOAD_GM_ID = 0.2843, 0.3075
#: Each resized term's geometry and the factor on its budget slope: the gm/Id
#: ratio for a PMOS threshold, one for mobility and for the input pair. Listed
#: term by term and not derived from the script's device groups, so that a
#: device the script puts in the wrong group disagrees with this table.
RESIZED_TERMS = {
    ("MP1", "delvto"): (PMOS, MIRROR_GM_ID), ("MP1", "mulu0"): (PMOS, 1.0),
    ("MP2", "delvto"): (PMOS, MIRROR_GM_ID), ("MP2", "mulu0"): (PMOS, 1.0),
    ("MP3", "delvto"): (PMOS, MIRROR_GM_ID), ("MP3", "mulu0"): (PMOS, 1.0),
    ("MALP1", "delvto"): (PMOS, LOAD_GM_ID), ("MALP1", "mulu0"): (PMOS, 1.0),
    ("MALP2", "delvto"): (PMOS, LOAD_GM_ID), ("MALP2", "mulu0"): (PMOS, 1.0),
    ("MAMP1", "delvto"): (PAIR, 1.0),
    ("MAMP2", "delvto"): (PAIR, 1.0),
}


def _load():
    """A fresh ``mirror_budget.py``, never a cached module."""
    return _load_by_path(SCRIPT, "mirror_budget")


class PredictionReadsTheCommittedBudget(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.budget = _load()

    def test_the_pre_run_prediction_in_the_netlist_header(self) -> None:
        table = {(p, t): row for p, t, row in self.budget.predicted(self.budget.rows(), pre_run=True)}
        self.assertEqual(len(table), 15)
        row = table[("tt", 27)]
        for key, expected in (("budget", (0.500, 0.536)), ("predicted", (0.049, 0.052))):
            for got, want in zip(row[key], expected):
                self.assertAlmostEqual(got, want, places=3)
        for got, want in zip(row["groups"]["mirror"], (0.041, 0.044)):
            self.assertAlmostEqual(got, want, places=3)

    def _assert_matches(self, got, want, what) -> None:
        """``got`` is ``want`` to rounding, whatever its size: the resized
        terms' slopes span six decades."""
        self.assertAlmostEqual(got, want, delta=want * 1e-9, msg=what)

    def test_every_corner_lists_no_term_twice_and_rescales_the_resized_ones(self) -> None:
        """At each of the 15 corners the budget lists no term twice, every
        resized term is there and takes its own sigma and slope factor, and
        the area and corrected totals are the root-sum-square of those terms
        and the other devices' recorded ones."""
        for (process, temp), corner in self.budget.rows().items():
            with self.subTest(corner=f"{process}/{temp}C"):
                by_term = {(row["device"], row["parameter"]): row for row in corner}
                self.assertEqual(len(by_term), len(corner), "a term is listed twice")
                area, corrected = [0.0, 0.0], [0.0, 0.0]
                for term, (geometry, slope_factor) in RESIZED_TERMS.items():
                    self.assertIn(term, by_term.keys())
                    row = by_term.pop(term)
                    sigma = self.budget.model_sigma(*geometry, term[1])
                    alone = self.budget.terms([row])
                    for i, trip in enumerate(TRIPS):
                        resized = abs(float(row[f"slope_{trip}"])) * sigma
                        self._assert_matches(alone["area"][i], resized, (*term, trip))
                        self._assert_matches(
                            alone["predicted"][i], resized * slope_factor, (*term, trip)
                        )
                        area[i] += resized**2
                        corrected[i] += (resized * slope_factor) ** 2
                # What is left in by_term is every device the variant keeps.
                total = self.budget.terms(corner)
                for i, trip in enumerate(TRIPS):
                    kept = sum(float(row[f"sigma_{trip}_V"]) ** 2 for row in by_term.values())
                    self._assert_matches(total["area"][i], math.sqrt(area[i] + kept), trip)
                    self._assert_matches(
                        total["predicted"][i], math.sqrt(corrected[i] + kept), trip
                    )

    def test_area_alone_holds_slopes_fixed(self) -> None:
        corner = self.budget.rows()[("tt", 27)]
        row = self.budget.terms(corner, area_only=True)
        self.assertEqual(row["predicted"], row["area"])
        for got, want in zip(row["area"], (0.147, 0.157)):
            self.assertAlmostEqual(got, want, places=3)

    def test_length_sweep_uses_the_sized_geometry_and_its_gm_id_ratios(self) -> None:
        self.assertEqual(set(self.budget.GM_ID_RATIOS), set(range(2, 21, 2)))
        corners = self.budget.rows()
        corner = corners[("tt", 27)]
        at_two = self.budget.terms(corner, length=2)
        self.assertEqual(at_two["predicted"], at_two["area"])
        at_six = [row["predicted"] for _, _, row in self.budget.predicted(corners, length=6)]
        for values, (lo, hi) in zip(zip(*at_six), ((0.143, 0.157), (0.136, 0.173))):
            self.assertAlmostEqual(min(values), lo, places=3)
            self.assertAlmostEqual(max(values), hi, places=3)
        for got, want in zip(self.budget.terms(corner)["predicted"], (0.050, 0.053)):
            self.assertAlmostEqual(got, want, places=3)

    def test_an_undeclared_budget_is_refused(self) -> None:
        """A CSV that is not the 15-corner budget stops the script."""
        with tempfile.TemporaryDirectory() as scratch:
            path = pathlib.Path(scratch) / "budget.csv"
            path.write_text("process,temp_C,device,parameter,slope_F,slope_R\n")
            with self.assertRaisesRegex(ValueError, "15-corner"):
                self.budget.rows(path)


class TheComparisonReadsTheCampaignEnvelope(unittest.TestCase):
    def test_study_fours_per_corner_statistics_are_read_as_published(self) -> None:
        """``measured()`` reads the per-corner mean and sigma the README's
        study-4 table quotes off its committed envelope: ``tt/-40C`` falling
        3.578 ± 0.503 V, ``ss/-40C`` rising 4.223 ± 0.534 V."""
        stats = _load().measured(STUDY4)
        self.assertEqual(len(stats), 15)
        for (process, temp), name, mean, sigma in (
            (("tt", -40), "falling_trip_v", 3.5781203652208418, 0.5032979618159971),
            (("ss", -40), "rising_trip_v", 4.223, 0.534),
        ):
            got_mean, got_sigma = stats[(process, temp)][name]
            self.assertAlmostEqual(got_mean, mean, places=3)
            self.assertAlmostEqual(got_sigma, sigma, places=3)


def _with_27_5C(measurements, *, first, omit=None):
    """``measurements`` with a ``27.5C`` summary beside every ``27C`` one.

    The added summary is 0.1 V higher in the mean and twice the sigma, so it
    prints differently wherever it is read. It goes ahead of the ``27C``
    summary when ``first``, after it otherwise. ``omit``, a ``(process,
    measurement name)``, leaves that one ``27C`` summary out.
    """
    grown = []
    for measurement in measurements:
        rows = []
        for row in measurement["monte_carlo"]["by_corner"]:
            process, supply, temp = row["corner_id"].split("/")
            if temp != "27C":
                rows.append(row)
                continue
            added = dict(
                row,
                corner_id=f"{process}/{supply}/27.5C",
                mean=row["mean"] + 0.1,
                stddev=row["stddev"] * 2,
            )
            kept = [] if (process, measurement["name"]) == omit else [row]
            rows += [added, *kept] if first else [*kept, added]
        grown.append(
            {**measurement, "monte_carlo": {**measurement["monte_carlo"], "by_corner": rows}}
        )
    return grown


class TheComparisonPairsEachCornerWithItsOwnSummary(unittest.TestCase):
    """A summary at ``27.5C`` is not the ``27C`` corner's (issue #2376).

    Each report here is study 4's committed measurement summaries, which are
    all ``--compare`` reads of an envelope, written to a scratch file.
    """

    @classmethod
    def setUpClass(cls) -> None:
        cls.budget = _load()
        cls.measurements = cls.budget.read_report(STUDY4)["measurements"]
        scratch = tempfile.TemporaryDirectory()
        cls.addClassCleanup(scratch.cleanup)
        cls.report = pathlib.Path(scratch.name) / "report.json"

    def _write(self, measurements) -> pathlib.Path:
        """A report of ``measurements``, at the scratch path."""
        self.report.write_text(json.dumps({"measurements": measurements}))
        return self.report

    def _compare(self, envelope, printed) -> None:
        """Run ``--compare`` over ``envelope`` with its output in ``printed``."""
        with contextlib.redirect_stdout(printed):
            self.budget.main(["--compare", str(envelope)])

    def test_a_27_5C_summary_changes_nothing_in_either_order(self) -> None:
        committed = io.StringIO()
        self._compare(STUDY4, committed)
        self.assertIn("| `tt/27C` |", committed.getvalue())
        for first in (False, True):
            with self.subTest(first=first):
                grown = _with_27_5C(self.measurements, first=first)
                ids = [row["corner_id"] for row in grown[0]["monte_carlo"]["by_corner"]]
                self.assertEqual(len(ids), 20)
                self.assertEqual(
                    ids.index("tt/novdd/27.5C") < ids.index("tt/novdd/27C"), first
                )
                report = self._write(grown)
                printed = io.StringIO()
                self._compare(report, printed)
                self.assertEqual(printed.getvalue(), committed.getvalue())
                self.assertEqual(self.budget.measured(report), self.budget.measured(STUDY4))

    def test_a_missing_27C_summary_stops_the_comparison_before_the_header(self) -> None:
        """Each of the ten ``27C`` trip summaries, left out one at a time
        beside its ``27.5C`` neighbor, stops the table and nothing prints."""
        omissions = [
            (process, name)
            for process in ("tt", "ff", "ss", "fs", "sf")
            for name in ("falling_trip_v", "rising_trip_v")
        ]
        for omit in omissions:
            for first in (False, True):
                with self.subTest(omit=omit, first=first):
                    report = self._write(_with_27_5C(self.measurements, first=first, omit=omit))
                    printed = io.StringIO()
                    with self.assertRaises(KeyError):
                        self._compare(report, printed)
                    self.assertEqual(printed.getvalue(), "")


if __name__ == "__main__":
    unittest.main()
