"""Exercise the logic-rail renderer against the committed fleet reports."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


KLT = Path(__file__).resolve().parent / "gate-driver-logic-rail" / "klt"
GRID_PREFIX = "20261225-232539-75c88ca8-"
HOLD_PREFIX = "20261226-085808-a4a251c4-"


def render(path, prefix, options=("--points",)):
    return subprocess.check_output(
        [sys.executable, "summarize.py", str(path), "--prefix", prefix, *options],
        cwd=KLT, text=True,
    )


def respell_stop(directory, stop, spelling):
    """Copy the requests into `directory`; return how many transient stops were respelled."""
    respelled = 0
    for path in KLT.glob("request-*.json"):
        request = json.loads(path.read_text())
        step, old, *rest = request["analysis"]["args"].split()
        if old == stop:
            request["analysis"]["args"] = " ".join([step, spelling, *rest])
            respelled += 1
        (Path(directory) / path.name).write_text(json.dumps(request))
    return respelled


class LogicRailReports(unittest.TestCase):
    def round_trip(self, prefix):
        """(run-directory tables, archived tables) for the reports under `prefix`."""
        reports = sorted((KLT / "envelopes").glob(f"{prefix}*.json"))
        self.assertTrue(reports, f"no envelopes under {prefix}")
        with tempfile.TemporaryDirectory() as run_dir:
            for report in reports:
                shutil.copyfile(report, Path(run_dir) / f"request-{report.name[len(prefix):]}")
            tables = render(run_dir, "request-")
        return tables, render(KLT / "envelopes", prefix)

    def test_grid_run_directory_matches_committed_tables(self):
        tables, archived = self.round_trip(GRID_PREFIX)
        self.assertEqual(tables, archived)
        self.assertEqual(tables.count("| pass |"), 228)
        self.assertIn("| `control` | 45 | 45/0/0/0 | 0 |", tables)
        self.assertEqual(tables.count("not run"), 1)

    def test_hold_run_directory_matches_committed_tables(self):
        tables, archived = self.round_trip(HOLD_PREFIX)
        self.assertEqual(tables, archived)
        self.assertEqual(tables.count("| pass |"), 18)
        self.assertIn("| `collapse-low-hold` | 18 | 18/0/0/0 | 5 |", tables)
        self.assertEqual(tables.count("not run"), 8)

    def test_drift_headings_time_the_end_sample_however_the_stop_is_spelled(self):
        for prefix, stop, spelling, heading, requests, temperatures in (
            (GRID_PREFIX, "0.1002", "100.2m", "end (100.2 ms)", 2, 3),
            (HOLD_PREFIX, "1.0002", "1000.2m", "end (1000.2 ms)", 1, 2),
        ):
            with self.subTest(heading=heading), tempfile.TemporaryDirectory() as respelled:
                details = render(KLT / "envelopes", prefix, ("--details",))
                self.assertEqual(details.count(heading), requests * temperatures)
                self.assertEqual(details.count("end ("), requests * temperatures)
                self.assertEqual(respell_stop(respelled, stop, spelling), requests)
                self.assertEqual(
                    render(KLT / "envelopes", prefix, ("--details", "--requests", respelled)),
                    details)

    def test_absent_report_cannot_pass_as_control(self):
        with tempfile.TemporaryDirectory() as run_dir:
            shutil.copyfile(KLT / "envelopes" / f"{GRID_PREFIX}absent.json",
                            Path(run_dir) / "control.json")
            result = subprocess.run(
                [sys.executable, "summarize.py", run_dir], cwd=KLT,
                capture_output=True, text=True,
            )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("control: report names a different sequence deck", result.stderr)
        self.assertEqual(result.stdout, "")


if __name__ == "__main__":
    unittest.main()
