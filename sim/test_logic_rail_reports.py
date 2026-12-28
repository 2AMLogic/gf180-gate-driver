"""Exercise the logic-rail renderer against the committed fleet reports."""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


KLT = Path(__file__).resolve().parent / "gate-driver-logic-rail" / "klt"
GRID_PREFIX = "20261225-232539-75c88ca8-"
HOLD_PREFIX = "20261226-085808-a4a251c4-"


def render(path, prefix):
    return subprocess.check_output(
        [sys.executable, "summarize.py", str(path), "--prefix", prefix, "--points"],
        cwd=KLT, text=True,
    )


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
