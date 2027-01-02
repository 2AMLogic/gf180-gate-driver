"""A device runner's record must say only what its own run found.

Issue #2402: both device runners compute the `Overall` word but used to
follow it with a fixed sentence saying the checks held, so a `FAIL` record
contradicted itself -- and records are append-only, so that could not be
edited out.

Issue #2480: the rest of their fixed text did the same thing on every rerun.
It called the record the first one, credited the run to the issue that wrote
the script, and stated results nothing in the run computed.

PDK- and ngspice-free: `build_record` only reads the results mapping.
"""

from __future__ import annotations

import copy
import datetime as dt
import importlib.util
import re
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

SIM_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SIM_DIR))

from harness import evidence_lint  # noqa: E402

STAMP = dt.datetime(2026, 1, 2, 3, 4, 5, tzinfo=dt.timezone.utc)
PDK = SimpleNamespace(variant="gf180mcuD", path="/nonexistent/gf180mcuD")


def _load(directory: str, script: str):
    spec = importlib.util.spec_from_file_location(
        f"_verdict_{script[:-3]}", SIM_DIR / directory / script
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


LOW_SIDE = _load("low-side-power-switch", "run_low_side_power_switch.py")
MV_FET = _load("device-mv-fet", "run_device_mv_fet.py")


def _overall(module, results):
    """(the record's one `Overall` line, build_record's second return value)."""
    body, summary = module.build_record(
        "20260102-030405-abcdef0", STAMP, PDK, "ngspice-47 : fake", results
    )
    closing = [line for line in body.splitlines() if line.startswith("- **Overall:")]
    assert len(closing) == 1, closing
    return closing[0], summary


def _low_side_results():
    """A grid every check accepts: Ron.W falls with Vgs, rises with
    temperature, and n06 at `tt`/5.0 V sits mid-way in DR0008's bracket."""
    ref = LOW_SIDE.DR0008_N06_TYPICAL
    results = {}
    for index, corner in enumerate(LOW_SIDE.CORNER_NAMES):
        for temp in LOW_SIDE.TEMPS:
            mid = (ref[5.4][temp] + ref[4.5][temp]) / 2 * (1 + 0.01 * index)
            n06 = {5.0: mid, 4.2: mid * 1.2, 3.6: mid * 1.5}
            results[(corner, temp)] = {
                "ron_w_ohmmm": {
                    "n06": n06,
                    "p06": {vgs: 3 * value for vgs, value in n06.items()},
                },
                "fb_vf_v": {i: 0.9 + 0.1 * i for i in LOW_SIDE.FB_CURRENTS_A},
            }
    return results


def _mv_fet_results():
    """Every device reads exactly its published typical at every point."""
    point = {
        "vt": {suf: spec["vt"][1] for suf, spec in MV_FET.DEVICES.items()},
        "idsat_a": {
            suf: spec["idsat"][1] * spec["w"] * 1e-6
            for suf, spec in MV_FET.DEVICES.items()
        },
        "ioff_a": {
            suf: spec["ioff"][1] * spec["w"] * 1e-12
            for suf, spec in MV_FET.DEVICES.items()
        },
        "cgg_f": dict.fromkeys(MV_FET.DEVICES, 20.0),
        "cgd_f": dict.fromkeys(MV_FET.DEVICES, 5.0),
        "ron_ohm": {suf: {75: 300.0, 90: 250.0, 100: 230.0} for suf in MV_FET.DEVICES},
    }
    return {
        (section, temp): copy.deepcopy(point)
        for section in MV_FET.SECTIONS
        for temp in MV_FET.TEMPS
    }


class LowSideOverallLine(unittest.TestCase):
    def test_a_clean_grid_passes_and_reports_no_anomalies(self):
        line, anomalies = _overall(LOW_SIDE, _low_side_results())
        self.assertEqual(anomalies, [])
        self.assertTrue(line.startswith("- **Overall: PASS** — anomalies: none. "), line)

    def _assert_fails_naming(self, results, expected):
        line, anomalies = _overall(LOW_SIDE, results)
        self.assertIn(expected, anomalies)
        self.assertTrue(
            line.startswith(f"- **Overall: FAIL** — anomalies: {'; '.join(anomalies)}. "),
            line,
        )
        self.assertNotRegex(line, r"(?i)\b(hold|holds|pass|passes|passed)\b")

    def test_a_point_outside_the_dr0008_bracket_fails_and_is_named(self):
        results = _low_side_results()
        ron = results[("tt", 27.0)]["ron_w_ohmmm"]["n06"]
        ron[5.0] = LOW_SIDE.DR0008_N06_TYPICAL[5.4][27.0] - 0.001
        self._assert_fails_naming(
            results,
            "n06 Vgs=5.0V Ron.W at tt/27C is outside DR0008's 5.4V..4.5V bracket",
        )

    def test_an_unresolved_diode_reading_fails_and_is_named(self):
        results = _low_side_results()
        results[("ss", 125.0)]["fb_vf_v"][1.0] = None
        self._assert_fails_naming(
            results, "diode Vf at 1.0 A not resolved at every grid point"
        )

    def test_ron_rising_with_vgs_fails_and_is_named(self):
        results = _low_side_results()
        ron = results[("ff", -40.0)]["ron_w_ohmmm"]["p06"]
        ron[5.0] = ron[4.2] * 1.01
        self._assert_fails_naming(
            results, "p06 Ron.W not monotonic in Vgs at ff/-40C"
        )

    def test_ron_falling_with_temperature_fails_and_is_named(self):
        results = _low_side_results()
        cold = results[("sf", -40.0)]["ron_w_ohmmm"]["n06"][3.6]
        results[("sf", 27.0)]["ron_w_ohmmm"]["n06"][3.6] = cold * 0.99
        self._assert_fails_naming(
            results, "n06 Ron.W not monotonic in temperature at sf/Vgs=3.6V"
        )

    def test_every_anomaly_is_named_when_several_checks_fail(self):
        results = _low_side_results()
        results[("tt", 125.0)]["ron_w_ohmmm"]["n06"][5.0] = (
            LOW_SIDE.DR0008_N06_TYPICAL[4.5][125.0] + 0.001
        )
        results[("fs", 27.0)]["fb_vf_v"][0.1] = None
        line, anomalies = _overall(LOW_SIDE, results)
        self.assertEqual(len(anomalies), 2, anomalies)
        for anomaly in anomalies:
            self.assertIn(anomaly, line)


class MvFetOverallLine(unittest.TestCase):
    def test_typical_readings_pass(self):
        line, verdicts = _overall(MV_FET, _mv_fet_results())
        self.assertEqual(
            {v for per_device in verdicts.values() for v in per_device.values()},
            {"PASS"},
        )
        self.assertTrue(line.startswith("- **Overall: PASS** (Vt/Idsat/Ioff are graded at "), line)

    def _assert_fails(self, results, device, quantity, verdict="FAIL"):
        line, verdicts = _overall(MV_FET, results)
        self.assertEqual(verdicts[device][quantity], verdict)
        self.assertTrue(line.startswith("- **Overall: FAIL** ("), line)
        self.assertNotRegex(line, r"(?i)\b(hold|holds|pass|passes|passed)\b")

    def test_a_threshold_outside_the_pdk_window_fails(self):
        results = _mv_fet_results()
        results[("typical", 27.0)]["vt"]["n06"] = MV_FET.DEVICES["n06"]["vt"][2] + 0.01
        self._assert_fails(results, "n06", "vt")

    def test_an_unresolved_threshold_fails(self):
        results = _mv_fet_results()
        results[("typical", 27.0)]["vt"]["p33"] = None
        self._assert_fails(results, "p33", "vt", "ERROR (no crossing found)")

    def test_a_current_outside_the_pdk_window_fails(self):
        for quantity, scale in (("idsat", 1e-6), ("ioff", 1e-12)):
            with self.subTest(quantity=quantity):
                results = _mv_fet_results()
                spec = MV_FET.DEVICES["n05"]
                results[("typical", 27.0)][f"{quantity}_a"]["n05"] = (
                    spec[quantity][2] * 1.5 * spec["w"] * scale
                )
                self._assert_fails(results, "n05", quantity)

    def test_off_typical_points_are_not_graded(self):
        results = _mv_fet_results()
        results[("ff", -40.0)]["vt"]["n06"] = MV_FET.DEVICES["n06"]["vt"][0] - 0.2
        line, _ = _overall(MV_FET, results)
        self.assertTrue(line.startswith("- **Overall: PASS** ("), line)


def _body(module, results):
    """The record `module` renders for `results`."""
    body, _ = module.build_record(
        "20260102-030405-abcdef0", STAMP, PDK, "ngspice-47 : fake", results
    )
    return body


class RecordsSayOnlyWhatTheRunFound(unittest.TestCase):
    """Issue #2480: no fixed sentence may describe a result, or call the
    record the first one. Each grid below contradicts the sentence that used
    to be printed whatever the run measured."""

    def _bodies(self):
        return (
            ("low-side-power-switch", _body(LOW_SIDE, _low_side_results())),
            ("device-mv-fet", _body(MV_FET, _mv_fet_results())),
        )

    def test_the_trailer_claims_no_history_for_the_run(self):
        for name, body in self._bodies():
            with self.subTest(runner=name):
                fields, duplicates = evidence_lint.parse_fields(body)
                self.assertEqual(duplicates, [])
                self.assertEqual(
                    [f for f in evidence_lint.REQUIRED_FIELDS if f not in fields], []
                )
                # The harness default (`report.render_record`): nothing is
                # declared superseded unless whoever commits the rerun says so.
                self.assertEqual(fields["Supersedes"].value, "(none)")
                # No issue number: a rerun is not the work of the issue that
                # first wrote the script.
                self.assertEqual(
                    fields["Timestamp / author"].value,
                    "2026-01-02T03:04:05Z, agent-builder",
                )

    def test_no_record_calls_itself_the_first(self):
        for name, body in self._bodies():
            with self.subTest(runner=name):
                self.assertNotRegex(body, r"(?i)\bfirst\b")
                self.assertNotRegex(body, r"(?i)\bsupersedes nothing\b")

    def test_mv_fet_does_not_say_where_the_off_typical_points_landed(self):
        # Every reading here, `ff`/-40C and `ss`/125C included, is the
        # published typical -- inside every window, and the same leakage at
        # every point.
        body = _body(MV_FET, _mv_fet_results())
        for stale in (
            "measurably outside", "orders of magnitude", "expected to fall outside"
        ):
            self.assertNotIn(stale, body)
        self.assertIn(
            "temperature extremes can fall outside a typical-silicon window", body
        )

    def test_low_side_states_no_diode_temperature_coefficient(self):
        # Vf here is identical at all three temperatures, so any slope the
        # record printed would be one the run did not measure.
        results = _low_side_results()
        for current in LOW_SIDE.FB_CURRENTS_A:
            self.assertEqual(
                len({results[("tt", t)]["fb_vf_v"][current] for t in LOW_SIDE.TEMPS}), 1
            )
        body = _body(LOW_SIDE, results)
        self.assertNotIn("mV/°C", body)
        # The caveat that does not depend on the run stays.
        self.assertIn("The model carries no self-heating", body)

    def test_low_side_does_not_compare_against_the_unsourced_spot_check(self):
        body = _body(LOW_SIDE, _low_side_results())
        self.assertNotIn("spot-check", body)
        # The two readings that paragraph quoted are still in the `nfet_06v0`
        # Ron.W table, whose rows come first: `Vgs`, then `tt` at -40/27/125C.
        ron = _low_side_results()[("tt", 27.0)]["ron_w_ohmmm"]["n06"]
        for vgs, label in ((5.0, "fresh cell"), (3.6, "end of discharge")):
            row = next(
                line for line in body.splitlines()
                if line.startswith(f"| {vgs:g} V ({label}) |")
            )
            self.assertEqual(row.split("|")[3].strip(), f"{ron[vgs]:.4f}")


if __name__ == "__main__":
    unittest.main()
