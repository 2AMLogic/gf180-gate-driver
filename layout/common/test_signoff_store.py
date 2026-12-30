"""Issue #348: signoff outputs go through the artifact store and fail closed.

Stdlib only. ``klt artifact put`` is emulated by the same fake the sim writer's
tests use (``sim/test_evidence_store.py``).
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "sim"))

import signoff_store as ss  # noqa: E402
from entry_point_sandbox import put_over  # noqa: E402
from test_evidence_store import fake_klt  # noqa: E402


class SignoffStore(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name).resolve()
        self.bench, self.rid = "layout-lvs-blk", "20260101-000000-abc1234"
        self.stage = ss.stage_dir(self.root, self.bench, self.rid)
        (self.stage / f"{self.rid}.lvs.txt").write_text("text twin\n")
        (self.stage / f"{self.rid}.lvs-request.json").write_text("{}\n")
        self.store = {}
        self.mpath = self.root / f"manifests/artifacts/{self.bench}-{self.rid}.manifest.json"

    def put(self, **kw):
        return put_over(fake_klt(self.store, **kw))

    def store_run(self, **kw):
        return ss.store(self.stage, repo_root=self.root, bench=self.bench, rid=self.rid,
                        reports_dir=self.root / "layout/lvs/reports/blk", put=self.put(**kw))

    def test_stores_bytes_and_commits_manifest_only(self):
        self.assertEqual(self.store_run(), self.mpath)
        names = [e["name"] for e in json.loads(self.mpath.read_text())["entries"]]
        self.assertEqual(names, [f"layout/lvs/reports/blk/{self.rid}.lvs-request.json",
                                 f"layout/lvs/reports/blk/{self.rid}.lvs.txt"])
        self.assertEqual(len(self.store), 2)
        self.assertFalse((self.root / "layout/lvs/reports").exists())  # no bytes in git

    def test_store_failure_is_fail_closed(self):
        with self.assertRaises(ss.StoreError):
            self.store_run(fail="broker_unreachable")
        self.assertFalse(self.mpath.exists())
        self.assertTrue((self.stage / f"{self.rid}.lvs.txt").exists())  # staged bytes kept

    def test_store_or_exit_exits_not_stored_and_commits_nothing(self):
        with self.assertRaises(SystemExit) as cm:
            ss.store_or_exit(self.stage, repo_root=self.root, bench=self.bench, rid=self.rid,
                             reports_dir=self.root / "layout/lvs/reports/blk",
                             put=self.put(fail="broker_unreachable"))
        self.assertEqual(cm.exception.code, ss.EXIT_NOT_STORED)
        self.assertFalse(self.mpath.exists())

    def _report(self):
        class R:
            text = "text twin\n"
            json = '{"status": "ok"}\n'
        return R()

    def store_report_run(self, envelope, **kw):
        reports_dir = self.root / "layout/lvs/reports/blk"
        return reports_dir, ss.store_report(
            self._report(), stage=self.stage, repo_root=self.root, bench=self.bench,
            rid=self.rid, reports_dir=reports_dir, suffix="lvs",
            store_envelope=envelope, put=self.put(**kw))

    def test_store_report_commits_json_only_after_store(self):
        reports_dir, (manifest, json_path) = self.store_report_run(False)
        self.assertEqual(manifest, self.mpath)
        self.assertEqual(json_path, reports_dir / f"{self.rid}.lvs.json")
        self.assertEqual(json_path.read_text(), '{"status": "ok"}\n')
        names = [e["name"] for e in json.loads(manifest.read_text())["entries"]]
        self.assertNotIn(f"layout/lvs/reports/blk/{self.rid}.lvs.json", names)
        self.assertIn(f"layout/lvs/reports/blk/{self.rid}.lvs.txt", names)

    def test_store_report_failure_leaves_reports_dir_untouched(self):
        reports_dir = self.root / "layout/lvs/reports/blk"
        with self.assertRaises(SystemExit) as cm:
            self.store_report_run(False, fail="broker_unreachable")
        self.assertEqual(cm.exception.code, ss.EXIT_NOT_STORED)
        self.assertFalse(reports_dir.exists())

    def test_store_report_envelope_is_staged_and_stored(self):
        reports_dir, (manifest, json_path) = self.store_report_run(True)
        self.assertEqual(json_path, self.stage / f"{self.rid}.lvs.json")
        self.assertFalse(reports_dir.exists())
        names = [e["name"] for e in json.loads(manifest.read_text())["entries"]]
        self.assertIn(f"layout/lvs/reports/blk/{self.rid}.lvs.json", names)

    def test_manifest_guard_is_shared_not_copied(self):
        """A dangling symlink at the manifest path is refused *before* any put.

        The plain overwrite case lives once, in
        ``sim/test_evidence_store.py`` -- this suite used to carry a copy of
        it, which is exactly how the two guards drifted unnoticed. What is
        signoff-specific, and asserted here, is that ``store`` reaches the
        shared guard at all: a hand-written ``mpath.exists()`` would be
        ``False`` on a dangling symlink and would put every file first.
        """
        self.mpath.parent.mkdir(parents=True)
        self.mpath.symlink_to(self.root / "nonexistent")
        self.assertFalse(self.mpath.exists())  # ...and yet it is a collision
        with self.assertRaisesRegex(ss.StoreError, "already exists; refusing to overwrite"):
            self.store_run()
        self.assertEqual(self.store, {})  # refused before any put

    def test_preflight_without_broker_exits(self):
        import os
        self.assertIs(ss.preflight_or_exit, ss.es.preflight_or_exit)
        old = os.environ.pop(ss.es.ENV_BROKER, None)
        self.addCleanup(lambda: old is None or os.environ.__setitem__(ss.es.ENV_BROKER, old))
        with self.assertRaises(SystemExit) as cm:
            ss.preflight_or_exit(self.root)
        self.assertEqual(cm.exception.code, ss.EXIT_NOT_STORED)

    def test_new_record_id_returns_first_second_nothing_claims(self):
        import datetime as dt
        when = dt.datetime(2025, 12, 31, 23, 59, 59, tzinfo=dt.timezone.utc)
        reports_dir = self.root / "r"
        reports_dir.mkdir()
        # One claim of each kind on consecutive seconds, across a date rollover.
        (reports_dir / "20251231-235959-abc1234.drc-request.json").touch()
        # (setUp's stage dir also claims 000000, so use a bench of its own.)
        bench = "layout-drc-blk"
        manifest = ss.es.manifest_path(self.root, bench, "20260101-000000-abc1234")
        ss.stage_dir(self.root, bench, "20260101-000001-abc1234")
        manifest.parent.mkdir(parents=True, exist_ok=True)
        manifest.touch()
        rid = ss.new_record_id(self.root, bench, reports_dir, when, "abc1234")
        self.assertEqual(rid, "20260101-000002-abc1234")


if __name__ == "__main__":
    unittest.main()
