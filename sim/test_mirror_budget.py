#!/usr/bin/env python3
"""The resized-mirror prediction is the #1214 budget under two scalings.

    python3 sim/test_mirror_budget.py

Check the pre-run prediction, the threshold and mobility estimates, and
the sweep against the committed device budget. The tests run without a PDK.
"""

from __future__ import annotations

import importlib.util
import math
import pathlib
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

    def test_the_pre_run_prediction_in_the_netlist_header(self) -> None:
        table = {(p, t): row for p, t, row in self.budget.predicted(self.budget.rows(), pre_run=True)}
        self.assertEqual(len(table), 15)
        row = table[("tt", 27)]
        for key, expected in (("budget", (0.500, 0.536)), ("predicted", (0.049, 0.052))):
            for got, want in zip(row[key], expected):
                self.assertAlmostEqual(got, want, places=3)
        for got, want in zip(row["groups"]["mirror"], (0.041, 0.044)):
            self.assertAlmostEqual(got, want, places=3)

    def test_mirror_and_load_scale_threshold_and_mobility_separately(self) -> None:
        corner = self.budget.rows()[("tt", 27)]
        terms = {(r["device"], r["parameter"]): r for r in corner}
        ratios = {
            "MP1": 0.2843, "MP2": 0.2843, "MP3": 0.2843,
            "MALP1": 0.3075, "MALP2": 0.3075,
        }
        for device, threshold_ratio in ratios.items():
            for mechanism, ratio in (("delvto", threshold_ratio), ("mulu0", 1.0)):
                with self.subTest(device=device, mechanism=mechanism):
                    term = terms[device, mechanism]
                    prediction = self.budget.terms([term])
                    sigma = self.budget.model_sigma("pfet_06v0", 20, 5, mechanism)
                    for i, trip in enumerate(TRIPS):
                        area_term = abs(float(term[f"slope_{trip}"])) * sigma
                        self.assertAlmostEqual(prediction["predicted"][i], area_term * ratio)
                        self.assertAlmostEqual(prediction["area"][i], area_term)

    def test_corrected_total_includes_the_pair_and_unresized_devices(self) -> None:
        for (process, temp), corner in self.budget.rows().items():
            variances = [0.0, 0.0]
            for row in corner:
                device, mechanism = row["device"], row["parameter"]
                for i, trip in enumerate(TRIPS):
                    slope = float(row[f"slope_{trip}"])
                    if device in ("MAMP1", "MAMP2"):
                        term = slope * self.budget.model_sigma("nfet_06v0", 10, 50, mechanism)
                    elif device in ("MP1", "MP2", "MP3", "MALP1", "MALP2"):
                        term = slope * self.budget.model_sigma("pfet_06v0", 20, 5, mechanism)
                        if mechanism == "delvto":
                            term *= 0.3075 if device.startswith("MALP") else 0.2843
                    else:
                        term = float(row[f"sigma_{trip}_V"])
                    variances[i] += term**2
            got = self.budget.terms(corner)["predicted"]
            for value, variance in zip(got, variances):
                self.assertAlmostEqual(value, math.sqrt(variance), msg=f"{process}/{temp}")

    def test_every_corner_contains_both_pmos_mechanisms_and_the_input_pair(self) -> None:
        for corner in self.budget.rows().values():
            seen = {(row["device"], row["parameter"]) for row in corner}
            for device in ("MP1", "MP2", "MP3", "MALP1", "MALP2"):
                self.assertIn((device, "delvto"), seen)
                self.assertIn((device, "mulu0"), seen)
            for device in ("MAMP1", "MAMP2"):
                self.assertIn((device, "delvto"), seen)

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


if __name__ == "__main__":
    unittest.main()
