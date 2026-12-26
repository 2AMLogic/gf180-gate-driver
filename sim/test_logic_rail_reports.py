"""Exercise the logic-rail renderer against the committed fleet reports."""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


KLT = Path(__file__).resolve().parent / "gate-driver-logic-rail" / "klt"
PREFIX = "20261225-232539-75c88ca8-"


class LogicRailReports(unittest.TestCase):
    def test_run_directory_matches_committed_tables(self):
        with tempfile.TemporaryDirectory() as run_dir:
            for report in (KLT / "envelopes").glob(f"{PREFIX}*.json"):
                name = report.name[len(PREFIX):]
                shutil.copyfile(report, Path(run_dir) / f"request-{name}")
            tables = subprocess.check_output(
                [sys.executable, "summarize.py", run_dir, "--prefix", "request-", "--points"],
                cwd=KLT, text=True,
            )
        archived = subprocess.check_output(
            [sys.executable, "summarize.py", "envelopes", "--prefix", PREFIX, "--points"],
            cwd=KLT, text=True,
        )
        self.assertEqual(tables, archived)
        self.assertEqual(tables.count("| pass |"), 228)
        self.assertIn("| `control` | 45 | 45/0/0/0 | 0 |", tables)
        self.assertEqual(tables.count("not run"), 1)
        self.assertIn("| `collapse-low-hold` | not run |", tables)

    def test_absent_report_cannot_pass_as_control(self):
        with tempfile.TemporaryDirectory() as run_dir:
            shutil.copyfile(KLT / "envelopes" / f"{PREFIX}absent.json",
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
