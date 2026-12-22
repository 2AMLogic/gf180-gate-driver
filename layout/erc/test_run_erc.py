#!/usr/bin/env python3
"""Issue #1054: the ERC runner and its negative control share one invocation.

``layout/erc/run_erc.py`` and ``layout/erc/erc_negative_control.py`` each
used to assemble the ``klt erc`` argv and name the accepted exits ``(0, 3,
4)`` -- two copies of one invocation, so a change to the command or the exit
contract had to land in both, while the control's ``deck-clean`` arm exists
to grade "the same check" the runner does. Both entry points now call
:func:`run_erc.run_erc_check`, and the deck default and the accepted exits
each have one definition. Pinned here behind both ``main()`` functions:

* the runner records a clean run: exit 0, its summary, the JSON envelope
  committed under ``reports/<fixture>/`` only once the store succeeded, and
  the text twin stored;
* the control grades its three arms as they must -- the deck omitted on
  ``no-deck``, the committed spec on ``deck-clean``, the perturbed spec on
  ``phantom-supply`` -- each with its request record, JSON envelope and text
  twin staged together and stored, nothing committed;
* the runner's command and the ``deck-clean`` arm's command are identical,
  working directory and ``--klt`` override included;
* exits 3 and 4 are recorded runs on both; a rejected exit, a failed store
  or a failed preflight cannot make either report success.

Stdlib only, and no ``klt``: a Python stub on disk plays the binary, so the
real ``subprocess.run`` path, the ``klt_report`` exit checks and the real
``signoff_store`` staging and envelope placement all execute. Only ``klt
artifact put`` is emulated, by the same ``fake_klt`` the sim writer's tests
and ``layout/common/test_signoff_store.py`` use. Each entry point's
``REPO_ROOT`` and path constants are redirected into a temp dir, so nothing
is written into the tree and this runs on the PDK-free CI runner. The temp
tree, the stub's preamble and the stand-ins around ``main()`` are
``layout/common/entry_point_sandbox.py``'s, shared with the LVS and PEX
runner suites.
"""

from __future__ import annotations

import contextlib
import io
import json
import shutil
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "layout" / "common"))
sys.path.insert(0, str(REPO_ROOT / "layout" / "erc"))
sys.path.insert(0, str(REPO_ROOT / "sim"))

import entry_point_sandbox as sandbox  # noqa: E402  (path set above)
import klt_report  # noqa: E402  (path set above)
import run_erc  # noqa: E402  (path set above)
import signoff_store  # noqa: E402  (path set above)
from entry_point_sandbox import GDS_REL, RID  # noqa: E402  (path set above)
from test_evidence_store import fake_klt  # noqa: E402  (path set above)

KLT_VERSION = "0.9.2.dev1029+g76f47afa48f1"
RUNNER_BENCH = "layout-erc-gate_driver_core"
ARMS = ("no-deck", "deck-clean", "phantom-supply")

SPEC_NAME = "erc-supply-spec.json"
SPEC_REL = f"layout/{SPEC_NAME}"
PERTURBED_NAME = "erc-negative-control.spec-phantom-supply.json"
PERTURBED_REL = f"layout/build/{PERTURBED_NAME}"

SUPPLIES = ("VDD_LOGIC", "GND_LOGIC", "VDD_DRV", "GND_DRV")
SPEC = {"nets": [{"name": name, "kind": "supply"} for name in SUPPLIES]}
#: What the control writes: the committed spec plus the supply the GDS does
#: not label.
PERTURBED_SPEC = {
    "nets": SPEC["nets"] + [{"name": "VDD_CONTROL", "kind": "supply"}],
}

RUNNER_SUMMARY = (
    f"record id        : {RID}\n"
    "fixture          : gate_driver_core\n"
    f"klt              : {KLT_VERSION}\n"
    "erc_status       : clean\n"
    "status (antenna) : not_checked\n"
    "erc_finding_count : 0\n"
    f"report (json)    : layout/erc/reports/gate_driver_core/{RID}.erc.json\n"
    f"manifest         : manifests/artifacts/{RUNNER_BENCH}-{RID}.manifest.json\n"
)

CONTROL_SUMMARY = (
    f"record ids       : no-deck={RID} deck-clean={RID} phantom-supply={RID}\n"
    f"klt              : {KLT_VERSION}\n"
    "no-deck         : erc_status=violations findings=1 deck=None\n"
    "deck-clean      : erc_status=clean findings=0 deck={'name': 'gf180mcu'}\n"
    "phantom-supply  : erc_status=violations findings=1 deck={'name': 'gf180mcu'}\n"
)

#: What ``control_verdict`` prints when the control's checks all pass, and
#: what it prints when any fails.
OK_LINE = (
    "ok: dropping the deck re-reports the klayout-tools#2183 "
    "erc.supply_short between VDD_DRV and GND_DRV, a phantom fifth "
    "supply fires erc.unconnected_net, and the unperturbed deck arm "
    "stays clean -- the block's own 'erc_status: clean' verdict is a "
    "real verdict\n"
)
INVALIDATES_LINE = (
    "klt erc did not rule as it must on the known-good/known-bad set "
    "-- the block's own 'erc_status: clean' report is not evidence "
    "until this is explained.\n"
)

HELP_WITH_DECK = "usage: klt erc <gds> <spec> [--deck DECK] [--format json|text]\n"
HELP_WITHOUT_DECK = "usage: klt erc <gds> <spec> [--format json|text]\n"

#: Stands in for ``klt``: logs every invocation, then answers ``erc --help``
#: and the two ``erc`` format legs from ``behavior.json`` beside it. A leg is
#: answered by its ``(spec basename, deck)`` pair, so two entry points asking
#: for the same check get the same answer -- and the repo-relative arguments
#: must resolve from the stub's own cwd, or it exits 98.
KLT_STUB = sandbox.STUB_PREAMBLE + """\
if argv[:2] == ["erc", "--help"]:
    sys.stdout.write(behavior["help"])
    sys.exit(behavior["help_rc"])
if argv[0] == "erc" and argv[-2] == "--format":
    if not (os.path.isfile(argv[1]) and os.path.isfile(argv[2])):
        sys.stderr.write("stub: %s or %s not found from cwd\\n" % (argv[1], argv[2]))
        sys.exit(98)
    spec = os.path.basename(argv[2])
    deck = argv[argv.index("--deck") + 1] if "--deck" in argv else "-"
    arm = behavior["arms"]["%s|%s" % (spec, deck)]
    leg = argv[-1]
    if leg == "json":
        print(json.dumps(arm["payload"]))
    else:
        sys.stdout.write(arm["text"])
    sys.stderr.write(arm[leg + "_err"])
    sys.exit(arm[leg + "_rc"])
sys.exit(97)
"""


def _clean() -> dict:
    """What ``klt erc --format json`` reports for the block's own spec and deck."""
    return {
        "erc_status": "clean",
        "erc_finding_count": 0,
        "erc_findings": [],
        "status": "not_checked",
        "provenance": {
            "klt_version": KLT_VERSION,
            "deck": {"name": "gf180mcu"},
            "devices": [{"name": "ppolyf_u", "source": "deck"}],
        },
    }


def _violations(finding: dict, *, deck: dict | None) -> dict:
    """A one-finding report graded with (``deck``) or without (``None``) a deck."""
    payload = _clean()
    payload.update(
        erc_status="violations", erc_finding_count=1, erc_findings=[finding],
    )
    payload["provenance"]["deck"] = deck
    return payload


def _no_deck() -> dict:
    """The ``no-deck`` arm: the false ``erc.supply_short`` must fire."""
    return _violations(
        {"rule": "erc.supply_short", "net": "VDD_DRV", "other_net": "GND_DRV"},
        deck=None,
    )


def _phantom() -> dict:
    """The ``phantom-supply`` arm: ``erc.unconnected_net`` must name the net."""
    return _violations(
        {"rule": "erc.unconnected_net", "net": "VDD_CONTROL"},
        deck={"name": "gf180mcu"},
    )


#: Each arm's report, as ``klt erc`` must return it.
PAYLOADS = {
    "no-deck": _no_deck(),
    "deck-clean": _clean(),
    "phantom-supply": _phantom(),
}

#: Each arm's staged request record.
REQUESTS = {
    "no-deck": {
        "arm": "no-deck",
        "layout": {"file": GDS_REL, "deck": None},
        "spec": {"file": SPEC_REL, "perturbation": None},
    },
    "deck-clean": {
        "arm": "deck-clean",
        "layout": {"file": GDS_REL, "deck": "gf180mcu"},
        "spec": {"file": SPEC_REL, "perturbation": None},
    },
    "phantom-supply": {
        "arm": "phantom-supply",
        "layout": {"file": GDS_REL, "deck": "gf180mcu"},
        "spec": {
            "file": PERTURBED_REL,
            "perturbation": {
                "kind": "phantom nets[] entry",
                "entry": {"name": "VDD_CONTROL", "kind": "supply"},
            },
        },
    },
}


def _arm(payload: dict, *, json_rc: int = 0, text_rc: int = 0) -> dict:
    """One stub answer: the payload, and what each format leg exits with."""
    return {
        "payload": payload,
        "text": "ERC text twin\n",
        "json_rc": json_rc,
        "text_rc": text_rc,
        "json_err": "" if json_rc in (0, 3, 4) else "klt: erc crashed\n",
        "text_err": "" if text_rc in (0, 3, 4) else "klt: erc crashed\n",
    }


def _behavior(*, help=HELP_WITH_DECK, help_rc=0, **answers: dict) -> dict:
    """The stub's ``behavior.json``.

    Every ``(spec, deck)`` an entry point can ask for is answered; the
    control's two violating arms answer exit 3, as the real tool does for
    ``erc_status: violations``. ``clean`` / ``no_deck`` / ``phantom`` replace
    an answer with an :func:`_arm`.
    """
    chosen = {
        "clean": _arm(_clean()),
        "no_deck": _arm(_no_deck(), json_rc=3, text_rc=3),
        "phantom": _arm(_phantom(), json_rc=3, text_rc=3),
    }
    chosen.update(answers)
    return {
        "help": help,
        "help_rc": help_rc,
        "arms": {
            f"{SPEC_NAME}|gf180mcu": chosen["clean"],
            f"{SPEC_NAME}|-": chosen["no_deck"],
            f"{PERTURBED_NAME}|gf180mcu": chosen["phantom"],
        },
    }


class EntryPoints(sandbox.EntryPointSandbox):
    """Both entry points on a temp repo tree: a stub ``klt`` and a fake put."""

    STUB = KLT_STUB
    REPORTS_REL = "layout/erc/reports"

    def setUp(self):
        super().setUp()
        self.spec = self.root / SPEC_REL
        self.spec.write_text(json.dumps(SPEC, indent=2) + "\n")
        self.perturbed = self.root / PERTURBED_REL
        self.control = sandbox.load("layout/erc/erc_negative_control.py")

    def arm_bench(self, arm: str) -> str:
        return f"layout-erc-negative-control-{arm}"

    def arm_names(self, arm: str) -> list[str]:
        """The manifest names a control arm stores: request, JSON, text twin."""
        prefix = f"layout/erc/reports/negative-control/{arm}/{RID}.erc"
        return [f"{prefix}-request.json", f"{prefix}.json", f"{prefix}.txt"]

    def arm_stages(self) -> dict:
        """Each control arm's stage dir, by arm name (never made by this)."""
        return {arm: self.stage(self.arm_bench(arm)) for arm in ARMS}

    def pinned_klt(self) -> Path:
        """A second copy of the stub under another name, for ``--klt``."""
        pinned = self.klt.parent / "klt-pinned"
        shutil.copyfile(self.klt, pinned)
        pinned.chmod(0o755)
        return pinned

    def runner_paths(self) -> dict:
        """``run_erc``'s module constants, redirected into the temp tree."""
        return {
            "REPO_ROOT": self.root,
            "REPORTS_ROOT": self.root / self.REPORTS_REL,
            "DEFAULT_SPEC": self.spec,
        }

    def control_paths(self) -> dict:
        """The control's module constants, redirected into the temp tree."""
        return {
            "REPO_ROOT": self.root,
            "BUILD_DIR": self.root / "layout" / "build",
            "REPORTS_ROOT": self.reports_dir("negative-control"),
            "GDS": self.gds,
            "SPEC": self.spec,
            "PERTURBED_SPEC": self.perturbed,
        }

    def store_put(self, result: SimpleNamespace, *, store_fail=None):
        """The sandbox's put, recording as well what was committed when it ran
        (``puts``) and the ``name`` of every file it put (``put_names``)."""
        result.put_names, result.puts = [], []
        fake_run = fake_klt(result.store, fail=store_fail)

        def counting_run(cmd, **kwargs):
            result.put_names.append(cmd[cmd.index("--name") + 1])
            return fake_run(cmd, **kwargs)

        put = sandbox.put_over(counting_run)

        def fake_put(files, repo_root):
            committed = self.root.glob("layout/erc/reports/**/*.erc.json")
            result.puts.append(
                sorted(p.relative_to(self.root).as_posix() for p in committed))
            return put(files, repo_root)
        return fake_put

    def _exercise(self, entry, argv, **kwargs) -> SimpleNamespace:
        """Call ``entry.main()`` with ``argv`` after the script name.

        The keywords are the sandbox's ``exercise``'s: ``behavior``,
        ``store_fail``, ``preflight_fail`` and a test's own ``patches``. To
        what that returns this adds the ``erc`` format legs among the stub's
        calls (``erc_calls``), the ``name`` of every file put (``put_names``),
        the committed ``.erc.json`` paths that existed when each put ran
        (``puts``) and, read back from the stage once the run is over,
        ``stages`` (bench -> staged file names).
        """
        control = entry is self.control
        redirects = [(run_erc, self.runner_paths())]
        if control:
            redirects.append((self.control, self.control_paths()))
        result = self.exercise(entry, argv, redirects=redirects, **kwargs)
        result.erc_calls = [call for call in result.calls if "--format" in call[0]]
        benches = (self.arm_bench(arm) for arm in ARMS) if control else (RUNNER_BENCH,)
        result.stages = {bench: self.staged_names(bench) for bench in benches}
        return result

    def run_runner(self, argv=None, **kwargs) -> SimpleNamespace:
        kwargs.setdefault("behavior", _behavior())
        return self._exercise(run_erc, argv or [str(self.gds)], **kwargs)

    def run_control(self, argv=None, **kwargs) -> SimpleNamespace:
        kwargs.setdefault("behavior", _behavior())
        return self._exercise(self.control, argv or [], **kwargs)


class RunnerCliTest(EntryPoints):
    """``run_erc.py``'s CLI: what a stored run looks like."""

    def test_clean_run_is_recorded_with_the_envelope_committed_after_the_store(self):
        klt, root = str(self.klt), str(self.root)
        r = self.run_runner()
        self.assertEqual((r.exit, r.rc), (None, 0))
        self.assertEqual(r.overrides, [None], "no --klt: the PATH-resolved binary")
        self.assertEqual(r.out, RUNNER_SUMMARY)

        self.assertEqual(r.erc_calls, [
            [[klt, "erc", GDS_REL, SPEC_REL, "--deck", "gf180mcu", "--format", "json"], root],
            [[klt, "erc", GDS_REL, SPEC_REL, "--deck", "gf180mcu", "--format", "text"], root],
        ])
        envelope = self.reports_dir("gate_driver_core") / f"{RID}.erc.json"
        self.assertEqual(envelope.read_text(), json.dumps(_clean()) + "\n")
        self.assertEqual(r.puts, [[]], "nothing was committed when the put ran")
        self.assertEqual(r.stages, {RUNNER_BENCH: [f"{RID}.erc.txt"]})
        text_twin = self.stage(RUNNER_BENCH) / f"{RID}.erc.txt"
        self.assertEqual(text_twin.read_text(), "ERC text twin\n")
        self.assertEqual(self.stored_names(RUNNER_BENCH), [
            f"layout/erc/reports/gate_driver_core/{RID}.erc.txt",
        ])
        self.assertEqual(r.put_names,
                         [f"layout/erc/reports/gate_driver_core/{RID}.erc.txt"])

    def test_flags_reach_the_tool_leg_and_the_store(self):
        other = self.root / "layout" / "other-spec.json"
        other.write_text(json.dumps(SPEC) + "\n")
        pinned = self.pinned_klt()
        behavior = _behavior()
        behavior["arms"]["other-spec.json|other"] = _arm(_clean())
        r = self.run_runner(
            [str(self.gds), "--fixture", "blk", "--spec", str(other),
             "--deck", "other", "--klt", str(pinned)],
            behavior=behavior,
        )
        self.assertEqual((r.exit, r.rc), (None, 0))
        self.assertEqual(r.overrides, [str(pinned)])
        self.assertEqual(r.erc_calls, [
            [[str(pinned), "erc", GDS_REL, "layout/other-spec.json",
              "--deck", "other", "--format", "json"], str(self.root)],
            [[str(pinned), "erc", GDS_REL, "layout/other-spec.json",
              "--deck", "other", "--format", "text"], str(self.root)],
        ])
        self.assertEqual(r.out, RUNNER_SUMMARY
                         .replace("fixture          : gate_driver_core\n",
                                  "fixture          : blk\n")
                         .replace("layout-erc-gate_driver_core", "layout-erc-blk")
                         .replace("reports/gate_driver_core/", "reports/blk/"))
        self.assertEqual((self.reports_dir("blk") / f"{RID}.erc.json").read_text(),
                         json.dumps(_clean()) + "\n")
        self.assertFalse(self.reports_dir("gate_driver_core").exists())
        self.assertEqual(self.stored_names("layout-erc-blk"),
                         [f"layout/erc/reports/blk/{RID}.erc.txt"])


class ControlArmsTest(EntryPoints):
    """``erc_negative_control.py``: the three arms and what each stores."""

    def test_all_three_arms_rule_as_they_must_with_their_whole_reports_stored(self):
        klt, root = str(self.klt), str(self.root)
        r = self.run_control()
        self.assertEqual((r.exit, r.rc), (None, 0))
        self.assertEqual(r.out, CONTROL_SUMMARY + OK_LINE)

        # The --deck prerequisite probe, then each arm's two format legs: the
        # deck is omitted on no-deck, and the phantom arm grades the
        # perturbed spec with the block's deck.
        self.assertEqual(r.calls[0][0], [klt, "erc", "--help"])
        self.assertEqual(r.erc_calls, [
            [[klt, "erc", GDS_REL, SPEC_REL, "--format", "json"], root],
            [[klt, "erc", GDS_REL, SPEC_REL, "--format", "text"], root],
            [[klt, "erc", GDS_REL, SPEC_REL, "--deck", "gf180mcu", "--format", "json"], root],
            [[klt, "erc", GDS_REL, SPEC_REL, "--deck", "gf180mcu", "--format", "text"], root],
            [[klt, "erc", GDS_REL, PERTURBED_REL, "--deck", "gf180mcu", "--format", "json"], root],
            [[klt, "erc", GDS_REL, PERTURBED_REL, "--deck", "gf180mcu", "--format", "text"], root],
        ])
        self.assertEqual(self.perturbed.read_text(),
                         json.dumps(PERTURBED_SPEC, indent=2) + "\n")

        self.assertEqual(r.puts, [[], [], []], "a control arm commits nothing")
        for arm in ARMS:
            with self.subTest(arm=arm):
                stage = self.arm_stages()[arm]
                self.assertEqual(r.stages[self.arm_bench(arm)], [
                    f"{RID}.erc-request.json", f"{RID}.erc.json", f"{RID}.erc.txt",
                ])
                self.assertEqual(self.stored_names(self.arm_bench(arm)), self.arm_names(arm))
                request = stage / f"{RID}.erc-request.json"
                self.assertEqual(json.loads(request.read_text()), REQUESTS[arm])
                envelope = stage / f"{RID}.erc.json"
                self.assertEqual(envelope.read_text(), json.dumps(PAYLOADS[arm]) + "\n")
                self.assertEqual((stage / f"{RID}.erc.txt").read_text(), "ERC text twin\n")
        self.assertFalse(self.reports_dir("negative-control").exists())
        self.assertEqual(r.put_names,
                         [name for arm in ARMS for name in self.arm_names(arm)])

    def test_an_arm_that_does_not_rule_as_it_must_fails_the_control(self):
        cases = (
            ("no_deck", _arm(_clean()),
             "FAIL: expected the no-deck arm to grade 'violations', got 'clean'\n"),
            ("clean", _arm(_violations(
                {"rule": "erc.missing_tie", "net": "VDD_DRV"}, deck={"name": "gf180mcu"}),
                json_rc=3, text_rc=3),
             "FAIL: expected the deck-clean arm to grade 'clean', got "
             "'violations' -- the checker (or the deck) drifted, not the layout\n"
             "FAIL: expected zero findings on the deck-clean arm, got 1\n"),
            ("phantom", _arm(_clean()),
             "FAIL: expected the phantom-supply arm to grade 'violations', got 'clean'\n"),
        )
        for key, answer, failures in cases:
            with self.subTest(arm=key):
                r = self.run_control(behavior=_behavior(**{key: answer}))
                self.assertEqual((r.exit, r.rc), (None, 1))
                self.assertEqual(r.err, failures + INVALIDATES_LINE)
                self.assertTrue(r.out.startswith(
                    f"record ids       : no-deck={RID} deck-clean={RID} "), r.out)
                self.assertNotIn("ok:", r.out)
                self.assertEqual(
                    r.put_names, [name for arm in ARMS for name in self.arm_names(arm)],
                    "the reports are stored whatever the verdict")

    def test_a_klt_without_the_deck_flag_fails_before_any_arm_runs(self):
        for help_text, help_rc in ((HELP_WITHOUT_DECK, 0), (HELP_WITH_DECK, 2)):
            with self.subTest(help_rc=help_rc, deck_in_help="--deck" in help_text):
                r = self.run_control(behavior=_behavior(help=help_text, help_rc=help_rc))
                self.assertEqual((r.exit, r.rc), (None, 1))
                self.assertIn(
                    f"error: {self.klt} 'erc' has no --deck flag "
                    "(klayout-tools#2217 build required)", r.err)
                self.assertEqual([call[0] for call in r.calls],
                                 [[str(self.klt), "erc", "--help"]])
                self.assertFalse(self.perturbed.exists())
                self.assertEqual(r.put_names, [])


class SharedInvocationTest(EntryPoints):
    """What holds for both entry points, because they share the one function."""

    def test_the_normal_run_and_the_clean_arm_run_the_identical_command(self):
        runner = self.run_runner()
        runner_envelope = (self.reports_dir("gate_driver_core") / f"{RID}.erc.json").read_text()
        control = self.run_control()
        self.assertEqual((runner.exit, runner.rc), (None, 0))
        self.assertEqual((control.exit, control.rc), (None, 0))
        self.assertEqual(runner.erc_calls, control.erc_calls[2:4])
        self.assertEqual(runner.erc_calls, [
            [[str(self.klt), "erc", GDS_REL, SPEC_REL, "--deck", "gf180mcu",
              "--format", "json"], str(self.root)],
            [[str(self.klt), "erc", GDS_REL, SPEC_REL, "--deck", "gf180mcu",
              "--format", "text"], str(self.root)],
        ])
        self.assertEqual(
            runner_envelope,
            (self.arm_stages()["deck-clean"] / f"{RID}.erc.json").read_text(),
            "the same command, so the same report",
        )

    def test_the_binary_override_reaches_every_leg_of_both_entry_points(self):
        pinned = self.pinned_klt()
        runner = self.run_runner([str(self.gds), "--klt", str(pinned)])
        control = self.run_control(["--klt", str(pinned)])
        for name, r, legs in (("runner", runner, 2), ("control", control, 6)):
            with self.subTest(entry=name):
                self.assertEqual((r.exit, r.rc), (None, 0))
                self.assertEqual(r.overrides, [str(pinned)])
                self.assertEqual(len(r.erc_calls), legs)
                self.assertEqual({call[0][0] for call in r.erc_calls}, {str(pinned)})
                self.assertEqual({call[1] for call in r.erc_calls}, {str(self.root)})
        self.assertEqual(runner.erc_calls, control.erc_calls[2:4])

    def test_exits_3_and_4_are_recorded_runs_on_both_entry_points(self):
        for code in (3, 4):
            both = {f"{leg}_rc": code for leg in ("json", "text")}
            with self.subTest(exit=code, entry="runner"):
                runner = self.run_runner(behavior=_behavior(clean=_arm(_clean(), **both)))
                self.assertEqual((runner.exit, runner.rc), (None, 0))
                self.assertEqual(runner.out, RUNNER_SUMMARY)
                self.assertTrue((self.reports_dir("gate_driver_core") / f"{RID}.erc.json").exists())
            with self.subTest(exit=code, entry="control"):
                control = self.run_control(behavior=_behavior(
                    clean=_arm(_clean(), **both),
                    no_deck=_arm(_no_deck(), **both),
                    phantom=_arm(_phantom(), **both),
                ))
                self.assertEqual((control.exit, control.rc), (None, 0))
                self.assertEqual(control.out, CONTROL_SUMMARY + OK_LINE)

    def test_a_rejected_tool_exit_fails_the_runner_without_storing(self):
        for leg in ("json", "text"):
            for code in (1, 2):
                with self.subTest(leg=leg, code=code):
                    r = self.run_runner(behavior=_behavior(
                        clean=_arm(_clean(), **{f"{leg}_rc": code})))
                    self.assertEqual((r.exit, r.rc), (None, 1))
                    self.assertNotIn("record id", r.out)
                    self.assertIn(
                        f"error: klt erc --format {leg} failed (exit {code})", r.err)
                    self.assertIn("klt: erc crashed", r.err)
                    self.assertEqual(r.put_names, [])
                    self.assertFalse(self.manifest(RUNNER_BENCH).exists())
                    self.assertFalse(self.reports_dir("gate_driver_core").exists())
                    self.assertEqual(r.puts, [])

    def test_a_rejected_tool_exit_fails_the_control_naming_the_arm(self):
        for leg in ("json", "text"):
            for code in (1, 2):
                with self.subTest(leg=leg, code=code):
                    r = self.run_control(behavior=_behavior(
                        no_deck=_arm(_no_deck(), **{f"{leg}_rc": code})))
                    self.assertEqual((r.exit, r.rc), (None, 1))
                    self.assertIn("error: klt erc failed on the 'no-deck' arm", r.err)
                    self.assertIn(
                        f"error: klt erc --format {leg} failed (exit {code})", r.err)
                    self.assertNotIn("record ids", r.out)
                    self.assertNotIn("ok:", r.out)
                    self.assertEqual(len(r.erc_calls), 2,
                                     "only the rejected arm's two legs ran: both "
                                     "formats are run before either exit is checked, "
                                     "and no later arm started")
                    self.assertEqual(r.put_names, [])
                    for arm in ARMS:
                        self.assertFalse(self.manifest(self.arm_bench(arm)).exists())
                    self.assertFalse(self.reports_dir("negative-control").exists())
                    self.assertEqual(r.stages, {
                        self.arm_bench("no-deck"): [f"{RID}.erc-request.json"],
                        self.arm_bench("deck-clean"): [],
                        self.arm_bench("phantom-supply"): [],
                    })

    def test_a_rejected_later_arm_keeps_the_earlier_arm_and_stops_the_control(self):
        r = self.run_control(behavior=_behavior(clean=_arm(_clean(), text_rc=2)))
        self.assertEqual((r.exit, r.rc), (None, 1))
        self.assertIn("error: klt erc failed on the 'deck-clean' arm", r.err)
        self.assertIn("error: klt erc --format text failed (exit 2)", r.err)
        self.assertNotIn("record ids", r.out)
        self.assertEqual(len(r.erc_calls), 4, "no-deck's legs and deck-clean's")
        self.assertEqual(self.stored_names(self.arm_bench("no-deck")), self.arm_names("no-deck"))
        for arm in ("deck-clean", "phantom-supply"):
            self.assertFalse(self.manifest(self.arm_bench(arm)).exists())
        self.assertEqual(r.stages, {
            self.arm_bench("no-deck"): [
                f"{RID}.erc-request.json", f"{RID}.erc.json", f"{RID}.erc.txt"],
            self.arm_bench("deck-clean"): [f"{RID}.erc-request.json"],
            self.arm_bench("phantom-supply"): [],
        })
        self.assertEqual(r.put_names, self.arm_names("no-deck"))

    def test_store_failure_fails_both_closed_before_any_summary(self):
        with self.subTest(entry="runner"):
            r = self.run_runner(store_fail="broker_unreachable")
            self.assertEqual((r.rc, r.exit), (None, signoff_store.EXIT_NOT_STORED))
            self.assertEqual(r.out, "", "a summary names paths that were never stored")
            self.assertIn("SIGNOFF OUTPUT NOT STORED -- nothing committed (fail closed)",
                          r.err)
            self.assertFalse(self.manifest(RUNNER_BENCH).exists())
            self.assertFalse(self.reports_dir("gate_driver_core").exists(),
                             "the envelope is committed only after the store")
            self.assertEqual(r.puts, [[]])
            self.assertEqual(r.stages, {RUNNER_BENCH: [f"{RID}.erc.txt"]})
        with self.subTest(entry="control"):
            r = self.run_control(store_fail="broker_unreachable")
            self.assertEqual((r.rc, r.exit), (None, signoff_store.EXIT_NOT_STORED))
            self.assertEqual(r.out, "")
            self.assertIn("SIGNOFF OUTPUT NOT STORED -- nothing committed (fail closed)",
                          r.err)
            for arm in ARMS:
                self.assertFalse(self.manifest(self.arm_bench(arm)).exists())
            self.assertFalse(self.reports_dir("negative-control").exists())
            self.assertEqual(len(r.erc_calls), 2, "the first arm only")
            self.assertEqual(r.stages, {
                self.arm_bench("no-deck"): [
                    f"{RID}.erc-request.json", f"{RID}.erc.json", f"{RID}.erc.txt"],
                self.arm_bench("deck-clean"): [],
                self.arm_bench("phantom-supply"): [],
            })

    def test_preflight_failure_runs_nothing_on_both(self):
        for name, run in (("runner", lambda **kw: self.run_runner(**kw)),
                          ("control", lambda **kw: self.run_control(**kw))):
            with self.subTest(entry=name):
                r = run(preflight_fail=True)
                self.assertEqual((r.rc, r.exit), (None, signoff_store.EXIT_NOT_STORED))
                self.assertEqual(r.calls, [])
                self.assertEqual(r.out, "")


class SharedFunctionTest(EntryPoints):
    """``run_erc.run_erc_check`` is the only way either entry point runs ``klt erc``."""

    def _with_stand_in(self, entry, argv: list[str]) -> SimpleNamespace:
        """Run ``entry.main()`` with ``run_erc.run_erc_check`` replaced by a
        stand-in that records its arguments and answers each arm's report;
        ``klt_report.run_klt_report`` refuses, so an invocation of an entry
        point's own fails the test rather than reaching the stub."""
        reports = {
            (SPEC_REL, "gf180mcu"): _clean(),
            (SPEC_REL, None): _no_deck(),
            (PERTURBED_REL, "gf180mcu"): _phantom(),
        }
        seen = []

        def stand_in(klt, gds, spec, *, deck="unset"):
            seen.append((klt, str(gds), str(spec), deck))
            payload = reports[(str(spec), deck)]
            return klt_report.KltReport(
                json=json.dumps(payload) + "\n", text="ERC text twin\n", payload=payload)

        def no_own_run(cwd, argv, *, ok_codes=(0,)):
            raise AssertionError(f"the entry point ran its own klt erc: {argv}")

        result = self._exercise(entry, argv, behavior=_behavior(), patches=(
            mock.patch.object(run_erc, "run_erc_check", stand_in, create=True),
            mock.patch.object(klt_report, "run_klt_report", no_own_run),
        ))
        result.seen = seen
        return result

    def test_the_runner_grades_what_the_shared_function_returns(self):
        r = self._with_stand_in(run_erc, [str(self.gds)])
        self.assertEqual(r.seen, [(str(self.klt), GDS_REL, SPEC_REL, "gf180mcu")])
        self.assertEqual((r.exit, r.rc), (None, 0))
        self.assertEqual(r.out, RUNNER_SUMMARY)
        self.assertEqual((self.reports_dir("gate_driver_core") / f"{RID}.erc.json").read_text(),
                         json.dumps(_clean()) + "\n")

    def test_the_control_grades_what_the_shared_function_returns(self):
        klt = str(self.klt)
        r = self._with_stand_in(self.control, [])
        self.assertEqual(r.seen, [
            (klt, GDS_REL, SPEC_REL, None),
            (klt, GDS_REL, SPEC_REL, "gf180mcu"),
            (klt, GDS_REL, PERTURBED_REL, "gf180mcu"),
        ])
        self.assertEqual((r.exit, r.rc), (None, 0))
        self.assertEqual(r.out, CONTROL_SUMMARY + OK_LINE)
        self.assertEqual([call[0] for call in r.calls], [[klt, "erc", "--help"]],
                         "only the --deck prerequisite probe reached the binary")
        for arm in ARMS:
            self.assertEqual(self.stored_names(self.arm_bench(arm)), self.arm_names(arm))

    def test_the_shared_function_assembles_the_command_and_owns_the_exits(self):
        """Called directly: the deck is optional, the cwd is the repo root, and
        the accepted exits are exactly 0, 3 and 4."""
        klt, root = str(self.klt), str(self.root)
        base = [klt, "erc", GDS_REL, SPEC_REL]
        gds, spec = Path(GDS_REL), Path(SPEC_REL)
        check = run_erc.run_erc_check
        # Every (spec, deck) answers clean, so the first three cases are about
        # the command alone.
        every = _behavior(no_deck=_arm(_clean()), phantom=_arm(_clean()))
        every["arms"][f"{SPEC_NAME}|other"] = _arm(_clean())
        with contextlib.ExitStack() as stack:
            self.redirect(stack, run_erc, self.runner_paths())
            self.reset_tree(every)
            for kwargs, expected in (
                ({}, base + ["--deck", "gf180mcu"]),
                ({"deck": "other"}, base + ["--deck", "other"]),
                ({"deck": None}, base),
            ):
                with self.subTest(kwargs=kwargs):
                    report = check(klt, gds, spec, **kwargs)
                    self.assertEqual(report.payload, _clean())
                    self.assertEqual(report.text, "ERC text twin\n")
                    self.assertEqual(report.json, json.dumps(_clean()) + "\n")
            self.assertEqual(self.logged_calls(), [
                [[*expected, "--format", leg], root]
                for expected in (base + ["--deck", "gf180mcu"],
                                 base + ["--deck", "other"], base)
                for leg in ("json", "text")
            ])
            for code in (0, 3, 4):
                with self.subTest(accepted=code):
                    self.reset_tree(_behavior(
                        clean=_arm(_clean(), json_rc=code, text_rc=code)))
                    self.assertEqual(check(klt, gds, spec).payload, _clean())
            # 1 and 2 are the documented errors; 5 stands for any other exit.
            for leg in ("json", "text"):
                for code in (1, 2, 5):
                    with self.subTest(rejected=f"{leg} leg, exit {code}"):
                        self.reset_tree(_behavior(
                            clean=_arm(_clean(), **{f"{leg}_rc": code})))
                        out, err = io.StringIO(), io.StringIO()
                        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                            with self.assertRaises(klt_report.KltRunError) as cm:
                                check(klt, gds, spec)
                        self.assertEqual(str(cm.exception), "erc")
                        self.assertIn(
                            f"error: klt erc --format {leg} failed (exit {code})",
                            err.getvalue())
                        other = "text" if leg == "json" else "json"
                        self.assertNotIn(f"--format {other} failed", err.getvalue())


if __name__ == "__main__":
    unittest.main()
