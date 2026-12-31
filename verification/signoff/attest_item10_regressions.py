#!/usr/bin/env python3
"""End-to-end item-10 attestation regressions against the real grader.

    python3 verification/signoff/attest_item10_regressions.py

Needs ``klt`` on PATH at the build CI's signoff job pins (README.md, "Refresh
procedure", has the throwaway-environment forms). Every case drives the real
``klt signoff --attest`` gate, on a classic and on a record-format envelope,
in a scratch git repo. Nothing here skips: with no ``klt``, or one that cannot
produce the fixture attestation, the run exits nonzero.

The file is deliberately not named ``test_*.py``: ``scripts/run_tests.py``
discovers those and runs them in a CI job that has no ``klt``. The stdlib
checker tests are in ``test_check_tier_report.py``.
"""

from __future__ import annotations

import copy
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import check_tier_report as c
from test_check_tier_report import sha


class KltAttestItem10Inventory(unittest.TestCase):
    """End-to-end item-10 cases against the real grader (issue #511).

    The comment-neutrality of the ``ci.yml`` pin lives in klt's
    ``sha256-canonical-yaml-v1`` digest, not in this repo's checker -- the
    grader owns the algorithm and the repo duplicates none of it. So these
    tests drive ``klt signoff --attest`` and ``klt signoff --manifest`` in a
    throwaway git repo and grade the fresh render's item-10 row: a
    comment-only edit and a step added to an unrelated job stay ``met`` with
    no chain edit, while a gate change inside ``jobs.signoff`` and an
    un-refreshed raw-byte entry go ``unmet``/``stale_evidence``. A missing
    ``klt``, or one too old to produce the fixture attestation, is an error,
    never a skip; the checker's own pass-1 anchoring of the producer's
    envelope shape is asserted below.
    """

    SCRATCH_CI = """\
name: scratch-ci
on:
  push:
  pull_request:

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - name: Unit tests
        run: echo unit-tests
  signoff:
    runs-on: ubuntu-latest
    steps:
      - name: Install klt
        run: pip install klt
      - name: Grade
        run: python3 verification/signoff/check_tier_report.py
"""

    SCRATCH_README = b"scratch readme\n"

    SCRATCH_INVENTORY = {
        "schema_version": 1,
        "kind": "t1-attestation-inventory",
        "t1_item": 10,
        "hygiene": [
            "README.md",
            {
                "path": ".github/workflows/ci.yml",
                "attest": "yaml",
                "select": "jobs.signoff",
            },
        ],
        "checks": [{"name": "ok", "argv": ["python3", "-c", "pass"]}],
    }

    RECORDS = None
    INVENTORY = "attest/item10.json"
    ENVELOPE = "attest/item10-envelope.json"

    @classmethod
    def setUpClass(cls):
        cls.klt = shutil.which("klt")
        if cls.klt is None:
            raise RuntimeError(
                "klt not on PATH: these cases need the pinned grader (signoff README)"
            )
        cls._tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls._tmp.cleanup)
        cls.root = Path(cls._tmp.name).resolve()
        (cls.root / ".github/workflows").mkdir(parents=True)
        (cls.root / "attest").mkdir()
        (cls.root / ".github/workflows/ci.yml").write_bytes(cls.SCRATCH_CI.encode())
        (cls.root / "README.md").write_bytes(cls.SCRATCH_README)
        inventory = cls.root / cls.INVENTORY
        inventory.write_text(json.dumps(cls.SCRATCH_INVENTORY, indent=2) + "\n")
        # The grader's grading basis is the git index (klayout-tools #5857):
        # an untracked candidate is dropped, so stage everything first.
        subprocess.run(["git", "init", "-q"], cwd=cls.root, check=True)
        cls._git("add", "-A")
        attest = [
            "signoff", "--attest", "10",
            "--inventory", cls.INVENTORY,
            "-o", cls.ENVELOPE,
        ]
        if cls.RECORDS:
            attest += ["--records", cls.RECORDS]
        proc = cls.klt_run(*attest)
        if proc.returncode != 0:
            if "unrecognized arguments" in (proc.stderr or ""):
                missing = "--records (issue #1446)" if cls.RECORDS else "--attest (issue #511)"
                raise RuntimeError(
                    f"installed klt predates {missing}: needs the pinned build\n{proc.stderr}"
                )
            raise AssertionError(f"attest failed in the scratch repo: {proc.stderr}")
        manifest = {
            "block": "scratch",
            "kind": "analog",
            "evidence": {
                "10": {
                    "file": cls.ENVELOPE,
                    "content_hash": sha(inventory.read_bytes()),
                }
            },
        }
        (cls.root / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
        cls.manifest = manifest
        cls._git("add", "-A")

    @classmethod
    def _git(cls, *args):
        subprocess.run(["git", *args], cwd=cls.root, check=True, capture_output=True)

    @classmethod
    def klt_run(cls, *argv):
        return subprocess.run(
            [cls.klt, *argv], cwd=cls.root, capture_output=True, text=True, check=False
        )

    @classmethod
    def row10(cls, manifest="manifest.json"):
        proc = cls.klt_run("signoff", "--manifest", manifest, "--format", "json")
        if proc.returncode not in (0, 3):
            raise AssertionError(f"render failed: {proc.stderr}")
        report = json.loads(proc.stdout)
        return next(item for item in report["items"] if item.get("id") == 10)

    @classmethod
    def item10(cls, manifest="manifest.json"):
        row = cls.row10(manifest)
        return row.get("status"), row.get("reason")

    def setUp(self):
        (self.root / ".github/workflows/ci.yml").write_bytes(self.SCRATCH_CI.encode())
        (self.root / "README.md").write_bytes(self.SCRATCH_README)

    def test_baseline_envelope_is_met(self):
        self.assertEqual(self.item10(), ("met", None))

    def test_comment_inside_the_signoff_job_stays_met(self):
        # The claim is scoped to jobs.signoff, so the comment has to be inside it:
        # between a step's keys it is a YAML comment the canonical parse never sees.
        text = self.SCRATCH_CI.replace(
            "      - name: Grade\n        run:",
            "      - name: Grade\n        # a pure YAML comment inside jobs.signoff\n        run:",
        )
        self.assertNotEqual(text, self.SCRATCH_CI)
        (self.root / ".github/workflows/ci.yml").write_text(text)
        self.assertEqual(self.item10(), ("met", None))

    def test_hash_line_inside_a_run_block_is_a_gate_change(self):
        # Inside `run: |` a '#' line is part of the script string, not a YAML comment,
        # so adding one changes the canonical parse of jobs.signoff like any edit would.
        text = self.SCRATCH_CI.replace(
            "      - name: Grade\n        run: python3 verification/signoff/check_tier_report.py",
            "      - name: Grade\n        run: |\n          # reads as a comment, is script text\n"
            "          python3 verification/signoff/check_tier_report.py",
        )
        self.assertNotEqual(text, self.SCRATCH_CI)
        (self.root / ".github/workflows/ci.yml").write_text(text)
        self.assertEqual(self.item10(), ("unmet", "stale_evidence"))

    def test_key_reorder_inside_the_signoff_job_stays_met(self):
        # Swap one step's mapping keys; the step stays put and its command is unchanged.
        text = self.SCRATCH_CI.replace(
            "      - name: Grade\n        run: python3 verification/signoff/check_tier_report.py\n",
            "      - run: python3 verification/signoff/check_tier_report.py\n        name: Grade\n",
        )
        self.assertNotEqual(text, self.SCRATCH_CI)
        (self.root / ".github/workflows/ci.yml").write_text(text)
        self.assertEqual(self.item10(), ("met", None))

    def test_edits_outside_the_signoff_job_stay_met_with_no_chain_edit(self):
        # One render covers both: a step added to an unrelated job and a trailing comment.
        text = self.SCRATCH_CI.replace(
            "      - name: Unit tests\n        run: echo unit-tests",
            "      - name: Unit tests\n        run: echo unit-tests\n"
            "      - name: One more suite\n        run: echo more",
        )
        self.assertNotEqual(text, self.SCRATCH_CI)
        (self.root / ".github/workflows/ci.yml").write_text(text + "\n# a pure comment\n")
        self.assertEqual(self.item10(), ("met", None))

    def test_gate_change_inside_signoff_job_is_stale_evidence(self):
        text = self.SCRATCH_CI.replace(
            "      - name: Grade\n",
            "      - name: Grade\n        continue-on-error: true\n",
        )
        self.assertNotEqual(text, self.SCRATCH_CI)
        (self.root / ".github/workflows/ci.yml").write_text(text)
        self.assertEqual(self.item10(), ("unmet", "stale_evidence"))

    def test_raw_byte_entry_edit_without_refresh_is_stale_evidence(self):
        (self.root / "README.md").write_bytes(self.SCRATCH_README + b"edited\n")
        self.assertEqual(self.item10(), ("unmet", "stale_evidence"))

    def test_checker_pass1_anchors_the_producer_envelope(self):
        # The producer's generic envelope shape (attestation block, repo-scoped
        # provenance.input.path naming the attest inventory) anchors through the
        # checker's existing declared-input rule; the JSON inventory is not a
        # `.inventory.md`, so no markdown pair re-hash runs against it -- the
        # grader's live re-hash in the render above is the freshness gate.
        self.assertEqual(c.anchor_citations(self.manifest, repo_root=self.root), ([], 1))


class KltAttestItem10Records(KltAttestItem10Inventory):
    """The same item-10 gate on a record-format envelope (issue #1446).

    ``--attest 10 --records`` mints the ``generic-records`` pair in the
    scratch repo and every inherited case then runs against it, which is the
    claim the format rests on -- the gate is unchanged: a comment-only edit
    and an unrelated-job step stay ``met`` with no chain edit, a gate change
    inside ``jobs.signoff`` and an un-refreshed raw-byte entry go
    ``unmet``/``stale_evidence``, and the checker's pass 1 anchors the
    inventory the same way. The cases added here cover what the format adds:
    the owner line and one line per member, no per-file pin left in the
    envelope, the records file as a bound artifact the git index must track,
    a hand-edited rule on a line refused, and ``--migrate-records``
    converting a classic envelope of the same inventory without moving the
    verdict or the pin.
    """

    RECORDS = "attest/item10-envelope.records"

    @property
    def records_path(self):
        return self.root / self.RECORDS

    def records_lines(self):
        lines = [json.loads(line) for line in self.records_path.read_text(encoding="utf-8").splitlines() if line.strip()]
        return lines[0], lines[1:]

    def rewrite_records(self, path, **changes):
        owner, members = self.records_lines()
        for member in members:
            if member["path"] == path:
                member.update(changes)

        def compact(obj):
            return json.dumps(obj, sort_keys=True, separators=(",", ":"))

        self.records_path.write_text(compact(owner) + "\n\n" + "\n\n".join(compact(m) for m in members) + "\n")
        self._git("add", self.RECORDS)

    def envelope(self):
        return json.loads((self.root / self.ENVELOPE).read_text(encoding="utf-8"))

    @staticmethod
    def unverifiable(row):
        binding = (row.get("detail") or {}).get("artifact_binding") or {}
        members = binding.get("members", [])
        found = []
        for member in members:
            path = member["path"]
            if isinstance(path, dict):
                path = path["path"]
            if member.get("status") == "unverifiable":
                found.append((path, member.get("reason")))
        return found

    def _remove(self, *rels):
        for rel in rels:
            (self.root / rel).unlink(missing_ok=True)
        self._git("add", "-A")

    def test_records_file_is_owned_by_the_inventory_with_one_line_per_member(self):
        owner, members = self.records_lines()
        self.assertEqual(owner, {"inventory": self.INVENTORY})
        self.assertEqual([m["path"] for m in members], [".github/workflows/ci.yml", "README.md"])
        readme = members[1]
        self.assertEqual(readme, {"path": "README.md", "role": "hygiene", "sha256": sha(self.SCRATCH_README).removeprefix("sha256:")})
        ci = members[0]
        self.assertEqual((ci["attest"], ci["select"], ci["role"]), ("yaml", "jobs.signoff", "hygiene"))
        self.assertRegex(ci["sha256"], r"^[0-9a-f]{64}$")
        self.assertNotIn("raw_content_hash", ci)

    def test_envelope_is_a_judgment_envelope_without_per_file_pins(self):
        env = self.envelope()
        self.assertEqual((env["kind"], env["attestation"]["record_format"]), ("generic-records", 2))
        self.assertEqual([check["id"] for check in env["attestation"]["checks"]], ["command:audit:name=ok"])
        self.assertNotIn("check_count", env["attestation"])
        self.assertEqual(sorted(env["attestation"]["covered"]), [".github/workflows/ci.yml", "README.md"])
        self.assertEqual(env["provenance"]["input"]["records"], {"path": self.RECORDS, "scope": "repo"})
        self.assertEqual(env["provenance"]["input"]["content_hash"], sha((self.root / self.INVENTORY).read_bytes()))

    def test_records_file_the_index_does_not_track_is_refused(self):
        self._git("rm", "--cached", "-q", self.RECORDS)
        self.addCleanup(self._git, "add", self.RECORDS)
        self.assertTrue(self.records_path.is_file())
        row = self.row10()
        self.assertEqual((row["status"], row["reason"]), ("unmet", "unverifiable_provenance"))
        self.assertEqual(self.unverifiable(row), [(self.RECORDS, "records_untracked")])

    def test_hand_edited_rule_on_a_records_line_is_refused(self):
        # Cleanups run last-in, first-out: restore the bytes, then stage them.
        self.addCleanup(self._git, "add", self.RECORDS)
        self.addCleanup(self.records_path.write_bytes, self.records_path.read_bytes())
        self.rewrite_records(".github/workflows/ci.yml", select="jobs.test")
        row = self.row10()
        self.assertEqual((row["status"], row["reason"]), ("unmet", "unverifiable_provenance"))
        self.assertEqual(self.unverifiable(row), [(".github/workflows/ci.yml", "record_rule_mismatch")])

    def test_migrate_records_converts_a_classic_envelope_of_the_same_inventory(self):
        proc = self.klt_run("signoff", "--attest", "10", "--inventory", self.INVENTORY, "-o", "attest/classic.json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(json.loads((self.root / "attest/classic.json").read_text())["kind"], "generic")
        classic_manifest = copy.deepcopy(self.manifest)
        classic_manifest["evidence"]["10"]["file"] = "attest/classic.json"
        (self.root / "manifest-classic.json").write_text(json.dumps(classic_manifest, indent=2) + "\n")
        self._git("add", "-A")
        self.addCleanup(self._remove, "attest/classic.json", "attest/classic.records", "manifest-classic.json")
        before = self.item10("manifest-classic.json")
        self.assertEqual(before, ("met", None))
        proc = self.klt_run("signoff", "--migrate-records", "--manifest", "manifest-classic.json", "--format", "json")
        self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
        report = json.loads(proc.stdout)
        self.assertEqual(
            (report["status"], report["migrated_count"], report["skipped_count"], report["refused_count"]),
            ("migrated", 1, 0, 0),
        )
        moved = report["migrated"][0]
        self.assertEqual(
            (moved["file"], moved["records"], moved["members"], moved["judgments"]),
            ("attest/classic.json", "attest/classic.records", 2, 1),
        )
        self.assertEqual(moved["old_content_hash"], moved["new_content_hash"])
        self.assertEqual(json.loads((self.root / "attest/classic.json").read_text())["kind"], "generic-records")
        self._git("add", "-A")
        self.assertEqual(self.item10("manifest-classic.json"), before)
        self.assertEqual(self.item10(), ("met", None))


if __name__ == "__main__":
    unittest.main()
