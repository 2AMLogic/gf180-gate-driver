#!/usr/bin/env python3
"""Issue #969: the post-layout RC runner asks ``klt`` for the report alone.

``layout/lvs/run_pex_extract.py`` used to name a SPICE output on every run
(``-o <stage>/<rid>.pex-extract.spice``) only to delete it before the store:
``mk_extracted_dut.py`` builds the simulatable DUT from the JSON report, so
the raw klt deck was never evidence. The runner now passes ``--no-netlist``
instead, which makes ``klt`` report ``netlist_path`` / ``netlist_sha256`` /
``netlist_normalized_sha256`` as ``null`` and refuse ``-o`` beside the flag.

The one exception is the batch backend. ``klt``'s batch collector writes the
netlist named by ``-o`` only after checking it against the runner's
``netlist_sha256``, and collects nothing under ``--no-netlist``. The runner
passes no ``--backend``, so ``$KLT_EXTRACT_BACKEND`` is the only way its
invocation reaches that collector -- and a run so routed keeps naming the
SPICE file, omits the flag and stores the collected deck with the report.

Pinned here behind ``main()``:

* a local run passes ``--no-netlist``, names no output, and stages and
  stores the JSON report alone under its unchanged ``<rid>.pex-extract.json``
  name;
* ``$KLT_EXTRACT_BACKEND`` selects the arm with the parsing ``klt`` applies
  (stripped; anything but ``batch`` is local), so neither can route the one
  invocation differently;
* a batch-routed run passes ``-o`` and not ``--no-netlist``, and stores the
  collected deck next to the report;
* a rejected tool exit, a failed store or a failed preflight cannot make the
  runner report success.

Stdlib only, and no ``klt``: a Python stub on disk plays the binary -- it
writes the deck to ``-o`` when one is named and, like the real ``klt
extract``, refuses ``--no-netlist`` beside ``-o`` -- so the real
``subprocess.run`` path, the ``klt_report`` exit check and the real
``signoff_store`` staging all execute. Only ``klt artifact put`` is emulated,
by the same ``fake_klt`` ``layout/lvs/test_run_lvs.py`` and
``layout/common/test_signoff_store.py`` use. The entry point's ``REPO_ROOT``
and path constants are redirected into a temp dir, so nothing is written into
the tree and this runs on the PDK-free CI runner. The temp tree, the stub's
preamble and the stand-ins around ``main()`` are
``layout/common/entry_point_sandbox.py``'s, shared with the ERC and LVS
runner suites.
"""

from __future__ import annotations

import json
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "layout" / "common"))
sys.path.insert(0, str(REPO_ROOT / "layout" / "lvs"))

import entry_point_sandbox as sandbox  # noqa: E402  (path set above)
import run_pex_extract  # noqa: E402
import signoff_store  # noqa: E402
from entry_point_sandbox import RID  # noqa: E402

BENCH = "layout-pex-gate_driver_core"
REPORTS = "layout/lvs/reports/gate_driver_core"
SPICE = f"{RID}.pex-extract.spice"
BACKEND_ENV = "KLT_EXTRACT_BACKEND"

EXTRACT = {
    "status": "extracted",
    "device_count": 2044,
    "netlist_path": None,
    "netlist_sha256": None,
    "netlist_normalized_sha256": None,
}

SUMMARY = (
    f"record id : {RID}\n"
    "block     : gate_driver_core\n"
    f"staged    : layout/build/evidence/{BENCH}/{RID}/{RID}.pex-extract.json\n"
    f"manifest  : manifests/artifacts/{BENCH}-{RID}.manifest.json\n"
)

KLT_STUB = sandbox.STUB_PREAMBLE + """\
if argv[0] == "extract" and "--format" in argv:
    if "--no-netlist" in argv and "-o" in argv:
        sys.stderr.write("klt: --no-netlist cannot be combined with -o/--output\\n")
        sys.exit(1)
    if "-o" in argv:
        with open(argv[argv.index("-o") + 1], "w") as out:
            out.write("raw klt deck\\n")
    print(json.dumps(behavior["extract"]))
    sys.stderr.write(behavior["err"])
    sys.exit(behavior["rc"])
sys.exit(97)
"""


class EntryPoint(sandbox.EntryPointSandbox):
    """``run_pex_extract.py`` on a temp repo tree: a stub ``klt`` and a fake put."""

    STUB = KLT_STUB
    REPORTS_REL = "layout/lvs/reports"
    DEFAULT_BENCH = BENCH

    def run_runner(self, argv=None, *, rc=0, backend="unset", bench=BENCH,
                   **kwargs) -> SimpleNamespace:
        """Call ``main()`` with ``argv`` after the script name.

        ``rc`` is the stub's ``klt extract`` exit code. ``backend`` is what
        ``$KLT_EXTRACT_BACKEND`` holds during the run (``"unset"`` removes
        it). ``bench`` is the stage read back afterwards. The other keywords
        are the sandbox's ``exercise``'s: ``store_fail`` and
        ``preflight_fail``. To what that returns this adds, read back from
        the stage once the run is over, ``stage`` and ``stage_files``.
        """
        paths = {"REPO_ROOT": self.root, "REPORTS_ROOT": self.root / self.REPORTS_REL}
        with mock.patch.dict(os.environ):
            if backend == "unset":
                os.environ.pop(BACKEND_ENV, None)
            else:
                os.environ[BACKEND_ENV] = backend
            result = self.exercise(
                run_pex_extract, argv or [str(self.gds)],
                redirects=[(run_pex_extract, paths)],
                behavior={
                    "extract": EXTRACT, "rc": rc,
                    "err": "" if rc == 0 else "klt: extraction crashed\n",
                }, **kwargs)
        result.stage = self.stage(bench)
        result.stage_files = self.staged_names(bench)
        return result


class ReportOnlyRunTest(EntryPoint):
    """The ordinary (local) run: the report, and nothing else."""

    def test_asks_for_the_report_alone_and_stores_only_it(self):
        r = self.run_runner()
        self.assertEqual((r.exit, r.rc), (None, 0))
        self.assertEqual(r.out, SUMMARY)
        self.assertEqual(r.overrides, [None])
        self.assertEqual(r.calls, [[[
            str(self.klt), "extract", "layout/gate_driver_core.gds",
            "--deck", "gf180mcu", "--top", "gate_driver_core",
            "--parasitics", "--format", "json", "--no-netlist",
        ], str(self.root)]])

        json_path = r.stage / f"{RID}.pex-extract.json"
        self.assertEqual(json_path.read_text(), json.dumps(EXTRACT) + "\n")
        self.assertEqual(r.stage_files, [f"{RID}.pex-extract.json"])
        self.assertEqual(list(r.stage.glob("*.spice")), [])
        self.assertEqual(self.stored_names(), [f"{REPORTS}/{RID}.pex-extract.json"])
        self.assertEqual(len(r.store), 1)
        self.assertFalse((self.root / "layout" / "lvs" / "reports").exists())


class BackendEnvTest(EntryPoint):
    """``$KLT_EXTRACT_BACKEND`` picks the arm, read as ``klt`` reads it.

    The variable's name is a literal here rather than a constant read back
    from the runner, so the test pins that the runner consults the variable
    ``klt`` does.
    """

    def test_backend_env_routes_like_klt(self):
        for backend, arm in (("unset", "local"), ("", "local"), ("  ", "local"),
                             ("local", "local"), (" local ", "local"),
                             ("batch", "batch"), (" batch ", "batch")):
            with self.subTest(backend=backend):
                r = self.run_runner(backend=backend)
                self.assertEqual((r.exit, r.rc), (None, 0))
                self.assertEqual("--no-netlist" in r.calls[0][0], arm == "local")
                self.assertEqual("-o" in r.calls[0][0], arm == "batch")
                self.assertEqual(r.stage_files, [f"{RID}.pex-extract.json"] + (
                    [SPICE] if arm == "batch" else []))


class BatchRoutedRunTest(EntryPoint):
    """A run the host routes to the batch collector: the deck is kept."""

    def test_names_the_spice_omits_the_flag_and_stores_the_collected_deck(self):
        r = self.run_runner(backend="batch")
        self.assertEqual((r.exit, r.rc), (None, 0))
        self.assertEqual(r.out, SUMMARY)
        self.assertEqual(r.calls, [[[
            str(self.klt), "extract", "layout/gate_driver_core.gds",
            "--deck", "gf180mcu", "--top", "gate_driver_core",
            "--parasitics", "--format", "json",
            "-o", str(self.stage() / SPICE),
        ], str(self.root)]])

        self.assertEqual(r.stage_files, [f"{RID}.pex-extract.json", SPICE])
        self.assertEqual((r.stage / SPICE).read_text(), "raw klt deck\n")
        self.assertEqual((r.stage / f"{RID}.pex-extract.json").read_text(),
                         json.dumps(EXTRACT) + "\n")
        self.assertEqual(self.stored_names(), [
            f"{REPORTS}/{RID}.pex-extract.json", f"{REPORTS}/{SPICE}",
        ])
        self.assertEqual(len(r.store), 2)


class FlagsTest(EntryPoint):
    """The CLI flags reach the extraction, the resolver and the store."""

    def test_flags_reach_the_extraction_and_the_store(self):
        pinned = self.root / "bin" / "pinned-klt"
        pinned.write_text(KLT_STUB)
        pinned.chmod(0o755)
        r = self.run_runner([str(self.gds), "--block", "cpu", "--deck", "other",
                             "--top", "u_core", "--klt", str(pinned)],
                            bench="layout-pex-cpu")
        self.assertEqual((r.exit, r.rc), (None, 0))
        self.assertEqual(r.overrides, [str(pinned)])
        self.assertEqual(r.calls, [[[
            str(pinned), "extract", "layout/gate_driver_core.gds",
            "--deck", "other", "--top", "u_core",
            "--parasitics", "--format", "json", "--no-netlist",
        ], str(self.root)]])
        self.assertEqual(r.stage_files, [f"{RID}.pex-extract.json"])
        self.assertEqual(self.stored_names("layout-pex-cpu"),
                         [f"layout/lvs/reports/cpu/{RID}.pex-extract.json"])
        self.assertIn("block     : cpu\n", r.out)
        self.assertIn(f"staged    : layout/build/evidence/layout-pex-cpu/{RID}/"
                      f"{RID}.pex-extract.json\n", r.out)
        self.assertIn(f"manifest  : manifests/artifacts/layout-pex-cpu-{RID}"
                      ".manifest.json\n", r.out)


class FailClosedTest(EntryPoint):
    """No failure path can leave a stored report or a success summary."""

    def test_rejected_tool_exit_fails_without_storing(self):
        """A failed extraction leaves no report and no success summary.

        ``klt_report`` echoes the failed run's own stdout block before its
        error line (issue #472), so the guard is on the summary rather than
        on an empty stdout -- the contract ``test_run_lvs.py`` pins too.
        """
        for code in (1, 2):
            with self.subTest(code=code):
                r = self.run_runner(rc=code)
                self.assertEqual((r.exit, r.rc), (None, 1))
                self.assertNotIn("record id", r.out)
                self.assertIn(f"error: klt extract failed (exit {code})", r.err)
                self.assertIn("klt: extraction crashed", r.err)
                self.assertEqual(r.store, {})
                self.assertFalse(self.manifest().exists())
                self.assertEqual(r.stage_files, [])

    def test_store_failure_fails_closed_before_any_summary(self):
        r = self.run_runner(store_fail="broker_unreachable")
        self.assertEqual((r.rc, r.exit), (None, signoff_store.EXIT_NOT_STORED))
        self.assertEqual(r.out, "")
        self.assertIn("SIGNOFF OUTPUT NOT STORED -- nothing committed (fail closed)",
                      r.err)
        self.assertFalse(self.manifest().exists())
        self.assertIn(f"{RID}.pex-extract.json", r.stage_files, "staged bytes are kept")

    def test_preflight_failure_runs_nothing(self):
        r = self.run_runner(preflight_fail=True)
        self.assertEqual((r.rc, r.exit), (None, signoff_store.EXIT_NOT_STORED))
        self.assertEqual(r.calls, [])
        self.assertEqual(r.out, "")


class ExtractArgvTest(unittest.TestCase):
    """The command builder's two arms, with no subprocess involved."""

    RAW = Path("stage") / SPICE
    HEAD = ["klt", "extract", "layout/x.gds", "--deck", "gf180mcu", "--top", "x",
            "--parasitics", "--format", "json"]

    def build(self):
        return run_pex_extract.build_extract_argv(
            "klt", Path("layout/x.gds"), deck="gf180mcu", top="x", spice_path=self.RAW)

    def test_report_only_arm_names_no_output(self):
        with mock.patch.dict(os.environ):
            os.environ.pop(BACKEND_ENV, None)
            self.assertEqual(self.build(), [*self.HEAD, "--no-netlist"])

    def test_batch_arm_names_the_spice_and_omits_the_flag(self):
        with mock.patch.dict(os.environ, {BACKEND_ENV: "batch"}):
            argv = self.build()
        self.assertEqual(argv, [*self.HEAD, "-o", str(self.RAW)])
        self.assertNotIn("--no-netlist", argv)


if __name__ == "__main__":
    unittest.main()
