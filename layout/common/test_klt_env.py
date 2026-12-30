#!/usr/bin/env python3
"""Unit tests for ``klt_env.require_klt`` and the runners' ``--klt`` plumbing.

Stdlib-only, no ``klt``, no PDK: pins the two resolver contracts every
report runner depends on (an explicit override wins even when nothing named
``klt`` is on ``PATH``; a missing ``klt`` prints the install hint and exits
1 -- the prerequisite-failure exit code the runners document), and the
argparse plumbing that feeds it in ``run_lvs.py``, ``run_pex_extract.py``,
``run_drc.py`` (issue #486) and ``run_erc.py`` (issue #647).

The runner tests use ``build_parser()`` directly (the seam the flag is
threaded through), so they prove the flag *reaches the resolver argument*
without running ``klt``: omitting ``--klt`` parses to ``None`` (today's
PATH-resolved behavior, unchanged), passing it lands in ``args.klt``
verbatim.
"""

from __future__ import annotations

import contextlib
import io
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import klt_env  # noqa: E402  (path set above)

_REPO_ROOT = Path(__file__).resolve().parents[2]

# The runners are plain scripts, not a package: put each of their
# directories on sys.path (as the scripts themselves do for layout/common)
# and import the modules under their file names.
for _sub in ("lvs", "drc", "erc"):
    sys.path.insert(0, str(_REPO_ROOT / "layout" / _sub))

import run_drc  # noqa: E402  (paths set above)
import run_erc  # noqa: E402
import run_lvs  # noqa: E402
import run_pex_extract  # noqa: E402


def _klt_help(parser) -> str:
    """The help string of a parser's ``--klt`` argument (fails if absent)."""
    for action in parser._actions:
        if action.dest == "klt":
            return action.help
    raise AssertionError("parser has no --klt argument")


class RequireKltTest(unittest.TestCase):
    """The resolver contract in klt_env.require_klt()."""

    def setUp(self) -> None:
        self._old_path = os.environ.get("PATH")
        self._empty = tempfile.mkdtemp(prefix="klt-env-test-empty-")
        # A PATH with nothing named `klt` on it, so which() returns None
        # deterministically regardless of the host's real install.
        os.environ["PATH"] = self._empty
        self.addCleanup(self._restore_path)

    def _restore_path(self) -> None:
        if self._old_path is None:
            os.environ.pop("PATH", None)
        else:
            os.environ["PATH"] = self._old_path

    def test_override_wins_without_path(self):
        # The contract --klt depends on: an explicit override is returned
        # as-is (not existence-checked), even with no klt on PATH at all.
        self.assertEqual(klt_env.require_klt("/x/klt"), "/x/klt")

    def test_missing_klt_prints_hint_and_exits_1(self):
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            with self.assertRaises(SystemExit) as cm:
                klt_env.require_klt()
        self.assertEqual(cm.exception.code, 1)
        message = stderr.getvalue()
        self.assertIn("'klt' not found on PATH", message)
        # The hint must keep pointing at the pinned-install guidance --
        # an unpinned install can silently change the deck (layout/README.md).
        self.assertIn("Reproducibility: pin the klt install", message)

    def test_klt_on_path_is_returned(self):
        bindir = tempfile.mkdtemp(prefix="klt-env-test-bin-")
        stub = Path(bindir, "klt")
        stub.write_text("#!/bin/sh\n")
        stub.chmod(stub.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        os.environ["PATH"] = bindir
        self.assertEqual(klt_env.require_klt(), str(stub))


class RunnerKltPlumbingTest(unittest.TestCase):
    """--klt reaches require_klt's override argument in all four runners."""

    RUNNERS = (run_lvs, run_pex_extract, run_drc, run_erc)

    def test_flag_reaches_parser(self):
        for runner in self.RUNNERS:
            with self.subTest(runner=runner.__name__):
                args = runner.build_parser().parse_args(["x.gds", "--klt", "/x/klt"])
                self.assertEqual(args.klt, "/x/klt")

    def test_flag_optional(self):
        for runner in self.RUNNERS:
            with self.subTest(runner=runner.__name__):
                self.assertIsNone(runner.build_parser().parse_args(["x.gds"]).klt)

    def test_help_text_matches_run_erc(self):
        # run_erc.py is the pre-existing holder of the help text; read it
        # from its parser so a change there moves every runner's expectation.
        reference = _klt_help(run_erc.build_parser())
        for runner in self.RUNNERS:
            if runner is run_erc:
                continue
            with self.subTest(runner=runner.__name__):
                self.assertEqual(
                    _klt_help(runner.build_parser()),
                    reference,
                    f"{runner.__name__}'s --klt help drifted",
                )


if __name__ == "__main__":
    unittest.main()
