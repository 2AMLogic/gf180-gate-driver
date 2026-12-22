#!/usr/bin/env python3
"""The resized-mirror prediction is the #1214 budget under two scalings.

    python3 sim/test_mirror_budget.py

Standard-library ``unittest`` only, PDK-free and ngspice-free, like
``test_trip_budget.py`` beside it. ``uvlo-reference-study/klt/mirror_budget.py``
reads the committed device budget and applies, to each device the variant
resizes, the deck's Pelgrom sigma at the new geometry and the measured gm/Id
ratio; everything else passes through. These checks read output: the
published per-corner figures at tt/27 C, the identity that makes them (a
root-sum-square of the budget's terms), and the things that would silently
flatter the prediction -- a slope scaled where it should not be, a device
dropped from the sum, or a campaign envelope misread.
"""

from __future__ import annotations

import importlib.util
import math
import pathlib
import sys
import tempfile
import unittest

SIM = pathlib.Path(__file__).resolve().parent
STUDY_KLT = SIM / "uvlo-reference-study" / "klt"
SCRIPT = STUDY_KLT / "mirror_budget.py"
ENVELOPES = STUDY_KLT.parent / "envelopes"
STUDY4 = ENVELOPES / "20261221-bbe0897-klt-sim-uvlo-bandgap-pdk-r-bigpair-mc.json"
TRIPS = ("F", "R")


def _load():
    """A fresh ``mirror_budget.py``, never a cached module."""
    spec = importlib.util.spec_from_file_location("mirror_budget", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class PredictionReadsTheCommittedBudget(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.budget = _load()

    def test_the_published_tt_27c_figures(self) -> None:
        """The netlist header's prediction at tt/27 C: 0.049 / 0.052 V
        predicted, 0.041 / 0.044 V of it the mirror's, against the budget's
        0.500 / 0.536 V; one row per corner of the 15."""
        table = {(process, temp): row for process, temp, row in self.budget.predicted()}
        row = table[("tt", 27)]
        for got, want in zip(row["budget"], (0.500, 0.536)):
            self.assertAlmostEqual(got, want, places=3)
        for got, want in zip(row["predicted"], (0.049, 0.052)):
            self.assertAlmostEqual(got, want, places=3)
        for got, want in zip(row["groups"]["mirror"], (0.041, 0.044)):
            self.assertAlmostEqual(got, want, places=3)
        self.assertEqual(len(table), 15)
        self.assertEqual(len(self.budget.predicted()), 15)

    def test_the_sum_is_the_budget_under_two_scalings(self) -> None:
        """Per corner, each trip's predicted variance is the sum over every
        MOS term of the budget's, a resized device's scaled by its new
        Pelgrom sigma over the budget's and by its gm/Id ratio squared; no
        term of the budget is left out."""
        for (process, temp), corner in self.budget.rows().items():
            got = self.budget.terms(corner)["predicted"]
            want = [0.0, 0.0]
            for term in corner:
                resized = self.budget.RESIZED.get(term["device"])
                for i, trip in enumerate(TRIPS):
                    sigma = abs(float(term[f"slope_{trip}"])) * float(term["model_sigma"])
                    if resized:
                        model, _, new, ratio = resized
                        sigma = (
                            sigma
                            * self.budget.model_sigma(model, *new, term["parameter"])
                            / float(term["model_sigma"])
                            * ratio
                        )
                    want[i] += sigma**2
            # The budget CSV carries ten significant digits, and the script
            # sums its published sigmas where this sums slope x model sigma.
            for a, b in zip(got, (math.sqrt(v) for v in want)):
                self.assertAlmostEqual(a, b, delta=1e-9, msg=f"{process}/{temp}")

    def test_every_resized_device_is_in_the_budget(self) -> None:
        """The seven devices the prediction resizes are each in the budget at
        every corner; the five the variant lengthens carry both of the PMOS
        mechanisms, the input pair its threshold term alone."""
        for corner in self.budget.rows().values():
            seen = {(row["device"], row["parameter"]) for row in corner}
            for device, (model, _, _, _) in self.budget.RESIZED.items():
                mechanisms = ("delvto", "mulu0") if model == "pfet_06v0" else ("delvto",)
                for mechanism in mechanisms:
                    self.assertIn((device, mechanism), seen)

    def test_area_alone_leaves_the_slopes_alone(self) -> None:
        """With the slopes held at the budget's the prediction is the
        area-only column, about 0.147 / 0.157 V at tt/27 C -- three times the
        gm/Id-scaled figure, which is the point of the longer channel."""
        corner = self.budget.rows()[("tt", 27)]
        plain = self.budget.terms(corner)
        area = self.budget.terms(corner, area_only=True)
        self.assertEqual(plain["area"], area["predicted"])
        self.assertEqual(plain["budget"], area["budget"])
        for scaled, unscaled in zip(plain["predicted"], area["predicted"]):
            self.assertGreater(unscaled / scaled, 2.9)
            self.assertLess(unscaled / scaled, 3.1)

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


if __name__ == "__main__":
    sys.exit(unittest.main())
