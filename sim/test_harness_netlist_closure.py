#!/usr/bin/env python3
"""Pins the shared netlist-closure selection and live-file hashing.

    python3 sim/test_harness_netlist_closure.py    # or: python3 -m unittest ...

Standard-library ``unittest`` only, and deliberately PDK-free and
ngspice-free, like every ``sim/test_harness_*.py`` module (the convention
``sim/test_harness_checks.py`` sets): it puts ``sim/`` on ``sys.path`` and
imports the ``harness`` package, so it runs on a bare runner.

Why this file exists (issue #887)
---------------------------------

``harness/netlist_closure.py`` holds the two steps the signoff freshness
checker (``verification/signoff/check_tier_report.py``) and the cold-lockout
report (``sim/gate-driver-core-drive-with-uvlo/klt/cold_lockout_regression.py``)
each used to carry a private copy of: which ``environment.netlist_closure``
entries count (``scope == "repo"``), and how a recorded file is read (joined
to the repo root, then streamed through SHA-256). Both consumers' own suites
pin their verdicts and diagnostics; these tests pin the shared contract those
now rest on, so a drift in it cannot pass as "the other command's business":

* ``None`` (nothing recorded to anchor to) is not ``[]`` (recorded, but naming
  no repository file) -- the two callers report them differently;
* the selection is by ``scope`` alone: a non-dict entry and an entry of any
  other scope never count, whatever path they name;
* a recorded path is read at exactly ``repo_root / path``, never relative to
  the working directory, and is live only when it is a file there;
* the digest is the bare 64-hex form ``netlist_closure[].sha256`` records --
  no ``sha256:`` prefix (the signoff checker adds its own) -- and it holds
  for a file larger than one read of the streaming hasher;
* the evidence writer's view of the same read returns that digest with the
  number of bytes read (issue #1698).
"""

from __future__ import annotations

import hashlib
import os
import sys
import tempfile
import unittest
from pathlib import Path

SIM_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SIM_DIR))

from harness import evidence_store, netlist_closure  # noqa: E402

BIG = bytes(range(256)) * (3 * 1024) + b".end\n"


def entry(path, scope: str = "repo", sha256: str = "0" * 64) -> dict:
    return {"path": path, "scope": scope, "sha256": sha256}


def envelope(closure) -> dict:
    return {"environment": {"netlist_closure": closure}}


class RepoScopedEntriesTests(unittest.TestCase):
    def test_nothing_recorded_is_none(self):
        for env in (
            {},
            {"environment": None},
            {"environment": {}},
            envelope(None),
            envelope("design/dut.spice"),
            envelope({"path": "design/dut.spice"}),
            envelope([]),
        ):
            with self.subTest(envelope=env):
                self.assertIsNone(netlist_closure.repo_scoped_entries(env))

    def test_only_repo_scoped_dicts_count_in_recorded_order(self):
        body, dut = entry("sim/k/body.spice"), entry("design/dut.spice")
        closure = [
            "design/dut.spice",
            {"path": "elsewhere/model.spice"},
            entry("/pdk/models.spice", scope="external"),
            body,
            None,
            7,
            dut,
        ]
        self.assertEqual(
            netlist_closure.repo_scoped_entries(envelope(closure)), [body, dut]
        )

    def test_recorded_closure_naming_no_repo_file_is_empty_not_none(self):
        closure = [entry("/pdk/models.spice", scope="external"), 7, None]
        self.assertEqual(netlist_closure.repo_scoped_entries(envelope(closure)), [])


class LiveFileTests(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name).resolve() / "repo"
        self.body = self.root / "sim" / "k" / "body.spice"
        self.body.parent.mkdir(parents=True)
        self.body.write_bytes(b"BODY")

    def test_recorded_path_is_read_under_the_repo_root_not_the_cwd(self):
        other = tempfile.TemporaryDirectory()
        self.addCleanup(other.cleanup)
        cwd = Path(other.name).resolve()
        (cwd / "sim" / "k").mkdir(parents=True)
        (cwd / "sim" / "k" / "body.spice").write_bytes(b"IMPOSTOR")
        (cwd / "only-under-cwd.spice").write_bytes(b"IMPOSTOR")
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(cwd)
        self.assertEqual(
            netlist_closure.live_file(self.root, entry("sim/k/body.spice")),
            self.body,
        )
        self.assertIsNone(
            netlist_closure.live_file(self.root, entry("only-under-cwd.spice"))
        )

    def test_missing_or_non_file_is_none(self):
        self.assertIsNone(netlist_closure.live_file(self.root, entry("sim/k/gone.spice")))
        self.assertIsNone(netlist_closure.live_file(self.root, entry("sim/k")))

    def test_non_string_path_is_none(self):
        for path in (None, 7, ["sim/k/body.spice"], {"path": "sim/k/body.spice"}):
            with self.subTest(path=path):
                self.assertIsNone(netlist_closure.live_file(self.root, entry(path)))
        self.assertIsNone(netlist_closure.live_file(self.root, {"scope": "repo"}))


class Sha256FileTests(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.path = Path(td.name).resolve() / "netlist.spice"

    def test_bare_hex_digest_of_the_file_bytes(self):
        self.path.write_bytes(b"BODY")
        digest = netlist_closure.sha256_file(self.path)
        self.assertEqual(digest, hashlib.sha256(b"BODY").hexdigest())
        self.assertRegex(digest, r"\A[0-9a-f]{64}\Z")

    def test_empty_file(self):
        self.path.write_bytes(b"")
        self.assertEqual(
            netlist_closure.sha256_file(self.path), hashlib.sha256(b"").hexdigest()
        )

    def test_file_larger_than_one_read(self):
        self.path.write_bytes(BIG)
        self.assertEqual(
            netlist_closure.sha256_file(self.path), hashlib.sha256(BIG).hexdigest()
        )

    def test_digest_and_count_through_both_interfaces(self):
        # Empty, and longer than two of the reader's 1 MiB chunks.
        for data in (b"", BIG * 3):
            with self.subTest(size=len(data)):
                self.path.write_bytes(data)
                digest = hashlib.sha256(data).hexdigest()
                self.assertEqual(netlist_closure.sha256_file(self.path), digest)
                self.assertEqual(
                    evidence_store.sha256_file(self.path), (digest, len(data))
                )


if __name__ == "__main__":
    unittest.main()
