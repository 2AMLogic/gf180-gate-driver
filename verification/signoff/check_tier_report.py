#!/usr/bin/env python3
"""Freshness gate for the committed ``klt signoff`` block manifest.

``verification/signoff/manifest.json`` (issue #239) declares this block's
``kind`` and, per T1 item, the evidence envelope that backs it, each pinned to
the ``content_hash`` of the artifact the check actually ran against.
``klt signoff --manifest`` alone cannot catch a *file-backed* citation going
stale: it compares the manifest's pin against the envelope's own recorded
``provenance.input.content_hash`` -- two committed values that agree even
after the cited artifact has since changed. This script anchors the chain to
the live tree instead, in two passes:

1. **Pin anchor.** For every manifest citation, re-resolve which committed
   artifact the pin refers to (per envelope kind -- see ``INPUT_PATH_FIELDS``)
   and recompute its sha256. For PEX reports, also verify each testbench's
   request, SPICE body and schematic DUT against their recorded digests.
   A manifest citing a changed artifact or missing its evidence object
   fails this pass.
2. **Report reproducibility.** Re-run ``klt signoff --manifest ... --format
   json`` and compare the fresh grading against the committed
   ``tier-report.json``. Any drift -- an envelope edited, a pin changed, a
   klt release whose bundled tiers doc grades differently -- fails here,
   reported as a bounded unified diff of both reports serialized as
   indented, sorted JSON.

Artifact-bound generic envelopes (T1 items 1, 2, 9, 10; klayout-tools#2843)
are anchored through their *declared* ``provenance.input.path`` -- a string
resolved beside the envelope, or a ``{"path", "scope": "repo"}`` object
resolved from the repo root -- never through ``source``. A malformed declared
path is a failure, not a fallback. Only an envelope that declares no
``provenance.input.path`` at all (item 8's legacy form) falls back to
``source``. Inventory artifacts (``*.inventory.md``) additionally have every
``path`` + ``sha256:`` pair they list re-hashed against the live tree.
Item 10's binding is the ``klt signoff --attest`` inventory
(``repo-hygiene.attest.json``, issue #511): not a ``.inventory.md``, so its
entries are deliberately not re-hashed by this script -- the grader
re-hashes them during the fresh render (raw bytes for plain entries, the
canonical YAML parse ``sha256-canonical-yaml-v1`` for the ``ci.yml``
entry), which is what keeps a comment-only CI edit green with no chain
edit while a gate change inside ``jobs.signoff`` still fails.
Since issue #1446 that envelope is in klayout-tools' per-file records
format (``kind: "generic-records"``, klayout-tools#5945): the manifest pin
is still the inventory's hash, and the per-file hashes live in the sibling
``repo-hygiene.generic.records`` the envelope references -- one JSON line
per covered file, so two PRs that renew different files merge line by line
instead of colliding on one envelope. Pass 1 anchors the inventory through
the declared path as for any ``generic`` envelope, requires that path (the
records kind is machine-produced and never falls back to ``source``), and
checks the ``records`` reference names an existing in-repo file; the
records lines themselves are the grader's to re-hash during the fresh
render, exactly as the classic envelope's pins were.

Exit code ``3`` from the re-run is *success*: ``klt signoff`` renders
``tier: null`` whenever at least one T1 item is honestly ``unmet``, which is
this block's real state and the whole point of the manifest (#239: a
near-all-``unmet`` manifest is the honest machine-readable statement of the
gap, not a failure to grade). Exit ``0`` is the same success once the block
reaches T1. Only exit ``1``/``2`` (bad manifest, unreadable evidence) or a
compare mismatch fails CI.

Stdlib-only, like everything in this repo. CI installs klt from the pinned
source commit in `.github/workflows/ci.yml` (the PyPI 0.5.0 wheel predates
the eleventh tiers item and the report schema this record uses):
``klt signoff`` reads JSON envelopes and parses the bundled tiers doc, it
never touches the klayout module or a PDK. The one import from outside this
directory is the stdlib-only ``sim/harness/netlist_closure.py``, which holds
the repo-scoped netlist-closure selection and live-file hashing this checker
shares with the cold-lockout report (issue #887).

Usage (repo root or anywhere beneath it)::

    python3 verification/signoff/check_tier_report.py
    python3 verification/signoff/check_tier_report.py --klt /path/to/klt
"""

from __future__ import annotations

import argparse
import difflib
import json
import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SIGNOFF_DIR = Path(__file__).resolve().parent
MANIFEST = SIGNOFF_DIR / "manifest.json"
TIER_REPORT = SIGNOFF_DIR / "tier-report.json"

sys.path.insert(0, str(REPO_ROOT / "sim"))
from harness import netlist_closure  # noqa: E402

# Which envelope field names the artifact a citation's ``content_hash`` pins,
# and how that field resolves. Keys are resolved by :func:`envelope_kind` from
# the envelope's own shape -- never trusted from the manifest -- so a manifest
# that swaps an envelope for another kind fails loudly below instead of being
# anchored against the wrong file. Extend this table before citing a new kind
# (``sim``/``yield``/``pex`` today) in the manifest; an unmapped kind is a
# check failure, not a skip.
INPUT_PATH_FIELDS = {
    "drc": ("file", "repo_root"),  # emitted with cwd = repo root (run_drc.py)
    "lvs": ("layout", "envelope_dir"),  # request-relative (run_lvs.py's request builder)
    "extract": ("file", "repo_root"),  # emitted with cwd = repo root (run_lvs.py step 2)
    "generic": ("source", "repo_root"),
    "generic-records": ("source", "repo_root"),  # --attest --records judgment envelope; pinned like `generic` (issue #1446)
    "erc": ("file", "repo_root"),  # emitted with cwd = repo root (run_erc.py)
    "sim": ("netlist", "repo_root"),  # {"path", "scope": "repo"} body netlist (issue #367)
    "yield": ("samples", "envelope_dir"),  # `klt yield` run with cwd = the report's directory (issue #368)
    "pex": ("layout", "repo_root"),  # {"path", "scope": "repo"} extracted GDS (issue #369)
}

RENDER_EXIT_CODES = (0, 3)

DIFF_MAX_LINES = 60


def sha256_file(path: Path) -> str:
    """Streamed digest in the ``sha256:<hex>`` form manifest pins and inventory listings carry."""
    return "sha256:" + netlist_closure.sha256_file(path)


def envelope_kind(envelope: dict) -> str | None:
    """Kind of a ``klt`` JSON envelope from its own discriminating shape.

    The shapes the manifest may cite today; mirrors
    ``docs/cli/signoff.md``'s "Envelope validation" table, restricted to what
    ``INPUT_PATH_FIELDS`` can anchor. ``generic-records`` is the judgment
    envelope ``klt signoff --attest --records`` emits (issue #1446): the
    classic ``generic`` shape with its per-file pins moved to a sibling
    ``.records`` file, so it is told apart by ``kind`` alone.
    """
    kind = envelope.get("kind")
    if kind == "generic":
        return "generic"
    if kind == "generic-records":
        return "generic-records"
    if "violations" in envelope:
        return "drc"
    if "mismatches" in envelope:
        return "lvs"
    if "device_count" in envelope:
        return "extract"
    if "erc_findings" in envelope:
        return "erc"
    if "corner_count" in envelope and "measurements" in envelope and "environment" in envelope:
        return "sim"
    if "samples" in envelope and "measurement_count" in envelope:
        return "yield"
    if "delta" in envelope and "body_bias" in envelope and "testbenches" in envelope:
        return "pex"
    return None


def check_netlist_closure(
    envelope: dict, repo_root: Path, body_path: Path, body_digest: str
) -> list[str]:
    """Every repo-scoped file a ``klt sim`` envelope says it simulated is still live.

    The body netlist is the envelope's anchored input; the DUT it ``.include``s
    is only named in ``environment.netlist_closure``. Without this, editing
    ``design/netlist/*.spice`` would leave a corner envelope looking fresh.
    Which entries count and how each is read is ``harness.netlist_closure``'s
    (issue #887), shared with the cold-lockout report; the failures keep the
    manifest item's label and the ``sha256:`` form of the pins. For the
    resolved body path, compare the digest already read for this citation.
    """
    entries = netlist_closure.repo_scoped_entries(envelope)
    if entries is None:
        return ["sim envelope records no environment.netlist_closure to anchor"]
    failures: list[str] = []
    for entry in entries:
        rel, listed = entry.get("path"), entry.get("sha256")
        target = netlist_closure.live_file(repo_root, entry)
        if target is None:
            failures.append(f"netlist_closure lists a file that does not exist: {rel!r}")
            continue
        actual = body_digest if target.resolve() == body_path else sha256_file(target)
        if actual != f"sha256:{listed}":
            failures.append(
                f"netlist_closure: stale simulation input {rel} -- envelope simulated sha256:{listed} "
                f"but the live file is {actual}; re-run the sim and refresh the envelope"
            )
    return failures


def check_pex_testbenches(envelope: dict, repo_root: Path) -> list[str]:
    """Anchor the inputs of each reported bench. The top-level netlist is extracted output."""
    benches = envelope.get("testbenches")
    if not isinstance(benches, list) or not benches:
        return ["PEX report records no testbenches to anchor"]
    failures: list[str] = []
    repo_root = repo_root.resolve()
    for index, bench in enumerate(benches):
        label = f"PEX testbenches[{index}]"
        if not isinstance(bench, dict):
            failures.append(f"{label}: expected a testbench object")
            continue
        for field in ("request", "netlist", "schematic_netlist"):
            ref = bench.get(field)
            if not isinstance(ref, dict) or ref.get("scope") != "repo":
                failures.append(
                    f"{label}: {field} must name a repo-scoped input, got {ref!r}"
                )
                continue
            rel = ref.get("path")
            if not isinstance(rel, str) or not rel or Path(rel).is_absolute():
                failures.append(
                    f"{label}: {field} has no usable repository-relative path: {rel!r}"
                )
                continue
            pin = bench.get(f"{field}_sha256")
            if not isinstance(pin, str) or not pin:
                failures.append(f"{label}: missing {field}_sha256 for {rel}")
                continue
            try:
                target = (repo_root / rel).resolve()
                if not target.is_relative_to(repo_root):
                    failures.append(
                        f"{label}: {field} resolves outside the repository: {rel}"
                    )
                    continue
                actual = sha256_file(target)
            except FileNotFoundError:
                failures.append(f"{label}: {field} does not exist: {rel}")
                continue
            except (OSError, RuntimeError, ValueError) as exc:
                failures.append(f"{label}: cannot read {field} {rel}: {exc}")
                continue
            if actual != pin:
                failures.append(
                    f"{label}: stale {field} {rel} -- report records {pin} but the live file is {actual}"
                )
    return failures


def _citation_entries(item_id: str, entry: object) -> list[tuple[str, object]]:
    """Normalize one ``evidence`` value to its per-citation entries.

    A value is either a single citation object, or -- for the one compound
    item no single artifact proves (T1 item 11, power delivery: an ``erc``
    report plus the item-4 ``lvs`` report) -- a JSON list of them, exactly
    as ``klt signoff``'s compound-evidence path resolves it. Each element
    is anchored independently, with its list index in the failure label so
    a multi-citation item names which half went stale.
    """
    if isinstance(entry, list):
        return [(f"{item_id}[{i}]", sub) for i, sub in enumerate(entry)]
    return [(item_id, entry)]


INVENTORY_SUFFIX = ".inventory.md"
# `path` followed (same table row, or the next few tokens) by `sha256:<hex>`.
_LISTED_HASH = re.compile(r"`([\w./-]+)`[\s(|]*(?:sha256\s+)?`(sha256:[0-9a-f]{64})`")


def resolve_declared_input(envelope: dict, envelope_path: Path, repo_root: Path) -> tuple[Path | None, str | None]:
    """Resolve an explicit ``provenance.input.path`` binding.

    Returns ``(artifact, None)`` on success, ``(None, error)`` when a path is
    declared but unusable, and ``(None, None)`` when no path is declared at
    all (the caller then applies the legacy ``source`` rule). Semantics follow
    klayout-tools docs/cli/signoff.md: a string resolves beside the envelope;
    an object must be ``{"path": <str>, "scope": "repo"}`` and resolves from
    the repo root.
    """
    provenance = envelope.get("provenance")
    input_block = provenance.get("input") if isinstance(provenance, dict) else None
    if not isinstance(input_block, dict) or "path" not in input_block:
        return None, None
    declared = input_block["path"]
    if isinstance(declared, str):
        name, base = declared, envelope_path.parent
    elif isinstance(declared, dict):
        name = declared.get("path")
        if declared.get("scope") != "repo":
            return None, f"provenance.input.path object must carry scope 'repo', got {declared.get('scope')!r}"
        base = repo_root
    else:
        return None, f"provenance.input.path must be a string or a {{path, scope}} object, got {type(declared).__name__}"
    if not isinstance(name, str) or not name or Path(name).is_absolute():
        return None, f"provenance.input.path names no usable relative path: {name!r}"
    artifact = (base / name).resolve()
    try:
        artifact.relative_to(repo_root.resolve())
    except ValueError:
        return None, f"provenance.input.path resolves outside the repository: {artifact}"
    return artifact, None


def resolve_records_reference(envelope: dict, repo_root: Path) -> tuple[Path | None, str | None]:
    """Resolve a record-format envelope's ``provenance.input.records`` reference.

    Returns ``(records, None)`` when it names an existing file inside the
    repository, else ``(None, error)``. Only the repo-scoped
    ``{"path", "scope": "repo"}`` object is accepted -- the one form
    ``klt signoff --attest --records`` writes (issue #1446). The file's own
    lines are not read here: the grader re-hashes them during the render.
    """
    provenance = envelope.get("provenance")
    input_block = provenance.get("input") if isinstance(provenance, dict) else None
    declared = input_block.get("records") if isinstance(input_block, dict) else None
    if not isinstance(declared, dict) or "path" not in declared:
        return None, "record-format envelope declares no provenance.input.records {path, scope} object"
    if declared.get("scope") != "repo":
        return None, f"provenance.input.records must carry scope 'repo', got {declared.get('scope')!r}"
    name = declared.get("path")
    if not isinstance(name, str) or not name or Path(name).is_absolute():
        return None, f"provenance.input.records names no usable relative path: {name!r}"
    records = (repo_root / name).resolve()
    try:
        records.relative_to(repo_root.resolve())
    except ValueError:
        return None, f"provenance.input.records resolves outside the repository: {records}"
    if not records.is_file():
        return None, f"records file does not exist: {records}"
    return records, None


def check_inventory_hashes(artifact: Path, repo_root: Path) -> list[str]:
    """Every ``path`` + ``sha256:`` pair an inventory lists matches the live file."""
    failures: list[str] = []
    text = artifact.read_text(encoding="utf-8")
    pairs = _LISTED_HASH.findall(text)
    if not pairs:
        return [f"inventory {artifact.name} lists no `path` + `sha256:` pairs to anchor"]
    for rel, listed in pairs:
        target = repo_root / rel
        if not target.is_file():
            failures.append(f"inventory {artifact.name}: listed file does not exist: {rel}")
            continue
        actual = sha256_file(target)
        if actual != listed:
            failures.append(
                f"inventory {artifact.name}: stale listing for {rel} -- inventory says {listed} "
                f"but the live file is {actual}; re-audit and refresh the inventory"
            )
    return failures


def anchor_citations(manifest: dict, repo_root: Path = REPO_ROOT) -> tuple[list[str], int | None]:
    """Pass 1: every pinned citation names the live artifact it pins.

    Returns ``(failures, citation_count)``: the human-readable failure
    messages (empty = pass) and the number of citations this pass expanded
    and checked, each compound member on its own -- the count the CLI
    summary reports, taken from the one traversal that anchored them.
    ``citation_count`` is ``None`` when the manifest carries no evidence
    object: nothing was checked, and the caller reports ``failures`` and
    stops instead of grading.
    """
    failures: list[str] = []
    evidence = manifest.get("evidence")
    if not isinstance(evidence, dict):
        return [f"manifest has no evidence object: {MANIFEST}"], None
    citation_count = 0
    for item_id, raw_entry in sorted(evidence.items()):
        for label, entry in _citation_entries(item_id, raw_entry):
            citation_count += 1
            if not isinstance(entry, dict) or not isinstance(entry.get("file"), str):
                failures.append(f"item {label}: entry is not file-backed (object with 'file')")
                continue
            pin = entry.get("content_hash")
            if not isinstance(pin, str):
                failures.append(f"item {label}: citation pins no content_hash -- unpinned citations cannot be freshness-verified at all (#239)")
                continue
            envelope_path = repo_root / entry["file"]
            try:
                envelope = json.loads(envelope_path.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                failures.append(f"item {label}: cannot read evidence envelope {entry['file']}: {exc}")
                continue
            kind = envelope_kind(envelope)
            if kind not in INPUT_PATH_FIELDS:
                failures.append(
                    f"item {label}: evidence {entry['file']} has no anchorable input path "
                    f"(kind={kind!r}) -- extend INPUT_PATH_FIELDS before citing it"
                )
                continue
            artifact = None
            declared = None
            if kind in ("generic", "generic-records"):
                artifact, error = resolve_declared_input(envelope, envelope_path, repo_root)
                if error:
                    failures.append(f"item {label}: generic envelope {entry['file']}: {error}")
                    continue
                declared = artifact is not None
                if kind == "generic-records":
                    if not declared:
                        failures.append(
                            f"item {label}: generic-records envelope {entry['file']} declares no "
                            f"provenance.input.path for the inventory it binds -- the records kind is "
                            f"machine-produced and never falls back to source"
                        )
                        continue
                    _, error = resolve_records_reference(envelope, repo_root)
                    if error:
                        failures.append(f"item {label}: generic-records envelope {entry['file']}: {error}")
            if declared:
                if envelope.get("t1_item") != int(item_id) or isinstance(envelope.get("t1_item"), bool):
                    failures.append(
                        f"item {label}: envelope {entry['file']} declares t1_item "
                        f"{envelope.get('t1_item')!r}, cited for item {item_id}"
                    )
                    continue
            else:
                field, base = INPUT_PATH_FIELDS[kind]
                input_name = envelope.get(field)
                anchor_root = envelope_path.parent if base == "envelope_dir" else repo_root
                if isinstance(input_name, dict) and input_name.get("scope") == "repo":
                    # klt 0.7 envelopes name a repo-scoped input as
                    # {"path": ..., "scope": "repo"} (resolved from the repo
                    # root, the same form provenance.input.path uses).
                    input_name = input_name.get("path")
                    anchor_root = repo_root
                if not isinstance(input_name, str) or not input_name:
                    failures.append(f"item {label}: {kind} envelope {entry['file']} names no input path in '{field}'")
                    continue
                artifact = (anchor_root / input_name).resolve()
            if not artifact.is_file():
                failures.append(f"item {label}: cited artifact does not exist: {artifact}")
                continue
            actual = sha256_file(artifact)
            if actual != pin:
                failures.append(
                    f"item {label}: stale citation -- manifest pins {pin} "
                    f"but the live artifact {artifact} is now {actual}; "
                    f"re-run the evidence and refresh the manifest + tier-report"
                )
                continue
            if kind == "sim":
                for message in check_netlist_closure(
                    envelope, repo_root, artifact, actual
                ):
                    failures.append(f"item {label}: {message}")
            if kind == "pex":
                failures.extend(f"item {label}: {message}" for message in check_pex_testbenches(envelope, repo_root))
            if declared and artifact.name.endswith(INVENTORY_SUFFIX):
                failures += [f"item {label}: {m}" for m in check_inventory_hashes(artifact, repo_root)]
    return failures, citation_count


def render_fresh_report(klt: str) -> tuple[int, dict | None, str]:
    """Pass 2: re-run the grader and return (exit, report, stderr)."""
    try:
        proc = subprocess.run(
            [klt, "signoff", "--manifest", str(MANIFEST), "--format", "json"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
    except (FileNotFoundError, OSError) as exc:
        return 127, None, f"cannot launch klt {klt!r}: {exc}"
    if proc.returncode not in RENDER_EXIT_CODES:
        detail = (proc.stderr or proc.stdout).strip() or f"exit {proc.returncode}"
        return proc.returncode, None, detail
    try:
        return proc.returncode, json.loads(proc.stdout), ""
    except ValueError as exc:
        return proc.returncode, None, f"klt signoff stdout was not valid JSON: {exc}"


def _bounded_drift_diff(committed: object, fresh: object) -> list[str]:
    """``difflib.unified_diff`` lines of both reports as indented, sorted JSON.

    The committed side is ``-`` and labeled, the fresh render ``+``. Whole
    hunks are kept while they fit in ``DIFF_MAX_LINES``; the lines that do
    not fit are replaced by a final notice giving the count and the
    re-render command, except that a first hunk too large for the bound on
    its own is cut instead, so a wholesale change still shows its head.
    """
    diff = list(
        difflib.unified_diff(
            json.dumps(committed, indent=2, sort_keys=True).splitlines(),
            json.dumps(fresh, indent=2, sort_keys=True).splitlines(),
            fromfile="committed tier-report.json",
            tofile="fresh klt signoff render",
            lineterm="",
        )
    )
    if len(diff) <= DIFF_MAX_LINES:
        return diff
    starts = [i for i, line in enumerate(diff) if line.startswith("@@")] + [len(diff)]
    kept = starts[0]
    for start, stop in zip(starts, starts[1:]):
        if kept + stop - start > DIFF_MAX_LINES:
            break
        kept += stop - start
    shown = diff[:kept] if kept > starts[0] else diff[:DIFF_MAX_LINES]
    return shown + [
        f"[diff truncated: {len(shown)} of {len(diff)} diff lines shown, {len(diff) - len(shown)} omitted -- "
        f"re-render with `klt signoff --manifest {MANIFEST.relative_to(REPO_ROOT)} --format json` for the rest]"
    ]


def first_difference(fresh: dict, committed: dict) -> str | None:
    """Drift between a fresh render and the committed report, or ``None``.

    Exact parsed equality decides the verdict, so the diagnostic -- the
    bounded unified diff of :func:`_bounded_drift_diff` -- is computed only
    on a mismatch and reports every failure the verdict does. No report
    field is special-cased: a build field, an item's text, a field added
    since this checker was written all surface with both of their values.
    """
    if fresh == committed:
        return None
    diff = "\n".join(_bounded_drift_diff(committed, fresh))
    return f"parsed reports differ; unified diff of both as indented, sorted JSON (- committed, + fresh):\n{diff}"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--klt", default="klt", help="klt binary to re-run the grading with (default: PATH)")
    args = parser.parse_args()

    try:
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"FAIL: cannot read block manifest {MANIFEST}: {exc}")
        return 1
    try:
        committed = json.loads(TIER_REPORT.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"FAIL: cannot read committed tier report {TIER_REPORT}: {exc}")
        return 1

    failures, citation_count = anchor_citations(manifest)
    if citation_count is None:
        for failure in failures:
            print(f"FAIL: {failure}")
        return 1
    print(f"pin anchor     : {citation_count} pinned citation(s) checked")

    exit_code, fresh, detail = render_fresh_report(args.klt)
    if fresh is None:
        print(f"FAIL: fresh klt signoff render did not run clean: {detail}")
        return 1
    print(f"fresh render   : klt signoff exit {exit_code} (0 = tier T1, 3 = rendered with honest unmet items)")
    diverged = first_difference(fresh, committed)
    if diverged:
        failures.append(f"committed tier-report.json is stale: {diverged}")

    if failures:
        for failure in failures:
            print(f"FAIL: {failure}")
        return 1
    print("PASS: manifest citations anchored to the live tree; committed tier report reproduced exactly.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
