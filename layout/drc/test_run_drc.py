#!/usr/bin/env python3
"""``layout/drc/run_drc.py``'s opt-in engine selection, tool result stubbed.

The runner's default is the curated deck and nothing here may move it: the
committed DRC verdict, the deck negative control and
``layout/test_negative_control_klt_binary.py`` all rest on the exact
``klt drc <gds> --deck <deck>`` invocation. ``--engine klayout`` / ``--engine
both`` add the PDK's own runset beside it, and what these tests pin is what
makes such a record usable as evidence:

* the PDK variant and every runset option are spelled out on the command line
  that reaches ``klt`` (never inherited from the environment, never dropped);
* the record is named apart from a curated verdict (``<id>.drc-both.json``,
  not ``<id>.drc.json``), so nothing that reads "the DRC verdict" by name
  picks up a cross-check envelope;
* an option the curated engine would silently ignore is refused rather than
  recorded as if it had taken effect;
* a cross-check whose native half did not run is not stored at all;
* both artifacts of a native run -- ``klayout`` and ``both`` alike -- come
  from the same ``klt drc`` invocation.

Stdlib only: no ``klt``, no PDK, no broker -- ``klt`` and the store are
replaced by recording stubs, as in the sibling CLI tests.

Usage::

    python3 layout/drc/test_run_drc.py
"""

from __future__ import annotations

import contextlib
import io
import json
import subprocess
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "layout" / "common"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import klt_env  # noqa: E402  (path set above)
import klt_report  # noqa: E402  (path set above)
import run_drc  # noqa: E402  (path set above)
import signoff_store  # noqa: E402  (path set above)

PINNED_KLT = "/nonexistent/pinned-klt-0.0.0/bin/klt"
RID = "20260101-000000-abc1234"


def _crosscheck_payload(**overrides) -> dict:
    """The parts of a ``klt drc --engine both`` envelope the runner reads."""
    payload = {
        "mode": "crosscheck",
        "status": "violations",
        "comparison": {"state": "not_comparable"},
        "reports": {
            "curated": {"status": "clean", "violation_count": 0, "rule_counts": {}},
            "native": {
                "status": "violations",
                "violation_count": 5,
                "rule_counts": {"DV.1": 1, "DF.18": 3, "DBU": 1},
            },
        },
    }
    payload.update(overrides)
    return payload


def _cli(argv, *, payload, text_report="text report\n", fail_text_only=False) -> SimpleNamespace:
    """Call ``run_drc.main()`` with ``argv`` after the script name.

    Returns ``rc`` (``None`` if a ``SystemExit`` escaped, then in ``exit``),
    the captured ``out`` / ``err``, and the recorded ``drc`` / ``store`` calls.
    """
    calls = {"drc": [], "store": [], "reports": []}
    result = SimpleNamespace(rc=None, exit=None, out=None, err=None, calls=calls)

    def fake_klt(argv, *, cwd, capture_output, text, check):
        calls["drc"].append((cwd, list(argv)))
        report_format = argv[argv.index("--format") + 1]
        returncode = {
            "clean": 0,
            "violations": 3,
            "coverage_unknown": 4,
            "not_checked": 4,
        }[payload["status"]]
        envelope = json.dumps(payload)
        if report_format == "json":
            return subprocess.CompletedProcess(argv, returncode, stdout=envelope)
        if "-o" in argv:
            Path(argv[argv.index("-o") + 1]).write_text(envelope, encoding="utf-8")
        elif fail_text_only:
            return subprocess.CompletedProcess(
                argv, 4, stdout="status: not_checked\ncomparison: engine_failed\nnative: not run\n",
            )
        return subprocess.CompletedProcess(argv, returncode, stdout=text_report)

    def fake_store_report(report, **kwargs):
        calls["store"].append(kwargs)
        calls["reports"].append(report)
        folder = kwargs["stage"] if kwargs["store_envelope"] else kwargs["reports_dir"]
        manifest = (kwargs["repo_root"] / "manifests/artifacts"
                    / f"{kwargs['bench']}-{kwargs['rid']}.manifest.json")
        return manifest, folder / f"{kwargs['rid']}.{kwargs['suffix']}.json"

    with contextlib.ExitStack() as stack:
        stack.enter_context(mock.patch.object(sys, "argv", ["run_drc.py", *argv]))
        stack.enter_context(mock.patch.object(
            klt_env, "require_klt", lambda override=None: PINNED_KLT))
        stack.enter_context(mock.patch.object(
            klt_env, "resolve_existing", lambda path: run_drc.REPO_ROOT / "layout" / path))
        stack.enter_context(mock.patch.object(
            signoff_store, "preflight_or_exit", lambda root: None))
        stack.enter_context(mock.patch.object(
            signoff_store, "new_record_id", lambda root, bench, reports_dir: RID))
        stack.enter_context(mock.patch.object(
            signoff_store, "stage_dir",
            lambda root, bench, rid: run_drc.REPO_ROOT / signoff_store.STAGE_ROOT / bench / RID))
        stack.enter_context(mock.patch.object(signoff_store, "store_report", fake_store_report))
        stack.enter_context(mock.patch.object(klt_report.subprocess, "run", fake_klt))
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                result.rc = run_drc.main()
            except SystemExit as exc:
                result.exit = exc.code
        result.out, result.err = out.getvalue(), err.getvalue()
    return result


class DefaultEngineTest(unittest.TestCase):
    """Without ``--engine`` the run is the curated one it has always been."""

    def test_default_invocation_and_record_name_are_unchanged(self):
        r = _cli(["x.gds"], payload={"status": "clean", "violation_count": 0})
        self.assertEqual(r.rc, 0)
        argv = [PINNED_KLT, "drc", "layout/x.gds", "--deck", "gf180mcu"]
        self.assertEqual(r.calls["drc"], [
            (run_drc.REPO_ROOT, [*argv, "--format", report_format])
            for report_format in ("json", "text")
        ])
        (stored,) = r.calls["store"]
        self.assertEqual(stored["suffix"], "drc")
        self.assertEqual(r.out, (
            f"record id      : {RID}\n"
            "fixture        : x\n"
            "status         : clean\n"
            "violation_count: 0\n"
            f"report (json)  : layout/drc/reports/x/{RID}.drc.json\n"
            f"manifest       : manifests/artifacts/layout-drc-x-{RID}.manifest.json\n"
        ))

    def test_explicit_curated_engine_is_the_default_run(self):
        r = _cli(["x.gds", "--engine", "curated"],
                 payload={"status": "clean", "violation_count": 0})
        self.assertEqual(r.rc, 0)
        argv = [PINNED_KLT, "drc", "layout/x.gds", "--deck", "gf180mcu"]
        self.assertEqual(r.calls["drc"], [
            (run_drc.REPO_ROOT, [*argv, "--format", report_format])
            for report_format in ("json", "text")
        ])
        self.assertEqual(r.calls["store"][0]["suffix"], "drc")


class NativeEngineTest(unittest.TestCase):
    """``--engine both`` / ``--engine klayout``: what reaches ``klt`` and the store."""

    def test_both_names_the_pdk_and_every_runset_option(self):
        r = _cli(
            ["x.gds", "--engine", "both", "--pdk", "gf180mcuD",
             "--deck-var", "threads=2", "--deck-var", "run_mode=deep"],
            payload=_crosscheck_payload(),
        )
        self.assertEqual(r.exit, None)
        self.assertEqual(r.rc, 0)
        ((cwd, argv),) = r.calls["drc"]
        self.assertEqual(cwd, run_drc.REPO_ROOT)
        self.assertEqual(
            argv[:-1],
            [PINNED_KLT, "drc", "layout/x.gds", "--deck", "gf180mcu",
             "--engine", "both", "--pdk", "gf180mcuD",
             "--deck-var", "threads=2", "--deck-var", "run_mode=deep",
             "--portable-paths", "--format", "text", "-o"],
        )
        self.assertEqual(Path(argv[-1]).suffix, ".json")

    def test_both_is_recorded_apart_from_a_curated_verdict(self):
        r = _cli(["x.gds", "--engine", "both", "--pdk", "gf180mcuD"],
                 payload=_crosscheck_payload())
        (stored,) = r.calls["store"]
        self.assertEqual(stored["suffix"], "drc-both")
        self.assertEqual(stored["bench"], "layout-drc-x")
        self.assertEqual(stored["reports_dir"], run_drc.REPORTS_ROOT / "x")
        self.assertIs(stored["store_envelope"], False)

    def test_both_summary_reports_each_engine(self):
        r = _cli(["x.gds", "--engine", "both", "--pdk", "gf180mcuD"],
                 payload=_crosscheck_payload())
        self.assertEqual(r.out, (
            f"record id      : {RID}\n"
            "fixture        : x\n"
            "engine         : both\n"
            "status         : violations\n"
            "curated        : clean, 0 violations in 0 rule ids\n"
            "native         : violations, 5 violations in 3 rule ids\n"
            "comparison     : not_comparable\n"
            f"report (json)  : layout/drc/reports/x/{RID}.drc-both.json\n"
            f"manifest       : manifests/artifacts/layout-drc-x-{RID}.manifest.json\n"
        ))

    def test_klayout_engine_drops_the_curated_deck_and_takes_repeat(self):
        r = _cli(
            ["x.gds", "--engine", "klayout", "--pdk", "gf180mcuD",
             "--deck-var", "threads=2", "--repeat", "3"],
            payload={"status": "violations", "violation_count": 5,
                     "rule_counts": {"DV.1": 1, "DF.18": 3, "DBU": 1}},
        )
        self.assertEqual(r.rc, 0)
        argv = [PINNED_KLT, "drc", "layout/x.gds",
                "--engine", "klayout", "--pdk", "gf180mcuD",
                "--deck-var", "threads=2", "--repeat", "3", "--portable-paths"]
        ((cwd, call),) = r.calls["drc"]
        self.assertEqual(cwd, run_drc.REPO_ROOT)
        self.assertEqual(call[:-1], [*argv, "--format", "text", "-o"])
        self.assertEqual(Path(call[-1]).suffix, ".json")
        self.assertEqual(r.calls["store"][0]["suffix"], "drc-klayout")
        self.assertEqual(r.out, (
            f"record id      : {RID}\n"
            "fixture        : x\n"
            "engine         : klayout\n"
            "status         : violations\n"
            "native         : violations, 5 violations in 3 rule ids\n"
            f"report (json)  : layout/drc/reports/x/{RID}.drc-klayout.json\n"
            f"manifest       : manifests/artifacts/layout-drc-x-{RID}.manifest.json\n"
        ))

    def test_klayout_cannot_store_failed_text_from_a_second_invocation(self):
        payload = {"status": "violations", "violation_count": 5,
                   "rule_counts": {"DV.1": 1, "DF.18": 3, "DBU": 1}}
        r = _cli(
            ["x.gds", "--engine", "klayout", "--pdk", "gf180mcuD"],
            payload=payload,
            fail_text_only=True,
        )
        self.assertEqual(r.rc, 0)
        (report,) = r.calls["reports"]
        self.assertEqual(report.text, "text report\n")
        self.assertEqual(json.loads(report.json), payload)
        self.assertEqual(len(r.calls["drc"]), 1)

    def test_klayout_exit_four_captures_and_stores_both_formats_once(self):
        for status, coverage in (
            ("coverage_unknown", {"known": False, "nothing_checked": False}),
            ("not_checked", {"known": True, "nothing_checked": True}),
        ):
            with self.subTest(status=status):
                payload = {
                    "status": status,
                    "violation_count": 0,
                    "rule_counts": {},
                    "coverage": coverage,
                }
                text_report = f"status: {status}\nviolations: 0\n"
                r = _cli(
                    ["x.gds", "--engine", "klayout", "--pdk", "gf180mcuD"],
                    payload=payload,
                    text_report=text_report,
                )
                self.assertEqual(r.rc, 0)
                ((cwd, argv),) = r.calls["drc"]
                self.assertEqual(cwd, run_drc.REPO_ROOT)
                self.assertEqual(
                    argv[:-1],
                    [PINNED_KLT, "drc", "layout/x.gds", "--engine", "klayout",
                     "--pdk", "gf180mcuD", "--portable-paths", "--format", "text", "-o"],
                )
                self.assertEqual(Path(argv[-1]).suffix, ".json")
                (report,) = r.calls["reports"]
                self.assertEqual(json.loads(report.json), payload)
                self.assertEqual(report.text, text_report)
                (stored,) = r.calls["store"]
                self.assertEqual(stored["suffix"], "drc-klayout")
                self.assertEqual(r.out, (
                    f"record id      : {RID}\n"
                    "fixture        : x\n"
                    "engine         : klayout\n"
                    f"status         : {status}\n"
                    f"native         : {status}, 0 violations in 0 rule ids\n"
                    f"report (json)  : layout/drc/reports/x/{RID}.drc-klayout.json\n"
                    f"manifest       : manifests/artifacts/layout-drc-x-{RID}.manifest.json\n"
                ))

    def test_crosscheck_cannot_store_failed_text_from_a_second_invocation(self):
        payload = _crosscheck_payload()
        r = _cli(
            ["x.gds", "--engine", "both", "--pdk", "gf180mcuD"],
            payload=payload,
            fail_text_only=True,
        )
        self.assertEqual(r.rc, 0)
        (report,) = r.calls["reports"]
        self.assertEqual(report.text, "text report\n")
        self.assertEqual(json.loads(report.json), payload)
        self.assertEqual(len(r.calls["drc"]), 1)

    def test_crosscheck_without_a_native_report_is_not_stored(self):
        for state in ("native_unavailable", "engine_failed"):
            with self.subTest(state=state):
                payload = _crosscheck_payload(
                    status="not_checked", comparison={"state": state})
                payload["reports"]["native"] = None
                r = _cli(["x.gds", "--engine", "both", "--pdk", "gf180mcuD"], payload=payload)
                self.assertEqual(r.rc, 1)
                self.assertEqual(r.calls["store"], [], "a half-run cross-check was stored")
                self.assertIn("native", r.err)
                self.assertIn(state, r.err)
                self.assertEqual(r.out, "")


class RefusedCombinationsTest(unittest.TestCase):
    """Options that would not take effect are usage errors, before ``klt`` runs."""

    def _refused(self, argv, needle):
        r = _cli(argv, payload={"status": "clean", "violation_count": 0})
        self.assertEqual(r.exit, 2, f"{argv} was accepted")
        self.assertEqual(r.calls["drc"], [], f"{argv} reached klt")
        self.assertEqual(r.calls["store"], [])
        self.assertIn(needle, r.err)

    def test_native_engine_requires_an_explicit_pdk(self):
        for engine in ("klayout", "both"):
            with self.subTest(engine=engine):
                self._refused(["x.gds", "--engine", engine], "--pdk")

    def test_curated_engine_refuses_native_only_options(self):
        for extra in (["--pdk", "gf180mcuD"], ["--deck-var", "threads=2"], ["--repeat", "3"]):
            with self.subTest(extra=extra):
                self._refused(["x.gds", *extra], extra[0])

    def test_repeat_needs_the_klayout_engine(self):
        self._refused(
            ["x.gds", "--engine", "both", "--pdk", "gf180mcuD", "--repeat", "3"], "--repeat")

    def test_deck_var_must_be_name_value(self):
        self._refused(
            ["x.gds", "--engine", "both", "--pdk", "gf180mcuD", "--deck-var", "threads"],
            "NAME=VALUE")


if __name__ == "__main__":
    unittest.main()
