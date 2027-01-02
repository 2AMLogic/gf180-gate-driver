"""The sandbox a ``layout/`` runner suite drives an entry point's ``main()`` in.

Used by ``layout/drc/test_run_drc.py``, ``layout/erc/test_run_erc.py``,
``layout/lvs/test_run_lvs.py`` and ``layout/lvs/test_run_pex_extract.py``;
``layout/common/test_signoff_store.py`` borrows only :func:`put_over`. Stdlib only, and no ``klt``: a Python
stub on disk plays the binary, so an entry point's real ``subprocess.run``
path, its ``klt_report`` exit checks and the real ``signoff_store`` staging
and envelope placement all execute. Only ``klt artifact put`` is emulated, by
the ``fake_klt`` the sim writer's tests use.

One seam is stood in for, in one place (:meth:`EntryPointSandbox.exercise`):
``klt_env.require_klt``, ``signoff_store.preflight_or_exit``,
``signoff_store.new_record_id`` and the ``signoff_store.es`` writer.

A suite brings what is its own: the tool-specific tail of the stub and the
``behavior.json`` that answers it, the module constants to redirect into the
temp tree, and whatever it reads back from a run beyond what ``exercise``
returns.

Not a ``test_*.py`` module: ``scripts/run_tests.py`` runs every one of those
as a suite, and this holds no test of its own.
"""

from __future__ import annotations

import contextlib
import functools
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
sys.path.insert(0, str(REPO_ROOT / "sim"))

import klt_env  # noqa: E402  (beside this module)
import signoff_store  # noqa: E402  (beside this module)
from test_evidence_store import fake_klt  # noqa: E402  (path set above)

#: A fixed record id, so the staged names and the summary lines are literals.
RID = "20260101-000000-abc1234"

GDS_REL = "layout/gate_driver_core.gds"

#: How every stub ``klt`` starts: it logs the invocation and its cwd to
#: ``calls.log`` beside it, then loads ``behavior.json`` from the same
#: directory. A suite appends the branches that answer its own tool from
#: ``argv`` and ``behavior``.
STUB_PREAMBLE = f"""\
#!{sys.executable}
import json, os, sys

argv = sys.argv[1:]
here = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(here, "calls.log"), "a") as log:
    log.write(json.dumps([sys.argv, os.getcwd()]) + "\\n")
behavior = json.load(open(os.path.join(here, "behavior.json")))
"""

#: The real writer behind ``signoff_store.es.put_files``, captured once so a
#: fake ``put`` can run it with ``klt artifact put`` emulated.
REAL_PUT_FILES = signoff_store.es.put_files


def load(relpath: str):
    """Import a ``layout/`` entry point by path (it is a script, not a module)."""
    path = REPO_ROOT / relpath
    spec = importlib.util.spec_from_file_location(path.stem, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def put_over(run):
    """A stand-in for ``evidence_store.put_files``: the real writer, with
    ``run`` playing ``klt artifact put``."""
    return functools.partial(REAL_PUT_FILES, run=run)


class EntryPointSandbox(unittest.TestCase):
    """A temp repo tree holding an empty GDS and a stub ``klt``.

    A suite subclasses this, sets ``STUB`` and extends ``setUp`` with the
    inputs its entry points read.
    """

    #: The stub installed as the tree's ``bin/klt``: ``STUB_PREAMBLE`` plus
    #: the suite's own tail.
    STUB: str

    #: The committed-report root the suite's entry points are redirected to,
    #: repo-relative.
    REPORTS_REL: str

    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name).resolve()
        self.gds = self.root / GDS_REL
        self.gds.parent.mkdir(parents=True)
        self.gds.write_bytes(b"")
        self.klt = self.root / "bin" / "klt"
        self.klt.parent.mkdir()
        self.klt.write_text(self.STUB)
        self.klt.chmod(0o755)
        self.calls_log = self.klt.parent / "calls.log"

    def stage(self, bench: str) -> Path:
        return self.root / signoff_store.STAGE_ROOT / bench / RID

    def staged_names(self, bench: str) -> list[str]:
        """The file names in a bench's stage dir (none when it was never made)."""
        stage = self.stage(bench)
        return sorted(p.name for p in stage.iterdir()) if stage.exists() else []

    def reports_dir(self, name: str) -> Path:
        return self.root / self.REPORTS_REL / name

    def manifest(self, bench: str) -> Path:
        return signoff_store.es.manifest_path(self.root, bench, RID)

    def stored_names(self, bench: str) -> list[str]:
        manifest = json.loads(self.manifest(bench).read_text())
        return [entry["name"] for entry in manifest["entries"]]

    def logged_calls(self) -> list:
        """Every stub invocation since the last reset, as ``[argv, cwd]``."""
        if not self.calls_log.exists():
            return []
        return [json.loads(line) for line in self.calls_log.read_text().splitlines()]

    def redirect(self, stack: contextlib.ExitStack, module, paths: dict) -> None:
        """Point ``module``'s path constants into the temp tree for the stack's span."""
        for name, value in paths.items():
            stack.enter_context(mock.patch.object(module, name, value))

    def reset_tree(self, behavior: dict) -> None:
        """Answer the stub from ``behavior``; drop the previous run's outputs."""
        self.klt.parent.joinpath("behavior.json").write_text(json.dumps(behavior))
        for leftover in ("manifests", "layout/build", self.REPORTS_REL):
            shutil.rmtree(self.root / leftover, ignore_errors=True)
        self.calls_log.unlink(missing_ok=True)

    def store_put(self, result: SimpleNamespace, *, store_fail=None):
        """The ``put`` a run stores through: :func:`put_over` the ``fake_klt``
        that fills ``result.store``. ``store_fail`` makes every put fail."""
        return put_over(fake_klt(result.store, fail=store_fail))

    def exercise(self, entry, argv, *, behavior, redirects=(), patches=(),
                 store_fail=None, preflight_fail=False) -> SimpleNamespace:
        """Call ``entry.main()`` with ``argv`` after the script name.

        ``behavior`` is the stub's answers. ``redirects`` are ``(module,
        paths)`` pairs for :meth:`redirect`; ``patches`` are the caller's own
        context managers, entered on the same stack once the sandbox's are in
        force, so they span the call and are undone with the rest.
        ``store_fail`` makes every ``klt artifact put`` fail;
        ``preflight_fail`` makes the store preflight refuse.

        Returns ``rc`` (``None`` when a ``SystemExit`` escaped, whose code is
        in ``exit``), the captured ``out`` / ``err``, the ``--klt``
        ``overrides`` the resolver was asked for, the stub's logged ``calls``
        and the fake store's ``store``.
        """
        self.reset_tree(behavior)
        result = SimpleNamespace(
            rc=None, exit=None, out=None, err=None, overrides=[], calls=[], store={})

        def fake_require_klt(override=None):
            result.overrides.append(override)
            return override or str(self.klt)

        def fake_preflight(repo_root):
            self.assertEqual(repo_root, self.root, "preflight of another tree's store")
            if preflight_fail:
                raise SystemExit(signoff_store.EXIT_NOT_STORED)

        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.object(sys, "argv", ["entry", *argv]))
            stack.enter_context(mock.patch.object(klt_env, "require_klt", fake_require_klt))
            stack.enter_context(mock.patch.object(
                signoff_store, "preflight_or_exit", fake_preflight))
            stack.enter_context(mock.patch.object(
                signoff_store, "new_record_id", lambda root, bench, reports_dir: RID))
            stack.enter_context(mock.patch.object(
                signoff_store.es, "put_files", self.store_put(result, store_fail=store_fail)))
            for module, paths in redirects:
                self.redirect(stack, module, paths)
            for patch in patches:
                stack.enter_context(patch)
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                try:
                    result.rc = entry.main()
                except SystemExit as exc:
                    result.exit = exc.code
        result.out, result.err = out.getvalue(), err.getvalue()
        result.calls = self.logged_calls()
        return result

    def assert_not_stored(self, result: SimpleNamespace, *, preflight: bool = False) -> None:
        """Check a broker failure or a preflight refusal before any tool ran."""
        self.assertEqual((result.rc, result.exit), (None, signoff_store.EXIT_NOT_STORED))
        self.assertEqual(result.out, "", "a summary names paths that were never stored")
        if preflight:
            self.assertEqual(result.calls, [])
        else:
            self.assertIn("SIGNOFF OUTPUT NOT STORED -- nothing committed (fail closed)",
                          result.err)
