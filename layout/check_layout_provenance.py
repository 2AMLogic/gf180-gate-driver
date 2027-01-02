#!/usr/bin/env python3
"""Freshness gate for ``layout/gate_driver_core.provenance.json`` (issue #463).

The provenance file is the documented-provenance arm of the T1 item-2
attestation (``verification/signoff/layout.generic.json``): it pins the
sha256 of the committed GDS, its source netlist and its generator. Before
#463 nothing re-checked those hashes against the live tree, so the
attestation could go -- and with PR #466's generator edit briefly did go --
stale silently: CI's signoff job pins klt for *grading* only and the grader
hashes the GDS alone. This script anchors the chain to the live tree instead:

1. **Provenance freshness.** Recompute the sha256 of every pinned input
   (``layout``, ``source_netlist``, ``generator``) and compare it with the
   recorded value. Any mismatch fails, naming the artifact that moved and
   the direction to repair it: either the tree changed without a provenance
   refresh, or the tree is not the one attested. Each block must also name
   the one file it exists to pin (``PINNED_INPUTS``): the recorded path is
   compared as text, so a record that points at another file -- or at the
   right one through an absolute path or a ``../`` detour -- fails before
   any hash is read (#2451). Since #528 a fourth arm
   pins the generator's ``layout/common/`` import closure
   (``generator_deps``): after PR #517 the generator's klt argv assembly
   (``common/klt_report.py``) and binary resolution (``common/klt_env.py``)
   live outside the pinned generator file, so those bytes co-determine the
   committed GDS. The closure is *derived* from the live generator's own
   imports rather than trusted from the record, so a generator that gains
   or loses a common import fails here until the provenance record says so.
   The walk itself lives in ``common/import_closure.py`` and is the one the
   generator's writer records through (issue #966): this script re-runs it
   on the live tree and owns the comparisons and diagnostics.
2. **klt drift (advisory).** When a ``klt`` is on ``PATH``, compare the host
   ``klt --version`` with the recorded ``tools.klt_version``. Byte-equality
   against the committed GDS is *not* expected to hold under a different
   klt: 0.9.2 renames generated sub-cells, which rewrites most of the stream
   without touching geometry (#463). Per #470 the host tool moving ahead of
   committed evidence is the normal condition on a shared worker, not an
   error, so this arm prints the drift and its consequence and exits zero.
   It is skipped cleanly when no ``klt`` is available -- CI's signoff runner
   installs klt for grading only and cannot generate layout anyway.

Stdlib-only, like ``verification/signoff/check_tier_report.py``: no klt
generation install, no KLayout, no PDK, so it runs on the PDK-free signoff
runner. It never regenerates the GDS (that is a deliberate re-attestation
decision, out of #463's scope); it only re-hashes what is already committed.
The digest itself is the shared ``sim/harness/netlist_closure.py``
``sha256_file`` (#1444), the form pinned records compare against, rather
than a local copy of the same rule.

Usage (repo root or anywhere beneath it)::

    python3 layout/check_layout_provenance.py
    python3 layout/check_layout_provenance.py --klt /path/to/klt
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "sim"))
sys.path.insert(0, str(Path(__file__).resolve().parent / "common"))

import import_closure  # noqa: E402  (path set above)
from harness import netlist_closure  # noqa: E402  (path set above)

PROVENANCE = REPO_ROOT / "layout" / "gate_driver_core.provenance.json"

# The three files this checker exists to check: provenance block -> the one
# repo-relative path it may name. Keys double as the failure prefix so a
# failing block names itself.
PINNED_INPUTS = {
    "layout": "layout/gate_driver_core.gds",
    "source_netlist": "design/netlist/gate_driver_core.spice",
    "generator": "layout/gen_gate_driver_core.py",
}


class KltVersionError(RuntimeError):
    """``klt --version`` exists but does not run clean."""


def klt_version(binary: str = "klt") -> str | None:
    """Host ``klt --version`` output, or ``None`` when unavailable.

    An absent binary and a failing ``--version`` are both "cannot ask the
    host tool" -- the advisory arm is skipped, never a hard failure.
    """
    resolved = shutil.which(binary)
    if resolved is None:
        return None
    try:
        proc = subprocess.run(
            [resolved, "--version"], capture_output=True, text=True, check=False
        )
    except OSError as exc:
        raise KltVersionError(f"cannot launch {resolved!r}: {exc}") from exc
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip() or f"exit {proc.returncode}"
        raise KltVersionError(f"klt --version did not run clean: {detail}")
    version = proc.stdout.strip()
    return version or None


def pin_failures(key: str, entry: object, rel: str, repo_root: Path) -> list[str]:
    """One recorded pin (``key``) checked against the live file ``rel``.

    ``key`` is a ``PINNED_INPUTS`` block or ``generator_deps[<module>]`` and
    prefixes every failure. Checked in order: the entry exists, its ``path``
    is exactly ``rel``, it records a sha256, the file exists, and the hash
    matches. The path is compared as recorded text -- never resolved -- so
    an absolute path, one outside the repo or one with a redundant ``./``
    step fails the equality check and needs no guard of its own.

    Returns human-readable failure messages (empty = pass).
    """
    if not isinstance(entry, dict):
        return [
            f"{key}: provenance records no pin for {rel} -- an unpinned input; "
            "refresh the record (#463)"
        ]
    recorded = entry.get("sha256")
    if entry.get("path") != rel:
        return [
            f"{key}: provenance names {entry.get('path')!r}, not the pinned file "
            f"{rel!r} -- the record must pin that file by its repo-relative path"
        ]
    if not isinstance(recorded, str) or not recorded:
        return [f"{key}: provenance records no sha256 for {rel}"]
    artifact = repo_root / rel
    if not artifact.is_file():
        return [
            f"{key}: pinned file does not exist: {rel} -- the tree is not the "
            "one the provenance describes"
        ]
    actual = netlist_closure.sha256_file(artifact)
    recorded = recorded.removeprefix("sha256:")
    if actual != recorded:
        return [
            f"{key}: stale pin -- provenance records sha256:{recorded} for {rel} "
            f"but the live file is sha256:{actual}; either {rel} changed without "
            "a provenance refresh (re-derive it, #463) or restore the attested file"
        ]
    return []


def check_generator_deps(
    provenance: dict, repo_root: Path = REPO_ROOT
) -> tuple[list[str], list[str]]:
    """Every ``layout/common/`` module the live generator imports is pinned.

    #528: PR #517 moved the generator's klt invocation into
    ``common/klt_report.py`` (argv assembly, ``cwd``, ``ok_codes``) and its
    binary resolution into ``common/klt_env.py``, so an edit to either could
    change what the generator runs while every recorded hash still matched.
    The pinned set is derived from the live generator's imports and compared
    with the record in both directions, so the gap cannot reopen by a
    hand-listed record quietly going small. The walk starts from the real
    generator (``PINNED_INPUTS``), never from the recorded path, so a record
    that names another file cannot shrink the closure: the wrong path fails
    the generator pin and every live import is still checked here.

    Returns ``(failures, closure_module_names)`` -- the second element feeds
    the anchor line so a pass names what was checked.
    """
    generator = repo_root / PINNED_INPUTS["generator"]
    if not generator.is_file():
        # The generator pin above already named it; there is nothing to walk.
        return [], []

    live = import_closure.common_import_closure(generator)
    failures: list[str] = []
    recorded = provenance.get("generator_deps")
    if recorded is None:
        recorded = []
    elif not isinstance(recorded, list):
        return ["generator_deps: records a non-list generator_deps block"], list(live)

    pinned: dict[str, dict] = {}
    for i, entry in enumerate(recorded):
        if isinstance(entry, dict) and isinstance(entry.get("module"), str) and entry["module"]:
            pinned[entry["module"]] = entry
        else:
            failures.append(f"generator_deps[{i}]: entry names no module")
    for module, path in live.items():
        failures += pin_failures(
            f"generator_deps[{module}]",
            pinned.get(module),
            path.relative_to(repo_root).as_posix(),
            repo_root,
        )
    for module in sorted(set(pinned) - set(live)):
        failures.append(
            f"generator_deps[{module}]: stale pin -- records "
            f"{pinned[module].get('path')!r} but the live generator's layout/common/ "
            "import closure does not include it (the import was removed, or the module "
            "file is gone); refresh the record"
        )
    return failures, list(live)


def klt_version_lines(provenance: dict, host_version: str | None) -> list[str]:
    """Report lines comparing the host klt with the recorded build (advisory)."""
    if host_version is None:
        return ["klt version    : no klt on PATH -- version-drift advisory arm skipped (not a failure)"]
    recorded = (provenance.get("tools") or {}).get("klt_version")
    if not isinstance(recorded, str) or not recorded:
        return [f"klt version    : {host_version} (no recorded klt_version to compare)"]
    if host_version == recorded:
        return [f"klt version    : {host_version} matches the recorded build"]
    return [
        f"klt version    : {host_version}",
        (
            f"ADVISORY: klt drift -- provenance records '{recorded}' (the build that "
            f"generated the committed GDS) but the host runs '{host_version}'. "
            f"Byte-equality against the committed gate_driver_core.gds is NOT expected "
            f"to hold under a different klt build (0.9.2 renames generated sub-cells, "
            f"issue #463); the pinned-input hashes above are unaffected. This arm is "
            f"advisory by design (#470): the host tool moving ahead of committed "
            f"evidence is the normal condition, not an error."
        ),
    ]


def run_check(
    provenance_path: Path = PROVENANCE,
    repo_root: Path = REPO_ROOT,
    klt: str = "klt",
    klt_runner=klt_version,
) -> tuple[int, str]:
    """Run both arms against ``provenance_path``; returns ``(exit_code, output)``.

    ``klt_runner`` is injectable so the tests can exercise absent, matching,
    drifted and failing klt binaries without one on ``PATH``.
    """
    lines: list[str] = []
    try:
        provenance = json.loads(provenance_path.read_text(encoding="utf-8"))
        if not isinstance(provenance, dict):
            raise ValueError("top-level JSON value is not an object")
    except (OSError, ValueError) as exc:
        return 1, f"FAIL: cannot read provenance {provenance_path}: {exc}\n"

    failures: list[str] = []
    for block, rel in PINNED_INPUTS.items():
        failures += pin_failures(block, provenance.get(block), rel, repo_root)
    dep_failures, dep_names = check_generator_deps(provenance, repo_root=repo_root)
    failures += dep_failures
    dep_note = (
        f" + {len(dep_names)} generator_deps module(s) ({', '.join(dep_names)})"
        if dep_names
        else " + 0 generator_deps module(s)"
    )
    lines.append(
        f"pin anchor     : {len(PINNED_INPUTS)} pinned input(s) checked "
        f"({', '.join(PINNED_INPUTS)}){dep_note}"
    )

    try:
        host_version = klt_runner(klt)
    except KltVersionError as exc:
        lines.append(f"klt version    : skipped ({exc}) -- advisory arm only")
    else:
        lines.extend(klt_version_lines(provenance, host_version))

    if failures:
        for failure in failures:
            lines.append(f"FAIL: {failure}")
        return 1, "\n".join(lines) + "\n"
    lines.append(f"PASS: {provenance_path.name} pins match the live tree")
    return 0, "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--klt", default="klt", help="klt binary for the advisory version arm (default: PATH)")
    args = parser.parse_args()
    code, output = run_check(klt=args.klt)
    print(output, end="")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
