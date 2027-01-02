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
drew with and grades the report that function returns -- so both tool legs
run the resolved ``klt``, nothing is re-invoked, the verdict does not depend
on the runner's wording, and a tool or storage failure cannot exit 0.

Stdlib only: no ``klt``, no PDK, no broker. Both entry points run in the temp
tree of ``layout/common/entry_point_sandbox.py``, shared with the ERC, LVS and
PEX suites: a Python stub on disk plays ``klt`` and only ``klt artifact put``
is emulated, so the real staging and envelope placement execute. This runs on
the PDK-free CI runner and writes nothing into the tree.

Usage::

    python3 layout/drc/test_run_drc.py
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "layout" / "common"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import entry_point_sandbox as sandbox  # noqa: E402  (path set above)
import run_drc  # noqa: E402  (path set above)
import signoff_store  # noqa: E402  (path set above)
from entry_point_sandbox import RID  # noqa: E402  (path set above)

CONTROL_FIXTURE = "deck-negative-control"
TEXT_REPORT = "text report\n"

#: ``klt drc``'s exit code for each report status.
STATUS_CODES = {"clean": 0, "violations": 3, "coverage_unknown": 4, "not_checked": 4}

#: Stands in for ``klt``: logs every invocation, then answers ``draw`` and the
#: ``drc`` forms the runner uses from ``behavior.json`` beside it -- the
#: curated ``--format json`` / ``--format text`` pair, and the native single
#: call whose envelope goes to ``-o``. A native text call without ``-o`` gets
#: the failed render a second runset run could produce. The stream must
#: resolve from the stub's own cwd, or it exits 98.
KLT_STUB = sandbox.STUB_PREAMBLE + """\
if argv[0] == "draw":
    open(argv[argv.index("-o") + 1], "w").close()
    print("{}")
    sys.exit(0)
if argv[0] == "drc" and "--format" in argv:
    if not os.path.isfile(argv[1]):
        sys.stderr.write("stub: %s not found from cwd\\n" % argv[1])
        sys.exit(98)
    envelope = json.dumps(behavior["payload"]) + "\\n"
    if argv[argv.index("--format") + 1] == "json":
        sys.stdout.write(envelope)
        sys.exit(behavior["rc"])
    if "-o" in argv:
        with open(argv[argv.index("-o") + 1], "w") as out:
            out.write(envelope)
    elif "--engine" in argv:
        print("status: not_checked\\ncomparison: engine_failed\\nnative: not run")
        sys.exit(4)
    sys.stdout.write(behavior["text"])
    sys.exit(behavior["rc"])
sys.exit(97)
"""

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


class EntryPoints(sandbox.EntryPointSandbox):
    """Both entry points on a temp repo tree: a stub ``klt`` and a fake put.

    The tests run from the tree's ``layout/`` and name the stream ``x.gds``,
    so a run reaches the tool only if the runner resolved that path.
    """

    STUB = KLT_STUB
    REPORTS_REL = "layout/drc/reports"

    def setUp(self):
        super().setUp()
        layout = self.root / "layout"
        (layout / "x.gds").write_bytes(b"")
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(layout)
        self.fixture_gds = layout / "build" / "drc-negative-control.gds"
        self.control = sandbox.load("layout/drc/deck_negative_control.py")

    def _exercise(self, entry, argv, *, payload, tool_rc=None, text_report=TEXT_REPORT,
                  **kwargs) -> SimpleNamespace:
        """Call ``entry.main()`` with ``argv`` after the script name.

        ``payload`` is the report every ``drc`` call answers with, and
        ``tool_rc`` an exit code it returns instead of the one the status
        implies. The other keywords are the sandbox's ``exercise``'s.
        """
        redirects = [(run_drc, {
            "REPO_ROOT": self.root, "REPORTS_ROOT": self.root / self.REPORTS_REL})]
        if entry is self.control:
            redirects.append((self.control, {
                "REPO_ROOT": self.root, "BUILD_DIR": self.fixture_gds.parent,
                "FIXTURE_GDS": self.fixture_gds}))
        rc = STATUS_CODES[payload["status"]] if tool_rc is None else tool_rc
        return self.exercise(entry, argv, redirects=redirects, behavior={
            "payload": payload, "text": text_report, "rc": rc}, **kwargs)

    def run_runner(self, argv, **kwargs) -> SimpleNamespace:
        return self._exercise(run_drc, argv, **kwargs)

    def run_control(self, payload=None, **kwargs) -> SimpleNamespace:
        return self._exercise(self.control, [], payload=payload or _flagged_payload(), **kwargs)

    def curated_calls(self, gds_rel, *, deck="gf180mcu", klt=None) -> list:
        """The curated run's two format legs, as the stub logs them."""
        return [
            [[str(klt or self.klt), "drc", gds_rel, "--deck", deck, "--format", leg],
             str(self.root)]
            for leg in ("json", "text")
        ]

    def assert_native_call(self, r, *argv) -> None:
        """One ``klt drc`` from the repo root wrote both formats of the run."""
        ((call, cwd),) = r.calls
        self.assertEqual(cwd, str(self.root))
        self.assertEqual(call[:-1], [
            str(self.klt), "drc", "layout/x.gds", *argv,
            "--portable-paths", "--format", "text", "-o"])
        self.assertEqual(Path(call[-1]).suffix, ".json")

    def committed(self) -> list[Path]:
        """Every file under the committed-report root."""
        return sorted(
            p for p in (self.root / self.REPORTS_REL).rglob("*") if p.is_file())

    def assert_recorded(self, payload, *, fixture="x", suffix="drc", text=TEXT_REPORT,
                        store_envelope=False) -> None:
        """The text twin is staged and stored; the JSON envelope is committed,
        or with ``store_envelope`` staged and stored beside it."""
        bench = f"layout-drc-{fixture}"
        envelope, twin = f"{RID}.{suffix}.json", f"{RID}.{suffix}.txt"
        stored = [envelope, twin] if store_envelope else [twin]
        self.assertEqual(self.staged_names(bench), stored)
        self.assertEqual(
            self.stored_names(bench),
            [f"{self.REPORTS_REL}/{fixture}/{name}" for name in stored])
        self.assertEqual((self.stage(bench) / twin).read_text(), text)
        folder = self.stage(bench) if store_envelope else self.reports_dir(fixture)
        self.assertEqual((folder / envelope).read_text(), json.dumps(payload) + "\n")
        self.assertEqual(self.committed(), [] if store_envelope else [folder / envelope])

    def assert_nothing_recorded(self, *, fixture="x", staged=()) -> None:
        """No manifest and no committed report; only ``staged`` is in scratch."""
        bench = f"layout-drc-{fixture}"
        self.assertFalse(self.manifest(bench).exists())
        self.assertEqual(self.committed(), [], "a report was committed without the store")
        self.assertEqual(self.staged_names(bench), list(staged))


class DefaultEngineTest(EntryPoints):
    """Without ``--engine`` the run is the curated one it has always been."""

    def test_default_invocation_and_record_name_are_unchanged(self):
        payload = {"status": "clean", "violation_count": 0}
        r = self.run_runner(["x.gds"], payload=payload)
        self.assertEqual((r.exit, r.rc), (None, 0))
        self.assertEqual(r.calls, self.curated_calls("layout/x.gds"))
        self.assert_recorded(payload)
        self.assertEqual(r.out, (
            f"record id      : {RID}\n"
            "fixture        : x\n"
            "status         : clean\n"
            "violation_count: 0\n"
            f"report (json)  : layout/drc/reports/x/{RID}.drc.json\n"
            f"manifest       : manifests/artifacts/layout-drc-x-{RID}.manifest.json\n"
        ))

    def test_explicit_curated_engine_is_the_default_run(self):
        payload = {"status": "clean", "violation_count": 0}
        r = self.run_runner(["x.gds", "--engine", "curated"], payload=payload)
        self.assertEqual((r.exit, r.rc), (None, 0))
        self.assertEqual(r.calls, self.curated_calls("layout/x.gds"))
        self.assert_recorded(payload)


class NativeEngineTest(EntryPoints):
    """``--engine both`` / ``--engine klayout``: what reaches ``klt`` and the store."""

    def test_both_names_the_pdk_and_every_runset_option(self):
        r = self.run_runner(
            ["x.gds", "--engine", "both", "--pdk", "gf180mcuD",
             "--deck-var", "threads=2", "--deck-var", "run_mode=deep"],
            payload=_crosscheck_payload(),
        )
        self.assertEqual((r.exit, r.rc), (None, 0))
        self.assert_native_call(
            r, "--deck", "gf180mcu", "--engine", "both", "--pdk", "gf180mcuD",
            "--deck-var", "threads=2", "--deck-var", "run_mode=deep")

    def test_both_is_recorded_apart_from_a_curated_verdict(self):
        r = self.run_runner(["x.gds", "--engine", "both", "--pdk", "gf180mcuD"],
                            payload=_crosscheck_payload())
        self.assertEqual((r.exit, r.rc), (None, 0))
        self.assert_recorded(_crosscheck_payload(), suffix="drc-both")

    def test_both_summary_reports_each_engine(self):
        r = self.run_runner(["x.gds", "--engine", "both", "--pdk", "gf180mcuD"],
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
        payload = {"status": "violations", "violation_count": 5,
                   "rule_counts": {"DV.1": 1, "DF.18": 3, "DBU": 1}}
        r = self.run_runner(
            ["x.gds", "--engine", "klayout", "--pdk", "gf180mcuD",
             "--deck-var", "threads=2", "--repeat", "3"],
            payload=payload,
        )
        self.assertEqual((r.exit, r.rc), (None, 0))
        self.assert_native_call(
            r, "--engine", "klayout", "--pdk", "gf180mcuD",
            "--deck-var", "threads=2", "--repeat", "3")
        self.assert_recorded(payload, suffix="drc-klayout")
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
        r = self.run_runner(["x.gds", "--engine", "klayout", "--pdk", "gf180mcuD"],
                            payload=payload)
        self.assertEqual((r.exit, r.rc), (None, 0))
        self.assert_recorded(payload, suffix="drc-klayout")
        self.assertEqual(len(r.calls), 1)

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
                r = self.run_runner(
                    ["x.gds", "--engine", "klayout", "--pdk", "gf180mcuD"],
                    payload=payload,
                    text_report=text_report,
                )
                self.assertEqual((r.exit, r.rc), (None, 0))
                self.assert_native_call(r, "--engine", "klayout", "--pdk", "gf180mcuD")
                self.assert_recorded(payload, suffix="drc-klayout", text=text_report)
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
        r = self.run_runner(["x.gds", "--engine", "both", "--pdk", "gf180mcuD"],
                            payload=_crosscheck_payload())
        self.assertEqual((r.exit, r.rc), (None, 0))
        self.assert_recorded(_crosscheck_payload(), suffix="drc-both")
        self.assertEqual(len(r.calls), 1)

    def test_crosscheck_without_a_native_report_is_not_stored(self):
        for state in ("native_unavailable", "engine_failed"):
            with self.subTest(state=state):
                payload = _crosscheck_payload(
                    status="not_checked", comparison={"state": state})
                payload["reports"]["native"] = None
                r = self.run_runner(["x.gds", "--engine", "both", "--pdk", "gf180mcuD"],
                                    payload=payload)
                self.assertEqual((r.exit, r.rc), (None, 1))
                self.assert_nothing_recorded()
                self.assertIn("native", r.err)
                self.assertIn(state, r.err)
                self.assertEqual(r.out, "")


class RefusedCombinationsTest(EntryPoints):
    """Options that would not take effect are usage errors, before ``klt`` runs."""

    def _refused(self, argv, needle):
        r = self.run_runner(argv, payload={"status": "clean", "violation_count": 0})
        self.assertEqual(r.exit, 2, f"{argv} was accepted")
        self.assertEqual(r.calls, [], f"{argv} reached klt")
        self.assert_nothing_recorded()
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


class RunDrcCliTest(EntryPoints):
    """``run_drc.py``'s CLI: summary lines and what it stores, tool result stubbed."""

    def test_summary_and_storage_arguments(self):
        payload = {"status": "violations", "violation_count": 1513}
        r = self.run_runner(["x.gds"], payload=payload)
        self.assertEqual((r.exit, r.rc), (None, 0))
        self.assertEqual(r.overrides, [None], "no --klt: the PATH-resolved binary")
        self.assert_recorded(payload)
        self.assertEqual(r.out, (
            f"record id      : {RID}\n"
            "fixture        : x\n"
            "status         : violations\n"
            "violation_count: 1513\n"
            f"report (json)  : layout/drc/reports/x/{RID}.drc.json\n"
            f"manifest       : manifests/artifacts/layout-drc-x-{RID}.manifest.json\n"
        ))

    def test_flags_reach_the_tool_leg_and_the_store(self):
        payload = {"status": "violations", "violation_count": 1}
        pinned = shutil.copy(self.klt, self.klt.parent / "klt-pinned")
        r = self.run_runner(
            ["x.gds", "--fixture", CONTROL_FIXTURE, "--deck", "other",
             "--store-envelope", "--klt", str(pinned)],
            payload=payload,
        )
        self.assertEqual((r.exit, r.rc), (None, 0))
        self.assertEqual(r.overrides, [str(pinned)])
        self.assertEqual(
            r.calls, self.curated_calls("layout/x.gds", deck="other", klt=pinned))
        self.assert_recorded(payload, fixture=CONTROL_FIXTURE, store_envelope=True)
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
                r = self.run_runner(
                    ["x.gds"], payload={"status": "violations", "violation_count": 1513},
                    tool_rc=tool_rc)
                self.assertEqual((r.exit, r.rc), (None, 1))
                self.assert_nothing_recorded()
                self.assertNotIn(f"record id      : {RID}", r.out,
                                 "a summary was printed for a run that was not stored")
                self.assertIn(f"(exit {tool_rc})", r.err)

    def test_storage_failure_exits_not_stored_without_a_summary(self):
        r = self.run_runner(["x.gds"], payload={"status": "clean", "violation_count": 0},
                            store_fail="broker_unreachable")
        self.assert_not_stored(r)
        self.assert_nothing_recorded(staged=[f"{RID}.drc.txt"])

    def test_preflight_failure_runs_nothing(self):
        r = self.run_runner(["x.gds"], payload={"status": "clean", "violation_count": 0},
                            preflight_fail=True)
        self.assert_not_stored(r, preflight=True)
        self.assert_nothing_recorded()


class DeckControlDrcLegTest(EntryPoints):
    """``deck_negative_control.py`` after a successful draw: the DRC leg."""

    def test_both_tool_legs_run_the_resolved_binary_and_the_report_is_stored(self):
        r = self.run_control()
        self.assertEqual((r.exit, r.rc), (None, 0))
        self.assertEqual(r.calls[0][0][:2], [str(self.klt), "draw"], "the draw leg's binary")
        self.assertEqual(
            r.calls[1:], self.curated_calls("layout/build/drc-negative-control.gds"),
            "the DRC leg did not run the klt klt_env.require_klt resolved for the "
            "control, on the fixture, with the block's deck (issue #1012)",
        )
        self.assert_recorded(_flagged_payload(), fixture=CONTROL_FIXTURE, store_envelope=True)
        self.assertEqual(r.out.splitlines()[-1] + "\n", OK_LINE)

    def test_grades_the_returned_payload_with_no_cli_output_to_parse(self):
        # The second and third are the issue's reproduction: the same report,
        # reached through a summary line worded either way. Only the first is
        # "no CLI output"; all three must grade off the returned payload.
        for runner_output in ("", "JSON report  : /elsewhere/x.drc.json\n",
                              "report (json)  : /elsewhere/x.drc.json\n"):
            with self.subTest(runner_output=runner_output):
                runs = []

                def fake_run_drc(klt, gds_path, **kwargs):
                    runs.append((klt, gds_path, kwargs))
                    print(runner_output, end="")
                    return _flagged_payload()

                r = self.run_control(
                    patches=[mock.patch.object(run_drc, "run_drc", fake_run_drc)])
                self.assertEqual(runs, [(
                    str(self.klt), self.fixture_gds,
                    {"fixture": CONTROL_FIXTURE, "store_envelope": True},
                )])
                self.assertEqual(r.rc, 0, "a payload the runner returned must grade as-is")
                self.assertEqual(r.out, runner_output + OK_LINE)

    def test_unflagged_report_fails_the_exact_rule_check(self):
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
                r = self.run_control(payload)
                self.assertEqual(r.rc, 1)
                self.assertTrue(r.err.startswith(failure), r.err)
                self.assertIn(
                    "The gf180mcu deck did not flag a fixture it must flag -- a "
                    "'status: clean' report produced with this deck is not evidence "
                    "until this is explained.\n", r.err)
                self.assertNotIn("ok:", r.out)

    def test_tool_failure_cannot_pass(self):
        r = self.run_control(tool_rc=1)
        self.assertEqual((r.exit, r.rc), (None, 1))
        self.assert_nothing_recorded(fixture=CONTROL_FIXTURE)
        self.assertNotIn("ok:", r.out)

    def test_storage_failure_cannot_pass(self):
        r = self.run_control(store_fail="broker_unreachable")
        self.assertEqual(
            (r.exit, r.rc), (None, 1),
            "an unstored report must take the control's documented failure exit (1) "
            "-- never 0, and not the runner's EXIT_NOT_STORED",
        )
        self.assert_nothing_recorded(
            fixture=CONTROL_FIXTURE, staged=[f"{RID}.drc.json", f"{RID}.drc.txt"])
        self.assertNotIn("ok:", r.out)

    def test_preflight_failure_cannot_pass(self):
        r = self.run_control(preflight_fail=True)
        self.assertEqual((r.exit, r.rc), (None, 1))
        self.assertEqual([call[0][1] for call in r.calls], ["draw"],
                         "no klt drc run without a usable store")
        self.assert_nothing_recorded(fixture=CONTROL_FIXTURE)
        self.assertNotIn("ok:", r.out)


if __name__ == "__main__":
    unittest.main()
