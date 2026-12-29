"""Issue #1469: one record-id format, shared by the sim and layout writers.

Stdlib only. The layout allocator's collision cases live in
``layout/common/test_signoff_store.py``.
"""

from __future__ import annotations

import datetime as dt
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from harness import record_id, report  # noqa: E402

WHEN = dt.datetime(2025, 12, 31, 23, 59, 59, tzinfo=dt.timezone.utc)


class RecordId(unittest.TestCase):
    def test_format(self):
        self.assertEqual(record_id.format_record_id("abc1234", WHEN),
                         "20251231-235959-abc1234")
        self.assertIs(report.format_record_id, record_id.format_record_id)

    def test_allocate_skips_existing_record_across_rollover(self):
        with tempfile.TemporaryDirectory() as td:
            records = Path(td)
            (records / "20251231-235959-abc1234.md").touch()
            rid = report.allocate_record_id(records, records, WHEN, {"short": "abc1234"})
        self.assertEqual(rid, "20260101-000000-abc1234")


if __name__ == "__main__":
    unittest.main()
