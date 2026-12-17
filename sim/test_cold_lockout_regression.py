#!/usr/bin/env python3
"""Tests for the T1 item 5 three-point cold-lockout regression."""

from __future__ import annotations

import contextlib
import copy
import importlib.util
import io
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from itertools import combinations
from unittest import mock

SIM = pathlib.Path(__file__).resolve().parent
REPO = SIM.parent
CORE_KLT = SIM / "gate-driver-core-drive-with-uvlo" / "klt"
UVLO_KLT = SIM / "uvlo-trip-verification" / "klt"
SCRIPT = CORE_KLT / "cold_lockout_regression.py"

BASELINE_DRIVE_MAIN = (
    CORE_KLT / "envelopes" / "20261028-d7a2b69-klt-sim-nominal-main.json"
)
BASELINE_DRIVE_SS = (
    CORE_KLT / "envelopes" / "20261028-d7a2b69-klt-sim-nominal-ss-cold-low.json"
)
BASELINE_UVLO_TRIP = (
    UVLO_KLT / "envelopes" / "20261028-d7a2b69-klt-sim-uvlo-trip.json"
)
REPLAY_DRIVE_SF = (
    CORE_KLT / "envelopes" / "20261213-c35b0902-klt-sim-cold-lockout-sf.json"
)
REPLAY_DRIVE_SS = (
    CORE_KLT / "envelopes" / "20261213-c35b0902-klt-sim-cold-lockout-ss.json"
)
REPLAY_UVLO_TRIP = (
    UVLO_KLT / "envelopes" / "20261213-c35b0902-klt-sim-uvlo-trip-cold-lockout.json"
)


def _load_module():
    spec = importlib.util.spec_from_file_location(
        "cold_lockout_regression_for_test", SCRIPT
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _report_argv(
    *, output_format: str | None = None, **overrides: pathlib.Path | None
) -> list[str]:
    paths = {
        "drive-sf": REPLAY_DRIVE_SF,
        "drive-ss": REPLAY_DRIVE_SS,
        "uvlo-trip": REPLAY_UVLO_TRIP,
        "baseline-drive-main": BASELINE_DRIVE_MAIN,
        "baseline-drive-ss": BASELINE_DRIVE_SS,
        "baseline-uvlo-trip": BASELINE_UVLO_TRIP,
    }
    paths.update(overrides)
    command = ["report"]
    if output_format is not None:
        command.extend(["--format", output_format])
    for name, path in paths.items():
        if path is not None:
            command.extend([f"--{name}", str(path)])
    return command


def _run_report(
    *, output_format: str | None = None, **overrides: pathlib.Path | None
) -> subprocess.CompletedProcess[str]:
    command = [sys.executable, str(SCRIPT)]
    command.extend(_report_argv(output_format=output_format, **overrides))
    return subprocess.run(command, check=False, capture_output=True, text=True, cwd=REPO)


def _rename_measurement(payload: dict, old: str, new: str) -> dict:
    for row in payload["measurements"]:
        if row["name"] == old:
            row["name"] = new
    return payload


class ColdLockoutRequestGenerationTests(unittest.TestCase):
    def test_generate_slices_existing_requests_and_preserves_bounds(self) -> None:
        nominal_main = json.loads((CORE_KLT / "request-nominal-main.json").read_text())
        ss_cold_low = json.loads(
            (CORE_KLT / "request-nominal-ss-cold-low.json").read_text()
        )
        uvlo_trip = json.loads((UVLO_KLT / "request-trip.json").read_text())

        with tempfile.TemporaryDirectory() as tmp:
            out = pathlib.Path(tmp)
            proc = subprocess.run(
                [sys.executable, str(SCRIPT), "generate", str(out)],
                check=False,
                capture_output=True,
                text=True,
                cwd=REPO,
            )
            self.assertEqual(
                proc.returncode,
                0,
                f"generate failed:\n{proc.stdout}\n{proc.stderr}",
            )

            written = sorted(p.name for p in out.glob("*.json"))
            self.assertEqual(
                written,
                [
                    "request-drive-sf-cold.json",
                    "request-drive-ss-cold-low.json",
                    "request-uvlo-trip-cold.json",
                ],
            )

            sf_req = json.loads((out / "request-drive-sf-cold.json").read_text())
            ss_req = json.loads((out / "request-drive-ss-cold-low.json").read_text())
            trip_req = json.loads((out / "request-uvlo-trip-cold.json").read_text())

            self.assertEqual(
                (out / sf_req["netlist"]).resolve(),
                (CORE_KLT / "body.spice").resolve(),
            )
            self.assertEqual(
                (out / ss_req["netlist"]).resolve(),
                (CORE_KLT / "body.spice").resolve(),
            )
            self.assertEqual(
                (out / trip_req["netlist"]).resolve(),
                (UVLO_KLT / "body-trip.spice").resolve(),
            )

            self.assertEqual(
                [p["name"] for p in sf_req["corners"]["process"]], ["sf"]
            )
            self.assertEqual(sf_req["corners"]["temperature_c"], [-40.0])
            self.assertEqual(
                sf_req["corners"]["supply_v"],
                {"vsup_logic": [2.97, 3.3], "vsup_drv": [4.5, 5.0]},
            )
            for key in ("engine", "models", "batch", "analysis", "measurements", "options"):
                self.assertEqual(sf_req[key], nominal_main[key], key)

            self.assertEqual(ss_req["corners"], ss_cold_low["corners"])
            for key in ("engine", "models", "batch", "analysis", "measurements", "options"):
                self.assertEqual(ss_req[key], ss_cold_low[key], key)

            sf_meas = {m["name"]: m for m in sf_req["measurements"]}
            ss_meas = {m["name"]: m for m in ss_req["measurements"]}
            self.assertEqual(ss_meas["ipeak_source_a"]["limits"], {"min": 0.45})
            self.assertEqual(sf_meas["ipeak_source_a"]["limits"], {"min": 0.5})
            for timing in ("trise_s", "tfall_s", "tpdlh_s", "tpdhl_s"):
                self.assertEqual(ss_meas[timing], sf_meas[timing], timing)
                self.assertIn("limits", ss_meas[timing])
                self.assertIn("vout_n", ss_meas[timing]["spice"])

            self.assertEqual(
                [p["name"] for p in trip_req["corners"]["process"]], ["sf", "ss"]
            )
            self.assertEqual(trip_req["corners"]["temperature_c"], [-40.0])
            self.assertNotIn("supply_v", trip_req["corners"])
            for key in ("engine", "models", "batch", "analysis", "measurements", "options"):
                self.assertEqual(trip_req[key], uvlo_trip[key], key)

    def test_generate_follows_upstream_request_generators_in_sandbox(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            sim = root / "sim"
            shutil.copytree(
                SIM / "harness",
                sim / "harness",
                ignore=shutil.ignore_patterns("__pycache__"),
            )
            core_klt = sim / "gate-driver-core-drive-with-uvlo" / "klt"
            core_tb = sim / "gate-driver-core-drive-with-uvlo" / "testbench"
            uvlo_klt = sim / "uvlo-trip-verification" / "klt"
            for d in (core_klt, core_tb, uvlo_klt):
                d.mkdir(parents=True, exist_ok=True)

            shutil.copy2(CORE_KLT / "gen_requests.py", core_klt / "gen_requests.py")
            shutil.copy2(SCRIPT, core_klt / SCRIPT.name)
            shutil.copy2(CORE_KLT / "body.spice", core_klt / "body.spice")
            shutil.copy2(UVLO_KLT / "gen_requests.py", uvlo_klt / "gen_requests.py")
            shutil.copy2(UVLO_KLT / "body-trip.spice", uvlo_klt / "body-trip.spice")

            tb = json.loads(
                (SIM / "gate-driver-core-drive-with-uvlo/testbench/tb.json").read_text()
            )
            tb["analyses"] = [
                "tran 0.2n 800n" if line.startswith("tran ") else line
                for line in tb["analyses"]
            ]
            tb["checks"]["trise_s"]["max"] = 45e-9
            (core_tb / "tb.json").write_text(json.dumps(tb, indent=2) + "\n")

            subprocess.run(
                [sys.executable, str(core_klt / "gen_requests.py")],
                check=True,
                cwd=sim,
            )
            subprocess.run(
                [sys.executable, str(uvlo_klt / "gen_requests.py")],
                check=True,
                cwd=sim,
            )

            out = root / "out"
            subprocess.run(
                [sys.executable, str(core_klt / SCRIPT.name), "generate", str(out)],
                check=True,
                cwd=root,
            )
            sf_req = json.loads((out / "request-drive-sf-cold.json").read_text())
            ss_req = json.loads((out / "request-drive-ss-cold-low.json").read_text())
            self.assertEqual(sf_req["analysis"], {"kind": "tran", "args": "0.2n 800n"})
            self.assertEqual(ss_req["analysis"], {"kind": "tran", "args": "0.2n 800n"})
            for req in (sf_req, ss_req):
                trise = next(m for m in req["measurements"] if m["name"] == "trise_s")
                self.assertEqual(trise["limits"], {"max": 45e-9})

    def test_generate_refuses_timing_exception_on_ss_low_line(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            core_klt = root / "sim" / "gate-driver-core-drive-with-uvlo" / "klt"
            uvlo_klt = root / "sim" / "uvlo-trip-verification" / "klt"
            core_klt.mkdir(parents=True)
            uvlo_klt.mkdir(parents=True)

            shutil.copy2(SCRIPT, core_klt / SCRIPT.name)
            shutil.copy2(CORE_KLT / "body.spice", core_klt / "body.spice")
            shutil.copy2(
                CORE_KLT / "request-nominal-main.json",
                core_klt / "request-nominal-main.json",
            )
            tampered = json.loads(
                (CORE_KLT / "request-nominal-ss-cold-low.json").read_text()
            )
            for meas in tampered["measurements"]:
                if meas["name"] == "trise_s":
                    meas.pop("limits", None)
            (core_klt / "request-nominal-ss-cold-low.json").write_text(
                json.dumps(tampered, indent=2) + "\n"
            )
            shutil.copy2(UVLO_KLT / "body-trip.spice", uvlo_klt / "body-trip.spice")
            shutil.copy2(
                UVLO_KLT / "request-trip.json", uvlo_klt / "request-trip.json"
            )

            out = root / "out"
            proc = subprocess.run(
                [sys.executable, str(core_klt / SCRIPT.name), "generate", str(out)],
                check=False,
                capture_output=True,
                text=True,
                cwd=root,
            )
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("trise_s", proc.stderr)
            self.assertFalse(out.exists())


class ColdLockoutReplayRecipeTests(unittest.TestCase):
    def test_replay_stops_before_reporting_on_failed_or_missing_output(self) -> None:
        readme = (REPO / "verification/signoff/README.md").read_text()
        section = readme.split("#### Cold-lockout three-point replay", 1)[1]
        recipe = section.split("```bash\n", 1)[1].split("\n```", 1)[0]
        stub = """
python3() {
  if [[ "$2" == report ]]; then
    echo "report was invoked"
  fi
}
klt_status=$1
klt() { return "$klt_status"; }
"""
        for status, diagnostic in ((42, "exited 42"), (4, "did not write an envelope")):
            with self.subTest(status=status), tempfile.TemporaryDirectory() as tmp:
                proc = subprocess.run(
                    ["bash", "-c", stub + recipe, "replay", str(status)],
                    check=False,
                    capture_output=True,
                    text=True,
                    cwd=tmp,
                )
                self.assertNotEqual(proc.returncode, 0)
                self.assertIn("drive-sf-cold", proc.stderr)
                self.assertIn(diagnostic, proc.stderr)
                self.assertNotIn("report was invoked", proc.stdout)


class ColdLockoutAnalysisTests(unittest.TestCase):
    def test_distinguishes_measurement_discrepancy_from_physical_lockout(
        self,
    ) -> None:
        mod = _load_module()
        drive_main = json.loads(BASELINE_DRIVE_MAIN.read_text())
        drive_ss = json.loads(BASELINE_DRIVE_SS.read_text())
        uvlo_trip = json.loads(BASELINE_UVLO_TRIP.read_text())

        for corner in drive_ss["corners"]:
            for meas in corner["measurements"]:
                if meas["name"] == "uvlo_lockout_at_in_high":
                    meas["value"] = 0.001
                elif meas["name"] == "uvlo_vout_at_in_high_v":
                    meas["value"] = 4.499

        with tempfile.TemporaryDirectory() as tmp:
            p = pathlib.Path(tmp)
            p_sf = p / "sf.json"
            p_ss = p / "ss.json"
            p_uvlo = p / "uvlo.json"
            p_sf.write_text(json.dumps(drive_main))
            p_ss.write_text(json.dumps(drive_ss))
            p_uvlo.write_text(json.dumps(uvlo_trip))

            summary = mod.analyze_run(
                drive_sf_path=p_sf,
                drive_ss_path=p_ss,
                uvlo_trip_path=p_uvlo,
                repo_root=REPO,
            )
            ss_low = next(c for c in summary["cases"] if c["process"] == "ss")
            self.assertEqual(ss_low["diagnosis"], "input_or_measurement_discrepancy")

    def test_flags_absent_timing_marked_as_pass(self) -> None:
        mod = _load_module()
        drive_main = json.loads(BASELINE_DRIVE_MAIN.read_text())
        drive_ss = copy.deepcopy(json.loads(BASELINE_DRIVE_SS.read_text()))
        uvlo_trip = json.loads(BASELINE_UVLO_TRIP.read_text())

        for corner in drive_ss["corners"]:
            for meas in corner["measurements"]:
                if meas["name"] == "trise_s":
                    meas["status"] = "pass"

        with tempfile.TemporaryDirectory() as tmp:
            p = pathlib.Path(tmp)
            p_sf = p / "sf.json"
            p_ss = p / "ss.json"
            p_uvlo = p / "uvlo.json"
            p_sf.write_text(json.dumps(drive_main))
            p_ss.write_text(json.dumps(drive_ss))
            p_uvlo.write_text(json.dumps(uvlo_trip))

            summary = mod.analyze_run(
                drive_sf_path=p_sf,
                drive_ss_path=p_ss,
                uvlo_trip_path=p_uvlo,
                repo_root=REPO,
            )
            ss_low = next(c for c in summary["cases"] if c["process"] == "ss")
            self.assertEqual(ss_low["diagnosis"], "input_or_measurement_discrepancy")
            self.assertTrue(ss_low["absent_timing_not_failed"])

    def test_one_input_name_reaches_both_generation_and_reporting(self) -> None:
        mod = _load_module()
        requests = (
            (CORE_KLT / "request-nominal-main.json", "core-klt"),
            (CORE_KLT / "request-nominal-ss-cold-low.json", "core-klt"),
            (UVLO_KLT / "request-trip.json", "uvlo-klt"),
        )
        envelopes = (
            ("drive_sf", REPLAY_DRIVE_SF),
            ("drive_ss", REPLAY_DRIVE_SS),
            ("uvlo_trip", REPLAY_UVLO_TRIP),
        )
        for attribute, old, new in (
            ("LOCKOUT_PROBE", "uvlo_lockout_at_in_high", "scratch_lockout_v"),
            ("VOUT_PROBE", "uvlo_vout_at_in_high_v", "scratch_vout_v"),
            ("FALLING_TRIP_ROW", "falling_trip_v", "scratch_falling_v"),
            ("RISING_TRIP_ROW", "rising_trip_v", "scratch_rising_v"),
            ("HYSTERESIS_ROW", "hysteresis_v", "scratch_hysteresis_v"),
        ):
            with self.subTest(name=old), tempfile.TemporaryDirectory() as tmp:
                root = pathlib.Path(tmp)
                scratch = {
                    "core-klt": root / "core-klt",
                    "uvlo-klt": root / "uvlo-klt",
                }
                for directory in scratch.values():
                    directory.mkdir()
                for source, slot in requests:
                    payload = json.loads(source.read_text())
                    (scratch[slot] / source.name).write_text(
                        json.dumps(_rename_measurement(payload, old, new))
                    )
                paths: dict[str, pathlib.Path] = {}
                for slot, source in envelopes:
                    paths[slot] = root / f"{slot}.json"
                    payload = json.loads(source.read_text())
                    for corner in _rename_measurement(payload, old, new)["corners"]:
                        _rename_measurement(corner, old, new)
                    paths[slot].write_text(json.dumps(payload))

                with mock.patch.object(mod, attribute, new):
                    mod.generate(
                        root / "out",
                        core_klt=scratch["core-klt"],
                        uvlo_klt=scratch["uvlo-klt"],
                    )
                    summary = mod.analyze_run(
                        drive_sf_path=paths["drive_sf"],
                        drive_ss_path=paths["drive_ss"],
                        uvlo_trip_path=paths["uvlo_trip"],
                        repo_root=REPO,
                    )

                self.assertEqual(
                    [case["diagnosis"] for case in summary["cases"]],
                    ["physical_lockout", "physical_lockout", "released_switching"],
                )
                self.assertEqual(summary["closure_mismatches"], [])

    def test_report_rejects_closure_drift(self) -> None:
        body_path = (CORE_KLT / "body.spice").relative_to(REPO).as_posix()
        dut_path = "design/netlist/gate_driver_core.spice"
        for option, source, label, closure_path in (
            ("drive-sf", REPLAY_DRIVE_SF, "Replay drive_sf", body_path),
            ("baseline-drive-main", BASELINE_DRIVE_MAIN, "Baseline drive_sf", body_path),
            ("baseline-drive-ss", BASELINE_DRIVE_SS, "Baseline drive_ss", dut_path),
        ):
            with self.subTest(option=option), tempfile.TemporaryDirectory() as tmp:
                envelope = json.loads(source.read_text())
                closure = {
                    entry["path"]: entry
                    for entry in envelope["environment"]["netlist_closure"]
                }
                self.assertIn(closure_path, closure)
                closure[closure_path]["sha256"] = "0" * 64
                path = pathlib.Path(tmp) / "drifted-envelope.json"
                path.write_text(json.dumps(envelope))

                proc = _run_report(**{option: path})
                self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
                drift = [
                    line for line in proc.stdout.splitlines() if "closure drift" in line
                ]
                self.assertEqual(len(drift), 1, proc.stdout)
                self.assertIn(f"{label}: closure drift for {closure_path} (", drift[0])
                self.assertNotIn("Baseline deltas", proc.stdout)

    def test_report_rejects_envelope_from_a_different_bench(self) -> None:
        stacked = (
            REPO
            / "sim/uvlo-reference-study/envelopes"
            / "20261106-453297f-klt-sim-uvlo-stacked-ref-trip.json"
        )
        for option, label in (
            ("uvlo-trip", "Replay"),
            ("baseline-uvlo-trip", "Baseline"),
        ):
            for fmt in ("markdown", "json"):
                with self.subTest(option=option, fmt=fmt):
                    proc = _run_report(output_format=fmt, **{option: stacked})
                    self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
                    diagnostic = proc.stdout
                    if fmt == "json":
                        diagnostic = "\n".join(json.loads(proc.stdout)["errors"])
                    self.assertIn(f"{label} uvlo_trip: wrong bench", diagnostic)
                    self.assertIn("uvlo_stacked_ref.spice", diagnostic)
                    self.assertNotIn("physical_lockout", proc.stdout)
                    self.assertNotIn("released_switching", proc.stdout)
                    self.assertNotIn("Baseline deltas", proc.stdout)

    def test_wrong_bench_is_rejected_before_reading_its_measurements(self) -> None:
        proc = _run_report(**{"uvlo-trip": REPLAY_DRIVE_SF})
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("Replay uvlo_trip: wrong bench", proc.stdout)
        self.assertNotIn("Traceback", proc.stderr)

    def test_report_rejects_malformed_closure_path_without_a_traceback(
        self,
    ) -> None:
        body_path = (CORE_KLT / "body.spice").relative_to(REPO).as_posix()
        for bad_path in ([body_path], {"path": body_path}):
            for fmt in ("markdown", "json"):
                with self.subTest(bad_path=bad_path, fmt=fmt):
                    with tempfile.TemporaryDirectory() as tmp:
                        envelope = json.loads(REPLAY_DRIVE_SF.read_text())
                        for entry in envelope["environment"]["netlist_closure"]:
                            if entry["path"] == body_path:
                                entry["path"] = bad_path
                        path = pathlib.Path(tmp) / "malformed-closure-envelope.json"
                        path.write_text(json.dumps(envelope))

                        proc = _run_report(output_format=fmt, **{"drive-sf": path})
                        self.assertEqual(
                            proc.returncode, 1, proc.stdout + proc.stderr
                        )
                        diagnostic = proc.stdout
                        if fmt == "json":
                            diagnostic = "\n".join(json.loads(proc.stdout)["errors"])
                        self.assertIn(
                            "Replay drive_sf: malformed closure entry", diagnostic
                        )
                        self.assertNotIn("Traceback", proc.stderr)
                        self.assertNotIn("Baseline deltas", proc.stdout)

    def test_report_keeps_reporting_well_formed_entries_beside_a_malformed_one(
        self,
    ) -> None:
        body_path = (CORE_KLT / "body.spice").relative_to(REPO).as_posix()
        ngspice_path = "sim/gate-driver-core-drive-with-uvlo/klt/design.ngspice"
        with tempfile.TemporaryDirectory() as tmp:
            envelope = json.loads(REPLAY_DRIVE_SF.read_text())
            for entry in envelope["environment"]["netlist_closure"]:
                if entry["path"] == body_path:
                    entry["path"] = [body_path]
                elif entry["path"] == ngspice_path:
                    entry["sha256"] = "0" * 64
            path = pathlib.Path(tmp) / "malformed-and-drifted-envelope.json"
            path.write_text(json.dumps(envelope))

            proc = _run_report(output_format="json", **{"drive-sf": path})
            self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
            errors = json.loads(proc.stdout)["errors"]
            for expected in (
                "Replay drive_sf: wrong bench",
                "Replay drive_sf: malformed closure entry",
                f"Replay drive_sf: closure drift for {ngspice_path} (",
            ):
                self.assertTrue(
                    any(error.startswith(expected) for error in errors),
                    (expected, errors),
                )

    def test_report_requires_all_or_none_of_the_baseline_inputs(self) -> None:
        options = ("baseline-drive-main", "baseline-drive-ss", "baseline-uvlo-trip")
        for count in (1, 2):
            for missing in combinations(options, count):
                with self.subTest(missing=missing):
                    proc = _run_report(output_format="json", **dict.fromkeys(missing))
                    self.assertEqual(proc.returncode, 2, proc.stderr)
                    self.assertEqual(proc.stdout, "")
                    missing_flags = ", ".join(f"--{name}" for name in missing)
                    self.assertIn(f"missing {missing_flags}", proc.stderr)

        proc = _run_report(output_format="json", **dict.fromkeys(options))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(set(report), {"replay"})
        self.assertEqual(
            [case["diagnosis"] for case in report["replay"]["cases"]],
            ["physical_lockout", "physical_lockout", "released_switching"],
        )

    def test_report_rejects_replay_and_baseline_netlist_identity_mismatch(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            envelope = json.loads(BASELINE_UVLO_TRIP.read_text())
            envelope["environment"]["netlist_identity"] = "sha256:" + "0" * 64
            path = pathlib.Path(tmp) / "other-identity.json"
            path.write_text(json.dumps(envelope))
            proc = _run_report(**{"baseline-uvlo-trip": path})
            self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
            self.assertIn(
                "Replay and baseline uvlo_trip identify different netlists",
                proc.stdout,
            )
            self.assertNotIn("Baseline deltas", proc.stdout)

    def test_report_rejects_absent_timing_marked_as_pass(self) -> None:
        for option, source, label in (
            ("drive-ss", REPLAY_DRIVE_SS, "Replay"),
            ("baseline-drive-ss", BASELINE_DRIVE_SS, "Baseline"),
        ):
            with self.subTest(option=option), tempfile.TemporaryDirectory() as tmp:
                envelope = json.loads(source.read_text())
                timing = next(
                    row for row in envelope["corners"][0]["measurements"]
                    if row["name"] == "trise_s"
                )
                self.assertIsNone(timing["value"])
                timing["status"] = "pass"
                path = pathlib.Path(tmp) / "invalid-timing-envelope.json"
                path.write_text(json.dumps(envelope))

                proc = _run_report(**{option: path})
                self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
                self.assertIn(f"{label} ss 2.97 / 4.50 V", proc.stdout)
                self.assertIn("trise_s=absent (pass)", proc.stdout)
                self.assertNotIn("Baseline deltas", proc.stdout)

    def test_markdown_report_collects_evidence_errors_once(self) -> None:
        mod = _load_module()
        for label, overrides, rc_expected, text_expected in (
            ("valid", {}, 0, "| Process |"),
            ("wrong bench", {"uvlo-trip": REPLAY_DRIVE_SF}, 1, "**Invalid evidence**"),
        ):
            with self.subTest(label=label):
                stdout = io.StringIO()
                with mock.patch.object(
                    mod, "_evidence_errors", wraps=mod._evidence_errors
                ) as collect, contextlib.redirect_stdout(stdout):
                    rc = mod.main(_report_argv(**overrides))
                self.assertEqual(rc, rc_expected, stdout.getvalue())
                self.assertIn(text_expected, stdout.getvalue())
                self.assertEqual(collect.call_count, 1)

    def test_markdown_timing_cells_follow_the_timing_rows_tuple(self) -> None:
        mod = _load_module()
        envelopes = [
            json.loads(path.read_text())
            for path in (REPLAY_DRIVE_SF, REPLAY_DRIVE_SS, REPLAY_UVLO_TRIP)
        ]
        renamed = copy.deepcopy(envelopes)
        for envelope in renamed[:2]:
            for corner in envelope["corners"]:
                for meas in corner["measurements"]:
                    if meas["name"] == "trise_s":
                        meas["name"] = "rise_time_s"

        report = mod._render_table({"cases": mod._analyze_cases(*envelopes)}, None)
        with mock.patch.object(
            mod, "TIMING_ROWS", ("rise_time_s", *mod.TIMING_ROWS[1:])
        ):
            renamed_report = mod._render_table(
                {"cases": mod._analyze_cases(*renamed)}, None
            )

        self.assertIn(
            "trise=absent (error); tfall=absent (error); "
            "tpdlh=absent (error); tpdhl=absent (error)",
            report,
        )
        self.assertIn(
            "trise=3.787 ns (pass); tfall=4.779 ns (pass); "
            "tpdlh=3.453 ns (pass); tpdhl=3.971 ns (pass)",
            report,
        )
        self.assertEqual(renamed_report, report.replace("trise=", "rise_time="))

    def test_markdown_baseline_heading_names_the_supplied_baseline(self) -> None:
        proc = _run_report(
            **{
                "baseline-drive-main": REPLAY_DRIVE_SF,
                "baseline-drive-ss": REPLAY_DRIVE_SS,
                "baseline-uvlo-trip": REPLAY_UVLO_TRIP,
            }
        )
        self.assertEqual(proc.returncode, 0, f"{proc.stdout}\n{proc.stderr}")
        self.assertIn("Baseline deltas (replay minus supplied baseline):", proc.stdout)
        self.assertNotIn("2026-10-28", proc.stdout)
        deltas = [line for line in proc.stdout.splitlines() if line.startswith("- `")]
        self.assertEqual(len(deltas), 3, proc.stdout)
        for line in deltas:
            for field in ("d_fall", "d_rise", "d_vout", "d_isrc", "d_isnk"):
                self.assertIn(f"{field}=+0.0000 ", line)

    def test_markdown_probe_labels_name_the_in_high_measurements(self) -> None:
        proc = _run_report(
            **{
                "baseline-drive-main": REPLAY_DRIVE_SF,
                "baseline-drive-ss": REPLAY_DRIVE_SS,
                "baseline-uvlo-trip": REPLAY_UVLO_TRIP,
            }
        )
        self.assertEqual(proc.returncode, 0, f"{proc.stdout}\n{proc.stderr}")
        self.assertIn("| Lockout / OUT at IN high (V) |", proc.stdout.splitlines()[0])
        self.assertNotIn("200 ns", proc.stdout)
        self.assertNotIn("200ns", proc.stdout)
        deltas = [line for line in proc.stdout.splitlines() if line.startswith("- `")]
        self.assertEqual(len(deltas), 3, proc.stdout)
        for line in deltas:
            self.assertIn("d_vout=+0.0000 ", line)

    def test_committed_baseline_and_replay_envelopes_match_live_closure(
        self,
    ) -> None:
        proc = _run_report(output_format="json")
        self.assertEqual(proc.returncode, 0, f"{proc.stdout}\n{proc.stderr}")
        report = json.loads(proc.stdout)
        self.assertEqual(set(report), {"replay", "baseline"})
        replay = report["replay"]
        baseline = report["baseline"]
        for run in (replay, baseline):
            self.assertEqual(
                [case["diagnosis"] for case in run["cases"]],
                ["physical_lockout", "physical_lockout", "released_switching"],
            )
        self.assertEqual(replay["closure_mismatches"], [])
        self.assertEqual(baseline["closure_mismatches"], [])
        for key in ("drive_sf", "drive_ss", "uvlo_trip"):
            self.assertEqual(
                replay["provenance"][key]["netlist_identity"],
                baseline["provenance"][key]["netlist_identity"],
                key,
            )
            self.assertEqual(
                replay["provenance"][key]["netlist_closure"],
                baseline["provenance"][key]["netlist_closure"],
                key,
            )
            self.assertEqual(replay["provenance"][key]["backend"], "batch", key)

        replay_cases = {(c["process"], c["vsup_drv"]): c for c in replay["cases"]}
        base_cases = {(c["process"], c["vsup_drv"]): c for c in baseline["cases"]}
        points = {("sf", 4.5), ("ss", 4.5), ("sf", 5.0)}
        self.assertEqual(set(replay_cases), points)
        self.assertEqual(set(base_cases), points)

        sf_low = base_cases[("sf", 4.5)]
        self.assertEqual(sf_low["diagnosis"], "physical_lockout")
        self.assertEqual(sf_low["lockout_state"], "asserted")
        self.assertAlmostEqual(sf_low["falling_trip_v"], 4.526086721, places=6)
        self.assertAlmostEqual(sf_low["rising_trip_v"], 4.8760113652, places=6)
        self.assertEqual(sf_low["timing_disposition"], "all_four_error_absent")

        ss_low = base_cases[("ss", 4.5)]
        self.assertEqual(ss_low["diagnosis"], "physical_lockout")
        self.assertEqual(ss_low["lockout_state"], "asserted")
        self.assertAlmostEqual(ss_low["falling_trip_v"], 4.7370184223, places=6)
        self.assertAlmostEqual(ss_low["rising_trip_v"], 5.1147614761, places=6)
        self.assertEqual(ss_low["timing_disposition"], "all_four_error_absent")
        self.assertEqual(ss_low["ipeak_source_status"], "pass")

        sf_ctrl = base_cases[("sf", 5.0)]
        self.assertEqual(sf_ctrl["diagnosis"], "released_switching")
        self.assertEqual(sf_ctrl["lockout_state"], "released")
        self.assertEqual(sf_ctrl["timing_disposition"], "all_four_pass")

        proc = _run_report(
            **{
                "drive-sf": BASELINE_DRIVE_MAIN,
                "drive-ss": BASELINE_DRIVE_SS,
                "uvlo-trip": BASELINE_UVLO_TRIP,
                "baseline-drive-main": None,
                "baseline-drive-ss": None,
                "baseline-uvlo-trip": None,
            }
        )
        self.assertEqual(proc.returncode, 0, f"{proc.stdout}\n{proc.stderr}")
        self.assertIn("physical_lockout", proc.stdout)
        self.assertIn("released_switching", proc.stdout)
        self.assertIn("4.526", proc.stdout)
        self.assertIn("4.737", proc.stdout)

        for key, rc in replay_cases.items():
            bc = base_cases[key]
            self.assertEqual(rc["diagnosis"], bc["diagnosis"], key)
            self.assertEqual(rc["lockout_state"], bc["lockout_state"], key)
            self.assertEqual(rc["timing_disposition"], bc["timing_disposition"], key)
            self.assertFalse(rc["absent_timing_not_failed"], key)
            for field in (
                "falling_trip_v",
                "rising_trip_v",
                "hysteresis_v",
                "uvlo_lockout_at_in_high_v",
                "uvlo_vout_at_in_high_v",
                "ipeak_source_a",
                "ipeak_sink_a",
            ):
                self.assertEqual(rc[field], bc[field], (key, field))
            self.assertEqual(rc["timing"], bc["timing"], key)

        proc = _run_report()
        self.assertEqual(proc.returncode, 0, f"{proc.stdout}\n{proc.stderr}")
        self.assertEqual(proc.stdout.count("`physical_lockout`"), 2)
        self.assertEqual(proc.stdout.count("`released_switching`"), 1)
        self.assertIn("d_fall=+0.0000 mV", proc.stdout)


if __name__ == "__main__":
    unittest.main()
