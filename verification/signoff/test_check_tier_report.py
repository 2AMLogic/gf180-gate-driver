#!/usr/bin/env python3
"""Regression tests for check_tier_report.py's pin anchoring (issue #288).

Stdlib only; builds throwaway repos under a temp dir, no klt, no PDK. Covers
the artifact-bound generic bindings (envelope-relative string path,
repo-scoped object path, malformed/missing/stale/wrong-item cases,
``source`` unable to redirect an explicit binding), the record-format
``generic-records`` envelope and its ``records`` reference (issue #1446),
the legacy item-8 ``source`` fallback, a compound item-11-style list, the
inventory listed-hash check, the unified-diff drift report (issue #719), the
CLI summary's citation count and rejected-evidence path (issue #874), and a
smoke check of the committed tree. A klt-gated class at the end drives the
real item-10 attest gate on both envelope formats in a scratch git repo.
"""

from __future__ import annotations

import contextlib
import copy
import hashlib
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import check_tier_report as c


def sha(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def expanded_citations(manifest: dict) -> int:
    """Independent oracle for the citation count ``main`` reports: one per entry, one per list member."""
    return sum(len(entry) if isinstance(entry, list) else 1 for entry in manifest["evidence"].values())


class Repo:
    """A scratch repo root with helpers to lay down artifacts and envelopes."""

    def __init__(self, tmp: str):
        self.root = Path(tmp).resolve()

    def write(self, rel: str, data: bytes | str) -> Path:
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data if isinstance(data, bytes) else data.encode())
        return path

    def envelope(self, rel: str, item: int | None, input_path, artifact_rel: str | None, source: str | None = None,
                 hash_override: str | None = None) -> str:
        env: dict = {"schema_version": 1, "kind": "generic", "status": "pass"}
        if item is not None:
            env["t1_item"] = item
        if source is not None:
            env["source"] = source
        inp: dict = {}
        if artifact_rel is not None:
            inp["content_hash"] = hash_override or sha((self.root / artifact_rel).read_bytes())
        if input_path is not None:
            inp["path"] = input_path
        env["provenance"] = {"input": inp}
        self.write(rel, json.dumps(env))
        return rel

    def manifest(self, **items) -> dict:
        return {"evidence": items}

    def anchor(self, manifest: dict) -> list[str]:
        return c.anchor_citations(manifest, repo_root=self.root)[0]


class ArtifactBoundGeneric(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.r = Repo(self._tmp.name)
        self.r.write("layout/a.gds", b"GDS-BYTES")
        self.pin = sha(b"GDS-BYTES")

    def cite(self, item: int, env_rel: str, pin: str | None = None) -> dict:
        entry = {"file": env_rel}
        if pin is not False:
            entry["content_hash"] = pin or self.pin
        return self.r.manifest(**{str(item): entry})

    def test_repo_scoped_object_path_passes(self):
        env = self.r.envelope("sig/e.json", 2, {"path": "layout/a.gds", "scope": "repo"}, "layout/a.gds")
        self.assertEqual(self.r.anchor(self.cite(2, env)), [])

    def test_string_path_resolves_beside_envelope(self):
        self.r.write("sig/inv.md", "x")
        pin = sha(b"x")
        env = self.r.envelope("sig/e.json", 1, "inv.md", "sig/inv.md")
        self.assertEqual(self.r.anchor(self.cite(1, env, pin)), [])

    def test_string_path_is_not_repo_relative(self):
        # "layout/a.gds" beside sig/ does not exist -> missing, not silently repo-relative.
        env = self.r.envelope("sig/e.json", 2, "layout/a.gds", "layout/a.gds")
        failures = self.r.anchor(self.cite(2, env))
        self.assertTrue(any("does not exist" in f for f in failures), failures)

    def test_stale_artifact_fails(self):
        env = self.r.envelope("sig/e.json", 2, {"path": "layout/a.gds", "scope": "repo"}, "layout/a.gds")
        manifest = self.cite(2, env)
        self.r.write("layout/a.gds", b"EDITED")
        failures = self.r.anchor(manifest)
        self.assertTrue(any("stale citation" in f for f in failures), failures)

    def test_restoring_artifact_passes_again(self):
        env = self.r.envelope("sig/e.json", 2, {"path": "layout/a.gds", "scope": "repo"}, "layout/a.gds")
        manifest = self.cite(2, env)
        self.r.write("layout/a.gds", b"EDITED")
        self.assertTrue(self.r.anchor(manifest))
        self.r.write("layout/a.gds", b"GDS-BYTES")
        self.assertEqual(self.r.anchor(manifest), [])

    def test_missing_artifact_fails(self):
        env = self.r.envelope("sig/e.json", 2, {"path": "layout/gone.gds", "scope": "repo"}, None)
        failures = self.r.anchor(self.cite(2, env))
        self.assertTrue(any("does not exist" in f for f in failures), failures)

    def test_missing_manifest_pin_fails(self):
        env = self.r.envelope("sig/e.json", 2, {"path": "layout/a.gds", "scope": "repo"}, "layout/a.gds")
        failures = self.r.anchor(self.cite(2, env, pin=False))
        self.assertTrue(any("pins no content_hash" in f for f in failures), failures)

    def test_wrong_t1_item_fails(self):
        env = self.r.envelope("sig/e.json", 10, {"path": "layout/a.gds", "scope": "repo"}, "layout/a.gds")
        failures = self.r.anchor(self.cite(2, env))
        self.assertTrue(any("declares t1_item" in f for f in failures), failures)

    def test_missing_or_nonint_t1_item_fails(self):
        for item in (None, True):
            env = self.r.envelope("sig/e.json", None, {"path": "layout/a.gds", "scope": "repo"}, "layout/a.gds")
            if item is True:
                data = json.loads((self.r.root / env).read_text())
                data["t1_item"] = True
                self.r.write(env, json.dumps(data))
            failures = self.r.anchor(self.cite(1, env))
            self.assertTrue(any("declares t1_item" in f for f in failures), (item, failures))

    def test_malformed_declared_paths_fail_without_source_fallback(self):
        bad = [
            7,
            "",
            {"path": "layout/a.gds"},  # no scope
            {"path": "layout/a.gds", "scope": "envelope"},
            {"path": "", "scope": "repo"},
            {"path": 3, "scope": "repo"},
            {"path": "/etc/passwd", "scope": "repo"},
            {"path": "../outside.bin", "scope": "repo"},
        ]
        for declared in bad:
            # `source` points at a perfectly valid, correctly pinned file: a
            # malformed declared binding must still fail rather than fall back.
            env = self.r.envelope("sig/e.json", 2, declared, "layout/a.gds", source="layout/a.gds")
            failures = self.r.anchor(self.cite(2, env))
            self.assertTrue(failures, f"declared path {declared!r} was accepted")

    def test_source_cannot_redirect_an_explicit_binding(self):
        self.r.write("layout/other.gds", b"OTHER")
        env = self.r.envelope("sig/e.json", 2, {"path": "layout/a.gds", "scope": "repo"}, "layout/a.gds",
                              source="layout/other.gds")
        # pin matches the declared artifact; passes and is unaffected by `source`.
        self.assertEqual(self.r.anchor(self.cite(2, env)), [])
        # a pin of the `source` file must NOT be accepted for the declared artifact.
        failures = self.r.anchor(self.cite(2, env, pin=sha(b"OTHER")))
        self.assertTrue(any("stale citation" in f for f in failures), failures)


class LegacyAndCompound(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.r = Repo(self._tmp.name)
        self.r.write("design/report.md", "report")

    def test_item8_source_fallback_still_anchors(self):
        env = {"schema_version": 1, "kind": "generic", "status": "pass", "source": "design/report.md",
               "provenance": {"input": {"content_hash": sha(b"report")}}}
        self.r.write("sig/c.json", json.dumps(env))
        manifest = self.r.manifest(**{"8": {"file": "sig/c.json", "content_hash": sha(b"report")}})
        self.assertEqual(self.r.anchor(manifest), [])
        self.r.write("design/report.md", "edited")
        self.assertTrue(any("stale citation" in f for f in self.r.anchor(manifest)))

    def test_item8_without_source_fails(self):
        env = {"schema_version": 1, "kind": "generic", "status": "pass", "provenance": {"input": {}}}
        self.r.write("sig/c.json", json.dumps(env))
        manifest = self.r.manifest(**{"8": {"file": "sig/c.json", "content_hash": sha(b"report")}})
        self.assertTrue(any("names no input path" in f for f in self.r.anchor(manifest)))

    def test_compound_item_anchors_each_half(self):
        self.r.write("layout/a.gds", b"GDS")
        a = self.r.envelope("sig/a.json", 11, {"path": "layout/a.gds", "scope": "repo"}, "layout/a.gds")
        legacy = {"schema_version": 1, "kind": "generic", "status": "pass", "source": "design/report.md",
                  "provenance": {"input": {"content_hash": sha(b"report")}}}
        self.r.write("sig/b.json", json.dumps(legacy))
        manifest = self.r.manifest(**{"11": [
            {"file": a, "content_hash": sha(b"GDS")},
            {"file": "sig/b.json", "content_hash": sha(b"report")},
        ]})
        self.assertEqual(self.r.anchor(manifest), [])
        self.r.write("design/report.md", "edited")
        failures = self.r.anchor(manifest)
        self.assertEqual(len(failures), 1)
        self.assertIn("item 11[1]", failures[0])

    def test_anchor_pass_counts_each_compound_member(self):
        self.r.write("layout/a.gds", b"GDS")
        a = self.r.envelope("sig/a.json", 11, {"path": "layout/a.gds", "scope": "repo"}, "layout/a.gds")
        manifest = self.r.manifest(**{"11": [
            {"file": a, "content_hash": sha(b"GDS")},
            7,
            {"file": "sig/gone.json", "content_hash": sha(b"GDS")},
        ]})
        failures, count = c.anchor_citations(manifest, repo_root=self.r.root)
        self.assertEqual(count, 3)
        self.assertEqual([failure.split(":")[0] for failure in failures], ["item 11[1]", "item 11[2]"])

    def test_rejected_evidence_shape_has_no_count(self):
        for evidence in (None, [], "sig/a.json"):
            failures, count = c.anchor_citations({"evidence": evidence}, repo_root=self.r.root)
            self.assertEqual(failures, [f"manifest has no evidence object: {c.MANIFEST}"], evidence)
            self.assertIsNone(count, evidence)


class NativeEnvelopeRepoScopedInput(unittest.TestCase):
    """klt 0.7 drc/erc/lvs envelopes name their input as ``{path, scope: repo}``."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.r = Repo(self._tmp.name)
        self.r.write("layout/a.gds", b"GDS")
        self.pin = sha(b"GDS")

    def drc(self, file_field):
        self.r.write("layout/drc/r.json", json.dumps({"violations": [], "file": file_field}))
        return self.r.manifest(**{"3": {"file": "layout/drc/r.json", "content_hash": self.pin}})

    def test_repo_scoped_object_input_anchors(self):
        manifest = self.drc({"path": "layout/a.gds", "scope": "repo"})
        self.assertEqual(self.r.anchor(manifest), [])

    def test_repo_scoped_object_input_detects_a_stale_artifact(self):
        manifest = self.drc({"path": "layout/a.gds", "scope": "repo"})
        self.r.write("layout/a.gds", b"EDITED")
        failures = self.r.anchor(manifest)
        self.assertEqual(len(failures), 1)
        self.assertIn("stale citation", failures[0])

    def test_external_scope_object_names_no_usable_input(self):
        manifest = self.drc({"path": None, "scope": "external"})
        self.assertTrue(any("names no input path" in f for f in self.r.anchor(manifest)))


class SimEnvelopeNetlistClosure(unittest.TestCase):
    """``klt sim`` envelopes anchor on the body netlist and on every repo file it simulated (issue #367)."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.r = Repo(self._tmp.name)
        self.r.write("sim/k/body.spice", b"BODY")
        self.r.write("design/dut.spice", b"DUT")
        self.pin = sha(b"BODY")
        closure = [
            {"path": "sim/k/../k/body.spice", "scope": "repo", "sha256": hashlib.sha256(b"BODY").hexdigest()},
            {"path": "design/dut.spice", "scope": "repo", "sha256": hashlib.sha256(b"DUT").hexdigest()},
        ]
        env = {
            "schema_version": 3,
            "netlist": {"path": "sim/k/body.spice", "scope": "repo"},
            "corner_count": 1,
            "measurements": [],
            "environment": {"netlist_closure": closure},
        }
        self.r.write("sim/k/env.json", json.dumps(env))
        self.manifest = self.r.manifest(**{"5": [{"file": "sim/k/env.json", "content_hash": self.pin}]})

    def test_hashes_body_and_dut_once_per_citation(self):
        self.manifest["evidence"]["5"] *= 2
        with mock.patch.object(c, "sha256_file", wraps=c.sha256_file) as hashed:
            self.assertEqual(self.r.anchor(self.manifest), [])
        per_citation = [
            mock.call(self.r.root / "sim/k/body.spice"),
            mock.call(self.r.root / "design/dut.spice"),
        ]
        self.assertEqual(hashed.call_args_list, per_citation * 2)

    def test_editing_the_body_netlist_is_stale(self):
        self.r.write("sim/k/body.spice", b"EDITED")
        self.assertTrue(any("stale citation" in f for f in self.r.anchor(self.manifest)))

    def test_fresh_manifest_pin_still_checks_body_closure_hash(self):
        self.r.write("sim/k/body.spice", b"EDITED")
        self.manifest["evidence"]["5"][0]["content_hash"] = sha(b"EDITED")
        failures = self.r.anchor(self.manifest)
        self.assertEqual(len(failures), 1)
        self.assertIn("stale simulation input sim/k/../k/body.spice", failures[0])
        self.assertIn(f"but the live file is {sha(b'EDITED')}", failures[0])

    def test_editing_the_included_dut_is_stale(self):
        self.r.write("design/dut.spice", b"EDITED")
        failures = self.r.anchor(self.manifest)
        self.assertEqual(len(failures), 1)
        self.assertIn("stale simulation input design/dut.spice", failures[0])
        self.assertIn(f"but the live file is {sha(b'EDITED')}", failures[0])

    def test_stale_dut_message_names_the_digest_that_decided(self):
        stale, restored = sha(b"EDITED"), sha(b"DUT")
        dut = self.r.root / "design/dut.spice"
        real_sha256_file = c.sha256_file
        first_read = True

        def sha256_file_racing_a_restore(path):
            nonlocal first_read
            if path == dut and first_read:
                first_read = False
                return stale
            return real_sha256_file(path)

        with mock.patch.object(c, "sha256_file", side_effect=sha256_file_racing_a_restore) as hashed:
            failures = self.r.anchor(self.manifest)
        self.assertEqual(len(failures), 1)
        self.assertIn("stale simulation input design/dut.spice", failures[0])
        self.assertIn(f"but the live file is {stale}", failures[0])
        self.assertNotIn(f"but the live file is {restored}", failures[0])
        self.assertEqual(hashed.call_args_list.count(mock.call(dut)), 1)

    def test_missing_closure_fails(self):
        env = json.loads((self.r.root / "sim/k/env.json").read_text())
        del env["environment"]["netlist_closure"]
        self.r.write("sim/k/env.json", json.dumps(env))
        self.assertTrue(any("netlist_closure" in f for f in self.r.anchor(self.manifest)))


class YieldReportSamplesInput(unittest.TestCase):
    """A ``klt yield`` report names its sample set beside itself (issue #368)."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.r = Repo(self._tmp.name)
        self.r.write("verification/signoff/yield/s.samples.json", b"SAMPLES")
        self.r.write("verification/signoff/yield/s.yield.json",
                     json.dumps({"samples": "s.samples.json", "measurement_count": 1, "measurements": []}))
        self.manifest = self.r.manifest(**{"6": [{"file": "verification/signoff/yield/s.yield.json",
                                                  "content_hash": sha(b"SAMPLES"), "rows": ["a"]}]})

    def test_samples_beside_report_anchor(self):
        self.assertEqual(self.r.anchor(self.manifest), [])

    def test_edited_samples_fail(self):
        self.r.write("verification/signoff/yield/s.samples.json", b"EDITED")
        failures = self.r.anchor(self.manifest)
        self.assertEqual(len(failures), 1)
        self.assertIn("stale citation", failures[0])

    def test_missing_samples_fail(self):
        (self.r.root / "verification/signoff/yield/s.samples.json").unlink()
        self.assertTrue(any("does not exist" in f for f in self.r.anchor(self.manifest)))


class PexTestbenchInputs(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.r = Repo(tmp.name)
        self.r.write("layout/chip.gds", b"GDS")
        self.r.write("sim/body.spice", "* bench\n")
        self.r.write("sim/dut.spice", "* schematic DUT\n")
        benches = []
        for name, limit in [("nominal", 0.5), ("stretch", 1.0)]:
            request = f"sim/{name}.json"
            self.r.write(request, json.dumps({"min": limit}))
            bench = {}
            for field, path in [
                ("request", request),
                ("netlist", "sim/body.spice"),
                ("schematic_netlist", "sim/dut.spice"),
            ]:
                bench[field] = {"path": path, "scope": "repo"}
                bench[f"{field}_sha256"] = sha((self.r.root / path).read_bytes())
            benches.append(bench)
        self.report = {
            "layout": {"path": "layout/chip.gds", "scope": "repo"},
            "netlist": {"path": "generated/extracted.spice", "scope": "repo"},
            "body_bias": {},
            "delta": {},
            "testbenches": benches,
        }
        self.manifest = self.r.manifest(
            **{"7": {"file": "sig/selected.json", "content_hash": sha(b"GDS")}}
        )
        self.r.write("sig/selected.json", json.dumps(self.report))

    def test_each_request_limit_is_anchored(self):
        for name in ("nominal", "stretch"):
            path = f"sim/{name}.json"
            with self.subTest(path=path):
                original = (self.r.root / path).read_bytes()
                self.r.write(path, '{"min": 0.55}')
                failures = self.r.anchor(self.manifest)
                self.assertEqual(len(failures), 1, failures)
                self.assertIn("item 7:", failures[0])
                self.assertIn("stale", failures[0])
                self.assertIn(path, failures[0])
                self.r.write(path, original)
                self.assertEqual(self.r.anchor(self.manifest), [])

    def assert_shared_input_fails(self, path, problem):
        failures = self.r.anchor(self.manifest)
        self.assertEqual(len(failures), 2, failures)
        for index, failure in enumerate(failures):
            self.assertIn(f"item 7: PEX testbenches[{index}]", failure)
            self.assertIn(path, failure)
            self.assertIn(problem, failure)

    def test_shared_spice_inputs_are_checked_for_each_bench(self):
        for path in ("sim/body.spice", "sim/dut.spice"):
            with self.subTest(path=path):
                original = (self.r.root / path).read_bytes()
                self.r.write(path, "* edited\n")
                self.assert_shared_input_fails(path, "stale")
                (self.r.root / path).unlink()
                self.assert_shared_input_fails(path, "does not exist")
                self.r.write(path, original)
                self.assertEqual(self.r.anchor(self.manifest), [])

    def test_stretch_must_have_its_own_digest_even_for_a_shared_input(self):
        del self.report["testbenches"][1]["netlist_sha256"]
        self.r.write("sig/selected.json", json.dumps(self.report))
        failures = self.r.anchor(self.manifest)
        self.assertEqual(len(failures), 1, failures)
        self.assertIn("item 7: PEX testbenches[1]", failures[0])
        self.assertIn("sim/body.spice", failures[0])
        self.assertIn("netlist_sha256", failures[0])

    def test_unusable_testbench_records_fail_with_the_item_label(self):
        for benches in ([], [None], [{"request": {"scope": "repo", "path": ""}}]):
            with self.subTest(benches=benches):
                self.report["testbenches"] = benches
                self.r.write("sig/selected.json", json.dumps(self.report))
                failures = self.r.anchor(self.manifest)
                self.assertTrue(failures)
                self.assertTrue(all(f.startswith("item 7:") for f in failures), failures)


class InventoryListedHashes(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.r = Repo(self._tmp.name)
        self.r.write("design/x.sch", "sch")
        self.r.write("sim/pdk.json", "pdk")
        inv = (
            "| `design/x.sch` | `%s` |\n"
            "PDK: `sim/pdk.json` (sha256\n  `%s`)\n" % (sha(b"sch"), sha(b"pdk"))
        )
        self.r.write("sig/d.inventory.md", inv)
        self.pin = sha(inv.encode())
        env = self.r.envelope("sig/d.generic.json", 1,
                              {"path": "sig/d.inventory.md", "scope": "repo"}, "sig/d.inventory.md")
        self.manifest = self.r.manifest(**{"1": {"file": env, "content_hash": self.pin}})

    def refresh_pin(self):
        self.manifest["evidence"]["1"]["content_hash"] = sha((self.r.root / "sig/d.inventory.md").read_bytes())
        self.r.envelope("sig/d.generic.json", 1, {"path": "sig/d.inventory.md", "scope": "repo"}, "sig/d.inventory.md")

    def test_clean_inventory_passes(self):
        self.assertEqual(self.r.anchor(self.manifest), [])

    def test_editing_a_listed_source_fails(self):
        self.r.write("design/x.sch", "edited")
        failures = self.r.anchor(self.manifest)
        self.assertTrue(any("stale listing for design/x.sch" in f for f in failures), failures)

    def test_listed_file_missing_fails(self):
        (self.r.root / "sim/pdk.json").unlink()
        failures = self.r.anchor(self.manifest)
        self.assertTrue(any("listed file does not exist" in f for f in failures), failures)

    def test_inventory_with_no_listed_hashes_fails(self):
        self.r.write("sig/d.inventory.md", "nothing hashed here")
        self.refresh_pin()
        failures = self.r.anchor(self.manifest)
        self.assertTrue(any("lists no" in f for f in failures), failures)

    def test_editing_the_inventory_without_refresh_fails(self):
        text = (self.r.root / "sig/d.inventory.md").read_text()
        self.r.write("sig/d.inventory.md", text + "\nextra\n")
        failures = self.r.anchor(self.manifest)
        self.assertTrue(any("stale citation" in f for f in failures), failures)


class RecordsFormatEnvelope(unittest.TestCase):
    """Pass 1 on a ``generic-records`` envelope (issue #1446).

    The manifest pin is the attest inventory's hash and the envelope's
    declared ``provenance.input.path`` names that inventory, so the kind
    anchors through the declared-input rule exactly like ``generic``. What
    the format adds is the ``records`` reference, which must be a repo-scoped
    object naming an existing in-repo file; the kind never falls back to
    ``source``. The records lines themselves are deliberately not re-hashed
    here -- the grader does that in the fresh render, as it did the classic
    envelope's pins.
    """

    RECORDS = b'{"inventory":"sig/attest.json"}\n\n{"path":"README.md","role":"hygiene","sha256":"00"}\n'
    VALID = {"path": "sig/e.json.records", "scope": "repo"}

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.r = Repo(self._tmp.name)
        self.r.write("sig/attest.json", b"INVENTORY")
        self.r.write("sig/e.json.records", self.RECORDS)
        self.pin = sha(b"INVENTORY")

    def envelope(self, records=VALID, **overrides) -> dict:
        inp = {"path": {"path": "sig/attest.json", "scope": "repo"}, "content_hash": self.pin}
        if records is not None:
            inp["records"] = records
        env = {
            "schema_version": 1, "kind": "generic-records", "status": "pass", "t1_item": 10,
            "source": "sig/attest.json",
            "attestation": {"record_format": 2, "checks": [], "covered": ["README.md"]},
            "provenance": {"input": inp},
        }
        env.update(overrides)
        return env

    def anchor(self, env: dict, pin: str | None = None) -> list[str]:
        self.r.write("sig/e.json", json.dumps(env))
        return self.r.anchor(self.r.manifest(**{"10": {"file": "sig/e.json", "content_hash": pin or self.pin}}))

    def test_anchors_through_the_inventory_with_the_records_reference_in_place(self):
        self.assertEqual(self.anchor(self.envelope()), [])

    def test_kind_is_read_from_the_kind_field(self):
        self.assertEqual(c.envelope_kind(self.envelope()), "generic-records")
        self.assertEqual(c.envelope_kind({"kind": "generic"}), "generic")
        self.assertIsNone(c.envelope_kind({"kind": "generic-records-v9"}))
        self.assertEqual(c.INPUT_PATH_FIELDS["generic-records"], c.INPUT_PATH_FIELDS["generic"])

    def test_records_lines_are_left_to_the_grader(self):
        # The only records line carries a digest that matches nothing on disk, and
        # pass 1 still anchors: the grader re-hashes the lines in the fresh render.
        self.assertEqual(self.anchor(self.envelope()), [])

    def test_pin_is_the_inventory_hash_not_the_records_file(self):
        failures = self.anchor(self.envelope(), pin=sha(self.RECORDS))
        self.assertTrue(any("stale citation" in f for f in failures), failures)

    def test_edited_inventory_is_stale(self):
        env = self.envelope()
        self.r.write("sig/attest.json", b"EDITED")
        failures = self.anchor(env)
        self.assertTrue(any("stale citation" in f for f in failures), failures)

    def test_missing_records_reference_fails(self):
        failures = self.anchor(self.envelope(records=None))
        self.assertEqual(failures, [
            "item 10: generic-records envelope sig/e.json: record-format envelope declares no "
            "provenance.input.records {path, scope} object"
        ])

    def test_string_records_reference_fails(self):
        failures = self.anchor(self.envelope(records="sig/e.json.records"))
        self.assertEqual(len(failures), 1, failures)
        self.assertIn("declares no provenance.input.records {path, scope} object", failures[0])

    def test_records_reference_must_be_repo_scoped(self):
        failures = self.anchor(self.envelope(records={"path": "sig/e.json.records", "scope": "envelope"}))
        self.assertEqual(len(failures), 1, failures)
        self.assertIn("provenance.input.records must carry scope 'repo', got 'envelope'", failures[0])

    def test_records_reference_resolving_outside_the_repository_fails(self):
        failures = self.anchor(self.envelope(records={"path": "../e.records", "scope": "repo"}))
        self.assertEqual(len(failures), 1, failures)
        self.assertIn("provenance.input.records resolves outside the repository", failures[0])

    def test_missing_records_file_fails(self):
        failures = self.anchor(self.envelope(records={"path": "sig/gone.records", "scope": "repo"}))
        self.assertEqual(len(failures), 1, failures)
        self.assertIn("records file does not exist", failures[0])

    def test_a_records_problem_does_not_hide_a_stale_pin(self):
        self.r.write("sig/attest.json", b"EDITED")
        failures = self.anchor(self.envelope(records=None))
        self.assertEqual(len(failures), 2, failures)
        self.assertTrue(any("stale citation" in f for f in failures), failures)

    def test_wrong_t1_item_fails(self):
        failures = self.anchor(self.envelope(t1_item=9))
        self.assertEqual(failures, ["item 10: envelope sig/e.json declares t1_item 9, cited for item 10"])

    def test_no_declared_path_does_not_fall_back_to_source(self):
        env = self.envelope()
        del env["provenance"]["input"]["path"]
        failures = self.anchor(env)
        self.assertEqual(len(failures), 1, failures)
        self.assertIn("declares no provenance.input.path", failures[0])
        self.assertIn("never falls back to source", failures[0])

    def test_malformed_declared_path_fails_as_for_generic(self):
        env = self.envelope()
        env["provenance"]["input"]["path"] = {"path": "sig/attest.json", "scope": "envelope"}
        failures = self.anchor(env)
        self.assertEqual(len(failures), 1, failures)
        self.assertIn("generic envelope sig/e.json: provenance.input.path object must carry scope 'repo'", failures[0])

    def test_classic_generic_envelope_needs_no_records_reference(self):
        env = self.envelope(kind="generic")
        del env["provenance"]["input"]["records"]
        self.assertEqual(self.anchor(env), [])


class ReportDriftDiff(unittest.TestCase):
    """Drift between a fresh render and the committed report is a bounded unified diff (issue #719).

    Exact parsed equality decides the verdict; on mismatch ``first_difference``
    returns a one-line summary followed by ``difflib.unified_diff`` of both
    reports serialized as indented, key-sorted JSON -- ``-`` committed, ``+``
    fresh -- held to ``DIFF_MAX_LINES`` whole hunks, with the cut announced.
    No report field is special-cased, so a change anywhere in the document is
    named with both of its values.
    """

    def report(self) -> dict:
        return {
            "schema_version": 1,
            "block": "scratch",
            "kind": "analog",
            "tier": None,
            "t1_item_count": 2,
            "build_t1_item_count": 2,
            "t1_met_count": 1,
            "build": {"version": "0.9.3.dev1+gaaaa", "git_commit": "aaaa", "dirty": False},
            "items": [
                {"tier": "T1", "id": 1, "title": "Design sources — committed", "text": "committed sources",
                 "status": "met", "reason": None,
                 "citation": {"file": "a.json", "content_hash": "sha256:aa"}},
                {"tier": "T1", "id": 2, "title": "Layout", "text": "drawn layout",
                 "status": "unmet", "reason": "check_failed", "citation": None},
            ],
        }

    def drift(self, *edits) -> str:
        """``first_difference`` for a fresh render the edits applied to a copy of the fixture."""
        committed = self.report()
        fresh = copy.deepcopy(committed)
        for edit in edits:
            edit(fresh)
        return c.first_difference(fresh, committed)

    @staticmethod
    def sides(text: str) -> tuple[list[str], list[str]]:
        """The ``-`` and ``+`` lines of a diff, markers and indentation stripped."""
        lines = text.splitlines()
        minus = [line[1:].strip() for line in lines if line.startswith("-") and not line.startswith("---")]
        plus = [line[1:].strip() for line in lines if line.startswith("+") and not line.startswith("+++")]
        return minus, plus

    @staticmethod
    def many_hunk_report() -> dict:
        # 40 single-line changes 38 lines apart: one hunk each, far more than the bound holds.
        return {"items": [
            {"id": i, "notes": [f"note {i}.{k}" for k in range(30)], "status": "met", "title": f"item {i}"}
            for i in range(40)
        ]}

    def assert_hunks_are_complete(self, diff_lines: list[str]) -> None:
        """Every shown hunk body carries exactly the line counts its ``@@`` header declares."""
        headers = [i for i, line in enumerate(diff_lines) if line.startswith("@@")]
        self.assertTrue(headers, "no hunk header in the diff")
        for start, stop in zip(headers, headers[1:] + [len(diff_lines)]):
            body = [line for line in diff_lines[start + 1:stop] if not line.startswith("[")]
            counts = re.match(r"@@ -\d+(?:,(\d+))? \+\d+(?:,(\d+))? @@", diff_lines[start])
            old, new = int(counts.group(1) or 1), int(counts.group(2) or 1)
            self.assertEqual(sum(line.startswith((" ", "-")) for line in body), old, diff_lines[start])
            self.assertEqual(sum(line.startswith((" ", "+")) for line in body), new, diff_lines[start])

    def test_identical_reports_have_no_difference(self):
        committed = self.report()
        self.assertIsNone(c.first_difference(self.report(), committed))
        # Parsed equality ignores key order: a re-ordered rendering is not drift.
        reordered = {key: committed[key] for key in reversed(list(committed))}
        reordered["build"] = {key: committed["build"][key] for key in reversed(list(committed["build"]))}
        self.assertIsNone(c.first_difference(self.report(), reordered))

    def test_item_text_change_shows_both_texts(self):
        def edit(fresh):
            fresh["items"][0]["text"] = "edited text"

        minus, plus = self.sides(self.drift(edit))
        self.assertEqual(minus, ['"text": "committed sources",'])
        self.assertEqual(plus, ['"text": "edited text",'])

    def test_item_status_change_shows_both_sides(self):
        def edit(fresh):
            fresh["items"][1]["status"] = "met"

        minus, plus = self.sides(self.drift(edit))
        self.assertEqual(minus, ['"status": "unmet",'])
        self.assertEqual(plus, ['"status": "met",'])

    def test_field_outside_the_old_allowlists_is_reported(self):
        # build_t1_item_count was on neither hand-kept list: it used to fall
        # through to "re-inspect them".
        def edit(fresh):
            fresh["build_t1_item_count"] = 3

        minus, plus = self.sides(self.drift(edit))
        self.assertEqual(minus, ['"build_t1_item_count": 2,'])
        self.assertEqual(plus, ['"build_t1_item_count": 3,'])

    def test_added_report_field_is_reported(self):
        def edit(fresh):
            fresh["a_new_report_field"] = {"k": [1, 2]}

        minus, plus = self.sides(self.drift(edit))
        self.assertEqual(minus, [])
        self.assertEqual(plus, ['"a_new_report_field": {', '"k": [', '1,', '2', ']', '},'])

    def test_item_dropped_by_the_fresh_render_shows_as_removed(self):
        committed = self.report()
        fresh = self.report()
        fresh["items"].pop()
        minus, plus = self.sides(c.first_difference(fresh, committed))
        self.assertIn('"title": "Layout"', minus)
        self.assertNotIn('"title": "Layout"', plus)

    def test_diff_is_bounded_to_whole_hunks_and_says_so(self):
        committed = self.many_hunk_report()
        fresh = copy.deepcopy(committed)
        for item in fresh["items"]:
            item["status"] = "unmet"
        diff_lines = c.first_difference(fresh, committed).splitlines()[1:]
        notices = [line for line in diff_lines if line.startswith("[")]
        self.assertEqual(len(notices), 1, "expected exactly one truncation notice")
        shown, total, omitted = map(
            int, re.search(r"\[diff truncated: (\d+) of (\d+) diff lines shown, (\d+) omitted", notices[0]).groups()
        )
        self.assertLessEqual(shown, c.DIFF_MAX_LINES)
        self.assertGreater(omitted, 0)
        self.assertEqual((shown, total), (len(diff_lines) - 1, len(diff_lines) - 1 + omitted))
        self.assertEqual(diff_lines[-1], notices[0])
        self.assertIn("klt signoff --manifest verification/signoff/manifest.json --format json", notices[0])
        self.assert_hunks_are_complete(diff_lines)

    def test_single_oversized_hunk_is_cut_at_the_bound(self):
        committed = {"items": [{"id": i, "status": "met"} for i in range(200)]}
        fresh = {"items": [{"id": i, "status": "unmet"} for i in range(200)]}
        lines = c.first_difference(fresh, committed).splitlines()
        self.assertEqual(len(lines) - 2, c.DIFF_MAX_LINES)
        self.assertTrue(lines[-1].startswith("[diff truncated:"), lines[-1])
        self.assertIn('-      "status": "met"', lines)
        self.assertIn('+      "status": "unmet"', lines)

    def test_non_object_reports_are_diffed_too(self):
        minus, plus = self.sides(c.first_difference("fresh", "committed"))
        self.assertEqual(minus, ['"committed"'])
        self.assertEqual(plus, ['"fresh"'])

    def test_main_reports_the_drift_under_fail_and_exits_1(self):
        fresh = self.report()
        fresh["build"]["git_commit"] = "bbbb"
        with tempfile.TemporaryDirectory() as tmp:
            manifest = Path(tmp) / "manifest.json"
            manifest.write_text(json.dumps({"evidence": {}}), encoding="utf-8")
            report = Path(tmp) / "tier-report.json"
            report.write_text(json.dumps(self.report()), encoding="utf-8")
            with contextlib.ExitStack() as stack:
                stack.enter_context(mock.patch.object(c, "MANIFEST", manifest))
                stack.enter_context(mock.patch.object(c, "TIER_REPORT", report))
                stack.enter_context(mock.patch.object(c, "render_fresh_report", return_value=(3, fresh, "")))
                stack.enter_context(mock.patch.object(sys, "argv", ["check_tier_report.py"]))
                out = stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
                self.assertEqual(c.main(), 1)
        text = out.getvalue()
        self.assertEqual(
            text.splitlines()[:2],
            [
                "pin anchor     : 0 pinned citation(s) checked",
                "fresh render   : klt signoff exit 3 (0 = tier T1, 3 = rendered with honest unmet items)",
            ],
        )
        prefix = "FAIL: committed tier-report.json is stale: "
        self.assertIn(prefix, text)
        diagnostic = text.split(prefix, 1)[1]
        summary, committed_header, fresh_header, *_ = diagnostic.splitlines()
        self.assertEqual(
            summary, "parsed reports differ; unified diff of both as indented, sorted JSON (- committed, + fresh):"
        )
        self.assertEqual(committed_header, "--- committed tier-report.json")
        self.assertEqual(fresh_header, "+++ fresh klt signoff render")
        self.assertNotIn("truncat", diagnostic)
        minus, plus = self.sides(diagnostic)
        self.assertEqual(minus, ['"git_commit": "aaaa",'])
        self.assertEqual(plus, ['"git_commit": "bbbb",'])


class CliSummary(unittest.TestCase):
    """``main`` reports the anchor pass's own citation count (issue #874).

    The count printed in the ``pin anchor`` summary comes from the one
    traversal that anchored the citations, so a manifest whose evidence the
    anchor pass rejects is reported with its existing diagnostic and exit 1
    before the grader runs, while a valid evidence object -- compound
    members and malformed members included -- is counted and graded as
    before.
    """

    def run_main(self, manifest: object) -> tuple[int, str, Path, mock.Mock]:
        """``main`` on a scratch manifest with a stubbed grader: (exit, stdout, manifest path, grader)."""
        grader = mock.Mock(return_value=(3, json.loads(c.TIER_REPORT.read_text(encoding="utf-8")), ""))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "manifest.json"
            path.write_text(json.dumps(manifest), encoding="utf-8")
            with contextlib.ExitStack() as stack:
                stack.enter_context(mock.patch.object(c, "MANIFEST", path))
                stack.enter_context(mock.patch.object(c, "render_fresh_report", grader))
                stack.enter_context(mock.patch.object(sys, "argv", ["check_tier_report.py"]))
                out = stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
                code = c.main()
        return code, out.getvalue(), path, grader

    def test_rejected_evidence_shape_fails_before_grading(self):
        for evidence in (None, [], "verification/signoff/design-sources.generic.json"):
            with self.subTest(evidence=evidence):
                code, text, path, grader = self.run_main({"evidence": evidence})
                self.assertEqual(code, 1)
                self.assertEqual(text, f"FAIL: manifest has no evidence object: {path}\n")
                grader.assert_not_called()

    def test_compound_item_with_invalid_members_keeps_the_count_and_the_indices(self):
        manifest = {"evidence": {"11": [7, {"file": "sig/gone.json"}]}}
        code, text, _, grader = self.run_main(manifest)
        self.assertEqual(code, 1)
        grader.assert_called_once()
        self.assertIn("pin anchor     : 2 pinned citation(s) checked\n", text)
        self.assertIn("FAIL: item 11[0]: entry is not file-backed (object with 'file')\n", text)
        self.assertTrue(any(line.startswith("FAIL: item 11[1]: ") for line in text.splitlines()), text)

    def test_committed_manifest_still_passes_with_its_citation_count(self):
        manifest = json.loads(c.MANIFEST.read_text(encoding="utf-8"))
        code, text, _, grader = self.run_main(manifest)
        self.assertEqual(code, 0, text)
        grader.assert_called_once()
        self.assertEqual(
            text,
            f"pin anchor     : {expanded_citations(manifest)} pinned citation(s) checked\n"
            "fresh render   : klt signoff exit 3 (0 = tier T1, 3 = rendered with honest unmet items)\n"
            "PASS: manifest citations anchored to the live tree; committed tier report reproduced exactly.\n",
        )


class CommittedTree(unittest.TestCase):
    """Committed-tree checks that do not repeat the live-tree traversal.

    The committed manifest's anchoring and citation count are asserted once,
    in ``CliSummary.test_committed_manifest_still_passes_with_its_citation_count``,
    which drives the same anchor pass via ``main`` (issue #892).
    """

    def test_inventory_paths_exist(self):
        for name in ("design-sources.inventory.md", "testbenches.inventory.md"):
            text = (c.SIGNOFF_DIR / name).read_text(encoding="utf-8")
            for path in set(__import__("re").findall(r"`((?:design|sim|layout|spec|verification)/[\w./-]+\.\w+)`", text)):
                self.assertTrue((c.REPO_ROOT / path).is_file(), f"{name} names a missing file: {path}")

    def test_item10_envelope_is_in_records_format(self):
        envelope = json.loads((c.SIGNOFF_DIR / "repo-hygiene.generic.json").read_text(encoding="utf-8"))
        self.assertEqual(
            envelope["kind"], "generic-records",
            "item 10's envelope was re-attested without --records and fell back to the classic shape: "
            "klt signoff --attest 10 over the pair is not refused, both kinds still grade met, and the "
            "checker anchors either -- re-attest with --records (signoff README, refresh procedure, issue #1446)",
        )
        self.assertEqual(envelope["attestation"]["record_format"], 2)
        self.assertFalse(
            [check for check in envelope["attestation"]["checks"] if check.get("check") == "present"],
            "the per-file pins belong in repo-hygiene.generic.records, one line per covered file",
        )


class KltAttestItem10Inventory(unittest.TestCase):
    """End-to-end item-10 cases against the real grader (issue #511).

    The comment-neutrality of the ``ci.yml`` pin lives in klt's
    ``sha256-canonical-yaml-v1`` digest, not in this repo's checker -- the
    grader owns the algorithm and the repo duplicates none of it. So these
    tests drive ``klt signoff --attest`` and ``klt signoff --manifest`` in a
    throwaway git repo and grade the fresh render's item-10 row: a
    comment-only edit and a step added to an unrelated job stay ``met`` with
    no chain edit, while a gate change inside ``jobs.signoff`` and an
    un-refreshed raw-byte entry go ``unmet``/``stale_evidence``. Skipped
    when ``klt`` is not on PATH (CI's signoff job installs the pinned
    build, so this runs there); the checker's own pass-1 anchoring of the
    producer's envelope shape is asserted without klt below.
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

    @classmethod
    def setUpClass(cls):
        cls.klt = shutil.which("klt")
        if cls.klt is None:
            raise unittest.SkipTest(
                "klt not on PATH (CI's signoff job installs the pinned grader)"
            )
        cls._tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls._tmp.cleanup)
        cls.root = Path(cls._tmp.name).resolve()
        (cls.root / ".github/workflows").mkdir(parents=True)
        (cls.root / "attest").mkdir()
        (cls.root / ".github/workflows/ci.yml").write_bytes(cls.SCRATCH_CI.encode())
        (cls.root / "README.md").write_bytes(cls.SCRATCH_README)
        inventory = cls.root / "attest/item10.json"
        inventory.write_text(json.dumps(cls.SCRATCH_INVENTORY, indent=2) + "\n")
        # The grader's grading basis is the git index (klayout-tools #5857):
        # an untracked candidate is dropped, so stage everything first.
        subprocess.run(["git", "init", "-q"], cwd=cls.root, check=True)
        cls._git("add", "-A")
        attest = [
            "signoff", "--attest", "10",
            "--inventory", "attest/item10.json",
            "-o", "attest/item10-envelope.json",
        ]
        if cls.RECORDS:
            attest += ["--records", cls.RECORDS]
        proc = cls.klt_run(*attest)
        if proc.returncode != 0:
            if "unrecognized arguments" in (proc.stderr or ""):
                missing = "--records (issue #1446)" if cls.RECORDS else "--attest (issue #511)"
                raise unittest.SkipTest(
                    f"installed klt predates {missing}: needs the pinned build"
                )
            raise AssertionError(f"attest failed in the scratch repo: {proc.stderr}")
        manifest = {
            "block": "scratch",
            "kind": "analog",
            "evidence": {
                "10": {
                    "file": "attest/item10-envelope.json",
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
    def item10(cls):
        row = cls.row10()
        return row.get("status"), row.get("reason")

    def setUp(self):
        (self.root / ".github/workflows/ci.yml").write_bytes(self.SCRATCH_CI.encode())
        (self.root / "README.md").write_bytes(self.SCRATCH_README)

    def test_baseline_envelope_is_met(self):
        self.assertEqual(self.item10(), ("met", None))

    def test_comment_only_ci_edit_stays_met_with_no_chain_edit(self):
        path = self.root / ".github/workflows/ci.yml"
        path.write_bytes(self.SCRATCH_CI.encode() + b"\n# a pure comment\n")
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

    def test_key_reorder_stays_met(self):
        text = self.SCRATCH_CI.replace(
            "  push:\n  pull_request:\n", "  pull_request:\n  push:\n"
        )
        self.assertNotEqual(text, self.SCRATCH_CI)
        (self.root / ".github/workflows/ci.yml").write_text(text)
        self.assertEqual(self.item10(), ("met", None))

    def test_step_added_to_an_unrelated_job_stays_met(self):
        text = self.SCRATCH_CI.replace(
            "      - name: Unit tests\n        run: echo unit-tests",
            "      - name: Unit tests\n        run: echo unit-tests\n"
            "      - name: One more suite\n        run: echo more",
        )
        self.assertNotEqual(text, self.SCRATCH_CI)
        (self.root / ".github/workflows/ci.yml").write_text(text)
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
    ENVELOPE = "attest/item10-envelope.json"
    INVENTORY = "attest/item10.json"

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.records_path = cls.root / cls.RECORDS
        cls.records_bytes = cls.records_path.read_bytes()

    def setUp(self):
        super().setUp()
        self.records_path.write_bytes(self.records_bytes)
        self._git("add", self.RECORDS)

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
        names = [m["path"]["path"] if isinstance(m["path"], dict) else m["path"] for m in members]
        return [(name, member.get("reason")) for name, member in zip(names, members) if member.get("status") == "unverifiable"]

    def verdict(self, manifest="manifest.json"):
        row = self.row10(manifest)
        return row.get("status"), row.get("reason")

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
        before = self.verdict("manifest-classic.json")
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
        self.assertEqual(self.verdict("manifest-classic.json"), before)
        self.assertEqual(self.verdict(), ("met", None))


if __name__ == "__main__":
    unittest.main()
