#!/usr/bin/env python3
"""``layout/drc/run_drc.py`` and its deck negative control, tool result stubbed.

The runner's opt-in ``--engine`` selection comes first. Its default is the
curated deck and nothing here may move it: the committed DRC verdict and the
deck negative control both rest on the exact ``klt drc <gds> --deck <deck>``
invocation. ``--engine klayout`` / ``--engine both`` add the PDK's own runset
beside it, and what these tests pin is what makes such a record usable as
evidence:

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

``RunDrcCliTest`` pins the runner's CLI: its summary lines, the storage
arguments it passes, and that a tool exit outside ``(0, 3)`` or a failed
store cannot exit 0 or print a summary. ``DeckControlDrcLegTest`` pins
``layout/drc/deck_negative_control.py`` after its draw. The control used to
re-invoke the runner as a child process and scrape its summary for the report
path (issue #1012); it now calls :func:`run_drc.run_drc` with the binary it
drew with and grades the record that function returns -- so both tool legs
run the resolved ``klt``, nothing is re-invoked, the verdict does not depend
on the runner's wording, and a tool or storage failure cannot exit 0.

Stdlib only: no ``klt``, no PDK, no broker -- ``klt`` and the store are
replaced by in-process recording stubs, and the control's ``layout/build/``
scratch is redirected into a temp dir, so this runs on the PDK-free CI
runner and writes nothing into the tree.

Usage::

    python3 layout/drc/test_run_drc.py
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "layout" / "common"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import klt_env  # noqa: E402  (path set above)
import run_drc  # noqa: E402  (path set above)
import signoff_store  # noqa: E402  (path set above)

PINNED_KLT = "/nonexistent/pinned-klt-0.0.0/bin/klt"
RID = "20260101-000000-abc1234"

#: What ``control_verdict`` prints when the deck control's fixture is flagged.
OK_LINE = (
    "ok: the gf180mcu deck flagged the known-bad fixture (metal1.space.1 x1) "
    "-- 'status: clean' on the block is a real verdict\n"
)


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


def _flagged_payload(**overrides) -> dict:
    """What ``klt drc --format json`` reports for the deck control's fixture."""
    payload = {
        "status": "violations",
        "violation_count": 1,
        "rule_counts": {"metal1.space.1": 1},
    }
    payload.update(overrides)
    return payload


def _load(relpath: str):
    """Import a ``layout/`` entry point by path (they are scripts, not modules)."""
    path = REPO_ROOT / relpath
    spec = importlib.util.spec_from_file_location(path.stem, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[path.stem] = module
    spec.loader.exec_module(module)
    return module


def _maybe_raise(exc: object) -> None:
    if isinstance(exc, BaseException):
        raise exc


def _cli(argv, *, payload, control=None, tool_rc=None, store_fail=None,
         preflight_fail=None, text_report="text report\n",
         fail_text_only=False) -> SimpleNamespace:
    """Call an entry point's ``main()`` with ``argv`` after the script name.

    The entry point is ``run_drc.main()``, or ``control.main()`` for a
    negative-control module loaded by :func:`_load` -- then ``control.BUILD_DIR``
    is redirected into a temp dir, so the draw's ``mkdir`` writes nothing into
    the tree. ``klt`` and the store are replaced by recording stubs:
    :func:`klt_report.run_klt` and :func:`klt_report.run_klt_report` execute
    for real over a ``subprocess.run`` stub that answers ``klt draw`` and the
    ``klt drc`` format legs from ``payload``, and refuses and records
    anything else (``calls["refused"]``).

    ``tool_rc`` is an exit code every ``drc`` leg returns instead of the one
    its status implies; ``store_fail`` / ``preflight_fail`` are exceptions the
    store or the preflight raise. Returns ``rc`` (``None`` if a ``SystemExit``
    escaped, then in ``exit``), the captured ``out`` / ``err`` and the
    recorded ``calls``.
    """
    calls = {"klt": [], "resolve": [], "preflight": [], "draw": [], "drc": [],
             "store": [], "reports": [], "refused": []}
    result = SimpleNamespace(rc=None, exit=None, out=None, err=None, calls=calls)
    status_codes = {"clean": 0, "violations": 3, "coverage_unknown": 4, "not_checked": 4}

    def fake_klt(argv, *, cwd, capture_output, text, check):
        subcommand = argv[1] if len(argv) > 1 else None
        if subcommand == "draw":
            calls["draw"].append(list(argv))
            return subprocess.CompletedProcess(argv, 0, stdout="{}\n")
        if subcommand != "drc":
            calls["refused"].append(list(argv))
            return subprocess.CompletedProcess(
                argv, 1, stdout="",
                stderr=f"refused: {argv!r} is neither a klt draw nor a klt drc\n",
            )
        calls["drc"].append((cwd, list(argv)))
        report_format = argv[argv.index("--format") + 1]
        returncode = status_codes[payload["status"]] if tool_rc is None else tool_rc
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

    def fake_require_klt(override=None):
        calls["klt"].append(override)
        return PINNED_KLT

    def fake_resolve_existing(path):
        calls["resolve"].append(path)
        return run_drc.REPO_ROOT / "layout" / path

    def fake_preflight(root):
        calls["preflight"].append(root)
        _maybe_raise(preflight_fail)

    def fake_store_report(report, **kwargs):
        calls["store"].append(kwargs)
        calls["reports"].append(report)
        _maybe_raise(store_fail)
        folder = kwargs["stage"] if kwargs["store_envelope"] else kwargs["reports_dir"]
        manifest = (kwargs["repo_root"] / "manifests/artifacts"
                    / f"{kwargs['bench']}-{kwargs['rid']}.manifest.json")
        return manifest, folder / f"{kwargs['rid']}.{kwargs['suffix']}.json"

    with contextlib.ExitStack() as stack:
        entry = run_drc.main
        if control is not None:
            tmp = stack.enter_context(tempfile.TemporaryDirectory())
            stack.enter_context(mock.patch.object(control, "BUILD_DIR", Path(tmp)))
            entry = control.main
        stack.enter_context(mock.patch.object(sys, "argv", ["run_drc.py", *argv]))
        stack.enter_context(mock.patch.object(klt_env, "require_klt", fake_require_klt))
        stack.enter_context(mock.patch.object(
            klt_env, "resolve_existing", fake_resolve_existing))
        stack.enter_context(mock.patch.object(
            signoff_store, "preflight_or_exit", fake_preflight))
        stack.enter_context(mock.patch.object(
            signoff_store, "new_record_id", lambda root, bench, reports_dir: RID))
        stack.enter_context(mock.patch.object(
            signoff_store, "stage_dir",
            lambda root, bench, rid: run_drc.REPO_ROOT / signoff_store.STAGE_ROOT / bench / RID))
        stack.enter_context(mock.patch.object(signoff_store, "store_report", fake_store_report))
        stack.enter_context(mock.patch.object(subprocess, "run", fake_klt))
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                result.rc = entry()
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


class RunDrcCliTest(unittest.TestCase):
    """``run_drc.py``'s CLI: summary lines and storage arguments, tool result stubbed."""

    def test_summary_and_storage_arguments(self):
        r = _cli(["x.gds"], payload={"status": "violations", "violation_count": 1513})
        self.assertEqual(r.exit, None)
        self.assertEqual(r.calls["klt"], [None])
        self.assertEqual(r.calls["resolve"], [Path("x.gds")])
        self.assertEqual(r.calls["preflight"], [run_drc.REPO_ROOT])
        (stored,) = r.calls["store"]
        self.assertIs(stored["store_envelope"], False)
        self.assertEqual(stored["suffix"], "drc")
        self.assertEqual(stored["bench"], "layout-drc-x")
        self.assertEqual(stored["reports_dir"], run_drc.REPORTS_ROOT / "x")
        self.assertEqual(stored["rid"], RID)
        self.assertEqual(stored["repo_root"], run_drc.REPO_ROOT)
        self.assertEqual(
            stored["stage"],
            run_drc.REPO_ROOT / signoff_store.STAGE_ROOT / "layout-drc-x" / RID)
        self.assertEqual(r.rc, 0)
        self.assertEqual(r.out, (
            f"record id      : {RID}\n"
            "fixture        : x\n"
            "status         : violations\n"
            "violation_count: 1513\n"
            f"report (json)  : layout/drc/reports/x/{RID}.drc.json\n"
            f"manifest       : manifests/artifacts/layout-drc-x-{RID}.manifest.json\n"
        ))

    def test_flags_reach_the_tool_leg_and_the_store(self):
        r = _cli(
            ["x.gds", "--fixture", "deck-negative-control", "--deck", "other",
             "--store-envelope", "--klt", "/x/klt"],
            payload={"status": "violations", "violation_count": 1},
        )
        self.assertEqual(r.exit, None)
        self.assertEqual(r.calls["klt"], ["/x/klt"])
        argv = [PINNED_KLT, "drc", "layout/x.gds", "--deck", "other"]
        self.assertEqual(r.calls["drc"], [
            (run_drc.REPO_ROOT, [*argv, "--format", report_format])
            for report_format in ("json", "text")
        ])
        (stored,) = r.calls["store"]
        self.assertIs(stored["store_envelope"], True)
        self.assertEqual(stored["bench"], "layout-drc-deck-negative-control")
        self.assertEqual(stored["reports_dir"], run_drc.REPORTS_ROOT / "deck-negative-control")
        self.assertEqual(
            stored["stage"],
            run_drc.REPO_ROOT / signoff_store.STAGE_ROOT / "layout-drc-deck-negative-control" / RID)
        self.assertEqual(r.rc, 0)
        self.assertEqual(r.out, (
            f"record id      : {RID}\n"
            "fixture        : deck-negative-control\n"
            "status         : violations\n"
            "violation_count: 1\n"
            "report (json)  : "
            f"{signoff_store.STAGE_ROOT.as_posix()}/layout-drc-deck-negative-control/"
            f"{RID}/{RID}.drc.json\n"
            "manifest       : manifests/artifacts/"
            f"layout-drc-deck-negative-control-{RID}.manifest.json\n"
        ))

    def test_tool_failure_exits_1_without_storing_or_summarizing(self):
        for tool_rc in (1, 4):
            with self.subTest(tool_rc=tool_rc):
                r = _cli(["x.gds"], payload={"status": "violations", "violation_count": 1513},
                         tool_rc=tool_rc)
                self.assertEqual(r.exit, None)
                self.assertEqual(r.rc, 1)
                self.assertEqual(r.calls["store"], [])
                self.assertNotIn(f"record id      : {RID}", r.out,
                                 "a summary was printed for a run that was not stored")
                self.assertIn(f"(exit {tool_rc})", r.err)

    def test_storage_failure_exits_not_stored_without_a_summary(self):
        r = _cli(["x.gds"], payload={"status": "clean", "violation_count": 0},
                 store_fail=SystemExit(signoff_store.EXIT_NOT_STORED))
        self.assertEqual(r.rc, None)
        self.assertEqual(r.exit, signoff_store.EXIT_NOT_STORED)
        self.assertEqual(r.out, "", "a summary names paths that were never stored")


class DeckControlDrcLegTest(unittest.TestCase):
    """``deck_negative_control.py`` after a successful draw: the DRC leg."""

    def test_both_tool_legs_run_the_resolved_binary_and_the_report_is_stored(self):
        module = _load("layout/drc/deck_negative_control.py")
        r = _cli([], payload=_flagged_payload(), control=module)

        self.assertEqual(
            r.calls["refused"], [],
            "the control re-invoked the DRC runner as a child process instead of "
            "calling run_drc.run_drc in-process (issue #1012)",
        )
        self.assertEqual(r.calls["draw"][0][0], PINNED_KLT, "the draw leg's binary")
        argv = [PINNED_KLT, "drc", "layout/build/drc-negative-control.gds", "--deck", "gf180mcu"]
        self.assertEqual(
            r.calls["drc"],
            [(run_drc.REPO_ROOT, [*argv, "--format", report_format])
             for report_format in ("json", "text")],
            "the DRC leg did not run the klt klt_env.require_klt resolved for the "
            "control, on the fixture, with the block's deck (issue #1012)",
        )

        (stored,) = r.calls["store"]
        self.assertIs(stored["store_envelope"], True, "--store-envelope: both reports stored")
        self.assertEqual(stored["suffix"], "drc")
        self.assertEqual(stored["bench"], "layout-drc-deck-negative-control")
        self.assertEqual(stored["reports_dir"], run_drc.REPORTS_ROOT / "deck-negative-control")
        self.assertEqual(stored["rid"], RID)
        self.assertEqual(stored["repo_root"], run_drc.REPO_ROOT)
        self.assertEqual(
            stored["stage"],
            run_drc.REPO_ROOT / signoff_store.STAGE_ROOT / "layout-drc-deck-negative-control" / RID)

        self.assertEqual(r.rc, 0)
        self.assertEqual(r.out.splitlines()[-1] + "\n", OK_LINE)

    def test_grades_the_returned_record_with_no_cli_output_to_parse(self):
        module = _load("layout/drc/deck_negative_control.py")
        stage = (run_drc.REPO_ROOT / signoff_store.STAGE_ROOT
                 / "layout-drc-deck-negative-control")
        record = run_drc.DrcRecord(
            RID, "deck-negative-control",
            run_drc.REPO_ROOT / "manifests/artifacts/fake.manifest.json",
            stage / f"{RID}.drc.json",
            _flagged_payload(),
        )
        # The second and third are the issue's reproduction: the same report,
        # reached through a summary line worded either way. Only the first is
        # "no CLI output"; all three must grade off the returned record.
        for runner_output in ("", "JSON report  : /elsewhere/x.drc.json\n",
                              "report (json)  : /elsewhere/x.drc.json\n"):
            with self.subTest(runner_output=runner_output):
                runs = []

                def fake_run_drc(klt, gds_path, **kwargs):
                    runs.append((klt, gds_path, kwargs))
                    print(runner_output, end="")
                    return record

                with mock.patch.object(run_drc, "run_drc", fake_run_drc):
                    r = _cli([], payload=_flagged_payload(), control=module)
                self.assertEqual(runs, [(
                    PINNED_KLT, module.FIXTURE_GDS,
                    {"fixture": module.FIXTURE_NAME, "store_envelope": True},
                )])
                self.assertEqual(r.rc, 0, "a record the runner returned must grade as-is")
                self.assertEqual(r.out, runner_output + OK_LINE)

    def test_unflagged_report_fails_the_exact_rule_check(self):
        module = _load("layout/drc/deck_negative_control.py")
        for payload, failure in (
            (_flagged_payload(status="clean", rule_counts={}, violation_count=0),
             "FAIL: expected status 'violations', got 'clean'\n"
             "FAIL: expected exactly one metal1.space.1 violation, got {}"),
            (_flagged_payload(rule_counts={"metal1.space.1": 2, "metal2.space.1": 1},
                              violation_count=3),
             "FAIL: expected exactly one metal1.space.1 violation, got "
             "{'metal1.space.1': 2, 'metal2.space.1': 1}"),
            (_flagged_payload(rule_counts={"metal2.space.1": 1}),
             "FAIL: expected exactly one metal1.space.1 violation, got {'metal2.space.1': 1}"),
        ):
            with self.subTest(payload=payload):
                r = _cli([], payload=payload, control=module)
                self.assertEqual(r.rc, 1)
                self.assertTrue(r.err.startswith(failure), r.err)
                self.assertIn(
                    "The gf180mcu deck did not flag a fixture it must flag -- a "
                    "'status: clean' report produced with this deck is not evidence "
                    "until this is explained.\n", r.err)
                self.assertNotIn("ok:", r.out)

    def test_tool_failure_cannot_pass(self):
        module = _load("layout/drc/deck_negative_control.py")
        r = _cli([], payload=_flagged_payload(), control=module, tool_rc=1)
        self.assertEqual(r.rc, 1)
        self.assertEqual(r.calls["store"], [], "a failed klt drc run must store nothing")
        self.assertNotIn("ok:", r.out)

    def test_storage_failure_cannot_pass(self):
        module = _load("layout/drc/deck_negative_control.py")
        r = _cli([], payload=_flagged_payload(), control=module,
                 store_fail=SystemExit(signoff_store.EXIT_NOT_STORED))
        self.assertEqual(
            r.rc, 1,
            "an unstored report must take the control's documented failure exit (1) "
            "-- never 0, and not the runner's EXIT_NOT_STORED",
        )
        self.assertNotIn("ok:", r.out)

    def test_preflight_failure_cannot_pass(self):
        module = _load("layout/drc/deck_negative_control.py")
        r = _cli([], payload=_flagged_payload(), control=module,
                 preflight_fail=SystemExit(signoff_store.EXIT_NOT_STORED))
        self.assertEqual(r.rc, 1)
        self.assertEqual(r.calls["drc"], [], "no klt drc run without a usable store")
        self.assertNotIn("ok:", r.out)


if __name__ == "__main__":
    unittest.main()
