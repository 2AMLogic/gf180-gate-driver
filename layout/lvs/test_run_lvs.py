#!/usr/bin/env python3
"""Issue #1022: the LVS runner and its negative control share one comparison.

``layout/lvs/run_lvs.py`` and ``layout/lvs/lvs_negative_control.py`` each
used to write the ``klt lvs`` request, compute its repo-relative argument,
run ``klt lvs`` accepting exits 0 and 3, and store the report -- two copies
of one comparison, so a change to the command, the request serialization or
the accepted exits had to land in both, while the control's whole claim is
that it runs "the identical comparison" the runner does (``layout/README.md``,
"Is ``match`` a real verdict?"). Both entry points now call
:func:`run_lvs.run_lvs_comparison` and grade what it returns. Pinned here
behind both ``main()`` functions:

* the runner records a match: exit 0, its summary, the JSON envelope
  committed under ``reports/<block>/`` and everything else stored;
* the control exits 0 only for a ``mismatch`` that carries a
  ``device.unmatched`` finding and one fewer reference device, with its
  whole report stored and nothing committed;
* both run the same ``klt lvs`` command on their own reference -- which the
  staged request resolves to -- and both accept exit 3 and reject the rest;
* a rejected tool exit, a failed store or a failed preflight cannot make
  either path report success.

Stdlib only, and no ``klt``: a Python stub on disk plays the binary, so the
real ``subprocess.run`` path, the ``klt_report`` exit checks and the real
``signoff_store`` staging and envelope placement all execute. Only ``klt
artifact put`` is emulated, by the same ``fake_klt`` the sim writer's tests
and ``layout/common/test_signoff_store.py`` use. Each entry point's
``REPO_ROOT`` and path constants are redirected into a temp dir, so nothing
is written into the tree and this runs on the PDK-free CI runner.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "layout" / "common"))
sys.path.insert(0, str(REPO_ROOT / "layout" / "lvs"))
sys.path.insert(0, str(REPO_ROOT / "sim"))

import klt_env  # noqa: E402  (path set above)
import klt_report  # noqa: E402  (path set above)
import run_lvs  # noqa: E402  (path set above)
import signoff_store  # noqa: E402  (path set above)
from test_evidence_store import fake_klt  # noqa: E402  (path set above)

#: A fixed record id, so the staged names and the summary lines are literals.
RID = "20260101-000000-abc1234"
DROPPED_DEVICE = "Mx2_XMN6_0"
RUNNER_BENCH = "layout-lvs-gate_driver_core"
CONTROL_BENCH = "layout-lvs-negative-control"
DROPPED_CARD = f"{DROPPED_DEVICE} n4 n5 n6 GND"

#: Five reference device cards; the control drops the ``Mx2`` one.
REFERENCE_TEXT = "\n".join((
    "* gate_driver_core reference (fixture)",
    "Mx1_XMN6_0 n1 n2 n3 GND",
    DROPPED_CARD,
    "Mp1_XMP6_0 n1 n2 n3 VDD",
    "Cx1 n1 n3 1e-15",
    "Rx1 n3 n4 1k",
    ".end",
)) + "\n"
PERTURBED_TEXT = "".join(
    line + "\n" for line in REFERENCE_TEXT.splitlines() if line != DROPPED_CARD
)

EXTRACT = {"device_count": 5, "device_counts": {"nm50": 2, "pm50": 1, "capmim": 1, "res": 1}}

RUNNER_SUMMARY = (
    f"record id        : {RID}\n"
    "block            : gate_driver_core\n"
    "extracted devices: 5 {'nm50': 2, 'pm50': 1, 'capmim': 1, 'res': 1}\n"
    "lvs status       : match\n"
    "mismatch_count   : 0\n"
    "devices matched  : 5 / 5\n"
    "nets matched     : 3 / 3\n"
    "manifest         : manifests/artifacts/"
    f"{RUNNER_BENCH}-{RID}.manifest.json\n"
    "report (json)    : layout/lvs/reports/gate_driver_core/"
    f"{RID}.lvs.json\n"
)

CONTROL_SUMMARY = (
    f"record id      : {RID}\n"
    f"dropped device : {DROPPED_DEVICE} (1 of 5 reference cards)\n"
    "status         : mismatch\n"
    "mismatch_count : 1\n"
    "manifest       : manifests/artifacts/"
    f"{CONTROL_BENCH}-{RID}.manifest.json\n"
)

#: What ``control_verdict`` prints when the control's checks all pass.
OK_LINE = (
    "ok: dropping one of 5 reference devices flips the verdict to 'mismatch' "
    "with a device.unmatched finding -- 'status: match' on the block is a real "
    "verdict\n"
)

INVALIDATES_LINE = (
    "The comparator did not notice a missing device -- a "
    "'status: match' report produced this way is not evidence until "
    "this is explained.\n"
)

#: Stands in for ``klt``: logs every invocation, then answers ``extract`` and
#: the two ``lvs`` format legs from ``behavior.json`` beside it.
KLT_STUB = f"""\
#!{sys.executable}
import json, os, sys

argv = sys.argv[1:]
here = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(here, "calls.log"), "a") as log:
    log.write(json.dumps([sys.argv, os.getcwd()]) + "\\n")
behavior = json.load(open(os.path.join(here, "behavior.json")))
if argv[0] == "extract" and "--format" in argv:
    with open(argv[argv.index("-o") + 1], "w") as out:
        out.write("extracted netlist\\n")
    print(json.dumps(behavior["extract"]))
    sys.exit(0)
if argv[0] == "lvs" and argv[-2] == "--format":
    leg = argv[-1]
    print(json.dumps(behavior["lvs"]) if leg == "json" else "LVS text twin")
    sys.stderr.write(behavior[leg + "_err"])
    sys.exit(behavior[leg + "_rc"])
sys.exit(97)
"""

#: Stands in for ``make_reference.py`` (which needs the PDK): ``-o <file>``
#: gets the fixture reference.
MAKE_REFERENCE_STUB = """\
import shutil, sys
shutil.copyfile({source!r}, sys.argv[sys.argv.index("-o") + 1])
"""

#: The real writer behind ``signoff_store.es.put_files``, captured once so the
#: fake ``put`` can run it with ``klt artifact put`` emulated.
REAL_PUT_FILES = signoff_store.es.put_files


def _load(relpath: str):
    """Import a ``layout/`` entry point by path (it is a script, not a module)."""
    path = REPO_ROOT / relpath
    spec = importlib.util.spec_from_file_location(path.stem, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _match() -> dict:
    """What ``klt lvs --format json`` reports for the block's own reference."""
    return {
        "status": "match",
        "mismatch_count": 0,
        "category_counts": {},
        "counts": {
            "devices": {"matched": 5, "reference": 5},
            "nets": {"matched": 3, "reference": 3},
        },
    }


def _mismatch(**overrides) -> dict:
    """What it reports for the control's one-device-short reference."""
    payload = {
        "status": "mismatch",
        "mismatch_count": 1,
        "category_counts": {"device.unmatched": 1},
        "counts": {
            "devices": {"matched": 4, "reference": 4},
            "nets": {"matched": 3, "reference": 3},
        },
    }
    payload.update(overrides)
    return payload


class EntryPoints(unittest.TestCase):
    """Both entry points on a temp repo tree: a stub ``klt`` and a fake put."""

    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name).resolve()
        lvs = self.root / "layout" / "lvs"
        lvs.mkdir(parents=True)
        self.gds = self.root / "layout" / "gate_driver_core.gds"
        self.gds.write_bytes(b"")
        self.reference = lvs / "gate_driver_core.ref.spice"
        make_reference = lvs / "make_reference.py"
        make_reference.write_text(
            MAKE_REFERENCE_STUB.format(source=str(lvs / "ref-src.spice")))
        (lvs / "ref-src.spice").write_text(REFERENCE_TEXT)
        self.perturbed = (
            self.root / "layout" / "build" / "gate_driver_core.ref.one-device-short.spice")
        self.klt = self.root / "bin" / "klt"
        self.klt.parent.mkdir()
        self.klt.write_text(KLT_STUB)
        self.klt.chmod(0o755)
        self.calls_log = self.klt.parent / "calls.log"
        self.control = _load("layout/lvs/lvs_negative_control.py")

    def stage(self, bench: str) -> Path:
        return self.root / signoff_store.STAGE_ROOT / bench / RID

    def reports_dir(self, block: str) -> Path:
        return self.root / "layout" / "lvs" / "reports" / block

    def manifest(self, bench: str) -> Path:
        return self.root / "manifests" / "artifacts" / f"{bench}-{RID}.manifest.json"

    def stored_names(self, bench: str) -> list[str]:
        manifest = json.loads(self.manifest(bench).read_text())
        return [entry["name"] for entry in manifest["entries"]]

    def request_target(self, bench: str, request: dict, side: str, key: str) -> Path:
        """Where a staged request's ``side.key`` path resolves to."""
        return (self.stage(bench) / request[side][key]).resolve()

    def runner_paths(self) -> dict:
        """``run_lvs``'s module constants, redirected into the temp tree."""
        return {
            "REPO_ROOT": self.root,
            "REPORTS_ROOT": self.root / "layout" / "lvs" / "reports",
            "REFERENCE": self.reference,
            "MAKE_REFERENCE": self.root / "layout" / "lvs" / "make_reference.py",
        }

    def control_paths(self) -> dict:
        """The control's module constants, redirected into the temp tree."""
        return {
            "REPO_ROOT": self.root,
            "BUILD_DIR": self.root / "layout" / "build",
            "REFERENCE": self.reference,
            "PERTURBED": self.perturbed,
            "REPORTS_DIR": self.reports_dir("negative-control"),
            "GDS": self.gds,
        }

    def redirect(self, stack: contextlib.ExitStack, module, paths: dict) -> None:
        for name, value in paths.items():
            stack.enter_context(mock.patch.object(module, name, value))

    def _exercise(self, entry, argv, *, lvs, json_rc=0, text_rc=0,
                  store_fail=None, preflight_fail=False) -> SimpleNamespace:
        """Call ``entry.main()`` with ``argv`` after the script name.

        ``lvs`` is the payload the stub's ``--format json`` leg prints and
        ``json_rc`` / ``text_rc`` the legs' exit codes. ``store_fail`` makes
        every ``klt artifact put`` fail; ``preflight_fail`` makes the store
        preflight refuse. Returns ``rc`` (``None`` when a ``SystemExit``
        escaped, whose code is in ``exit``), the captured ``out`` / ``err``,
        the stub's logged ``calls``, the fake store's ``store`` and, read
        back from the stage once the run is over, ``stage``, ``stage_files``
        and the parsed ``request``.
        """
        self.klt.parent.joinpath("behavior.json").write_text(json.dumps({
            "extract": EXTRACT, "lvs": lvs, "json_rc": json_rc, "text_rc": text_rc,
            "json_err": "" if json_rc in (0, 3) else "klt: comparison crashed\n",
            "text_err": "" if text_rc in (0, 3) else "klt: comparison crashed\n",
        }))
        for leftover in (self.root / "manifests", self.root / "layout" / "build",
                         self.root / "layout" / "lvs" / "reports"):
            shutil.rmtree(leftover, ignore_errors=True)
        self.calls_log.unlink(missing_ok=True)
        result = SimpleNamespace(rc=None, exit=None, calls=[], store={})

        def fake_put(files, repo_root):
            return REAL_PUT_FILES(
                files, repo_root, run=fake_klt(result.store, fail=store_fail))

        def fake_preflight(repo_root):
            if preflight_fail:
                raise SystemExit(signoff_store.EXIT_NOT_STORED)

        control = entry is self.control
        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.object(sys, "argv", ["entry", *argv]))
            stack.enter_context(mock.patch.object(
                klt_env, "require_klt", lambda override=None: override or str(self.klt)))
            stack.enter_context(mock.patch.object(
                signoff_store, "preflight_or_exit", fake_preflight))
            stack.enter_context(mock.patch.object(
                signoff_store, "new_record_id", lambda root, bench, reports_dir: RID))
            stack.enter_context(mock.patch.object(signoff_store.es, "put_files", fake_put))
            self.redirect(stack, run_lvs, self.runner_paths())
            if control:
                self.redirect(stack, self.control, self.control_paths())
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                try:
                    result.rc = entry.main()
                except SystemExit as exc:
                    result.exit = exc.code
        result.out, result.err = out.getvalue(), err.getvalue()
        if self.calls_log.exists():
            result.calls = [json.loads(line) for line in self.calls_log.read_text().splitlines()]
        result.stage = self.stage(CONTROL_BENCH if control else RUNNER_BENCH)
        result.stage_files = (
            sorted(p.name for p in result.stage.iterdir()) if result.stage.exists() else [])
        request_path = result.stage / f"{RID}.lvs-request.json"
        result.request = (
            json.loads(request_path.read_text()) if request_path.exists() else None)
        return result

    def run_runner(self, lvs, argv=None, **kwargs) -> SimpleNamespace:
        return self._exercise(run_lvs, argv or [str(self.gds)], lvs=lvs, **kwargs)

    def run_control(self, lvs, reference=REFERENCE_TEXT, **kwargs) -> SimpleNamespace:
        self.reference.write_text(reference)
        return self._exercise(
            self.control, [], lvs=lvs,
            **{"json_rc": 3, "text_rc": 3, **kwargs})


class RunnerCliTest(EntryPoints):
    """``run_lvs.py``'s CLI: what a stored comparison looks like."""

    def test_match_is_recorded_with_the_envelope_committed_last(self):
        r = self.run_runner(_match())
        self.assertEqual((r.exit, r.rc), (None, 0))
        self.assertEqual(r.out, RUNNER_SUMMARY)

        envelope = self.reports_dir("gate_driver_core") / f"{RID}.lvs.json"
        self.assertEqual(envelope.read_text(), json.dumps(_match()) + "\n")
        self.assertEqual(r.stage_files, [
            f"{RID}.extract.json", f"{RID}.extracted.spice",
            f"{RID}.lvs-request.json", f"{RID}.lvs.txt",
        ])
        self.assertEqual((r.stage / f"{RID}.lvs.txt").read_text(), "LVS text twin\n")
        self.assertEqual(self.stored_names(RUNNER_BENCH), [
            f"layout/lvs/reports/gate_driver_core/{RID}.extract.json",
            f"layout/lvs/reports/gate_driver_core/{RID}.extracted.spice",
            f"layout/lvs/reports/gate_driver_core/{RID}.lvs-request.json",
            f"layout/lvs/reports/gate_driver_core/{RID}.lvs.txt",
        ])
        self.assertEqual(len(r.store), 4)

    def test_flags_reach_the_extraction_the_comparison_and_the_store(self):
        other = self.root / "layout" / "lvs" / "other.ref.spice"
        r = self.run_runner(
            _match(), argv=[str(self.gds), "--block", "cpu", "--deck", "other",
                            "--top", "u_core", "--reference", str(other)])
        self.assertEqual((r.exit, r.rc), (None, 0))
        self.assertEqual(r.calls[0], [
            [str(self.klt), "extract", "layout/gate_driver_core.gds",
             "--deck", "other", "--top", "u_core", "--format", "json",
             "-o", str(self.stage("layout-lvs-cpu") / f"{RID}.extracted.spice")],
            str(self.root),
        ])
        request_path = self.stage("layout-lvs-cpu") / f"{RID}.lvs-request.json"
        request = {
            "layout": {"file": "../../../../gate_driver_core.gds", "deck": "other",
                       "top": "u_core"},
            "reference": {"netlist": "../../../../lvs/other.ref.spice", "top": "u_core"},
        }
        self.assertEqual(request_path.read_text(), json.dumps(request, indent=2) + "\n")
        self.assertEqual((self.reports_dir("cpu") / f"{RID}.lvs.json").read_text(),
                         json.dumps(_match()) + "\n")
        self.assertEqual(self.stored_names("layout-lvs-cpu"), [
            f"layout/lvs/reports/cpu/{RID}.extract.json",
            f"layout/lvs/reports/cpu/{RID}.extracted.spice",
            f"layout/lvs/reports/cpu/{RID}.lvs-request.json",
            f"layout/lvs/reports/cpu/{RID}.lvs.txt",
        ])

    def test_mismatch_exit_is_a_recorded_run_not_a_failure(self):
        r = self.run_runner(_mismatch(), json_rc=3, text_rc=3)
        self.assertEqual((r.exit, r.rc), (None, 0))
        self.assertIn("lvs status       : mismatch\n", r.out)
        self.assertEqual(
            (self.reports_dir("gate_driver_core") / f"{RID}.lvs.json").read_text(),
            json.dumps(_mismatch()) + "\n")


class ControlComparisonTest(EntryPoints):
    """``lvs_negative_control.py`` after its perturbation: the comparison."""

    def test_expected_mismatch_passes_with_the_whole_report_stored(self):
        r = self.run_control(_mismatch())
        self.assertEqual((r.exit, r.rc), (None, 0))
        self.assertEqual(r.out, CONTROL_SUMMARY + OK_LINE)

        self.assertEqual(self.perturbed.read_text(), PERTURBED_TEXT)
        self.assertEqual(r.stage_files, [
            f"{RID}.lvs-request.json", f"{RID}.lvs.json", f"{RID}.lvs.txt",
        ])
        self.assertEqual((r.stage / f"{RID}.lvs.json").read_text(),
                         json.dumps(_mismatch()) + "\n")
        self.assertEqual(self.stored_names(CONTROL_BENCH), [
            f"layout/lvs/reports/negative-control/{RID}.lvs-request.json",
            f"layout/lvs/reports/negative-control/{RID}.lvs.json",
            f"layout/lvs/reports/negative-control/{RID}.lvs.txt",
        ])
        self.assertFalse(self.reports_dir("negative-control").exists())

    def test_grades_the_record_the_shared_function_returns(self):
        """The control owns no comparison of its own.

        With ``run_lvs.run_lvs_comparison`` swapped for a stand-in, it must
        be the only way the control reaches ``klt lvs``: called once with the
        resolved binary, the run and the perturbed reference, and whatever it
        returns is what gets summarized and graded.
        """
        self.reference.write_text(REFERENCE_TEXT)
        calls = []
        stage = self.stage(CONTROL_BENCH)
        stage.mkdir(parents=True)
        record = SimpleNamespace(
            manifest=self.manifest(CONTROL_BENCH),
            json_path=stage / f"{RID}.lvs.json",
            payload=_mismatch(),
        )

        def fake_comparison(klt, **kwargs):
            calls.append((klt, kwargs))
            return record

        def no_own_run(cwd, argv, *, ok_codes=(0,)):
            raise AssertionError(f"the control ran its own comparison: {argv}")

        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.object(
                klt_env, "require_klt", return_value=str(self.klt)))
            stack.enter_context(mock.patch.object(
                signoff_store, "preflight_or_exit", lambda root: None))
            stack.enter_context(mock.patch.object(
                signoff_store, "new_record_id", lambda root, bench, reports_dir: RID))
            stack.enter_context(mock.patch.object(
                signoff_store, "stage_dir", lambda root, bench, rid: stage))
            self.redirect(stack, self.control, self.control_paths())
            stack.enter_context(mock.patch.object(
                run_lvs, "run_lvs_comparison", fake_comparison, create=True))
            stack.enter_context(mock.patch.object(klt_report, "run_klt_report", no_own_run))
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                rc = self.control.main()
        self.assertEqual(calls, [(str(self.klt), {
            "stage": stage,
            "record_id": RID,
            "gds_path": self.gds,
            "reference": self.perturbed,
            "deck": self.control.DECK,
            "top": self.control.TOP,
            "bench": CONTROL_BENCH,
            "reports_dir": self.reports_dir("negative-control"),
            "store_envelope": True,
        })])
        self.assertEqual(rc, 0)
        self.assertEqual(out.getvalue(), CONTROL_SUMMARY + OK_LINE)

    def test_passes_only_for_the_expected_finding_and_reduced_count(self):
        full_count = {"devices": {"matched": 5, "reference": 5},
                      "nets": {"matched": 3, "reference": 3}}
        for payload, failures in (
            (_mismatch(status="match", mismatch_count=0, category_counts={}),
             "FAIL: expected status 'mismatch', got 'match'\n"
             "FAIL: expected at least one 'device.unmatched' finding, got {}\n"),
            (_mismatch(category_counts={"net.unmatched": 1}),
             "FAIL: expected at least one 'device.unmatched' finding, got "
             "{'net.unmatched': 1}\n"),
            (_mismatch(counts=full_count),
             "FAIL: expected 4 reference devices after the drop, got 5\n"),
        ):
            with self.subTest(payload=payload):
                r = self.run_control(payload)
                self.assertEqual(r.rc, 1)
                self.assertEqual(r.err, failures + INVALIDATES_LINE)
                self.assertTrue(r.out.startswith(f"record id      : {RID}\n"), r.out)
                self.assertNotIn("ok:", r.out)

    def test_no_perturbation_to_run_fails_before_the_comparison(self):
        r = self.run_control(
            _mismatch(), reference=REFERENCE_TEXT.replace(DROPPED_CARD + "\n", ""))
        self.assertEqual((r.exit, r.rc), (None, 1))
        self.assertEqual(r.calls, [])
        self.assertIn("found 0 -- update DROPPED_DEVICE", r.err)


class SharedComparisonTest(EntryPoints):
    """What holds for both entry points, because they share the one function."""

    def test_both_run_the_same_command_on_their_own_reference(self):
        runner = self.run_runner(_match())
        control = self.run_control(_mismatch())
        for r, bench in ((runner, RUNNER_BENCH), (control, CONTROL_BENCH)):
            request_arg = f"layout/build/evidence/{bench}/{RID}/{RID}.lvs-request.json"
            self.assertEqual(r.calls[-2:], [
                [[str(self.klt), "lvs", request_arg, "--format", "json"], str(self.root)],
                [[str(self.klt), "lvs", request_arg, "--format", "text"], str(self.root)],
            ])
        self.assertEqual(self.request_target(RUNNER_BENCH, runner.request, "layout", "file"),
                         self.gds)
        self.assertEqual(
            self.request_target(RUNNER_BENCH, runner.request, "reference", "netlist"),
            self.reference)
        self.assertEqual(
            self.request_target(CONTROL_BENCH, control.request, "layout", "file"), self.gds)
        self.assertEqual(
            self.request_target(CONTROL_BENCH, control.request, "reference", "netlist"),
            self.perturbed)

    def test_rejected_tool_exit_fails_both_without_storing(self):
        for name, run in (("runner", lambda **kw: self.run_runner(_match(), **kw)),
                          ("control", lambda **kw: self.run_control(_mismatch(), **kw))):
            for leg in ("json", "text"):
                for code in (1, 2):
                    with self.subTest(entry=name, leg=leg, code=code):
                        r = run(**{f"{leg}_rc": code})
                        self.assertEqual((r.exit, r.rc), (None, 1))
                        self.assertNotIn("record id", r.out)
                        self.assertNotIn("ok:", r.out)
                        self.assertIn(
                            f"error: klt lvs --format {leg} failed (exit {code})", r.err)
                        self.assertEqual(r.store, {})
                        for bench in (RUNNER_BENCH, CONTROL_BENCH):
                            self.assertFalse(self.manifest(bench).exists())
                            self.assertFalse(self.reports_dir("gate_driver_core").exists())
                            self.assertFalse(self.reports_dir("negative-control").exists())

    def test_store_failure_fails_both_closed_before_any_summary(self):
        for name, run in (("runner", lambda **kw: self.run_runner(_match(), **kw)),
                          ("control", lambda **kw: self.run_control(_mismatch(), **kw))):
            with self.subTest(entry=name):
                r = run(store_fail="broker_unreachable")
                self.assertEqual((r.rc, r.exit), (None, signoff_store.EXIT_NOT_STORED))
                self.assertEqual(r.out, "")
                self.assertIn("SIGNOFF OUTPUT NOT STORED -- nothing committed (fail closed)",
                              r.err)
                for bench in (RUNNER_BENCH, CONTROL_BENCH):
                    self.assertFalse(self.manifest(bench).exists())
                self.assertFalse(self.reports_dir("gate_driver_core").exists())
                self.assertFalse(self.reports_dir("negative-control").exists())
                self.assertIn(f"{RID}.lvs.txt", r.stage_files, "staged bytes are kept")

    def test_preflight_failure_runs_nothing_on_both(self):
        for name, run in (("runner", lambda **kw: self.run_runner(_match(), **kw)),
                          ("control", lambda **kw: self.run_control(_mismatch(), **kw))):
            with self.subTest(entry=name):
                r = run(preflight_fail=True)
                self.assertEqual((r.rc, r.exit), (None, signoff_store.EXIT_NOT_STORED))
                self.assertEqual(r.calls, [])
                self.assertEqual(r.out, "")


if __name__ == "__main__":
    unittest.main()
