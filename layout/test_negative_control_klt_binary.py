#!/usr/bin/env python3
"""Pin that both ``klt draw`` negative controls run the *resolved* ``klt``,
and that the deck control's DRC leg is the DRC runner's own run function.

``layout/drc/deck_negative_control.py`` and
``layout/ground_rail_negative_control.py`` each draw a deliberately-bad
fixture with ``klt draw``.  Both used to build that argv around the literal
string ``"klt"`` while calling :func:`klt_env.require_klt` purely as a
presence guard and throwing its return value away (issue #451) -- so the
binary the guard approved and the binary that actually ran were the same
thing only by coincidence of ``PATH``.

That matters because these are *negative controls*: their entire claim is
"the same tool that produced the sibling verdict was used here".  The moment
``require_klt`` resolves anything other than what a bare ``PATH`` lookup gives
-- an explicit override, a future ``--klt`` flag like the ERC arms already
take (``layout/erc/run_erc.py``) -- a hardcoded argv silently runs a
*different* ``klt`` and the control's claim stops being true.

The pin is structural rather than textual: it asserts ``argv[0]`` is the path
:func:`klt_env.require_klt` returned, which a grep for the literal cannot do.
Both controls route through :func:`klt_report.run_klt`, so stubbing that one
shared helper both captures the argv and exercises each script's draw-failure
path (``KltRunError`` -> exit 1, via ``GenError`` for the ground-rail one).

The deck control then used to re-invoke ``layout/drc/run_drc.py`` as a child
process, scrape its human-readable summary for the report path and re-read
the JSON (issue #1012) -- so its DRC leg ran whatever ``klt`` the child's own
``PATH`` lookup resolved, never the binary the control had just drawn with,
and a reworded summary line raised ``StopIteration``. Both entry points now
call :func:`run_drc.run_drc` with the binary the caller resolved, and the
control grades the record that function returns. ``DeckControlDrcLegTest``
pins that behind a successful draw: both tool legs receive the same resolved
binary, the control grades a record whatever the runner printed, and a tool
or storage failure cannot exit 0. ``RunDrcCliTest`` pins the runner's CLI --
its summary lines and the storage arguments it passes -- on a stubbed tool
result.

Stdlib only: no ``klt`` is executed, no PDK is read, no GDS is written, and
both scripts' ``layout/build/`` scratch is redirected into a temp dir, so this
runs on the PDK-free CI runner and writes nothing into the tree.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "layout" / "common"))
sys.path.insert(0, str(REPO_ROOT / "layout" / "drc"))

import klt_env  # noqa: E402  (path set above)
import klt_report  # noqa: E402  (path set above)
import run_drc  # noqa: E402  (path set above)
import signoff_store  # noqa: E402  (path set above)

#: Deliberately neither a bare ``klt`` nor anything on ``PATH``: if a control
#: ever goes back to hardcoding the literal, the captured argv[0] is ``"klt"``
#: and the assertion below names exactly that regression.
PINNED_KLT = "/nonexistent/pinned-klt-0.0.0/bin/klt"

#: A fixed record id, so the expected summary and report paths are literals.
RID = "20260101-000000-abc1234"

#: What ``control_verdict`` prints when the deck control's fixture is flagged.
OK_LINE = (
    "ok: the gf180mcu deck flagged the known-bad fixture (metal1.space.1 x1) "
    "-- 'status: clean' on the block is a real verdict\n"
)


def _load(relpath: str):
    """Import a ``layout/`` entry point by path (they are scripts, not modules)."""
    path = REPO_ROOT / relpath
    spec = importlib.util.spec_from_file_location(path.stem, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[path.stem] = module
    spec.loader.exec_module(module)
    return module


def _flagged_payload(**overrides) -> dict:
    """What ``klt drc --format json`` reports for the deck control's fixture."""
    payload = {
        "status": "violations",
        "violation_count": 1,
        "rule_counts": {"metal1.space.1": 1},
    }
    payload.update(overrides)
    return payload


def _fake_stage(bench: str) -> Path:
    """Where ``signoff_store.stage_dir`` would stage ``RID`` for ``bench`` -- a
    path under the repo root (so the summary prints it relative), never made."""
    return run_drc.REPO_ROOT / signoff_store.STAGE_ROOT / bench / RID


def _maybe_raise(stub: object) -> None:
    if isinstance(stub, BaseException):
        raise stub


def _store_report_stub(calls: list, *, fail=None):
    """A ``signoff_store.store_report`` that records its keyword arguments and
    answers with the paths the real one would, without a broker; ``fail`` is an
    exception to raise instead."""

    def fake_store_report(report, **kwargs):
        calls.append(kwargs)
        _maybe_raise(fail)
        folder = kwargs["stage"] if kwargs["store_envelope"] else kwargs["reports_dir"]
        manifest = (kwargs["repo_root"] / "manifests/artifacts"
                    / f"{kwargs['bench']}-{kwargs['rid']}.manifest.json")
        return manifest, folder / f"{kwargs['rid']}.drc.json"

    return fake_store_report


def _run_klt_report_stub(calls: list, outcome):
    """A ``klt_report.run_klt_report`` that records ``(cwd, argv, ok_codes)``
    and answers with ``outcome``: a payload, or an exception to raise."""

    def fake_run_klt_report(cwd, argv, *, ok_codes=(0,)):
        calls.append((cwd, list(argv), ok_codes))
        _maybe_raise(outcome)
        return klt_report.KltReport(json="{}", text="", payload=outcome)

    return fake_run_klt_report


class ResolvedKltBinaryTest(unittest.TestCase):
    """Each control's ``klt draw`` argv must start with the resolved binary."""

    def _run_capturing_draw(self, module, build_attrs):
        """Call ``module.main()`` with ``klt draw`` stubbed; return (rc, argv)."""
        seen = []

        def fake_run_klt(cwd, argv, *, ok_codes=(0,)):
            seen.append(list(argv))
            raise klt_report.KltRunError("draw")

        with contextlib.ExitStack() as stack:
            tmp = stack.enter_context(tempfile.TemporaryDirectory())
            stack.enter_context(
                mock.patch.object(klt_env, "require_klt", return_value=PINNED_KLT)
            )
            stack.enter_context(mock.patch.object(klt_report, "run_klt", fake_run_klt))
            for attr, make_value in build_attrs.items():
                stack.enter_context(mock.patch.object(module, attr, make_value(tmp)))
            rc = module.main()

        self.assertEqual(len(seen), 1, "expected exactly one klt draw invocation")
        return rc, seen[0]

    def test_deck_negative_control_draws_with_the_resolved_binary(self):
        module = _load("layout/drc/deck_negative_control.py")
        rc, argv = self._run_capturing_draw(
            module,
            {
                "BUILD_DIR": lambda tmp: Path(tmp),
                "FIXTURE_GDS": lambda tmp: Path(tmp) / "drc-negative-control.gds",
            },
        )
        self.assertEqual(
            argv[0],
            PINNED_KLT,
            "deck_negative_control draws with a klt other than the one "
            "klt_env.require_klt resolved (issue #451)",
        )
        self.assertEqual(argv[1], "draw")
        self.assertEqual(rc, 1, "a failed draw must exit 1, not raise")

    def test_ground_rail_negative_control_draws_with_the_resolved_binary(self):
        module = _load("layout/ground_rail_negative_control.py")
        rc, argv = self._run_capturing_draw(
            module, {"BUILD_DIR": lambda tmp: os.path.join(tmp, "build")}
        )
        self.assertEqual(
            argv[0],
            PINNED_KLT,
            "ground_rail_negative_control draws with a klt other than the one "
            "klt_env.require_klt resolved (issue #451)",
        )
        self.assertEqual(argv[1], "draw")
        self.assertEqual(
            rc, 1, "a failed draw must reach main()'s GenError path and exit 1"
        )


class DeckControlDrcLegTest(unittest.TestCase):
    """``deck_negative_control.py`` after a successful draw: the DRC leg."""

    def _exercise(self, module, *, drc, store=None, preflight=None):
        """Run the control with the draw stubbed and the runner's seams stubbed.

        ``klt_report.run_klt_report`` (the tool leg) and
        ``signoff_store.store_report`` are the stubs, so the real
        ``run_drc.run_drc`` executes; ``drc`` is the payload it reports or an
        exception it raises, likewise ``store`` / ``preflight``. A child
        process is refused and recorded. Returns ``(rc, stdout, stderr, calls)``.
        """
        calls = {"draw": [], "drc": [], "store": [], "subprocess": []}

        def refuse_child_process(argv, **kwargs):
            calls["subprocess"].append(list(argv))
            return subprocess.CompletedProcess(
                argv, 1, stdout="", stderr="refused: the runner ran as a child process\n"
            )

        with contextlib.ExitStack() as stack:
            tmp = stack.enter_context(tempfile.TemporaryDirectory())
            stack.enter_context(mock.patch.object(klt_env, "require_klt", return_value=PINNED_KLT))
            stack.enter_context(mock.patch.object(
                klt_report, "run_klt", lambda cwd, argv, **kw: calls["draw"].append(list(argv))))
            stack.enter_context(mock.patch.object(
                klt_report, "run_klt_report", _run_klt_report_stub(calls["drc"], drc)))
            stack.enter_context(mock.patch.object(subprocess, "run", refuse_child_process))
            stack.enter_context(mock.patch.object(
                signoff_store, "preflight_or_exit", lambda root: _maybe_raise(preflight)))
            stack.enter_context(mock.patch.object(
                signoff_store, "new_record_id", lambda root, bench_, reports_dir: RID))
            stack.enter_context(mock.patch.object(
                signoff_store, "stage_dir", lambda root, bench_, rid: _fake_stage(bench_)))
            stack.enter_context(mock.patch.object(
                signoff_store, "store_report",
                _store_report_stub(calls["store"], fail=store)))
            stack.enter_context(mock.patch.object(module, "BUILD_DIR", Path(tmp)))
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                rc = module.main()
        return rc, out.getvalue(), err.getvalue(), calls

    def test_both_tool_legs_run_the_resolved_binary_and_the_report_is_stored(self):
        module = _load("layout/drc/deck_negative_control.py")
        rc, out, _err, calls = self._exercise(module, drc=_flagged_payload())

        self.assertEqual(
            calls["subprocess"], [],
            "the control re-invoked the DRC runner as a child process instead of "
            "calling run_drc.run_drc in-process (issue #1012)",
        )
        self.assertEqual(calls["draw"][0][0], PINNED_KLT, "the draw leg's binary")
        self.assertEqual(len(calls["drc"]), 1, "expected exactly one in-process klt drc run")
        _cwd, drc_argv, ok_codes = calls["drc"][0]
        self.assertEqual(
            drc_argv,
            [PINNED_KLT, "drc", "layout/build/drc-negative-control.gds", "--deck", "gf180mcu"],
            "the DRC leg did not run the klt klt_env.require_klt resolved for the "
            "control, on the fixture, with the block's deck (issue #1012)",
        )
        self.assertEqual(ok_codes, (0, 3))

        (stored,) = calls["store"]
        self.assertIs(stored["store_envelope"], True, "--store-envelope: both reports stored")
        self.assertEqual(stored["suffix"], "drc")
        self.assertEqual(stored["bench"], "layout-drc-deck-negative-control")
        self.assertEqual(stored["reports_dir"], run_drc.REPORTS_ROOT / "deck-negative-control")
        self.assertEqual(stored["rid"], RID)
        self.assertEqual(stored["repo_root"], run_drc.REPO_ROOT)
        self.assertEqual(stored["stage"], _fake_stage("layout-drc-deck-negative-control"))

        self.assertEqual(rc, 0)
        self.assertEqual(out.splitlines()[-1] + "\n", OK_LINE)

    def test_grades_the_returned_record_with_no_cli_output_to_parse(self):
        module = _load("layout/drc/deck_negative_control.py")
        record = run_drc.DrcRecord(
            RID, "deck-negative-control",
            run_drc.REPO_ROOT / "manifests/artifacts/fake.manifest.json",
            _fake_stage("layout-drc-deck-negative-control") / f"{RID}.drc.json",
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

                with contextlib.ExitStack() as stack:
                    tmp = stack.enter_context(tempfile.TemporaryDirectory())
                    stack.enter_context(mock.patch.object(
                        klt_env, "require_klt", return_value=PINNED_KLT))
                    stack.enter_context(mock.patch.object(
                        klt_report, "run_klt", lambda cwd, argv, **kw: None))
                    stack.enter_context(mock.patch.object(
                        signoff_store, "preflight_or_exit", lambda root: None))
                    stack.enter_context(mock.patch.object(run_drc, "run_drc", fake_run_drc))
                    stack.enter_context(mock.patch.object(module, "BUILD_DIR", Path(tmp)))
                    out = io.StringIO()
                    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                        rc = module.main()
                self.assertEqual(runs, [(
                    PINNED_KLT, module.FIXTURE_GDS,
                    {"fixture": module.FIXTURE_NAME, "store_envelope": True},
                )])
                self.assertEqual(rc, 0, "a record the runner returned must grade as-is")
                self.assertEqual(out.getvalue(), runner_output + OK_LINE)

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
                rc, out, err, _calls = self._exercise(module, drc=payload)
                self.assertEqual(rc, 1)
                self.assertTrue(err.startswith(failure), err)
                self.assertIn(
                    "The gf180mcu deck did not flag a fixture it must flag -- a "
                    "'status: clean' report produced with this deck is not evidence "
                    "until this is explained.\n", err)
                self.assertNotIn("ok:", out)

    def test_tool_failure_cannot_pass(self):
        module = _load("layout/drc/deck_negative_control.py")
        rc, out, _err, calls = self._exercise(module, drc=klt_report.KltRunError("drc"))
        self.assertEqual(rc, 1)
        self.assertEqual(calls["store"], [], "a failed klt drc run must store nothing")
        self.assertNotIn("ok:", out)

    def test_storage_failure_cannot_pass(self):
        module = _load("layout/drc/deck_negative_control.py")
        rc, out, _err, _calls = self._exercise(
            module, drc=_flagged_payload(), store=SystemExit(signoff_store.EXIT_NOT_STORED))
        self.assertEqual(
            rc, 1,
            "an unstored report must take the control's documented failure exit (1) "
            "-- never 0, and not the runner's EXIT_NOT_STORED",
        )
        self.assertNotIn("ok:", out)

    def test_preflight_failure_cannot_pass(self):
        module = _load("layout/drc/deck_negative_control.py")
        rc, out, _err, calls = self._exercise(
            module, drc=_flagged_payload(),
            preflight=SystemExit(signoff_store.EXIT_NOT_STORED))
        self.assertEqual(rc, 1)
        self.assertEqual(calls["drc"], [], "no klt drc run without a usable store")
        self.assertNotIn("ok:", out)


class RunDrcCliTest(unittest.TestCase):
    """``run_drc.py``'s CLI: summary lines and storage arguments, tool result stubbed."""

    def _cli(self, argv, *, payload, drc=None, store=None) -> SimpleNamespace:
        """Call ``run_drc.main()`` with ``argv`` after the script name.

        ``drc`` / ``store`` are exceptions the tool leg or the store raise, if
        any. Returns ``rc`` (``None`` if a ``SystemExit`` escaped, in ``exit``),
        the captured ``out`` / ``err`` and the recorded ``calls``.
        """
        calls = {"klt": [], "resolve": [], "preflight": [], "drc": [], "store": []}
        result = SimpleNamespace(rc=None, exit=None, out=None, err=None, calls=calls)

        def fake_require_klt(override=None):
            calls["klt"].append(override)
            return PINNED_KLT

        def fake_resolve_existing(path):
            calls["resolve"].append(path)
            return run_drc.REPO_ROOT / "layout" / path

        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.object(sys, "argv", ["run_drc.py", *argv]))
            stack.enter_context(mock.patch.object(klt_env, "require_klt", fake_require_klt))
            stack.enter_context(mock.patch.object(
                klt_env, "resolve_existing", fake_resolve_existing))
            stack.enter_context(mock.patch.object(
                signoff_store, "preflight_or_exit", lambda root: calls["preflight"].append(root)))
            stack.enter_context(mock.patch.object(
                signoff_store, "new_record_id", lambda root, bench, reports_dir: RID))
            stack.enter_context(mock.patch.object(
                signoff_store, "stage_dir", lambda root, bench, rid: _fake_stage(bench)))
            stack.enter_context(mock.patch.object(
                signoff_store, "store_report", _store_report_stub(calls["store"], fail=store)))
            stack.enter_context(mock.patch.object(
                klt_report, "run_klt_report",
                _run_klt_report_stub(calls["drc"], payload if drc is None else drc)))
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                try:
                    result.rc = run_drc.main()
                except SystemExit as exc:
                    result.exit = exc.code
            result.out, result.err = out.getvalue(), err.getvalue()
        return result

    def test_summary_and_storage_arguments(self):
        r = self._cli(["x.gds"], payload={"status": "violations", "violation_count": 1513})
        self.assertEqual(r.exit, None)
        self.assertEqual(r.calls["klt"], [None])
        self.assertEqual(r.calls["resolve"], [Path("x.gds")])
        self.assertEqual(r.calls["preflight"], [run_drc.REPO_ROOT])
        self.assertEqual(r.calls["drc"], [(
            run_drc.REPO_ROOT,
            [PINNED_KLT, "drc", "layout/x.gds", "--deck", "gf180mcu"], (0, 3),
        )])
        (stored,) = r.calls["store"]
        self.assertIs(stored["store_envelope"], False)
        self.assertEqual(stored["suffix"], "drc")
        self.assertEqual(stored["bench"], "layout-drc-x")
        self.assertEqual(stored["reports_dir"], run_drc.REPORTS_ROOT / "x")
        self.assertEqual(stored["rid"], RID)
        self.assertEqual(stored["repo_root"], run_drc.REPO_ROOT)
        self.assertEqual(stored["stage"], _fake_stage("layout-drc-x"))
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
        r = self._cli(
            ["x.gds", "--fixture", "deck-negative-control", "--deck", "other",
             "--store-envelope", "--klt", "/x/klt"],
            payload={"status": "violations", "violation_count": 1},
        )
        self.assertEqual(r.exit, None)
        self.assertEqual(r.calls["klt"], ["/x/klt"])
        self.assertEqual(r.calls["drc"], [(
            run_drc.REPO_ROOT, [PINNED_KLT, "drc", "layout/x.gds", "--deck", "other"], (0, 3),
        )])
        (stored,) = r.calls["store"]
        self.assertIs(stored["store_envelope"], True)
        self.assertEqual(stored["bench"], "layout-drc-deck-negative-control")
        self.assertEqual(stored["reports_dir"], run_drc.REPORTS_ROOT / "deck-negative-control")
        self.assertEqual(stored["stage"], _fake_stage("layout-drc-deck-negative-control"))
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
        r = self._cli(["x.gds"], payload={}, drc=klt_report.KltRunError("drc"))
        self.assertEqual(r.exit, None)
        self.assertEqual(r.rc, 1)
        self.assertEqual(r.calls["store"], [])
        self.assertEqual(r.out, "")

    def test_storage_failure_exits_not_stored_without_a_summary(self):
        r = self._cli(["x.gds"], payload={"status": "clean", "violation_count": 0},
                      store=SystemExit(signoff_store.EXIT_NOT_STORED))
        self.assertEqual(r.rc, None)
        self.assertEqual(r.exit, signoff_store.EXIT_NOT_STORED)
        self.assertEqual(r.out, "", "a summary names paths that were never stored")


if __name__ == "__main__":
    unittest.main()
