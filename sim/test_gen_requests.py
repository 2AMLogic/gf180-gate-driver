#!/usr/bin/env python3
"""Every `klt sim` request generator still reproduces its committed bytes.

Stdlib-only, no ``klt``, no PDK, no ngspice -- runs on the PDK-free CI runner
alongside the other generator self-tests (``.github/workflows/ci.yml``). It reads
the committed request set from the tracked tree with ``git ls-files``, so it runs
from a git checkout of the repository.

Why this exists (issue #424): ``gen_requests.request()`` gained three parameters
when the item-5 requests were sharded to carry the ratified DR-0016 / DR-0020
corner bounds (``9721e39``), and ``pex/gen_pex_requests.py`` -- which imports and
calls it -- kept the old 4-argument call for two weeks. Nothing noticed: no test
imported either generator, and the ``verification/signoff/README.md`` item-7
reproduction command whose *first line* is that script was never executed in CI.
The committed requests are the inputs of cited, append-only sign-off evidence, so
the failure mode is not a crash in production -- it is that the documented way to
regenerate graded evidence silently stops working.

The check is deliberately byte-level rather than structural. Every generator
writes ``json.dumps(..., indent=2) + "\\n"`` straight into the committed tree, so
a reformat is indistinguishable from a content change once it lands; pinning the
bytes means a regenerated request that differs from the one the evidence was
measured against fails here instead of being committed as if nothing moved.

Every generator registered in ``SCRIPT_INPUTS`` is covered (issues #441, #556
and #624), and through them the shared scaffolding: each builds on
``harness/klt_request.py`` for its process axis and request envelope, so this
byte comparison is also what pins that module, and through it
``harness/corners.py``, against the committed requests.
``GeneratorsReproduceCommittedRequests`` is the comparison itself, and states
which committed files each generator is held to.

Two conventions run through the other classes. The byte comparison holds each
request to what its generator writes today, so it cannot see a value typed
twice within one generator move in one place and not the other: those classes
read the parity off the committed requests, then edit a sandbox input and read
the requests back. And they verify by output, not source shape (the operator's
ruling, #796): a check reads what a path writes or renders, never how its
source imports or spells a constant. Each class's docstring carries its own
rationale.

This file lives at ``sim/`` rather than inside one testbench's ``klt/`` directory
because the generators it runs live under multiple testbenches.

Each generator writes into ``Path(__file__).resolve().parent``, so the test
mirrors the parts of ``sim/`` they need into a temp tree -- the ``harness``
package plus the generator scripts at their real relative paths, and the inputs
``SCRIPT_INPUTS`` names for each -- and runs them there as subprocesses. The
byte comparison mirrors one generator at a time, holding the harness and that
script alone (issue #750), so a generator that reaches into another
testbench's ``klt/`` fails on its own merits. Nothing under ``sim/`` is
written by this test.
"""

from __future__ import annotations

import datetime
import errno
import importlib.util
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import uuid
from collections.abc import Callable, Iterable
from decimal import Decimal
from functools import partial
from types import SimpleNamespace
from unittest import mock

SIM = pathlib.Path(__file__).resolve().parent
CORE_KLT = SIM / "gate-driver-core-drive-with-uvlo" / "klt"
UVLO_KLT = SIM / "uvlo-trip-verification" / "klt"
UVLO_RECORDS = SIM / "uvlo-trip-verification" / "records"
STARTUP_KLT = SIM / "uvlo-reference-study" / "klt"
GUARANTEED_OFF_KLT = SIM / "gate-driver-core-uvlo-guaranteed-off" / "klt"

# The schematic bench's files the two item-7 generators reach, relative to
# sim/: its manifest, which builds the PEX requests and the attribution
# controls; the circuit body each renders its own from; and the PDK switch
# deck that body's include names (issue #1057), whose cards the PEX body
# inlines and each control body includes in place. SCRIPT_INPUTS names all
# three for the PEX generator, and _mirror_attribution stages them for the
# attribution generator, which no registry lists (issue #1105), so the two
# cannot disagree about them.
SCHEMATIC_BENCH_INPUTS = (
    "gate-driver-core-drive-with-uvlo/testbench/tb.json",
    "gate-driver-core-drive-with-uvlo/klt/body.spice",
    "gate-driver-core-drive-with-uvlo/klt/design.ngspice",
)

# The registry (issue #1171): every generator, relative to sim/, keyed to
# the files it reads which the harness does not carry -- the drive and
# oxide-safety generators their own bench's manifest, the PEX generator the
# schematic bench's three, and the two UVLO CLIs nothing, an empty tuple
# where a generator's dependencies are all in the harness. SCRIPTS is these
# keys in insertion order, so a generator is registered, renamed or given a
# dependency by its one entry here and no second list can disagree.
# _mirror_generators stages the inputs of the generators it is given alone,
# a path two of them share once (issue #1105); an unstaged read fails in
# the sandbox on its own merits.
SCRIPT_INPUTS = {
    "gate-driver-logic-rail/klt/gen_requests.py": (),
    "gate-driver-core-drive-with-uvlo/klt/gen_requests.py": (
        "gate-driver-core-drive-with-uvlo/testbench/tb.json",
    ),
    "gate-driver-core-drive-with-uvlo/klt/pex/gen_pex_requests.py": (
        SCHEMATIC_BENCH_INPUTS
    ),
    "gate-driver-core-drive-with-uvlo/klt/rail-history/gen_rail_history_requests.py": (
        *SCHEMATIC_BENCH_INPUTS,
        "gate-driver-core-drive-with-uvlo/klt/pex/body.spice",
    ),
    "uvlo-trip-verification/klt/gen_requests.py": (),
    "uvlo-reference-study/klt/gen_startup_requests.py": (
        "uvlo-reference-study/klt/body-bandgap-trip.spice",
        "uvlo-reference-study/klt/body-bandgap-response.spice",
        "uvlo-reference-study/uvlo_bandgap_ref_pdk_r.spice",
    ),
    "gate-driver-core-uvlo-guaranteed-off/klt/gen_requests.py": (),
    "gate-driver-core-drive-postlayout/klt/gen_requests.py": (
        "gate-driver-core-drive-postlayout/testbench/tb.json",
    ),
    "gate-driver-core-drive-with-uvlo-postlayout/klt/gen_requests.py": (
        "gate-driver-core-drive-with-uvlo-postlayout/testbench/tb.json",
    ),
    "gate-driver-core-drive-with-uvlo-postlayout/klt/challenge5/gen_challenge5_requests.py": (
        "gate-driver-core-drive-with-uvlo-postlayout/testbench/tb.json",
    ),
    "level-shifter-oxide-safety-postlayout/klt/gen_requests.py": (
        "level-shifter-oxide-safety-postlayout/testbench/tb.json",
    ),
    "input-pulldown-study/klt/gen_requests.py": (),
    "gate-driver-package-inductance/klt/gen_requests.py": (
        "gate-driver-core-drive-with-uvlo/testbench/tb.json",
        "level-shifter-oxide-safety/testbench/tb.json",
    ),
    "input-transfer-characteristic/klt/gen_requests.py": (),
}

# Every registered generator, relative to sim/: SCRIPT_INPUTS' keys in the
# order it lists them (issue #1171). The byte comparison below runs each
# one, and each owns the ``request-*.json`` files tracked in its own
# directory. Each does ``sys.path.insert(0, HERE.parents[1])`` and imports
# the harness package from sim/, which every sandbox carries whole.
SCRIPTS = tuple(SCRIPT_INPUTS)

# The circuit bodies a generator renders from its inputs, relative to sim/,
# by generator: the PEX body is the schematic bench's body with its two
# includes swapped (issue #1057); the study's five trip and response
# variants are its #457 pair's text under each deck's own header with the
# one documented card substituted (issue #1273); and its twelve startup
# bodies are the #457 trip body's boundary cards under each deck's own
# header with the deck's supply card substituted (issue #1279). The two 1k
# trips and twelve 1k startup bodies add a header and swap the DUT include
# in the corresponding rendered deck (issue #1293). Pinned like
# the requests, and read off the generator's committed outputs the same
# way: the cited item-7 report records the committed body's sha256 beside
# its request's.
GENERATED_BODIES = {
    "uvlo-reference-study/klt/gen_startup_requests.py": (
        "uvlo-reference-study/klt/body-trip.spice",
        "uvlo-reference-study/klt/body-bandgap-pdk-r-trip.spice",
        "uvlo-reference-study/klt/body-bandgap-pdk-r-bigpair-trip.spice",
        "uvlo-reference-study/klt/body-bandgap-pdk-r-trip-slow.spice",
        "uvlo-reference-study/klt/body-bandgap-pdk-r-response.spice",
        "uvlo-reference-study/klt/body-bandgap-pdk-r-budget.spice",
        "uvlo-reference-study/klt/body-bandgap-pdk-r-1k-trip.spice",
        "uvlo-reference-study/klt/body-bandgap-pdk-r-1k-trip-slow.spice",
        # The resized-mirror variant's trip body and startup grid, and the
        # mirror-length sweep's headroom body and eleven startup bodies
        # (issue #1219): the committed ones' text with the DUT include
        # swapped, as the 1k bodies above.
        "uvlo-reference-study/klt/body-bandgap-pdk-r-bigmirror-trip.spice",
        "uvlo-reference-study/klt/body-bandgap-pdk-r-bigmirror-lmos-trip-slow.spice",
        *(
            f"uvlo-reference-study/klt/body-startup-{prefix}{case}.spice"
            for prefix in ("", "pdk-r-1k-", "pdk-r-bigmirror-")
            for case in (
                "ramp-slow", "ramp-harness", "ramp-fast", "ramp-vfast", "ramp-1ns",
                "hold-2v0", "hold-3v0", "hold-5v0", "brownout",
                "deadinit-2v0", "deadinit-5v0", "deadinit-2v0-nokick",
            )
        ),
        *(
            f"uvlo-reference-study/klt/body-startup-pdk-r-bigmirror-lmos-{case}.spice"
            for case in (
                "ramp-slow", "ramp-harness", "ramp-fast", "ramp-vfast", "ramp-1ns",
                "hold-2v0", "hold-3v0", "hold-5v0", "brownout",
                "deadinit-2v0", "deadinit-5v0",
            )
        ),
    ),
    "gate-driver-core-drive-with-uvlo/klt/pex/gen_pex_requests.py": (
        "gate-driver-core-drive-with-uvlo/klt/pex/body.spice",
    ),
    "gate-driver-core-drive-with-uvlo/klt/rail-history/gen_rail_history_requests.py": tuple(
        f"gate-driver-core-drive-with-uvlo/klt/rail-history/body-{name}.spice"
        for name in (
            "from-zero",
            "from-stretch",
            "slow-from-zero",
            "slow-from-stretch",
        )
    ),
    # The IN pull-down study (issue #1209) renders every circuit body from
    # one template: the three controller sequences per DUT variant differ only
    # in the stimulus lines and the pull-down block, so the eight are pinned
    # as generated bytes rather than hand-kept copies.
    "input-pulldown-study/klt/gen_requests.py": tuple(
        f"input-pulldown-study/klt/body-{sequence}-{variant}.spice"
        for sequence, variant in (
            ("hi-disc", "unmodified"),
            ("hi-disc", "candidate"),
            ("hi-disc", "nmos"),
            ("hi-disc", "tradeoff"),
            ("lo-disc", "unmodified"),
            ("lo-disc", "candidate"),
            ("driven", "unmodified"),
            ("driven", "candidate"),
        )
    ),
    "input-transfer-characteristic/klt/gen_requests.py": (
        "input-transfer-characteristic/klt/body-levels.spice",
    ),
}

# The `klt sim` request documents a generator writes under a name the
# ``request-*.json`` glob does not match, relative to sim/, by generator:
# the study's two seeded mismatch campaigns (issues #555 and #1183) are the
# shared trip request over each candidate's trip body with the campaign's
# scheduling, Monte Carlo and sample-criteria fields, written as
# ``campaign-*.json``. Inputs of cited, append-only evidence like any
# request -- the committed yield reports were measured against these specs
# -- and pinned like the requests and the bodies. Nothing stages them: the
# byte comparison holds each sandbox empty of them before its generator
# runs, so the bytes it compares were written by that run and not echoed
# from a copy. Every ``campaign-*.json`` git tracks under ``sim/`` must be
# named here, under the generator that owns its directory.
GENERATED_CAMPAIGNS = {
    "uvlo-reference-study/klt/gen_startup_requests.py": (
        "uvlo-reference-study/klt/campaign-bandgap-pdk-r.json",
        "uvlo-reference-study/klt/campaign-bandgap-pdk-r-bigpair.json",
        "uvlo-reference-study/klt/campaign-bandgap-pdk-r-bigmirror.json",
    ),
}

# What the attribution generator reaches from the repository root, relative to
# it: its layout module and the three ``layout/common`` modules that one
# imports, the schematic it reads and the two committed extracted DUTs its
# bodies include by path. Staged one file at a time, not as the whole of
# ``layout/`` and ``design/netlist`` whose committed signoff reports grow with
# every recorded run (issue #813). A dependency the generator gains is added
# here; an unstaged import or read fails in the sandbox on its own merits.
ATTRIBUTION_INPUTS = (
    "layout/gen_gate_driver_core.py",
    "layout/common/import_closure.py",
    "layout/common/klt_env.py",
    "layout/common/klt_report.py",
    "design/netlist/gate_driver_core.spice",
    "layout/lvs/gate_driver_core.extracted.spice",
    "layout/lvs/gate_driver_core.extracted-rc.spice",
)

# The two post-layout drive facets of issue #560: (slug, tb.json check count
# re-derived from the manifest at assert time).
POSTLAYOUT_DRIVE_FACETS = (
    ("gate-driver-core-drive-postlayout", 20),
    ("gate-driver-core-drive-with-uvlo-postlayout", 23),
)


def _tracked_paths() -> list[str]:
    """Every path git tracks under ``sim/``, relative to ``sim/``.

    The one enumeration behind each tracked-fixture selector: the committed
    requests (``_tracked_requests``) file these by directory, and the
    standalone UVLO sweep's records and corner logs (``_tracked_files``) are
    read straight off it.
    """
    listing = subprocess.run(
        ["git", "ls-files", "-z"], cwd=SIM, capture_output=True, check=True
    )
    return [os.fsdecode(raw) for raw in listing.stdout.split(b"\0") if raw]


def _tracked_requests() -> dict[str, list[str]]:
    """The ``request-*.json`` files git tracks under ``sim/``, by directory.

    Keys and values are relative to ``sim/``; the values are sorted. Read from
    the index, as ``scripts/run_tests.py`` reads its module set, so a request
    file is pinned by being committed, not by being listed here as well.
    """
    tracked: dict[str, list[str]] = {}
    for rel in _tracked_paths():
        path = pathlib.Path(rel)
        if path.name.startswith("request-") and path.name.endswith(".json"):
            tracked.setdefault(path.parent.as_posix(), []).append(rel)
    return {directory: sorted(files) for directory, files in tracked.items()}


# The startup grids over more than one candidate (issue #1234), by the infix
# each grid's decks carry between ``startup-`` and the stimulus: the
# committed gate-3 grid's decks have none (``body-startup-<case>.spice``,
# the ideal-resistor candidate), and the 1k-flavour candidate's decks are
# ``body-startup-pdk-r-1k-<case>.spice`` -- the same twelve stimuli. The
# empty infix is the committed grid, and the default of the selectors below.
STARTUP_1K_INFIX = "pdk-r-1k"
STARTUP_BIGMIRROR_INFIX = "pdk-r-bigmirror"
STARTUP_LMOS_INFIX = "pdk-r-bigmirror-lmos"
# The three grids that are the committed twelve over a candidate, member for
# member with the deck swapped (issues #1234 and #1219); the mirror-length
# sweep (issue #1219) is the graded eleven over a parameterised DUT and
# carries a parameter axis, so it is a grid of the study but not one of
# these.
CANDIDATE_GRIDS = (STARTUP_1K_INFIX, STARTUP_BIGMIRROR_INFIX)
STARTUP_GRIDS = ("", *CANDIDATE_GRIDS)
# Every grid, the sweep's included: a longer grid prefix extends a shorter
# one, so the filter of ``_tracked_startup_requests`` must know them all.
STARTUP_PREFIXES = (*STARTUP_GRIDS, STARTUP_LMOS_INFIX)


def _startup_prefix(infix: str) -> str:
    """The file-name prefix of one grid's startup requests."""
    return f"request-startup-{infix}-" if infix else "request-startup-"


def _grid_twin(name: str, infix: str) -> str:
    """A committed startup request's twin in the grid ``infix`` names: the
    same request over the grid whose decks carry the infix."""
    prefix = _startup_prefix("")
    if not name.startswith(prefix) or any(
        name.startswith(_startup_prefix(grid)) for grid in STARTUP_PREFIXES[1:]
    ):
        raise ValueError(f"{name} is not a committed-grid startup request")
    return _startup_prefix(infix) + name.removeprefix(prefix)


def _1k_twin(name: str) -> str:
    """The 1k-flavour twin of a committed startup request's name: the same
    request over the grid whose decks carry ``STARTUP_1K_INFIX``."""
    return _grid_twin(name, STARTUP_1K_INFIX)


def _twins(name: str, grid: Callable[[str, str], str] = _grid_twin) -> tuple[str, ...]:
    """A committed startup request's twins over every grid, by request name
    (``grid`` = ``_grid_twin``) or by deck name (``_grid_deck``): both
    candidate grids', and the mirror-length sweep's unless it is the
    negative control, which the sweep does not carry."""
    twins = [grid(name, infix) for infix in CANDIDATE_GRIDS]
    if "-nokick" not in name:
        twins.append(grid(name, STARTUP_LMOS_INFIX))
    return tuple(twins)


def _all_twins(names: Iterable[str]) -> tuple[str, ...]:
    """Every grid's twin of each committed startup request in ``names``."""
    return tuple(twin for name in names for twin in _twins(name))


def _grid_deck(body: str, infix: str) -> str:
    """A committed startup deck's twin in the grid ``infix`` names:
    ``body-startup-<infix>-<case>.spice``, the ``netlist`` of ``_grid_twin``'s
    request."""
    case = body.removeprefix("body-startup-")
    return f"body-startup-{infix}-{case}"


def _tracked_startup_requests(infix: str = "") -> list[pathlib.Path]:
    """The tracked startup requests of one grid, as working-tree paths in
    sorted order.

    Taken from a glob of ``STARTUP_KLT``, an untracked scratch request beside
    the committed twelve would count as a thirteenth input and fail the
    startup parity checks. The byte comparison takes its expected set from
    the index (``_tracked_requests``); this takes the same listing, keeps
    the study directory's entries with the grid's ``request-startup-``
    prefix, and returns each as the path of the working-tree file the
    checks read. Only which files are read: what a check holds them to,
    the twelve-count included, stays the check's own.

    ``infix`` is one of ``STARTUP_GRIDS``: the committed gate-3 grid's
    requests alone by default -- a candidate's grid is not the committed
    grid's thirteenth member -- or the 1k-flavour candidate's twelve
    (issue #1234), whose prefix is the longer one the default's would
    otherwise match.
    """
    directory = STARTUP_KLT.relative_to(SIM).as_posix()
    mine = _startup_prefix(infix)
    # A longer grid prefix extends a shorter one, so the shorter grid
    # must not claim the longer grid's requests.
    longer = [
        _startup_prefix(other)
        for other in STARTUP_PREFIXES
        if len(_startup_prefix(other)) > len(mine)
    ]
    return [
        SIM / rel
        for rel in _tracked_requests()[directory]
        if pathlib.Path(rel).name.startswith(mine)
        and not any(pathlib.Path(rel).name.startswith(prefix) for prefix in longer)
    ]


def _tracked_files(directory: pathlib.Path, suffix: str) -> list[pathlib.Path]:
    """The ``*<suffix>`` files git tracks directly under ``directory``, sorted.

    Globbed off the working directory, an untracked draft record, or one
    stray log beside the committed run, would take over the record-pinning
    checks before anyone had reviewed it. ``directory`` is under ``sim/``;
    which files are fixtures is the index's (``_tracked_paths``), and each
    comes back as its working-tree path, so a caller reads a staged
    addition or an edit as it stands there. The order is the glob's -- a
    record is named ``<UTC stamp>-<sha>.md``, so sorted is chronological --
    and which files a caller reads, and what it holds them to, stay the
    caller's.
    """
    prefix = directory.relative_to(SIM).as_posix() + "/"
    return [
        SIM / rel
        for rel in sorted(_tracked_paths())
        if rel.startswith(prefix)
        and "/" not in rel[len(prefix) :]
        and rel.endswith(suffix)
    ]


def _written_requests(root: pathlib.Path, directory: str = "") -> list[str]:
    """The ``request-*.json`` files staged under ``root``, in sorted order.

    The glob, the relative path and the ordering are defined here alone, so
    which files count as generated requests has one place to change.
    ``root`` is a staged ``sim/`` tree and ``directory``, relative to it,
    scopes the search -- the key ``_tracked_requests`` files a generator's
    committed requests under, so the same string names what is tracked and
    scopes what was written. Given, only that directory is searched; omitted,
    the whole tree is. Each path comes back relative to ``root`` in posix
    form, so it reads the staged copy and the committed file alike. The
    listing only -- which files a caller holds them to, what it says when
    they differ, and how wide it searches stay the caller's: the byte
    comparison scans the whole tree to catch a stray request, an edited-input
    test its generator's directory, and a refusal test the facet whose
    generator it refuses.
    """
    return sorted(
        path.relative_to(root).as_posix()
        for path in (root / directory).rglob("request-*.json")
    )


def _written_files(directory: pathlib.Path) -> list[str]:
    """Every file under ``directory``, relative to it and sorted; none when
    nothing created it.

    ``_written_requests`` lists the requests a generator wrote; this lists
    everything, a refused generator's stray outputs included -- the
    attribution CLI's derived poly DUT above all, which is no request.
    ``Item7GeneratorsShareTheSourceIncludeLookup``'s deck refusals and
    ``DriveRequestsFollowTheManifestUvloProbes``'s manifest refusals read
    the same one.
    """
    if not directory.exists():
        return []
    return sorted(
        path.relative_to(directory).as_posix()
        for path in directory.rglob("*")
        if path.is_file()
    )


def _json_number(token: str | int) -> tuple[Decimal]:
    """One JSON number, tagged for comparison: a bare ``Decimal`` compares
    equal to the ``bool`` beside it (``0 == False``), and this tuple does not.

    JSON arrays parse as lists, so only a number can produce it.
    ``_parse_request`` hands it to ``json.loads`` as both the int and the
    float hook; the UVLO trip parity test calls it directly to type its own
    Monte Carlo expectations.
    """
    return (Decimal(token),)


def _parse_request(document: str | bytes) -> dict:
    """Parse a request for comparison, keeping JSON numbers distinct from
    booleans at every depth while accepting equivalent numeric spellings.

    One rule for every parsed request comparison -- the post-layout drive
    builder, the schematic, PEX and attribution builders, and the UVLO trip
    parity -- so the rule has one implementation. ``document`` is text or the
    committed file's bytes alike.
    """
    return json.loads(document, parse_int=_json_number, parse_float=_json_number)


def _mirror_inputs(tmp: pathlib.Path, inputs: Iterable[str]) -> None:
    """Copy each of ``inputs``, paths relative to ``sim/``, into ``tmp`` once.

    ``_mirror_generators`` stages the inputs of the generators it names and
    ``_mirror_attribution`` the schematic bench's files the attribution
    generator shares with the PEX one. Both reuse input files already staged
    in the same sandbox.
    """
    for rel in inputs:
        dest = tmp / rel
        if dest.is_file():
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(SIM / rel, dest)


def _mirror_generators(tmp: pathlib.Path, scripts: Iterable[str] = SCRIPTS) -> None:
    """Mirror the parts of ``sim/`` the named generators need into ``tmp``.

    The whole harness package, so a generator that starts importing another
    harness module fails on its own merits rather than on a short copy list;
    each named generator script at its real relative path; and the non-script
    inputs ``SCRIPT_INPUTS`` names for each of them -- theirs alone, so a
    file no named generator reads is not copied for one that would fail on
    it. The byte comparison names one generator at a time, so a dependency
    on a sibling script fails in isolation.
    """
    shutil.copytree(
        SIM / "harness",
        tmp / "harness",
        # request-*.json are generator outputs: a copied one would be
        # reported as written by every generator.
        ignore=shutil.ignore_patterns("__pycache__", "request-*.json"),
    )
    for rel in scripts:
        dest = tmp / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(SIM / rel, dest)
        _mirror_inputs(tmp, SCRIPT_INPUTS[rel])


# The attribution CLI, relative to ``CORE_KLT``: the one
# ``_mirror_attribution`` stages into a sandbox's ``klt/`` and
# ``_run_attribution`` runs from there. In no registry (issue #1105), so its
# one definition is beside the two.
ATTRIBUTION_SCRIPT = "gen_attribution_requests.py"


def _mirror_attribution(root: pathlib.Path) -> pathlib.Path:
    """Add the attribution generator's inputs to a sandbox; return its ``sim/``.

    The attribution generator reaches the repo root from its own location:
    its layout module, the schematic and the extracts. Its sandbox is
    ``root/sim`` -- which the caller fills with ``_mirror_generators`` first,
    with generator scripts or without -- beside the ``layout`` and ``design``
    files of ``ATTRIBUTION_INPUTS``, each at its repository-relative path.
    The generator itself is in neither ``SCRIPTS`` nor ``SCRIPT_INPUTS``, so
    it is copied here into the ``klt/`` this creates rather than the one a
    mirrored generator script would have left. The schematic bench's three
    -- the manifest and the circuit body it reads, and the PDK switch deck
    its control bodies include in place -- are staged here as well: the
    mirror stages each generator's own inputs alone, so the files the
    attribution generator shares with the PEX generator are its own to bring,
    whether the caller mirrored a generator that reads them or none.
    """
    tmp = root / "sim"
    repo = SIM.parent
    for rel in ATTRIBUTION_INPUTS:
        dest = root / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(repo / rel, dest)
    _mirror_inputs(tmp, SCHEMATIC_BENCH_INPUTS)
    klt = tmp / CORE_KLT.relative_to(SIM)
    klt.mkdir(parents=True, exist_ok=True)
    shutil.copy2(CORE_KLT / ATTRIBUTION_SCRIPT, klt)
    return tmp


def _run_attribution(
    root: pathlib.Path, out: pathlib.Path
) -> subprocess.CompletedProcess[str]:
    """Run the attribution CLI from a sandbox's repository root into ``out``.

    The CLI takes its output directory as its argument and runs from the
    repository root, as the documented regeneration command does, because
    it reaches the layout module, the schematic and the extracts from its
    own location -- what ``_mirror_attribution`` stages under ``root``.
    Neither is ``_run_generator``'s, which runs a script from the staged
    ``sim/`` with no argument.

    ``ATTRIBUTION_SCRIPT`` is the one name and this the one launch, of
    every attribution run, with ``-B``: without bytecode, a run leaves
    nothing beside the inputs the next run in the same tree imports. The
    process comes back unchecked; each test keeps its own runs, output
    directories and assertions.
    """
    return subprocess.run(
        [
            sys.executable,
            "-B",
            str(root / "sim" / CORE_KLT.relative_to(SIM) / ATTRIBUTION_SCRIPT),
            str(out),
        ],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )


def _run_generator(
    sim: pathlib.Path, script_rel: str
) -> subprocess.CompletedProcess[str]:
    """Run a generator from the staged sim/ tree and capture its output."""
    # Normal script invocation keeps the generator's directory on sys.path.
    return subprocess.run(
        [sys.executable, str(sim / script_rel)],
        cwd=sim,
        capture_output=True,
        text=True,
        check=False,
    )


def _stage_generator(case: unittest.TestCase, script_rel: str) -> pathlib.Path:
    """A fresh temp mirror of ``sim/`` holding ``script_rel`` alone; return it.

    ``_run_in_sandbox``'s one-script staging, on its own: a refusal test
    such as ``PexBodyFollowsTheSchematicDeck``'s include-refusal matrices,
    which launch the PEX generator alone, takes this tree rather than the
    edited-manifest ``_sandbox``, which mirrors every script in ``SCRIPTS``.
    The harness, the one script and that script's own ``SCRIPT_INPUTS`` are
    mirrored here and the test case owns cleanup. A refusal test edits what
    it needs into the tree and launches the generator itself, for an exit
    ``_run_in_sandbox`` would not accept.
    """
    # (not TestCase.enterContext -- that is 3.11+, and the harness targets
    # python3 >= 3.9, sim/harness/README.md)
    tmpdir = tempfile.TemporaryDirectory()
    case.addCleanup(tmpdir.cleanup)
    tmp = pathlib.Path(tmpdir.name)
    _mirror_generators(tmp, (script_rel,))
    return tmp


def _run_in_sandbox(
    case: unittest.TestCase,
    script_rel: str,
    edit: Callable[[pathlib.Path], None] | None = None,
    *,
    absent: Iterable[str] = (),
) -> pathlib.Path:
    """Run one generator in a temp mirror of ``sim/``; return that tree.

    The one setup behind every isolated-generator run -- the temporary
    tree, the one-generator mirror, the generator subprocess and its failure
    message -- so how an isolated CLI is staged, run or reported has one
    place to change. The mirror holds the harness and ``script_rel`` alone,
    staged by ``_stage_generator``. The test case owns cleanup and can use
    ``edit`` to change the mirrored inputs before the generator runs.
    ``absent``, paths relative to the mirror, are held not to be there
    before that run: a file the test is about to read back as something the
    generator wrote must not have been staged for it.
    """
    tmp = _stage_generator(case, script_rel)
    for rel in absent:
        case.assertFalse(
            (tmp / rel).exists(),
            f"{script_rel}'s sandbox was staged with {rel}, so a byte comparison "
            "would read a copy and not what the generator wrote",
        )
    if edit is not None:
        edit(tmp)

    proc = _run_generator(tmp, script_rel)
    case.assertEqual(
        proc.returncode,
        0,
        f"{script_rel} failed to run:\n{proc.stdout}\n{proc.stderr}",
    )
    return tmp


def _install_above_entry_point(
    script_rel: str, source: str
) -> Callable[[pathlib.Path], None]:
    """An ``_run_in_sandbox`` ``edit``: ``source`` above a script's guard.

    The one splice behind the startup edits ``_run_in_sandbox`` applies
    before its one launch -- the dead-init pair's step, the slow ramp's
    stop, the brown-out's stop and the dead-init window and stuck-rail
    fixtures -- so how the entry point is located and kept has one place to
    change. Given ``script_rel``, a path into the sandbox's mirrored
    ``sim/``, and the Python ``source`` to insert, it returns the edit that
    rewrites that script with ``source`` where the guard began and the
    guard, with what followed it, moved to two blank lines below. The
    source, what is read back off the requests and the one launch stay each
    test's own.

    Above the guard is where an override has to go: the launcher's one run
    is then the edited one, and every request read back was written by it.
    Appended below the guard with a second ``main()``, the override runs
    after the normal entry point has already written every request, and a
    request the edited run dropped passes the file-set check and the byte
    comparison on the first run's file.
    """
    entry_point = '\nif __name__ == "__main__":\n'

    def install(tmp: pathlib.Path) -> None:
        script = tmp / script_rel
        head, tail = script.read_text().split(entry_point, 1)
        script.write_text(f"{head}\n{source}\n\n" + entry_point + tail)

    return install


def _regenerate_under_edit(
    case: unittest.TestCase,
    script_rel: str,
    directory: str,
    edit: Callable[[pathlib.Path], None],
    moved: tuple[str, ...],
) -> dict[str, tuple[dict, dict]]:
    """A generator run once in a sandbox under ``edit``, and compared.

    The one sequence behind every edit-a-shared-input regression: the
    startup timing edits (the dead-init pair's step, the slow ramp's stop,
    the brown-out fixture, the dead-init window and the stuck-rail timing),
    the release-crossing edit, the two UVLO regressions that edit a shared
    input of their generator (``UvloTypicalFallingTripHasOneDefinition`` and
    the step-size edit of ``UvloTransientArgumentsHaveOneDefinition``), the
    drive-rail edit (``UvloRailRequestsTakeTheHarnessRailStimulus``) and the
    measurement renames. What each test reads back off its documents stays
    its own, and a refusal keeps its own launch, for an exit this helper
    would not accept.

    Given ``edit``, a ``_run_in_sandbox`` input, and ``moved``, the names
    of the requests the edit is expected to move, this launches the
    generator the once, requires it to write exactly the requests git
    tracks in ``directory``, and holds every other request to its
    committed bytes, each under a ``subTest`` naming it. It returns each
    of ``moved`` as JSON beside its committed document -- ``{name:
    (before, after)}``, in the listing's order -- for the caller's field
    assertions, which stay the caller's own. Every call is a sandbox of
    its own, so no two calls share a run; an ``edit`` that applies two
    changes together, as the paired measurement renames do, gets the one
    launch.
    """
    tmp = _run_in_sandbox(case, script_rel, edit)
    written = _written_requests(tmp, directory)
    case.assertEqual(written, _tracked_requests()[directory])
    documents: dict[str, tuple[dict, dict]] = {}
    for rel in written:
        name = pathlib.Path(rel).name
        with case.subTest(request=name):
            regenerated = (tmp / rel).read_bytes()
            committed = (SIM / rel).read_bytes()
            if name in moved:
                documents[name] = (json.loads(committed), json.loads(regenerated))
                continue
            case.assertEqual(
                regenerated,
                committed,
                f"{name} is not a request this edit moves, but the sandbox did "
                "not regenerate its committed bytes",
            )
    case.assertEqual(
        [name for name in moved if name not in documents],
        [],
        f"no document came back for these: not among the requests tracked in "
        f"{directory}",
    )
    return documents


class EditedManifestSandbox(unittest.TestCase):
    """The shared setup of the classes that edit a manifest and regenerate.

    The one copy of that setup -- the temporary tree, the ``tb.json``
    rewrite, the generator subprocess and its success message -- so how an
    edited manifest is isolated, run or reported has one place to change.
    ``_sandbox`` gives each call a fresh mirror with the named manifests
    edited, and ``_generate_ok`` checks that the script succeeds. Which
    manifests a class edits, and what it reads back off the requests, stay
    the class's own.

    The mirror stages the class's ``SCRIPTS``, each generator with its
    ``SCRIPT_INPUTS``: the whole registry by default, for the classes that
    launch several generators, and the one CLI a class launches alone where
    the class names it -- the oxide-safety CLI for
    ``OxideSafetyRequestsFollowTheManifestMeasCards`` and
    ``OxideSafetyRequestsUseTheSharedBoundResolver``, and the PEX generator
    for ``Item7GeneratorsShareTheSourceIncludeLookup``, whose attribution
    CLI ``_mirror_attribution`` adds. A class whose sandboxes launch a
    different tuple per facet passes what each launches as ``_sandbox``'s
    ``scripts``, so an unavailable sibling -- a UVLO startup generator
    missing from a scratch registry -- fails no sandbox at setup, before
    its CLI ran. A fixture, not a test: no ``test_*`` method is defined
    here.

    ``_attribution_refuses`` is the attribution CLI's refusal check on a
    tree the drive CLIs have already refused in: it stages the attribution
    inputs beside the edited manifest rather than a second sandbox, and
    keeps the nonzero exit, the diagnostic and the empty output directory
    in one place for ``GeneratorsRejectMalformedTransientCommands`` and
    ``DriveRequestsFollowTheManifestUvloProbes``.

    ``_assert_refusal_writes_no_requests`` is a generator's own refusal
    check on a sandbox staged for it alone: it keeps the nonzero exit with
    the CLI's output in the failure message, the named stderr fragments
    and an empty request directory in one place for
    ``OxideSafetyRequestsFollowTheManifestMeasCards`` and
    ``OxideSafetyRequestsUseTheSharedBoundResolver`` -- the directory
    being the script's parent, where each of these generators writes its
    requests.
    """

    SCRIPTS = SCRIPTS

    def _sandbox(
        self,
        *edits,
        attribution: bool = False,
        scripts: Iterable[str] | None = None,
    ) -> tuple[pathlib.Path, pathlib.Path]:
        """A fresh mirror of the repo whose manifests ``edits`` have rewritten.

        ``edits`` are ``(slug, edit)`` pairs, each ``edit`` rewriting that
        facet's ``testbench/tb.json`` in place. Returns ``(root, sim)``: the
        generators run from the ``sim/`` mirror, and ``attribution`` adds what
        the attribution generator reaches from ``root``
        (``_mirror_attribution``). ``scripts`` names the generators the
        mirror stages, each with its ``SCRIPT_INPUTS``: the class's
        ``SCRIPTS`` when omitted, or the tuple the caller launches when it
        varies per sandbox -- empty for a sandbox that launches the
        attribution CLI alone, whose inputs ``_mirror_attribution`` stages.
        """
        tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(tmpdir.cleanup)
        root = pathlib.Path(tmpdir.name)
        sim = root / "sim"
        _mirror_generators(sim, self.SCRIPTS if scripts is None else scripts)
        if attribution:
            _mirror_attribution(root)
        for slug, edit in edits:
            tb_path = sim / slug / "testbench" / "tb.json"
            tb = json.loads(tb_path.read_text())
            edit(tb)
            tb_path.write_text(json.dumps(tb, indent=2) + "\n")
        return root, sim

    def _restated(self, tb, command: str, lines) -> None:
        """Swap the manifest's one ``command`` for the ``lines``, possibly none."""
        self.assertEqual(tb["analyses"].count(command), 1, command)
        tb["analyses"] = [
            line
            for analysis in tb["analyses"]
            for line in (lines if analysis == command else [analysis])
        ]

    def _generate_ok(self, sim: pathlib.Path, script: str) -> None:
        """Run the generator and report its output if it fails."""
        proc = _run_generator(sim, script)
        self.assertEqual(
            proc.returncode, 0, f"{script} failed to run:\n{proc.stdout}\n{proc.stderr}"
        )

    def _attribution_refuses(
        self, root: pathlib.Path, named: str, fault: str
    ) -> None:
        """The attribution CLI refuses the schematic manifest staged under
        ``root`` and writes nothing.

        ``root`` is a ``_sandbox`` tree whose manifests are edited and whose
        drive CLIs have already refused there: the attribution inputs are
        added to that tree here rather than the fault staged a second time
        for the CLI alone, and the CLI runs into a fresh output directory.
        The two manifest faults it checks this way -- a bare ``tran``
        command, a lockout probe without exactly one FIND command -- must
        leave no derived poly DUT behind either, so the listing is
        ``_written_files``: no file at all. ``fault`` names the edit in the
        failure message; ``named`` is what the refusal's stderr carries.
        """
        _mirror_attribution(root)
        out = root / "attribution-out"
        proc = _run_attribution(root, out)
        self.assertNotEqual(
            proc.returncode,
            0,
            "gen_attribution_requests.py accepted a schematic manifest with "
            f"{fault}:\n{proc.stdout}{proc.stderr}",
        )
        self.assertIn(named, proc.stderr)
        self.assertEqual(
            _written_files(out),
            [],
            "a refused attribution generator must write nothing, "
            "its derived DUT included",
        )

    def _assert_refusal_writes_no_requests(
        self, sim: pathlib.Path, script: str, edit: str, *fragments: str
    ) -> None:
        """Run ``script`` on the edited sandbox ``sim`` and check its refusal.

        The one run and refusal check behind the oxide-safety generator's
        edited-manifest cases, each staged alone in a fresh sandbox: a bad
        card, a drifted ``measure`` map, a differing stretch bound or an
        unknown or unbounded check must stop the CLI before a write. It
        requires a nonzero exit -- with the CLI's output in the failure
        message, so an accepted manifest reports what the CLI said, not a
        bare return code -- every one of ``fragments`` in its stderr, and
        no ``request-*.json`` under ``script``'s parent: each of these
        generators writes its requests beside itself, so the script's own
        directory is the one held empty. ``edit`` names the edit in the
        failure message; ``fragments`` are what the refusal's stderr
        carries. The caller stages the sandbox and names the case in its
        ``subTest``, so each edit keeps a CLI run of its own. This lists
        the requests alone, in a sandbox that held none:
        ``_attribution_refuses`` lists every file, and
        ``_assert_refusal_preserves_both_requests`` seeds the requests
        and holds a refusal to their seeded bytes.
        """
        proc = _run_generator(sim, script)
        self.assertNotEqual(
            proc.returncode,
            0,
            f"{edit} must fail {script}, but it exited 0:\n"
            f"{proc.stdout}\n{proc.stderr}",
        )
        for fragment in fragments:
            self.assertIn(fragment, proc.stderr)
        self.assertEqual(
            _written_requests(sim, pathlib.Path(script).parent.as_posix()),
            [],
            f"{edit} must leave no requests",
        )


def _load_by_path(path: pathlib.Path, name: str):
    """Import the script at ``path`` by file location, as ``name``.

    None is importable by name: each sits in a directory that is not a
    package, and ``gen_requests`` is a basename several generators share, so
    each is loaded under a module name of its own. A fresh module object on
    every call, never a cached one -- tests patch ``harness.uvlo_levels``
    and re-load a generator to read what it binds. Each is stdlib-only at
    import time, so this stays a PDK-free test.
    """
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _load_harness(name: str):
    """Import ``harness.<name>`` the way the entry points do.

    Each inserts ``sim/`` into ``sys.path`` and imports the submodule, so
    this is the ``sys.modules``-cached object the entry points' names were
    bound from -- never a fresh copy -- and the one a test patches before
    re-loading the dependents. Each is constants-only or stdlib-only, so
    this stays a PDK-free test.
    """
    if str(SIM) not in sys.path:
        sys.path.insert(0, str(SIM))
    return importlib.import_module(f"harness.{name}")


def _load_run_uvlo_trip():
    """Locates the PDK lazily, inside ``main()``, so importing it is
    PDK-free."""
    return _load_by_path(
        SIM / "uvlo-trip-verification" / "run_uvlo_trip.py", "run_uvlo_trip_for_test"
    )


def _committed_uvlo_dut() -> str:
    """``design/netlist/uvlo.spice`` as ``Path.read_text`` of the live file:
    the DUT text handed to the standalone runner's deck renderers."""
    netlist = SIM.parent / "design" / "netlist" / "uvlo.spice"
    return netlist.read_text(encoding="utf-8")


def _load_harness_uvlo_limits():
    return _load_harness("uvlo_limits")


def _load_harness_corners():
    return _load_harness("corners")


def _load_uvlo_trip_generator():
    return _load_by_path(UVLO_KLT / "gen_requests.py", "uvlo_trip_gen_for_test")


def _load_harness_uvlo_levels():
    """The module ``UvloMeasurementLevelsHaveOneDefinition`` replaces the
    levels on before re-loading the entry points."""
    return _load_harness("uvlo_levels")


def _load_harness_uvlo_transient():
    """Load the shared timing module used by the deck and request builders."""
    return _load_harness("uvlo_transient")


def _load_harness_klt_uvlo():
    """The generators bind ``trip`` / ``response`` / ``base`` from this
    object, which
    ``UvloMeasurementLevelsHaveOneDefinition`` re-loads under its patched
    levels before the generators that import it."""
    return _load_harness("klt_uvlo")


def _load_harness_klt_drive():
    """Load the shared drive module used to build expected requests."""
    return _load_harness("klt_drive")


def _load_startup_generator():
    """Fresh on every call, each bound from whatever ``harness.uvlo_levels``
    holds at that moment."""
    return _load_by_path(
        STARTUP_KLT / "gen_startup_requests.py", "startup_gen_for_test"
    )


def _load_guaranteed_off_generator():
    """Fresh on every call, each bound from whatever the shared UVLO modules
    hold at that moment."""
    return _load_by_path(
        GUARANTEED_OFF_KLT / "gen_requests.py", "guaranteed_off_gen_for_test"
    )


_WINDOW = re.compile(r"FROM=\S+ TO=\S+")

# The guaranteed-off probe's two committed requests (issue #1196), and the
# two places its deck states its supply history: vsup_drv's PWL (the first
# plateau's end, the ramp's end as the deck spells it, the stop) and t_ramp
# (the ramp rate in V/s, the shortest ramp). The windows and samples of both
# requests are read back against them.
GUARANTEED_OFF_BELOW_WINDOW = "request-guaranteed-off-below-window.json"
GUARANTEED_OFF_RELEASED_CONTROL = "request-guaranteed-off-released-control.json"
_PWL_RE = re.compile(
    r"pwl\(0 \{v_start\} (\S+) \{v_start\} (\S+) \{v_hold\} (\S+) \{v_hold\}\)"
)
_RAMP_RE = re.compile(r"\.param t_ramp=\{max\(abs\(v_hold-v_start\)/(\S+), (\S+)\)\}")
_AT_RE = re.compile(r"AT=(\S+)")


def _at_suffix(literal: str) -> float:
    """One of the guaranteed-off deck's SPICE literals at its suffix's scale:
    a time in seconds (``19u``, ``10n``) or a rate in V/s (``300k``)."""
    return float(literal[:-1]) * {"n": 1e-9, "u": 1e-6, "k": 1e3}[literal[-1]]

# The startup stimuli that grade the below-window output state: the two
# stuck rails below the window, the 2.0 V dead-init case and its MKICK-deleted
# negative control (issue #737).
STARTUP_BELOW_WINDOW_REQUESTS = {
    "request-startup-hold-2v0.json",
    "request-startup-hold-3v0.json",
    "request-startup-deadinit-2v0.json",
    "request-startup-deadinit-2v0-nokick.json",
}

# The startup stimuli that report the settled lockout average (issue #999):
# the five power-on ramps, which grade it as the released end state, and the
# 5.0 V dead-init case, which grades only the restart and reports it.
STARTUP_RAMP_REQUESTS = {
    "request-startup-ramp-slow.json",
    "request-startup-ramp-harness.json",
    "request-startup-ramp-fast.json",
    "request-startup-ramp-vfast.json",
    "request-startup-ramp-1ns.json",
}
STARTUP_LOCKOUT_SETTLED_REQUESTS = STARTUP_RAMP_REQUESTS | {
    "request-startup-deadinit-5v0.json",
}


def _without_window(row: dict) -> dict:
    """A measurement row with its observation window blanked, so two rows
    that differ only in when they look compare equal."""
    return {**row, "spice": _WINDOW.sub("FROM=* TO=*", row["spice"])}


def _window_ends(request: dict) -> list[str]:
    """The ``TO=`` end of every windowed row of a request, in row order."""
    return [
        window.split("TO=")[1]
        for row in request["measurements"]
        for window in _WINDOW.findall(row["spice"])
    ]


def _window_starts(request: dict) -> list[str]:
    """The ``FROM=`` start of every windowed row of a request, in row order."""
    return [
        window.split("FROM=")[1].partition(" TO=")[0]
        for row in request["measurements"]
        for window in _WINDOW.findall(row["spice"])
    ]


def _rewindowed(row: dict, start: str | None, stop: str | None) -> dict:
    """A measurement row as a window edit leaves it: every window of it
    starts at ``start`` and ends at ``stop`` where each is given, and keeps
    its own endpoint where it is ``None``."""

    def moved(match: re.Match) -> str:
        origin, end = match.group(0).split(" TO=")
        if start is not None:
            origin = f"FROM={start}"
        return f"{origin} TO={stop or end}"

    return {**row, "spice": _WINDOW.sub(moved, row["spice"])}


class GeneratorSandboxesStageTheirOwnInputs(unittest.TestCase):
    """A sandbox carries the inputs of the generators it stages, and no others.

    ``SCRIPT_INPUTS`` names each registered generator under its own entry,
    with the inputs it reads -- ``SCRIPTS`` is those entries' keys -- and
    ``_mirror_generators`` stages those of the generators it names, a path
    two of them share once. So a sandbox holds only files its generators
    open: the oxide-safety CLI reads its own manifest alone, and a file a
    sibling reads, missing from the tree, fails no case at setup on the
    mirror's ``FileNotFoundError``, before the CLI ran. That a generator
    does run on its declared inputs alone is the byte comparison's, which
    launches each one in such a sandbox; the attribution generator, which no
    registry lists, has the three it shares with the PEX generator staged by
    ``_mirror_attribution``. The study's generator is staged with none of
    the bodies it renders: each one the byte comparison reads back was
    written by the run from the source decks staged as its inputs.
    """

    #: The oxide-safety CLI, and the one file outside the harness it reads.
    OXIDE = "level-shifter-oxide-safety-postlayout/klt/gen_requests.py"
    OXIDE_MANIFEST = "level-shifter-oxide-safety-postlayout/testbench/tb.json"

    def test_attribution_and_generators_copy_each_shared_input_once(self) -> None:
        item5 = (CORE_KLT / "gen_requests.py").relative_to(SIM).as_posix()
        schematic = {SIM / rel for rel in SCHEMATIC_BENCH_INPUTS}
        all_inputs = schematic.union(
            SIM / rel for inputs in SCRIPT_INPUTS.values() for rel in inputs
        )
        for scripts, expected in (
            (SCRIPTS, all_inputs),
            ((item5,), schematic),
            ((), schematic),
        ):
            with self.subTest(scripts=scripts), tempfile.TemporaryDirectory() as tmp:
                root = pathlib.Path(tmp)
                with mock.patch.object(shutil, "copy2", wraps=shutil.copy2) as copy:
                    _mirror_generators(root / "sim", scripts)
                    _mirror_attribution(root)
                sources = [pathlib.Path(call.args[0]) for call in copy.call_args_list]
                self.assertCountEqual(
                    [src for src in sources if src in all_inputs], expected
                )

    def test_script_iterator_stages_the_selected_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sim = pathlib.Path(tmp)
            _mirror_generators(sim, iter((self.OXIDE,)))
            self.assertTrue((sim / self.OXIDE_MANIFEST).is_file())

    def test_the_oxide_safety_cli_stages_with_the_rest_of_sim_unavailable(
        self,
    ) -> None:
        """The issue's reproduction: the files this CLI does not read are
        unavailable, and its sandbox is staged all the same.

        The CLI is staged alone with every file under ``sim/`` outside the
        harness unavailable except itself and its own manifest -- the
        schematic deck, the switch deck and the other benches' manifests
        among them -- and the sandbox must then hold exactly those two files
        beside the harness.
        """
        kept = {SIM / self.OXIDE, SIM / self.OXIDE_MANIFEST}
        harness = SIM / "harness"
        copy2 = shutil.copy2

        def unavailable(src, dst, *args, **kwargs):
            source = pathlib.Path(src)
            if source.is_relative_to(harness) or source in kept:
                return copy2(src, dst, *args, **kwargs)
            raise FileNotFoundError(
                errno.ENOENT, os.strerror(errno.ENOENT), os.fspath(src)
            )

        with mock.patch.object(shutil, "copy2", unavailable):
            tmp = _stage_generator(self, self.OXIDE)
        staged = [
            rel for rel in _written_files(tmp) if not rel.startswith("harness/")
        ]
        self.assertEqual(staged, sorted((self.OXIDE, self.OXIDE_MANIFEST)))

    #: The study's generator: it renders its bodies from the files
    #: ``SCRIPT_INPUTS`` stages for it, none of which is one of them.
    STARTUP = "uvlo-reference-study/klt/gen_startup_requests.py"

    def test_the_startup_sandbox_stages_no_body_the_generator_renders(
        self,
    ) -> None:
        """The byte comparison's sandbox for the study's generator, before
        its run: beside the harness it holds the script and the files
        ``SCRIPT_INPUTS`` names for it alone -- so none of the bodies it
        renders, the twelve startup decks included, is staged, and each one
        the byte comparison reads back was written by the run from the
        hand-kept source decks. A rendered body added to the script's
        inputs would let a generator that only copied it pass."""
        tmp = _stage_generator(self, self.STARTUP)
        staged = [
            rel for rel in _written_files(tmp) if not rel.startswith("harness/")
        ]
        self.assertEqual(
            staged, sorted((self.STARTUP, *SCRIPT_INPUTS[self.STARTUP]))
        )
        self.assertEqual(
            [rel for rel in GENERATED_BODIES[self.STARTUP] if rel in staged],
            [],
            "a body the generator renders is staged as its own input",
        )


class GeneratorsReproduceCommittedRequests(unittest.TestCase):
    """Every registered generator reproduces the files git tracks beside it.

    The byte comparison the module docstring exists for: each generator in
    ``SCRIPTS`` runs alone in a sandbox and must write exactly the
    ``request-*.json`` files ``git ls-files`` tracks in its own directory,
    each byte for byte. The owned set is read off the index rather than
    typed out beside ``SCRIPTS``: a request a generator writes but nobody
    commits fails, so does a committed request its generator no longer
    writes, and so does a ``request-*.json`` tracked under ``sim/`` beside
    no registered generator. ``GENERATED_BODIES`` names the circuit bodies
    a generator renders, pinned the same way, and ``GENERATED_CAMPAIGNS``
    the request documents it writes under another name -- pinned by the
    request comparison itself, from a sandbox that held none of them before
    the run. The PEX generator's sandbox holds no item-5 CLI: the schematic
    request builder and PEX probe filter it needs are
    ``harness/klt_drive.py``'s.

    The other two tests read the committed tree alone, against typed-out
    axes and the schematic manifest's bounds.
    """

    def test_each_generator_reproduces_its_committed_files_byte_for_byte(self) -> None:
        tracked = _tracked_requests()
        campaigns = {script: GENERATED_CAMPAIGNS.get(script, ()) for script in SCRIPTS}
        owners: dict[str, str] = {}
        collisions = []
        for script in SCRIPTS:
            directory = pathlib.Path(script).parent.as_posix()
            if directory in owners:
                collisions.append((directory, owners[directory], script))
            owners[directory] = script
        self.assertEqual(
            collisions,
            [],
            "two generators in SCRIPTS share an owner directory, so each would be "
            "held to the whole directory's tracked request files: (directory, "
            "first, second) above. Give each generator its own directory.",
        )
        unowned = sorted(
            rel
            for directory, files in tracked.items()
            if directory not in owners
            for rel in files
        )
        self.assertEqual(
            unowned,
            [],
            "request-*.json files are tracked under sim/ beside no generator in "
            "SCRIPTS, so nothing pins them to one. Every committed request file is an "
            "input of cited sign-off evidence: run their generator here "
            "(register it as a key of SCRIPT_INPUTS, beside the files it "
            "reads outside the harness), or stop committing them.",
        )
        pinned = {rel for files in campaigns.values() for rel in files}
        self.assertEqual(
            sorted(
                rel
                for rel in _tracked_paths()
                if pathlib.Path(rel).name.startswith("campaign-")
                and rel.endswith(".json")
                and rel not in pinned
            ),
            [],
            "campaign-*.json files are tracked under sim/ that no GENERATED_CAMPAIGNS "
            "entry names, so nothing pins them to their generator. Every committed "
            "campaign spec is an input of cited sign-off evidence: name it under the "
            "generator that writes it, or stop committing it.",
        )
        for script_rel in SCRIPTS:
            directory = pathlib.Path(script_rel).parent.as_posix()
            with self.subTest(generator=script_rel):
                tmp = _run_in_sandbox(self, script_rel, absent=campaigns[script_rel])
                outputs = tracked.get(directory, [])
                written = set(_written_requests(tmp))
                self.assertEqual(
                    written,
                    set(outputs),
                    f"{script_rel} does not write exactly the request-*.json files "
                    f"tracked in its own directory: {sorted(written - set(outputs))} "
                    f"written but not committed; {sorted(set(outputs) - written)} "
                    "committed but no longer written. An uncommitted request is an "
                    "unpinned input of sign-off evidence; a committed request its "
                    "generator no longer writes is one nobody can regenerate.",
                )
                for rel in (*outputs, *campaigns[script_rel]):
                    produced = tmp / rel
                    committed = SIM / rel
                    self.assertTrue(
                        produced.is_file(),
                        f"{script_rel} did not write {rel}",
                    )
                    self.assertEqual(
                        produced.read_bytes(),
                        committed.read_bytes(),
                        f"{script_rel} no longer reproduces {rel} byte-for-byte. "
                        "The committed requests are inputs of cited, append-only "
                        "sign-off evidence: either the generator (or the shared "
                        "harness/klt_request.py scaffolding it builds on) regressed, "
                        "or the change is deliberate and the evidence measured "
                        "against the old request must be re-run and re-cited.",
                    )
                for rel in GENERATED_BODIES.get(script_rel, ()):
                    produced = tmp / rel
                    committed = SIM / rel
                    self.assertTrue(
                        produced.is_file(),
                        f"{script_rel} did not write {rel}",
                    )
                    self.assertEqual(
                        produced.read_bytes(),
                        committed.read_bytes(),
                        f"{script_rel} no longer reproduces {rel} byte-for-byte. "
                        "The committed body is an input of cited, append-only "
                        "sign-off evidence, its sha256 recorded in the report that "
                        "measured it: either the generator regressed, or the "
                        "schematic deck it renders from moved, or the change is "
                        "deliberate and the evidence measured against the old body "
                        "must be re-run and re-cited.",
                    )

    def test_pex_requests_carry_the_unsharded_matrix(self) -> None:
        pex = CORE_KLT / "pex"
        nominal = json.loads((pex / "request-nominal.json").read_text())
        stretch = json.loads((pex / "request-stretch.json").read_text())

        self.assertEqual(
            [p["name"] for p in nominal["corners"]["process"]],
            ["tt", "ff", "ss", "fs", "sf"],
        )
        self.assertEqual(nominal["corners"]["temperature_c"], [-40.0, 27.0, 125.0])
        self.assertEqual([p["name"] for p in stretch["corners"]["process"]],
                         ["tt", "ff", "ss", "fs", "sf"])
        self.assertEqual(stretch["corners"]["temperature_c"], [-40.0, 27.0, 125.0])

        # The hierarchical diagnostic probe has no equivalent in the flat
        # extracted netlist and must stay dropped from the PEX requests.
        for req in (nominal, stretch):
            names = [m["name"] for m in req["measurements"]]
            self.assertNotIn("uvlo_lockout_at_in_high", names)

    def test_shard_and_pex_limits_follow_the_schematic_manifest(self) -> None:
        """The nine committed requests carry their manifest's bounds, the
        two ratified exceptions aside.

        Which nine is the index's (``_tracked_requests``) -- the selection
        the byte-for-byte test holds their generator to -- so an untracked
        scratch copy beside a committed one is no request here. Each is
        still read as it stands in the working tree.

        Read off the committed tree alone. The manifest edit -- the
        source-current floor tightened at both tiers under an added ceiling
        -- runs through ``DriveRequestsFollowTheManifestUvloProbes``'s
        combined sandbox, which holds the nine regenerated requests to
        these committed documents under it.
        """
        manifest = CORE_KLT.parent / "testbench" / "tb.json"
        checks = json.loads(manifest.read_text())["checks"]
        drive_rows = {
            "trise_s",
            "tfall_s",
            "tpdlh_s",
            "tpdhl_s",
            "ipeak_source_a",
            "ipeak_sink_a",
        }
        exceptions = {
            "request-nominal-ss-cold-low.json": {"ipeak_source_a": {"min": 0.45}},
            "request-stretch-hot-slow.json": {"ipeak_sink_a": {"min": 0.85}},
        }
        tracked = _tracked_requests()
        drive = CORE_KLT.relative_to(SIM).as_posix()
        for rel in (*tracked[drive], *tracked[f"{drive}/pex"]):
            path = SIM / rel
            with self.subTest(request=path):
                req = json.loads(path.read_text())
                graded = {
                    m["name"]: m["limits"] for m in req["measurements"] if "limits" in m
                }
                self.assertEqual(graded.keys(), drive_rows)
                for name, limits in graded.items():
                    check = checks[name]
                    if path.name.startswith("request-stretch"):
                        check = {**check, **check.get("stretch", {})}
                    expected = {
                        side: check[side]
                        for side in ("min", "max")
                        if check.get(side) is not None
                    }
                    expected.update(exceptions.get(path.name, {}).get(name, {}))
                    self.assertEqual(limits, expected, name)


class TypicalHysteresisRequestIsTheCharacterisationAtOnePoint(unittest.TestCase):
    """The graded hysteresis request is the characterisation at the typical point.

    T1 item 5's ``input_hysteresis`` row is graded by
    ``input-transfer-characteristic/klt/request-hysteresis-typical.json``
    (issue #1260). Decision record 0001 Decision 2 states the band as a
    typical value only, and a ``klt sim`` limit holds at every corner of its
    request, so the row cannot cite the fifteen-point characterisation:
    bound as it is, the row would fail a receiver that meets the band at
    typical and not at some other corner. What the graded request may differ
    in is its corner set and its spec-row tag and nothing else -- its limit,
    its steps and its reported rows are the characterisation's own, or the
    row is graded against a method the committed evidence did not measure.

    Both are read off the committed documents, so the ratified figures stay
    held. The behavioural test edits the band in a sandbox and reads both
    requests back: the one check that can tell a limit read off the generator
    from a copy that agrees with it today.
    """

    DIRECTORY = "input-transfer-characteristic/klt"
    SCRIPT = f"{DIRECTORY}/gen_requests.py"
    CHARACTERISATION = "request-hysteresis.json"
    TYPICAL = "request-hysteresis-typical.json"
    # The two quasi-static widths, at IN_DRV and at OUT, are the graded rows.
    WIDTHS = ("ramp1ms_indrv_width_v", "ramp1ms_out_width_v")

    def _committed(self, name: str) -> dict:
        return json.loads((SIM / self.DIRECTORY / name).read_text())

    @staticmethod
    def _graded(document: dict) -> dict[str, dict]:
        """The limit-bearing derived rows of a hysteresis request, by name."""
        return {row["name"]: row for row in document["measurements"] if "limits" in row}

    @staticmethod
    def _ungraded(document: dict) -> list[dict]:
        return [row for row in document["measurements"] if "limits" not in row]

    def test_the_graded_request_is_the_characterisation_at_the_typical_point(
        self,
    ) -> None:
        characterisation = self._committed(self.CHARACTERISATION)
        typical = self._committed(self.TYPICAL)

        # The method: the same body and the same three ramp steps, verbatim.
        self.assertEqual(typical["netlist"], characterisation["netlist"])
        self.assertEqual(typical["analysis_steps"], characterisation["analysis_steps"])

        # The rows: the same names in the same order, the ungraded ones identical.
        self.assertEqual(
            [row["name"] for row in typical["measurements"]],
            [row["name"] for row in characterisation["measurements"]],
        )
        self.assertEqual(self._ungraded(typical), self._ungraded(characterisation))

        # The graded rows: the two quasi-static widths at the characterisation's
        # own limit, each tagged with the item-5 row it grades.
        graded, bound = self._graded(characterisation), self._graded(typical)
        self.assertEqual(tuple(graded), self.WIDTHS)
        for name in self.WIDTHS:
            self.assertEqual(
                {key: value for key, value in bound[name].items() if key != "spec_row"},
                graded[name],
                name,
            )
            self.assertEqual(
                list(bound[name]), ["name", "unit", "spec_row", "expr", "limits"], name
            )
        self.assertEqual(
            {bound[name]["spec_row"] for name in self.WIDTHS}, {"input_hysteresis"}
        )

        # The limit is decision record 0001 Decision 2's: 10 % of the logic
        # rail's nominal 3.3 V.
        self.assertEqual(
            [bound[name]["limits"] for name in self.WIDTHS],
            [{"min": 0.33}, {"min": 0.33}],
        )

        # The corners: `tt` / 27 C, both rails nominal -- one of the
        # characterisation's own points -- and nothing else.
        axes, full = typical["corners"], characterisation["corners"]
        self.assertEqual([entry["name"] for entry in axes["process"]], ["tt"])
        self.assertEqual(
            axes["process"][0]["sections"],
            next(entry["sections"] for entry in full["process"] if entry["name"] == "tt"),
        )
        self.assertEqual(axes["temperature_c"], [27.0])
        self.assertIn(27.0, full["temperature_c"])
        self.assertEqual(
            axes["supply_v"], {"vsup_logic": [3.3], "vsup_drv": [5.0]}
        )
        self.assertEqual(axes["supply_v"], full["supply_v"])

    def test_the_band_is_one_definition_in_both_requests(self) -> None:
        """Editing the band moves both requests' graded limits together.

        ``HYSTERESIS_TYP_V`` is the volts figure each request grades, so set
        above the entry point in the sandbox it reaches both: each regenerated
        request carries the edited minimum on the same two rows and nothing
        else of either moves, while ``request-levels.json`` keeps its
        committed bytes.
        """
        edit = _install_above_entry_point(self.SCRIPT, "HYSTERESIS_TYP_V = 0.66")
        documents = _regenerate_under_edit(
            self,
            self.SCRIPT,
            self.DIRECTORY,
            edit,
            (self.CHARACTERISATION, self.TYPICAL),
        )
        for name, (before, after) in documents.items():
            with self.subTest(request=name):
                self.assertEqual(
                    {row: r["limits"] for row, r in self._graded(after).items()},
                    {row: {"min": 0.66} for row in self._graded(before)},
                )
                self.assertEqual(self._ungraded(after), self._ungraded(before))


def _deck_cards(body: pathlib.Path) -> list[str]:
    """The deck's cards: its lines below the comments."""
    return [
        line
        for line in body.read_text().splitlines()
        if line and not line.startswith("*")
    ]


class StartupGeneratorRendersTheVariantDecks(unittest.TestCase):
    """The study's variant trip and response bodies come from the #457 pair.

    The byte comparison holds each rendered body to its committed bytes, and
    ``UvloGeneratorsShareTheTripRequest`` reads the enlarged pair's body off
    the committed files -- neither can tell a body rendered from
    ``body-bandgap-trip.spice`` from one typed out in full beside it that
    agrees with it today (issue #1273). So the shared load card is edited in
    the sandbox's source deck and the bodies are read back: the edit reaches
    every trip body -- the mismatch-budget body included, which is the
    PDK-resistor trip body instrumented -- in that one card and nothing
    else, each variant keeping its own DUT ``.include`` and the slow deck its
    own triangle; the response bodies, whose source is the other deck, and
    every request keep their committed bytes. A source deck without a card
    the study documents is refused before any write.
    """

    GENERATOR = "uvlo-reference-study/klt/gen_startup_requests.py"
    DIRECTORY = "uvlo-reference-study/klt"
    SOURCE = "body-bandgap-trip.spice"
    RESPONSE_SOURCE = "body-bandgap-response.spice"
    BUDGET_BODY = "body-bandgap-pdk-r-budget.spice"
    #: The load card every trip body shares with the source deck.
    LOAD = "rpu VDD_DRV OUT 100k"
    EDITED_LOAD = "rpu VDD_DRV OUT 120k"
    IDEAL_DUT = '.include "../uvlo_bandgap_ref.spice"'
    HARNESS_RAMP = "vsup VDD_DRV 0 pwl(0 0 20u 6 40u 0)"
    SLOW_RAMP = "vsup VDD_DRV 0 pwl(0 0 200u 6 400u 0)"
    #: Each trip variant with the two cards that are its own: the DUT it
    #: includes and the triangle it drives.
    TRIP_VARIANTS = (
        ("body-trip.spice", '.include "../uvlo_stacked_ref.spice"', HARNESS_RAMP),
        (
            "body-bandgap-pdk-r-trip.spice",
            '.include "../uvlo_bandgap_ref_pdk_r.spice"',
            HARNESS_RAMP,
        ),
        (
            "body-bandgap-pdk-r-bigpair-trip.spice",
            '.include "../uvlo_bandgap_ref_pdk_r_bigpair.spice"',
            HARNESS_RAMP,
        ),
        (
            "body-bandgap-pdk-r-bigmirror-trip.spice",
            '.include "../uvlo_bandgap_ref_pdk_r_bigmirror.spice"',
            HARNESS_RAMP,
        ),
        (
            "body-bandgap-pdk-r-bigmirror-lmos-trip-slow.spice",
            '.include "../uvlo_bandgap_ref_pdk_r_bigmirror_lmos.spice"',
            SLOW_RAMP,
        ),
        (
            "body-bandgap-pdk-r-trip-slow.spice",
            '.include "../uvlo_bandgap_ref_pdk_r.spice"',
            SLOW_RAMP,
        ),
        (
            "body-bandgap-pdk-r-1k-trip.spice",
            '.include "../uvlo_bandgap_ref_pdk_r_1k.spice"',
            HARNESS_RAMP,
        ),
        (
            "body-bandgap-pdk-r-1k-trip-slow.spice",
            '.include "../uvlo_bandgap_ref_pdk_r_1k.spice"',
            SLOW_RAMP,
        ),
    )
    RESPONSE_BODIES = (RESPONSE_SOURCE, "body-bandgap-pdk-r-response.spice")
    #: The two cards the study documents a variant by, each moved in the
    #: sandbox source deck in turn: the DUT every variant includes or
    #: swaps, and the triangle the slow deck re-times.
    REFUSED_EDITS = (
        (IDEAL_DUT, '.include "../uvlo_bandgap_ref_nokick.spice"'),
        (HARNESS_RAMP, "vsup VDD_DRV 0 pwl(0 0 30u 6 60u 0)"),
        (HARNESS_RAMP, f"* {HARNESS_RAMP}\nvsup VDD_DRV 0 pwl(0 0 30u 6 60u 0)"),
        (IDEAL_DUT, f"* {IDEAL_DUT}"),
        (HARNESS_RAMP, f"{HARNESS_RAMP}\n  {HARNESS_RAMP}"),
        (IDEAL_DUT, IDEAL_DUT + "\n" + IDEAL_DUT.replace(" ", "  ")),
    )

    def test_a_shared_load_edit_reaches_every_trip_body_in_that_card_alone(
        self,
    ) -> None:
        """The source deck's ``rpu`` card edited in the sandbox: every trip
        body, including the 1k variants and the budget body, is its committed
        cards with that one card replaced, each variant still carrying its
        own DUT ``.include`` and its own triangle; the two response bodies
        and every request keep their committed bytes."""

        def edit(tmp: pathlib.Path) -> None:
            source = tmp / self.DIRECTORY / self.SOURCE
            text = source.read_text()
            self.assertEqual(text.count(self.LOAD), 1)
            source.write_text(text.replace(self.LOAD, self.EDITED_LOAD))

        tmp = _run_in_sandbox(self, self.GENERATOR, edit)
        klt = tmp / self.DIRECTORY
        moved = (self.BUDGET_BODY,) + tuple(name for name, _, _ in self.TRIP_VARIANTS)
        for name in moved:
            with self.subTest(body=name):
                committed = _deck_cards(STARTUP_KLT / name)
                self.assertEqual(
                    _deck_cards(klt / name),
                    [
                        self.EDITED_LOAD if card == self.LOAD else card
                        for card in committed
                    ],
                )
        for name, include, ramp in self.TRIP_VARIANTS:
            with self.subTest(body=name):
                cards = _deck_cards(klt / name)
                self.assertEqual(cards.count(include), 1)
                self.assertEqual(cards.count(ramp), 1)
        for name in self.RESPONSE_BODIES:
            with self.subTest(body=name):
                self.assertEqual(
                    (klt / name).read_bytes(), (STARTUP_KLT / name).read_bytes()
                )
        written = _written_requests(tmp, self.DIRECTORY)
        self.assertEqual(written, _tracked_requests()[self.DIRECTORY])
        for rel in written:
            with self.subTest(request=rel):
                self.assertEqual((tmp / rel).read_bytes(), (SIM / rel).read_bytes())

    def test_a_missing_or_ambiguous_active_card_writes_nothing(self) -> None:
        """A refused source names the expected card and leaves every output absent."""
        # An extra no-kick include becomes ambiguous only when the 1k
        # negative control is derived from the rendered gate-3 control.
        nokick = '.include "../uvlo_bandgap_ref_nokick.spice"'
        edits = [(card, edit, card) for card, edit in self.REFUSED_EDITS]
        edits.append((self.IDEAL_DUT, f"{self.IDEAL_DUT}\n{nokick}", nokick))
        for committed, edited, expected in edits:
            with self.subTest(card=committed, edit=edited):
                tmp = _stage_generator(self, self.GENERATOR)
                source = tmp / self.DIRECTORY / self.SOURCE
                text = source.read_text()
                self.assertEqual(text.count(committed), 1)
                source.write_text(text.replace(committed, edited))
                proc = _run_generator(tmp, self.GENERATOR)
                self.assertNotEqual(
                    proc.returncode,
                    0,
                    f"a missing or ambiguous {expected} must fail generation, but "
                    f"it exited 0:\n{proc.stdout}\n{proc.stderr}",
                )
                self.assertIn(expected, proc.stderr)
                written = _written_files(tmp / self.DIRECTORY)
                self.assertEqual(
                    [
                        name
                        for name in written
                        if name.startswith(("body-", "request-", "campaign-"))
                    ],
                    sorted((self.SOURCE, self.RESPONSE_SOURCE)),
                    "a refused generator must write nothing",
                )


class StartupGeneratorRendersTheStartupDecks(unittest.TestCase):
    """The study's twelve startup bodies come from the #457 trip boundary.

    Each startup body is the #457 trip body's cards from its ``.options``
    on -- the boundary condition the twelve stimuli are held to -- under
    its own header, with the triangle replaced by the deck's supply card
    and, for the negative control, the DUT include by the MKICK-deleted
    copy (issue #1279). The byte comparison holds each rendered body to its
    committed bytes, and ``StartupRequestsAreNamedForTheirDecks`` reads each
    request's deck off the committed requests: neither can tell a body
    rendered from ``body-bandgap-trip.spice`` from one typed out in full
    beside it, so a load or an option edited in the source deck could reach
    the trip envelopes and leave the startup grid -- the negative control
    included -- on the old boundary.

    So the shared load card is edited in the sandbox's source deck and the
    bodies are read back: the edit reaches every startup body in that one
    card alone, each keeping its header and its own supply card, and the
    negative control still differs from the 2.0 V dead-init case, below the
    header, in its DUT include alone. Every request keeps its committed
    bytes. A second run reads which bodies the generator renders: the
    twelve stimuli on each DUT that the startup requests run, and no other.
    """

    GENERATOR = "uvlo-reference-study/klt/gen_startup_requests.py"
    DIRECTORY = "uvlo-reference-study/klt"
    SOURCE = "body-bandgap-trip.spice"
    #: The load card every startup body shares with the source deck, and
    #: the edit each of the twelve must carry.
    LOAD = "rpu VDD_DRV OUT 100k"
    EDITED_LOAD = "rpu VDD_DRV OUT 120k"
    IDEAL_DUT = '.include "../uvlo_bandgap_ref.spice"'
    NOKICK_DUT = '.include "../uvlo_bandgap_ref_nokick.spice"'
    #: Each startup body with the supply card that is its own, typed out:
    #: the stimulus a shared edit must leave in place.
    SUPPLIES = (
        (
            "body-startup-ramp-slow.spice",
            "vsup VDD_DRV 0 pwl(0 0 200u 6 240u 6)",
        ),
        (
            "body-startup-ramp-harness.spice",
            "vsup VDD_DRV 0 pwl(0 0 20u 6 60u 6)",
        ),
        ("body-startup-ramp-fast.spice", "vsup VDD_DRV 0 pwl(0 0 2u 6 60u 6)"),
        (
            "body-startup-ramp-vfast.spice",
            "vsup VDD_DRV 0 pwl(0 0 200n 6 20u 6)",
        ),
        (
            "body-startup-ramp-1ns.spice",
            "vsup VDD_DRV 0 pwl(0 0 500n 0 501n 6 40u 6)",
        ),
        (
            "body-startup-hold-2v0.spice",
            "vsup VDD_DRV 0 pwl(0 0 20u 2 220u 2)",
        ),
        (
            "body-startup-hold-3v0.spice",
            "vsup VDD_DRV 0 pwl(0 0 20u 3 220u 3)",
        ),
        (
            "body-startup-hold-5v0.spice",
            "vsup VDD_DRV 0 pwl(0 0 20u 5 220u 5)",
        ),
        (
            "body-startup-brownout.spice",
            "vsup VDD_DRV 0 pwl(0 0 20u 6 60u 6 60.000001u 1.5 110u 1.5 130u 6 180u 6)",
        ),
        ("body-startup-deadinit-2v0.spice", "vsup VDD_DRV 0 dc 2"),
        ("body-startup-deadinit-5v0.spice", "vsup VDD_DRV 0 dc 5"),
        ("body-startup-deadinit-2v0-nokick.spice", "vsup VDD_DRV 0 dc 2"),
    )
    #: The 2.0 V dead-init case and its negative control.
    CASE = "body-startup-deadinit-2v0.spice"
    CONTROL = "body-startup-deadinit-2v0-nokick.spice"

    def test_a_shared_load_edit_reaches_every_startup_body_in_that_card_alone(
        self,
    ) -> None:
        """The source deck's ``rpu`` card edited in the sandbox: each of
        the twelve bodies on each DUT is its committed text with that one card
        replaced, so its header and every other card are kept and its own
        supply card is still there once; the control's cards are still the
        case's with the DUT include alone swapped; and every request keeps
        its committed bytes."""

        def edit(tmp: pathlib.Path) -> None:
            source = tmp / self.DIRECTORY / self.SOURCE
            text = source.read_text()
            self.assertEqual(text.count(self.LOAD), 1)
            source.write_text(text.replace(self.LOAD, self.EDITED_LOAD))

        tmp = _run_in_sandbox(self, self.GENERATOR, edit)
        klt = tmp / self.DIRECTORY
        for name, supply in self._supplies_on_both_grids():
            with self.subTest(body=name):
                rendered = klt / name
                self.assertTrue(
                    rendered.is_file(),
                    f"{self.GENERATOR} did not render {name} from "
                    f"{self.SOURCE}",
                )
                self.assertEqual(
                    rendered.read_text(),
                    (STARTUP_KLT / name).read_text().replace(
                        self.LOAD, self.EDITED_LOAD
                    ),
                )
                self.assertEqual(_deck_cards(rendered).count(supply), 1)
        case = _deck_cards(klt / self.CASE)
        control = _deck_cards(klt / self.CONTROL)
        self.assertEqual(case.count(self.IDEAL_DUT), 1)
        self.assertEqual(control.count(self.NOKICK_DUT), 1)
        self.assertEqual(
            [self.IDEAL_DUT if card == self.NOKICK_DUT else card for card in control],
            case,
            f"{self.CONTROL} is not {self.CASE} with the DUT include swapped",
        )
        written = _written_requests(tmp, self.DIRECTORY)
        self.assertEqual(written, _tracked_requests()[self.DIRECTORY])
        for rel in written:
            with self.subTest(request=rel):
                self.assertEqual((tmp / rel).read_bytes(), (SIM / rel).read_bytes())

    def test_negative_control_substitutes_only_the_active_cards(self) -> None:
        ramp = "vsup VDD_DRV 0 pwl(0 0 20u 6 40u 0)"

        def annotate(card: str, active: str) -> str:
            return (
                f"* {card}\n  {active}  ; copied from {card}"
                ' for .include "../uvlo_bandgap_ref_pdk_r.spice"'
            )

        def edit(tmp: pathlib.Path) -> None:
            source = tmp / self.DIRECTORY / self.SOURCE
            text = source.read_text()
            for card in (self.IDEAL_DUT, ramp):
                text = text.replace(card, annotate(card, card.replace(" ", "  ", 1)))
            source.write_text(text)

        tmp = _run_in_sandbox(self, self.GENERATOR, edit)
        expected = (STARTUP_KLT / self.CONTROL).read_text()
        for card, active in (
            (self.IDEAL_DUT, self.NOKICK_DUT),
            (ramp, "vsup VDD_DRV 0 dc 2"),
        ):
            expected = expected.replace(f"\n{active}\n", f"\n{annotate(card, active)}\n")
        self.assertEqual((tmp / self.DIRECTORY / self.CONTROL).read_text(), expected)

    def test_the_bodies_rendered_are_the_decks_the_startup_requests_run(self) -> None:
        """Each rendered startup body is the netlist of one request across both grids."""
        tmp = _run_in_sandbox(self, self.GENERATOR)
        rendered = sorted(
            name
            for name in _written_files(tmp / self.DIRECTORY)
            if name.startswith("body-startup-")
        )
        expected = sorted(
            name
            for body, _ in self.SUPPLIES
            for name in (body, *_twins(body, _grid_deck))
        )
        self.assertEqual(rendered, expected)
        decks = sorted(
            json.loads((tmp / self.DIRECTORY / request.name).read_text())["netlist"]
            for infix in STARTUP_PREFIXES
            for request in _tracked_startup_requests(infix)
        )
        self.assertEqual(decks, rendered)

    def _supplies_on_both_grids(self) -> Iterable[tuple[str, str]]:
        """Each stimulus's deck and supply card on every grid: its own, the
        candidate grids' twins and the sweep's."""
        for body, supply in self.SUPPLIES:
            for name in (body, *_twins(body, _grid_deck)):
                yield name, supply


class UvloRequestsRestateTheHarnessScript(unittest.TestCase):
    """The UVLO requests still score what ``run_uvlo_trip.py`` scores.

    ``uvlo-trip-verification/klt/gen_requests.py``'s bounds are the ones
    ``../run_uvlo_trip.py`` grades against. Both import the three scored
    bounds from ``harness/uvlo_limits.py`` rather than each re-typing them
    (``klt`` wants plain numbers in ``limits`` and in the ``.meas`` strings,
    which is why the generator derives its ``{"min", "max"}`` dicts from the
    shared tuples rather than serializing them). This class is the byte-side
    half of the check -- read off the committed requests, which are what the
    sign-off grader actually sees -- while
    ``UvloGradingLimitsHaveOneDefinition`` follows an edit to the shared
    module through the runner's verdicts and both generators' limits.

    ``uvlo-reference-study/klt/gen_startup_requests.py`` grades the DR-0024
    startup grid against the same ratified falling-trip floor, lockout level
    and OUT-low proxy; it imports them from the harness modules the trip
    request is built from rather than re-typing them, and its ramp and hold
    requests are read here the same way.
    """

    @classmethod
    def setUpClass(cls) -> None:
        cls.script = _load_run_uvlo_trip()
        cls.trip = json.loads((UVLO_KLT / "request-trip.json").read_text())
        cls.response = json.loads((UVLO_KLT / "request-response.json").read_text())
        cls.startup_ramp = json.loads(
            (STARTUP_KLT / "request-startup-ramp-slow.json").read_text()
        )
        cls.startup_hold = json.loads(
            (STARTUP_KLT / "request-startup-hold-2v0.json").read_text()
        )

    @staticmethod
    def _measurement(request, name):
        for meas in request["measurements"]:
            if meas["name"] == name:
                return meas
        raise AssertionError(f"no measurement named {name!r}")

    def test_trip_limits_match_run_uvlo_trip_ranges(self) -> None:
        falling_lo, falling_hi = self.script.FALLING_RANGE
        rising_lo, rising_hi = self.script.RISING_RANGE
        self.assertEqual(
            self._measurement(self.trip, "falling_trip_v")["limits"],
            {"min": falling_lo, "max": falling_hi},
        )
        self.assertEqual(
            self._measurement(self.trip, "rising_trip_v")["limits"],
            {"min": rising_lo, "max": rising_hi},
        )
        # Decision record 0001 Decision 4 gives hysteresis a typical value only,
        # so the request must keep reporting it ungraded.
        self.assertNotIn("limits", self._measurement(self.trip, "hysteresis_v"))

    def test_response_limit_matches_run_uvlo_trip_max(self) -> None:
        self.assertEqual(
            self._measurement(self.response, "response_s")["limits"],
            {"max": self.script.RESPONSE_MAX_S},
        )

    def test_measurement_thresholds_match_run_uvlo_trip(self) -> None:
        """The levels baked into the ``.meas`` strings, not just the bounds."""
        lockout = f"v(lockout)={self.script.LOCKOUT_LEVEL_V:g}"
        for name in ("falling_trip_v", "rising_trip_v"):
            self.assertIn(lockout, self._measurement(self.trip, name)["spice"])

        response = self._measurement(self.response, "response_s")["spice"]
        # Timed from the ratified typical falling trip to the shared OUT-low
        # proxy -- see the generator's module docstring for the ~1 ns difference
        # from the harness, which times from each corner's own measured trip.
        self.assertIn(f"VAL={self.script.FALLING_TYP:g} FALL=1", response)
        self.assertIn(f"VAL={self.script.OUT_LOW_V:g} FALL=1", response)

    def test_temperature_axis_matches_run_uvlo_trip(self) -> None:
        for request in (self.trip, self.response):
            self.assertEqual(request["corners"]["temperature_c"], self.script.TEMPS)

    def test_startup_ramp_and_hold_restate_run_uvlo_trip(self) -> None:
        """The DR-0024 startup grid grades against the same ratified numbers.

        Read off a slow ramp (release crossing graded against the falling-trip
        window floor, its WHEN thresholds at the lockout level) and a stuck
        2.0 V rail (asserted state graded against the lockout level and the
        OUT-low proxy): gen_startup_requests.py's release floor, lockout
        level, OUT-low proxy and temperature axis are the ones
        run_uvlo_trip.py scores with.
        """
        lockout = f"v(lockout)={self.script.LOCKOUT_LEVEL_V:g}"
        self.assertEqual(
            self._measurement(self.startup_ramp, "release_v")["limits"],
            {"min": self.script.FALLING_RANGE[0]},
        )
        for name in ("release_v", "assert_v"):
            self.assertIn(
                lockout, self._measurement(self.startup_ramp, name)["spice"]
            )
        self.assertEqual(
            self._measurement(self.startup_hold, "lockout_min")["limits"],
            {"min": self.script.LOCKOUT_LEVEL_V},
        )
        self.assertEqual(
            self._measurement(self.startup_hold, "out_max")["limits"],
            {"max": self.script.OUT_LOW_V},
        )
        for request in (self.startup_ramp, self.startup_hold):
            self.assertEqual(
                request["corners"]["temperature_c"], self.script.TEMPS
            )


class UvloGradingLimitsHaveOneDefinition(unittest.TestCase):
    """The runner's verdicts and both generators' limits read one definition.

    ``run_uvlo_trip.py`` and ``klt/gen_requests.py`` both import
    ``harness/uvlo_limits.py``. A literal copy of DR-0001's scored bounds in
    each would agree only because ``UvloRequestsRestateTheHarnessScript``
    compared the committed request bytes with the runner's constants -- a
    check that fires after the two sources have already diverged. That class
    stays as the byte-side half; this one holds every use site to
    the shared module from what it grades: the standalone runner's three
    per-corner verdicts, the trip limits both generators' requests carry
    (``harness/klt_uvlo.py``'s, the shared trip builder both bind), the
    response maximum the sign-off request and the study's candidate
    response requests carry (the shared response builder's) and the
    reference study's release floor.

    The one behavioural test edits the shared limits and reads the verdicts
    and the requests back -- the committed limits read off the same use
    sites first, so the ratified figures stay held -- and is the one check
    that can tell a limit *read* off the harness from a stale copy that agrees
    with it today.

    ``test_the_response_deck_target_follows_the_shared_limit`` makes the same
    edit and reads the rendered deck's ``<500ns`` target back: the deck
    comment reads the shared limit, so a ratified change moves the record's
    target paragraph and the deck statement together.
    """

    # The generated JSON must reflect a change to both ends of each trip window
    # as well as the response maximum.
    PATCHED = {
        "FALLING_RANGE": (3.7, 4.0),
        "RISING_RANGE": (4.0, 4.3),
        "RESPONSE_MAX_S": 100e-9,
    }
    # One synthetic corner: inside all three committed windows -- the figures
    # ``UvloRecordStatesThisRunsVerdict`` renders -- so it passes as committed
    # and fails on whichever limit is edited.
    RESULT = {
        "hysteresis": {"falling_v": 3.6, "rising_v": 3.9, "hysteresis_v": 0.3},
        "response": {"response_s": 150e-9, "note": ""},
    }
    @classmethod
    def setUpClass(cls) -> None:
        cls.limits = _load_harness_uvlo_limits()
        cls.uvlo = _load_harness_klt_uvlo()
        cls.script = _load_run_uvlo_trip()

    def _verdicts(self, script) -> dict:
        """``build_record``'s per-metric verdict on the synthetic corner.

        The record needs a result at every corner of the runner's grid, so
        the same one stands at each; one corner's verdicts are read.
        """
        results = {
            (section, temp): self.RESULT
            for section in script.SECTIONS
            for temp in script.TEMPS
        }
        _, verdicts = script.build_record(
            "20260102-030405-abcdef0",
            datetime.datetime(2026, 1, 2, 3, 4, 5, tzinfo=datetime.timezone.utc),
            SimpleNamespace(variant="gf180mcuD", path="/nonexistent/gf180mcuD"),
            "ngspice-47 : fake",
            results,
        )
        return verdicts[(script.SECTIONS[0], script.TEMPS[0])]

    def _assert_written_limits(self, limits) -> None:
        """Read the graded limits from the files each generator's main writes."""
        falling_min, falling_max = limits.FALLING_RANGE
        rising_min, rising_max = limits.RISING_RANGE
        trip = {
            "falling_trip_v": {"min": falling_min, "max": falling_max},
            "rising_trip_v": {"min": rising_min, "max": rising_max},
        }
        response = {"response_s": {"max": limits.RESPONSE_MAX_S}}
        signoff = {
            "request-trip.json": trip,
            "request-response.json": response,
        }
        study = {
            "request-trip.json": trip,
            "request-bandgap-trip.json": trip,
            "request-bandgap-pdk-r-trip.json": trip,
            "request-bandgap-pdk-r-budget.json": trip,
            "request-bandgap-pdk-r-mirror.json": trip,
            "request-bandgap-pdk-r-trip-mc0.json": trip,
            "request-bandgap-pdk-r-bigpair-trip.json": trip,
            "request-bandgap-pdk-r-bigpair-trip-mc0.json": trip,
            "request-bandgap-pdk-r-bigmirror-trip.json": trip,
            "request-bandgap-pdk-r-bigmirror-trip-mc0.json": trip,
            "request-bandgap-pdk-r-bigmirror-headroom.json": trip,
            "request-bandgap-pdk-r-trip-slow.json": trip,
            "request-bandgap-response.json": response,
            "request-bandgap-pdk-r-response.json": response,
            "request-startup-ramp-slow.json": {"release_v": {"min": falling_min}},
            "request-startup-brownout.json": {"rerelease_v": {"min": falling_min}},
        }
        for generator, requests in (
            (_load_uvlo_trip_generator(), signoff),
            (_load_startup_generator(), study),
        ):
            with tempfile.TemporaryDirectory() as tmpdir:
                output = pathlib.Path(tmpdir)
                with mock.patch.object(generator, "HERE", output):
                    generator.main()
                for filename, expected in requests.items():
                    with self.subTest(generator=generator.__name__, request=filename):
                        rows = json.loads((output / filename).read_text())["measurements"]
                        actual = {
                            row["name"]: row.get("limits")
                            for row in rows
                            if row["name"] in expected
                        }
                        self.assertEqual(actual, expected)

    def test_shared_limits_move_the_verdicts_and_the_requests(self) -> None:
        passing = {
            "falling": "PASS",
            "rising": "PASS",
            "response": "PASS",
            "overall": "PASS",
        }
        self.assertEqual(self._verdicts(self.script), passing)

        # Move one endpoint at a time past the reading. In each maximum case
        # the committed minimum still admits the reading.
        falling_min, falling_max = self.limits.FALLING_RANGE
        rising_min, rising_max = self.limits.RISING_RANGE
        cases = (
            ("FALLING_RANGE", "falling", "min", (3.7, falling_max)),
            ("FALLING_RANGE", "falling", "max", (falling_min, 3.5)),
            ("RISING_RANGE", "rising", "min", (4.0, rising_max)),
            ("RISING_RANGE", "rising", "max", (rising_min, 3.8)),
            ("RESPONSE_MAX_S", "response", "max", self.PATCHED["RESPONSE_MAX_S"]),
        )
        for name, metric, bound, value in cases:
            with self.subTest(verdict=metric, bound=bound):
                with mock.patch.object(self.limits, name, value):
                    moved = self._verdicts(_load_run_uvlo_trip())
                self.assertEqual(
                    moved,
                    {**passing, metric: "FAIL", "overall": "FAIL"},
                    f"editing {name} to {value!r} should fail only the {metric} verdict",
                )

        with self.subTest(limits="committed"):
            self._assert_written_limits(self.limits)
        patched = SimpleNamespace(**self.PATCHED)
        for name in ("FALLING_RANGE", "RISING_RANGE"):
            for committed_bound, patched_bound in zip(
                getattr(self.limits, name), getattr(patched, name)
            ):
                self.assertNotEqual(committed_bound, patched_bound, name)
        with mock.patch.multiple(self.limits, **self.PATCHED):
            # klt_uvlo binds the trip limits and the response maximum at
            # import, as the study binds its release floor, so the shared
            # builder is re-loaded on top of the patched module before the
            # generators that import it. The cleanup reload puts the
            # committed limits back once the patch is undone.
            self.addCleanup(importlib.reload, self.uvlo)
            importlib.reload(self.uvlo)
            with self.subTest(limits="patched"):
                self._assert_written_limits(patched)

    def test_the_response_deck_target_follows_the_shared_limit(self) -> None:
        """The target ``_response_deck``'s comment states is ``RESPONSE_MAX_S``.

        The comment is rendered from the shared limit the way the record's
        target paragraph renders it, in nanoseconds. Checked by output, as
        the verdicts above are: the limit is changed on the shared module,
        the runner is re-loaded on top of it and the response deck rendered
        again -- the target comment moves, and nothing else in the deck does.
        The default deck's bytes are ``UvloStimulusWaveformsHaveOneDefinition``'s
        to pin.
        """
        committed = self.script._response_deck(_committed_uvlo_dut())
        patched = self.PATCHED["RESPONSE_MAX_S"]

        def target(limit: float) -> str:
            return (
                f"* record 0001 Decision 5's <{limit * 1e9:g}ns response-time "
                "target.\n"
            )

        old, new = target(self.limits.RESPONSE_MAX_S), target(patched)
        self.assertNotEqual(new, old)
        self.assertEqual(committed.count(old), 1, old)
        with mock.patch.object(self.limits, "RESPONSE_MAX_S", patched):
            rendered = _load_run_uvlo_trip()._response_deck(_committed_uvlo_dut())
        self.assertEqual(
            rendered,
            committed.replace(old, new),
            f"editing RESPONSE_MAX_S to {patched!r} did not move the response "
            f"deck's target comment to {new!r}, and nothing else",
        )


class SyntheticUvloRecord(unittest.TestCase):
    """The shared fixture of the classes that render the standalone UVLO record.

    ``_render`` is ``build_record`` over ``script``'s whole grid of passing
    synthetic corners (3.6 V falling / 3.9 V rising / 0.3 V hysteresis /
    150 ns), ``rising_v_by_corner`` replacing the rising voltage at the
    corners it names; ``_targets_paragraph`` reads the DR-0001 Decision 4/5
    targets back off the rendered body, the copy a reader sees, and
    requires them exactly once. The record tests read the paragraph off the
    record ``build_record`` renders, never the runner's private renderer: a
    dropped line that inserts the paragraph into ``build_record``'s results
    section must fail them. ``_sites`` renders the hysteresis deck, the
    response deck and the record over the committed DUT -- the three places
    that state a setting both decks and the record share. A fixture, not a
    test: no ``test_*`` method is defined here.
    """

    RECORD_ID = "20260102-030405-abcdef0"
    TARGETS_PREFIX = "Decision record 0001 Decision 4:"

    @classmethod
    def setUpClass(cls) -> None:
        cls.script = _load_run_uvlo_trip()

    def _render(
        self, rising_v_by_corner: dict | None = None, script=None
    ) -> tuple[str, dict]:
        """``build_record``'s ``(body, verdicts)``; ``script`` is the runner to render."""
        s = self.script if script is None else script
        results = {}
        for section in s.SECTIONS:
            for temp in s.TEMPS:
                results[(section, temp)] = {
                    "hysteresis": {
                        "falling_v": 3.6,
                        "rising_v": (rising_v_by_corner or {}).get((section, temp), 3.9),
                        "hysteresis_v": 0.3,
                    },
                    "response": {"response_s": 150e-9, "note": ""},
                }
        return s.build_record(
            self.RECORD_ID,
            datetime.datetime(2026, 1, 2, 3, 4, 5, tzinfo=datetime.timezone.utc),
            SimpleNamespace(variant="gf180mcuD", path="/nonexistent/gf180mcuD"),
            "ngspice-47 : fake",
            results,
        )

    def _targets_paragraph(self, body: str) -> str:
        """The DR-0001 Decision 4/5 target paragraph a record body carries once."""
        lines = body.split("\n")
        starts = [
            index for index, line in enumerate(lines) if line.startswith(self.TARGETS_PREFIX)
        ]
        self.assertEqual(
            len(starts),
            1,
            f"expected exactly one DR-0001 target paragraph, found {len(starts)} "
            f"lines starting {self.TARGETS_PREFIX!r}",
        )
        start = starts[0]
        end = start + 1
        while end < len(lines) and lines[end].strip(" \t"):
            end += 1
        return "\n".join(lines[start:end])

    def _sites(self, script=None) -> dict[str, str]:
        """The hysteresis deck, the response deck and the record ``script`` renders."""
        s = self.script if script is None else script
        body, _ = self._render(script=s)
        dut = _committed_uvlo_dut()
        return {
            "hysteresis deck": s._hysteresis_deck(dut),
            "response deck": s._response_deck(dut),
            "record": body,
        }


class UvloTypicalFallingTripHasOneDefinition(SyntheticUvloRecord):
    """The runner prose and KLT response trigger read one ``FALLING_TYP``.

    ``run_uvlo_trip.py``'s ``DR0001_TARGETS_PROSE`` and
    ``harness/klt_uvlo.py``'s ``RESPONSE_TRIG_V`` for the response requests'
    ``.meas`` trigger both read ``FALLING_TYP`` from
    ``harness/uvlo_limits.py``: the ratified DR-0001 Decision 4 typical
    falling trip has one definition, while the documented
    response-extraction distinction stays -- the standalone runner times
    from each corner's own measured falling trip, and KLT times from the
    fixed typical value.

    Verified by output rather than source shape: editing
    ``harness/uvlo_limits.py``'s ``FALLING_TYP`` from 3.6 V to 3.7 V moves
    the runner's target paragraph -- read off the record
    ``SyntheticUvloRecord`` renders under the edit -- and
    ``request-response.json``'s one ``.meas`` trigger clause alone, the
    committed phrase and the committed trigger each required exactly once,
    while the runner's ``extract_response`` and the other three UVLO
    requests keep their committed results. The sandbox run and its
    comparison are ``_regenerate_under_edit``'s; what the test reads back
    off the response document stays its own.

    The study's candidate response requests are the same builder's over
    their own bodies, and their report-only divider-tap delay is timed from
    the same trigger: under the same edit both rows of each move in that one
    clause, and every other study request keeps its bytes.
    """

    PATCHED = 3.7
    GENERATOR = "uvlo-trip-verification/klt/gen_requests.py"
    DIRECTORY = "uvlo-trip-verification/klt"
    RESPONSE = "request-response.json"
    STUDY_GENERATOR = "uvlo-reference-study/klt/gen_startup_requests.py"
    STUDY_DIRECTORY = "uvlo-reference-study/klt"
    STUDY_RESPONSES = (
        "request-bandgap-response.json",
        "request-bandgap-pdk-r-response.json",
    )
    # The two rows of a candidate response request timed from the trigger:
    # the graded delay and the report-only divider-tap delay.
    TRIGGERED = ("response_s", "tap_cross_s")

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.limits = _load_harness_uvlo_limits()
        cls.levels = _load_harness_uvlo_levels()

    def test_editing_shared_falling_typ_moves_runner_prose_not_extraction(self) -> None:
        typ = self.limits.FALLING_TYP
        body, _ = self._render()
        committed_prose = self._targets_paragraph(body)
        old_clause = f"falling typ {typ:g}V"
        new_clause = f"falling typ {self.PATCHED:g}V"
        self.assertEqual(committed_prose.count(old_clause), 1)

        resp_log = UvloMeasurementLevelsHaveOneDefinition._response_log()
        corner_falling_v = 3.1
        committed_resp = self.script.extract_response(resp_log, corner_falling_v)

        with mock.patch.object(self.limits, "FALLING_TYP", self.PATCHED):
            moved = _load_run_uvlo_trip()
            moved_body, _ = self._render(script=moved)
            moved_prose = self._targets_paragraph(moved_body)
            moved_resp = moved.extract_response(resp_log, corner_falling_v)

        self.assertEqual(moved_prose, committed_prose.replace(old_clause, new_clause))
        self.assertEqual(moved_resp, committed_resp)
        self.assertAlmostEqual(
            moved_resp["response_s"] * 1e9,
            UvloMeasurementLevelsHaveOneDefinition._expected_response_ns(
                corner_falling_v, self.levels.OUT_LOW_V
            ),
            places=6,
        )

    def test_editing_shared_falling_typ_moves_klt_response_trigger_only(self) -> None:
        typ = self.limits.FALLING_TYP

        def append_typ(tmp: pathlib.Path) -> None:
            shared = tmp / "harness" / "uvlo_limits.py"
            shared.write_text(shared.read_text() + f"\nFALLING_TYP = {self.PATCHED!r}\n")

        committed, regenerated = _regenerate_under_edit(
            self, self.GENERATOR, self.DIRECTORY, append_typ, (self.RESPONSE,)
        )[self.RESPONSE]

        old_trig = f"TRIG v(VDD_DRV) VAL={typ:g} FALL=1"
        new_trig = f"TRIG v(VDD_DRV) VAL={self.PATCHED:g} FALL=1"
        with self.subTest(request=self.RESPONSE):
            (comm_meas,) = committed["measurements"]
            (regen_meas,) = regenerated["measurements"]
            self.assertEqual(comm_meas["spice"].count(old_trig), 1)
            self.assertEqual(
                regen_meas["spice"], comm_meas["spice"].replace(old_trig, new_trig)
            )
            restored = {
                **regenerated,
                "measurements": [{**regen_meas, "spice": comm_meas["spice"]}],
            }
            self.assertEqual(restored, committed)

    def test_editing_shared_falling_typ_moves_the_study_response_triggers(self) -> None:
        """The study generator under the same edit: in each candidate
        response request the graded delay and the divider-tap delay move in
        their one trigger clause -- the two are subtracted in the study, so
        they must start at one instant -- every other row and field stays as
        committed, and every other study request keeps its bytes."""
        typ = self.limits.FALLING_TYP

        def append_typ(tmp: pathlib.Path) -> None:
            shared = tmp / "harness" / "uvlo_limits.py"
            shared.write_text(shared.read_text() + f"\nFALLING_TYP = {self.PATCHED!r}\n")

        documents = _regenerate_under_edit(
            self,
            self.STUDY_GENERATOR,
            self.STUDY_DIRECTORY,
            append_typ,
            self.STUDY_RESPONSES,
        )
        old_trig = f"TRIG v(VDD_DRV) VAL={typ:g} FALL=1"
        new_trig = f"TRIG v(VDD_DRV) VAL={self.PATCHED:g} FALL=1"
        for name, (committed, regenerated) in documents.items():
            with self.subTest(request=name):
                triggered = [
                    row["name"]
                    for row in committed["measurements"]
                    if old_trig in row["spice"]
                ]
                self.assertEqual(triggered, list(self.TRIGGERED))
                self.assertEqual(
                    regenerated["measurements"],
                    [
                        {**row, "spice": row["spice"].replace(old_trig, new_trig)}
                        for row in committed["measurements"]
                    ],
                )
                self.assertEqual(
                    {**regenerated, "measurements": committed["measurements"]},
                    committed,
                )


class UvloMeasurementLevelsHaveOneDefinition(unittest.TestCase):
    """The runner, the KLT generator and the study measure at the same levels.

    ``run_uvlo_trip.py``'s lockout crossing and OUT-low proxy,
    ``klt/gen_requests.py``'s ``.meas`` thresholds and graded limits, and the
    study's startup measurement rows all read ``harness/uvlo_levels.py``.
    This class holds them to it from what they extract and emit, not from
    how their source is written: a one-sided edit would move the crossing in
    one path and leave the other on the old definition -- and, through the
    generator's names, split the standalone sweep from both sets of requests.

    The behavioural checks replace the shared module's levels (1.5 V -> 1.2 V,
    0.5 V -> 0.4 V), load the shared builder and the entry points on top of
    that, and check that the standalone extractors, the trip and response
    requests and every startup measurement row that depends on the levels --
    slow-ramp assert and release, settled lockout, 5 V hold lockout, brownout
    OUT and re-release, graded dead-init, and the two graded states of the
    candidate response requests -- move while the shared builder's own
    response trigger stays where it was. The trip and response builders are
    ``harness/klt_uvlo.py``'s and bind the lockout level and the OUT-low
    proxy for every KLT trip and response request, so the KLT test re-loads
    the shared builder on top of the patched module before the generators
    that import it.
    """

    PATCHED = {"LOCKOUT_LEVEL_V": 1.2, "OUT_LOW_V": 0.4}

    @classmethod
    def setUpClass(cls) -> None:
        cls.levels = _load_harness_uvlo_levels()
        cls.uvlo = _load_harness_klt_uvlo()
        cls.script = _load_run_uvlo_trip()
        cls.gen = _load_uvlo_trip_generator()
        cls.startup = _load_startup_generator()

    @staticmethod
    def _table(header, rows) -> str:
        """One ngspice ``print`` table in the batch-mode ASCII shape
        ``script_helpers.parse_dc_tables`` reads."""
        body = "\n".join(
            f"{i}   " + "   ".join(f"{value:.9e}" for value in row)
            for i, row in enumerate(rows)
        )
        return "Index   " + "   ".join(header) + "\n" + "-" * 72 + "\n" + body + "\n"

    @classmethod
    def _hysteresis_log(cls) -> str:
        """The two print blocks of ``_hysteresis_deck`` over a synthetic corner.

        VDD_DRV is the 0 -> 6 -> 0 V triangle over 40 us; ``lockout`` is a 5 V
        node ramping down through every level in (0, 5) V across 8..12 us (the
        release) and back up across 31..35 us (the trip), so each crossing is
        a linear interpolation with the closed form ``_expected_trips`` states.
        """
        us = 1e-6
        times = [i * us for i in range(41)]
        vdd = [0.3 * (t / us if t <= 20 * us else 40 - t / us) for t in times]
        lockout = []
        for t in times:
            if t <= 8 * us:
                lockout.append(5.0)
            elif t < 12 * us:
                lockout.append(1.25 * (12 - t / us))
            elif t <= 31 * us:
                lockout.append(0.0)
            elif t < 35 * us:
                lockout.append(1.25 * (t / us - 31))
            else:
                lockout.append(5.0)
        return (
            cls._table(
                ("time", "v(vdd_drv)", "v(ndiv)", "v(nref)"),
                [(t, v, v / 2, 1.2) for t, v in zip(times, vdd)],
            )
            + "\n"
            + cls._table(
                ("time", "v(lockout)", "v(uvlo_ok)", "v(out)"),
                [(t, lk, 5.0 - lk, lk) for t, lk in zip(times, lockout)],
            )
        )

    @classmethod
    def _response_log(cls) -> str:
        """The print block of ``_response_deck`` over the same corner.

        VDD_DRV steps 6 -> 1.8 V across the 500..501 ns edge; OUT is a 5 V node
        falling linearly to 0 V across 600..700 ns.
        """
        ns = 1e-9
        times = [i * ns for i in range(2001)]
        rows = [
            (t, 6.0 if t <= 500 * ns else 1.8, 0.0, 5.0 * max(0.0, (700 - t / ns) / 100))
            for t in times
        ]
        return cls._table(("time", "v(vdd_drv)", "v(lockout)", "v(out)"), rows)

    @staticmethod
    def _expected_trips(lockout_level: float) -> tuple[float, float]:
        """``extract_hysteresis`` over ``_hysteresis_log`` at ``lockout_level``:
        VDD_DRV moves 0.3 V per us, ``lockout`` 1.25 V per us, so the release
        crossing sits 0.8 us per volt before 12 us and the trip crossing 0.8 us
        per volt after 31 us."""
        return (0.3 * (12.0 - 0.8 * lockout_level), 0.3 * (9.0 - 0.8 * lockout_level))

    @staticmethod
    def _expected_response_ns(falling_v: float, out_low: float) -> float:
        """``extract_response`` over ``_response_log``, in ns: VDD_DRV falls
        through ``falling_v`` (6 - falling_v) / 4.2 ns into its edge; OUT falls
        through ``out_low`` 20 ns per volt before 700 ns."""
        return (700.0 - 20.0 * out_low) - (500.0 + (6.0 - falling_v) / 4.2)

    def test_shared_levels_move_the_standalone_extraction(self) -> None:
        """``extract_hysteresis`` and ``extract_response`` read the shared levels.

        The synthetic corner is extracted by two copies of the runner: the one
        bound to the committed levels, and one loaded with the shared module
        saying 1.2 V / 0.4 V. Each lands on the closed form of its own levels,
        so it is the levels, not the waveforms, that moved the numbers. The
        response deck is triggered from the corner's own measured falling trip,
        exactly as ``_run_point`` does, so the lockout level reaches it too.
        """
        log, resp_log = self._hysteresis_log(), self._response_log()
        committed = self.script.extract_hysteresis(log)
        committed_resp = self.script.extract_response(resp_log, committed["falling_v"])
        with mock.patch.multiple(self.levels, **self.PATCHED):
            replaced = _load_run_uvlo_trip()
            moved = replaced.extract_hysteresis(log)
            moved_resp = replaced.extract_response(resp_log, moved["falling_v"])

        for extracted, level in (
            (committed, self.levels.LOCKOUT_LEVEL_V),
            (moved, self.PATCHED["LOCKOUT_LEVEL_V"]),
        ):
            rising_v, falling_v = self._expected_trips(level)
            self.assertAlmostEqual(extracted["rising_v"], rising_v, places=9)
            self.assertAlmostEqual(extracted["falling_v"], falling_v, places=9)
        self.assertNotEqual(committed["rising_v"], moved["rising_v"])
        self.assertNotEqual(committed["falling_v"], moved["falling_v"])

        for response, trip_v, out_low in (
            (committed_resp, committed["falling_v"], self.levels.OUT_LOW_V),
            (moved_resp, moved["falling_v"], self.PATCHED["OUT_LOW_V"]),
        ):
            self.assertAlmostEqual(
                response["response_s"] * 1e9,
                self._expected_response_ns(trip_v, out_low),
                places=6,
            )
        self.assertNotEqual(committed_resp["response_s"], moved_resp["response_s"])

    def test_shared_levels_move_the_klt_requests(self) -> None:
        """The trip, response and startup requests all read the shared levels.

        The shared builder, the generator and the reference-study generator are
        loaded with the shared module saying 1.2 V / 0.4 V and asked for their
        measurements. Every ``.meas`` threshold and graded limit that names a
        level moves -- trip, response, below-window holds, slow-ramp assert
        and release, settled lockout, 5 V hold lockout, brownout OUT and
        re-release, graded dead-init, and the candidate response requests'
        released and locked-out states -- while the response trigger
        (``harness/klt_uvlo.py``'s own ``RESPONSE_TRIG_V``, deliberately not
        a shared level) and the non-level limits stay put.
        """
        def by_name(rows):
            return {m["name"]: m for m in rows}

        def snapshot(gen, startup):
            return {
                "trip": by_name(gen.trip()["measurements"]),
                "response": by_name(gen.response()["measurements"]),
                "hold_below": by_name(startup.hold_below("0", "1n")),
                "ramp_slow": by_name(startup.ramp_slow("0", "1n")),
                "hold_5v": by_name(startup.hold_5v("0", "1n")),
                "brownout": by_name(startup.brownout("1n")),
                "deadinit": by_name(startup.deadinit(True, "1n")),
                "response_state": by_name(startup.response_state()),
            }

        committed = snapshot(self.gen, self.startup)
        with mock.patch.multiple(self.levels, **self.PATCHED):
            # klt_uvlo binds the lockout level at import like every other
            # entry point, so the shared builder is re-loaded on top of the
            # patched module before the generators that import it. The cleanup
            # reload puts the committed levels back once the patch is undone.
            self.addCleanup(importlib.reload, self.uvlo)
            importlib.reload(self.uvlo)
            moved = snapshot(_load_uvlo_trip_generator(), _load_startup_generator())

        lockout, out_low = self.PATCHED["LOCKOUT_LEVEL_V"], self.PATCHED["OUT_LOW_V"]
        old_lockout_clause = f"v(lockout)={self.levels.LOCKOUT_LEVEL_V:g}"
        new_lockout_clause = f"v(lockout)={lockout:g}"

        for group, names in (
            ("trip", ("falling_trip_v", "rising_trip_v")),
            ("ramp_slow", ("release_v", "assert_v")),
            ("brownout", ("rerelease_v",)),
        ):
            for name in names:
                with self.subTest(group=group, row=name):
                    self.assertIn(new_lockout_clause, moved[group][name]["spice"])
                    self.assertEqual(
                        moved[group][name]["spice"],
                        committed[group][name]["spice"].replace(
                            old_lockout_clause, new_lockout_clause
                        ),
                    )
                    self.assertNotEqual(
                        moved[group][name]["spice"],
                        committed[group][name]["spice"],
                    )

        response = moved["response"]["response_s"]["spice"]
        committed_response = committed["response"]["response_s"]["spice"]
        self.assertIn(f"TARG v(OUT) VAL={out_low:g} FALL=1", response)
        self.assertNotEqual(response, committed_response)
        self.assertEqual(
            response.partition(" TARG")[0],
            committed_response.partition(" TARG")[0],
            "the response trigger moved with the levels; it is the shared "
            "builder's own (the fixed typical trip), not a shared level",
        )

        for group, row, expected in (
            ("hold_below", "lockout_min", {"min": lockout}),
            ("hold_below", "out_max", {"max": out_low}),
            ("ramp_slow", "lockout_settled", {"max": lockout}),
            ("hold_5v", "lockout_max", {"max": lockout}),
            ("brownout", "hold_out_max", {"max": out_low}),
            ("deadinit", "lockout_min", {"min": lockout}),
            ("deadinit", "out_max", {"max": out_low}),
            ("response_state", "start_lockout_max", {"max": lockout}),
            ("response_state", "end_out_max", {"max": out_low}),
        ):
            with self.subTest(group=group, row=row):
                self.assertEqual(moved[group][row]["limits"], expected)
                self.assertNotEqual(
                    moved[group][row]["limits"],
                    committed[group][row]["limits"],
                )

        for group, row in (
            ("ramp_slow", "release_v"),
            ("brownout", "rerelease_v"),
            ("hold_below", "nvref_settled"),
            ("ramp_slow", "nvref_settled"),
            ("hold_5v", "nvref_settled"),
            ("brownout", "nvref_settled"),
            ("deadinit", "nvref_settled"),
        ):
            with self.subTest(unchanged_limits=(group, row)):
                self.assertEqual(
                    moved[group][row]["limits"],
                    committed[group][row]["limits"],
                )

class UvloSweepAxesHaveOneDefinition(unittest.TestCase):
    """The runner and the KLT generators sweep the harness's own two axes.

    A re-typed axis agrees with ``harness/corners.py`` only until one copy
    is edited, and an edit to one would silently change which corners the
    standalone or the sign-off path exercised. Both entry points read
    the axes off the harness: the process axis as the MOS section of each
    corner in the ordered ``mos`` set, the temperature axis as
    ``DEFAULT_TEMPERATURES_C``; the KLT side's one ``TEMPS`` is
    ``harness/klt_uvlo.py``'s, the UVLO envelope both generators build on.
    This class pins the structure -- both entry points' axes equal the
    harness's, the runner hands exactly those to its campaign, and a harness
    axis edit reaches that campaign and every request both generators write
    -- while the committed-byte comparison still pins the rendered requests.
    """

    # What every committed record and request was measured over: the order is
    # the one the records' corner ids (`typical_-40c_nosupply`, ...) carry.
    SECTIONS = ["typical", "ff", "ss", "fs", "sf"]
    TEMPS = [-40.0, 27.0, 125.0]

    # The edited sandbox fixture's axes, typed out on purpose: the expected
    # axes must not be read off the very sandbox under test. The ordered
    # `mos` set reversed -- as the requests name their corners, and as the
    # runner's first section of each bundle -- and default temperatures that
    # leave 27 C out, so that the study control's single 27 C point is
    # demonstrably its own. `tt`'s first MOS section is replaced by a name no
    # bundle carries: `tt` is last in the reversed order, so a runner that
    # takes the order off the harness but its sections out of a private table
    # hands over the committed `typical` there and fails.
    EDITED_MOS = ["sf", "fs", "ss", "ff", "tt"]
    EDITED_TT_SECTION = "typical-edited"
    EDITED_SECTIONS = ["sf", "fs", "ss", "ff", EDITED_TT_SECTION]
    EDITED_TEMPS = [-40.0, 0.0, 150.0]
    # The two UVLO generators, relative to sim/, whose every written request
    # is read back under the edited fixture.
    GENERATORS = (
        "uvlo-trip-verification/klt/gen_requests.py",
        "uvlo-reference-study/klt/gen_startup_requests.py",
    )
    # The study's negative control: the one request that names its point
    # (`process=["tt"], temps=[27.0]`) and must keep it -- and its twin on the
    # 1k-flavour candidate's grid (issue #1234), the same single point.
    CONTROL = "uvlo-reference-study/klt/request-startup-deadinit-2v0-nokick.json"
    CONTROLS = (
        CONTROL,
        *(
            "uvlo-reference-study/klt/" + twin
            for twin in _twins(pathlib.Path(CONTROL).name)
        ),
    )

    @classmethod
    def setUpClass(cls) -> None:
        cls.corners = _load_harness_corners()
        cls.uvlo = _load_harness_klt_uvlo()
        cls.script = _load_run_uvlo_trip()
        cls.gen = _load_uvlo_trip_generator()

    def _campaign_axes(self, sim: pathlib.Path) -> dict:
        """The two grid axes the runner at ``sim`` hands its campaign.

        Loaded in a subprocess beside ``sim``'s own harness, never in this
        process: ``harness.*`` here is the ``sys.modules``-cached object of
        the real ``sim/`` (``_load_harness``), so a runner loaded from a
        sandbox in-process would still bind the real ``harness.corners`` and
        read the committed axes -- the sandbox edit would never reach it.
        The driver puts the sandbox first on ``sys.path``, replaces
        ``campaign.run_device_main`` and calls the runner's ``main()``. It
        also points the runner's ``DUT`` at a scratch netlist inside the
        sandbox: ``main()`` reads the DUT once before it hands the axes over,
        and the sandbox is ``sim/`` itself, so the path the runner resolves
        from its own place lies outside it.
        """
        driver = """
import importlib.util
import json
import pathlib
import sys
from unittest import mock

sim = pathlib.Path(sys.argv[1]).resolve()
sys.path.insert(0, str(sim))
from harness import campaign

spec = importlib.util.spec_from_file_location(
    "run_uvlo_trip_in_sandbox", sim / "uvlo-trip-verification" / "run_uvlo_trip.py"
)
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)

dut = sim / "scratch-uvlo.spice"
dut.write_text("* scratch DUT for the axis check")
runner.DUT = dut

captured = {}


def fake(**kwargs):
    captured.update(kwargs)
    return 0


with mock.patch.object(campaign, "run_device_main", fake):
    code = runner.main()
print(json.dumps(
    {
        "code": code,
        "process_corners": captured["process_corners"],
        "temperatures_c": captured["temperatures_c"],
    }
))
"""
        proc = subprocess.run(
            [sys.executable, "-c", driver, str(sim)],
            capture_output=True,
            text=True,
            # same isolation stance as _run_in_sandbox
            cwd=sim,
        )
        self.assertEqual(
            proc.returncode,
            0,
            "run_uvlo_trip.py failed to load in its sandbox:\n"
            f"{proc.stdout}\n{proc.stderr}",
        )
        return json.loads(proc.stdout)

    def test_process_axis_is_the_mos_section_of_each_mos_corner(self) -> None:
        """``sections[0]`` -- the MOS-first order the harness documents -- of
        every corner in the ordered ``mos`` set: the standalone deck varies
        the devices, not the passives the full bundles also carry."""
        mos = self.corners.CORNER_SETS["mos"]
        self.assertEqual(
            self.script.SECTIONS,
            [self.corners.CORNERS[name].sections[0] for name in mos],
        )
        self.assertEqual(self.script.SECTIONS, self.SECTIONS)
        # ... and the sign-off requests name the same five corners, so the
        # standalone record and the graded request cover one grid.
        process = self.gen.trip()["corners"]["process"]
        self.assertEqual([entry["name"] for entry in process], list(mos))
        self.assertEqual(
            [entry["sections"][0] for entry in process], self.script.SECTIONS
        )

    def test_temperature_axis_is_the_harness_default_in_both_entry_points(self) -> None:
        self.assertEqual(self.corners.DEFAULT_TEMPERATURES_C, tuple(self.TEMPS))
        for temps in (self.script.TEMPS, self.uvlo.TEMPS):
            self.assertEqual(temps, self.TEMPS)
            self.assertEqual(tuple(temps), self.corners.DEFAULT_TEMPERATURES_C)
        # ... and every sign-off request carries the KLT side's one axis,
        # supply-swept or not.
        for request in (
            self.gen.trip(),
            self.gen.response(),
            self.gen.rail([6.0], {"min": 6.0, "max": 6.0}),
        ):
            self.assertEqual(request["corners"]["temperature_c"], self.uvlo.TEMPS)

    def test_runner_hands_the_harness_axes_to_its_campaign(self) -> None:
        """What reaches ``campaign.run_device_main`` is the ordered pair of
        axes, unchanged by the read."""
        captured: dict = {}

        def fake(**kwargs) -> int:
            captured.update(kwargs)
            return 0

        with mock.patch.object(self.script.harness_campaign, "run_device_main", fake):
            self.assertEqual(self.script.main(), 0)
        self.assertEqual(captured["process_corners"], self.SECTIONS)
        self.assertEqual(captured["temperatures_c"], self.TEMPS)

    def test_a_harness_axis_edit_reaches_the_runner_and_every_request(self) -> None:
        """The one check that tells an axis read off the harness from a
        re-typed copy: change the harness, and every consumer moves.

        At run time ``["typical", "ff", "ss", "fs", "sf"]`` and
        ``[-40.0, 27.0, 125.0]`` compare equal to the derived lists, so the
        checks above cannot tell a derived axis from a re-typed one that
        happens to agree today. The sandbox harness gets both axes edited, its
        default temperatures replaced and its ordered ``mos`` set reversed,
        and its ``tt`` bundle's first MOS section replaced; the three
        consumers run out of that tree: the standalone runner with its
        campaign replaced, and both UVLO generators, whose every written
        request is read back. The runner's process axis is the first section
        of each reversed bundle, so a runner handing over the whole bundle,
        another of its sections or the corner's *name* (``tt``, not
        ``typical``) fails here -- and so does one that takes the order off
        the harness but the sections out of a private table of the committed
        values: ``tt`` comes last in the reversed order, and its section is
        the edited one only if read off the bundle. The study's negative
        control names its ``tt`` / 27 C point explicitly, 27 C being outside
        the edited axis, and keeps it; its ``tt`` entry carries the edited
        section like every other request's.
        """
        tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(tmpdir.cleanup)
        tmp = pathlib.Path(tmpdir.name)
        _mirror_generators(tmp, self.GENERATORS)
        # The runner is no generator, so the mirror does not carry it.
        runner = "uvlo-trip-verification/run_uvlo_trip.py"
        shutil.copy2(SIM / runner, tmp / runner)

        corners = tmp / "harness" / "corners.py"
        corners.write_text(
            corners.read_text()
            + f"\nDEFAULT_TEMPERATURES_C = {tuple(self.EDITED_TEMPS)!r}\n"
            f"\nCORNER_SETS['mos'] = {tuple(self.EDITED_MOS)!r}\n"
            "\nimport dataclasses\n"
            "CORNERS['tt'] = dataclasses.replace(\n"
            "    CORNERS['tt'],\n"
            f"    sections=({self.EDITED_TT_SECTION!r},) + CORNERS['tt'].sections[1:],\n"
            ")\n"
        )

        with self.subTest(consumer="run_uvlo_trip.py"):
            axes = self._campaign_axes(tmp)
            self.assertEqual(axes["code"], 0)
            self.assertEqual(axes["process_corners"], self.EDITED_SECTIONS)
            self.assertEqual(axes["temperatures_c"], self.EDITED_TEMPS)

        tracked = _tracked_requests()
        for script in self.GENERATORS:
            directory = pathlib.Path(script).parent.as_posix()
            with self.subTest(generator=script):
                proc = _run_generator(tmp, script)
                self.assertEqual(
                    proc.returncode,
                    0,
                    f"{script} failed to run:\n{proc.stdout}\n{proc.stderr}",
                )
                written = _written_requests(tmp, directory)
                self.assertEqual(written, tracked[directory])
                for rel in written:
                    with self.subTest(request=rel):
                        if rel in self.CONTROLS:
                            names, temps = ["tt"], [27.0]
                        elif rel == "uvlo-reference-study/klt/request-bandgap-pdk-r-mirror.json":
                            names, temps = ["ss"], [-40.0]
                        else:
                            names, temps = self.EDITED_MOS, self.EDITED_TEMPS
                        grid = json.loads((tmp / rel).read_text())["corners"]
                        self.assertEqual(
                            [entry["name"] for entry in grid["process"]], names
                        )
                        self.assertEqual(grid["temperature_c"], temps)
                        self.assertEqual(
                            [
                                entry["sections"][0]
                                for entry in grid["process"]
                                if entry["name"] == "tt"
                            ],
                            [self.EDITED_TT_SECTION] if "tt" in names else [],
                        )


class UvloGeneratorsShareTheTripRequest(unittest.TestCase):
    """The two UVLO generators build on one trip builder, one response
    builder and one grid.

    The builders live in ``harness/klt_uvlo.py`` and each generator imports
    it directly: a study generator that reached the sign-off trip request by
    loading its sibling testbench's ``klt/gen_requests.py`` by file path, and
    re-implemented the grid to add its own overrides to it, broke study
    regeneration whenever the sign-off script moved or changed what it
    imported at import time.

    The committed-byte comparison runs each generator from a sandbox holding
    the harness and its own script alone, which is what refuses a by-path
    load. This class pins what those bytes cannot show -- that every request
    a generator writes comes from the shared builders, that the study's
    trip requests are the sign-off trip request over each earlier
    candidate's body, and that its response requests are the sign-off
    response request over each ``Vbe``/``dVbe`` candidate's body with the
    study's rows appended -- and reads the optional supply axis off the
    committed sign-off requests. The study's own optional axes -- its process /
    temperature overrides and its initial conditions -- are read off the
    committed startup requests by
    ``StartupDeadInitPairSharesOneRequestDefinition``, not off a ``base()``
    call built here to agree with one of them.

    The two seeded mismatch campaigns (issues #555 and #1183) are read the
    same two ways: off the committed documents, each held to the study's
    trip request over the same body under the campaign's typed fields; and
    in a sandbox, where an edit to the shared trip builder's measurement
    must reach both campaigns as it reaches the trip requests, leaving the
    campaign's own fields and the difference between the two campaigns --
    the DUT -- as committed.

    The shared-builder check wraps ``base``, ``trip`` and ``response`` in
    each sandbox's copy of ``harness/klt_uvlo.py`` and reads the markers off
    every request
    the two CLIs write -- the campaigns among them -- which holds each
    request to the shared builders
    without constraining import style: an identity check on the bound
    objects fails a generator that delegates through a forwarding function
    and passes one that writes the trip requests beside an unused ``trip``
    import. Every comparison reads the committed documents rather than an
    in-process rendering -- a second two-space formatter beside
    ``harness/klt_request.py``'s writer, which the isolated CLI test already
    holds to every committed request byte for byte -- so a generator and an
    expectation built from the same wrapper cannot agree with each other.
    The class loads no builder or generator.
    """

    # Each UVLO generator runs in a sandbox where ``harness/klt_uvlo.py``
    # stamps markers into the generated requests. The sign-off and study trip
    # requests carry the ``trip`` marker alongside ``base``, including the
    # slow-ramp grid, the mismatch diagnostics, the two mismatch campaigns
    # and the 1k-flavour candidate's trip requests (issue #1234). The sign-off
    # and study response requests carry the ``response`` marker. The study's
    # ``over_1k_candidate()`` helper generates the startup twins over the 1k
    # decks.
    GENERATORS = (
        "uvlo-trip-verification/klt/gen_requests.py",
        "uvlo-reference-study/klt/gen_startup_requests.py",
    )
    TRIP_REQUESTS = frozenset(
        {
            "uvlo-trip-verification/klt/request-trip.json",
            "uvlo-reference-study/klt/request-trip.json",
            "uvlo-reference-study/klt/request-bandgap-trip.json",
            "uvlo-reference-study/klt/request-bandgap-pdk-r-trip.json",
            "uvlo-reference-study/klt/request-bandgap-pdk-r-budget.json",
            "uvlo-reference-study/klt/request-bandgap-pdk-r-mirror.json",
            "uvlo-reference-study/klt/request-bandgap-pdk-r-trip-mc0.json",
            "uvlo-reference-study/klt/request-bandgap-pdk-r-bigpair-trip.json",
            "uvlo-reference-study/klt/request-bandgap-pdk-r-bigpair-trip-mc0.json",
            "uvlo-reference-study/klt/request-bandgap-pdk-r-trip-slow.json",
            "uvlo-reference-study/klt/campaign-bandgap-pdk-r.json",
            "uvlo-reference-study/klt/campaign-bandgap-pdk-r-bigpair.json",
            "uvlo-reference-study/klt/campaign-bandgap-pdk-r-bigmirror.json",
            "uvlo-reference-study/klt/request-bandgap-pdk-r-1k-trip.json",
            "uvlo-reference-study/klt/request-bandgap-pdk-r-1k-trip-slow.json",
            "uvlo-reference-study/klt/request-bandgap-pdk-r-bigmirror-trip.json",
            "uvlo-reference-study/klt/request-bandgap-pdk-r-bigmirror-trip-mc0.json",
            "uvlo-reference-study/klt/request-bandgap-pdk-r-bigmirror-headroom.json",
        }
    )
    STUDY_RESPONSES = (
        ("request-bandgap-response.json", "body-bandgap-response.spice"),
        ("request-bandgap-pdk-r-response.json", "body-bandgap-pdk-r-response.spice"),
    )
    RESPONSE_REQUESTS = frozenset(
        {"uvlo-trip-verification/klt/request-response.json"}
        | {f"uvlo-reference-study/klt/{name}" for name, _ in STUDY_RESPONSES}
    )
    # The two mismatch campaigns, each beside the study's trip request over
    # the same body, and the campaign's own fields: the scheduling its
    # reproduce commands name, the Monte Carlo draws and negative control
    # the README records, and the yield analysis's confidence and sample
    # criteria. Typed here rather than read off the generator's builder, so
    # an edit to the campaign fields and a regeneration cannot agree with
    # each other.
    CAMPAIGNS = (
        ("campaign-bandgap-pdk-r.json", "request-bandgap-pdk-r-trip.json"),
        (
            "campaign-bandgap-pdk-r-bigpair.json",
            "request-bandgap-pdk-r-bigpair-trip.json",
        ),
        (
            "campaign-bandgap-pdk-r-bigmirror.json",
            "request-bandgap-pdk-r-bigmirror-trip.json",
        ),
    )
    CAMPAIGN_FIELDS = {
        "remote": {"hosts": _json_number(4)},
        "backend": "batch",
        "monte_carlo": {
            "n": _json_number(1000),
            "seed": _json_number(20261120),
            "vary": "mismatch",
            "seed_scope": "point",
            "mismatch_scale": _json_number(1),
            "k_sigma": _json_number(3),
            "window_scope": "per_corner",
        },
        "negative_control": {
            "description": (
                "2.5x per-instance mismatch sigma (mismatch_scale 2.5), "
                "independently seeded"
            ),
            "monte_carlo": {
                "mismatch_scale": _json_number("2.5"),
                "seed": _json_number(20261121),
            },
        },
        "confidence": _json_number("0.95"),
        "target_ci_halfwidth": _json_number("0.01"),
        "min_samples": _json_number(2),
    }
    BASE_MARKER = "_test_shared_base"
    TRIP_MARKER = "_test_shared_trip"
    RESPONSE_MARKER = "_test_shared_response"

    @classmethod
    def _mark_builders(
        cls,
        base_marker: str,
        trip_marker: str,
        response_marker: str,
        tmp: pathlib.Path,
    ) -> None:
        """Wrap ``base``, ``trip`` and ``response`` in the sandbox's
        ``harness/klt_uvlo.py``.

        The ``edit`` ``_run_in_sandbox`` applies before the generator runs.
        Each wrapper returns the shared builder's request with its marker
        stamped into ``options``. The original ``trip()`` and ``response()``
        look ``base`` up in their module when they run, so each reaches the
        wrapped one and a trip or response request carries both markers.
        """
        module = tmp / "harness" / "klt_uvlo.py"
        module.write_text(
            module.read_text()
            + "\n_unmarked_base, _unmarked_trip = base, trip\n"
            "_unmarked_response = response\n"
            "\n"
            "\n"
            "def base(*args, **kwargs):\n"
            "    request = _unmarked_base(*args, **kwargs)\n"
            f"    request['options'][{cls.BASE_MARKER!r}] = {base_marker!r}\n"
            "    return request\n"
            "\n"
            "\n"
            "def trip(*args, **kwargs):\n"
            "    request = _unmarked_trip(*args, **kwargs)\n"
            f"    request['options'][{cls.TRIP_MARKER!r}] = {trip_marker!r}\n"
            "    return request\n"
            "\n"
            "\n"
            "def response(*args, **kwargs):\n"
            "    request = _unmarked_response(*args, **kwargs)\n"
            f"    request['options'][{cls.RESPONSE_MARKER!r}] = {response_marker!r}\n"
            "    return request\n"
        )

    def test_every_written_request_comes_from_the_shared_builders(self) -> None:
        """The one check that tells a request the shared builders built from
        one that only reproduces their bytes: mark the builders, and read
        the marks off what each CLI writes.

        The byte comparison holds the committed requests still,
        and the parity comparisons below hold the study's trip and response
        requests to the committed sign-off ones -- neither can see whether a
        CLI reached its request through the shared builders or through a
        builder of its own that agrees with them today. Each generator runs
        in its sandbox with the sandbox copy of ``harness/klt_uvlo.py``
        wrapping ``base``, ``trip`` and ``response``, each wrapper stamping a
        marker drawn for this run into the ``options`` of the request it
        returns: a generator that keeps the
        import but builds a request elsewhere leaves the marker off, and one
        that reaches the builder through a forwarding function carries it.
        Every written request must carry ``base``'s marker -- ``trip()`` and
        ``response()`` are built on ``base()``, so the trip and response
        requests carry two each -- and no other request may carry
        ``trip``'s or ``response``'s.
        """
        base_marker, trip_marker, response_marker = (
            uuid.uuid4().hex for _ in range(3)
        )
        tracked = _tracked_requests()
        owned = {
            rel
            for script in self.GENERATORS
            for rel in (
                *tracked[pathlib.Path(script).parent.as_posix()],
                *GENERATED_CAMPAIGNS.get(script, ()),
            )
        }
        self.assertLessEqual(
            self.TRIP_REQUESTS, owned, "a trip request named above is no generator's"
        )
        self.assertLessEqual(
            self.RESPONSE_REQUESTS,
            owned,
            "a response request named above is no generator's",
        )
        for script in self.GENERATORS:
            directory = pathlib.Path(script).parent.as_posix()
            with self.subTest(generator=script):
                tmp = _run_in_sandbox(
                    self,
                    script,
                    partial(
                        self._mark_builders, base_marker, trip_marker, response_marker
                    ),
                )
                written = _written_requests(tmp, directory)
                self.assertEqual(written, tracked[directory])
                for rel in (*written, *GENERATED_CAMPAIGNS.get(script, ())):
                    options = json.loads((tmp / rel).read_text())["options"]
                    with self.subTest(request=rel):
                        self.assertEqual(
                            options.get(self.BASE_MARKER),
                            base_marker,
                            f"{rel} was not built by harness/klt_uvlo.py's base()",
                        )
                        self.assertEqual(
                            options.get(self.TRIP_MARKER),
                            trip_marker if rel in self.TRIP_REQUESTS else None,
                            f"{rel} must be built by harness/klt_uvlo.py's "
                            + ("trip()" if rel in self.TRIP_REQUESTS else "base() alone"),
                        )
                        self.assertEqual(
                            options.get(self.RESPONSE_MARKER),
                            response_marker if rel in self.RESPONSE_REQUESTS else None,
                            f"{rel} must "
                            + ("" if rel in self.RESPONSE_REQUESTS else "not ")
                            + "be built by harness/klt_uvlo.py's response()",
                        )

    def test_every_committed_trip_request_is_the_signoff_request_over_its_body(
        self,
    ) -> None:
        """The ``request-*trip*.json`` beside the startup grid share the
        sign-off trip request. The study's ``request-trip.json`` matches it
        byte for byte. The bandgap, PDK-resistor and enlarged-pair requests
        change the ``netlist``. The slow-ramp grid also starts its falling
        search at the 200 us peak and ends its window at 400 us. Each mc0
        control uses its candidate's request with the 600 s capacity wait, the
        README's reproduce command's ``--wait-for-capacity 600``, with the
        Monte Carlo settings recorded for it -- the README's "Controls" and
        the committed envelope's ``environment.monte_carlo`` -- typed here
        rather than read off the generator's wrapper, so an edit to the
        control and a regeneration cannot agree with each other. The
        enlarged-pair control carries the PDK-resistor control's settings, so
        the two candidates are held to one determinism check. The parsed
        comparisons distinguish JSON booleans from numbers at every depth and
        accept equivalent numeric spellings such as 0 and 0.0.
        """
        signoff_bytes = (UVLO_KLT / "request-trip.json").read_bytes()
        self.assertEqual(
            (STARTUP_KLT / "request-trip.json").read_bytes(), signoff_bytes
        )

        signoff = _parse_request(signoff_bytes)
        for name, netlist in (
            ("request-bandgap-trip.json", "body-bandgap-trip.spice"),
            ("request-bandgap-pdk-r-trip.json", "body-bandgap-pdk-r-trip.spice"),
            (
                "request-bandgap-pdk-r-bigpair-trip.json",
                "body-bandgap-pdk-r-bigpair-trip.spice",
            ),
            (
                "request-bandgap-pdk-r-bigmirror-trip.json",
                "body-bandgap-pdk-r-bigmirror-trip.spice",
            ),
            (
                "request-bandgap-pdk-r-1k-trip.json",
                "body-bandgap-pdk-r-1k-trip.spice",
            ),
        ):
            with self.subTest(request=name):
                self.assertEqual(
                    _parse_request((STARTUP_KLT / name).read_text()),
                    {**signoff, "netlist": netlist},
                )
        for name, netlist in (
            ("request-bandgap-pdk-r-trip-mc0.json", "body-bandgap-pdk-r-trip.spice"),
            (
                "request-bandgap-pdk-r-bigpair-trip-mc0.json",
                "body-bandgap-pdk-r-bigpair-trip.spice",
            ),
            (
                "request-bandgap-pdk-r-bigmirror-trip-mc0.json",
                "body-bandgap-pdk-r-bigmirror-trip.spice",
            ),
        ):
            with self.subTest(request=name):
                self.assertEqual(
                    _parse_request((STARTUP_KLT / name).read_text()),
                    {
                        **signoff,
                        "netlist": netlist,
                        "batch": {
                            **signoff["batch"],
                            "capacity_wait_s": _json_number(600),
                        },
                        "monte_carlo": {
                            "n": _json_number(4),
                            "seed": _json_number(20261122),
                            "vary": "mismatch",
                            "seed_scope": "point",
                            "mismatch_scale": _json_number(0),
                        },
                    },
                )
        slow = STARTUP_KLT / "request-bandgap-pdk-r-trip-slow.json"
        with self.subTest(request=slow.name):
            # The issue's own move: the slow deck's triangle peaks at 200 us
            # and returns to zero at 400 us, so the falling search starts
            # there and the window runs to there -- the committed 10 ns step
            # and every row, limit and corner of the 20 us grid kept.
            falling = signoff["measurements"][0]
            self.assertIn(" TD=20u", falling["spice"])
            self.assertEqual(
                _parse_request(slow.read_text()),
                {
                    **signoff,
                    "netlist": "body-bandgap-pdk-r-trip-slow.spice",
                    "analysis": {"kind": "tran", "args": "10n 400u"},
                    "measurements": [
                        {
                            **falling,
                            "spice": falling["spice"].replace(" TD=20u", " TD=200u"),
                        },
                        *signoff["measurements"][1:],
                    ],
                },
            )
        # The 1k-flavour candidate's slow grid (issue #1234) is that document
        # over its own deck, and nothing else.
        slow_1k = STARTUP_KLT / "request-bandgap-pdk-r-1k-trip-slow.json"
        with self.subTest(request=slow_1k.name):
            self.assertEqual(
                _parse_request(slow_1k.read_text()),
                {
                    **_parse_request(slow.read_text()),
                    "netlist": "body-bandgap-pdk-r-1k-trip-slow.spice",
                },
            )

    def test_each_committed_campaign_is_the_trip_request_under_its_campaign_fields(
        self,
    ) -> None:
        """The two mismatch campaigns are the study's trip requests under
        the campaign's fields, read off the committed documents: each,
        parsed, is the trip request over the same body -- the PDK, the
        engine, the corner grid, the transient and the three measurement
        rows with their limits -- carrying the campaign's scheduling (the
        600 s capacity wait and 2400 s job timeout beside the envelope's
        runner check, four hosts, the batch backend and a 300 s unit
        timeout), its Monte Carlo draws and negative control as the README
        records them, and the yield analysis's confidence and sample
        criteria, all typed in ``CAMPAIGN_FIELDS``. So a campaign grades the
        grid its candidate's trip request is graded on, which is what makes
        study 4 study 3's campaign with the DUT changed; the two campaigns
        differ in the DUT alone, as
        ``test_the_enlarged_pair_experiment_differs_in_the_input_pair_alone``
        reads. The parsed comparisons distinguish JSON booleans from
        numbers at every depth and accept equivalent numeric spellings.
        """
        for campaign, request in self.CAMPAIGNS:
            with self.subTest(campaign=campaign):
                trip = _parse_request((STARTUP_KLT / request).read_text())
                self.assertEqual(
                    _parse_request((STARTUP_KLT / campaign).read_text()),
                    {
                        **trip,
                        **self.CAMPAIGN_FIELDS,
                        "batch": {
                            **trip["batch"],
                            "capacity_wait_s": _json_number(600),
                            "job_timeout_s": _json_number(2400),
                        },
                        "options": {**trip["options"], "timeout_s": _json_number(300)},
                    },
                )

    def test_a_shared_trip_measurement_edit_reaches_both_campaigns(self) -> None:
        """The falling-trip row renamed on the sandbox's shared trip
        builder -- ``FALLING_TRIP_NAME``, the edit
        ``UvloTripAndResponseMeasurementsCarryOneName`` applies -- and the
        study generator run once: in each campaign the three rows are the
        regenerated trip request's over the same body, the row's JSON name
        is the new one and the old one is gone from the document; every
        other field of the campaign -- its scheduling, draws, negative
        control and criteria -- is as committed; and the campaigns
        still differ in ``netlist`` alone. A campaign typed out beside the
        trip contract would have kept the old measurement here while the
        trip requests moved.
        """

        def rename(tmp: pathlib.Path) -> None:
            module = tmp / "harness" / "klt_uvlo.py"
            module.write_text(
                module.read_text() + "\nFALLING_TRIP_NAME = 'falling_v'\n"
            )

        tmp = _run_in_sandbox(
            self, "uvlo-reference-study/klt/gen_startup_requests.py", rename
        )
        klt = tmp / "uvlo-reference-study" / "klt"
        documents = []
        for campaign, request in self.CAMPAIGNS:
            with self.subTest(campaign=campaign):
                committed = json.loads((STARTUP_KLT / campaign).read_text())
                self.assertNotIn("falling_v", json.dumps(committed))
                regenerated = json.loads((klt / campaign).read_text())
                documents.append((committed, regenerated))
                trip = json.loads((klt / request).read_text())
                self.assertEqual(regenerated["measurements"], trip["measurements"])
                self.assertEqual(regenerated["measurements"][0]["name"], "falling_v")
                self.assertNotIn("falling_trip_v", json.dumps(regenerated))
                self.assertEqual(
                    {**regenerated, "measurements": committed["measurements"]},
                    committed,
                )
        (_, baseline), *variants = documents
        for (committed, variant) in variants:
            with self.subTest(campaign=committed["netlist"]):
                self.assertEqual(
                    variant, {**baseline, "netlist": committed["netlist"]}
                )

    def test_the_enlarged_pair_experiment_differs_in_the_input_pair_alone(
        self,
    ) -> None:
        """The input-pair sizing experiment changes one thing, read off the
        committed files: the variant DUT is the PDK-resistor candidate with
        the loop amplifier's two input devices resized at the baseline's
        W/L and nothing else below its header; its trip body is the
        candidate's body including that DUT; and its mismatch campaign is
        the candidate's campaign -- draws, seeds, corner sections, ramp,
        limits and negative control -- over that body. A second edit to the
        variant, or a campaign that drifted from the baseline's, would make
        the comparison the study reports a comparison of two things.
        """
        study = STARTUP_KLT.parent

        def dut_lines(name: str) -> list[str]:
            # Below the header: from the commented ``.subckt`` card on.
            lines = (study / name).read_text().splitlines()
            (start,) = [
                index
                for index, line in enumerate(lines)
                if line.startswith("*.subckt uvlo ")
            ]
            return lines[start:]

        baseline = dut_lines("uvlo_bandgap_ref_pdk_r.spice")
        variant = dut_lines("uvlo_bandgap_ref_pdk_r_bigpair.spice")
        self.assertEqual(len(variant), len(baseline))
        changed = [
            (old, new) for old, new in zip(baseline, variant) if old != new
        ]
        self.assertEqual(
            [old.split()[0] for old, _ in changed], ["XMAMP1", "XMAMP2"]
        )
        geometry = re.compile(r" L=(\d+)u W=(\d+)u ")
        for old, new in changed:
            with self.subTest(device=old.split()[0]):
                (old_l, old_w), = geometry.findall(old)
                (new_l, new_w), = geometry.findall(new)
                self.assertEqual((old_l, old_w), ("2", "10"))
                self.assertEqual((new_l, new_w), ("10", "50"))
                self.assertEqual(
                    geometry.sub(" L=<l>u W=<w>u ", old),
                    geometry.sub(" L=<l>u W=<w>u ", new),
                )
                self.assertEqual(
                    int(new_w) * int(old_l), int(old_w) * int(new_l), "W/L moved"
                )

        def body_cards(name: str) -> list[str]:
            return [
                line
                for line in (STARTUP_KLT / name).read_text().splitlines()
                if line and not line.startswith("*")
            ]

        include = '.include "../uvlo_bandgap_ref_pdk_r.spice"'
        baseline_body = body_cards("body-bandgap-pdk-r-trip.spice")
        self.assertEqual(baseline_body.count(include), 1)
        self.assertEqual(
            body_cards("body-bandgap-pdk-r-bigpair-trip.spice"),
            [
                '.include "../uvlo_bandgap_ref_pdk_r_bigpair.spice"'
                if line == include
                else line
                for line in baseline_body
            ],
        )

        campaign = json.loads(
            (STARTUP_KLT / "campaign-bandgap-pdk-r.json").read_text()
        )
        self.assertEqual(campaign["netlist"], "body-bandgap-pdk-r-trip.spice")
        self.assertEqual(
            json.loads(
                (STARTUP_KLT / "campaign-bandgap-pdk-r-bigpair.json").read_text()
            ),
            {**campaign, "netlist": "body-bandgap-pdk-r-bigpair-trip.spice"},
        )

    def test_every_committed_response_request_is_the_signoff_request_over_its_body(
        self,
    ) -> None:
        """The study's response requests are the sign-off response
        request, read off the committed documents: each, parsed, is that
        request with its own ``netlist`` and five rows appended after the
        graded one -- so the stimulus's analysis, the grid, the batch and
        ngspice options and the one graded delay with its DR-0001 Decision 5
        maximum are the sign-off request's, and a candidate's response is
        graded on the row the present UVLO's is.

        The appended rows are typed here rather than read off the
        generator, so an edit to them and a regeneration cannot agree with
        each other: the released state before the step and the locked-out
        state at its end, each graded at one node and reported at the
        other, over windows that end where the step starts (500 ns, the
        body's own source card) and where the shared analysis stops; and
        the report-only divider-tap delay, timed from the graded row's own
        trigger.
        """
        signoff = json.loads((UVLO_KLT / "request-response.json").read_text())
        (graded,) = signoff["measurements"]
        trigger, target = graded["spice"].split(" TARG ")
        self.assertEqual(target, "v(OUT) VAL=0.5 FALL=1")
        _, stop = signoff["analysis"]["args"].split()
        self.assertEqual(stop, "2000n")
        appended = [
            {
                "name": "start_lockout_max",
                "unit": "V",
                "spec_row": "uvlo",
                "spice": ".meas tran start_lockout_max MAX v(lockout) FROM=0 TO=500n",
                "limits": {"max": 1.5},
            },
            {
                "name": "start_out_min",
                "unit": "V",
                "spice": ".meas tran start_out_min MIN v(OUT) FROM=0 TO=500n",
            },
            {
                "name": "end_out_max",
                "unit": "V",
                "spec_row": "uvlo",
                "spice": f".meas tran end_out_max MAX v(OUT) FROM=1900n TO={stop}",
                "limits": {"max": 0.5},
            },
            {
                "name": "end_lockout_min",
                "unit": "V",
                "spice": f".meas tran end_lockout_min MIN v(lockout) FROM=1900n TO={stop}",
            },
            {
                "name": "tap_cross_s",
                "unit": "s",
                "spice": trigger.replace(graded["name"], "tap_cross_s", 1)
                + " TARG par('v(ndiv)-v(nvref)') VAL=0 FALL=1",
                "on_unreached": "null",
            },
        ]
        for name, netlist in self.STUDY_RESPONSES:
            with self.subTest(request=name):
                self.assertEqual(
                    json.loads((STARTUP_KLT / name).read_text()),
                    {
                        **signoff,
                        "netlist": netlist,
                        "measurements": [graded, *appended],
                    },
                )
                # ... over a body that is the sign-off body but for its
                # header and the one DUT include.
                signoff_body = (UVLO_KLT / signoff["netlist"]).read_text().splitlines()
                body = (STARTUP_KLT / netlist).read_text().splitlines()
                differing = [
                    (ours, theirs)
                    for ours, theirs in zip(body[-len(signoff_body):], signoff_body)
                    if ours != theirs
                ]
                self.assertEqual(len(differing), 1, differing)
                ((ours, theirs),) = differing
                self.assertTrue(theirs.startswith('.include "'), theirs)
                self.assertTrue(ours.startswith('.include "../uvlo_bandgap_ref'), ours)
                self.assertTrue(
                    all(
                        line.startswith("*")
                        for line in body[: len(body) - len(signoff_body)]
                    ),
                    "the lines a candidate body adds above the sign-off body "
                    "are not all comments",
                )

    def test_the_supply_axis_still_rides_the_shared_envelope(self) -> None:
        """The drive-rail rows' tied ``supply_v`` axis lands after the two
        default axes in the committed requests, over the nominal points and
        the stretch point and each graded against Sec.3's own limits; the
        trip and response rows carry no supply axis.

        Read off the four committed sign-off requests, each as it stands in
        the working tree -- a whole-document comparison against an in-process
        rendering would pass a supply axis added to the response request and
        its generator together.
        """
        for name, points, limits in (
            ("request-rail-nominal.json", [4.5, 5.0, 5.5], {"min": 4.5, "max": 5.5}),
            ("request-rail-stretch.json", [6.0], {"min": 6.0, "max": 6.0}),
        ):
            with self.subTest(request=name):
                request = json.loads((UVLO_KLT / name).read_text())
                self.assertEqual(
                    list(request["corners"]), ["process", "temperature_c", "supply_v"]
                )
                self.assertEqual(request["corners"]["supply_v"], {"vsup_drv": points})
                self.assertEqual(request["measurements"][0]["limits"], limits)
        for name in ("request-trip.json", "request-response.json"):
            with self.subTest(request=name):
                request = json.loads((UVLO_KLT / name).read_text())
                self.assertNotIn("supply_v", request["corners"])


class UvloRailRequestsTakeTheHarnessRailStimulus(unittest.TestCase):
    """The drive-rail requests sweep the harness's own ``vdrv`` rail.

    ``test_the_supply_axis_still_rides_the_shared_envelope`` reads the supply
    axis off the two committed rail requests, and the byte comparison re-runs
    the generator -- neither can tell a generator that *reads* the rail
    stimulus off ``harness/corners.py`` from one that restates it. The
    generator takes the named rail's nominal points through
    ``corners.supply_points`` and its stretch values from ``extra_v``, so
    this edits the sandbox rail, regenerates, and reads the stimulus back off
    the two rail requests -- with the limits and the supply-free trip and
    response requests held where the committed bytes have them -- and
    removes the stretch point to see generation refuse.

    The passing case's tree, launch, tracked-set check and byte comparison
    of the supply-free requests are ``_regenerate_under_edit``'s, with
    ``_override_vdrv`` as its edit; the refusal case stages the generator
    alone through ``_stage_generator`` and launches it for the unchecked
    exit. What each test reads back -- the stimulus and the limits off the
    two rail documents, the diagnostic, the empty listing -- stays the
    test's own, and the two runs stay in sandboxes of their own.
    """

    GENERATOR = "uvlo-trip-verification/klt/gen_requests.py"
    DIRECTORY = "uvlo-trip-verification/klt"
    # request file -- the stimulus the edited rail yields -- the Sec.3 limit
    # it must keep (the nominal band; the exact stretch point).
    RAIL_REQUESTS = (
        ("request-rail-nominal.json", {"vsup_drv": [4.4, 5.0, 5.6]}, {"min": 4.5, "max": 5.5}),
        ("request-rail-stretch.json", {"vsup_drv": [6.1]}, {"min": 6.0, "max": 6.0}),
    )

    def _override_vdrv(self, **vdrv_fields) -> Callable[[pathlib.Path], None]:
        """An ``_run_in_sandbox`` ``edit``: the ``vdrv`` rail of the sandbox's
        ``harness/corners.py`` carrying ``vdrv_fields``.

        The override is appended to the mirrored module, as
        ``UvloTransientArgumentsHaveOneDefinition`` appends its step sizes:
        it rebuilds ``DEFAULT_RAILS`` with ``dataclasses.replace`` for the
        rail named ``vdrv`` and every other rail as it stands, so the
        sandbox copy is edited without regard to how the module spells,
        formats or annotates the rail, and keeps the fields not named here.
        """
        fields = ", ".join(f"{name}={value!r}" for name, value in vdrv_fields.items())

        def override(tmp: pathlib.Path) -> None:
            corners = tmp / "harness" / "corners.py"
            corners.write_text(
                corners.read_text()
                + "\nimport dataclasses\n"
                "\nDEFAULT_RAILS = tuple(\n"
                f"    dataclasses.replace(rail, {fields}) if rail.name == 'vdrv' else rail\n"
                "    for rail in DEFAULT_RAILS\n"
                ")\n"
            )

        return override

    def test_a_harness_rail_edit_moves_the_stimulus_and_only_the_stimulus(self) -> None:
        # A +/-12 % vdrv and a 6.1 V stretch point: both leave Sec.3's band at
        # the top end, so the grading limits must not follow them.
        documents = _regenerate_under_edit(
            self,
            self.GENERATOR,
            self.DIRECTORY,
            self._override_vdrv(tolerance=0.12, extra_v=(6.1,)),
            tuple(name for name, _, _ in self.RAIL_REQUESTS),
        )
        for name, supply, limits in self.RAIL_REQUESTS:
            committed, regenerated = documents[name]
            with self.subTest(request=name):
                self.assertEqual(regenerated["corners"]["supply_v"], supply)
                self.assertEqual(regenerated["measurements"][0]["limits"], limits)
                # Nothing else moved: but for the stimulus axis, the request
                # is its committed bytes.
                self.assertEqual(
                    {
                        **regenerated,
                        "corners": {
                            **regenerated["corners"],
                            "supply_v": committed["corners"]["supply_v"],
                        },
                    },
                    committed,
                )

    def test_a_rail_without_a_stretch_point_fails_generation_before_a_write(self) -> None:
        """No ``extra_v``: no stretch voltage to assert, so the generator says
        so rather than emitting a stretch request with an empty axis."""
        tmp = _stage_generator(self, self.GENERATOR)
        self._override_vdrv(extra_v=())(tmp)
        proc = _run_generator(tmp, self.GENERATOR)
        self.assertNotEqual(
            proc.returncode,
            0,
            "a vdrv rail without a stretch point must fail generation, but it "
            f"exited 0:\n{proc.stdout}\n{proc.stderr}",
        )
        self.assertIn("vdrv", proc.stderr)
        self.assertIn("stretch", proc.stderr)
        written = _written_requests(tmp)
        self.assertEqual(written, [], "a refused generator must write nothing")


class UvloTransientArgumentsHaveOneDefinition(unittest.TestCase):
    """The standalone decks and the KLT requests run one ``tran`` command each.

    ``run_uvlo_trip.py``'s two control blocks and ``harness/klt_uvlo.py``'s
    trip and response builders -- behind the sign-off trip request and the
    reference study's, and behind the sign-off response request and
    the study's -- all read ``harness/uvlo_transient.py``. The byte
    comparison holds the requests against their committed bytes and never
    sees a standalone deck. This class checks that the rendered decks and
    requests follow the same timing edits.

    The committed-output check is what stands today: each deck's one ``tran``
    line and the requests that restate the two decks carry the shared
    strings. Both slow-ramp trip grids (issues #1201 and #1234) carry the
    shared trip step at their respective decks' 400 us stop. The behavioural
    tests edit the shared step sizes (10 ns to 12 ns and 0.05 ns to 0.08 ns)
    and check that the change reaches both standalone decks
    and every committed UVLO request: the two decks and the requests
    that restate them move in that one line or field and nowhere else.
    The startup grids and drive-rail requests keep their bytes. A comment
    quoting the default command changes no deck or request, and a render site
    hardcoded to today's value fails one of the two behavioural tests, which
    do not care how a module imports or documents the command; the overrides
    are appended to the sandbox copy rather than matched against the literal
    text of the assignments, so a change of quote style moves nothing.

    The trip step and stop are the module's ``TRIP_STEP_S`` and
    ``TRIP_STOP_S``, in seconds, and ``trip_tran_args`` is their one
    rendering -- the step in nanoseconds, the stop the later of the shared
    window and the ramp end a caller hands it -- read at the point of use, so
    both entry points follow an edit of either number without the module's
    source being re-run. The step edit moves the number and reads the command
    back off both decks and every committed UVLO request as the formatter renders
    it; a stop edit at 2500 ns moves only the low hold endpoint and the two
    analysis stops of the response deck and request; the trip stop edit
    moves the hysteresis deck and the trip request together; the ramp ending
    before, at and after the stop is ``UvloStimulusWaveformsHaveOneDefinition``'s.

    ``_regenerate`` hands ``_regenerate_under_edit`` the two appended steps
    and the requests of that directory which restate a deck; what is read
    back off their documents -- ``analysis`` alone moved, every other field
    as committed -- and the restating-request count across the two generators,
    each in a sandbox of its own, stay this class's.
    """

    # Move both step sizes in seconds and keep the default analysis stops.
    PATCHED = {"TRIP_STEP_S": 12e-9, "RESPONSE_STEP_S": 0.08e-9}
    # What each shared command says under the step edit: the trip command,
    # and the same step at the slow trip deck's own stop (its 200 us edge's
    # return to zero, issue #1201).
    EDITED = {"trip": "12n 40u", "trip_slow": "12n 400u", "response": "0.08n 2000n"}
    # The slow trip deck's triangle end, in seconds (issue #1201): twice the
    # 200 us edge its vsup card ramps at, the one the committed request runs to.
    SLOW_TRIP_END_S = 400e-6
    # The response stop edit (#993): 2000 ns -> 2500 ns, with the step sizes
    # as committed.
    MOVED_STOP_S = 2500e-9
    MOVED_STOP = "2500n"
    # The trip stop edit (#1006): 40 us -> 50 us, with the step as committed.
    MOVED_TRIP_STOP_S = 50e-6
    MOVED_TRIP_STOP = "50u"
    # The trip edge edit (issue #1201): 20 us -> 30 us, the step and the stop
    # as committed, so the edited triangle's 60 us return to zero outlasts
    # the default window and moves the stop too.
    MOVED_TRIP_EDGE_S = 30e-6
    # The standalone decks, by the runner's own tag -- the shared command each
    # control block's one `tran` line carries.
    DECKS = {"hysteresis": "trip", "response": "response"}
    # The two UVLO generators, relative to sim/, and the request files that
    # restate a standalone deck -- the shared command each carries, keyed by
    # the tag of the command it restates: the study's slow-ramp trip grid
    # restates the trip step at its own deck's stop (issue #1201). Every
    # other committed request of theirs is its own experiment: the study's
    # startup analyses and the op drive-rail rows.
    SHARED = {
        "uvlo-trip-verification/klt": (
            "gen_requests.py",
            {
                "request-trip.json": "trip",
                "request-response.json": "response",
            },
        ),
        "uvlo-reference-study/klt": (
            "gen_startup_requests.py",
            {
                "request-trip.json": "trip",
                "request-bandgap-trip.json": "trip",
                "request-bandgap-pdk-r-trip.json": "trip",
                "request-bandgap-pdk-r-budget.json": "trip",
                "request-bandgap-pdk-r-mirror.json": "trip",
                "request-bandgap-pdk-r-trip-mc0.json": "trip",
                "request-bandgap-pdk-r-bigpair-trip.json": "trip",
                "request-bandgap-pdk-r-bigpair-trip-mc0.json": "trip",
                "request-bandgap-pdk-r-trip-slow.json": "trip_slow",
                "request-bandgap-pdk-r-1k-trip.json": "trip",
                "request-bandgap-pdk-r-1k-trip-slow.json": "trip_slow",
                "request-bandgap-pdk-r-bigmirror-trip.json": "trip",
                "request-bandgap-pdk-r-bigmirror-trip-mc0.json": "trip",
                "request-bandgap-pdk-r-bigmirror-headroom.json": "trip_slow",
                "request-bandgap-response.json": "response",
                "request-bandgap-pdk-r-response.json": "response",
            },
        ),
    }

    @classmethod
    def setUpClass(cls) -> None:
        cls.transient = _load_harness_uvlo_transient()
        cls.uvlo = _load_harness_klt_uvlo()
        cls.script = _load_run_uvlo_trip()
        cls.gen = _load_uvlo_trip_generator()

    def _decks(self) -> dict:
        """Render both standalone decks from the committed DUT."""
        dut = _committed_uvlo_dut()
        return {
            tag: getattr(self.script, f"_{tag}_deck")(dut) for tag in self.DECKS
        }

    def _tran_args(self) -> dict[str, str]:
        return {
            "trip": self.transient.trip_tran_args(),
            "trip_slow": self.transient.trip_tran_args(self.SLOW_TRIP_END_S),
            "response": self.transient.response_tran_args(),
        }

    def test_committed_bytes_carry_the_shared_arguments(self) -> None:
        """What stands today: each deck's one ``tran`` line and the
        requests that restate the two decks carry the shared commands -- the
        trip one ``10n 40u``, the formatter's rendering of the committed step
        and stop, and the two slow-ramp trip grids the same step at their own
        deck's ``400u`` stop -- no other committed UVLO request does, and the
        response source card holds its low level to the stop that deck's
        ``tran`` line names -- the shared stop in nanoseconds there, in
        seconds on the card."""
        shared = self._tran_args()
        self.assertEqual(
            shared,
            {"trip": "10n 40u", "trip_slow": "10n 400u", "response": "0.05n 2000n"},
        )
        decks = self._decks()
        for tag, key in self.DECKS.items():
            self.assertEqual(decks[tag].count(f"tran {shared[key]}\n"), 1, tag)
        _, stop = shared["response"].split()
        stop_s = self.transient.RESPONSE_STOP_S
        self.assertEqual(stop, f"{stop_s * 1e9:g}n")
        self.assertEqual(
            decks["response"].count(f" {stop_s:g} {self.script.STEP_LOW_V:g})\n"), 1
        )
        self.assertEqual(self.uvlo.trip()["analysis"], {"kind": "tran", "args": shared["trip"]})
        self.assertEqual(
            self.gen.response()["analysis"],
            {"kind": "tran", "args": shared["response"]},
        )
        restating = 0
        for directory, (_, files) in self.SHARED.items():
            committed = [pathlib.Path(rel).name for rel in _tracked_requests()[directory]]
            self.assertEqual(
                set(files) - set(committed),
                set(),
                f"{directory}: a restating request is no longer committed",
            )
            for name in committed:
                request = json.loads((SIM / directory / name).read_text())
                with self.subTest(request=f"{directory}/{name}"):
                    if name not in files:
                        self.assertNotIn(request["analysis"].get("args"), set(shared.values()))
                        continue
                    restating += 1
                    self.assertEqual(
                        request["analysis"], {"kind": "tran", "args": shared[files[name]]}
                    )
        self.assertEqual(restating, sum(len(files) for _, files in self.SHARED.values()))

    def test_a_shared_step_size_edit_moves_both_standalone_decks(self) -> None:
        """Each deck changes only its ``tran`` step when rendered again."""
        committed = self._decks()
        original = self._tran_args()
        with mock.patch.multiple(self.transient, **self.PATCHED):
            edited = self._tran_args()
            moved = self._decks()
        self.assertEqual(edited, self.EDITED)
        for tag, key in self.DECKS.items():
            with self.subTest(deck=tag):
                line = f"tran {original[key]}\n"
                self.assertEqual(committed[tag].count(line), 1)
                self.assertEqual(moved[tag], committed[tag].replace(line, f"tran {edited[key]}\n"))

    def test_a_shared_stop_edit_moves_the_response_deck_and_request_together(self) -> None:
        """``RESPONSE_STOP_S`` ends the source card and the ``tran``.

        At 2500 ns, only the low hold endpoint and the two analysis stops
        change. Compare both decks and the entire response request.
        """
        committed = self._decks()
        committed_request = self.gen.response()
        with mock.patch.object(self.transient, "RESPONSE_STOP_S", self.MOVED_STOP_S):
            decks = self._decks()
            request = self.gen.response()

        step, stop = committed_request["analysis"]["args"].split()
        low = self.script.STEP_LOW_V
        old_tran = f"tran {step} {stop}\n"
        new_tran = f"tran {step} {self.MOVED_STOP}\n"
        old_hold = f" {self.transient.RESPONSE_STOP_S:g} {low:g})\n"
        new_hold = f" {self.MOVED_STOP_S:g} {low:g})\n"
        self.assertEqual(new_hold, " 2.5e-06 1.8)\n")
        self.assertEqual(committed["response"].count(old_tran), 1)
        self.assertEqual(committed["response"].count(old_hold), 1)
        self.assertEqual(
            decks["response"],
            committed["response"].replace(old_tran, new_tran).replace(old_hold, new_hold),
        )
        self.assertEqual(decks["hysteresis"], committed["hysteresis"])
        self.assertEqual(
            request["analysis"], {"kind": "tran", "args": f"{step} {self.MOVED_STOP}"}
        )
        self.assertEqual({**request, "analysis": committed_request["analysis"]}, committed_request)

    def test_a_shared_trip_stop_edit_moves_the_hysteresis_deck_and_trip_request(self) -> None:
        """``TRIP_STOP_S`` ends the window of the hysteresis deck and of
        every trip request.

        With the shared stop at 50 us, the standalone hysteresis deck is its
        committed rendering with the ``tran`` stop (``40u`` -> ``50u``) moved
        and nothing else, the response deck keeps its bytes, and the trip
        request is its committed analysis with the stop moved.
        """
        committed = self._decks()
        committed_request = self.uvlo.trip()
        with mock.patch.object(self.transient, "TRIP_STOP_S", self.MOVED_TRIP_STOP_S):
            moved = self._decks()
            request = self.uvlo.trip()
            self.assertEqual(
                self.transient.trip_tran_args(), f"10n {self.MOVED_TRIP_STOP}"
            )
        old_tran = f"tran {self.transient.trip_tran_args()}\n"
        new_tran = f"tran 10n {self.MOVED_TRIP_STOP}\n"
        self.assertEqual(old_tran, "tran 10n 40u\n")
        self.assertEqual(committed["hysteresis"].count(old_tran), 1)
        self.assertEqual(moved["hysteresis"], committed["hysteresis"].replace(old_tran, new_tran))
        self.assertEqual(moved["response"], committed["response"])
        self.assertEqual(
            request["analysis"], {"kind": "tran", "args": f"10n {self.MOVED_TRIP_STOP}"}
        )
        self.assertEqual({**request, "analysis": committed_request["analysis"]}, committed_request)

    def _regenerate(self, directory: str, script: str) -> int:
        """Run ``script`` in a sandbox whose ``harness/uvlo_transient.py``
        carries ``PATCHED``; return how many of its committed requests
        restate a deck.

        The two overrides are appended to the mirrored module, as
        ``UvloTypicalFallingTripHasOneDefinition`` appends its ``FALLING_TYP``,
        so the sandbox copy is edited without regard to how the module
        spells, annotates or quotes either assignment. The run and its
        comparison are ``_regenerate_under_edit``'s: the launcher's one run
        is the edited one, it must write exactly the requests tracked beside
        it, and every request that restates no deck keeps its committed
        bytes -- an edit that reaches one fails there, naming it. Each
        restating request is its committed document but for ``analysis``,
        which says ``EDITED``; that check, and the count this returns, stay
        here.
        """
        generator = f"{directory}/{script}"

        def append_steps(tmp: pathlib.Path) -> None:
            shared = tmp / "harness" / "uvlo_transient.py"
            shared.write_text(
                shared.read_text()
                + "".join(f"\n{name} = {value!r}\n" for name, value in self.PATCHED.items())
            )

        files = self.SHARED[directory][1]
        documents = _regenerate_under_edit(
            self, generator, directory, append_steps, tuple(files)
        )
        for name, (committed, regenerated) in documents.items():
            with self.subTest(request=f"{directory}/{name}"):
                self.assertEqual(
                    regenerated["analysis"],
                    {"kind": "tran", "args": self.EDITED[files[name]]},
                )
                self.assertEqual({**regenerated, "analysis": committed["analysis"]}, committed)
        return len(documents)

    def test_a_shared_step_size_edit_moves_the_restatement_requests_only(
        self,
    ) -> None:
        """Both UVLO generators, regenerated at 12 ns / 0.08 ns: the trip and
        response requests move in ``analysis.args`` alone. Both slow-ramp trip
        grids move to ``12n 400u``, keeping their original stop. The startup grids
        and drive-rail requests keep their committed bytes."""
        restating = 0
        for directory, (script, _) in self.SHARED.items():
            restating += self._regenerate(directory, script)
        self.assertEqual(restating, sum(len(files) for _, files in self.SHARED.values()))

    def test_a_shared_edge_edit_moves_the_default_trips_search_and_window(self) -> None:
        """``TRIP_EDGE_S`` starts the falling-crossing search and, doubled,
        ends the window (issue #1201): both UVLO generators, regenerated once
        with the sandbox module's edge at 30 us -- each of the default
        trip requests (the sign-off one and the study's) moves in
        ``analysis`` to ``10n 60u``, the edited edge's return to zero
        outlasting the 40 us stop, and in the falling row's ``TD`` to
        ``30u``, and nothing else in it does. Both slow-ramp grids use the
        study generator's 200 us edge and keep their committed bytes, as do
        the response, rail and startup requests.

        The parity off the committed slow request holds its two timings to
        the sign-off request's; this is the proof, which the bytes cannot
        show, that they are one number on the default path as well."""
        for directory, (script, files) in self.SHARED.items():
            default_trips = tuple(name for name, tag in files.items() if tag == "trip")
            documents = _regenerate_under_edit(
                self,
                f"{directory}/{script}",
                directory,
                self._append_edge,
                default_trips,
            )
            for name, (before, after) in documents.items():
                with self.subTest(request=f"{directory}/{name}"):
                    self.assertEqual(
                        after["analysis"], {"kind": "tran", "args": "10n 60u"}
                    )
                    falling, *rest = before["measurements"]
                    self.assertIn(" TD=20u", falling["spice"])
                    self.assertEqual(
                        after["measurements"],
                        [
                            {
                                **falling,
                                "spice": falling["spice"].replace(
                                    " TD=20u", f" TD={self.MOVED_TRIP_EDGE_S * 1e6:g}u"
                                ),
                            },
                            *rest,
                        ],
                    )
                    self.assertEqual(
                        {
                            **after,
                            "analysis": before["analysis"],
                            "measurements": before["measurements"],
                        },
                        before,
                    )

    def _append_edge(self, tmp: pathlib.Path) -> None:
        """The edge edit, appended to the sandbox's ``harness/uvlo_transient.py``
        the way the step edit is: the builder reads the edge off its module
        when it runs."""
        shared = tmp / "harness" / "uvlo_transient.py"
        shared.write_text(
            shared.read_text() + f"\nTRIP_EDGE_S = {self.MOVED_TRIP_EDGE_S!r}\n"
        )


class UvloBuildersReturnFreshContainers(unittest.TestCase):
    """``harness/klt_uvlo.py``'s builders hand out containers of their own.

    The module's docstring promises that every builder returns
    freshly-built containers, "as ``envelope`` does", but ``klt_request._request``
    only shallow-copies the mapping (``dict(corners)``), so a builder that
    put the module-level ``TEMPS`` straight into ``corners`` -- a caller's
    ``temps`` and ``supply_v`` likewise -- would have every request built in
    one process share the one temperature-axis list, and an in-place edit to
    one request's axis would silently move every other request's, and
    ``klt_uvlo.TEMPS`` with it: both generators build their whole emitted set
    in one ``main()``.

    Nothing mutated a request's ``corners``, so the byte comparison could
    not see the alias, and still cannot: the copy is behaviour-preserving for
    every current caller (JSON renders a copied list identically). This class
    pins what those bytes cannot show: no request's axis *is* the module's or
    the caller's object, an in-place edit to one request reaches neither the
    module, the caller nor another request, and ``trip()``'s graded
    ``limits`` dicts stay per-request.

    The same shallow semantics ``envelope`` keeps: a copied ``supply_v``
    mapping still holds the caller's own per-supply lists, as ``envelope``'s
    ``list(measurements)`` holds the caller's row dicts.
    """

    ANALYSIS = {"kind": "op", "args": ""}

    @classmethod
    def setUpClass(cls) -> None:
        cls.uvlo = _load_harness_klt_uvlo()

    def setUp(self) -> None:
        temps = self.uvlo.TEMPS
        self.addCleanup(temps.__setitem__, slice(None), list(temps))

    def test_no_request_temperature_axis_is_the_modules(self) -> None:
        """``base()`` over the default grid and ``trip()`` copy ``TEMPS``."""
        for label, request in (
            ("base()", self.uvlo.base("body.spice", self.ANALYSIS, [])),
            ("trip()", self.uvlo.trip()),
        ):
            self.assertEqual(request["corners"]["temperature_c"], self.uvlo.TEMPS)
            self.assertIsNot(
                request["corners"]["temperature_c"],
                self.uvlo.TEMPS,
                f"{label}'s temperature axis is harness/klt_uvlo.py's own "
                "TEMPS list; copy it",
            )

    def test_editing_one_requests_axis_reaches_no_other_request(self) -> None:
        """The blast radius the issue describes: requests built in one process
        must not share an axis, whatever one of them does to it afterwards."""
        analysis = self.ANALYSIS
        first = self.uvlo.base("body.spice", analysis, [])
        second = self.uvlo.base("body.spice", analysis, [])
        trip = self.uvlo.trip()
        before = list(self.uvlo.TEMPS)
        first["corners"]["temperature_c"].append(999.0)
        self.assertEqual(self.uvlo.TEMPS, before)
        self.assertEqual(second["corners"]["temperature_c"], before)
        self.assertEqual(trip["corners"]["temperature_c"], before)

    def test_the_callers_axis_containers_are_not_the_requests(self) -> None:
        """A caller's ``temps`` list and ``supply_v`` mapping are copied in, so
        an edit to the request's does not reach the caller's."""
        temps = [27.0]
        supply_v = {"vsup_drv": [6.0]}
        overridden = self.uvlo.base("body.spice", self.ANALYSIS, [], temps=temps)
        swept = self.uvlo.base("body.spice", self.ANALYSIS, [], supply_v=supply_v)
        self.assertEqual(overridden["corners"]["temperature_c"], temps)
        self.assertIsNot(overridden["corners"]["temperature_c"], temps)
        self.assertEqual(swept["corners"]["supply_v"], supply_v)
        self.assertIsNot(swept["corners"]["supply_v"], supply_v)
        overridden["corners"]["temperature_c"].append(999.0)
        swept["corners"]["supply_v"]["vsup_logic"] = [3.3]
        self.assertEqual(temps, [27.0])
        self.assertEqual(supply_v, {"vsup_drv": [6.0]})

    def test_the_trip_limits_are_per_request_dicts(self) -> None:
        """``trip()``'s graded ``limits`` are copies of the module's: the care
        ``base()`` was missing, pinned here so both builders keep it."""
        def limits() -> dict:
            return {
                m["name"]: m["limits"]
                for m in self.uvlo.trip()["measurements"]
                if "limits" in m
            }

        first, second = limits(), limits()
        for row, module_dict in (
            ("falling_trip_v", self.uvlo.FALLING_LIMITS),
            ("rising_trip_v", self.uvlo.RISING_LIMITS),
        ):
            self.assertEqual(first[row], module_dict)
            self.assertIsNot(first[row], module_dict)
            self.assertIsNot(first[row], second[row])
            first[row]["min"] = 0.0
            self.assertEqual(module_dict, second[row], row)


class StartupRequestsShareTheirMeasurementDefinitions(unittest.TestCase):
    """The DR-0024 startup grid's repeated measurements stay one definition.

    ``uvlo-reference-study/klt/gen_startup_requests.py`` builds the settled
    core-alive row (``nvref_settled``) and the below-window output checks
    (``lockout_min``, ``out_max``) from one helper each, and the settled
    lockout average (``lockout_settled``) from one card that takes the
    caller's grade, so an edit to a shared expression or its metadata
    reaches every stimulus that carries the row -- the graded dead-init case
    and its MKICK-deleted negative control included, not just the stuck-rail
    holds. The byte-for-byte pin above holds that only while the committed
    bytes stand still; this reads the parity off the committed requests, so
    it survives a deliberate re-pin.
    """

    @classmethod
    def setUpClass(cls) -> None:
        cls.levels = _load_harness_uvlo_levels()
        cls.startup = {
            path.name: json.loads(path.read_text())
            for path in _tracked_startup_requests()
        }

    def _rows_named(self, name: str) -> dict[str, list[dict]]:
        """The window-blanked rows called ``name``, per startup request."""
        return {
            request: [
                _without_window(row)
                for row in req["measurements"]
                if row["name"] == name
            ]
            for request, req in self.startup.items()
        }

    def test_the_core_alive_row_is_one_definition(self) -> None:
        """Every stimulus carries exactly one, differing only in its window."""
        rows = self._rows_named("nvref_settled")
        self.assertEqual(len(rows), 12)
        for request, found in rows.items():
            self.assertEqual(len(found), 1, request)
        reference = rows["request-startup-ramp-slow.json"][0]
        for request, found in rows.items():
            self.assertEqual(found[0], reference, request)

    def test_the_below_window_checks_are_one_definition(self) -> None:
        """The stuck-rail holds, the graded dead-init case and its negative
        control carry the same rows, and no other stimulus carries them."""
        for name in ("lockout_min", "out_max"):
            rows = self._rows_named(name)
            carrying = {request for request, found in rows.items() if found}
            self.assertEqual(carrying, STARTUP_BELOW_WINDOW_REQUESTS, name)
            reference = rows["request-startup-hold-2v0.json"][0]
            for request in sorted(carrying):
                self.assertEqual(len(rows[request]), 1, (name, request))
                self.assertEqual(rows[request][0], reference, (name, request))

    def test_the_settled_lockout_average_is_one_definition(self) -> None:
        """The five ramps and the 5 V dead-init case carry exactly one row
        each, the same card but for the window, and no other stimulus
        carries it. The grade is asserted apart from the card: the ramps'
        reading is the released-state check -- one maximum limit at the
        lockout level, on the ``uvlo`` row -- and the 5 V dead-init reading
        carries neither, reported alone."""
        rows = self._rows_named("lockout_settled")
        carrying = {request for request, found in rows.items() if found}
        self.assertEqual(carrying, STARTUP_LOCKOUT_SETTLED_REQUESTS)
        for request in sorted(carrying):
            self.assertEqual(len(rows[request]), 1, request)
        ramp = rows["request-startup-ramp-slow.json"][0]
        for request in sorted(carrying):
            self.assertEqual(rows[request][0]["spice"], ramp["spice"], request)

        for request in sorted(STARTUP_RAMP_REQUESTS):
            self.assertEqual(rows[request][0], ramp, request)
        self.assertEqual(ramp["spec_row"], "uvlo")
        self.assertEqual(ramp["limits"], {"max": self.levels.LOCKOUT_LEVEL_V})
        self.assertEqual(
            rows["request-startup-deadinit-5v0.json"][0],
            {
                key: value
                for key, value in ramp.items()
                if key not in ("limits", "spec_row")
            },
        )


class StartupDeadInitPairSharesOneRequestDefinition(unittest.TestCase):
    """The 2 V dead-init case and its no-kick control are one request.

    ``uvlo-reference-study/klt/gen_startup_requests.py`` builds
    ``request-startup-deadinit-2v0.json`` and its MKICK-deleted negative
    control as the pair ``deadinit_2v0()``: the transient, the graded
    measurements and the initial condition are stated once there, and each
    body -- the control's single point -- is passed in. The byte comparison
    above pins each request to its own committed file, so a pair built from
    two ``base()`` calls could be edited and regenerated to move the case
    and leave the control on the old stimulus with every test green, while
    the README holds the control to the case's stimulus and checks.

    Two checks: the parity off the committed pair, which survives a
    deliberate re-pin, and an edit of the pair's shared step in a sandbox,
    which the bytes cannot show.

    The study's startup grid and initial-condition checks are read here too,
    off the committed requests: a generator that dropped its
    ``initial_conditions`` and was regenerated would move the committed
    request with every test green, because the byte comparison holds each
    request to what its generator writes today. The slow ramp is read for
    the bare default grid and each dead-init run for its exact payload.
    """

    GENERATOR = "uvlo-reference-study/klt/gen_startup_requests.py"
    DIRECTORY = "uvlo-reference-study/klt"
    CASE = "request-startup-deadinit-2v0.json"
    CONTROL = "request-startup-deadinit-2v0-nokick.json"
    PAIR = (CASE, CONTROL)
    # The study's other dead-init run, with its own grading, and a request
    # on the bare default grid.
    FIVE_VOLT = "request-startup-deadinit-5v0.json"
    RAMP_SLOW = "request-startup-ramp-slow.json"
    # The pair's transient is a step and a stop (issue #987). The edit is
    # issue #976's: the shared step, 10 ns -> 5 ns, the stop left at 200 us.
    STEP = "DEADINIT_2V0_TRAN_STEP"
    STOP = "200u"
    PATCHED = "5n"

    def test_the_pair_differs_only_in_its_dut_and_grid(self) -> None:
        """Off the committed files: the same transient, measurements, limits
        and initial condition; the netlist differs, and the control alone
        names its single point -- the typical ``tt`` model at 27 C."""
        case, control = (
            json.loads((STARTUP_KLT / name).read_text()) for name in self.PAIR
        )
        differing = {
            key for key in case.keys() | control.keys()
            if case.get(key) != control.get(key)
        }
        self.assertEqual(differing, {"netlist", "corners"})
        self.assertEqual([entry["name"] for entry in control["corners"]["process"]], ["tt"])
        (only,) = control["corners"]["process"]
        self.assertEqual(only["sections"][0], "typical")
        self.assertEqual(control["corners"]["temperature_c"], [27.0])

    def test_the_startup_grid_and_initial_conditions_reach_the_requests(self) -> None:
        """The study's optional axes, off the committed requests that carry
        them and with no ``base()`` call built to agree: the slow ramp is the
        bare default grid -- the five MOS corners over the default
        temperature axis, no supply axis and no initial conditions -- and
        every dead-init run starts ``nfb`` at its rail and every other node
        at 0 V, the 2 V pair at 2.0 V and the 5 V case at 5.0 V (README
        "Gate 3", klt issue #3881's ``options.initial_conditions``)."""
        ramp = json.loads((STARTUP_KLT / self.RAMP_SLOW).read_text())
        self.assertEqual(
            [entry["name"] for entry in ramp["corners"]["process"]],
            ["tt", "ff", "ss", "fs", "sf"],
        )
        self.assertEqual(ramp["corners"]["temperature_c"], [-40.0, 27.0, 125.0])
        self.assertNotIn("supply_v", ramp["corners"])
        self.assertNotIn("initial_conditions", ramp["options"])

        for name, rail in ((self.CASE, 2.0), (self.CONTROL, 2.0), (self.FIVE_VOLT, 5.0)):
            with self.subTest(request=name):
                options = json.loads((STARTUP_KLT / name).read_text())["options"]
                self.assertEqual(
                    options.get("initial_conditions"),
                    [{"match": {}, "values": {"nfb": rail}}],
                    f"{name} does not start dead-initialised at {rail} V: nfb at the "
                    "rail through options.initial_conditions, every other node at 0 V",
                )

    def test_a_shared_step_edit_moves_the_pair_alone(self) -> None:
        """The generator, run once under the pair's step at 5 ns: the case
        and the control move in ``analysis`` alone, and the remaining
        requests keep their committed bytes.

        The step is overridden alone. The pair's stop, which ends its
        settled window as well as its transient, is the separate
        ``DEADINIT_2V0_TRAN_STOP`` and stays at 200 us, so the windows stay
        put while the step moves.

        The override is installed above the script's entry-point guard, so
        the sandbox launcher's one run is the edited one and every request
        read back was written by it: appended below the guard with a second
        ``main()``, it would run after the normal entry point had already
        written all the study requests, and a request the edited run dropped
        would pass the file-set check and the byte comparison on the first
        run's file.

        The 1k-flavour twins (issue #1234) use the same step because each
        startup request differs from its twin only in the deck it uses."""
        install_step = _install_above_entry_point(
            self.GENERATOR, f"{self.STEP} = {self.PATCHED!r}"
        )
        documents = _regenerate_under_edit(
            self, self.GENERATOR, self.DIRECTORY, install_step,
            self.PAIR + _all_twins(self.PAIR),
        )
        for name, (before, after) in documents.items():
            with self.subTest(request=name):
                self.assertEqual(
                    after["analysis"],
                    {"kind": "tran", "args": f"{self.PATCHED} {self.STOP}"},
                )
                self.assertEqual({**after, "analysis": before["analysis"]}, before)


class StartupRampsShareOneStop(unittest.TestCase):
    """The five power-on ramps state one stop.

    ``uvlo-reference-study/klt/gen_startup_requests.py`` builds the five
    ramps and the three stuck-rail holds as ``_ramp_or_hold()``, where one
    ``to_s`` reaches both the transient's stop and the end of the settled
    window its measurements are taken over. The byte comparison above holds
    each request to what its generator writes today, so a stop typed twice
    -- ``tran 100n 240u`` and ``ramp_slow("220u", "240u")`` -- could be
    edited and regenerated to move the transient and leave the settled
    window on the old stop with every test green, while the plan grades the
    settled state after the ramp or during the hold.

    Two checks: the parity off the committed requests, which survives a
    deliberate re-pin, and an edit of the one stop in a sandbox, which the
    bytes cannot show. The committed parity is read off the five ramps
    here, over ``STARTUP_RAMP_REQUESTS``; the three holds' is
    ``StartupStuckRailHoldsShareOneTiming``'s, which reads each hold's
    windowed rows ending where its transient stops beside the step and
    start the three share. The brownout (several observation windows) and
    the dead-init runs (the 2 V pair's matched case and control) keep their
    own transients; their stops are tied to their windows by
    ``StartupBrownoutSharesOneStop`` and
    ``StartupDeadInitWindowEndpointsHaveOneDefinition``.
    """

    GENERATOR = "uvlo-reference-study/klt/gen_startup_requests.py"
    DIRECTORY = "uvlo-reference-study/klt"
    SLOW = "request-startup-ramp-slow.json"
    SLOW_BODY = "body-startup-ramp-slow.spice"
    HELPER = "_ramp_or_hold"
    # The edit is the issue's own: the slow ramp's stop, 240 us -> 260 us.
    PATCHED = "260u"

    def test_each_settled_window_ends_at_the_transient_stop(self) -> None:
        """Off the committed files: each of the five ramps carries windowed
        rows, and every one of them ends where its transient stops."""
        for name in sorted(STARTUP_RAMP_REQUESTS):
            with self.subTest(request=name):
                request = json.loads((STARTUP_KLT / name).read_text())
                stop = request["analysis"]["args"].split()[1]
                ends = _window_ends(request)
                self.assertTrue(ends, f"{name} carries no settled window")
                self.assertEqual(set(ends), {stop})

    def test_a_single_stop_edit_moves_the_transient_and_its_settled_rows(
        self,
    ) -> None:
        """The generator, run once with the slow ramp's one stop at
        260 us: its transient stop and both settled rows move together and
        nothing else in it does; the remaining requests keep their
        committed bytes.

        The override is installed above the script's entry-point guard, so
        the sandbox launcher's one run is the edited one and every request
        read back was written by it: appended below the guard with a second
        ``main()``, it would run after the normal entry point had already
        written all the study requests, and a request the edited run dropped
        would pass the file-set check and the byte comparison on the first
        run's file."""
        stretch_stop = _install_above_entry_point(
            self.GENERATOR,
            f"_unstretched = {self.HELPER}"
            + "\n\n\ndef "
            + self.HELPER
            + "(netlist, step, from_s, to_s, meas, extra=()):\n"
            f"    if netlist == {self.SLOW_BODY!r}:\n"
            f"        to_s = {self.PATCHED!r}\n"
            "    return _unstretched(netlist, step, from_s, to_s, meas, extra)",
        )
        documents = _regenerate_under_edit(
            self, self.GENERATOR, self.DIRECTORY, stretch_stop,
            (self.SLOW, *_twins(self.SLOW)),
        )
        before, after = documents[self.SLOW]
        with self.subTest(request=self.SLOW):
            self.assertEqual(
                after["analysis"],
                {"kind": "tran", "args": f"100n {self.PATCHED}"},
            )
            self.assertEqual(_window_ends(after), [self.PATCHED] * 2)
            self.assertEqual(
                after["measurements"],
                [
                    _rewindowed(row, None, self.PATCHED)
                    for row in before["measurements"]
                ],
            )
            self.assertEqual(
                {
                    **after,
                    "analysis": before["analysis"],
                    "measurements": before["measurements"],
                },
                before,
            )


class StartupBrownoutSandbox(unittest.TestCase):
    """The brown-out regressions' sandbox run, one definition for the two
    classes that edit it.

    ``GENERATOR`` and ``DIRECTORY`` name the startup generator and the
    directory whose tracked requests it must write; ``BROWNOUT`` is the one
    request of them the edits move. ``_regenerate_brownout`` takes a class's
    edit and hands it to ``_regenerate_under_edit``, which launches the
    generator once under it and compares; it returns the generated and
    the committed brown-out documents. Which edit a class applies, and what
    it reads back off the brown-out document, stay the class's own -- each
    edit in a sandbox of its own, so neither class's can stand in for the
    other's. A fixture, not a test: no ``test_*`` method is defined here.
    """

    GENERATOR = "uvlo-reference-study/klt/gen_startup_requests.py"
    DIRECTORY = "uvlo-reference-study/klt"
    BROWNOUT = "request-startup-brownout.json"

    def _regenerate_brownout(
        self, edit: Callable[[pathlib.Path], None]
    ) -> tuple[dict, dict]:
        """The generator run once in a sandbox under ``edit``: the brown-out
        document it wrote and the committed one, as JSON.

        The comparison is ``_regenerate_under_edit``'s: the launcher's one
        run is the edited one, it must write exactly the requests tracked
        beside it, and every request but the brown-out and its 1k-grid twin
        (issue #1234, the same request with the deck swapped) keeps its
        committed bytes -- an edit that reaches another request fails there,
        naming it, whichever class's edit it was.
        """
        before, after = _regenerate_under_edit(
            self, self.GENERATOR, self.DIRECTORY, edit,
            (self.BROWNOUT, *_twins(self.BROWNOUT)),
        )[self.BROWNOUT]
        return after, before


class StartupBrownoutHoldSharesOneWindow(StartupBrownoutSandbox):
    """The brown-out's two hold readings look through one window.

    ``uvlo-reference-study/klt/gen_startup_requests.py`` types the 1.5 V
    hold's observation window (``FROM=70u TO=105u``) once, as a local of
    ``brownout()``, and both hold cards read it -- the graded ``hold_out_max``
    and the report-only ``hold_lockout_min``, which the README presents
    together: the lockout minimum sitting at the rail is why OUT is the
    graded discriminator there. The byte comparison above holds the request
    to what its generator writes today, so a window typed into each card
    could be edited and regenerated to move one reading and leave the other
    on the old window with every test green.

    Two checks: the parity off the committed request, which survives a
    deliberate re-pin, and the edit in a sandbox, which the bytes cannot
    show. The re-release crossing (``TD=110u``) and the post-ramp settled
    window are the request's other two checks, with times of their own, and
    this class leaves them theirs. The sandbox run is
    ``StartupBrownoutSandbox``'s; the edit and what is read back off the
    document stay its own.
    """

    GRADED = "hold_out_max"
    REPORTED = "hold_lockout_min"
    # The edit is the issue's own: the hold window's end, 105 us -> 100 us.
    COMMITTED_END = "TO=105u"
    PATCHED_END = "TO=100u"

    @staticmethod
    def _rows_called(request: dict, name: str) -> list[dict]:
        return [row for row in request["measurements"] if row["name"] == name]

    def test_both_hold_readings_look_through_one_window(self) -> None:
        """Off the committed request: each hold reading is there once, over
        exactly one window, and the two windows are the same bytes."""
        request = json.loads((STARTUP_KLT / self.BROWNOUT).read_text())
        windows = []
        for name in (self.GRADED, self.REPORTED):
            (row,) = self._rows_called(request, name)
            (window,) = _WINDOW.findall(row["spice"])
            windows.append(window)
        self.assertEqual(windows[0], windows[1])

    def test_a_single_window_edit_moves_both_hold_readings(self) -> None:
        """The generator, run once with the hold window's end at 100 us:
        both hold cards move in ``TO=`` alone, the re-release and settled
        rows keep their committed bytes, nothing else in the request does;
        the remaining requests keep their committed bytes.

        The window is a local of ``brownout()``, so there is no module name
        to rebind the way the step and stop edits do: the edit is applied by
        value -- the first ``TO=105u`` in the sandbox script, the shared
        definition's and the only one, wherever the script states it and
        however it is quoted. On two typed cards that first one would be the
        OUT card's, and the lockout card would stay at 105 us."""
        def shorten_hold(tmp: pathlib.Path) -> None:
            script = tmp / self.GENERATOR
            script.write_text(
                script.read_text().replace(self.COMMITTED_END, self.PATCHED_END, 1)
            )

        request, before = self._regenerate_brownout(shorten_hold)
        for name in (self.GRADED, self.REPORTED):
            (row,) = self._rows_called(request, name)
            self.assertEqual(
                _WINDOW.findall(row["spice"]),
                ["FROM=70u " + self.PATCHED_END],
                f"{name} did not follow the hold window's edit "
                f"({self.COMMITTED_END} -> {self.PATCHED_END})",
            )
        stop = self.PATCHED_END.removeprefix("TO=")
        self.assertEqual(
            request["measurements"],
            [
                _rewindowed(row, None, stop)
                if row["name"] in (self.GRADED, self.REPORTED)
                else row
                for row in before["measurements"]
            ],
        )
        self.assertEqual({**request, "measurements": before["measurements"]}, before)


class EditedDeadInitWindow(unittest.TestCase):
    """The shared setup of the class that edits a dead-init window endpoint
    and regenerates.

    ``_assert_window_edit`` stages and launches through
    ``_regenerate_under_edit`` and compares, naming the scenario and the
    request in every assertion. Which runs an edit moves, and which
    endpoint it moves them to, stay the class's own. A fixture, not a test:
    no ``test_*`` method is defined here.
    """

    GENERATOR = "uvlo-reference-study/klt/gen_startup_requests.py"
    DIRECTORY = "uvlo-reference-study/klt"

    def _assert_window_edit(
        self,
        scenario: str,
        above_guard: str,
        moved: tuple[str, ...],
        start: str | None,
        stop: str | None,
    ) -> None:
        """The generator run once in a sandbox with ``above_guard`` written
        into the mirrored script above its entry-point guard, so the sandbox
        launcher's one run is the edited one and every request read back was
        written by it. In each request of ``moved`` every windowed row now
        starts at ``start`` and ends at ``stop`` where each is given -- and,
        where ``stop`` is, the transient stops there too -- while each
        endpoint the edit leaves alone and everything else in the request
        keep their committed content. The run writes exactly the requests git
        tracks beside the generator, and every other request keeps its
        committed bytes, both by ``_regenerate_under_edit``. ``scenario`` and
        the request are named in every assertion.
        """
        install = _install_above_entry_point(self.GENERATOR, above_guard)
        documents = _regenerate_under_edit(
            self, self.GENERATOR, self.DIRECTORY, install, moved
        )
        for name, (before, after) in documents.items():
            with self.subTest(scenario=scenario, request=name):
                step, committed_stop = before["analysis"]["args"].split()
                starts = _window_starts(before)
                ends = _window_ends(before)
                self.assertTrue(
                    starts and ends,
                    f"{scenario}: {name} carries no settled window",
                )
                self.assertEqual(
                    after["analysis"],
                    {
                        "kind": "tran",
                        "args": f"{step} {stop or committed_stop}",
                    },
                    f"{scenario}: {name} -- the transient follows the stop "
                    "edits alone",
                )
                self.assertEqual(
                    _window_ends(after),
                    [stop or end for end in ends],
                    f"{scenario}: {name} -- every settled row ends where its "
                    "transient stops",
                )
                self.assertEqual(
                    _window_starts(after),
                    [start or origin for origin in starts],
                    f"{scenario}: {name} -- every settled row starts at the "
                    "shared start",
                )
                self.assertEqual(
                    after["measurements"],
                    [
                        _rewindowed(row, start, stop)
                        for row in before["measurements"]
                    ],
                    f"{scenario}: {name} -- only the windows moved",
                )
                self.assertEqual(
                    {
                        **after,
                        "analysis": before["analysis"],
                        "measurements": before["measurements"],
                    },
                    before,
                    f"{scenario}: {name} -- nothing outside the transient and "
                    "the measurements moved",
                )


class StartupBrownoutSharesOneStop(StartupBrownoutSandbox):
    """The brown-out transient's stop is the end of its recovery window.

    ``uvlo-reference-study/klt/gen_startup_requests.py``'s ``brownout()``
    takes the stop, and ``_brownout()`` hands the request's one ``to_s`` to
    both the transient (``tran 5n 180u``) and the end of the post-ramp
    ``nvref_settled`` window, as ``_ramp_or_hold()`` does the ramps and
    holds and ``_deadinit()`` the dead-init runs. The byte comparison above
    holds the request to what its generator writes today, so a stop typed
    twice could be shortened and regenerated to leave the recovery check
    asking for samples past the end of the run with every test green, while
    the plan grades the core alive again after the re-ramp.

    The request's other windows are not the stop and must not follow it: the
    two hold probes over the 1.5 V park and the re-release crossing keep
    their fixed times, so this class reads the parity off the recovery row
    alone rather than off every windowed row as the ramp and dead-init
    classes do.

    The parity off the committed request, which survives a deliberate
    re-pin, and an edit of the one stop in a sandbox, which the bytes cannot
    show. The sandbox run is ``StartupBrownoutSandbox``'s; the edit and what
    is read back off the document stay its own.
    """

    HELPER = "_brownout"
    RECOVERY = "nvref_settled"
    STEP = "5n"
    # The edit is the issue's own: the stop, 180 us -> 175 us.
    PATCHED = "175u"

    def _recovery(self, request: dict) -> dict:
        """The request's one post-ramp ``nvref_settled`` row."""
        rows = [
            row for row in request["measurements"] if row["name"] == self.RECOVERY
        ]
        self.assertEqual(len(rows), 1)
        return rows[0]

    def test_the_recovery_window_ends_at_the_transient_stop(self) -> None:
        """Off the committed file: the post-ramp ``nvref_settled`` row ends
        where the transient stops."""
        request = json.loads((STARTUP_KLT / self.BROWNOUT).read_text())
        stop = request["analysis"]["args"].split()[1]
        self.assertEqual(
            _window_ends({"measurements": [self._recovery(request)]}), [stop]
        )

    def test_a_single_stop_edit_moves_the_transient_and_its_recovery_row(
        self,
    ) -> None:
        """The generator, run once with the brown-out's one stop at 175 us:
        its transient stop and the recovery row move together, the hold
        probes and the re-release crossing keep their rows, and the remaining
        requests keep their bytes.

        The override is installed above the script's entry-point guard, so
        the sandbox launcher's one run is the edited one and every request
        read back was written by it: appended below the guard with a second
        ``main()``, it would run after the normal entry point had already
        written all the study requests, and a request the edited run dropped
        would pass the file-set check and the byte comparison on the first
        run's file."""
        shorten_stop = _install_above_entry_point(
            self.GENERATOR,
            f"_unshortened = {self.HELPER}"
            + "\n\n\ndef "
            + self.HELPER
            + "(netlist, step, to_s):\n"
            f"    to_s = {self.PATCHED!r}\n"
            "    return _unshortened(netlist, step, to_s)",
        )
        request, before = self._regenerate_brownout(shorten_stop)
        self.assertEqual(
            request["analysis"],
            {"kind": "tran", "args": f"{self.STEP} {self.PATCHED}"},
        )
        recovery = self._recovery(request)
        self.assertEqual(_window_ends({"measurements": [recovery]}), [self.PATCHED])
        self.assertEqual(
            recovery,
            _rewindowed(self._recovery(before), None, self.PATCHED),
        )
        # The hold probes and the re-release crossing carry no stop:
        # their rows keep their bytes.
        def others(req: dict) -> list:
            return [row for row in req["measurements"] if row["name"] != self.RECOVERY]

        self.assertEqual(others(request), others(before))
        self.assertEqual(
            {
                **request,
                "analysis": before["analysis"],
                "measurements": before["measurements"],
            },
            before,
        )


class StartupDeadInitWindowEndpointsHaveOneDefinition(EditedDeadInitWindow):
    """Every settled row of every dead-init run is the one start to its own
    transient's stop.

    ``uvlo-reference-study/klt/gen_startup_requests.py``'s ``deadinit()``
    takes the run's stop, and ``_deadinit()`` hands each run's one ``to_s``
    to both -- the pair shares its stop (``DEADINIT_2V0_TRAN_STOP``), the
    5 V case keeps its own (``tran 10n 200u``). The 150 us start of the
    settled window is the one ``DEADINIT_SETTLED_START``, read by every
    windowed row ``deadinit()`` builds: the core-alive average, the pair's
    below-window checks and the 5 V case's report-only lockout row. The
    byte comparison above holds each request to what its generator writes
    today, so a stop or a start typed twice could be edited and regenerated
    to leave the settled windows asking for samples past the end of the run,
    or reading different portions of the settling trace, with every test
    green.

    The parity off the committed requests, which survives a deliberate
    re-pin, and an edit of each of the three endpoints -- the shared start,
    the pair's shared stop and the 5 V case's own -- each in a sandbox of
    its own, which the bytes cannot show. The brownout's windows are another
    stimulus's and are not read here.
    """

    CASE = "request-startup-deadinit-2v0.json"
    CONTROL = "request-startup-deadinit-2v0-nokick.json"
    PAIR = (CASE, CONTROL)
    FIVE_VOLT = "request-startup-deadinit-5v0.json"
    RUNS = PAIR + (FIVE_VOLT,)
    START = "DEADINIT_SETTLED_START"
    HELPER = "_deadinit"
    FIVE_VOLT_BODY = "body-startup-deadinit-5v0.spice"
    PAIR_STOP = "DEADINIT_2V0_TRAN_STOP"
    # The edits are the issues' own: the shared start, 150 us -> 160 us
    # (#991); the pair's shared stop, 200 us -> 190 us, and the 5 V case's
    # own, 200 us -> 195 us (#987).
    PATCHED_START = "160u"
    PATCHED_PAIR = "190u"
    PATCHED_FIVE_VOLT = "195u"
    # The three scenarios, each named: the edit installed above the
    # entry-point guard, the runs it moves, and the start or the stop it
    # moves them to -- the other endpoint left where it is. The 5 V case's
    # stop is a literal of ``main()``, not a name to rebind, so that edit
    # wraps ``_deadinit()`` as #972's slow-ramp edit wraps
    # ``_ramp_or_hold()``.
    # The two shared endpoints move the 1k-grid twins of the runs they
    # move as well (issue #1234): that grid is this one with the deck
    # swapped, so the shared start and the pair's shared stop are its own.
    # The 5 V case's stop edit matches its deck by name and is its own.
    TWINS = _all_twins(RUNS)
    SCENARIOS = (
        (
            f"the shared start moved to {PATCHED_START}",
            f"{START} = {PATCHED_START!r}",
            RUNS + TWINS,
            PATCHED_START,
            None,
        ),
        (
            f"the pair's shared stop moved to {PATCHED_PAIR}",
            f"{PAIR_STOP} = {PATCHED_PAIR!r}",
            PAIR + _all_twins(PAIR),
            None,
            PATCHED_PAIR,
        ),
        (
            f"the 5 V case's own stop moved to {PATCHED_FIVE_VOLT}",
            f"_unshortened = {HELPER}"
            + "\n\n\ndef "
            + HELPER
            + "(netlist, step, to_s, graded_output, rail, **overrides):\n"
            + f"    if netlist == {FIVE_VOLT_BODY!r}:\n"
            + f"        to_s = {PATCHED_FIVE_VOLT!r}\n"
            + "    return _unshortened("
            + "netlist, step, to_s, graded_output, rail, **overrides)",
            (FIVE_VOLT, *_twins(FIVE_VOLT)),
            None,
            PATCHED_FIVE_VOLT,
        ),
    )

    def test_each_settled_window_ends_at_the_transient_stop(self) -> None:
        """Off the committed files: each of the three carries windowed rows,
        and every one of them ends where its transient stops."""
        for name in self.RUNS:
            with self.subTest(request=name):
                request = json.loads((STARTUP_KLT / name).read_text())
                stop = request["analysis"]["args"].split()[1]
                ends = _window_ends(request)
                self.assertTrue(ends, f"{name} carries no settled window")
                self.assertEqual(
                    set(ends),
                    {stop},
                    f"{name}: settled windows end at {sorted(set(ends))}, "
                    f"its transient stops at {stop}",
                )

    def test_every_settled_row_starts_at_one_value(self) -> None:
        """Off the committed files: each of the three carries windowed rows
        -- the pair's three each and the 5 V case's two, eight in all -- and
        every one of them, across the three requests alike, starts at the
        same value."""
        starts = []
        for name in self.RUNS:
            with self.subTest(request=name):
                request = json.loads((STARTUP_KLT / name).read_text())
                found = _window_starts(request)
                self.assertTrue(found, f"{name} carries no settled window")
                starts += [(name, origin) for origin in found]
        self.assertEqual(len({origin for _, origin in starts}), 1, starts)

    def test_an_endpoint_edit_moves_every_windowed_row_that_names_it(
        self,
    ) -> None:
        """The generator, run once per scenario, each in a sandbox of its
        own. The shared start at 160 us: every windowed row of the three --
        the pair's three each and the 5 V case's two -- now starts at 160
        us, its end, the transient and the unwindowed ``t_alive`` crossing
        where they were. The pair's shared stop at 190 us: in the case and
        the control alike the transient stop and all three windowed rows
        move together. The 5 V case's own stop at 195 us: its transient stop
        and both windowed rows move together, the pair keeping its bytes,
        its stop being its own. In each run that moves nothing else changes,
        and every other request keeps its committed bytes.

        Each edit is installed above the script's entry-point guard, so the
        sandbox launcher's one run is the edited one and every request read
        back was written by it. The scenario and the request are named in
        every assertion, so a regression that pins one endpoint of one
        request to its original value fails naming the scenario that sought
        it and the request that kept it."""
        for scenario, above_guard, moved, start, stop in self.SCENARIOS:
            with self.subTest(scenario=scenario):
                self._assert_window_edit(scenario, above_guard, moved, start, stop)


class StartupStuckRailHoldsShareOneTiming(unittest.TestCase):
    """The three stuck-rail holds state one timing.

    ``uvlo-reference-study/klt/gen_startup_requests.py`` builds the three
    stuck-rail holds -- the 2 V and 3 V holds, which grade the below-window
    checks, and the 5 V hold, which grades the released state -- as
    ``_hold()``, ``_ramp_or_hold()`` over the one ``HOLD_TRAN_STEP``,
    ``HOLD_SETTLED_START`` and ``HOLD_TRAN_STOP``: all three DUT bodies park
    at 20 us and carry the rail to 220 us. The byte comparison above holds
    each request to what its generator writes today, so a timing typed into
    each call site could be edited and regenerated to leave the other two
    reporting a different slice of the same hold protocol with every test
    green.

    The parity off the committed requests, which survives a deliberate
    re-pin, and an edit of each shared value in a sandbox, which the bytes
    cannot show. This is the one class reading the holds' committed window
    endpoints; ``StartupRampsShareOneStop`` reads the five ramps', which
    reach ``_ramp_or_hold()`` with timings of their own, as the brownout and
    the dead-init runs keep theirs.
    """

    GENERATOR = "uvlo-reference-study/klt/gen_startup_requests.py"
    DIRECTORY = "uvlo-reference-study/klt"
    TWO_VOLT = "request-startup-hold-2v0.json"
    THREE_VOLT = "request-startup-hold-3v0.json"
    FIVE_VOLT = "request-startup-hold-5v0.json"
    HOLDS = (TWO_VOLT, THREE_VOLT, FIVE_VOLT)
    STEP = "HOLD_TRAN_STEP"
    START = "HOLD_SETTLED_START"
    STOP = "HOLD_TRAN_STOP"
    # The edits: the window start is the issue's own, 120 us -> 130 us; the
    # stop, 220 us -> 200 us, inside the bodies' own 220 us parking; the
    # step, 10 ns -> 5 ns, #976's.
    EDITS = ((STEP, "5n"), (START, "130u"), (STOP, "200u"))

    def test_the_three_holds_share_one_timing(self) -> None:
        """Off the committed files: each of the three carries windowed rows
        ending where its transient stops, and across the three the step, the
        stop and the start of every row are the same."""
        timings = {}
        for name in self.HOLDS:
            with self.subTest(request=name):
                request = json.loads((STARTUP_KLT / name).read_text())
                step, stop = request["analysis"]["args"].split()
                starts = _window_starts(request)
                self.assertTrue(starts, f"{name} carries no settled window")
                self.assertEqual(_window_ends(request), [stop] * len(starts))
                start_values = set(starts)
                timings[name] = (step, stop, start_values)
                self.assertEqual(len(start_values), 1, starts)
        for name, timing in timings.items():
            self.assertEqual(timing, timings[self.TWO_VOLT], name)

    def _replayed(self, before: dict, edited: str, patched: str) -> dict:
        """The committed request as the generator writes it once the shared
        ``edited`` value reads ``patched``: the step moves the transient
        alone, the stop moves the transient and every windowed row's ``TO=``
        with it, the start moves every windowed row's ``FROM=`` alone. Each
        row keeps its name, unit and limits."""
        step, stop = before["analysis"]["args"].split()
        start = end = None
        if edited == self.STEP:
            step = patched
        elif edited == self.STOP:
            end = patched
            stop = patched
        else:
            start = patched

        return {
            **before,
            "analysis": {"kind": "tran", "args": f"{step} {stop}"},
            "measurements": [
                _rewindowed(row, start, end) for row in before["measurements"]
            ],
        }

    def test_a_shared_timing_edit_moves_all_three_holds(self) -> None:
        """The generator, run once per shared value edited: in all three
        holds alike the value moves wherever it is set -- ``analysis`` alone
        for the step, the transient stop with every windowed row's ``TO=``
        for the stop, every windowed row's ``FROM=`` alone for the start --
        and nothing else in them changes, each row keeping its measurements
        and limits; every other study request keeps its committed
        bytes."""
        for edited, patched in self.EDITS:
            with self.subTest(edited=edited):
                install = _install_above_entry_point(
                    self.GENERATOR, f"{edited} = {patched!r}"
                )
                # The 1k-grid holds (issue #1234) share the three timings:
                # that grid is this one with the deck swapped.
                documents = _regenerate_under_edit(
                    self, self.GENERATOR, self.DIRECTORY, install,
                    self.HOLDS + _all_twins(self.HOLDS),
                )
                for name, (before, after) in documents.items():
                    with self.subTest(request=name):
                        self.assertEqual(
                            after, self._replayed(before, edited, patched)
                        )


class StartupMeasurementsCarryOneName(unittest.TestCase):
    """Each startup measurement's row name is its own SPICE label.

    ``uvlo-reference-study/klt/gen_startup_requests.py`` builds every row
    on ``harness/klt_request.measurement``, which the trip and response
    rows build on too (``UvloTripAndResponseMeasurementsCarryOneName``):
    the helper writes the ``.meas tran <name>`` prefix from the row's own
    name, and each call site passes the rest of the line. The byte
    comparison above holds each request to what its generator writes today,
    so a row's name typed twice -- as the JSON ``name`` and again at the
    head of the SPICE string -- could be edited at the one argument and
    regenerated to leave the row's ``name`` disagreeing with its ``.meas``
    label with every test green.

    The parity off the committed requests, which survives a deliberate
    re-pin, and the edit in a sandbox, which the bytes cannot show -- run by
    ``UvloTripAndResponseMeasurementsCarryOneName``, which applies the
    ``t_alive`` rename beside the falling-trip rename in the study
    generator's one sandbox: the two name disjoint requests.
    """

    def test_every_row_is_labelled_by_its_own_name(self) -> None:
        """Off the committed files: the twelve startup requests each carry
        rows, and every one of them opens ``.meas tran`` with its own
        ``name``. The trip requests are ``harness/klt_uvlo.py``'s
        ``trip()`` and are read by
        ``UvloTripAndResponseMeasurementsCarryOneName``, not here."""
        requests = _tracked_startup_requests()
        self.assertEqual(len(requests), 12)
        for path in requests:
            with self.subTest(request=path.name):
                rows = json.loads(path.read_text())["measurements"]
                self.assertTrue(rows, f"{path.name} carries no measurement")
                for row in rows:
                    self.assertTrue(
                        row["spice"].startswith(f".meas tran {row['name']} "),
                        f"{path.name}: {row['name']} is not its row's SPICE "
                        f"label: {row['spice']}",
                    )


class StartupReleaseCrossingsShareOneDefinition(unittest.TestCase):
    """The slow ramps' release and the brown-out's re-release are one card.

    ``uvlo-reference-study/klt/gen_startup_requests.py`` states the graded
    release crossing once, in ``_release_crossing()``: the same ``FIND
    v(VDD_DRV) WHEN v(lockout)=<level>`` card with the same unit, ``uvlo``
    spec row and release floor for ``ramp_slow()``'s two slow ramps and
    ``brownout()``'s re-ramp, each caller passing its own row name and the
    brown-out its time gate, the re-release alone starting after the 1.5 V
    hold. The byte comparison above holds each request to what its
    generator writes today, so a crossing typed twice could be edited in
    one copy and regenerated to leave the other grading a different crossing
    with every test green, while the plan (README "Gate 3", item 1) grades
    the one release level on every power-on ramp and re-ramp alike.

    The parity off the committed requests, which survives a deliberate
    re-pin, and the edit in a sandbox, which the bytes cannot show. The slow
    ramps' report-only ``assert_v`` crossing bounds the pre-assert interval
    and stays ``ramp_slow()``'s own row; the fast ramps grade the settled
    end state instead and carry no release row. The sandbox run and its
    comparison are ``_regenerate_under_edit``'s; what the test reads back
    off the three documents the edit moves stays its own.
    """

    GENERATOR = "uvlo-reference-study/klt/gen_startup_requests.py"
    DIRECTORY = "uvlo-reference-study/klt"
    SLOW = "request-startup-ramp-slow.json"
    HARNESS = "request-startup-ramp-harness.json"
    RAMPS = (SLOW, HARNESS)
    BROWNOUT = "request-startup-brownout.json"
    CARRYING = RAMPS + (BROWNOUT,)
    RELEASE = "release_v"
    RERELEASE = "rerelease_v"
    # The brown-out's time gate: the search starts at the re-ramp, past the
    # 1.5 V hold, so the crossing found is not the power-on's own release.
    GATE = "TD=110u"
    # The edit is the issue's own: the crossing's edge, the first falling
    # crossing -> the second.
    COMMITTED_EDGE = "FALL=1"
    PATCHED_EDGE = "FALL=2"
    # The mirror-length sweep's headroom request (issue #1219) reports the
    # rail at which nvref falls through the gate-3 core-alive floor on the
    # same edge definition: its exit row moves with the release rows, and
    # its entry row, a rising crossing, does not.
    EXIT = "request-bandgap-pdk-r-bigmirror-headroom.json"
    REGULATION_EXIT = "regulation_exit_v"

    @classmethod
    def setUpClass(cls) -> None:
        cls.levels = _load_harness_uvlo_levels()
        cls.limits = _load_harness_uvlo_limits()

    def _release_rows(self) -> dict[tuple[str, str], dict]:
        """The committed release rows, by (request, row name), off the
        twelve startup requests -- having checked which of them carry one:
        exactly one row in each of the two slow ramps and the brown-out, and
        none anywhere else."""
        requests = {
            path.name: json.loads(path.read_text())
            for path in _tracked_startup_requests()
        }
        self.assertEqual(len(requests), 12)
        rows = {
            (request, row["name"]): row
            for request, req in requests.items()
            for row in req["measurements"]
            if row["name"] in (self.RELEASE, self.RERELEASE)
        }
        self.assertEqual(
            sorted(rows),
            [
                (self.BROWNOUT, self.RERELEASE),
                (self.HARNESS, self.RELEASE),
                (self.SLOW, self.RELEASE),
            ],
        )
        return rows

    def _one_definition(self, row: dict) -> dict:
        """A release row without what is its own -- the row's name, which is
        its label, and the time gate -- leaving the card and the grade the
        three rows must share."""
        shared = {key: value for key, value in row.items() if key != "name"}
        shared["spice"] = re.sub(
            r" TD=\S+",
            "",
            row["spice"].replace(f".meas tran {row['name']} ", "", 1),
        )
        return shared

    def test_the_release_crossings_are_one_definition(self) -> None:
        """Off the committed files: the two slow ramps carry exactly one
        ``release_v`` row each, the brown-out exactly one ``rerelease_v``
        row, and no other startup stimulus carries either. The three rows
        are the same card and the same grade -- the graded release crossing
        of the plan's item 1: ``VDD_DRV`` where ``lockout`` falls through
        the harness's fixed level, in volts, on the ``uvlo`` row, minimum
        limit at the falling-trip floor -- differing only in the label and
        in the time gate, which the re-release alone carries."""
        rows = self._release_rows()
        gates = {
            key: re.findall(r" TD=\S+", row["spice"])
            for key, row in rows.items()
        }
        self.assertEqual(
            gates,
            {
                (self.SLOW, self.RELEASE): [],
                (self.HARNESS, self.RELEASE): [],
                (self.BROWNOUT, self.RERELEASE): [f" {self.GATE}"],
            },
        )
        reference = self._one_definition(rows[(self.SLOW, self.RELEASE)])
        for key, row in rows.items():
            with self.subTest(request=key[0]):
                self.assertEqual(self._one_definition(row), reference)
        self.assertEqual(
            reference,
            {
                "unit": "V",
                "spec_row": "uvlo",
                "spice": (
                    "FIND v(VDD_DRV) WHEN v(lockout)="
                    f"{self.levels.LOCKOUT_LEVEL_V:g} {self.COMMITTED_EDGE}"
                ),
                "limits": {"min": self.limits.FALLING_RANGE[0]},
            },
        )

    def test_a_single_crossing_edit_moves_all_three_release_rows(self) -> None:
        """The generator, run once with the release crossing taken at the
        second falling edge: the release row of both slow ramps and the
        re-release row of the brown-out move in ``FALL=`` alone -- the
        re-release keeping its time gate -- and nothing else in the three
        requests does. The slow ramps' ``assert_v`` crossing keeps its row.
        The same changes apply to the 1k-flavour twins (issue #1234), which use
        the same requests with their decks swapped. Every other study request
        keeps its committed bytes.

        The edge is typed inside the shared builder, so there is no module
        name to rebind the way the step and stop edits do: the edit is
        applied by value -- the first ``FALL=1`` in the sandbox script, the
        shared definition's and the only one. On two typed cards that first
        one would be the slow ramp's, and the brown-out's re-release would
        stay on the first crossing. The headroom request's
        ``regulation_exit_v`` row (issue #1219) is the same falling-edge
        definition on nvref, so it moves with them and its rising entry row
        stays."""

        occurrences = []

        def take_second_edge(tmp: pathlib.Path) -> None:
            script = tmp / self.GENERATOR
            source = script.read_text()
            occurrences.append(source.count(self.COMMITTED_EDGE))
            script.write_text(
                source.replace(self.COMMITTED_EDGE, self.PATCHED_EDGE, 1)
            )

        # The 1k-grid twins of the three (issue #1234) move with them: that
        # grid is the committed one with the deck swapped.
        documents = _regenerate_under_edit(
            self, self.GENERATOR, self.DIRECTORY, take_second_edge,
            self.CARRYING + _all_twins(self.CARRYING) + (self.EXIT,),
        )
        for name, (before, after) in documents.items():
            with self.subTest(request=name):
                if name == self.EXIT:
                    crossing = self.REGULATION_EXIT
                elif name in (self.BROWNOUT, *_twins(self.BROWNOUT)):
                    crossing = self.RERELEASE
                else:
                    crossing = self.RELEASE
                expected_measurements = [
                    {
                        **row,
                        "spice": row["spice"].replace(
                            self.COMMITTED_EDGE, self.PATCHED_EDGE
                        ),
                    }
                    if row["name"] == crossing
                    else row
                    for row in before["measurements"]
                ]
                self.assertEqual(after["measurements"], expected_measurements)
                self.assertEqual(
                    {**after, "measurements": before["measurements"]}, before
                )
        # The edit landed in the shared definition: its edge is the one the
        # script states, so no second typed copy could sit in front of it
        # and take the edit.
        self.assertEqual(occurrences, [1])


class UvloTripAndResponseMeasurementsCarryOneName(unittest.TestCase):
    """Each UVLO trip and response measurement's row name is its own SPICE label.

    ``harness/klt_uvlo.py``'s trip builder and its response builder are
    built on ``harness/klt_request.measurement``, so each row's ``.meas``
    label is written from its JSON name, and the trip builder's two names
    are module constants the hysteresis expression reads too; the response
    row's name is one as well. The byte comparison above holds each request
    to what its
    generator writes today, and the classes that read a trip or response
    row read it by its JSON name, so a ``.meas`` label or a hysteresis
    operand typed apart from that name could be edited, regenerated and
    committed to leave a request whose rows no longer answer to their own
    names with every test green: the falling-trip name changed at the one
    argument would let both CLIs exit and keep the label and the operand on
    the old name.

    The parity off the committed requests, which survives a deliberate
    re-pin, and the edit in a sandbox, which the bytes cannot show.

    The measurement renames run once per generator: the study generator
    takes the ``t_alive`` rename beside the trip and response renames, and
    the sign-off generator the response row's beside the trip one -- two
    launches, each ``_regenerate_under_edit``'s, every request the edits do
    not name
    held to its committed bytes and each one they name returned as
    documents for the assertions here. Within a generator the edits name
    disjoint requests; the proof, per edit, that it leaves the other edits'
    requests byte-identical is given up. ``StartupMeasurementsCarryOneName``'s
    committed-file check stays its own; its sandbox run is this class's.
    """

    SIGNOFF = "uvlo-trip-verification/klt"
    STUDY = "uvlo-reference-study/klt"
    TRIP_GENERATOR = "uvlo-trip-verification/klt/gen_requests.py"
    STARTUP_GENERATOR = "uvlo-reference-study/klt/gen_startup_requests.py"
    # The sign-off trip and the study's trip grids, controls and diagnostics
    # all use the shared trip builder.
    SIGNOFF_TRIP = "uvlo-trip-verification/klt/request-trip.json"
    STUDY_TRIPS = (
        "uvlo-reference-study/klt/request-trip.json",
        "uvlo-reference-study/klt/request-bandgap-trip.json",
        "uvlo-reference-study/klt/request-bandgap-pdk-r-trip.json",
        "uvlo-reference-study/klt/request-bandgap-pdk-r-budget.json",
        "uvlo-reference-study/klt/request-bandgap-pdk-r-mirror.json",
        "uvlo-reference-study/klt/request-bandgap-pdk-r-trip-mc0.json",
        "uvlo-reference-study/klt/request-bandgap-pdk-r-bigpair-trip.json",
        "uvlo-reference-study/klt/request-bandgap-pdk-r-bigpair-trip-mc0.json",
        "uvlo-reference-study/klt/request-bandgap-pdk-r-trip-slow.json",
        "uvlo-reference-study/klt/request-bandgap-pdk-r-1k-trip.json",
        "uvlo-reference-study/klt/request-bandgap-pdk-r-1k-trip-slow.json",
        "uvlo-reference-study/klt/request-bandgap-pdk-r-bigmirror-trip.json",
        "uvlo-reference-study/klt/request-bandgap-pdk-r-bigmirror-trip-mc0.json",
        "uvlo-reference-study/klt/request-bandgap-pdk-r-bigmirror-headroom.json",
    )
    TRIP_REQUESTS = frozenset((SIGNOFF_TRIP, *STUDY_TRIPS))
    RESPONSE_REQUEST = "uvlo-trip-verification/klt/request-response.json"
    # The requests ``harness/klt_uvlo.py``'s ``response()`` builds for
    # the study, one per ``Vbe``/``dVbe`` candidate.
    STUDY_RESPONSES = (
        "uvlo-reference-study/klt/request-bandgap-response.json",
        "uvlo-reference-study/klt/request-bandgap-pdk-r-response.json",
    )
    RESPONSE_REQUESTS = frozenset((RESPONSE_REQUEST, *STUDY_RESPONSES))
    # The eight study stimuli that carry the report-only ``t_alive``
    # crossing: the 1 ns ramp, as its extra row, and the three dead-init
    # runs, on each of the two startup grids -- the committed one and the
    # 1k-flavour candidate's (issue #1234), which is its twin with the deck
    # swapped and carries the same rows.
    STARTUP_CARRYING = tuple(
        name
        for committed in (
            "request-startup-ramp-1ns.json",
            "request-startup-deadinit-2v0.json",
            "request-startup-deadinit-2v0-nokick.json",
            "request-startup-deadinit-5v0.json",
        )
        for name in (committed, *_twins(committed))
    )
    # The edits are the issues' own: the falling-trip row's name,
    # falling_trip_v -> falling_v; the startup ``t_alive`` row's,
    # t_alive -> time_alive; the response row's, response_s -> out_low_s.
    ROW = "falling_trip_v"
    PATCHED = "falling_v"
    STARTUP_ROW = "t_alive"
    STARTUP_PATCHED = "time_alive"
    RESPONSE_ROW = "response_s"
    RESPONSE_PATCHED = "out_low_s"
    # Reported rows a trip request carries beside its two graded trips: the
    # mirror-length sweep's headroom request (issue #1219) adds the rails at
    # which nvref crosses the gate-3 core-alive floor.
    REPORTED_BESIDE_THE_TRIPS = {
        "uvlo-reference-study/klt/request-bandgap-pdk-r-bigmirror-headroom.json": (
            "regulation_entry_v",
            "regulation_exit_v",
        ),
    }

    def test_every_row_is_labelled_by_its_own_name(self) -> None:
        """Off the committed files: the trip requests and the response
        requests each carry rows, and every one of them opens ``.meas tran``
        with its own ``name``; each trip request's hysteresis row reads the
        two other rows of its own request by name."""
        for rel in sorted(self.TRIP_REQUESTS | self.RESPONSE_REQUESTS):
            with self.subTest(request=rel):
                rows = json.loads((SIM / rel).read_text())["measurements"]
                self.assertTrue(rows, f"{rel} carries no measurement")
                for row in rows:
                    self.assertTrue(
                        row["spice"].startswith(f".meas tran {row['name']} "),
                        f"{rel}: {row['name']} is not its row's SPICE "
                        f"label: {row['spice']}",
                    )
                if rel in self.TRIP_REQUESTS:
                    (hysteresis,) = [row for row in rows if "PARAM='" in row["spice"]]
                    operands = (
                        hysteresis["spice"].split("PARAM='")[1].rstrip("'").split("-")
                    )
                    others = [row["name"] for row in rows if row is not hysteresis]
                    # The mirror-length sweep's headroom request (issue
                    # #1219) is a trip request with two reported rows after
                    # the graded ones; everywhere else the hysteresis reads
                    # the request's two other rows.
                    self.assertCountEqual(
                        operands,
                        [
                            name
                            for name in others
                            if name not in self.REPORTED_BESIDE_THE_TRIPS.get(rel, ())
                        ],
                    )
                    self.assertTrue(
                        set(self.REPORTED_BESIDE_THE_TRIPS.get(rel, ()))
                        <= set(others),
                        f"{rel}: a reported row named here is not in the request",
                    )

    def test_one_study_run_moves_the_startup_rows_and_the_trip_rows(self) -> None:
        """The study generator, run once with the ``t_alive`` row's name at
        ``time_alive``, the falling-trip row's name at ``falling_v`` on
        the sandbox's shared trip builder and the response row's name at
        ``out_low_s`` on its shared response builder: in each of the four
        requests that
        carry the ``t_alive`` row -- the 1 ns ramp and the three dead-init
        runs -- the JSON name and the ``.meas`` label move together, the
        row's unit and ``on_unreached`` and everything else in the request
        stay as committed; in each of the study's trip requests the
        JSON name, the ``.meas`` label and the hysteresis operand move
        together, the old name is gone from the request and nothing else in
        it changes; in each of the candidate response requests the
        graded row's JSON name and ``.meas`` label move together and the
        study's five appended rows stay as committed; every other study
        request keeps its committed bytes.

        The ``t_alive`` name is an argument of ``_t_alive()``, so there is
        no module name to rebind the way the step and stop edits do: that
        edit is applied by value -- the name's one quoted literal in the
        sandbox script. On two typed copies it would move the JSON name
        alone, and the SPICE label would stay ``t_alive``. The three edits
        name disjoint requests, so every request shows one rename alone."""

        def rename_all(tmp: pathlib.Path) -> None:
            self._rename_startup_row(tmp)
            self._rename_falling_trip(tmp)
            self._rename_response(tmp)

        trips = tuple(pathlib.Path(rel).name for rel in self.STUDY_TRIPS)
        responses = tuple(pathlib.Path(rel).name for rel in self.STUDY_RESPONSES)
        documents = _regenerate_under_edit(
            self,
            self.STARTUP_GENERATOR,
            self.STUDY,
            rename_all,
            self.STARTUP_CARRYING + trips + responses,
        )
        for name, (before, after) in documents.items():
            with self.subTest(request=name):
                if name in self.STARTUP_CARRYING:
                    self._assert_renamed_row(
                        before, after, name, self.STARTUP_ROW, self.STARTUP_PATCHED
                    )
                elif name in responses:
                    self._assert_renamed_row(
                        before, after, name, self.RESPONSE_ROW, self.RESPONSE_PATCHED
                    )
                else:
                    self._assert_renamed_trip(before, after, name)

    def test_one_signoff_run_moves_the_response_row_and_the_trip_row(self) -> None:
        """The sign-off generator, run once with the response row's name at
        ``out_low_s`` on the sandbox's shared response builder and the
        falling-trip row's name at ``falling_v`` on its shared trip builder:
        in ``request-response.json`` the
        JSON name and the ``.meas`` label move together and the unit, the
        grading and everything else in the request stay as committed; in
        ``request-trip.json`` the JSON name, the ``.meas`` label and the
        hysteresis operand move together, the old name is gone from the
        request and nothing else in it changes; the two rail requests keep
        their committed bytes."""

        def rename_both(tmp: pathlib.Path) -> None:
            self._rename_response(tmp)
            self._rename_falling_trip(tmp)

        response = pathlib.Path(self.RESPONSE_REQUEST).name
        documents = _regenerate_under_edit(
            self,
            self.TRIP_GENERATOR,
            self.SIGNOFF,
            rename_both,
            (pathlib.Path(self.SIGNOFF_TRIP).name, response),
        )
        for name, (before, after) in documents.items():
            with self.subTest(request=name):
                if name == response:
                    self._assert_renamed_row(
                        before, after, name, self.RESPONSE_ROW, self.RESPONSE_PATCHED
                    )
                else:
                    self._assert_renamed_trip(before, after, name)

    def _assert_renamed_trip(self, before: dict, after: dict, rel: str) -> None:
        """The one trip request under the edit: the old name's three
        occurrences -- the JSON name, the ``.meas`` label and the hysteresis
        operand -- are the new name's, and nothing else in the request
        moves. The documents are as ``_regenerate_under_edit`` returns them,
        parsed, so the occurrences are counted over each serialized anew: a
        row's name is nothing JSON escapes, and the count is the file's."""
        committed, regenerated = json.dumps(before), json.dumps(after)
        self.assertEqual(committed.count(self.ROW), 3, rel)
        self.assertNotIn(self.PATCHED, committed)
        self.assertEqual(regenerated.count(self.ROW), 0, rel)
        self.assertEqual(regenerated.count(self.PATCHED), 3, rel)
        self.assertEqual(
            after["measurements"],
            [
                {
                    **row,
                    "spice": row["spice"].replace(self.ROW, self.PATCHED),
                    **({"name": self.PATCHED} if row["name"] == self.ROW else {}),
                }
                for row in before["measurements"]
            ],
        )
        self.assertEqual({**after, "measurements": before["measurements"]}, before)

    def _assert_renamed_row(
        self, before: dict, after: dict, rel: str, row: str, patched: str
    ) -> None:
        """The one request under a row's rename -- the ``t_alive`` row's in
        each of the four startup requests, the response row's in
        ``request-response.json`` and in the study's candidate response
        requests: the committed request carries the one row
        by that name, the renamed row opens ``.meas tran`` with its new
        name, every row is as committed but for that row's name and label,
        and nothing else in the request moves."""
        carrying = [entry["name"] for entry in before["measurements"]].count(row)
        self.assertEqual(carrying, 1, rel)
        (moved,) = [
            entry for entry in after["measurements"] if entry["name"] == patched
        ]
        self.assertTrue(
            moved["spice"].startswith(f".meas tran {patched} "),
            f"{rel}: the row's name moved to {patched} but its SPICE label "
            f"did not: {moved['spice']}",
        )
        self.assertEqual(
            after["measurements"],
            [
                {
                    **entry,
                    "name": patched,
                    "spice": entry["spice"].replace(
                        f".meas tran {row} ", f".meas tran {patched} ", 1
                    ),
                }
                if entry["name"] == row
                else entry
                for entry in before["measurements"]
            ],
        )
        self.assertEqual({**after, "measurements": before["measurements"]}, before)

    def _rename_falling_trip(self, tmp: pathlib.Path) -> None:
        """The edit, appended to the sandbox's ``harness/klt_uvlo.py`` the
        way the transient-argument and sweep-axis edits are to their copies:
        the builder reads the name off its module when it runs."""
        module = tmp / "harness" / "klt_uvlo.py"
        module.write_text(module.read_text() + f"\nFALLING_TRIP_NAME = {self.PATCHED!r}\n")

    def _rename_response(self, tmp: pathlib.Path) -> None:
        """The response row's rename, appended to the sandbox's
        ``harness/klt_uvlo.py`` as the falling-trip one is: the shared
        response builder reads the name off its module when it runs, for
        the sign-off request and the study's alike."""
        module = tmp / "harness" / "klt_uvlo.py"
        module.write_text(
            module.read_text() + f"\nRESPONSE_NAME = {self.RESPONSE_PATCHED!r}\n"
        )

    def _rename_startup_row(self, tmp: pathlib.Path) -> None:
        """The ``t_alive`` rename: the name is an argument of ``_t_alive()``,
        so there is no module name to rebind -- by value, the name's one
        quoted literal in the sandbox's study script."""
        script = tmp / self.STARTUP_GENERATOR
        script.write_text(
            script.read_text().replace(
                f'"{self.STARTUP_ROW}"', f'"{self.STARTUP_PATCHED}"', 1
            )
        )


class StartupRequestsAreNamedForTheirDecks(unittest.TestCase):
    """Each startup request is filed under the name its own deck gives it.

    ``uvlo-reference-study/klt/gen_startup_requests.py`` declares each of the
    twelve startup cases once (issue #1301): the deck's header, supply card
    and DUT beside the direct request-builder call that runs it, and the
    body's file name is that call's own ``netlist`` -- which
    ``_startup_request_name()`` makes the request file's -- so a request
    cannot keep a name its deck does not give it and a deck cannot be
    rendered that no request runs. The case names were a list of their own
    before, spelled again in twelve builder calls in ``main()``: a 3 V hold
    key renamed in the list alone regenerated both 3 V requests on decks
    that were never written, and -- typed twice per request, as the key of
    its ``reqs`` dict and again as the deck the request runs -- the 3 V hold
    could point at the 2 V deck and leave ``request-startup-hold-3v0.json``
    on the 2 V stimulus with every test green, while the README's replay
    command names all twelve files and the study reports the two decks as
    separate rows: the batch would have run the 2 V stimulus twice and
    omitted the 3 V one. The trip requests keep their explicit names: each
    mc0 control shares its candidate's deck by design, and the slow-ramp
    grid has its own deck (issue #1201).

    The parity off the committed requests, which survives a deliberate
    re-pin, and the rename in a sandbox, which the bytes cannot show.
    """

    GENERATOR = "uvlo-reference-study/klt/gen_startup_requests.py"
    DIRECTORY = "uvlo-reference-study/klt"
    THREE_VOLT = "request-startup-hold-3v0.json"
    THREE_VOLT_DECK = "body-startup-hold-3v0.spice"
    # The rename (issue #1301): the 3 V hold's deck, renamed once in the
    # sandbox's script to a case name no committed file carries.
    RENAMED_DECK = "body-startup-hold-3v0-renamed.spice"
    RENAMED = "request-startup-hold-3v0-renamed.json"
    # The MKICK-deleted negative control, which the rename must leave alone
    # on each grid: its request still runs its committed deck, and that deck
    # still includes the deleted-kick DUT -- of the ideal-resistor candidate,
    # or of its 1k-flavour variant -- and not the candidate's.
    CONTROL = "request-startup-deadinit-2v0-nokick.json"
    CONTROL_DECK = "body-startup-deadinit-2v0-nokick.spice"
    CONTROL_DUTS = (
        ("", "uvlo_bandgap_ref.spice", "uvlo_bandgap_ref_nokick.spice"),
        (
            STARTUP_1K_INFIX,
            "uvlo_bandgap_ref_pdk_r_1k.spice",
            "uvlo_bandgap_ref_pdk_r_1k_nokick.spice",
        ),
        (
            STARTUP_BIGMIRROR_INFIX,
            "uvlo_bandgap_ref_pdk_r_bigmirror.spice",
            "uvlo_bandgap_ref_pdk_r_bigmirror_nokick.spice",
        ),
    )

    def test_each_request_is_named_for_the_deck_it_runs(self) -> None:
        """Off the committed files: twelve startup requests, no two of them
        sharing a deck, and each filed under its own deck's case name --
        ``request-<case>.json`` for ``body-startup-<case>.spice``."""
        decks = set()
        requests = _tracked_startup_requests()
        self.assertEqual(len(requests), 12)
        for path in requests:
            with self.subTest(request=path.name):
                deck = json.loads(path.read_text())["netlist"]
                decks.add(deck)
                case = deck.removeprefix("body-").removesuffix(".spice")
                self.assertEqual(
                    path.name,
                    f"request-{case}.json",
                    f"{path.name} is not named for the deck it runs, {deck}",
                )
        self.assertEqual(len(decks), 12, "two startup requests share a deck")

    @staticmethod
    def _deck(infix: str, name: str) -> str:
        """A committed-grid startup body's name on the grid ``infix`` marks."""
        if not infix:
            return name
        return name.replace("body-startup-", f"body-startup-{infix}-")

    @staticmethod
    def _request(infix: str, name: str) -> str:
        """A committed-grid startup request's name on the grid ``infix``
        marks."""
        return _startup_prefix(infix) + name.removeprefix(_startup_prefix(""))

    @staticmethod
    def _grid_requests(names: list[str], infix: str) -> list[str]:
        """The startup request names among ``names`` that are the grid
        ``infix`` marks: its prefix, and not a longer grid's."""
        mine = _startup_prefix(infix)
        longer = [
            _startup_prefix(other)
            for other in STARTUP_PREFIXES
            if len(_startup_prefix(other)) > len(mine)
        ]
        return sorted(
            name
            for name in names
            if name.startswith(mine)
            and not any(name.startswith(prefix) for prefix in longer)
        )

    def test_a_case_renamed_once_moves_its_deck_and_request_on_each_grid(
        self,
    ) -> None:
        """The generator, run once with the 3 V hold's deck renamed to an
        unused name -- in the one place the script states it, the builder
        call declared beside the deck -- so the rename reaches the body and
        the request alike. On each grid the renamed request is written under
        the new case's name and runs the newly rendered deck -- the old
        deck's text, the 1k twin's provenance header naming its new source
        -- as the same request with the deck swapped; the old request and
        the old deck are not written; and the grid still carries its twelve
        cases, the committed requests with the one case renamed. The
        MKICK-deleted control is untouched on each grid, every other
        request, deck and campaign keeps its committed bytes, and the deck
        is stated once, so no second typed copy of it stayed behind. On the
        two lists a deck renamed in one alone left both 3 V requests
        written on decks that were not."""
        occurrences = []

        def rename(tmp: pathlib.Path) -> None:
            script = tmp / self.GENERATOR
            source = script.read_text()
            occurrences.append(source.count(f'"{self.THREE_VOLT_DECK}"'))
            script.write_text(
                source.replace(
                    f'"{self.THREE_VOLT_DECK}"', f'"{self.RENAMED_DECK}"', 1
                )
            )

        tmp = _run_in_sandbox(self, self.GENERATOR, rename)
        klt = tmp / self.DIRECTORY
        # The deck is stated once, in the builder call declared beside it,
        # so the rename replaced that call's own deck and no second typed
        # copy of it stayed behind.
        self.assertEqual(occurrences, [1])

        old, renamed = set(), set()
        for infix in STARTUP_PREFIXES:
            with self.subTest(grid=infix or "committed"):
                old_deck = self._deck(infix, self.THREE_VOLT_DECK)
                new_deck = self._deck(infix, self.RENAMED_DECK)
                old_request = self._request(infix, self.THREE_VOLT)
                new_request = self._request(infix, self.RENAMED)
                old |= {old_deck, old_request}
                renamed |= {new_deck, new_request}
                # The renamed request is filed under the new case's name and
                # runs the deck rendered under it ...
                request = _parse_request((klt / new_request).read_bytes())
                self.assertEqual(request["netlist"], new_deck)
                self.assertTrue(
                    (klt / new_deck).is_file(),
                    f"{new_request} runs a deck {self.GENERATOR} did not render",
                )
                # ... and is the committed request with the deck swapped.
                committed = _parse_request((STARTUP_KLT / old_request).read_bytes())
                self.assertEqual(committed["netlist"], old_deck)
                self.assertEqual({**request, "netlist": old_deck}, committed)
                # The deck is the committed one's text: a startup body's
                # header does not name its own file, and the 1k twin's
                # provenance header names its source once.
                expected = (STARTUP_KLT / old_deck).read_text()
                if infix:
                    self.assertEqual(expected.count(self.THREE_VOLT_DECK), 1)
                    expected = expected.replace(self.THREE_VOLT_DECK, self.RENAMED_DECK)
                self.assertEqual((klt / new_deck).read_text(), expected)

        # Exactly the files the generator commits, the one case renamed on
        # each grid: the old request and deck are not written and the
        # renamed ones are, and every other file -- the shared trip requests
        # and decks, the campaigns and the MKICK-deleted control's request
        # and deck among them -- keeps its committed bytes.
        staged = {
            pathlib.Path(rel).name
            for rel in (*SCRIPT_INPUTS[self.GENERATOR], self.GENERATOR)
        }
        written = sorted(
            f"{self.DIRECTORY}/{name}"
            for name in _written_files(klt)
            if name not in staged
        )
        pinned = {
            *GENERATED_BODIES[self.GENERATOR],
            *_tracked_requests()[self.DIRECTORY],
            *GENERATED_CAMPAIGNS[self.GENERATOR],
        }
        gone = {f"{self.DIRECTORY}/{name}" for name in old}
        moved = {f"{self.DIRECTORY}/{name}" for name in renamed}
        expected = (pinned - gone) | moved
        self.assertEqual(
            written,
            sorted(expected),
            f"{self.GENERATOR} does not write exactly its committed files with "
            f"{self.THREE_VOLT} and its deck renamed on each grid: "
            f"{sorted(set(written) - expected)} written but not expected; "
            f"{sorted(expected - set(written))} expected but not written",
        )
        for rel in sorted(pinned - gone):
            with self.subTest(kept=rel):
                self.assertEqual((tmp / rel).read_bytes(), (SIM / rel).read_bytes())

        # Each grid still carries its cases -- twelve, or the sweep's
        # eleven: the committed requests with the one case renamed, no more
        # and no fewer.
        names = [pathlib.Path(rel).name for rel in written]
        for infix in STARTUP_PREFIXES:
            with self.subTest(grid=infix or "committed"):
                self.assertEqual(
                    self._grid_requests(names, infix),
                    sorted(
                        self._request(infix, self.RENAMED)
                        if path.name == self._request(infix, self.THREE_VOLT)
                        else path.name
                        for path in _tracked_startup_requests(infix)
                    ),
                )

        # The MKICK-deleted control is untouched on each grid: its request
        # still runs its committed deck, which still includes the
        # deleted-kick DUT and not the candidate's.
        for infix, candidate, nokick in self.CONTROL_DUTS:
            control = self._request(infix, self.CONTROL)
            deck = self._deck(infix, self.CONTROL_DECK)
            with self.subTest(control=control):
                self.assertEqual(
                    json.loads((klt / control).read_text())["netlist"], deck
                )
                cards = _deck_cards(klt / deck)
                self.assertEqual(cards.count(f'.include "../{nokick}"'), 1)
                self.assertNotIn(f'.include "../{candidate}"', cards)


class The1kFlavourExperimentDiffersInTheTwoResistorsAlone(unittest.TestCase):
    """The buildable-flavour re-measurement changes one thing, read off the
    committed files (issue #1234).

    ``uvlo-reference-study/uvlo_bandgap_ref_pdk_r_1k.spice`` is the
    PDK-resistor candidate with ``Rdet`` and ``Rfb`` moved from the 2k
    high-sheet model to the 1k one the installed gf180mcuD build has, and
    the study compares its grids with the 2k candidate's. A second edit to
    the variant, a deck that carried more than the DUT include, or a 1k
    startup request that was not its committed twin with the deck swapped
    would make that comparison a comparison of two things. The byte
    comparison above pins each file to what the generator writes today;
    this reads the parity off the committed files, so it survives a
    deliberate re-pin.
    """

    STUDY = STARTUP_KLT.parent
    BASELINE = "uvlo_bandgap_ref_pdk_r.spice"
    VARIANT = "uvlo_bandgap_ref_pdk_r_1k.spice"
    CONTROL = "uvlo_bandgap_ref_pdk_r_1k_nokick.spice"
    KICK = "XMKICK"
    RESIZED = ("XRdet", "XRfb")
    BASELINE_FLAVOUR = "ppolyf_u_2k_6p0"
    VARIANT_FLAVOUR = "ppolyf_u_1k_6p0"
    TRIPS = (
        ("body-bandgap-pdk-r-trip.spice", "body-bandgap-pdk-r-1k-trip.spice"),
        (
            "body-bandgap-pdk-r-trip-slow.spice",
            "body-bandgap-pdk-r-1k-trip-slow.spice",
        ),
    )

    @classmethod
    def _dut_lines(cls, name: str) -> list[str]:
        # Below the header: from the commented ``.subckt`` card on.
        lines = (cls.STUDY / name).read_text().splitlines()
        (start,) = [
            index for index, line in enumerate(lines) if line.startswith("*.subckt uvlo ")
        ]
        return lines[start:]

    @classmethod
    def _cards(cls, path: pathlib.Path) -> list[str]:
        return [
            line for line in path.read_text().splitlines() if line and not line.startswith("*")
        ]

    def _over_variant(self, baseline: str, twin: str, dut: str, base_dut: str) -> None:
        """``twin`` is ``baseline`` -- two deck names under ``STARTUP_KLT`` --
        with its DUT include of ``base_dut`` swapped for ``dut``, and every
        line it adds above the baseline is a comment."""
        include = f'.include "../{base_dut}"'
        self.assertEqual(self._cards(STARTUP_KLT / baseline).count(include), 1, baseline)
        base_lines = (STARTUP_KLT / baseline).read_text().splitlines()
        twin_lines = (STARTUP_KLT / twin).read_text().splitlines()
        self.assertEqual(
            twin_lines[-len(base_lines):],
            [
                f'.include "../{dut}"' if line == include else line
                for line in base_lines
            ],
            twin,
        )
        added = twin_lines[: len(twin_lines) - len(base_lines)]
        self.assertTrue(added, twin)
        self.assertTrue(
            all(line.startswith("*") for line in added),
            f"{twin}: the lines it adds above {baseline} are not all comments",
        )

    def test_the_variant_differs_in_the_two_megaohm_resistors_alone(self) -> None:
        """Below their headers the variant is the baseline with exactly the
        ``XRdet`` and ``XRfb`` lines changed -- the 2k model for the 1k one
        at the same width and a re-solved length -- and nothing else."""
        baseline = self._dut_lines(self.BASELINE)
        variant = self._dut_lines(self.VARIANT)
        self.assertEqual(len(variant), len(baseline))
        changed = [(old, new) for old, new in zip(baseline, variant) if old != new]
        self.assertEqual([old.split()[0] for old, _ in changed], list(self.RESIZED))
        length = re.compile(r" r_length=(\S+) ")
        for old, new in changed:
            with self.subTest(device=old.split()[0]):
                self.assertEqual(old.count(self.BASELINE_FLAVOUR), 1)
                self.assertEqual(new.count(self.VARIANT_FLAVOUR), 1)
                self.assertNotIn(self.VARIANT_FLAVOUR, old)
                self.assertNotIn(self.BASELINE_FLAVOUR, new)
                # The device and the length are the edit; with both
                # blanked the two lines are one card.
                self.assertEqual(
                    length.sub(" r_length=<l> ", new).replace(
                        self.VARIANT_FLAVOUR, self.BASELINE_FLAVOUR
                    ),
                    length.sub(" r_length=<l> ", old),
                    f"{old.split()[0]}: something other than the device and length moved",
                )
                (old_length,), (new_length,) = length.findall(old), length.findall(new)
                self.assertGreater(
                    float(new_length.removesuffix("u")),
                    float(old_length.removesuffix("u")),
                    "the length was not re-solved for the lower sheet resistance",
                )
                self.assertIn(" r_width=1u", new)

    def test_the_negative_control_is_the_variant_without_the_kicker(self) -> None:
        """The 1k grid's control DUT is the 1k variant with the ``XMKICK``
        instance (and its continuation) deleted, as the committed control's
        is the committed candidate's."""
        variant = self._dut_lines(self.VARIANT)
        control = self._dut_lines(self.CONTROL)
        (kick,) = [i for i, line in enumerate(variant) if line.startswith(self.KICK)]
        self.assertTrue(variant[kick + 1].startswith("+"), "the kicker has no continuation")
        self.assertEqual(control, variant[:kick] + variant[kick + 2 :])
        self.assertFalse(any(line.startswith(self.KICK) for line in control))

    def test_the_trip_decks_are_the_candidates_decks_over_the_variant(self) -> None:
        """Both of the variant's trip decks are the PDK-resistor candidate's
        -- the graded 20 us one and the 200 us one -- with the DUT include
        swapped and nothing else."""
        for baseline, twin in self.TRIPS:
            with self.subTest(deck=twin):
                self._over_variant(baseline, twin, self.VARIANT, self.BASELINE)

    def test_the_startup_grid_is_the_committed_grid_over_the_variant(self) -> None:
        """Twelve 1k startup requests, one per committed stimulus, each its
        twin parsed-equal but for ``netlist``, and each netlist the twin's
        deck with the candidate's infix; each deck is the twin's deck with
        the DUT include swapped -- the control's for the control's nokick DUT
        -- and nothing else."""
        twins = {
            path.name: path
            for path in _tracked_startup_requests(STARTUP_1K_INFIX)
        }
        self.assertEqual(len(twins), 12)
        self.assertEqual(
            sorted(twins), sorted(map(_1k_twin, (p.name for p in _tracked_startup_requests())))
        )
        for name, path in sorted(twins.items()):
            committed_name = name.replace(
                _startup_prefix(STARTUP_1K_INFIX), _startup_prefix("")
            )
            committed = json.loads((STARTUP_KLT / committed_name).read_text())
            netlist = committed["netlist"].replace(
                "body-startup-", f"body-startup-{STARTUP_1K_INFIX}-"
            )
            with self.subTest(request=name):
                self.assertEqual(
                    _parse_request(path.read_text()),
                    _parse_request(json.dumps({**committed, "netlist": netlist})),
                )
            nokick = "nokick" in committed_name
            self._over_variant(
                committed["netlist"],
                netlist,
                self.CONTROL if nokick else self.VARIANT,
                "uvlo_bandgap_ref_nokick.spice" if nokick else "uvlo_bandgap_ref.spice",
            )


class TheResizedMirrorExperimentDiffersInTheFiveDevicesAlone(unittest.TestCase):
    """The core-mirror sizing experiment changes one thing, read off the
    committed files (issue #1219).

    ``uvlo-reference-study/uvlo_bandgap_ref_pdk_r_bigmirror.spice`` is the
    #1183 enlarged-pair variant with its core mirror and amplifier load
    lengthened, and the study compares its grids with the enlarged pair's
    under the same seeds. A second edit to the variant, a deck that carried
    more than the DUT include, a campaign that drifted from the enlarged
    pair's, or a startup request that was not its committed twin with the
    deck swapped would make that comparison a comparison of two things.
    The mirror-length sweep is held the same way: its DUT is the variant
    with the five lengths made one parameter, 2 um being the enlarged-pair
    candidate and 20 um the variant, and its requests are the variant's
    with that parameter as their axis. The byte comparison above pins each
    file to what the generator writes today; this reads the parity off the
    committed files, so it survives a deliberate re-pin.
    """

    STUDY = STARTUP_KLT.parent
    BASELINE = "uvlo_bandgap_ref_pdk_r_bigpair.spice"
    VARIANT = "uvlo_bandgap_ref_pdk_r_bigmirror.spice"
    CONTROL = "uvlo_bandgap_ref_pdk_r_bigmirror_nokick.spice"
    SWEEP_DUT = "uvlo_bandgap_ref_pdk_r_bigmirror_lmos.spice"
    KICK = "XMKICK"
    RESIZED = ("XMP1", "XMP2", "XMP3", "XMALP1", "XMALP2")
    BASELINE_TRIP_DECK = "body-bandgap-pdk-r-bigpair-trip.spice"
    TRIP_DECK = "body-bandgap-pdk-r-bigmirror-trip.spice"
    SWEEP_TRIP_DECK = "body-bandgap-pdk-r-bigmirror-lmos-trip-slow.spice"
    CAMPAIGN = "campaign-bandgap-pdk-r-bigmirror.json"
    HEADROOM = "request-bandgap-pdk-r-bigmirror-headroom.json"
    # The sweep's axis: the committed length to the variant's, in 2 um
    # steps, and the row names the headroom request adds.
    LMOS = [2, 4, 6, 8, 10, 12, 14, 16, 18, 20]
    RAILS = ("regulation_entry_v", "regulation_exit_v")

    @classmethod
    def _dut_lines(cls, name: str) -> list[str]:
        # Below the header: from the commented ``.subckt`` card on.
        lines = (cls.STUDY / name).read_text().splitlines()
        (start,) = [
            index for index, line in enumerate(lines) if line.startswith("*.subckt uvlo ")
        ]
        return lines[start:]

    @classmethod
    def _cards(cls, path: pathlib.Path) -> list[str]:
        return [
            line for line in path.read_text().splitlines() if line and not line.startswith("*")
        ]

    def _over(self, baseline: str, twin: str, dut: str, base_dut: str) -> None:
        """``twin`` is ``baseline`` -- two deck names under ``STARTUP_KLT`` --
        with its DUT include of ``base_dut`` swapped for ``dut``, and every
        line it adds above the baseline is a comment."""
        include = f'.include "../{base_dut}"'
        self.assertEqual(self._cards(STARTUP_KLT / baseline).count(include), 1, baseline)
        base_lines = (STARTUP_KLT / baseline).read_text().splitlines()
        twin_lines = (STARTUP_KLT / twin).read_text().splitlines()
        self.assertEqual(
            twin_lines[-len(base_lines):],
            [
                f'.include "../{dut}"' if line == include else line
                for line in base_lines
            ],
            twin,
        )
        added = twin_lines[: len(twin_lines) - len(base_lines)]
        self.assertTrue(added, twin)
        self.assertTrue(
            all(line.startswith("*") for line in added),
            f"{twin}: the lines it adds above {baseline} are not all comments",
        )

    def test_the_variant_differs_in_the_five_resized_devices_alone(self) -> None:
        """Below their headers the variant is the enlarged-pair candidate
        with exactly ``XMP1``, ``XMP2``, ``XMP3``, ``XMALP1`` and ``XMALP2``
        changed -- the channel length 2 um to 20 um at the same 5 um width --
        and nothing else, so the #1183 input pair and every resistor ratio
        are the baseline's."""
        baseline = self._dut_lines(self.BASELINE)
        variant = self._dut_lines(self.VARIANT)
        self.assertEqual(len(variant), len(baseline))
        changed = [(old, new) for old, new in zip(baseline, variant) if old != new]
        self.assertEqual([old.split()[0] for old, _ in changed], list(self.RESIZED))
        geometry = re.compile(r" L=(\d+)u W=(\d+)u ")
        for old, new in changed:
            with self.subTest(device=old.split()[0]):
                self.assertIn(" pfet_06v0 ", old)
                (old_l, old_w), = geometry.findall(old)
                (new_l, new_w), = geometry.findall(new)
                self.assertEqual((old_l, old_w), ("2", "5"))
                self.assertEqual((new_l, new_w), ("20", "5"))
                self.assertEqual(
                    geometry.sub(" L=<l>u W=<w>u ", old),
                    geometry.sub(" L=<l>u W=<w>u ", new),
                    "something other than the length moved",
                )
        # The three pairs the budget names after the mirror: the input pair
        # is the #1183 one, the comparator's two are the candidate's.
        devices = {line.split()[0]: line for line in variant}
        for name in ("XMAMP1", "XMAMP2"):
            self.assertIn(" L=10u W=50u ", devices[name])
        for name in ("XMP1", "XMP2", "XMP3", "XMALP1", "XMALP2"):
            self.assertIn(" L=20u W=5u ", devices[name])

    def test_the_negative_control_is_the_variant_without_the_kicker(self) -> None:
        """The variant's startup control runs the variant with the
        ``XMKICK`` instance (and its continuation) deleted, as the committed
        control's is the committed candidate's."""
        variant = self._dut_lines(self.VARIANT)
        control = self._dut_lines(self.CONTROL)
        (kick,) = [i for i, line in enumerate(variant) if line.startswith(self.KICK)]
        self.assertTrue(variant[kick + 1].startswith("+"), "the kicker has no continuation")
        self.assertEqual(control, variant[:kick] + variant[kick + 2 :])
        self.assertFalse(any(line.startswith(self.KICK) for line in control))

    def test_the_sweep_dut_is_the_variant_at_one_shared_length(self) -> None:
        """The sweep's DUT is the variant with its five resized devices'
        length made one parameter, defaulting to the variant's 20 um: read
        at 2 um it is the enlarged-pair candidate line for line, and read at
        20 um the variant, so the sweep's axis runs from the one to the
        other and nothing else moves."""
        variant = self._dut_lines(self.VARIANT)
        sweep = self._dut_lines(self.SWEEP_DUT)
        self.assertEqual(len(sweep), len(variant))
        parameter = " L='lmos*1u' W=5u "
        self.assertEqual(
            [line.replace(parameter, " L=20u W=5u ") for line in sweep], variant
        )
        self.assertEqual(
            [line.replace(parameter, " L=2u W=5u ") for line in sweep],
            self._dut_lines(self.BASELINE),
        )
        cards = self._cards(self.STUDY / self.SWEEP_DUT)
        (declared,) = [card for card in cards if card.startswith(".param ")]
        self.assertEqual(declared, ".param lmos=20")

    def test_the_trip_decks_are_the_candidates_decks_over_the_duts(self) -> None:
        """The variant's trip deck is the enlarged pair's cards with the
        DUT include swapped, and the sweep's slow deck is the #1201 slow
        deck's cards with the sweep DUT's. Each is rendered from the #457
        source deck under its own header, so the cards, not the lines, are
        what it shares with the deck it is read beside."""
        for baseline, twin, dut, base_dut in (
            (self.BASELINE_TRIP_DECK, self.TRIP_DECK, self.VARIANT, self.BASELINE),
            (
                "body-bandgap-pdk-r-trip-slow.spice",
                self.SWEEP_TRIP_DECK,
                self.SWEEP_DUT,
                "uvlo_bandgap_ref_pdk_r.spice",
            ),
        ):
            with self.subTest(deck=twin):
                include = f'.include "../{base_dut}"'
                cards = self._cards(STARTUP_KLT / baseline)
                self.assertEqual(cards.count(include), 1, baseline)
                self.assertEqual(
                    self._cards(STARTUP_KLT / twin),
                    [f'.include "../{dut}"' if card == include else card for card in cards],
                )

    def test_the_campaign_is_the_enlarged_pair_campaign_over_the_variant(self) -> None:
        """The variant's mismatch campaign is the enlarged pair's -- draws,
        seeds, corner sections, ramp, limits and negative control -- over
        the variant's trip body alone, so the two are the same draws on two
        circuits."""
        campaign = json.loads(
            (STARTUP_KLT / "campaign-bandgap-pdk-r-bigpair.json").read_text()
        )
        self.assertEqual(campaign["netlist"], self.BASELINE_TRIP_DECK)
        self.assertEqual(
            json.loads((STARTUP_KLT / self.CAMPAIGN).read_text()),
            {**campaign, "netlist": self.TRIP_DECK},
        )

    def test_the_startup_grid_is_the_committed_grid_over_the_variant(self) -> None:
        """Twelve startup requests over the variant, one per committed
        stimulus, each its twin parsed-equal but for ``netlist``, and each
        netlist the twin's deck with the variant's infix; each deck is the
        twin's deck with the DUT include swapped -- the control's for the
        control's nokick DUT -- and nothing else."""
        twins = {
            path.name: path
            for path in _tracked_startup_requests(STARTUP_BIGMIRROR_INFIX)
        }
        self.assertEqual(len(twins), 12)
        self.assertEqual(
            sorted(twins),
            sorted(_grid_twin(p.name, STARTUP_BIGMIRROR_INFIX) for p in _tracked_startup_requests()),
        )
        for name, path in sorted(twins.items()):
            committed_name = name.replace(
                _startup_prefix(STARTUP_BIGMIRROR_INFIX), _startup_prefix("")
            )
            committed = json.loads((STARTUP_KLT / committed_name).read_text())
            netlist = _grid_deck(committed["netlist"], STARTUP_BIGMIRROR_INFIX)
            with self.subTest(request=name):
                self.assertEqual(
                    _parse_request(path.read_text()),
                    _parse_request(json.dumps({**committed, "netlist": netlist})),
                )
            nokick = "nokick" in committed_name
            self._over(
                committed["netlist"],
                netlist,
                self.CONTROL if nokick else self.VARIANT,
                "uvlo_bandgap_ref_nokick.spice" if nokick else "uvlo_bandgap_ref.spice",
            )

    def test_the_sweep_is_the_variants_grid_with_the_length_axis(self) -> None:
        """Eleven sweep requests, the committed grid's graded members: each
        is the variant's own request with the deck swapped for the sweep's
        and a ``corners.params`` axis over ``lmos`` added, and nothing else;
        no control is swept. The headroom request is the #1201 slow trip
        request over the sweep's slow deck with the same axis and two
        reported rows after the graded ones."""
        swept = {
            path.name: path
            for path in _tracked_startup_requests(STARTUP_LMOS_INFIX)
        }
        self.assertEqual(len(swept), 11)
        for name, path in sorted(swept.items()):
            committed_name = name.replace(_startup_prefix(STARTUP_LMOS_INFIX), _startup_prefix(""))
            committed = json.loads((STARTUP_KLT / committed_name).read_text())
            variant = json.loads(
                (STARTUP_KLT / _grid_twin(committed_name, STARTUP_BIGMIRROR_INFIX)).read_text()
            )
            netlist = _grid_deck(committed["netlist"], STARTUP_LMOS_INFIX)
            with self.subTest(request=name):
                self.assertNotIn("nokick", name)
                self.assertEqual(
                    json.loads(path.read_text()),
                    {
                        **variant,
                        "netlist": netlist,
                        "corners": {**variant["corners"], "params": {"lmos": self.LMOS}},
                    },
                )
                # ... and each deck is the committed stimulus's body with
                # the ideal-resistor DUT swapped for the sweep's.
                self._over(committed["netlist"], netlist, self.SWEEP_DUT, "uvlo_bandgap_ref.spice")
        slow = json.loads(
            (STARTUP_KLT / "request-bandgap-pdk-r-trip-slow.json").read_text()
        )
        headroom = json.loads((STARTUP_KLT / self.HEADROOM).read_text())
        self.assertEqual(
            headroom,
            {
                **slow,
                "netlist": self.SWEEP_TRIP_DECK,
                "corners": {**slow["corners"], "params": {"lmos": self.LMOS}},
                "measurements": [
                    *slow["measurements"],
                    *[
                        {
                            "name": rail,
                            "unit": "V",
                            "spice": f".meas tran {rail} FIND v(VDD_DRV) WHEN v(nvref)=1.1 {edge}",
                        }
                        for rail, edge in zip(self.RAILS, ("RISE=1", "FALL=1"))
                    ],
                ],
            },
        )


class UvloRecordProseRendersTheRatifiedTargets(SyntheticUvloRecord):
    """The DR-0001 figures in a UVLO record come from the script's own block.

    ``run_uvlo_trip.py``'s ``# decision record 0001 Decision 4/5 targets.``
    block is the named home for DR-0001's ratified numbers, but the
    paragraph that opens each record's results section is the copy that
    becomes append-only evidence: a hand-typed copy of ``3.6V`` / ``3.9V`` /
    ``300mV`` / ``500ns`` in it would let an amendment to DR-0001 move the
    grading without moving the prose that *states* what was graded.

    The paragraph is rendered from those constants (``_dr0001_targets_prose()``,
    the function ``build_record`` calls), and the byte comparison is the
    check that the rendering equals, byte for byte, what the committed
    record already says. That equality is the whole test the
    issue asks for: wiring the constants up must not reword cited evidence by
    so much as a character.

    The class's other check edits each target on the runner and renders
    again -- read off the record ``SyntheticUvloRecord`` renders, through
    ``_targets_paragraph``, which requires it exactly once -- rather than
    reading the paragraph's source for a re-typed figure, which an ordinary
    type annotation would fail while the rendered paragraph is unchanged;
    and rather than off the private renderer, which a ``build_record`` that
    stops inserting the paragraph into its results section would satisfy.

    Pinned against the **newest** committed record rather than all of them: if
    DR-0001 is ever amended, the constants change, a fresh run supersedes, and
    the newest record is again what the script renders -- while the superseded
    records correctly keep stating the figures they were measured against.
    """

    @staticmethod
    def _newest_record() -> pathlib.Path:
        """The newest record git tracks under ``records/``, as a working-tree path.

        Taken off the index (``_tracked_files``) rather than globbed off the
        working directory, so a draft record a fresh local sweep drops
        untracked beside the committed one is not a fixture; one staged is,
        and is what this returns. Record filenames are
        ``<UTC stamp>-<sha>.md``, so lexicographic order is chronological
        order (sim/README.md's record-ID convention).
        """
        records = _tracked_files(UVLO_RECORDS, ".md")
        if not records:
            raise AssertionError(f"no committed record under {UVLO_RECORDS}")
        return records[-1]

    def test_prose_matches_the_newest_committed_record_byte_for_byte(self) -> None:
        record = self._newest_record()
        committed = self._targets_paragraph(record.read_text())
        body, _ = self._render()
        self.assertEqual(
            self._targets_paragraph(body),
            committed,
            "run_uvlo_trip.py no longer renders the DR-0001 Decision 4/5 paragraph "
            f"into its record as {record.name} states it. Either the rendering "
            "regressed (fix the f-string -- the committed record is cited, "
            "append-only evidence and does not move), or DR-0001 itself was "
            "amended, in which case the new figures belong in the constants, the "
            "claim must be re-run, and the superseding record is what this pins "
            "against.",
        )

    def test_editing_a_target_moves_only_its_own_phrases(self) -> None:
        """Each ratified figure in the paragraph is read off its constant.

        Guards the direction the byte comparison cannot: an edit that re-typed
        ``3.9V`` back into the paragraph would still equal the committed record
        today, and would still be a second source of truth. So each target is
        changed on the runner and the paragraph rendered again: the change
        must move every phrase stating that figure -- the response limit is
        stated twice -- and nothing else. Checked by output: the paragraph's
        source is never read, so the renderer may carry an annotation or any
        other spelling that renders the same text.

        Each phrase is derived from the runner's value, so the test follows a
        later ratified amendment without an edit. The typical falling trip is
        ``UvloTypicalFallingTripHasOneDefinition``'s: the runner binds it from
        ``harness/uvlo_limits.py`` at import.
        """
        s = self.script
        body, _ = self._render()
        committed = self._targets_paragraph(body)
        falling_lo, falling_hi = s.FALLING_RANGE
        rising_lo, rising_hi = s.RISING_RANGE

        def volts(value: float) -> str:
            return f"{value:g}V"

        def millivolts(value: float) -> str:
            return f"{value * 1e3:g}mV"

        def nanoseconds(value: float) -> str:
            return f"{value * 1e9:g}ns"

        def corner_range(bounds: tuple[float, float]) -> str:
            low, high = bounds
            return f"{low:g}-{high:g}V"

        range_label = "worst-case corner range "
        edits = (
            ("RISING_TYP", s.RISING_TYP + 0.1, volts, "rising typ "),
            ("HYST_TYP", s.HYST_TYP + 0.1, millivolts, "hysteresis typ "),
            ("FALLING_RANGE", (falling_lo + 0.1, falling_hi), corner_range, range_label),
            ("FALLING_RANGE", (falling_lo, falling_hi + 0.1), corner_range, range_label),
            ("RISING_RANGE", (rising_lo + 0.1, rising_hi), corner_range, range_label),
            ("RISING_RANGE", (rising_lo, rising_hi + 0.1), corner_range, range_label),
            (
                "RESPONSE_MAX_S",
                s.RESPONSE_MAX_S + 100e-9,
                nanoseconds,
                "response time < ",
                "response time is under ",
            ),
        )
        for name, patched, figure, *labels in edits:
            original = getattr(s, name)
            old, new = figure(original), figure(patched)
            with self.subTest(target=name, original=original, patched=patched):
                expected = committed
                for label in labels:
                    self.assertEqual(committed.count(label + old), 1, label + old)
                    expected = expected.replace(label + old, label + new)
                with mock.patch.object(s, name, patched):
                    moved_body, _ = self._render()
                    self.assertEqual(
                        self._targets_paragraph(moved_body),
                        expected,
                        f"editing {name} from {original!r} to {patched!r} did not move "
                        f"{[label + old for label in labels]} to {new} and nothing else: "
                        "a figure left behind is re-typed in the paragraph instead of "
                        "read off the constant",
                    )


class UvloRecordStatesThisRunsVerdict(SyntheticUvloRecord):
    """The UVLO trip record's closing verdict is computed from this run's rows.

    A ``build_record`` that ended every record with the original campaign's
    interpretation -- a "Finding" paragraph naming a slow/cold false-trip
    risk, and an ``Overall`` line deferring to decision record 0018 for "the
    honest disposition of the failing corners" -- whether the run had
    measured 4/15 or 15/15 passing corners would let a record whose fifteen
    corners all passed still announce a finding its own table did not
    contain.

    That interpretation is decision record 0018's, about record
    ``20260826-013053-6299c36``; the generator only cites it as history and
    states the status and count it computed. The two renders are every corner
    at 3.6 V falling / 3.9 V rising / 0.3 V hysteresis / 150 ns, then the same
    with only the slow/cold (``ss_-40c``) rising voltage raised to the
    original campaign's 5.115 V -- both off ``SyntheticUvloRecord``, whose
    ``rising_v_by_corner`` is that slow/cold override.
    """

    ANALYSIS = "spec/decision-records/0018-uvlo-comparator-pvt-measurement.md"
    ANALYSIS_LINK = "../../../" + ANALYSIS
    ORIGINAL_RECORD = (
        "sim/uvlo-trip-verification/records/20260826-013053-6299c36.md"
    )
    SLOW_COLD = ("ss", -40.0)
    ORIGINAL_FINDING = (
        ANALYSIS,
        ORIGINAL_RECORD,
        "slow/cold",
        "5.115",
        "false-trip",
        "low-line",
    )

    @staticmethod
    def _corner_row(body: str, corner_id: str) -> list[str]:
        (row,) = [
            line for line in body.splitlines() if line.startswith(f"| `{corner_id}` |")
        ]
        return [cell.strip() for cell in row.strip("|").split("|")]

    def test_uniform_passing_corners_render_15_of_15(self) -> None:
        body, verdicts = self._render()
        self.assertEqual(len(verdicts), 15)
        self.assertEqual({v["overall"] for v in verdicts.values()}, {"PASS"})
        self.assertIn("**15/15 corners PASS**", body)
        self.assertIn(
            "- **Overall: PASS** (15/15 corners pass all three checks)", body
        )

    def test_slow_cold_rising_threshold_fails_that_rows_rising_verdict(self) -> None:
        body, verdicts = self._render({self.SLOW_COLD: 5.115})
        self.assertEqual(
            verdicts[self.SLOW_COLD],
            {"falling": "PASS", "rising": "FAIL", "response": "PASS", "overall": "FAIL"},
        )
        self.assertEqual(sum(v["overall"] == "PASS" for v in verdicts.values()), 14)
        row = self._corner_row(body, "ss_-40c_nosupply")
        self.assertEqual(row[2], "5.1150")
        self.assertEqual(row[5:], ["PASS", "FAIL", "PASS", "FAIL"])
        self.assertIn("**14/15 corners PASS**", body)
        self.assertIn(
            "- **Overall: FAIL** (14/15 corners pass all three checks)", body
        )

    def test_the_original_finding_is_only_cited_as_history(self) -> None:
        for case, rising_v_by_corner in (
            ("all corners pass", None),
            ("slow/cold rising at 5.115 V", {self.SLOW_COLD: 5.115}),
        ):
            with self.subTest(case=case):
                body, _ = self._render(rising_v_by_corner)
                self.assertNotIn("Finding (recorded honestly", body)
                # A real Markdown link whose destination resolves from the
                # records/ directory the report is written into.
                self.assertIn(f"]({self.ANALYSIS_LINK})", body)
                records_dir = pathlib.PurePosixPath(
                    "sim/uvlo-trip-verification/records"
                )
                self.assertEqual(
                    pathlib.PurePosixPath(
                        os.path.normpath(records_dir / self.ANALYSIS_LINK)
                    ),
                    pathlib.PurePosixPath(self.ANALYSIS),
                )
                self.assertIn(self.ORIGINAL_RECORD, body)
                prose = (line for line in body.splitlines() if not line.startswith("|"))
                cited = [
                    line
                    for line in prose
                    if any(token in line for token in self.ORIGINAL_FINDING)
                ]
                for line in cited:
                    self.assertIn("historical", line.lower(), line)


class UvloDecksAndRecordReuseTheHarnessReltol(SyntheticUvloRecord):
    """The UVLO trip decks and their record run and disclose one ``reltol``.

    ``run_uvlo_trip.py`` stages two transient decks per corner (hysteresis,
    response) through ``_run_corner``, and ``build_record`` discloses the
    tolerance. Both read ``runner.DEFAULT_TRAN_RELTOL`` and
    ``runner.RELTOL_SOURCE_DEFAULT`` at call time: the script bypasses
    ``runner.compose_deck`` and has no ``tb.json`` deck for ``effective_reltol``
    to consult, so a re-typed ``.options reltol=1e-4`` would leave these
    measurements on the old setting after a change to
    ``runner.DEFAULT_TRAN_RELTOL``, and updating only the deck would leave the
    record describing a setting that did not run.

    The equality check is against the **newest committed record**, as
    ``UvloRecordProseRendersTheRatifiedTargets`` does: wiring the constants
    up must not reword cited, append-only evidence by so much as a character.
    The record is ``SyntheticUvloRecord``'s, rendered over the passing grid
    the verdict and target classes use.

    The decks' option cards are collected as whole lines and compared against
    the one literal the script writes -- no card parsing: a comment
    documenting the default, or a line merely mentioning ``reltol``, can never
    equal the card.
    """

    LINE_PREFIX = "  - Transient tolerance: reltol="
    MOVED_VALUE = "2e-4"
    MOVED_SOURCE = "moved default (test)"

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        # The load above put sim/ on sys.path; stdlib-only like the script.
        from harness import runner as harness_runner

        cls.runner = harness_runner

    @staticmethod
    def _card_count(deck: str, card: str) -> int:
        """How many physical lines of ``deck``, stripped, equal ``card``.

        Nothing is parsed: a card is the line as written, so prose that
        mentions the setting or a different option card is not counted.
        """
        return sum(1 for line in deck.splitlines() if line.strip() == card)

    def _staged_decks(self) -> dict[str, str]:
        """Both decks ``_run_corner`` stages, read before the simulator call."""
        decks: dict[str, str] = {}

        def fake_run_ngspice(work, deck_name, label):
            decks[pathlib.Path(deck_name).stem] = (work / deck_name).read_text(
                encoding="utf-8"
            )
            return ""

        pdk = SimpleNamespace(
            design_include="/pdk/design.ngspice",
            model_lib="/pdk/sm141064.ngspice",
        )
        with mock.patch.object(self.script, "_run_ngspice", fake_run_ngspice):
            dut = _committed_uvlo_dut()
            for tag, deck in (
                ("hysteresis", self.script._hysteresis_deck(dut)),
                ("response", self.script._response_deck(dut)),
            ):
                self.script._run_corner(deck, pdk, "typical", 27.0, tag)
        return decks

    def _tolerance_line(self, body: str) -> str:
        lines = [
            line for line in body.splitlines() if line.startswith(self.LINE_PREFIX)
        ]
        self.assertEqual(len(lines), 1, body)
        return lines[0]

    def _assert_convention(
        self, decks: dict[str, str], body: str, value: str, source: str
    ) -> None:
        """Each deck carries the tolerance card exactly once; the record agrees."""
        card = f".options reltol={value}"
        self.assertEqual(
            {tag: self._card_count(deck, card) for tag, deck in decks.items()},
            {"hysteresis": 1, "response": 1},
        )
        self.assertEqual(
            self._tolerance_line(body),
            f"{self.LINE_PREFIX}{value} ({source}, applied by hand -- see module "
            "docstring)",
        )

    def test_both_decks_and_the_record_carry_the_harness_default(self) -> None:
        body, _ = self._render()
        self._assert_convention(
            self._staged_decks(),
            body,
            self.runner.DEFAULT_TRAN_RELTOL,
            self.runner.RELTOL_SOURCE_DEFAULT,
        )

    def test_the_record_line_matches_the_newest_committed_record(self) -> None:
        record = UvloRecordProseRendersTheRatifiedTargets._newest_record()
        committed = [
            line
            for line in record.read_text().splitlines()
            if line.startswith(self.LINE_PREFIX)
        ]
        body, _ = self._render()
        self.assertEqual(
            committed,
            [self._tolerance_line(body)],
            f"run_uvlo_trip.py no longer renders the transient-tolerance line as "
            f"{record.name} states it. Either the rendering regressed (fix the "
            "f-string -- the committed record is cited, append-only evidence and "
            "does not move), or the harness default itself moved, in which case "
            "the claim must be re-run and the superseding record is what this "
            "pins against.",
        )

    def test_moving_the_canonical_default_moves_decks_and_record(self) -> None:
        with mock.patch.object(
            self.runner, "DEFAULT_TRAN_RELTOL", self.MOVED_VALUE
        ), mock.patch.object(self.runner, "RELTOL_SOURCE_DEFAULT", self.MOVED_SOURCE):
            body, _ = self._render()
            self._assert_convention(
                self._staged_decks(), body, self.MOVED_VALUE, self.MOVED_SOURCE
            )

    def test_the_card_is_counted_as_a_whole_stripped_line(self) -> None:
        """Only a line equal to the card counts.

        Prose mentioning ``reltol`` and unrelated option cards neither count
        nor hide a missing or duplicated tolerance card.
        """
        card = ".options reltol=1e-4"
        for case, lines, expected in (
            ("the card alone", [card], 1),
            ("indented card", [f"  {card}  "], 1),
            (
                "a comment documenting the default",
                [card, "* reltol=1e-4 is the default"],
                1,
            ),
            ("the card only in a comment", [f"* {card}"], 0),
            ("an unrelated option card", [card, ".options method=gear"], 1),
            ("a wrong literal", [".options reltol=1e-3"], 0),
            ("an exact duplicate", [card, card], 2),
            ("a second conflicting card", [card, ".options reltol=1e-3"], 1),
            ("a setting sharing its card", [".options abstol=1e-9 reltol=1e-4"], 0),
        ):
            with self.subTest(case=case):
                self.assertEqual(self._card_count("\n".join(lines), card), expected)


class UvloStimulusWaveformsHaveOneDefinition(SyntheticUvloRecord):
    """The standalone UVLO decks and their record state one set of waveforms.

    The triangle's peak and per-edge duration are ``RAMP_PEAK_V`` and
    ``RAMP_EDGE_S``, read by the ``_hysteresis_deck`` PWL card, the comment
    above it and every line of ``build_record`` that states them, and the
    record's response edge is derived from the same two timestamps as the
    deck comment -- a figure typed per copy would take a separate prose edit
    per copy to keep the record true, and a step endpoint moved from 501 ns
    to 502 ns would give a 2 ns edge in the deck and a record that still said
    1 ns.

    What stands today: the default decks are pinned as literals (no committed
    artifact holds a standalone deck), and the record's extraction-method and
    supply lines render byte for byte as the newest committed record states
    them. The behavioural half is what those bytes cannot show: each of the
    four stimulus settings is changed on the runner and both decks and the
    record are rendered again. Every phrase stating that setting's figure
    moves, and nothing else in the three renderings does. The response
    hold's end is not a setting of the runner's: it is
    ``harness/uvlo_transient.py``'s ``RESPONSE_STOP_S``, the number that
    module also formats into ``tran`` arguments, and ``_phrases`` reads it
    from there; the edit of that stop is
    ``UvloTransientArgumentsHaveOneDefinition``'s, and the four settings here
    stay the runner's own. The hysteresis deck's ``tran`` line is the shared
    formatter's -- ``uvlo_transient.trip_tran_args`` given the triangle's
    end -- so its stop is the shared stop (``TRIP_STOP_S``) or the ramp's
    end, whichever is later, and ``_phrases`` reads the shared step and stop
    for that line; a ramp ending before, at and after the stop is read off
    the deck at the committed step and stop and at an edited pair.
    """

    EXTRACTION_PREFIX = "- **Extraction method**: "
    SUPPLY_PREFIX = "  - Supply: "
    COMMITTED_STIMULI = {
        "hysteresis": (
            "* Triangle-wave VDD_DRV ramp: 0V -> 6V over 20us, then back to 0V\n"
            "* over another 20us -- quasi-static relative to the comparator's own\n"
            "* bandwidth (see module docstring for why a transient ramp, not a\n"
            "* .dc sweep).\n"
            "vsup VDD_DRV 0 pwl(0 0 20u 6 40u 0)\n"
        ),
        "response": (
            "* Fast VDD_DRV step: 6.0V (released at every measured\n"
            "* corner) held until 500ns, then a 1ns edge down to\n"
            "* 1.8V (locked out at every measured corner) -- decision\n"
            "* record 0001 Decision 5's <500ns response-time target.\n"
            "vsup VDD_DRV 0 pwl(0 6 5e-07 6 5.01e-07 1.8 2e-06 1.8)\n"
        ),
    }
    SETTINGS = ("RAMP_PEAK_V", "RAMP_EDGE_S", "STEP_EDGE_START_S", "STEP_EDGE_END_S")

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.transient = _load_harness_uvlo_transient()

    @staticmethod
    def _line(text: str, prefix: str) -> str:
        """The one line of ``text`` that starts with ``prefix``."""
        (line,) = [line for line in text.splitlines() if line.startswith(prefix)]
        return line

    def test_default_decks_keep_their_stimulus_bytes(self) -> None:
        """The comment and ``vsup`` card each deck stages at the default settings."""
        sites = self._sites()
        for tag, stimulus in self.COMMITTED_STIMULI.items():
            with self.subTest(deck=tag):
                deck = sites[f"{tag} deck"]
                self.assertEqual(
                    deck[: len(stimulus)],
                    stimulus,
                    f"the default {tag} deck no longer opens with the stimulus it has "
                    "always staged; rendering the waveform from settings must leave "
                    "the deck as it was at those settings",
                )

    def test_the_record_lines_match_the_newest_committed_record(self) -> None:
        record = UvloRecordProseRendersTheRatifiedTargets._newest_record()
        committed = record.read_text()
        body, _ = self._render()
        for prefix in (self.EXTRACTION_PREFIX, self.SUPPLY_PREFIX):
            with self.subTest(line=prefix.strip()):
                self.assertEqual(
                    self._line(body, prefix),
                    self._line(committed, prefix),
                    f"run_uvlo_trip.py no longer renders this line as {record.name} "
                    "states it. Either the rendering regressed (fix the f-string -- "
                    "the committed record is cited, append-only evidence and does not "
                    "move), or the stimulus itself moved, in which case the claim must "
                    "be re-run and the superseding record is what this pins against.",
                )

    def _phrases(self, **settings) -> dict[str, tuple[str, ...]]:
        """Every phrase in the three renderings that states a waveform figure,
        rendered at ``settings`` -- the runner's four stimulus constants, with
        the shared trip step and stop and the response stop as committed."""
        peak, edge_s, start_s, end_s = (settings[name] for name in self.SETTINGS)
        edge_us = edge_s * 1e6
        edge_ns = (end_s - start_s) * 1e9
        high = self.script.STEP_HIGH_V
        low = self.script.STEP_LOW_V
        stop = self.transient.RESPONSE_STOP_S
        step_ns = self.transient.TRIP_STEP_S * 1e9
        window_us = self.transient.TRIP_STOP_S * 1e6
        return {
            "hysteresis deck": (
                f"* Triangle-wave VDD_DRV ramp: 0V -> {peak:g}V over {edge_us:g}us, "
                f"then back to 0V\n* over another {edge_us:g}us -- quasi-static",
                f"vsup VDD_DRV 0 pwl(0 0 {edge_us:g}u {peak:g} {2 * edge_us:g}u 0)\n",
                f"tran {step_ns:g}n {max(window_us, 2 * edge_us):g}u\n",
            ),
            "response deck": (
                f"* corner) held until {start_s * 1e9:g}ns, then a {edge_ns:g}ns edge "
                "down to\n",
                f"vsup VDD_DRV 0 pwl(0 {high:g} {start_s:g} {high:g} {end_s:g} "
                f"{low:g} {stop:g} {low:g})\n",
            ),
            "record": (
                f"ramp of VDD_DRV (0V -> {peak:g}V over {edge_us:g}us, then back to "
                f"0V over another {edge_us:g}us;",
                f"** (0V -> {peak:g}V internal transient ramp per corner point)",
                f"V -> {low:g}V at {start_s * 1e9:g}ns)",
                f"a fast ({edge_ns:g}ns) VDD_DRV step",
            ),
        }

    def test_editing_a_stimulus_setting_moves_every_line_that_states_it(self) -> None:
        s = self.script
        defaults = {name: getattr(s, name) for name in self.SETTINGS}
        moved = {
            "RAMP_PEAK_V": defaults["RAMP_PEAK_V"] + 1.0,
            "RAMP_EDGE_S": defaults["RAMP_EDGE_S"] * 1.5,
            "STEP_EDGE_START_S": defaults["STEP_EDGE_START_S"] - 1e-9,
            "STEP_EDGE_END_S": defaults["STEP_EDGE_END_S"] + 1e-9,
        }
        committed = self._sites()
        committed_phrases = self._phrases(**defaults)
        for name, value in moved.items():
            with self.subTest(setting=name, patched=value):
                moved_phrases = self._phrases(**{**defaults, name: value})
                self.assertNotEqual(moved_phrases, committed_phrases)
                with mock.patch.object(s, name, value):
                    rendered = self._sites()
                for site, committed_site in committed.items():
                    expected = committed_site
                    for old, new in zip(committed_phrases[site], moved_phrases[site]):
                        self.assertEqual(
                            committed_site.count(old), 1, f"{site}: {old!r}"
                        )
                        expected = expected.replace(old, new)
                    self.assertEqual(
                        rendered[site],
                        expected,
                        f"editing {name} did not move every phrase stating it in the "
                        f"{site}, and nothing else",
                    )

    def test_ramp_extends_only_the_shared_stop_it_outlasts(self) -> None:
        """The runner hands the shared formatter its triangle's end, and the
        formatter keeps the shared stop for a ramp ending before it or at it
        and moves the stop alone for one that outlasts it -- at the committed
        10 ns / 40 us, and with the shared step and stop edited to 12 ns /
        50 us."""
        for step_s, stop_s, cases in (
            (10e-9, 40e-6, ((10e-6, "10n 40u"), (20e-6, "10n 40u"), (30e-6, "10n 60u"))),
            (
                12e-9,
                50e-6,
                ((15e-6, "12n 50u"), (20e-6, "12n 50u"), (25e-6, "12n 50u"), (30e-6, "12n 60u")),
            ),
        ):
            with mock.patch.multiple(self.transient, TRIP_STEP_S=step_s, TRIP_STOP_S=stop_s):
                for edge_s, expected in cases:
                    with self.subTest(step_s=step_s, stop_s=stop_s, edge_s=edge_s):
                        with mock.patch.object(self.script, "RAMP_EDGE_S", edge_s):
                            deck = self.script._hysteresis_deck(_committed_uvlo_dut())
                            self.assertEqual(self._line(deck, "tran "), f"tran {expected}")


class UvloOutLoadHasOneDefinition(SyntheticUvloRecord):
    """The standalone UVLO decks and their record state one OUT load.

    ``OUT_PULLUP`` / ``OUT_LOAD_CAP``, spelled as their ``rpu`` and ``cload``
    cards state them, are read by the deck and by ``build_record``'s
    extraction-method line alike: a value typed into each would let editing
    the deck move the load the run used and leave the append-only record
    describing the old one.

    What stands: the boundary-condition block each deck stages -- its comment
    and the two cards in order -- is pinned as a literal, once and directly
    before the DUT, in both decks (no committed artifact holds a standalone
    deck), and the record's extraction-method line renders byte for byte as
    the newest committed record states it -- the comparison
    ``UvloStimulusWaveformsHaveOneDefinition`` already makes for that line.
    The behavioural half is what those bytes cannot show: each value is
    changed on the runner and both decks and the record are rendered again.
    The card stating it moves in each deck and the phrase stating it in the
    record -- the other value's card and phrase stay -- and nothing else in
    the three renderings does.

    Each default deck's layout -- the load block, the DUT once and the
    ``.control`` block, contiguous in that order -- is read off one rendering
    of that deck, against the whole load-block literal.
    """

    LOAD_BLOCK = (
        "* Minimal OUT boundary condition (see testbench/uvlo_trip_tb.spice's\n"
        "* header for why): a weak attempt to hold OUT high, plus a small\n"
        "* gate-load-scale capacitance.\n"
        "rpu VDD_DRV OUT 100k\n"
        "cload OUT GND_DRV 6f\n"
    )
    # Per setting: the phrase stating it in each deck and in the record, as
    # the template its value fills.
    PHRASES = {
        "OUT_PULLUP": {"deck": "rpu VDD_DRV OUT {}\n", "record": "with a weak ({}) pull-up"},
        "OUT_LOAD_CAP": {"deck": "cload OUT GND_DRV {}\n", "record": "a small ({}F) load "},
    }
    MOVED = {"OUT_PULLUP": "120k", "OUT_LOAD_CAP": "8f"}

    def test_default_decks_stage_the_load_block_then_the_dut_then_the_control_block(self) -> None:
        """The comment and the two cards, in order, once each and directly
        before the DUT; the DUT once, directly before the ``.control`` block."""
        dut = _committed_uvlo_dut()
        for tag, deck in (
            ("hysteresis", self.script._hysteresis_deck(dut)),
            ("response", self.script._response_deck(dut)),
        ):
            with self.subTest(deck=tag):
                self.assertEqual(deck.count(self.LOAD_BLOCK), 1, deck)
                self.assertEqual(deck.count(dut), 1, deck)
                self.assertEqual(
                    deck.count(self.LOAD_BLOCK + dut + "\n.control\n"),
                    1,
                    "the OUT boundary condition, the DUT and the .control block "
                    "no longer sit contiguous, in that order",
                )

    def _phrases(self, setting: str, value: str) -> dict[str, str]:
        """The phrase in each rendering that states ``setting`` at ``value``."""
        templates = self.PHRASES[setting]
        return {
            "hysteresis deck": templates["deck"].format(value),
            "response deck": templates["deck"].format(value),
            "record": templates["record"].format(value),
        }

    def test_editing_a_load_value_moves_its_cards_and_its_record_phrase(self) -> None:
        s = self.script
        committed = self._sites()
        for setting, value in self.MOVED.items():
            with self.subTest(setting=setting, patched=value):
                old = self._phrases(setting, getattr(s, setting))
                new = self._phrases(setting, value)
                self.assertNotEqual(old, new)
                with mock.patch.object(s, setting, value):
                    rendered = self._sites()
                for site, committed_site in committed.items():
                    self.assertEqual(committed_site.count(old[site]), 1, f"{site}: {old[site]!r}")
                    self.assertEqual(
                        rendered[site],
                        committed_site.replace(old[site], new[site]),
                        f"editing {setting} did not move exactly the phrase stating it in "
                        f"the {site}, and nothing else",
                    )


class UvloDecksAreRenderedFromOneDutRead(unittest.TestCase):
    """The standalone UVLO decks are rendered from a DUT text handed to them.

    ``_deck`` splices the ``dut`` text it is given, and ``main`` captures
    that text once, before the first corner, rather than each render reading
    ``design/netlist/uvlo.spice`` itself -- once per leg, 30 times a sweep --
    and the campaign copying the live file into the record's snapshot after
    the grid.

    What stands: ``_dut_text`` of the committed netlist's bytes is exactly
    what ``Path.read_text`` made of them, so the body each deck renders for
    the committed DUT is byte for byte the one the per-leg reads staged --
    for CRLF and CR line endings too -- and a deck's whole dependence on the
    DUT is that splice, so rendering from another DUT moves exactly it and
    nothing else. The DUT's place in the deck -- once, between the OUT
    boundary condition and the ``.control`` block -- is
    ``UvloOutLoadHasOneDefinition``'s layout check. The sweep-level
    consequence -- an edit after the first leg reaching neither a deck nor
    the snapshot -- is ``UvloRunnerFreezesOneDutTests`` in
    ``test_harness_campaign.py``.
    """

    @classmethod
    def setUpClass(cls) -> None:
        cls.script = _load_run_uvlo_trip()
        cls.dut = _committed_uvlo_dut()

    def test_dut_text_is_what_read_text_made_of_the_same_bytes(self) -> None:
        self.assertEqual(self.script._dut_text(self.script.DUT.read_bytes()), self.dut)
        for raw in (
            b"* crlf\n.subckt a\r\nr1 1 0 1k\r\n.ends a\r\n",
            b"* lone cr\n.subckt a\r\nr1 1 0 1k\rends a\n",
            b"* nothing to normalize\n.subckt a\n.ends a\n",
        ):
            with self.subTest(raw=raw), tempfile.TemporaryDirectory() as tmp:
                path = pathlib.Path(tmp) / "uvlo.spice"
                path.write_bytes(raw)
                self.assertNotIn("\r", self.script._dut_text(raw))
                self.assertEqual(
                    self.script._dut_text(raw), path.read_text(encoding="utf-8")
                )

    def test_the_dut_splice_is_a_deck_s_only_dependence_on_the_dut(self) -> None:
        """Rendering from another DUT moves exactly the splice: the committed
        file on disk is not consulted for either rendering."""
        other = ".subckt scratch_uvlo_for_test\n.ends scratch_uvlo_for_test\n"
        self.assertNotIn(other, self.dut)
        for tag, render in (
            ("hysteresis", self.script._hysteresis_deck),
            ("response", self.script._response_deck),
        ):
            with self.subTest(deck=tag):
                committed = render(self.dut)
                self.assertEqual(committed.count(self.dut), 1)
                self.assertEqual(render(other), committed.replace(self.dut, other))


class UvloPrintOrderIsSharedWithTheLogParser(unittest.TestCase):
    """The standalone UVLO decks' ``print`` blocks and their parser share one
    definition of each block's vectors.

    Each block's vectors are one tuple -- ``HYSTERESIS_RAMP_VECTORS``,
    ``HYSTERESIS_STATE_VECTORS``, ``RESPONSE_VECTORS`` -- and the deck renders
    its command from it while the parser derives the lookup header from the
    same tuple (ngspice's leading ``time`` column, then the vectors lowercased)
    and reads the columns it needs by name through ``script_helpers.column``:
    with ``print`` commands and ``_merged_series`` lookup keys typed by hand
    and the voltages taken out of each row by position (``r[1]``, ``r[3]``),
    reordering a block for diagnostics would take a matching lookup-key and
    index edit, and a missed one would reach the standalone campaign as a
    ``KeyError`` when it extracted the live corner output.

    What stands: the default decks still stage the print bytes they always
    did, and the committed evidence still parses -- across the fifteen
    committed corner logs the ``Index`` headers are exactly the three the
    tuples derive, and re-extracting each paginated log reproduces its row of
    the newest committed record's table. The behavioural half is what those
    bytes cannot show: with each tuple reversed, each deck's print commands
    move and nothing else in the deck does, and a log printed in the new order
    -- refused with a ``KeyError`` at the committed order -- measures exactly
    what the committed log does.
    """

    PRINTS = {
        "hysteresis": (
            "print v(VDD_DRV) v(ndiv) v(nref)\n"
            "print v(lockout) v(uvlo_ok) v(OUT)\n"
        ),
        "response": "print v(VDD_DRV) v(lockout) v(OUT)\n",
    }
    REVERSED_PRINTS = {
        "hysteresis": (
            "print v(nref) v(ndiv) v(VDD_DRV)\n"
            "print v(OUT) v(uvlo_ok) v(lockout)\n"
        ),
        "response": "print v(OUT) v(lockout) v(VDD_DRV)\n",
    }
    BLOCKS = ("HYSTERESIS_RAMP_VECTORS", "HYSTERESIS_STATE_VECTORS", "RESPONSE_VECTORS")

    @classmethod
    def setUpClass(cls) -> None:
        cls.script = _load_run_uvlo_trip()
        cls.dut = _committed_uvlo_dut()

    def _decks(self) -> dict[str, str]:
        return {
            "hysteresis": self.script._hysteresis_deck(self.dut),
            "response": self.script._response_deck(self.dut),
        }

    @staticmethod
    def _legs(text: str) -> tuple[str, str]:
        """A corner log split into the two legs ``_run_point`` concatenated."""
        hysteresis, _, response = text.partition("\n\n==== response-time (step) deck ====\n")
        return hysteresis.removeprefix("==== hysteresis (triangle-wave) deck ====\n"), response

    @staticmethod
    def _committed_table(record: pathlib.Path) -> dict[str, list[str]]:
        """The record's per-corner table rows: corner id -> its cells."""
        table = {}
        for line in record.read_text().splitlines():
            cells = [cell.strip() for cell in line.split("|")[1:-1]]
            if cells and cells[0].startswith("`") and cells[0].endswith("`"):
                table[cells[0].strip("`")] = cells[1:]
        return table

    def _reprinted(self, log: str, *blocks: tuple[str, ...]) -> str:
        """``log`` as ngspice prints it once each of its tables' ``print``
        commands lists its block's vectors in that order: ``time`` stays the
        leading column, the rest follow the block. A block must name the
        table's own vectors, or the log is not that block's output."""
        out: list[str] = []
        pending = iter(blocks)
        order: list[int] | None = None
        for line in log.splitlines():
            parts = line.split()
            if parts[:1] == ["Index"]:
                header = parts[1:]
                want = ("time", *(f"v({name.lower()})" for name in next(pending)))
                self.assertEqual(sorted(want), sorted(header))
                order = [header.index(name) for name in want]
                out.append("Index   " + "   ".join(want))
            elif order is not None and parts and parts[0].isdigit():
                values = parts[1:]
                out.append(parts[0] + "\t" + "\t".join(values[i] for i in order))
            else:
                out.append(line)
        return "\n".join(out) + "\n"

    def test_default_decks_keep_their_print_bytes(self) -> None:
        """Each deck still closes its control block with the commands it has
        always staged -- diagnostic vectors (``ndiv``, ``nref``, ``uvlo_ok``)
        and the committed spellings included."""
        for tag, deck in self._decks().items():
            with self.subTest(deck=tag):
                tail = self.PRINTS[tag] + "quit\n.endc\n"
                self.assertTrue(deck.endswith(tail), deck[-len(tail) :])

    def test_the_committed_corner_logs_parse_to_the_committed_record(self) -> None:
        """The tuples derive the committed logs' headers, and each committed
        log -- its tables paginated into repeated-header chunks -- still
        extracts the row its record states."""
        record = UvloRecordProseRendersTheRatifiedTargets._newest_record()
        table = self._committed_table(record)
        logs = _tracked_files(UVLO_RECORDS.parent / "corners" / record.stem, ".log")
        self.assertEqual([log.stem for log in logs], sorted(table))
        headers = set()
        for log in logs:
            with self.subTest(corner=log.stem):
                text = log.read_text()
                headers.update(
                    tuple(line.split()[1:])
                    for line in text.splitlines()
                    if line.startswith("Index")
                )
                hysteresis, response = self._legs(text)
                trips = self.script.extract_hysteresis(hysteresis)
                delay = self.script.extract_response(response, trips["falling_v"])["response_s"]
                self.assertEqual(
                    [
                        self.script.fixed(trips["falling_v"]),
                        self.script.fixed(trips["rising_v"]),
                        self.script.fixed(trips["hysteresis_v"]),
                        self.script.fixed(None if delay is None else delay * 1e9, 1),
                    ],
                    table[log.stem][:4],
                )
        self.assertEqual(
            headers,
            {self.script._table_header(getattr(self.script, name)) for name in self.BLOCKS},
        )

    def test_hysteresis_extraction_still_requires_matching_time_axes(self) -> None:
        """The check between the two hysteresis blocks reads each block's own
        ``time`` column: a state table one sample short is still refused."""
        lines = UvloMeasurementLevelsHaveOneDefinition._hysteresis_log().splitlines()
        del lines[-1]
        with self.assertRaisesRegex(RuntimeError, "mismatched time axes"):
            self.script.extract_hysteresis("\n".join(lines) + "\n")

    def test_reversing_a_block_moves_its_print_commands_and_its_parser_together(self) -> None:
        """One edit per block: the deck's print commands and the parser's
        lookup follow the tuple, nothing else in the deck moves, and a log
        printed in the new order measures what the committed order does."""
        levels = UvloMeasurementLevelsHaveOneDefinition
        out_low = _load_harness_uvlo_levels().OUT_LOW_V
        log, resp_log = levels._hysteresis_log(), levels._response_log()
        committed = self.script.extract_hysteresis(log)
        committed_resp = self.script.extract_response(resp_log, committed["falling_v"])
        reversed_blocks = {
            name: tuple(reversed(getattr(self.script, name))) for name in self.BLOCKS
        }
        moved_log = self._reprinted(
            log,
            reversed_blocks["HYSTERESIS_RAMP_VECTORS"],
            reversed_blocks["HYSTERESIS_STATE_VECTORS"],
        )
        moved_resp_log = self._reprinted(resp_log, reversed_blocks["RESPONSE_VECTORS"])
        # The reordered output is a different table at the committed order.
        with self.assertRaises(KeyError):
            self.script.extract_hysteresis(moved_log)
        with self.assertRaises(KeyError):
            self.script.extract_response(moved_resp_log, committed["falling_v"])

        committed_decks = self._decks()
        with mock.patch.multiple(self.script, **reversed_blocks):
            for tag, deck in self._decks().items():
                with self.subTest(deck=tag):
                    self.assertEqual(committed_decks[tag].count(self.PRINTS[tag]), 1)
                    self.assertEqual(
                        deck,
                        committed_decks[tag].replace(
                            self.PRINTS[tag], self.REVERSED_PRINTS[tag]
                        ),
                    )
            moved = self.script.extract_hysteresis(moved_log)
            moved_resp = self.script.extract_response(moved_resp_log, moved["falling_v"])

        self.assertEqual(moved, committed)
        self.assertEqual(moved_resp, committed_resp)
        self.assertAlmostEqual(
            moved_resp["response_s"] * 1e9,
            levels._expected_response_ns(moved["falling_v"], out_low),
            places=6,
        )


class GuaranteedOffProbeApproachesOneHoldFromBothSides(unittest.TestCase):
    """The guaranteed-off probe is one bench whose cases, grades and windows agree.

    ``gate-driver-core-uvlo-guaranteed-off/klt/gen_requests.py`` emits two
    requests over one deck, ``body-guaranteed-off.spice``: the current full
    schematic at fast/fast, 125 C with 3.30 V logic, IN held high and the 1 nF
    reference load, the drive rail's supply history as a ``corners.params``
    case axis -- ``v_start``, the settled level a case opens at, and
    ``v_hold``, the level it is then ramped to and held. The below-window
    request holds decision record 0001 Decision 4's guaranteed-off claim
    (lockout asserted, OUT low) on every case parked under the 3.3 V window
    floor; the released control holds the opposite state at 5.0 V. ``klt``
    limits are min/max and apply to every corner of a request, which is why
    the two grades are two requests and not one.

    The byte comparison holds both requests to their committed bytes; this
    reads what the two documents and the deck say, so a deliberate re-pin
    cannot move a case, a grade or a window on its own.
    """

    # What stands today, in ``corners.params`` row order: (v_start, v_hold).
    BELOW_WINDOW_CASES = [(2.0, 2.0), (2.0, 3.2), (5.0, 3.2)]
    RELEASED_CONTROL_CASES = [(5.0, 5.0)]
    # The settled-window rows a request's grade is written on.
    STATE_ROWS = (
        "lockout_hold_min",
        "lockout_hold_max",
        "out_hold_min",
        "out_hold_max",
    )
    # The ramp crossings of the lockout level, reported alone.
    CROSSINGS = (("release_v", "FALL=1"), ("assert_v", "RISE=1"))

    @classmethod
    def setUpClass(cls) -> None:
        cls.levels = _load_harness_uvlo_levels()
        cls.limits = _load_harness_uvlo_limits()
        cls.transient = _load_harness_uvlo_transient()
        cls.gen = _load_guaranteed_off_generator()
        cls.committed = {
            name: json.loads((GUARANTEED_OFF_KLT / name).read_text())
            for name in (
                GUARANTEED_OFF_BELOW_WINDOW,
                GUARANTEED_OFF_RELEASED_CONTROL,
            )
        }
        cls.deck = (GUARANTEED_OFF_KLT / "body-guaranteed-off.spice").read_text()

    def _cases(self, name: str) -> list[tuple[float, float]]:
        params = self.committed[name]["corners"]["params"]
        return list(zip(params["v_start"], params["v_hold"]))

    def test_the_probe_hold_is_under_the_floor_and_reached_from_both_sides(
        self,
    ) -> None:
        """The below-window request parks under the 3.3 V floor only, and
        reaches its probe level from the known locked state and from the
        known released state; the released control is the 5.0 V state alone.
        Both name one process and one temperature -- the corner with the
        lowest measured standalone thresholds -- and carry no ``supply_v``:
        the drive rail is the quantity under test."""
        for name, cases in (
            (GUARANTEED_OFF_BELOW_WINDOW, self.BELOW_WINDOW_CASES),
            (GUARANTEED_OFF_RELEASED_CONTROL, self.RELEASED_CONTROL_CASES),
        ):
            corners = self.committed[name]["corners"]
            self.assertEqual(self._cases(name), cases, name)
            self.assertEqual([entry["name"] for entry in corners["process"]], ["ff"], name)
            self.assertEqual(corners["temperature_c"], [125.0], name)
            self.assertNotIn("supply_v", corners, name)
        floor = self.limits.FALLING_RANGE[0]
        below = self._cases(GUARANTEED_OFF_BELOW_WINDOW)
        for _, hold in below:
            self.assertLess(hold, floor, hold)
        probe = max(hold for _, hold in below)
        starts = sorted({start for start, hold in below if hold == probe})
        self.assertEqual(len(starts), 2, "the probe level is approached from one side only")
        self.assertLess(starts[0], probe)
        self.assertGreater(starts[1], probe)
        flat = [
            case
            for name in self.committed
            for case in self._cases(name)
            if case[0] == case[1]
        ]
        for start in starts:
            self.assertIn((start, start), flat)

    def test_the_two_requests_are_one_bench_with_opposite_grades(self) -> None:
        """Both requests run the same deck, corner, analysis and rows; only
        the four settled-window state rows differ, each carrying the grade of
        its side of the guaranteed-off claim at the ratified levels, on the
        ``uvlo`` row."""
        below = self.committed[GUARANTEED_OFF_BELOW_WINDOW]
        released = self.committed[GUARANTEED_OFF_RELEASED_CONTROL]
        for field in ("netlist", "engine", "models", "batch", "analysis", "options"):
            self.assertEqual(below[field], released[field], field)
        self.assertEqual(below["netlist"], "body-guaranteed-off.spice")
        for axis in ("process", "temperature_c"):
            self.assertEqual(below["corners"][axis], released["corners"][axis], axis)
        rows = {}
        for name, request in self.committed.items():
            names = [row["name"] for row in request["measurements"]]
            self.assertEqual(len(names), len(set(names)), name)
            rows[name] = {row["name"]: row for row in request["measurements"]}
        self.assertEqual(
            list(rows[GUARANTEED_OFF_BELOW_WINDOW]),
            list(rows[GUARANTEED_OFF_RELEASED_CONTROL]),
        )

        grades = {
            GUARANTEED_OFF_BELOW_WINDOW: {
                "lockout_hold_min": {"min": self.levels.LOCKOUT_LEVEL_V},
                "out_hold_max": {"max": self.levels.OUT_LOW_V},
            },
            GUARANTEED_OFF_RELEASED_CONTROL: {
                "lockout_hold_max": {"max": self.levels.LOCKOUT_LEVEL_V},
                "out_hold_min": {"min": 0.9 * 5.0},
            },
        }
        for name in self.committed:
            for row in self.STATE_ROWS:
                expected = grades[name].get(row)
                with self.subTest(request=name, row=row):
                    self.assertEqual(rows[name][row].get("limits"), expected)
                    self.assertEqual(
                        rows[name][row].get("spec_row"), "uvlo" if expected else None
                    )
        others = [
            name for name in rows[GUARANTEED_OFF_BELOW_WINDOW] if name not in self.STATE_ROWS
        ]
        self.assertEqual(
            {name: rows[GUARANTEED_OFF_BELOW_WINDOW][name] for name in others},
            {name: rows[GUARANTEED_OFF_RELEASED_CONTROL][name] for name in others},
        )

    def test_a_case_without_a_ramp_crossing_reports_it_as_data(self) -> None:
        """The two lockout-level crossings are reported, never graded, and a
        case whose ramp never crosses the level is ``not_reached`` data: a
        control parked on one level, or a hold that keeps the clamp's state,
        must not turn its corner into an error."""
        level = f"v(x3.lockout)={self.levels.LOCKOUT_LEVEL_V:g}"
        for name, request in self.committed.items():
            rows = {row["name"]: row for row in request["measurements"]}
            for crossing, edge in self.CROSSINGS:
                row = rows[crossing]
                with self.subTest(request=name, row=crossing):
                    self.assertEqual(
                        row["spice"],
                        f".meas tran {crossing} FIND v(VDD_DRV) WHEN {level} {edge}",
                    )
                    self.assertNotIn("limits", row)
                    self.assertEqual(row["on_unreached"], "null")
            self.assertEqual(
                [name for name, row in rows.items() if "on_unreached" in row],
                [crossing for crossing, _ in self.CROSSINGS],
                name,
            )

    def test_every_window_lies_inside_a_plateau_of_the_decks_own_stimulus(self) -> None:
        """The deck states its supply history once, in ``vsup_drv``'s PWL and
        ``t_ramp``; the requests read their windows off times that lie inside
        it: the start window and sample inside the first plateau, the settled
        window and the hold samples after the latest ramp end and before the
        stop. The transient runs at the shared step out to the deck's stop."""
        pwl, ramp = _PWL_RE.search(self.deck), _RAMP_RE.search(self.deck)
        self.assertIsNotNone(pwl, "the deck's vsup_drv PWL")
        self.assertIsNotNone(ramp, "the deck's t_ramp")
        plateau_end = _at_suffix(pwl.group(1))
        stop = _at_suffix(pwl.group(3))
        self.assertEqual(pwl.group(2), f"{{{pwl.group(1)}+t_ramp}}")
        spans = [
            abs(hold - start)
            for cases in (self.BELOW_WINDOW_CASES, self.RELEASED_CONTROL_CASES)
            for start, hold in cases
        ]
        latest_ramp_end = plateau_end + max(
            max(spans) / _at_suffix(ramp.group(1)), _at_suffix(ramp.group(2))
        )
        self.assertLess(latest_ramp_end, stop)
        args = self.committed[GUARANTEED_OFF_BELOW_WINDOW]["analysis"]["args"].split()
        self.assertEqual(
            (_at_suffix(args[0]), _at_suffix(args[1])), (self.transient.TRIP_STEP_S, stop)
        )
        for name, request in self.committed.items():
            for row in request["measurements"]:
                opening = row["name"].endswith("_start_pp")
                for window in _WINDOW.findall(row["spice"]):
                    start, end = (
                        _at_suffix(token)
                        for token in window.removeprefix("FROM=").split(" TO=")
                    )
                    with self.subTest(request=name, row=row["name"], window=window):
                        self.assertGreaterEqual(start, 0 if opening else latest_ramp_end)
                        self.assertLessEqual(end, plateau_end if opening else stop)
                for sample in _AT_RE.findall(row["spice"]):
                    at = _at_suffix(sample)
                    with self.subTest(request=name, row=row["name"], at=sample):
                        if row["name"].endswith("_start_v"):
                            self.assertLess(at, plateau_end)
                        else:
                            self.assertGreaterEqual(at, latest_ramp_end)
                            self.assertLessEqual(at, stop)

    def test_the_grades_follow_the_shared_levels_and_the_floor_gates_the_cases(
        self,
    ) -> None:
        """Loaded with the shared levels at 1.2 V / 0.4 V, the generator
        writes them into the graded state rows and the crossing thresholds
        and nothing else. With the window floor moved under the probe level
        it refuses the below-window request, naming the case parked above the
        floor; with the floor raised it still writes the committed bytes."""

        def by_name(request: dict) -> dict[str, dict]:
            return {row["name"]: row for row in request["measurements"]}

        built = (self.gen.below_window(), self.gen.released_control())
        for request, name in zip(built, self.committed):
            self.assertEqual(request, self.committed[name], name)

        moved_limits = {
            GUARANTEED_OFF_BELOW_WINDOW: {
                "lockout_hold_min": {"min": 1.2},
                "out_hold_max": {"max": 0.4},
            },
            GUARANTEED_OFF_RELEASED_CONTROL: {"lockout_hold_max": {"max": 1.2}},
        }
        committed_level = f"v(x3.lockout)={self.levels.LOCKOUT_LEVEL_V:g}"
        with mock.patch.multiple(self.levels, LOCKOUT_LEVEL_V=1.2, OUT_LOW_V=0.4):
            moved = _load_guaranteed_off_generator()
            rewritten = (moved.below_window(), moved.released_control())
        for name, before, after in zip(self.committed, built, rewritten):
            was_rows, now_rows = by_name(before), by_name(after)
            for row, was in was_rows.items():
                now = now_rows[row]
                with self.subTest(request=name, row=row):
                    if row in dict(self.CROSSINGS):
                        self.assertEqual(
                            now["spice"],
                            was["spice"].replace(committed_level, "v(x3.lockout)=1.2"),
                        )
                    elif row in moved_limits[name]:
                        self.assertEqual(now, {**was, "limits": moved_limits[name][row]})
                    else:
                        self.assertEqual(now, was)

        with mock.patch.object(self.limits, "FALLING_RANGE", (3.0, 3.9)):
            gated = _load_guaranteed_off_generator()
            with self.assertRaises(SystemExit) as refused:
                gated.below_window()
            self.assertIn("3.2", str(refused.exception))
            self.assertEqual(
                gated.released_control(),
                self.committed[GUARANTEED_OFF_RELEASED_CONTROL],
            )
        with mock.patch.object(self.limits, "FALLING_RANGE", (3.5, 3.9)):
            self.assertEqual(
                _load_guaranteed_off_generator().below_window(),
                self.committed[GUARANTEED_OFF_BELOW_WINDOW],
            )


class PostlayoutDriveRequestsMatchTheirManifests(unittest.TestCase):
    """The post-layout drive requests carry their tb.json checks.

    Every applicable min and max of each facet's ``testbench/tb.json`` must
    appear as a request limit at the tier-appropriate bound, the 45 nominal
    and 15 stretch PVT points must be covered exactly once with the 6 V
    stretch rows in their own request, and each request must name the body of
    the DUT variant it grades. The bound policy is un-sharded on purpose: the
    post-layout manifests carry no DR-0016 / DR-0020 exception, so the
    stretch sink bound is 1 A even at ss/sf 125 C -- pinned here the same way
    the PEX test above pins the schematic policy.

    The with-UVLO facet's three 200 ns probes are checked here too, off the
    committed requests alone: each of its four requests carries the plain
    drive request's rows, for the same tier and DUT variant, then the probes
    in request order, each graded by the with-UVLO manifest and carrying its
    limits.
    """

    def _request(self, facet, tier, suffix=""):
        return json.loads(
            (SIM / facet / "klt" / f"request-{tier}{suffix}.json").read_text()
        )

    def test_check_keys_and_effective_limits_match_tbjson(self) -> None:
        for facet, n_checks in POSTLAYOUT_DRIVE_FACETS:
            with self.subTest(facet=facet):
                tb = json.loads(
                    (SIM / facet / "testbench" / "tb.json").read_text()
                )
                self.assertEqual(
                    len(tb["checks"]),
                    n_checks,
                    f"{facet}: tb.json check count moved; re-derive the "
                    "request measurement set from the manifest",
                )
                for tier in ("nominal", "stretch"):
                    for suffix in ("", "-rc"):
                        req = self._request(facet, tier, suffix)
                        limits = {
                            m["name"]: m.get("limits")
                            for m in req["measurements"]
                        }
                        self.assertEqual(
                            set(limits),
                            set(tb["checks"]) | {"vin_max_v", "vin_min_v"},
                            f"{facet} request-{tier}{suffix}: measurement "
                            "set must be the manifest checks plus the two "
                            "ungraded vin columns",
                        )
                        for key, check in tb["checks"].items():
                            override = (
                                (check.get("stretch") or {})
                                if tier == "stretch"
                                else {}
                            )
                            expected = {
                                k: v
                                for k, v in {**check, **override}.items()
                                if k in ("min", "max") and v is not None
                            }
                            self.assertEqual(
                                limits[key],
                                expected or None,
                                f"{facet} request-{tier}{suffix} {key}: "
                                "effective bound must equal the tb.json "
                                f"{tier} tier",
                            )

    def test_corner_axes_partition_the_60_point_grid_exactly_once(self) -> None:
        for facet, _ in POSTLAYOUT_DRIVE_FACETS:
            with self.subTest(facet=facet):
                for suffix in ("", "-rc"):
                    nominal = self._request(facet, "nominal", suffix)
                    stretch = self._request(facet, "stretch", suffix)
                    for req, vlogic, vdrv in (
                        (nominal, [2.97, 3.3, 3.63], [4.5, 5.0, 5.5]),
                        (stretch, [3.3], [6.0]),
                    ):
                        self.assertEqual(
                            [p["name"] for p in req["corners"]["process"]],
                            ["tt", "ff", "ss", "fs", "sf"],
                        )
                        self.assertEqual(
                            req["corners"]["temperature_c"],
                            [-40.0, 27.0, 125.0],
                        )
                        # the harness's tied two-rail grid: same index count
                        # on both rails (swept together, never cross-producted)
                        self.assertEqual(
                            req["corners"]["supply_v"],
                            {"vsup_logic": vlogic, "vsup_drv": vdrv},
                        )
                        self.assertEqual(len(vlogic), len(vdrv))
                    n_points = (
                        len(nominal["corners"]["process"])
                        * len(nominal["corners"]["temperature_c"])
                        * len(nominal["corners"]["supply_v"]["vsup_logic"])
                    )
                    s_points = (
                        len(stretch["corners"]["process"])
                        * len(stretch["corners"]["temperature_c"])
                        * len(stretch["corners"]["supply_v"]["vsup_logic"])
                    )
                    self.assertEqual(n_points, 45)
                    self.assertEqual(s_points, 15)
                    # un-sharded policy: no DR-0016 exception -- 1 A sink
                    # minimum at every stretch corner, ss/sf 125 C included.
                    sink = {
                        m["name"]: m.get("limits")
                        for m in stretch["measurements"]
                    }["ipeak_sink_a"]
                    self.assertEqual(sink, {"min": 1.0})
                    source = {
                        m["name"]: m.get("limits")
                        for m in nominal["measurements"]
                    }["ipeak_source_a"]
                    self.assertEqual(source, {"min": 0.5})

    def test_each_request_names_its_duts_body(self) -> None:
        for facet, _ in POSTLAYOUT_DRIVE_FACETS:
            for tier in ("nominal", "stretch"):
                self.assertEqual(
                    self._request(facet, tier)["netlist"], "body.spice"
                )
                self.assertEqual(
                    self._request(facet, tier, "-rc")["netlist"],
                    "body-rc.spice",
                )

    def test_uvlo_facet_keeps_the_three_200ns_probes_flat_named(self) -> None:
        """Each with-UVLO request is the plain drive request's rows, in its
        order, then the three probes in request order.

        Each probe is the with-UVLO manifest's own 200 ns FIND command,
        graded by that manifest and carrying its limits; the plain drive's
        manifest carries no probe, so its four requests carry none."""
        facet = "gate-driver-core-drive-with-uvlo-postlayout"
        drive = "gate-driver-core-drive-postlayout"
        probes = (
            ("uvlo_lockout_at_in_high", "x3_lockout"),
            ("uvlo_vout_at_in_high_v", "OUT"),
            ("uvlo_vdrv_at_in_high_v", "VDD_DRV"),
        )
        checks = json.loads(
            (SIM / facet / "testbench" / "tb.json").read_text()
        )["checks"]
        for tier in ("nominal", "stretch"):
            for suffix in ("", "-rc"):
                req = self._request(facet, tier, suffix)
                where = f"{facet} request-{tier}{suffix}"
                rows = {m["name"]: m for m in req["measurements"]}
                forms = {
                    name: m.get("spice", "") + m.get("expr", "")
                    for name, m in rows.items()
                }
                for name, node in probes:
                    self.assertIn(
                        f"FIND v({node}) AT=200n",
                        forms[name],
                        f"{where}: {name} must stay a 200 ns FIND probe "
                        "(crossing-free, so it returns a value at a "
                        "UVLO-locked corner)",
                    )
                    self.assertIn(
                        name,
                        checks,
                        f"{where}: {name} must be graded by the "
                        "with-UVLO manifest",
                    )
                    self.assertIn(
                        "limits",
                        rows[name],
                        f"{where}: {name} must carry the manifest's bounds",
                    )
                # the flat extracted taper-node names, not the schematic's
                # dotted hierarchy
                self.assertIn("v(x2_n1)", forms["n1_max_v"])
                base = [
                    m["name"]
                    for m in self._request(drive, tier, suffix)["measurements"]
                ]
                self.assertFalse(
                    [name for name in base if name.startswith("uvlo_")],
                    f"{drive} request-{tier}{suffix}: the drive facet's "
                    "manifest carries no uvlo probes",
                )
                self.assertEqual(
                    [m["name"] for m in req["measurements"]],
                    base + [name for name, _ in probes],
                    f"{where}: the probes must follow the plain drive's rows "
                    "in request order (lockout, OUT, VDD_DRV)",
                )


class DriveTransientEdit:
    """The drive manifests' transient edit, one definition for the classes
    that apply it.

    ``COMMITTED`` is the one ``tran`` line the three drive manifests carry
    and ``MOVED`` the ``analysis`` their requests hold once ``_lengthen``
    has swapped it, through ``_restated`` -- ``EditedManifestSandbox``'s,
    which every class standing here stands on too -- a restatement that
    insists on finding that line exactly once: the sweep's stop time,
    700 ns -> 800 ns. ``SCHEMATIC``, ``DRIVE``, ``UVLO`` and ``GENERATORS``
    name the three drive facets and, for each, the generators that read its
    manifest into a request, so the classes that launch or restate them
    cannot disagree about which CLI reads which manifest.
    ``GeneratorsRejectMalformedTransientCommands`` reads ``COMMITTED`` and
    ``GENERATORS`` off here for the drive manifests it restates;
    ``PostlayoutDriveGeneratorsReadTheirManifests`` applies the same
    lengthening in its single-facet run, beside the taper-bound edit, and
    ``DriveRequestsFollowTheManifestUvloProbes``'s combined run reads the
    parser's mark off all 17 emitted requests under it. A fixture, not a
    test: no ``test_*`` method is defined here.
    """

    COMMITTED = "tran 0.1n 700n"
    MOVED = {"kind": "tran", "args": "0.1n 800n"}
    SCHEMATIC = "gate-driver-core-drive-with-uvlo"
    DRIVE = "gate-driver-core-drive-postlayout"
    UVLO = "gate-driver-core-drive-with-uvlo-postlayout"
    #: Each facet's generators, relative to sim/: the builders that read the
    #: facet's manifest into a request.
    GENERATORS = {
        SCHEMATIC: (
            "gate-driver-core-drive-with-uvlo/klt/gen_requests.py",
            "gate-driver-core-drive-with-uvlo/klt/pex/gen_pex_requests.py",
        ),
        DRIVE: ("gate-driver-core-drive-postlayout/klt/gen_requests.py",),
        UVLO: ("gate-driver-core-drive-with-uvlo-postlayout/klt/gen_requests.py",),
    }

    def _lengthen(self, tb) -> None:
        """The edit: the sweep's stop time, 700 ns -> 800 ns."""
        self._restated(tb, self.COMMITTED, ["tran 0.1n 800n"])


class PostlayoutDriveGeneratorsReadTheirManifests(
    DriveTransientEdit, EditedManifestSandbox
):
    """A manifest edit alone moves the post-layout drive requests.

    ``PostlayoutDriveRequestsMatchTheirManifests`` compares the committed
    requests with the committed manifests -- an equality check on two
    finished artefacts. The generators read their bounds from each bench's
    own ``testbench/tb.json`` at generate time, so a bound re-typed in
    Python would let tightening it in ``tb.json`` and regenerating
    reproduce all eight files byte-for-byte with the old bound, and that
    comparison would be the only thing that could see the discrepancy.
    These tests edit a sandbox manifest, regenerate, and read the bound
    back off the regenerated request.

    The single-facet test also applies ``DriveTransientEdit``'s lengthening
    to the same sandbox manifest, and reads each with-uvlo request's
    ``analysis`` back beside its bounds, so one sandbox and two generator
    runs carry both edits' isolation checks: the all-three-manifests run
    edits them alike and cannot tell a facet's own command from a writer's.

    The class also reads the requests' voltage extrema back to the same
    manifests' ``measure`` map: a manifest that corrected a probe would
    otherwise leave the fleet tier measuring the old node under the same
    measurement name and bound. Three of one facet's operands are
    re-pointed in the sandbox, the three expressions read back off that
    facet's four requests with everything else held to the committed
    document and the sibling facet's four held to their committed bytes; a
    respelled expression is read back in the requests' spelling; and a
    missing, wrong-reduction or unsupported expression must stop either
    CLI before it writes.

    Each sandbox stages the generators its case launches, through
    ``_sandbox``'s ``scripts``: both facets' in the taper-bound and
    transient edit and in the two re-pointed-measure runs, which regenerate
    each facet once and hold the sibling's four requests to their committed
    bytes, and the edited facet's alone in the single-facet bound and
    expression cases, the 18 untranslatable-expression refusals included --
    so an unavailable sibling fails no case at setup.
    """

    DRIVE = "gate-driver-core-drive-postlayout"
    UVLO = "gate-driver-core-drive-with-uvlo-postlayout"
    GENERATORS = {
        DRIVE: f"{DRIVE}/klt/gen_requests.py",
        UVLO: f"{UVLO}/klt/gen_requests.py",
    }
    TIERS = ("nominal", "stretch")
    SUFFIXES = ("", "-rc")
    #: Issue #1020's edit, per row: the ``measure`` expression the sandbox
    #: manifest is re-pointed to, then the expression its request must carry
    #: -- the first taper node's maximum and minimum at the second taper
    #: node, and the report-only IN maximum at OUT, reductions kept. Typed
    #: out on purpose, so the expectation is read neither off the manifest
    #: under test nor off the generator.
    REPOINTED = {
        "n1_max_v": ("maximum(v(x2_n2))", "vecmax(v(x2_n2))"),
        "n1_min_v": ("minimum(v(x2_n2))", "vecmin(v(x2_n2))"),
        "vin_max_v": ("maximum(v(OUT))", "vecmax(v(OUT))"),
    }

    def _request(self, sim: pathlib.Path, slug: str, tier: str, suffix: str = ""):
        return json.loads(
            (sim / slug / "klt" / f"request-{tier}{suffix}.json").read_text()
        )

    def _rows(self, sim: pathlib.Path, slug: str, tier: str, suffix: str):
        req = self._request(sim, slug, tier, suffix)
        return {m["name"]: m for m in req["measurements"]}

    def _limits(self, sim: pathlib.Path, slug: str, tier: str, suffix: str = ""):
        rows = self._rows(sim, slug, tier, suffix)
        return {name: row.get("limits") for name, row in rows.items()}

    def _repoint(self, tb) -> None:
        """The ``measure`` edit: three operands moved, each behind the
        reduction its row's name requires."""
        for name, (expr, _) in self.REPOINTED.items():
            self.assertIn(name, tb["measure"], name)
            tb["measure"][name] = expr

    @classmethod
    def _repointed(cls, committed: dict) -> dict:
        """A committed request under the ``measure`` edit: the three rows
        carrying their re-pointed expressions, so a regenerated request that
        moved anything else -- a bound, the report-only IN maximum gaining a
        limit, a row order -- compares unequal."""
        return {
            **committed,
            "measurements": [
                {**m, "expr": cls.REPOINTED[m["name"]][1]}
                if m["name"] in cls.REPOINTED
                else m
                for m in committed["measurements"]
            ],
        }

    def test_a_tightened_taper_bound_and_a_longer_command_move_their_own_facets_four_requests(
        self,
    ) -> None:
        """One with-uvlo manifest, two edits, both benches.

        Tighten ``n3_max_v`` and lengthen the ``tran`` command in the
        with-uvlo manifest only -- a bound and a command, on disjoint parts
        of the one ``tb.json`` -- and regenerate both benches, each
        generator once. Both post-layout CLIs write through the harness's
        one builder, so each must take the bound and the command from the
        manifest of the facet being written, never from a writer's own: the
        four with-uvlo requests must carry the 800 ns stop time in
        ``analysis`` and 6.5 V on that one check, each read back on its own
        -- the adjacent taper nodes, the other side of the same check and the
        three UVLO probes keeping their own manifest bounds -- while the
        drive facet's four requests, whose manifest did not move, reproduce
        their committed bytes.
        """
        def tighten(tb):
            tb["checks"]["n3_max_v"]["max"] = 6.5

        _, sim = self._sandbox(
            (self.UVLO, tighten),
            (self.UVLO, self._lengthen),
            scripts=tuple(self.GENERATORS.values()),
        )
        self._generate_ok(sim, self.GENERATORS[self.DRIVE])
        self._generate_ok(sim, self.GENERATORS[self.UVLO])
        drive_klt = pathlib.Path(self.DRIVE) / "klt"
        for tier in self.TIERS:
            for suffix in self.SUFFIXES:
                with self.subTest(request=f"{tier}{suffix}"):
                    uvlo = self._request(sim, self.UVLO, tier, suffix)
                    self.assertEqual(uvlo["analysis"], self.MOVED)
                    limits = self._limits(sim, self.UVLO, tier, suffix)
                    self.assertEqual(limits["n3_max_v"], {"max": 6.5})
                    for adjacent in ("n2_max_v", "n4_max_v"):
                        self.assertEqual(limits[adjacent], {"max": 6.6})
                    self.assertEqual(limits["n3_min_v"], {"min": -0.05})
                    self.assertEqual(
                        limits["uvlo_lockout_at_in_high"], {"min": -0.5, "max": 6.6}
                    )
                    name = f"request-{tier}{suffix}.json"
                    self.assertEqual(
                        (sim / drive_klt / name).read_bytes(),
                        (SIM / drive_klt / name).read_bytes(),
                    )

    def test_one_regeneration_resolves_removed_overridden_and_stretch_only_bounds(
        self,
    ) -> None:
        """Three bound cases read back off one edited manifest and one run.

        The committed manifests grade every check and override only
        single-sided ones (the propagation-delay ceilings, the peak-current
        floors), so the byte comparison can tell neither a removed check
        from a graded one nor an override that replaces the whole check from
        one that merges side by side. Three edits on disjoint checks of the
        plain drive manifest -- ``trise_s``, ``tfall_s`` and ``tpdhl_s``
        removed with ``tpdlh_s`` kept as a graded control, ``ipeak_source_a``
        given a ceiling the committed manifest lacks under a stretch
        override that still names the floor only, and ``n3_max_v`` made
        stretch-only -- share one sandbox and one regeneration. Each RC
        variant's nominal and stretch rows are loaded once: a removed check
        leaves its measurement in the request without a ``limits`` field,
        ungraded at both tiers, and the stretch-only check the same at the
        nominal tier; the override's floor sits under the inherited ceiling
        at the stretch tier, the sibling floor and a check without an
        override unchanged; and the delay control keeps its committed bound
        at each tier.
        """
        removed = ("trise_s", "tfall_s", "tpdhl_s")

        def edit_checks(tb):
            checks = tb["checks"]
            checks["ipeak_source_a"]["max"] = 2.0
            for name in removed:
                del checks[name]
            checks["n3_max_v"] = {"stretch": {"max": 6.5}}

        _, sim = self._sandbox(
            (self.DRIVE, edit_checks), scripts=(self.GENERATORS[self.DRIVE],)
        )
        self._generate_ok(sim, self.GENERATORS[self.DRIVE])
        for suffix in self.SUFFIXES:
            with self.subTest(suffix=suffix):
                nominal = self._rows(sim, self.DRIVE, "nominal", suffix)
                stretch = self._rows(sim, self.DRIVE, "stretch", suffix)
                for rows in (nominal, stretch):
                    for name in removed:
                        self.assertNotIn("limits", rows[name])
                self.assertEqual(nominal["tpdlh_s"]["limits"], {"max": 50e-9})
                self.assertEqual(stretch["tpdlh_s"]["limits"], {"max": 25e-9})
                self.assertEqual(
                    nominal["ipeak_source_a"]["limits"], {"min": 0.5, "max": 2.0}
                )
                self.assertEqual(
                    stretch["ipeak_source_a"]["limits"], {"min": 1.0, "max": 2.0}
                )
                # the sibling floor is the manifest's own, untouched by the edit
                self.assertEqual(stretch["ipeak_sink_a"]["limits"], {"min": 1.0})
                # and a check without an override reads the same at both tiers
                self.assertEqual(
                    nominal["vout_max_v"]["limits"], stretch["vout_max_v"]["limits"]
                )
                self.assertNotIn("limits", nominal["n3_max_v"])
                self.assertEqual(stretch["n3_max_v"]["limits"], {"max": 6.5})

    def test_shared_rows_accept_either_side_as_the_nominal_bound(self) -> None:
        def change_sides(tb):
            checks = tb["checks"]
            checks["tpdlh_s"] = {"min": 1e-9, "stretch": {"max": 25e-9}}
            checks["ipeak_source_a"] = {"max": 2.0, "stretch": {"min": 1.0}}
            checks["ipeak_sink_a"] = {"max": 3.0}

        _, sim = self._sandbox(
            (self.UVLO, change_sides), scripts=(self.GENERATORS[self.UVLO],)
        )
        self._generate_ok(sim, self.GENERATORS[self.UVLO])
        for suffix in self.SUFFIXES:
            with self.subTest(suffix=suffix):
                nominal = self._limits(sim, self.UVLO, "nominal", suffix)
                stretch = self._limits(sim, self.UVLO, "stretch", suffix)
                self.assertEqual(nominal["tpdlh_s"], {"min": 1e-9})
                self.assertEqual(stretch["tpdlh_s"], {"min": 1e-9, "max": 25e-9})
                self.assertEqual(nominal["ipeak_source_a"], {"max": 2.0})
                self.assertEqual(stretch["ipeak_source_a"], {"max": 2.0, "min": 1.0})
                self.assertEqual(nominal["ipeak_sink_a"], {"max": 3.0})
                self.assertEqual(stretch["ipeak_sink_a"], {"max": 3.0})

    def test_generator_refuses_a_check_no_measurement_carries(self) -> None:
        """A check the request cannot grade fails generation.

        Reading bounds by measurement name only guarantees that every check
        is carried if a check *without* a row cannot slip through: a
        ``checks`` entry the generator has no measurement for must stop the
        run, not leave the request silently one bound short of its manifest.
        """
        def orphan_check(tb):
            tb["checks"]["n6_max_v"] = {"max": 6.6, "description": "no such row"}

        _, sim = self._sandbox(
            (self.DRIVE, orphan_check), scripts=(self.GENERATORS[self.DRIVE],)
        )
        proc = _run_generator(sim, self.GENERATORS[self.DRIVE])
        self.assertNotEqual(
            proc.returncode,
            0,
            "a tb.json check with no request measurement must fail generation, "
            f"but gen_requests.py exited 0:\n{proc.stdout}\n{proc.stderr}",
        )
        self.assertIn("n6_max_v", proc.stderr)

    def test_extra_measurements_carry_no_limits_of_their_own(self) -> None:
        """The shared builder refuses a caller-supplied bound.

        The with-uvlo facet's three probes are graded by its manifest through
        the shared builder. A probe handed in with ``limits`` already set puts
        that bound's second home back -- refused for a checked name (where
        the manifest would silently win and the literal go dead) and an
        unchecked one (where the literal would silently win) alike. Called on
        ``harness.klt_drive`` itself: the assembly is the harness module's,
        and the CLI does not bind it.
        """
        klt_drive = _load_harness_klt_drive()
        tb = klt_drive.manifest(SIM / self.DRIVE / "klt")
        for name in ("vout_max_v", "n6_max_v"):
            with self.subTest(name=name):
                probe = {
                    "name": name,
                    "unit": "V",
                    "expr": "vecmax(v(X))",
                    "limits": {"max": 6.6},
                }
                with self.assertRaises(SystemExit):
                    klt_drive.measurements(tb, False, [probe])

    def test_repointed_measure_operands_move_their_own_facets_four_requests(
        self,
    ) -> None:
        """The ``measure`` edit's reproduction, each facet's edit in turn.

        Re-point three of one facet's ``measure`` expressions -- the first
        taper node's maximum and minimum at the second taper node, the
        report-only IN maximum at OUT -- and regenerate both benches, each
        generator once. Each of the edited facet's four requests must carry
        the three re-pointed operands and nothing else: the request is held
        whole to its committed document under exactly those three
        expressions, so the 16 row names, units and order, every bound at
        its tier and the IN maximum's report-only status all stay put. The
        sibling facet's manifest did not move, so its four requests
        reproduce their committed bytes -- the builder reads the ``measure``
        map of the facet being written, never a writer's own.
        """
        for edited, sibling in ((self.UVLO, self.DRIVE), (self.DRIVE, self.UVLO)):
            _, sim = self._sandbox(
                (edited, self._repoint), scripts=tuple(self.GENERATORS.values())
            )
            self._generate_ok(sim, self.GENERATORS[edited])
            self._generate_ok(sim, self.GENERATORS[sibling])
            for tier in self.TIERS:
                for suffix in self.SUFFIXES:
                    name = f"request-{tier}{suffix}.json"
                    with self.subTest(request=f"{edited}/klt/{name}"):
                        rows = self._rows(sim, edited, tier, suffix)
                        for row, (_, expr) in self.REPOINTED.items():
                            self.assertEqual(
                                rows[row]["expr"],
                                expr,
                                f"{row} must follow the manifest's measure map",
                            )
                        regenerated = self._request(sim, edited, tier, suffix)
                        committed = json.loads(
                            (SIM / edited / "klt" / name).read_text()
                        )
                        self.assertEqual(regenerated, self._repointed(committed))
                        self.assertEqual(
                            (sim / sibling / "klt" / name).read_bytes(),
                            (SIM / sibling / "klt" / name).read_bytes(),
                            f"{sibling}/klt/{name}: its manifest carries no "
                            "part of the edit and must keep its committed bytes",
                        )

    def test_a_respelled_extremum_yields_the_requests_spelling(self) -> None:
        """Case and horizontal spacing leave the waveform unchanged, so each
        facet regenerates the committed bytes.
        """

        def respell(tb):
            tb["measure"]["vout_max_v"] = "\tMaximum\t( v( OUT ) ) "

        for slug, script in self.GENERATORS.items():
            with self.subTest(facet=slug):
                _, sim = self._sandbox((slug, respell), scripts=(script,))
                self._generate_ok(sim, script)
                for tier in self.TIERS:
                    for suffix in self.SUFFIXES:
                        name = f"request-{tier}{suffix}.json"
                        with self.subTest(request=name):
                            self.assertEqual(
                                (sim / slug / "klt" / name).read_bytes(),
                                (SIM / slug / "klt" / name).read_bytes(),
                            )

    def test_dotted_node_yields_one_voltage_operand(self) -> None:
        def use_dotted_node(tb):
            tb["measure"]["n1_max_v"] = "maximum(v(net.1))"
            tb["measure"]["n1_min_v"] = "minimum(v(net.1))"

        for slug, script in self.GENERATORS.items():
            with self.subTest(facet=slug):
                _, sim = self._sandbox((slug, use_dotted_node), scripts=(script,))
                self._generate_ok(sim, script)
                for tier in self.TIERS:
                    for suffix in self.SUFFIXES:
                        with self.subTest(tier=tier, suffix=suffix):
                            rows = self._rows(sim, slug, tier, suffix)
                            self.assertEqual(rows["n1_max_v"]["expr"], "vecmax(v(net.1))")
                            self.assertEqual(rows["n1_min_v"]["expr"], "vecmin(v(net.1))")

    def test_generation_refuses_an_untranslatable_extremum_expression(
        self,
    ) -> None:
        """No expression, the wrong reduction, or not one node's voltage
        under a reduction stops either CLI before it writes.

        Each of the 16 rows is found by its measurement name in the
        manifest's ``measure`` map, so the name alone no longer guarantees
        the request measures what the local sweep measures: an expression
        the builder cannot translate must fail the run, naming the row,
        rather than fall back to a typed-out operand or pass through
        unchanged -- either would leave the fleet tier checking a waveform
        the manifest no longer defines, under the same name and bound.
        """
        def missing(tb):
            del tb["measure"]["n1_max_v"]

        def maximum_as_minimum(tb):
            tb["measure"]["n1_max_v"] = "minimum(v(x2_n1))"

        def minimum_as_maximum(tb):
            tb["measure"]["vout_min_v"] = "maximum(v(OUT))"

        def two_nodes(tb):
            tb["measure"]["vout_max_v"] = "maximum(v(OUT) - v(IN_DRV))"

        def a_current(tb):
            tb["measure"]["vin_max_v"] = "maximum(i(vimeas))"

        def a_meas_label(tb):
            tb["measure"]["indrv_max_v"] = "vout_hi"

        def embedded_newline(tb):
            tb["measure"]["vout_max_v"] = "maximum(v(\nOUT))"

        def trailing_newline(tb):
            tb["measure"]["vout_max_v"] = "maximum(v(OUT))\n"

        def leading_dot(tb):
            tb["measure"]["vout_max_v"] = "maximum(v(.net))"

        for case, edit, row in (
            ("missing", missing, "n1_max_v"),
            ("maximum_as_minimum", maximum_as_minimum, "n1_max_v"),
            ("minimum_as_maximum", minimum_as_maximum, "vout_min_v"),
            ("two_nodes", two_nodes, "vout_max_v"),
            ("a_current", a_current, "vin_max_v"),
            ("a_meas_label", a_meas_label, "indrv_max_v"),
            ("embedded_newline", embedded_newline, "vout_max_v"),
            ("trailing_newline", trailing_newline, "vout_max_v"),
            ("leading_dot", leading_dot, "vout_max_v"),
        ):
            for slug in (self.DRIVE, self.UVLO):
                with self.subTest(case=case, facet=slug):
                    _, sim = self._sandbox(
                        (slug, edit), scripts=(self.GENERATORS[slug],)
                    )
                    proc = _run_generator(sim, self.GENERATORS[slug])
                    self.assertNotEqual(
                        proc.returncode,
                        0,
                        f"a {case} extremum expression must fail "
                        f"{self.GENERATORS[slug]}, but it exited 0:\n"
                        f"{proc.stdout}{proc.stderr}",
                    )
                    self.assertIn(row, proc.stderr)
                    written = _written_requests(sim, f"{slug}/klt")
                    self.assertEqual(
                        written, [], "a refused generator must write nothing"
                    )


class PostlayoutDriveGeneratorsShareTheHarnessBuilder(unittest.TestCase):
    """The two post-layout drive CLIs write through one harness builder.

    A with-UVLO CLI that reached the four-file writer by loading the plain
    drive generator ``gate-driver-core-drive-postlayout/klt/gen_requests.py``
    from its sibling testbench's ``klt/`` by file path would break with-UVLO
    regeneration whenever the plain script moved, or changed what it imports
    at import time. The measurement assembly, request builder and writer
    now live in ``harness/klt_drive.py``; each CLI imports the writer and
    passes its own directory, the with-UVLO CLI adding ``uvlo_probes``.

    The committed-byte comparison runs each CLI from a sandbox holding the
    harness, its manifest and its own script alone, which is what refuses a
    by-path load, and the manifest-edit classes read every bound, probe and
    transient command of a request back to a manifest. This class holds every
    committed request to the shared builder over its body -- the plain
    facet's four over the base rows alone, the with-UVLO facet's four with the
    three 200 ns probes appended after them, at the bounds of its own
    manifest -- by output: an identity check on the bound objects fails a
    CLI that imports the harness by name and delegates through a forwarding
    function while reproducing every request byte. The probe order and
    bounds are read off the committed requests alone in
    ``PostlayoutDriveRequestsMatchTheirManifests``'s 200 ns probe test.

    The builder comparison is the builder's output, through a JSON round
    trip, against the parsed committed request: every field, nested rows and
    list order, so a request edited after the builder returns still fails
    here. Serializing the builder's dictionary with a second two-space
    formatter would fail all eight builder subtests on a formatting edit of
    ``klt_request.write_request`` even once the isolated CLI regeneration
    reproduced the regenerated bytes; what it gives up, the file's
    indentation and key order, the isolated CLI regeneration keeps pinning in
    bytes.
    """

    DRIVE = "gate-driver-core-drive-postlayout"
    UVLO = "gate-driver-core-drive-with-uvlo-postlayout"
    TIERS = ("nominal", "stretch")
    SUFFIXES = ("", "-rc")

    @classmethod
    def setUpClass(cls) -> None:
        cls.klt_drive = _load_harness_klt_drive()

    def test_every_committed_request_is_the_shared_builder_over_its_body(
        self,
    ) -> None:
        """The eight ``request-*.json`` files are ``harness.klt_drive.request()``
        over each facet's DUT bodies at its own manifest's bounds, compared
        parsed: the plain facet's over the base rows, the with-UVLO facet's
        with the three probes over the flat extracted lockout node appended.

        A JSON round trip turns the builder's temperature tuple into an array.
        Both documents are parsed with the same number hook so JSON booleans
        stay distinct from numbers at every depth."""

        for slug in (self.DRIVE, self.UVLO):
            tb = self.klt_drive.manifest(SIM / slug / "klt")
            extras = self.klt_drive.uvlo_probes(tb) if slug == self.UVLO else ()
            for body, suffix in (("body.spice", ""), ("body-rc.spice", "-rc")):
                for tier in self.TIERS:
                    name = f"request-{tier}{suffix}.json"
                    with self.subTest(request=f"{slug}/klt/{name}"):
                        built = self.klt_drive.request(
                            body, tb, tier == "stretch", extras
                        )
                        committed = (SIM / slug / "klt" / name).read_text()
                        self.assertEqual(
                            _parse_request(json.dumps(built)), _parse_request(committed)
                        )


class PostlayoutDriveClisReadTheirManifestOnceAndBuildEachTierOnce(
    unittest.TestCase
):
    """Each post-layout drive CLI reads its manifest once and builds one
    request per voltage tier.

    ``PostlayoutDriveGeneratorsShareTheHarnessBuilder`` holds both CLIs'
    committed requests to the harness's one builder, and the manifest-edit
    classes read every bound, probe command and transient command of a
    request back to a manifest -- but none of them says what one run of a
    CLI does between that manifest and those files: how many times it reads
    the one, how many requests it builds from it, and which files it writes
    in what order.

    The writer takes the manifest its caller parsed; each CLI loads its own
    once and passes that one object on -- a CLI that read its
    ``testbench/tb.json`` once for its probe rows while the writer reopened
    it for the transient command and the bounds would, on a manifest saved
    between the two reads, produce four valid-looking requests that each
    mix two revisions of the testbench: the probes of the first read, the
    sweep duration of the second. And the writer builds the two no-RC
    requests, nominal then stretch, and derives each RC request from its
    tier's request by replacing that path in a shallow copy, which the
    shared JSON writer may serialize because it only reads what it is
    handed -- rather than calling the builder once per file, within a tier
    the RC and no-RC requests, identical but for the top-level ``netlist``
    path, aligned only because nothing changed between the two calls.

    Each CLI is loaded in a fresh sandbox with three instruments on the
    harness module, all installed before the load: a manifest loader that
    returns a later revision of the manifest on a second call, and the
    request builder and the JSON writer replaced by recorders that call the
    real ones. One run per facet is read back for every contract, each
    check on its own: the manifest read exactly once, the CLI's own; two
    builds, the no-RC body at each tier; the four files written in their
    order, each over the body its name says; and each request the committed
    bytes, the first revision throughout.
    """

    DRIVE = "gate-driver-core-drive-postlayout"
    UVLO = "gate-driver-core-drive-with-uvlo-postlayout"
    #: The writer's order, each file with the body its request names: the
    #: two no-RC requests, then the RC pair derived from them.
    WRITTEN = (
        ("request-nominal.json", "body.spice"),
        ("request-stretch.json", "body.spice"),
        ("request-nominal-rc.json", "body-rc.spice"),
        ("request-stretch-rc.json", "body-rc.spice"),
    )
    #: The later revision moves one value from each field a request takes
    #: from its manifest: the sweep's stop time (#761), the probes' sample
    #: time (#784) and one taper bound (#686).
    COMMITTED_TRAN = "tran 0.1n 700n"
    LATER_TRAN = "tran 0.1n 800n"
    LATER_AT = "250n"
    LATER_N3_MAX_V = 6.5

    def _edit(self, tb) -> None:
        """Rewrite ``tb`` as the revision an edit saves between two reads."""
        self.assertEqual(tb["analyses"].count(self.COMMITTED_TRAN), 1)
        tb["analyses"] = [
            command.replace(self.COMMITTED_TRAN, self.LATER_TRAN).replace(
                " AT=200n", f" AT={self.LATER_AT}"
            )
            for command in tb["analyses"]
        ]
        tb["checks"]["n3_max_v"]["max"] = self.LATER_N3_MAX_V

    def _generate(self, slug: str) -> tuple[pathlib.Path, list, list, list]:
        """Run ``slug``'s CLI in-process with the manifest loader, the
        builder and the JSON writer recording; return the ``klt/`` written
        to, the manifest reads, the builds and the writes.

        The sandbox holds the CLI's script and the committed
        ``testbench/tb.json`` at their real relative paths, so the CLI,
        loaded from there, writes into the sandbox's ``klt/``. Three names
        of ``harness.klt_drive`` are replaced before that load, for it and
        for the run:

        * ``manifest`` -- the one loader every read of that file goes
          through -- reads the sandbox file as committed on its first call
          and returns it as the later revision (``_edit``) on every later
          one, noting the ``klt/`` each call asked for;
        * ``request`` -- the one builder every request goes through -- and
          ``write_request`` are wrapped by recorders that note each call
          and pass it on: each build as its ``(netlist, stretch)``, each
          write as its ``(file name, netlist)``.
        """
        tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(tmpdir.cleanup)
        klt = pathlib.Path(tmpdir.name) / slug / "klt"
        tb_path = klt.parent / "testbench" / "tb.json"
        tb_path.parent.mkdir(parents=True)
        shutil.copy2(SIM / slug / "testbench" / "tb.json", tb_path)
        klt.mkdir()
        shutil.copy2(
            SIM / slug / "klt" / "gen_requests.py", klt / "gen_requests.py"
        )

        klt_drive = _load_harness_klt_drive()
        load, build, write = (
            klt_drive.manifest,
            klt_drive.request,
            klt_drive.write_request,
        )
        reads, built, written = [], [], []

        def edited_between_reads(klt_dir):
            tb = load(klt_dir)
            reads.append(klt_dir)
            if len(reads) > 1:
                self._edit(tb)
            return tb

        def recording_request(netlist, tb, stretch, extra_measurements=()):
            built.append((netlist, stretch))
            return build(netlist, tb, stretch, extra_measurements)

        def recording_write(path, request):
            written.append((path.name, request["netlist"]))
            write(path, request)

        with mock.patch.object(
            klt_drive, "manifest", edited_between_reads
        ), mock.patch.object(
            klt_drive, "request", recording_request
        ), mock.patch.object(klt_drive, "write_request", recording_write):
            cli = _load_by_path(
                klt / "gen_requests.py", "postlayout_drive_gen_for_test"
            )
            cli.main()
        return cli.HERE, reads, built, written

    def test_each_cli_reads_once_builds_each_tier_once_and_writes_in_order(
        self,
    ) -> None:
        """One run per CLI: its manifest read once, from its own ``tb.json``
        beside the ``klt/`` it hands the writer; one build per tier over the
        no-RC body, nominal then stretch; then the four committed requests
        in the writer's order.

        The later revision lengthens the sweep, moves the probes and
        tightens a bound, as an edit saved between two reads would. A CLI
        that read its manifest a second time would hand the writer that
        revision, so its requests must be the first revision throughout:
        byte for byte the committed request, this being the committed
        manifest. Each contract is checked on its own, so a failure names
        the facet and the check that moved and leaves the others read.
        """
        for slug in (self.DRIVE, self.UVLO):
            with self.subTest(facet=slug):
                klt, reads, built, written = self._generate(slug)
                with self.subTest(facet=slug, check="manifest read once"):
                    self.assertEqual(
                        reads,
                        [klt],
                        f"{slug} must load its manifest once per run -- its "
                        "own, the tb.json beside the klt/ it hands the "
                        "writer; a second load can return a revision the "
                        "probes never saw",
                    )
                with self.subTest(facet=slug, check="one build per tier"):
                    self.assertEqual(
                        built,
                        [("body.spice", False), ("body.spice", True)],
                        f"{slug} must build one request per tier, over the "
                        "no-RC body: nominal, then stretch. An RC request is "
                        "its tier's request with the netlist path replaced, "
                        "not a second assembly of the same manifest, grid, "
                        "transient command and bounds",
                    )
                with self.subTest(facet=slug, check="four writes in order"):
                    self.assertEqual(
                        written,
                        list(self.WRITTEN),
                        f"{slug} must write the two no-RC requests, then the "
                        "RC pair derived from them, each over the body its "
                        "name says",
                    )
                for name, _ in self.WRITTEN:
                    with self.subTest(
                        facet=slug, check="committed bytes", request=name
                    ):
                        self.assertEqual(
                            (klt / name).read_bytes(),
                            (SIM / slug / "klt" / name).read_bytes(),
                            f"{slug}/klt/{name}: must be the first revision "
                            "throughout -- probes, sweep duration and bounds "
                            "alike -- byte for byte the committed request",
                        )


class SchematicDriveGeneratorsShareTheHarnessBuilder(unittest.TestCase):
    """Compare schematic drive requests and check attribution in isolation.

    At their specified corners, the item-5 shards, PEX requests and attribution
    controls must match the shared builder's parsed JSON. With or without the
    item-5 CLI in its tree, the attribution CLI must produce the same bytes
    for all nine files. These are the four controls (the committed stretch PEX
    request with each leg's DUT), their four bodies and the derived poly DUT.
    """

    #: The item-5 and attribution CLIs, relative to ``CORE_KLT``: the one
    #: copied into the attribution sandbox between its two runs, and the one
    #: run there.
    ITEM5 = "gen_requests.py"
    ATTRIBUTION = ATTRIBUTION_SCRIPT

    # The item-5 shards, typed out on purpose: the expected corners must not
    # be read off the CLI under test. Rail points are (logic V, drive V).
    LOW, NOMINAL, HIGH = (2.97, 4.5), (3.3, 5.0), (3.63, 5.5)
    STRETCH = (3.3, 6.0)
    TEMPS = [-40.0, 27.0, 125.0]
    RAILS = [LOW, NOMINAL, HIGH]
    SHARDS = {
        "request-nominal-main.json": dict(
            tier="nominal",
            processes=["tt", "ff", "fs", "sf"],
            temps=TEMPS,
            points=RAILS,
        ),
        "request-nominal-ss-warm-hot.json": dict(
            tier="nominal", processes=["ss"], temps=[27.0, 125.0], points=RAILS
        ),
        "request-nominal-ss-cold-mid-high.json": dict(
            tier="nominal", processes=["ss"], temps=[-40.0], points=[NOMINAL, HIGH]
        ),
        "request-nominal-ss-cold-low.json": dict(
            tier="nominal",
            processes=["ss"],
            temps=[-40.0],
            points=[LOW],
            overrides={"ipeak_source_a": {"min": 0.45}},  # DR-0020
        ),
        "request-stretch-main.json": dict(
            tier="stretch",
            processes=["tt", "ff", "fs"],
            temps=TEMPS,
            points=[STRETCH],
        ),
        "request-stretch-slow-cold-mid.json": dict(
            tier="stretch",
            processes=["ss", "sf"],
            temps=[-40.0, 27.0],
            points=[STRETCH],
        ),
        "request-stretch-hot-slow.json": dict(
            tier="stretch",
            processes=["ss", "sf"],
            temps=[125.0],
            points=[STRETCH],
            overrides={"ipeak_sink_a": {"min": 0.85}},  # DR-0016
        ),
    }
    #: The PEX pair's host counts: (tier, ``remote.hosts``).
    PEX_HOSTS = (("nominal", 15), ("stretch", 5))

    @classmethod
    def setUpClass(cls) -> None:
        cls.klt_drive = _load_harness_klt_drive()
        cls.tb = cls.klt_drive.manifest(CORE_KLT)

    def _schematic(self, processes, temps, points, tier, overrides=None):
        """The shared builder over rail points given as (logic V, drive V)."""
        return self.klt_drive.schematic_request(
            self.tb,
            processes,
            temps,
            [logic for logic, _ in points],
            [drive for _, drive in points],
            tier,
            overrides=overrides,
        )

    def test_every_committed_shard_is_the_shared_builder_over_its_corners(
        self,
    ) -> None:
        """The seven ``request-*.json`` files are
        ``klt_drive.schematic_request()`` over the item-5 shard selections at
        the schematic manifest's bounds, with the DR-0020 and DR-0016
        overrides on their own shards."""
        for name, spec in self.SHARDS.items():
            with self.subTest(request=name):
                built = self._schematic(
                    spec["processes"],
                    spec["temps"],
                    spec["points"],
                    spec["tier"],
                    spec.get("overrides"),
                )
                self.assertEqual(
                    _parse_request(json.dumps(built)),
                    _parse_request((CORE_KLT / name).read_text()),
                )

    def test_both_pex_requests_are_the_shared_builder_over_the_unsharded_grid(
        self,
    ) -> None:
        """The two ``pex/request-*.json`` files are the same builder over the
        harness grid -- so the schematic manifest's transient command, bounds
        and probe rows -- with the three PEX variations: the PEX body, the
        hierarchical probe dropped by the shared filter, and ``remote.hosts``
        (``klt pex`` has no ``--hosts`` flag)."""
        for tier, hosts in self.PEX_HOSTS:
            with self.subTest(request=f"pex/request-{tier}.json"):
                if tier == "stretch":
                    supply = self.klt_drive.stretch_supply_v()
                else:
                    supply = self.klt_drive.nominal_supply_v()
                built = self.klt_drive.schematic_request(
                    self.tb,
                    self.klt_drive.PROCESSES,
                    self.klt_drive.TEMPS_C,
                    supply["vsup_logic"],
                    supply["vsup_drv"],
                    tier,
                )
                built["netlist"] = "body.spice"
                built["measurements"] = self.klt_drive.pex_measurements(
                    built["measurements"]
                )
                built.setdefault("remote", {})["hosts"] = hosts
                committed = (CORE_KLT / "pex" / f"request-{tier}.json").read_text()
                self.assertEqual(
                    _parse_request(json.dumps(built)), _parse_request(committed)
                )

    def test_the_attribution_entry_point_regenerates_without_the_item5_cli(
        self,
    ) -> None:
        """No ``gen_requests.py`` anywhere in the tree.

        The attribution CLI runs with its normal inputs -- the harness, the
        schematic bench's manifest, circuit body and switch deck (staged by
        ``_mirror_attribution`` itself, no mirrored generator bringing them),
        the layout modules, the schematic and the extracts -- in a sandbox
        where no generator in ``SCRIPTS`` was mirrored. The item-5 CLI is
        then copied in and the same command runs again from a fresh
        interpreter, so the two runs share one staged tree and differ in that
        one file alone. Neither run writes bytecode into the tree, which
        would leave the first run's imports beside the second run's inputs,
        and their output directories are siblings, so each body's relative
        includes resolve the same way from both. Both runs must write the
        same nine names -- four requests, four bodies and the derived poly
        schematic -- and the same bytes under each; enumerating only the
        bare run's names would let an extra output written only with the CLI
        present escape the byte comparison. The PEX entry point's own run
        from such a tree is the byte comparison's, from a sandbox holding the
        harness, the PEX script and the schematic bench's three files alone.

        The first run's nine outputs then feed every check on what the CLI
        wrote -- a third run of the CLI, from the ordinary checkout, would
        fail both tests on one generator failure. The four controls are the
        committed stretch PEX request at its one ss / 27 C / 3.3 V logic /
        6 V drive corner with only the DUT changed: a control's stimulus and
        limits are the PEX request's, its body resolves to the PDK switch
        include and the leg's own DUT -- both staged in that tree -- declares
        the logic ground and keeps the stimulus, and the derived DUT models
        the four UVLO resistors as poly arrays. A control is also compared as
        a full JSON document with the shared builder through the PEX probe
        filter at that point, covering the remaining fields.
        """
        klt = CORE_KLT.relative_to(SIM)
        tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(tmpdir.cleanup)
        root = pathlib.Path(tmpdir.name)
        _mirror_generators(root / "sim", ())
        _mirror_attribution(root)

        def staged() -> set[pathlib.Path]:
            """Return sandbox-relative paths matching registered generator names."""
            names = {pathlib.Path(script).name for script in SCRIPTS}
            return {
                path.relative_to(root)
                for path in root.rglob("*")
                if path.name in names and path.is_file()
            }

        def run_attribution(out: pathlib.Path, label: str) -> None:
            """Run the attribution CLI into ``out`` in a fresh interpreter."""
            proc = _run_attribution(root, out)
            self.assertEqual(
                proc.returncode,
                0,
                f"gen_attribution_requests.py failed {label}:\n"
                f"{proc.stdout}{proc.stderr}",
            )

        self.assertEqual(
            staged(), set(), "the staged tree must hold no generator script"
        )
        bare = root / "attribution-bare"
        with_cli = root / "attribution-with-cli"
        run_attribution(bare, "without the item-5 CLI")
        shutil.copy2(CORE_KLT / self.ITEM5, root / "sim" / klt / self.ITEM5)
        self.assertEqual(
            staged(),
            {pathlib.Path("sim") / klt / self.ITEM5},
            "the tree must now hold the item-5 CLI and no other generator",
        )
        run_attribution(with_cli, "with the item-5 CLI")

        names = sorted(path.name for path in bare.iterdir())
        self.assertEqual(
            sorted(path.name for path in with_cli.iterdir()),
            names,
            "the item-5 CLI must not change which files are written",
        )
        self.assertEqual(len(names), 9)
        for name in names:
            with self.subTest(output=name):
                self.assertEqual(
                    (bare / name).read_bytes(), (with_cli / name).read_bytes()
                )

        built = self._schematic(["ss"], [27.0], [self.STRETCH], "stretch")
        built["measurements"] = self.klt_drive.pex_measurements(
            built["measurements"]
        )
        switch = root / "sim" / klt / "design.ngspice"
        derived = bare / "gate_driver_core-poly.spice"
        duts = (
            root / "design/netlist/gate_driver_core.spice",
            root / "layout/lvs/gate_driver_core.extracted.spice",
            root / "layout/lvs/gate_driver_core.extracted-rc.spice",
            derived,
        )
        stretch = json.loads((CORE_KLT / "pex/request-stretch.json").read_text())
        ignore = ("*", ".include", ".global")
        original = (CORE_KLT / "body.spice").read_text().splitlines()
        stimulus = [line for line in original if not line.startswith(ignore)]
        for leg, dut in zip("abcd", duts):
            with self.subTest(leg=leg):
                document = (bare / f"request-{leg}.json").read_text()
                req = json.loads(document)
                self.assertEqual(
                    req["corners"],
                    {
                        "process": [
                            next(
                                p
                                for p in stretch["corners"]["process"]
                                if p["name"] == "ss"
                            )
                        ],
                        "temperature_c": [27.0],
                        "supply_v": stretch["corners"]["supply_v"],
                    },
                )
                for key in ("engine", "models", "analysis", "options", "measurements"):
                    self.assertEqual(req[key], stretch[key])
                built["netlist"] = f"body-{leg}.spice"
                self.assertEqual(
                    _parse_request(json.dumps(built)),
                    _parse_request(document),
                    f"request-{leg}.json is not the shared builder at the "
                    "stretch point",
                )
                body = (bare / req["netlist"]).read_text().splitlines()
                includes = [
                    (bare / line.split('"')[1]).resolve()
                    for line in body
                    if line.startswith(".include ")
                ]
                self.assertEqual(includes, [switch.resolve(), dut.resolve()])
                for target in includes:
                    # .resolve() accepts a path to nothing, and the CLI
                    # references the switch deck without reading it: only
                    # this says the sandbox staged it (#1105).
                    self.assertTrue(
                        target.is_file(),
                        f"body-{leg}.spice includes an unstaged file: {target}",
                    )
                self.assertIn(".global GND_LOGIC", body)
                self.assertEqual(
                    [line for line in body if not line.startswith(ignore)], stimulus
                )

        schematic = SIM.parent / "design/netlist/gate_driver_core.spice"
        original = schematic.read_text().splitlines()
        modeled = iter(derived.read_text().splitlines())
        arrays = {"Rref": (24, 80), "R1": (32, 66), "R2": (6, 80), "Rfb": (480, 80)}
        for line in original:
            fields = line.split()
            if not fields or fields[0] not in arrays:
                self.assertEqual(next(modeled), line)
                continue
            count, length = arrays[fields[0]]
            name, first, last = fields[:3]
            nodes = [first] + [f"{name}_n{i}" for i in range(1, count)] + [last]
            for index, (a, b) in enumerate(zip(nodes, nodes[1:])):
                self.assertEqual(
                    next(modeled).split(),
                    [
                        f"X{name}_{index}",
                        a,
                        b,
                        "GND_LOGIC",
                        "ppolyf_u",
                        f"r_length={length}u",
                        "r_width=0.84u",
                    ],
                )
        self.assertIsNone(next(modeled, None))


class PexBodyFollowsTheSchematicDeck(unittest.TestCase):
    """The `klt pex` circuit body is the schematic deck's, rendered.

    ``pex/gen_pex_requests.py`` renders ``pex/body.spice`` from
    ``../body.spice`` and the ``../design.ngspice`` it names -- both staged
    beside the PEX generator under its ``SCRIPT_INPUTS`` entry -- and the
    byte comparison holds the committed body to what it writes: a
    hand-kept second copy of the item-5 body's stimulus, with its two
    includes swapped, would let an edit to the schematic deck's pulse move
    item 5 and leave the item-7 comparison on the old stimulus. What stays
    here is what the committed bytes cannot show: that a scratch edit of
    either source reaches the body with the single DUT include intact and
    the two requests at their committed bytes, and that the generator
    refuses, before it writes, a source that would leave the PEX body with
    more than the one ``.include`` ``klt pex`` re-points. A source include
    lost, commented out or doubled is refused by the lookup both item-7
    generators share, and is ``Item7GeneratorsShareTheSourceIncludeLookup``'s
    to check, each deck once through this generator and once through the
    attribution CLI. Every case here stages the PEX generator alone: each
    refusal case takes a fresh ``_stage_generator`` tree, so a sibling script
    missing from the registry cannot fail it before the include validator
    runs.
    """

    #: The PEX generator and its directory, relative to ``sim/``.
    GENERATOR = "gate-driver-core-drive-with-uvlo/klt/pex/gen_pex_requests.py"
    PEX = "gate-driver-core-drive-with-uvlo/klt/pex"
    BODY = f"{PEX}/body.spice"
    #: The schematic deck's two files, relative to ``sim/``: the circuit body
    #: the PEX body is rendered from, and the PDK switch include it names.
    SOURCES = (
        "gate-driver-core-drive-with-uvlo/klt/body.spice",
        "gate-driver-core-drive-with-uvlo/klt/design.ngspice",
    )
    #: The schematic body's two includes, each of which the generator must
    #: find exactly once.
    SOURCE_INCLUDES = (
        '.include "design.ngspice"',
        '.include "../../../design/netlist/gate_driver_core.spice"',
    )
    #: The one include the PEX body carries in their place: the DUT wrapper.
    DUT_INCLUDE = '.include "dut.spice"'
    #: The issue's own scratch edits, (source relative to ``sim/``, committed
    #: card, edited card): the input pulse's period, 700 ns -> 710 ns, and
    #: one PDK switch.
    EDITS = (
        (
            SOURCES[0],
            "vpls pls 0 pulse(0 1 20n 1n 1n 300n 700n)",
            "vpls pls 0 pulse(0 1 20n 1n 1n 300n 710n)",
        ),
        (SOURCES[1], ".param fnoicor=0", ".param fnoicor=1"),
    )

    @staticmethod
    def _includes(text: str) -> list[str]:
        """Return active include cards in deck order."""
        return [
            line
            for line in text.splitlines()
            if re.match(r"^\s*\.inc(?:lude)?(?:\s|$)", line, re.IGNORECASE)
        ]

    def test_a_scratch_pulse_and_switch_edit_reach_the_pex_body(self) -> None:
        """Both source edits and the include placement through the one run.

        Each card is edited in its staged source and read back off the
        written body on its own, then the whole body is held to the committed
        one under exactly those two edits and one block more: a marker and
        the two includes commented out, set just above the deck's DUT include
        and, in the expectation, just above the body's DUT wrapper -- so the
        pulse, the switch and nothing else moves, the switch cards inlined at
        the switch include's own line stay ahead of the marker, both comments
        are passed over for the active DUT include, and the marker, both
        comments, the DUT wrapper ``klt pex`` swaps and the ``xdut`` instance
        keep that order. The body keeps its one ``.include``, and the two
        requests, which name the body and do not read it, keep their
        committed bytes.
        """
        switch, dut = self.SOURCE_INCLUDES
        marker = ".param between_includes=1"
        block = f"{marker}\n* {switch}\n* {dut}\n"

        def edit(sim: pathlib.Path) -> None:
            for rel, committed, edited in self.EDITS:
                staged = sim / rel
                text = staged.read_text()
                self.assertEqual(
                    text.count(committed), 1, f"{rel}: {committed!r} exactly once"
                )
                staged.write_text(text.replace(committed, edited))
            deck = sim / self.SOURCES[0]
            text = deck.read_text()
            self.assertEqual(text.count(dut), 1, f"{dut!r} exactly once")
            deck.write_text(text.replace(dut, f"{block}{dut}"))

        tmp = _run_in_sandbox(self, self.GENERATOR, edit)
        body = tmp / self.BODY
        lines = body.read_text().splitlines()
        for rel, committed, edited in self.EDITS:
            with self.subTest(edit=rel):
                self.assertIn(edited, lines)
                self.assertNotIn(committed, lines)
        expected = (SIM / self.BODY).read_text()
        for _, committed, edited in self.EDITS:
            self.assertEqual(expected.count(committed), 1, f"{committed!r}")
            expected = expected.replace(committed, edited)
        self.assertEqual(expected.count(self.DUT_INCLUDE), 1, f"{self.DUT_INCLUDE!r}")
        expected = expected.replace(self.DUT_INCLUDE, f"{block}{self.DUT_INCLUDE}")
        self.assertEqual(body.read_bytes(), expected.encode())
        self.assertEqual(self._includes(body.read_text()), [self.DUT_INCLUDE])
        for tier in ("nominal", "stretch"):
            rel = f"{self.PEX}/request-{tier}.json"
            with self.subTest(output=rel):
                self.assertEqual((tmp / rel).read_bytes(), (SIM / rel).read_bytes())

    def test_generation_refuses_more_than_the_one_dut_include(self) -> None:
        """A source that would leave the body a second ``.include`` stops
        generation before a write, naming the cards it would carry.

        Either source can bring one: a card added to the schematic body is
        carried through, and an ``.include`` among the switch deck's active
        cards is inlined -- both past their anchors, so only the rendered
        body shows it.
        """
        for rel in self.SOURCES:
            for directive in (".include", ".InC"):
                with self.subTest(source=rel, directive=directive):
                    scratch = f'{directive} "scratch.spice"'
                    sim = _stage_generator(self, self.GENERATOR)
                    source = sim / rel
                    source.write_text(source.read_text() + scratch + "\n")
                    self._refused(sim, scratch)

    def _refused(self, sim: pathlib.Path, named: str) -> None:
        """The PEX generator fails, its stderr naming ``named``, and writes
        neither a request nor the body."""
        proc = _run_generator(sim, self.GENERATOR)
        self.assertNotEqual(
            proc.returncode,
            0,
            f"{self.GENERATOR} accepted a body it must refuse:\n"
            f"{proc.stdout}{proc.stderr}",
        )
        self.assertIn(named, proc.stderr)
        self.assertEqual(
            _written_requests(sim, self.PEX),
            [],
            "a refused generator must write nothing",
        )
        self.assertFalse(
            (sim / self.BODY).exists(),
            "a refused generator must write no body",
        )


class Item7GeneratorsShareTheSourceIncludeLookup(EditedManifestSandbox):
    """The PEX and attribution generators find the deck's two includes alike.

    Both CLIs find the deck's two includes through the one lookup in
    ``harness/schematic_deck.py`` and put their own cards at the lines it
    returns, and the attribution generator reads the deck before it writes.
    Counting and replacing the two literal cards apart would let one edit to
    the deck split the two outcomes: a comment repeating the switch include
    would fail attribution, after it had written its derived poly DUT,
    while the PEX body rendered; the DUT include commented out would let
    attribution write four controls with no active DUT include while the PEX
    generator refused; and a switch directive spelled ``.inc`` would render
    the PEX body and fail attribution.

    The deck, its two includes and the PEX generator's paths are
    ``PexBodyFollowsTheSchematicDeck``'s, so the two classes cannot disagree
    about which cards are looked for; each edit is made to the one staged
    deck and read back off both generators' outputs. The lost,
    commented-out and doubled cards are this class's alone. What stays each
    generator's own is not here: the PEX body's final one-include check
    (``PexBodyFollowsTheSchematicDeck``), and the attribution generator's
    logic-ground declaration, per-leg DUT paths and derived DUT, which
    ``SchematicDriveGeneratorsShareTheHarnessBuilder`` reads off the outputs
    of the committed deck.

    Every sandbox stages the PEX generator alone from the registry: a
    sibling script missing from the registry cannot fail a case before the
    include lookup runs. Each refusal case runs the PEX generator before
    ``_mirror_attribution`` adds the attribution CLI and its inputs to the
    tree, and the attribution CLI then reads the same edited deck.
    """

    #: The PEX generator's paths, the deck and its two includes: the #1057
    #: class's.
    PEX_GENERATOR = PexBodyFollowsTheSchematicDeck.GENERATOR
    PEX = PexBodyFollowsTheSchematicDeck.PEX
    PEX_BODY = PexBodyFollowsTheSchematicDeck.BODY
    DECK = PexBodyFollowsTheSchematicDeck.SOURCES[0]
    SOURCE_INCLUDES = PexBodyFollowsTheSchematicDeck.SOURCE_INCLUDES
    #: The one registry script either test launches, staged alone (#1107).
    SCRIPTS = (PEX_GENERATOR,)
    #: The attribution CLI, relative to the staged ``klt/``.
    ATTRIBUTION = SchematicDriveGeneratorsShareTheHarnessBuilder.ATTRIBUTION
    #: The edits a card lookup does not see, (label, what stands in for the
    #: switch include's line, the comment the rendered bodies then carry
    #: that the committed deck's do not -- none for a respelling).
    ACCEPTED = (
        (
            "comment",
            f"{SOURCE_INCLUDES[0]}\n* {SOURCE_INCLUDES[0]}",
            f"* {SOURCE_INCLUDES[0]}\n",
        ),
        ("respelled", '.InC "design.ngspice"', None),
    )

    def test_a_comment_and_a_respelled_directive_move_only_the_comment(
        self,
    ) -> None:
        """Both edits through both generators, from the one staged tree.

        The attribution CLI runs once on the deck as committed and once per
        edit into a sibling directory at the same depth, so every body's
        relative includes resolve alike from all three; the PEX generator
        runs once per edit beside them. A comment is no card: the four
        control bodies and the PEX body each carry it once, and taking that
        line back out returns what the unedited deck rendered of each, byte
        for byte, while the four requests and the derived DUT, which never
        read the deck's text, keep the unedited run's bytes. A respelled
        directive is one card, replaced like the committed spelling: its
        runs leave all nine outputs at the unedited run's bytes, and the PEX
        body and both its requests at their committed ones.
        """
        root, sim = self._sandbox(attribution=True)
        deck = sim / self.DECK
        committed = deck.read_text()
        bare = root / "attribution-committed"
        proc = _run_attribution(root, bare)
        self.assertEqual(
            proc.returncode,
            0,
            "the attribution CLI failed on the committed deck:\n"
            f"{proc.stdout}{proc.stderr}",
        )
        names = _written_files(bare)
        self.assertEqual(len(names), 9, "four requests, four bodies, the derived DUT")
        switch = self.SOURCE_INCLUDES[0]
        self.assertEqual(committed.count(switch + "\n"), 1, switch)
        for label, replacement, carried in self.ACCEPTED:
            with self.subTest(edit=label):
                deck.write_text(committed.replace(switch + "\n", replacement + "\n"))
                out = root / f"attribution-{label}"
                proc = _run_attribution(root, out)
                self.assertEqual(
                    proc.returncode,
                    0,
                    f"the attribution CLI refused the {label} edit:\n"
                    f"{proc.stdout}{proc.stderr}",
                )
                self.assertEqual(
                    _written_files(out),
                    names,
                    "the edit must not change which files are written",
                )
                for name in names:
                    with self.subTest(output=name):
                        produced = (out / name).read_text()
                        if carried and name.startswith("body-"):
                            self.assertEqual(
                                produced.count(carried), 1, f"{name}: carried once"
                            )
                            produced = produced.replace(carried, "", 1)
                        self.assertEqual(
                            produced,
                            (bare / name).read_text(),
                            f"{name} under the {label} edit",
                        )

                proc = _run_generator(sim, self.PEX_GENERATOR)
                self.assertEqual(
                    proc.returncode,
                    0,
                    f"the PEX generator refused the {label} edit:\n"
                    f"{proc.stdout}{proc.stderr}",
                )
                body = (sim / self.PEX_BODY).read_text()
                if carried:
                    self.assertEqual(
                        body.count(carried), 1, "the PEX body: carried once"
                    )
                    body = body.replace(carried, "", 1)
                self.assertEqual(
                    body,
                    (SIM / self.PEX_BODY).read_text(),
                    f"the PEX body under the {label} edit",
                )
                for tier in ("nominal", "stretch"):
                    rel = f"{self.PEX}/request-{tier}.json"
                    self.assertEqual(
                        (sim / rel).read_bytes(), (SIM / rel).read_bytes(), rel
                    )

    def test_a_lost_or_doubled_card_stops_both_generators_before_they_write(
        self,
    ) -> None:
        """Each of the two includes removed, commented out or doubled: the
        one deck through the PEX generator, then through the attribution
        CLI.

        Both generators must refuse, each naming the card it could not find
        exactly once. The PEX generator runs first, from a tree that stages
        it alone from the registry and holds no attribution input, and
        writes neither a request nor its body. The attribution inputs are
        then added beside that same edited deck, and the attribution CLI,
        run against it, writes nothing at all: reading the deck after it had
        written its derived poly DUT would leave that behind on a refusal,
        and on a commented-out card it would write all nine files with the
        replacement made inside the comment, leaving the controls without
        that active card.
        """
        for include in self.SOURCE_INCLUDES:
            for replacement in ("", f"* {include}\n", f"{include}\n{include}\n"):
                with self.subTest(include=include, replacement=replacement):
                    root, sim = self._sandbox()
                    deck = sim / self.DECK
                    text = deck.read_text()
                    self.assertEqual(text.count(include + "\n"), 1, include)
                    deck.write_text(text.replace(include + "\n", replacement))
                    pex = _run_generator(sim, self.PEX_GENERATOR)
                    _mirror_attribution(root)
                    out = root / "attribution-out"
                    attribution = _run_attribution(root, out)
                    for generator, proc in (
                        (self.PEX_GENERATOR, pex),
                        (self.ATTRIBUTION, attribution),
                    ):
                        self.assertNotEqual(
                            proc.returncode,
                            0,
                            f"{generator} accepted a deck it must refuse:\n"
                            f"{proc.stdout}{proc.stderr}",
                        )
                        self.assertIn(include, proc.stderr)
                    self.assertEqual(
                        _written_requests(sim, self.PEX),
                        [],
                        "a refused PEX generator must write nothing",
                    )
                    self.assertFalse(
                        (sim / self.PEX_BODY).exists(),
                        "a refused PEX generator must write no body",
                    )
                    self.assertEqual(
                        _written_files(out),
                        [],
                        "a refused attribution generator must write nothing, "
                        "its derived DUT included",
                    )


class UnshardedDriveRequestsFollowTheHarnessGrid(unittest.TestCase):
    """The fixed-grid callers do not compute the unsharded grid.

    ``test_pex_requests_carry_the_unsharded_matrix`` and
    ``test_corner_axes_partition_the_60_point_grid_exactly_once`` compare the
    committed requests with typed-out axes, and the byte comparison compares
    them with their generators -- neither can tell a generator that *reads*
    the harness grid from one that restates it. The PEX and post-layout
    generators read the grid through ``harness/klt_drive.py``, and
    ``DefaultProcessSetHasOneDefinition`` edits the sandbox harness grid on
    every axis, in the one sandbox that runs all seven generators, and reads
    the unsharded requests' three axes back off that run. What stays here is
    the other side of that import: the item-5 shards and the attribution
    controls take the schematic request builder from the same module, and
    must not compute a grid they do not use.
    """

    def test_the_fixed_grid_callers_do_not_compute_the_unsharded_grid(self) -> None:
        """The item-5 shards and attribution controls stand on their own grid.

        Importing ``harness.klt_drive`` for the schematic request builder must
        not evaluate the opt-in stretch points: with no ``extra_v`` the list is
        empty, and a grid computed at import would fail both fixed-grid
        generators before they wrote anything. Only the item-5 generator is
        staged from ``SCRIPTS``: the two CLIs need no sibling script.
        """
        tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(tmpdir.cleanup)
        root = pathlib.Path(tmpdir.name)
        item5 = (CORE_KLT / "gen_requests.py").relative_to(SIM).as_posix()
        # The attribution generator reaches the repo root (its layout module,
        # the schematic and the extracts) from its own location: mirror that.
        _mirror_generators(root / "sim", (item5,))
        tmp = _mirror_attribution(root)
        klt = tmp / CORE_KLT.relative_to(SIM)

        corners = tmp / "harness" / "corners.py"
        corners.write_text(
            corners.read_text()
            + "\nimport dataclasses\n"
            "\nDEFAULT_RAILS = tuple("
            "dataclasses.replace(rail, extra_v=()) for rail in DEFAULT_RAILS)\n"
        )

        out = root / "attribution-out"
        item5 = klt / "gen_requests.py"
        with self.subTest(generator=item5.name):
            proc = subprocess.run(
                [sys.executable, str(item5)], capture_output=True, text=True, cwd=root
            )
            self.assertEqual(
                proc.returncode,
                0,
                f"{item5} failed:\n{proc.stdout}\n{proc.stderr}",
            )
        with self.subTest(generator=ATTRIBUTION_SCRIPT):
            proc = _run_attribution(root, out)
            self.assertEqual(
                proc.returncode,
                0,
                f"{ATTRIBUTION_SCRIPT} failed:\n{proc.stdout}\n{proc.stderr}",
            )
        self.assertEqual(len(list(klt.glob("request-*.json"))), 7)
        self.assertEqual(len(list(out.glob("request-*.json"))), 4)


class DefaultProcessSetHasOneDefinition(unittest.TestCase):
    """The `klt sim` requests' default process set is the harness's own.

    Editing the sandbox *contents* of ``CORNER_SETS["mos"]`` cannot tell a
    generator that reads ``corners.DEFAULT_CORNER_SET`` from one indexing a
    ``"mos"`` literal of its own: both land on the same entry, and a
    ``klt_request.py`` carrying such a literal beside the harness's
    ``DEFAULT_CORNER_SET`` would stay on the five MOS corners after the
    harness default flipped to ``full``. This edits the *key* instead -- the
    one change that tells the two apart, with ``mos`` itself left exactly as
    committed -- and appends the temperature and rail edits, so that one
    regeneration classifies every tracked request: one that takes the
    default follows it, one that names its corners does not move, and the
    unsharded drive requests -- the PEX pair, both post-layout facets and the
    oxide-safety facet, which read the whole grid through
    ``harness/klt_drive.py`` -- carry the edited temperature and supply axes
    as well.
    """

    # ``corners.CORNER_SETS["full"]``, typed out on purpose: the expected axis
    # must not be read off the very sandbox under test.
    FULL = ["tt", "ff", "ss", "fs", "sf", "res_ff", "res_ss", "bjt_ff", "bjt_ss"]
    # One more temperature than the committed default, between two of its own.
    TEMPERATURES = [-40.0, 27.0, 85.0, 125.0]

    # The generator directories, relative to sim/, whose requests name their
    # corners and must not move: the item-5 schematic shards, whose builder
    # (``harness.klt_drive.schematic_request``) the attribution point builds
    # on with its own selection, and the guaranteed-off probe, which names
    # its one process and temperature (issue #1196). Their committed bytes
    # are the expectation. Everything else takes the default -- the PEX
    # generator nested under the same klt/ since #731, and the oxide-safety
    # generator since #755 moved it onto ``klt_drive``.
    NAMES_ITS_CORNERS = frozenset(
        {
            "gate-driver-core-drive-with-uvlo/klt",
            "gate-driver-core-uvlo-guaranteed-off/klt",
        }
    )
    # These controls and sweeps pin process and temperature independently
    # of the harness default used by the surrounding studies. A value is the
    # one temperature, or the few, the request names.
    FIXED_POINTS = {
        "uvlo-reference-study/klt/request-startup-deadinit-2v0-nokick.json": (
            ["tt"],
            27.0,
        ),
        # The 1k-flavour candidate's control (issue #1234): the committed
        # control with the deck swapped, its single point included.
        "uvlo-reference-study/klt/request-startup-pdk-r-1k-deadinit-2v0-nokick.json": (
            ["tt"],
            27.0,
        ),
        # The resized-mirror variant's control (issue #1219), the same.
        "uvlo-reference-study/klt/request-startup-pdk-r-bigmirror-deadinit-2v0-nokick.json": (
            ["tt"],
            27.0,
        ),
        "uvlo-reference-study/klt/request-bandgap-pdk-r-mirror.json": (
            ["ss"],
            -40.0,
        ),
        "gate-driver-core-drive-with-uvlo-postlayout/klt/challenge5/"
        "request-challenge5-rc-crossings.json": (["sf", "tt"], 27.0),
        "input-pulldown-study/klt/request-hi-disc-tradeoff.json": (["tt"], 27.0),
        "input-pulldown-study/klt/request-cin-sensitivity.json": (["tt"], 27.0),
        "input-transfer-characteristic/klt/request-hysteresis-typical.json": (
            ["tt"],
            27.0,
        ),
        "gate-driver-logic-rail/klt/request-absent-fast.json": (["tt"], 27.0),
        "gate-driver-logic-rail/klt/request-absent-slow.json": (["tt"], 27.0),
        "gate-driver-logic-rail/klt/request-open.json": (["tt"], 27.0),
        # The rail-history rate controls and extracted leg (issue #1227) run
        # at slow/slow alone; their grid requests follow the default.
        "gate-driver-core-drive-with-uvlo/klt/rail-history/request-slow-from-zero.json": (
            ["ss"],
            [-40.0, 27.0],
        ),
        "gate-driver-core-drive-with-uvlo/klt/rail-history/request-slow-from-stretch.json": (
            ["ss"],
            [-40.0, 27.0],
        ),
        "gate-driver-core-drive-with-uvlo/klt/rail-history/"
        "request-extracted-from-zero-ss-27c-low.json": (["ss"], 27.0),
        "gate-driver-core-drive-with-uvlo/klt/rail-history/"
        "request-extracted-from-zero-ss-27c-mid.json": (["ss"], 27.0),
        "gate-driver-core-drive-with-uvlo/klt/rail-history/"
        "request-extracted-from-zero-ss-m40c-mid.json": (["ss"], -40.0),
        "gate-driver-core-drive-with-uvlo/klt/rail-history/"
        "request-extracted-from-zero-ss-m40c-high.json": (["ss"], -40.0),
        "gate-driver-core-drive-with-uvlo/klt/rail-history/"
        "request-extracted-from-stretch-ss-27c-low.json": (["ss"], 27.0),
        "gate-driver-core-drive-with-uvlo/klt/rail-history/"
        "request-extracted-from-stretch-ss-27c-mid.json": (["ss"], 27.0),
        "gate-driver-core-drive-with-uvlo/klt/rail-history/"
        "request-extracted-from-stretch-ss-m40c-mid.json": (["ss"], -40.0),
        "gate-driver-core-drive-with-uvlo/klt/rail-history/"
        "request-extracted-from-stretch-ss-m40c-high.json": (["ss"], -40.0),
        "gate-driver-core-drive-with-uvlo/klt/rail-history/"
        "request-extracted-slow-from-zero-ss-27c-low.json": (["ss"], 27.0),
        "gate-driver-core-drive-with-uvlo/klt/rail-history/"
        "request-extracted-slow-from-zero-ss-m40c-mid.json": (["ss"], -40.0),
    }
    # The generator directories, relative to sim/, whose every request takes
    # the harness grid through ``harness/klt_drive.py``: the PEX pair, both
    # post-layout facets' nominal and stretch tiers, and the oxide-safety
    # facet. Their requests carry the nine processes above beside the edited
    # temperatures and, per tier, the rail points below.
    GRID_DIRECTORIES = frozenset({
        "gate-driver-core-drive-with-uvlo/klt/pex",
        "gate-driver-core-drive-postlayout/klt",
        "gate-driver-core-drive-with-uvlo-postlayout/klt",
        "level-shifter-oxide-safety-postlayout/klt",
        "gate-driver-package-inductance/klt",
    })
    # The one of those whose checks are tier-independent, so each of its
    # requests carries the whole grid -- the nominal and the stretch rail
    # points together -- rather than one tier per file.
    WHOLE_GRID = frozenset({"level-shifter-oxide-safety-postlayout/klt"})
    # The rail arrays of each tier under the edited rails: +/-5 % around each
    # nominal; the two opt-in ``vdrv`` stretch points with ``vlogic`` held at
    # its nominal; and, for the oxide-safety requests, the two concatenated
    # per rail, nominal first.
    SUPPLY_V = {
        "nominal": {
            "vsup_logic": [3.135, 3.3, 3.465],
            "vsup_drv": [4.75, 5.0, 5.25],
        },
        "stretch": {"vsup_logic": [3.3, 3.3], "vsup_drv": [6.0, 6.6]},
        "whole": {
            "vsup_logic": [3.135, 3.3, 3.465, 3.3, 3.3],
            "vsup_drv": [4.75, 5.0, 5.25, 6.0, 6.6],
        },
    }

    def _regenerate_under_full(self) -> pathlib.Path:
        """Regenerate under the edited harness grid; return the sandbox.

        The sandbox mirrors ``sim/`` with the default corner set ``full``,
        the default temperatures ``TEMPERATURES``, and the rails rebuilt on a
        +/-5 % tolerance with a second opt-in ``vdrv`` stretch point. The
        rails are rebuilt rather than the tolerance alone overridden: the
        module's own ``DEFAULT_RAILS`` bound the committed tolerance where it
        was defined, so the override would not reach them otherwise.
        """
        tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(tmpdir.cleanup)
        tmp = pathlib.Path(tmpdir.name)
        _mirror_generators(tmp)

        corners = tmp / "harness" / "corners.py"
        corners.write_text(
            corners.read_text()
            + '\nDEFAULT_CORNER_SET = "full"\n'
            f"\nDEFAULT_TEMPERATURES_C = {tuple(self.TEMPERATURES)!r}\n"
            "\nDEFAULT_SUPPLY_TOLERANCE = 0.05\n"
            "\nDEFAULT_RAILS = (\n"
            '    Rail("vlogic", 3.3, DEFAULT_SUPPLY_TOLERANCE),\n'
            '    Rail("vdrv", 5.0, DEFAULT_SUPPLY_TOLERANCE, extra_v=(6.0, 6.6)),\n'
            ")\n"
        )

        tracked = _tracked_requests()
        for script in SCRIPTS:
            proc = _run_generator(tmp, script)
            self.assertEqual(
                proc.returncode,
                0,
                f"{script} failed to run under the edited harness grid:\n"
                f"{proc.stdout}\n{proc.stderr}",
            )
        written = _written_requests(tmp)
        self.assertEqual(written, sorted(rel for files in tracked.values() for rel in files))
        return tmp

    @staticmethod
    def _process_names(path: pathlib.Path) -> list[str]:
        request = json.loads(path.read_text())
        return [entry["name"] for entry in request["corners"]["process"]]

    def _assert_grid_axes(self, tmp: pathlib.Path, rel: str) -> None:
        """Hold one unsharded request's temperature and supply axes to the edit.

        The tier is per file for the PEX and post-layout requests --
        ``stretch`` where the file name says so, ``nominal`` otherwise -- and
        the two concatenated, nominal first, for the oxide-safety requests,
        whose checks are tier-independent.
        """
        if pathlib.Path(rel).parent.as_posix() in self.WHOLE_GRID:
            tier = "whole"
        else:
            name = pathlib.Path(rel).name
            tier = "stretch" if "request-stretch" in name else "nominal"
        axes = json.loads((tmp / rel).read_text())["corners"]
        self.assertEqual(
            axes["temperature_c"],
            self.TEMPERATURES,
            f"{rel} takes the harness default temperatures and must follow "
            "corners.DEFAULT_TEMPERATURES_C, but did not",
        )
        self.assertEqual(
            axes["supply_v"],
            self.SUPPLY_V[tier],
            f"{rel} takes the harness rails and must follow corners.DEFAULT_RAILS "
            f"at the {tier} tier, but did not",
        )

    def test_a_default_key_edit_moves_exactly_the_requests_that_take_it(self) -> None:
        """One regeneration under the edited harness grid
        classifies every request.

        Each tracked request is read back off the one sandbox in one of three
        groups, each under its own ``subTest``: a request that takes the
        default carries the nine ``full`` processes, and a request of one of
        the four unsharded generators also the edited temperatures and the
        rail points of its tier; a schematic shard that names its corners
        keeps its committed bytes; and the requests in FIXED_POINTS keep
        their named processes and temperature or temperatures.
        """
        tmp = self._regenerate_under_full()
        moved = [
            rel
            for files in _tracked_requests().values()
            for rel in files
            if pathlib.Path(rel).parent.as_posix() not in self.NAMES_ITS_CORNERS
            and rel not in self.FIXED_POINTS
        ]
        self.assertTrue(moved)
        grid = set()
        for rel in moved:
            with self.subTest(request=rel):
                self.assertEqual(
                    self._process_names(tmp / rel),
                    self.FULL,
                    f"{rel} takes the harness default process set and must follow "
                    "corners.DEFAULT_CORNER_SET, but did not",
                )
                directory = pathlib.Path(rel).parent.as_posix()
                if directory in self.GRID_DIRECTORIES:
                    grid.add(directory)
                    self._assert_grid_axes(tmp, rel)
        self.assertEqual(
            grid,
            self.GRID_DIRECTORIES,
            "every unsharded generator directory must own a tracked request read "
            "back under the edited grid",
        )
        kept = [
            rel
            for files in _tracked_requests().values()
            for rel in files
            if pathlib.Path(rel).parent.as_posix() in self.NAMES_ITS_CORNERS
        ]
        self.assertTrue(kept)
        for rel in kept:
            with self.subTest(request=rel):
                self.assertEqual(
                    (tmp / rel).read_bytes(),
                    (SIM / rel).read_bytes(),
                    f"{rel} names its own corners and must not follow the harness "
                    "default, but changed under it",
                )
        for rel, (processes, temperature) in self.FIXED_POINTS.items():
            with self.subTest(request=rel):
                axes = json.loads((tmp / rel).read_text())["corners"]
                self.assertEqual(
                    [entry["name"] for entry in axes["process"]], processes
                )
                self.assertEqual(
                    axes["temperature_c"],
                    [temperature] if isinstance(temperature, float) else temperature,
                )

    def test_the_mirror_diagnostic_keeps_ss_when_the_default_omits_it(self) -> None:
        """The diagnostic names its process rather than filtering the default.

        ``full`` contains ``ss``, so only a default without it can tell the
        two apart. The ordinary budget request follows the same edit.
        """

        def default_to_tt(tmp: pathlib.Path) -> None:
            corners = tmp / "harness" / "corners.py"
            corners.write_text(corners.read_text() + '\nDEFAULT_CORNER_SET = "tt"\n')

        tmp = _run_in_sandbox(
            self, "uvlo-reference-study/klt/gen_startup_requests.py", default_to_tt
        )
        klt = tmp / "uvlo-reference-study" / "klt"
        self.assertEqual(
            self._process_names(klt / "request-bandgap-pdk-r-budget.json"), ["tt"]
        )
        mirror = json.loads((klt / "request-bandgap-pdk-r-mirror.json").read_text())
        committed = json.loads(
            (SIM / "uvlo-reference-study/klt/request-bandgap-pdk-r-mirror.json")
            .read_text()
        )
        # Process sections, temperature and all seven mirror points.
        self.assertEqual(mirror["corners"], committed["corners"])
        self.assertEqual(len(mirror["corners"]["params"]["mirror_delta"]), 7)


class DriveGeneratorsShareTheHarnessResolver(EditedManifestSandbox):
    """Both drive paths resolve bounds with the harness's one function.

    ``PostlayoutDriveRequestsMatchTheirManifests`` restates the inheritance
    rule on purpose, as an oracle for the committed bytes. This pins the
    structure behind it: the schematic and the post-layout drive builders --
    both ``harness/klt_drive.py``'s -- and ``report.evaluate_checks``, which
    judges the local evidence, each take a check's bound from
    ``harness.testbench.effective_limits``, so one edit to the rule moves a
    request and its record together.

    Verified by output, not by import identity: a check that the bound
    objects *are* the resolver's own fails a consumer reaching the same
    function through the ``testbench`` module -- grading the same numbers --
    on an attribute error, and never runs a call site. The sandbox copy of
    ``harness/testbench.py``
    gets its resolver wrapped, its edit appended to a mirrored module the
    way the transient-argument and sweep-axis edits are: ``WRAPPER``
    resolves the manifests' nominal ``COMMITTED_FLOOR_A`` source-current
    floor to ``MOVED_FLOOR_A``. The three drive CLIs run in that sandbox --
    the schematic one, and each post-layout bench's -- and the
    ``ipeak_source_a`` floor is read back off the three nominal requests in
    ``REQUESTS``, the ones no decision record overrides (DR-0020 lowers
    ``request-nominal-ss-cold-low.json``'s). Then ``EVALUATOR`` runs
    ``report.evaluate_checks`` from the same sandbox in a fresh process on
    one nominal result measured at ``MEASURED_A`` -- between the two floors,
    so it clears the committed one and misses the wrapped one -- graded by
    the plain drive bench's manifest, and its failures are read back. A
    path that re-types the rule, or reads it from a module of its own,
    leaves its floor at 0.5 A or its verdict empty and fails here; how a
    path imports the resolver is no concern of this test. The resolver's own
    contract stays with ``test_harness_checks.py``'s ``EffectiveLimitsTests``.

    The sandbox stages those three generators alone -- the keys of
    ``REQUESTS``, the tuple the test launches -- rather than all seven
    registered: an unavailable UVLO startup script, which no drive CLI
    reads, would otherwise fail this test at setup before any of the three
    ran.
    """

    SCHEMATIC = "gate-driver-core-drive-with-uvlo"
    DRIVE = "gate-driver-core-drive-postlayout"
    UVLO = "gate-driver-core-drive-with-uvlo-postlayout"
    REQUESTS = {
        f"{SCHEMATIC}/klt/gen_requests.py": f"{SCHEMATIC}/klt/request-nominal-main.json",
        f"{DRIVE}/klt/gen_requests.py": f"{DRIVE}/klt/request-nominal.json",
        f"{UVLO}/klt/gen_requests.py": f"{UVLO}/klt/request-nominal.json",
    }
    COMMITTED_FLOOR_A = 0.5
    MOVED_FLOOR_A = 0.625
    MEASURED_A = 0.6
    WRAPPER = f"""
_committed = effective_limits


def effective_limits(check, stretch):
    limits = _committed(check, stretch)
    if not stretch and limits.get("min") == {COMMITTED_FLOOR_A!r}:
        limits["min"] = {MOVED_FLOOR_A!r}
    return limits
"""
    EVALUATOR = """
import json
import pathlib
import sys

sim = pathlib.Path(sys.argv[1]).resolve()
sys.path.insert(0, str(sim))
from harness import report
from harness.corners import CORNERS, PvtPoint, Rail
from harness.runner import PointResult

manifest = json.loads((sim / sys.argv[2] / "testbench" / "tb.json").read_text())
point = PvtPoint(
    corner=CORNERS["tt"], temp_c=27.0, supplies={"vlogic": 3.3, "vdrv": 5.0}
)
measured = PointResult(
    point=point,
    status="ok",
    measurements={"ipeak_source_a": float(sys.argv[3])},
)
rails = (Rail("vlogic", 3.3, 0.10), Rail("vdrv", 5.0, 0.10, extra_v=(6.0,)))
print(json.dumps(report.evaluate_checks(
    {"ipeak_source_a": manifest["checks"]["ipeak_source_a"]}, [measured], {}, rails)))
"""

    def _wrap_resolver(self, sim: pathlib.Path) -> None:
        """Give the sandbox's resolver module its temporary input."""
        testbench = sim / "harness" / "testbench.py"
        testbench.write_text(testbench.read_text() + self.WRAPPER)

    def _floor(self, sim: pathlib.Path, request: str):
        """The ``ipeak_source_a`` limits of the sandbox ``request``."""
        rows = {
            row["name"]: row
            for row in json.loads((sim / request).read_text())["measurements"]
        }
        return rows["ipeak_source_a"].get("limits")

    def _verdict(self, sim: pathlib.Path, slug: str) -> list[dict]:
        """The local evaluator's failures on the nominal point."""
        proc = subprocess.run(
            [
                sys.executable,
                "-c",
                self.EVALUATOR,
                str(sim),
                slug,
                str(self.MEASURED_A),
            ],
            capture_output=True,
            text=True,
            check=False,
            cwd=sim,
        )
        self.assertEqual(
            proc.returncode,
            0,
            "report.evaluate_checks failed to run in the sandbox:\n"
            f"{proc.stdout}{proc.stderr}",
        )
        return json.loads(proc.stdout)

    def test_the_resolved_floor_reaches_each_drive_request_and_the_local_verdict(
        self,
    ) -> None:
        _, sim = self._sandbox(scripts=self.REQUESTS)
        self._wrap_resolver(sim)
        for script in self.REQUESTS:
            self._generate_ok(sim, script)
        for request in self.REQUESTS.values():
            with self.subTest(request=request):
                self.assertEqual(
                    self._floor(sim, request), {"min": self.MOVED_FLOOR_A}
                )
        with self.subTest(consumer="report.evaluate_checks"):
            self.assertEqual(
                self._verdict(sim, self.DRIVE),
                [
                    {
                        "measurement": "ipeak_source_a",
                        "kind": "min",
                        "bound": "nominal",
                        "limit": self.MOVED_FLOOR_A,
                        "value": self.MEASURED_A,
                        "at": "tt_27c_vlogic3p30v-vdrv5p00v",
                    }
                ],
            )


class OxideTransientEdit:
    """The oxide-safety manifest's transient edit, one definition for
    the classes that apply it.

    ``_lengthen`` uses ``_restated`` to find the manifest's ``COMMITTED``
    command exactly once and extend its stop time from 200 ns to 250 ns.
    ``_wave`` reads the step the edit moves back off a request; ``SLUG``,
    ``GENERATOR`` and ``KLT`` name the generator whose manifest carries the
    line. ``GeneratorsRejectMalformedTransientCommands`` restates the
    manifest from here, and ``OxideSafetyRequestsFollowTheManifestMeasCards``
    applies the edit in its combined run, reading the shared parser's
    reach off the same run. A fixture, not a test: no ``test_*`` method is
    defined here.
    """

    SLUG = "level-shifter-oxide-safety-postlayout"
    GENERATOR = f"{SLUG}/klt/gen_requests.py"
    KLT = f"{SLUG}/klt"
    COMMITTED = "tran 20p 200n"

    @staticmethod
    def _wave(request: dict) -> dict:
        """The request's one `wave` step."""
        return request["analysis_steps"][0]

    def _lengthen(self, tb) -> None:
        """The edit: the sweep's stop time, 200 ns -> 250 ns."""
        self._restated(tb, self.COMMITTED, ["tran 20p 250n"])


class GeneratorsRejectMalformedTransientCommands(EditedManifestSandbox):
    """Each drive and oxide-safety CLI requires one tran command with arguments."""

    def test_generation_refuses_a_missing_bare_or_double_tran_command(self) -> None:
        """Each CLI refuses the three malformed commands, writing nothing.

        The attribution CLI builds its controls on the schematic manifest
        too, so the bare ``tran`` command refused there is offered to it as
        well: in the tree the item-5 and PEX CLIs have just refused in, the
        attribution inputs added and the CLI run into a fresh output
        directory (``_attribution_refuses``). Each sandbox stages the
        facet's generators alone, the tuple the case launches.
        """
        drive = DriveTransientEdit
        oxide = OxideTransientEdit
        facets = [
            (slug, drive.COMMITTED, scripts)
            for slug, scripts in drive.GENERATORS.items()
        ]
        facets.append((oxide.SLUG, oxide.COMMITTED, (oxide.GENERATOR,)))

        for slug, command, scripts in facets:
            for case, lines in (
                ("missing", []),
                ("bare", ["tran"]),
                ("duplicate", [command, command]),
            ):
                with self.subTest(facet=slug, case=case):
                    edit = partial(self._restated, command=command, lines=lines)
                    root, sim = self._sandbox((slug, edit), scripts=scripts)
                    for script in scripts:
                        with self.subTest(script=script):
                            proc = _run_generator(sim, script)
                            self.assertNotEqual(
                                proc.returncode, 0, f"{proc.stdout}\n{proc.stderr}"
                            )
                            self.assertIn("tran", proc.stderr)
                            self.assertEqual(
                                _written_requests(sim),
                                [],
                                "a refused generator must write nothing",
                            )
                    if case == "bare" and slug == drive.SCHEMATIC:
                        with self.subTest(generator="gen_attribution_requests.py"):
                            self._attribution_refuses(
                                root, "tran", "a bare tran command"
                            )


class DriveRequestsFollowTheManifestUvloProbes(
    DriveTransientEdit, EditedManifestSandbox
):
    """The drive requests sample UVLO where their manifest samples.

    The classes above read every bound, sweep axis and transient command of
    a drive request back to its manifest. The UVLO probes -- the rows every
    with-uvlo request reports under the fixed names ``uvlo_lockout_at_in_high``
    and friends -- take their ``FIND`` commands through the ``meas tran``
    lines ``measure`` aliases the probes to in each with-uvlo manifest, the
    lines the harness renders into every local deck: ``uvlo_probes`` reads
    each probe's command through its manifest alias, so a manifest's sample
    time cannot move and leave the requests reporting the same names for a
    different instant of the input pulse. These tests edit a sandbox sample
    time, regenerate, and read the probes back off the requests. The four
    attribution controls take that edit and ``DriveTransientEdit``'s
    transient edit through the one CLI run; the seventeen drive requests
    take both through the one sandbox and the four generator runs as well,
    each read back for its ``analysis`` and its probes on its own, and the
    schematic manifest's source-current bounds are tightened in that
    sandbox too, each read back for its graded rows as well. The class
    stands on ``DriveTransientEdit`` for that edit and for the facets'
    names.

    The same run reads the shared transient parser's reach off each of the
    17 requests, as ``OxideSafetyRequestsFollowTheManifestMeasCards`` does
    for the oxide-safety pair. Calling the two builders in process under a
    patched ``transient_analysis``, holding them to an exact call list and
    reading the patch back off what they returned, left the writer that
    serializes a builder's result and every emitted request outside it, so
    a writer that assembled the same ``analysis`` off the manifest without
    the parser passed every test. The sandbox's ``harness/klt_drive.py``
    instead wraps the real parser to add ``PARSER_MARK`` to the
    ``analysis`` it returns, and each request's ``analysis`` must be
    ``WRAPPED``: the moved command under that field. A harmless ``let``
    grading command stands first in each edited manifest, where the
    committed ones carry the ``tran`` command first, so the output still
    shows the local grading lines staying out of the ``analysis``.
    """

    #: The test-only field the sandbox's parser wrapper adds to the
    #: ``analysis`` it returns, and the ``analysis`` every request carries
    #: in the combined run: the edited manifests supply the kind and the
    #: stop time, the wrapper its mark.
    PARSER_MARK = "_test_shared_parser"
    WRAPPED = {**DriveTransientEdit.MOVED, PARSER_MARK: True}
    #: A grading line the local harness renders into every deck and a
    #: request leaves out of ``analysis``. It is put first in each edited
    #: manifest, ahead of the ``tran`` command the committed manifests
    #: carry first, so a request that took its command from the manifest's
    #: first line shows it.
    GRADING = "let grading_stays_local = 1"
    #: Each bench's probes as its requests carry them -- (fleet measurement
    #: name, probed node) -- typed out on purpose: the expectation must not
    #: be read off the generator or the manifest under test. The schematic
    #: bench reports lockout on the hierarchical node and OUT; the extracted
    #: bench all three, its lockout node the flat one.
    SCHEMATIC_PROBES = (
        ("uvlo_lockout_at_in_high", "x3.lockout"),
        ("uvlo_vout_at_in_high_v", "OUT"),
    )
    EXTRACTED_PROBES = (
        ("uvlo_lockout_at_in_high", "x3_lockout"),
        ("uvlo_vout_at_in_high_v", "OUT"),
        ("uvlo_vdrv_at_in_high_v", "VDD_DRV"),
    )
    #: What the shared filter leaves of the schematic rows for the PEX pair
    #: and the attribution controls: the hierarchical lockout probe is
    #: dropped, OUT stays.
    FLAT_PROBES = SCHEMATIC_PROBES[1:]
    #: The sample times the edits move each manifest's probes to.
    SCHEMATIC_AT = "225n"
    EXTRACTED_AT = "250n"
    #: The ``ipeak_source_a`` limits a schematic request carries under the
    #: edit at its tier, and the one shard whose ratified floor stays
    #: beneath the new ceiling -- typed out on purpose like the probes, so
    #: the expectation is read neither off the manifest under test nor off
    #: the generator. DR-0020 keeps the 0.45 A floor of the ss / -40 C
    #: low-line shard; DR-0016's 0.85 A sink floor on the hot slow stretch
    #: shard is no part of the edit, the sink row being untouched, and stays
    #: the committed one.
    TIGHTENED_SOURCE = {
        "nominal": {"min": 0.6, "max": 2.0},
        "stretch": {"min": 1.1, "max": 2.0},
    }
    DR_0020_SHARD = "request-nominal-ss-cold-low.json"
    DR_0020_SOURCE = {"min": 0.45, "max": 2.0}

    def _resample(self, tb, at: str) -> None:
        """The edit: the three probe commands' sample time -> ``at``.

        Only the ``meas tran`` FIND lines move; the ``tran`` command, the
        timing rows and the ``measure`` aliases stay as committed. A probe
        card is found and rewritten by its tokens, the way ``meas_card``
        reads them: the ``FIND`` kind without regard to case, the ``AT=``
        argument whatever its value, and whatever whitespace separates the
        tokens. Matching the committed spelling instead would let a
        respelled manifest -- ``fInD``, a tab before ``At=`` -- leave every
        generated request byte-identical while both probe tests fail here,
        at the card count.
        """

        def is_probe(command):
            tokens = command.split()
            return (
                [token.lower() for token in tokens[:2]] == ["meas", "tran"]
                and len(tokens) > 3
                and tokens[3].lower() == "find"
            )

        def resampled(command):
            tokens = command.split()
            ats = [
                index
                for index, token in enumerate(tokens[5:], start=5)
                if token.lower().startswith("at=")
            ]
            self.assertEqual(len(ats), 1, f"{command!r}: one AT= argument")
            tokens[ats[0]] = f"AT={at}"
            return " ".join(tokens)

        probes = [command for command in tb["analyses"] if is_probe(command)]
        self.assertEqual(len(probes), 3)
        tb["analyses"] = [
            resampled(command) if is_probe(command) else command
            for command in tb["analyses"]
        ]

    def _schematic_sample(self, tb) -> None:
        """The schematic edit: the probes' sample time, 200 ns -> 225 ns."""
        self._resample(tb, self.SCHEMATIC_AT)

    def _extracted_sample(self, tb) -> None:
        """The extracted edit: the probes' sample time, 200 ns -> 250 ns."""
        self._resample(tb, self.EXTRACTED_AT)

    def _tighten(self, tb) -> None:
        """The edit: the source-current floor raised at both tiers and a
        ceiling added -- 0.5 A -> 0.6 A nominal, 1.0 A -> 1.1 A stretch,
        2.0 A at both. Only ``checks`` move: the ``analyses`` lines the
        other two edits rewrite stay as committed. The ceiling applies on
        the DR-0020 shard too, under its own floor."""
        tb["checks"]["ipeak_source_a"].update(min=0.6, max=2.0, stretch={"min": 1.1})

    def _grade(self, tb) -> None:
        """The edit: a harmless ``let`` grading command first in ``analyses``.

        No request may show it: a request carries the simulation alone, and
        the ``let`` / ``meas`` lines that grade the local sweep stay with the
        local harness. Standing ahead of the ``tran`` command, it is what a
        request assembling its ``analysis`` off the manifest's first line
        would run.
        """
        tb["analyses"].insert(0, self.GRADING)

    @classmethod
    def _wrap_parser(cls, sim: pathlib.Path) -> None:
        """Wrap ``transient_analysis`` in the sandbox's ``harness/klt_drive.py``.

        The wrapper calls the real parser and adds ``PARSER_MARK`` to the
        ``analysis`` it returns, so a request whose ``analysis`` carries the
        field took its command through that module's parser -- bound by
        ``from harness.klt_drive import transient_analysis`` or read off the
        module at the call, the wrapper being the name both resolve to once
        the module has run -- and one whose ``analysis`` was assembled off
        the manifest, or anywhere but that function, did not, its bytes
        matching or not.
        """
        klt_drive = sim / "harness" / "klt_drive.py"
        klt_drive.write_text(
            klt_drive.read_text()
            + "\n\n_transient_analysis = transient_analysis\n"
            "\n\n"
            "def transient_analysis(tb):\n"
            "    analysis = _transient_analysis(tb)\n"
            f"    return {{**analysis, {cls.PARSER_MARK!r}: True}}\n"
        )

    @classmethod
    def _probe_rows(cls, probes, at: str) -> dict:
        """The probe rows a request carries when its manifest samples at ``at``."""
        return {
            name: f".meas tran {name} FIND v({node}) AT={at}" for name, node in probes
        }

    @staticmethod
    def _probes(request: dict) -> dict:
        """A request's probe rows: ``{measurement name: spice}``."""
        return {
            m["name"]: m.get("spice")
            for m in request["measurements"]
            if m["name"].startswith("uvlo_")
        }

    @staticmethod
    def _limits(request: dict) -> dict:
        """A request's graded rows: ``{measurement name: limits}``."""
        return {
            m["name"]: m["limits"] for m in request["measurements"] if "limits" in m
        }

    @classmethod
    def _source_limits(cls, rel: str) -> dict:
        """The graded rows the request ``rel`` carries differently under
        the edit: the schematic bench's ``ipeak_source_a`` at its tier,
        DR-0020's shard keeping its ratified floor; none for the post-layout
        benches, whose manifests the sandbox leaves as committed."""
        if not rel.startswith(f"{cls.SCHEMATIC}/"):
            return {}
        name = pathlib.Path(rel).name
        if name == cls.DR_0020_SHARD:
            return {"ipeak_source_a": cls.DR_0020_SOURCE}
        tier = "stretch" if name.startswith("request-stretch") else "nominal"
        return {"ipeak_source_a": cls.TIGHTENED_SOURCE[tier]}

    @classmethod
    def _without_probes(cls, request: dict) -> dict:
        """A request with its probe commands blanked, so two requests that
        differ only in where the probes sample compare equal."""
        return {
            **request,
            "measurements": [
                {**m, "spice": ""} if m["name"].startswith("uvlo_") else m
                for m in request["measurements"]
            ],
        }

    @classmethod
    def _edited(cls, committed: dict, probes: dict, limits: dict) -> dict:
        """A committed request under the three edits: the ``analysis``
        moved and marked, the probe rows carrying ``probes`` and the graded
        rows named in ``limits`` carrying those, so a regenerated request
        that moved anything else compares unequal."""

        def edited(row):
            if row["name"] in probes:
                return {**row, "spice": probes[row["name"]]}
            if row["name"] in limits:
                return {**row, "limits": limits[row["name"]]}
            return row

        return {
            **committed,
            "analysis": cls.WRAPPED,
            "measurements": [edited(m) for m in committed["measurements"]],
        }

    def test_a_longer_command_later_samples_and_tighter_limits_move_every_drive_request(
        self,
    ) -> None:
        """Three edits, three manifests, all 17 requests -- each through the
        shared transient parser.

        One sandbox carries ``DriveTransientEdit``'s lengthening on all three
        manifests -- the stop time, 700 ns -> 800 ns -- this class's
        resampling on the two with-uvlo ones -- the schematic bench's probes
        to 225 ns, the extracted bench's to 250 ns -- and the schematic
        manifest's source-current bounds tightened: the floor 0.5 A -> 0.6 A
        nominal and 1.0 A -> 1.1 A stretch, a 2.0 A ceiling at both tiers.
        The four generators run once. Each of the seven shards, the two PEX
        requests and the eight post-layout requests is read back for its
        ``analysis``, its probes and its graded rows on their own, three
        output fields, and then held whole to its committed document under
        those three edits, so a corner, another bound, an option or the PEX
        pair's host count that moved besides them fails here. The nine
        schematic requests take the tightened ``ipeak_source_a`` row at their
        tier: DR-0020's shard keeps its ratified 0.45 A floor under the
        ceiling, and DR-0016's hot slow stretch shard its 0.85 A sink floor,
        the sink row being no part of the edit. The post-layout benches'
        manifests are not edited, so their graded rows stay the committed
        ones. The PEX pair keeps the flat OUT probe alone, and the plain
        drive facet's manifest carries no probe: there the analysis is the
        only change.

        The sandbox's ``harness/klt_drive.py`` wraps ``transient_analysis``
        -- the real parser, its result given a test-only field -- and a
        harmless ``let`` grading command stands first in each edited
        manifest, ahead of the ``tran`` command. Every request's
        ``analysis`` must be ``WRAPPED``, the moved command under that
        field: one assembled off the manifest without the parser leaves the
        field off, its bytes matching or not, and one that let a grading
        line in shows it here.

        The sandbox stages those four generators alone -- ``GENERATORS``
        flattened into the one tuple the launch loop runs -- not all seven
        registered, so an unavailable UVLO startup script, which none of the
        four reads, cannot fail the run at setup.
        """
        scripts = tuple(
            script for facet in self.GENERATORS.values() for script in facet
        )
        _, sim = self._sandbox(
            (self.SCHEMATIC, self._lengthen),
            (self.SCHEMATIC, self._schematic_sample),
            (self.SCHEMATIC, self._tighten),
            (self.SCHEMATIC, self._grade),
            (self.DRIVE, self._lengthen),
            (self.DRIVE, self._grade),
            (self.UVLO, self._lengthen),
            (self.UVLO, self._extracted_sample),
            (self.UVLO, self._grade),
            scripts=scripts,
        )
        self._wrap_parser(sim)
        for script in scripts:
            self._generate_ok(sim, script)

        shards = f"{self.SCHEMATIC}/klt"
        expected = {
            shards: self._probe_rows(self.SCHEMATIC_PROBES, self.SCHEMATIC_AT),
            f"{shards}/pex": self._probe_rows(self.FLAT_PROBES, self.SCHEMATIC_AT),
            f"{self.UVLO}/klt": self._probe_rows(
                self.EXTRACTED_PROBES, self.EXTRACTED_AT
            ),
            f"{self.DRIVE}/klt": {},
        }
        tracked = _tracked_requests()
        moved = 0
        for directory, probes in expected.items():
            for rel in tracked[directory]:
                moved += 1
                with self.subTest(request=rel):
                    regenerated = json.loads((sim / rel).read_text())
                    committed = json.loads((SIM / rel).read_text())
                    limits = self._source_limits(rel)
                    self.assertEqual(
                        regenerated["analysis"],
                        self.WRAPPED,
                        "the request must take its command through "
                        "harness/klt_drive's transient_analysis, which the "
                        "sandbox wraps to mark the analysis it returns",
                    )
                    self.assertEqual(self._probes(regenerated), probes)
                    self.assertEqual(
                        self._limits(regenerated), {**self._limits(committed), **limits}
                    )
                    # and nothing but the three edits moves
                    self.assertEqual(
                        regenerated, self._edited(committed, probes, limits)
                    )
        # 7 schematic shards + 2 PEX + 4 + 4 post-layout requests
        self.assertEqual(moved, 17)

    def _generate_attribution(
        self, *edits
    ) -> tuple[pathlib.Path, subprocess.CompletedProcess]:
        """The attribution CLI's output directory and its run on the edited
        schematic manifest.

        No registered generator is staged (``scripts=()``): the CLI is the
        sandbox's one launch, and ``_mirror_attribution`` stages the
        schematic bench's manifest, circuit body and switch deck before the
        edits rewrite the manifest, so an unavailable sibling generator,
        which it never runs, cannot fail the setup.
        """
        root, _ = self._sandbox(
            *((self.SCHEMATIC, edit) for edit in edits),
            attribution=True,
            scripts=(),
        )
        out = root / "attribution-out"
        return out, _run_attribution(root, out)

    def test_the_attribution_controls_follow_the_schematic_manifest(self) -> None:
        """The four controls stand on the schematic bench's request builder.

        Both manifest edits reach them through the one CLI run: the sweep
        lengthened to 800 ns and the probes resampled to 225 ns, on disjoint
        ``analyses`` lines. Through the shared filter they keep one probe --
        OUT, never the hierarchical lockout node -- and it must follow the
        schematic manifest the way the PEX pair's does. The stop time and
        the probe command are output fields of their own, so each is read
        back on its own for every leg, beside the comparisons the two edits
        share with the committed PEX control.
        """
        out, proc = self._generate_attribution(self._lengthen, self._schematic_sample)
        self.assertEqual(
            proc.returncode,
            0,
            f"gen_attribution_requests.py failed:\n{proc.stdout}{proc.stderr}",
        )
        self.assertEqual(len(list(out.glob("request-*.json"))), 4)
        # the envelope and every graded row are the committed PEX control's;
        # the corner is the controls' own ss / 27 C stretch point
        stretch = json.loads((CORE_KLT / "pex/request-stretch.json").read_text())
        expected = self._probe_rows(self.FLAT_PROBES, self.SCHEMATIC_AT)
        for leg in "abcd":
            with self.subTest(leg=leg):
                req = json.loads((out / f"request-{leg}.json").read_text())
                self.assertEqual(req["analysis"], self.MOVED)
                self.assertEqual(self._probes(req), expected)
                self.assertEqual(
                    self._without_probes(req)["measurements"],
                    self._without_probes(stretch)["measurements"],
                )
                for key in ("engine", "models", "options"):
                    self.assertEqual(req[key], stretch[key], key)
                self.assertEqual(
                    req["corners"],
                    {
                        "process": [
                            entry
                            for entry in stretch["corners"]["process"]
                            if entry["name"] == "ss"
                        ],
                        "temperature_c": [27.0],
                        "supply_v": stretch["corners"]["supply_v"],
                    },
                )

    def test_generation_refuses_a_probe_without_exactly_one_find_command(
        self,
    ) -> None:
        """No, two, or not a FIND ``meas tran`` command behind an alias stops
        generation before writing requests.

        The PEX and attribution generators validate the lockout probe even
        though they filter it out of their requests. The lockout card is
        found, removed and replaced by its tokens the way ``meas_card``
        reads them: the first three whitespace-separated tokens without
        regard to case, label included. Matching the committed spelling
        instead would let a respelled manifest -- ``MeAs tRaN`` -- keep its
        card through the missing edit, which the generator then accepted,
        and hide it from the duplicated, crossing and mixed-kind edits,
        which failed at their own card count.

        The attribution CLI runs on the mixed-kind edit too, from the tree
        the schematic CLIs have just refused in (``_attribution_refuses``).
        It must refuse, and its output directory must hold no file at all,
        the derived DUT included -- read off ``_written_files``, the listing
        ``Item7GeneratorsShareTheSourceIncludeLookup``'s deck refusals read
        too. Each sandbox stages the facet's generators alone, the tuple the
        case launches.
        """
        lockout = ["meas", "tran", "lockout_at_in_high"]

        def is_lockout(command):
            return [token.lower() for token in command.split()[:3]] == lockout

        def commands(tb):
            return [command for command in tb["analyses"] if is_lockout(command)]

        def missing(tb):
            tb["analyses"] = [
                command for command in tb["analyses"] if not is_lockout(command)
            ]

        def duplicated(tb):
            self.assertEqual(len(commands(tb)), 1)
            tb["analyses"].append(commands(tb)[0])

        def crossing(tb):
            # a TRIG/TARG delay under the probe's label, not a FIND sample
            self.assertEqual(len(commands(tb)), 1)
            delay = (
                "meas tran lockout_at_in_high TRIG v(IN) VAL=1.65 RISE=1 "
                "TARG v(OUT) VAL=2.5 RISE=1"
            )
            tb["analyses"] = [
                delay if is_lockout(command) else command
                for command in tb["analyses"]
            ]

        def mixed_kind(tb):
            # A mixed-case TRIG/TARG delay sharing the FIND sample's label.
            self.assertEqual(len(commands(tb)), 1)
            tb["analyses"].append(
                "MeAs TrAn Lockout_At_In_High TrIg v(IN) VAL=1.65 RISE=1 "
                "TaRg v(OUT) VAL=2.5 RISE=1"
            )

        def unaliased(tb):
            del tb["measure"]["uvlo_lockout_at_in_high"]

        for case, edit in (
            ("missing", missing),
            ("duplicated", duplicated),
            ("crossing", crossing),
            ("mixed_kind", mixed_kind),
            ("unaliased", unaliased),
        ):
            for slug in (self.SCHEMATIC, self.UVLO):
                with self.subTest(case=case, facet=slug):
                    root, sim = self._sandbox(
                        (slug, edit), scripts=self.GENERATORS[slug]
                    )
                    for script in self.GENERATORS[slug]:
                        proc = _run_generator(sim, script)
                        self.assertNotEqual(
                            proc.returncode,
                            0,
                            f"a {case} lockout probe command must fail {script}, "
                            f"but it exited 0:\n{proc.stdout}{proc.stderr}",
                        )
                        self.assertIn("uvlo_lockout_at_in_high", proc.stderr)
                    written = _written_requests(sim, f"{slug}/klt")
                    self.assertEqual(
                        written, [], "a refused generator must write nothing"
                    )
                    if case == "mixed_kind" and slug == self.SCHEMATIC:
                        with self.subTest(generator="gen_attribution_requests.py"):
                            self._attribution_refuses(
                                root,
                                "uvlo_lockout_at_in_high",
                                "a mixed-kind lockout probe command",
                            )


class OxideSafetyRequestsMatchManifestAndGrid(unittest.TestCase):
    """The oxide-safety postlayout requests restate the harness bench.

    Both requests must carry the harness grid's full 60 points (one request
    per DUT -- every tb.json check of this facet is tier-independent, so the
    post-layout drive facets' nominal/stretch split does not apply), the
    effective limits must equal the manifest's four ``checks`` exactly, the
    nine top-level columns must be the manifest's ``measure`` names, and the
    step/derived structure must preserve the harness's sampled-ratio and delay
    definitions (the 19 ns / 59 ns instants, the 1.65 V / 2.5 V literal
    levels, the ``wave.hi / wave.drv`` ratio form).
    """

    SLUG = "level-shifter-oxide-safety-postlayout"
    COLUMNS = (
        "vgate_thinox_max", "vna_peak", "vnb_peak", "vccomp_dev_max",
        "vccomp_stack_max", "t_plh_ns", "t_phl_ns",
        "vout_hi_ratio", "vout_lo_ratio",
    )

    def setUp(self):
        self.tb = json.loads(
            (SIM / self.SLUG / "testbench" / "tb.json").read_text()
        )

    def _request(self, suffix):
        return json.loads(
            (SIM / self.SLUG / "klt" / f"request-{suffix}.json").read_text()
        )

    def test_limits_equal_the_tbjson_checks_and_columns_are_its_measure(self):
        for suffix in ("norcx", "rc"):
            with self.subTest(request=suffix):
                req = self._request(suffix)
                limits = {m["name"]: m.get("limits") for m in req["measurements"]}
                self.assertEqual(list(limits), list(self.COLUMNS))
                self.assertEqual(list(self.tb["measure"]), list(self.COLUMNS))
                for key, check in self.tb["checks"].items():
                    expected = {k: v for k, v in check.items()
                                if k in ("min", "max")}
                    self.assertEqual(limits[key], expected)
                # every other column is unbounded, exactly as in the records
                for name in limits:
                    if name not in self.tb["checks"]:
                        self.assertIsNone(
                            limits[name], f"{name} carries a limit the "
                            "manifest does not grade it against")

    def test_one_request_per_dut_covers_the_60_point_grid_exactly_once(self):
        for suffix, body in (("norcx", "body.spice"), ("rc", "body-rc.spice")):
            with self.subTest(request=suffix):
                req = self._request(suffix)
                self.assertEqual(req["netlist"], body)
                self.assertEqual(
                    [p["name"] for p in req["corners"]["process"]],
                    ["tt", "ff", "ss", "fs", "sf"],
                )
                self.assertEqual(
                    req["corners"]["temperature_c"], [-40.0, 27.0, 125.0]
                )
                # the harness grid tied by index: the three ±10 % pairs plus
                # the 3.3/6.0 vdrv stretch extra, never cross-producted
                self.assertEqual(
                    req["corners"]["supply_v"],
                    {
                        "vsup_logic": [2.97, 3.3, 3.63, 3.3],
                        "vsup_drv": [4.5, 5.0, 5.5, 6.0],
                    },
                )
                self.assertNotIn("analysis", req)
                steps = req["analysis_steps"]
                self.assertEqual(len(steps), 1)
                self.assertEqual(steps[0]["name"], "wave")
                self.assertEqual(
                    steps[0]["analysis"], {"kind": "tran", "args": "20p 200n"}
                )

    def test_step_preserves_the_harness_measurement_definitions(self):
        for suffix in ("norcx", "rc"):
            with self.subTest(request=suffix):
                req = self._request(suffix)
                step = req["analysis_steps"][0]
                spice = {
                    m["name"]: m["spice"]
                    for m in step["measurements"]
                    if "spice" in m
                }
                # the sampled ratios: IN_DRV at 59 ns (hi) and 19 ns (lo)
                # over the VDD_DRV denominator at 59 ns (drv) -- one solve,
                # the harness's own instants
                self.assertEqual(
                    spice["hi"], ".meas tran hi FIND v(IN_DRV) AT=59n"
                )
                self.assertEqual(
                    spice["lo"], ".meas tran lo FIND v(IN_DRV) AT=19n"
                )
                self.assertEqual(
                    spice["drv"], ".meas tran drv FIND v(VDD_DRV) AT=59n"
                )
                # the delays: the harness fragment's literal levels, verbatim
                self.assertEqual(
                    spice["t_plh"],
                    ".meas tran t_plh TRIG v(IN) VAL=1.65 RISE=1 "
                    "TARG v(IN_DRV) VAL=2.5 RISE=1",
                )
                self.assertEqual(
                    spice["t_phl"],
                    ".meas tran t_phl TRIG v(IN) VAL=1.65 FALL=1 "
                    "TARG v(IN_DRV) VAL=2.5 FALL=1",
                )
                derived = {m["name"]: m["expr"] for m in req["measurements"]}
                self.assertEqual(derived["vout_hi_ratio"], "wave.hi / wave.drv")
                self.assertEqual(derived["vout_lo_ratio"], "wave.lo / wave.drv")
                self.assertEqual(derived["t_plh_ns"], "wave.t_plh * 1e9")
                self.assertEqual(derived["t_phl_ns"], "wave.t_phl * 1e9")
                # the six thin-oxide differences and four MiM legs are the
                # manifest's own node pairs, as intermediate reductions
                exprs = {
                    m["name"]: m.get("expr")
                    for m in step["measurements"]
                    if "expr" in m
                }
                self.assertEqual(
                    exprs["dq1"], "vecmax(abs(v(IN)-v(x1_inb)))"
                )
                self.assertEqual(
                    exprs["dvc4"], "vecmax(abs(v(ANON295)-v(IN_DRV)))"
                )

class OxideSafetyCliBuildsOnce(unittest.TestCase):
    """The oxide-safety postlayout CLI builds one request for both DUTs.

    ``GeneratorsReproduceCommittedRequests`` holds both committed requests
    byte for byte and ``OxideSafetyRequestsMatchManifestAndGrid`` each
    DUT's path and grid -- but none of them says how many times one run
    builds a request. The CLI builds the no-RC request and derives the RC
    request from it by replacing that path in a shallow copy, which the
    shared JSON writer may serialize because it only reads what it is
    handed -- rather than calling the builder once per file, which would
    assemble the RC and no-RC requests, identical but for the top-level
    ``netlist`` path, from the same manifest, corner grid, transient
    command and bounds, aligned only because nothing changed between the
    two calls.

    The CLI is loaded with the builder and the JSON writer of the harness
    module replaced by recorders that call the real ones, and the builds
    and the writes are read back off that one run: one build, over the
    no-RC body, and the two files written in their order, byte for byte
    the committed requests.
    """

    SLUG = "level-shifter-oxide-safety-postlayout"
    #: The writer's order, each file with the body its request names: the
    #: built no-RC request, then the RC one derived from it.
    WRITTEN = (
        ("request-norcx.json", "body.spice"),
        ("request-rc.json", "body-rc.spice"),
    )

    def _generate(self) -> tuple[pathlib.Path, list, list]:
        """Run the CLI in-process with the harness builder and the JSON
        writer recording; return the ``klt/`` written to, the builds and
        the writes.

        The sandbox holds the CLI's script and the committed
        ``testbench/tb.json`` at their real relative paths, so the CLI,
        loaded from there, writes into the sandbox's ``klt/``.
        ``harness.klt_request.steps_envelope`` -- the one builder the CLI's
        ``request`` goes through -- and ``write_request`` are replaced for
        the CLI's run by recorders that note each call and pass it on: each
        build as its ``netlist``, each write as its ``(file name,
        netlist)``.
        """
        tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(tmpdir.cleanup)
        klt = pathlib.Path(tmpdir.name) / self.SLUG / "klt"
        tb_path = klt.parent / "testbench" / "tb.json"
        tb_path.parent.mkdir(parents=True)
        shutil.copy2(SIM / self.SLUG / "testbench" / "tb.json", tb_path)
        klt.mkdir()
        shutil.copy2(
            SIM / self.SLUG / "klt" / "gen_requests.py", klt / "gen_requests.py"
        )

        klt_request = _load_harness("klt_request")
        build, write = klt_request.steps_envelope, klt_request.write_request
        built, written = [], []

        def recording_steps_envelope(
            netlist, corners, analysis_steps, measurements
        ):
            built.append(netlist)
            return build(netlist, corners, analysis_steps, measurements)

        def recording_write(path, request):
            written.append((path.name, request["netlist"]))
            write(path, request)

        with mock.patch.object(
            klt_request, "steps_envelope", recording_steps_envelope
        ), mock.patch.object(klt_request, "write_request", recording_write):
            cli = _load_by_path(
                klt / "gen_requests.py", "oxide_safety_gen_for_test"
            )
            cli.main()
        return cli.HERE, built, written

    def test_builds_once_and_writes_the_two_files_in_order(self) -> None:
        """One build per run, over the no-RC body, then the two committed
        requests in the writer's order."""
        klt, built, written = self._generate()
        self.assertEqual(
            built,
            ["body.spice"],
            "the oxide-safety CLI must build one request per run, over the "
            "no-RC body. The RC request is that request with the netlist "
            "path replaced, not a second assembly of the same manifest, "
            "grid, transient command and bounds",
        )
        self.assertEqual(
            written,
            list(self.WRITTEN),
            "the oxide-safety CLI must write the built no-RC request, then "
            "the RC request derived from it, each over the body its name "
            "says",
        )
        for name, _ in self.WRITTEN:
            with self.subTest(request=f"{self.SLUG}/klt/{name}"):
                self.assertEqual(
                    (klt / name).read_bytes(),
                    (SIM / self.SLUG / "klt" / name).read_bytes(),
                    "the once-per-run CLI must reproduce the committed "
                    "request byte for byte",
                )


class OxideSafetyRequestsFollowTheManifestMeasCards(
    OxideTransientEdit, EditedManifestSandbox
):
    """The oxide-safety `wave` step times and samples where its manifest does.

    ``OxideTransientEdit`` is the ``tran`` command's half of this check, and
    this class's combined run reads the shared parser's reach off it: the
    sandbox's ``harness/klt_drive.py`` wraps ``transient_analysis``, and both
    requests' `wave` ``analysis`` must carry the wrapper's mark. The five
    cards that step carries beside it -- the two TRIG/TARG delays and the
    three ``FIND ... AT=`` samples -- are read by the generator off its
    manifest's ``meas tran`` lines behind ``t_plh``, ``t_phl``,
    ``vout_hi_abs``, ``vout_lo_abs`` and ``vdrv_now``, the lines the harness
    renders into every local deck, and rendered under the step's name: a
    sample time or a trigger level typed out in the generator would move the
    local sweep and leave both requests on the old one, where neither the
    byte comparison nor ``OxideSafetyRequestsMatchManifestAndGrid`` -- both
    over the committed requests -- could see it. So these tests edit sandbox
    commands, regenerate, and read the cards back off both requests' `wave`
    steps through one sandbox and the one generator run beside the
    stop-time edit, and fail generation on a card with no, two, or not a
    transient command of its kind behind its name.

    The combined run also edits each of the eleven named waveforms and
    checks its reduction in both requests, and swaps the two peak probes
    and checks each emitted peak in both requests: each peak is read
    through its alias (``na_peak``, ``nb_peak``) off its manifest command,
    and each alias must name exactly one unwindowed transient MAX with a
    direct voltage probe -- the two unbounded peak columns typed their
    ``vecmax(v(...))`` operands out in the generator, so an extracted-node
    rename moved the local sweep and left both requests on the old waveform
    with every test green. It edits the two checked maxima's ``let``
    definitions -- ``thinox_worst`` and ``vccomp_dev``, the manifest's
    nested ``max`` over the transient MAX results of those waveforms -- and
    reads each translated reduction back off both requests: an aggregate
    naming a result no `wave` intermediate stands for, or written as
    anything but two-argument ``max`` calls nested over such results, fails
    generation before either write. And it edits both sampled ratios' ``let``
    quotients and checks the resulting expressions: a quotient edited alone
    moves its own column alone, a ratio must define exactly one quotient of
    two sampled values, and case-only edits to those sample names preserve
    both requests byte for byte.

    The ``measure`` drift refusal runs through the same sandbox: the whole
    ``measure`` map is compared against the generator's ``COLUMNS`` before a
    card is read or either request written, so a ``measure`` expression
    edited in the manifest -- the rising delay's ``t_plh*1e9`` made
    ``t_plh*1e6`` -- is held to the guard's own drift diagnostic and an
    empty request listing, not merely to a nonzero exit, which an unrelated
    startup failure would also produce.
    """

    DUTS = ("norcx", "rc")
    SCRIPTS = (OxideTransientEdit.GENERATOR,)
    WAVEFORMS = (
        "dq1",
        "dq2",
        "dq3",
        "dq4",
        "dq5",
        "dq6",
        "dvc1",
        "dvc2",
        "dvc3",
        "dvc4",
        "dvcstack",
    )
    #: The edited manifest supplies the stop time. The sandbox's parser
    #: wrapper supplies the zero start time.
    WRAPPED = {"kind": "tran", "args": "20p 250n 0"}
    #: The five cards, as (step name, committed manifest command, moved
    #: manifest command, the card the moved command renders), typed out on
    #: purpose: the expectation is read off neither the generator nor the
    #: manifest under test. The high sample (59 ns -> 57 ns) and the rising
    #: delay's target (2.5 V -> 2.6 V) are the issue's own reproduction. The
    #: denominator moves to its own instant, away from the 59 ns it shares
    #: with the high sample, so ``drv`` is seen to follow ``vdrv_now`` alone.
    CARDS = (
        (
            "t_plh",
            "meas tran t_plh trig v(IN) val=1.65 rise=1 targ v(IN_DRV) val=2.5 rise=1",
            "meas tran t_plh trig v(IN) val=1.65 rise=1 targ v(IN_DRV) val=2.6 rise=1",
            ".meas tran t_plh TRIG v(IN) VAL=1.65 RISE=1 TARG v(IN_DRV) VAL=2.6 RISE=1",
        ),
        (
            "t_phl",
            "meas tran t_phl trig v(IN) val=1.65 fall=1 targ v(IN_DRV) val=2.5 fall=1",
            "meas tran t_phl trig v(IN) val=1.5 fall=1 targ v(IN_DRV) val=2.5 fall=1",
            ".meas tran t_phl TRIG v(IN) VAL=1.5 FALL=1 TARG v(IN_DRV) VAL=2.5 FALL=1",
        ),
        (
            "hi",
            "meas tran vout_hi_abs find v(IN_DRV) at=59n",
            "meas tran vout_hi_abs find v(IN_DRV) at=57n",
            ".meas tran hi FIND v(IN_DRV) AT=57n",
        ),
        (
            "lo",
            "meas tran vout_lo_abs find v(IN_DRV) at=19n",
            "meas tran vout_lo_abs find v(IN_DRV) at=21n",
            ".meas tran lo FIND v(IN_DRV) AT=21n",
        ),
        (
            "drv",
            "meas tran vdrv_now find v(VDD_DRV) at=59n",
            "meas tran vdrv_now find v(VDD_DRV) at=61n",
            ".meas tran drv FIND v(VDD_DRV) AT=61n",
        ),
    )
    #: The two checked maxima, in the step's order, as (manifest ``let``,
    #: step result, committed manifest command, moved manifest command, the
    #: expression the moved command renders), typed out on purpose as the
    #: cards are. Each moved command drops excursions the committed one
    #: grades: the thin-oxide edit is the issue's own reproduction, and the
    #: MiM one keeps two of its four legs in a single ``max``.
    AGGREGATES = (
        (
            "thinox_worst",
            "vgate_thinox_max",
            "let thinox_worst = max(max(max(mq1,mq2),max(mq3,mq4)),max(mq5,mq6))",
            "let thinox_worst = max(max(max(mq1,mq2),max(mq3,mq4)),mq5)",
            "max(max(max(dq1,dq2),max(dq3,dq4)),dq5)",
        ),
        (
            "vccomp_dev",
            "vccomp_dev_max",
            "let vccomp_dev = max(max(mvc1,mvc2),max(mvc3,mvc4))",
            "let vccomp_dev = max(mvc1,mvc3)",
            "max(dvc1,dvc3)",
        ),
    )
    #: The two sampled ratios, as (column, committed manifest command, moved
    #: manifest command, the expression the moved command renders), typed
    #: out on purpose like ``CARDS``. The high ratio's numerator is made the
    #: low sample -- the issue's own reproduction -- and the low ratio's
    #: denominator the high sample, so each column is seen to follow its own
    #: quotient and not the other's.
    RATIOS = (
        (
            "vout_hi_ratio",
            "let outhi_ratio = vout_hi_abs/vdrv_now",
            "let outhi_ratio = vout_lo_abs/vdrv_now",
            "wave.lo / wave.drv",
        ),
        (
            "vout_lo_ratio",
            "let outlo_ratio = vout_lo_abs/vdrv_now",
            "let outlo_ratio = vout_lo_abs/vout_hi_abs",
            "wave.lo / wave.hi",
        ),
    )
    #: The two peaks, in the step's order, as (column name, committed
    #: manifest command, moved manifest command, the expression the moved
    #: command renders), typed out on purpose as the cards are. The moved
    #: commands swap the two probes -- the issue's own reproduction -- so
    #: each peak is seen to follow its own command and not the other's.
    PEAKS = (
        (
            "vna_peak",
            "meas tran na_peak max v(x1_na)",
            "meas tran na_peak max v(x1_nb)",
            "vecmax(v(x1_nb))",
        ),
        (
            "vnb_peak",
            "meas tran nb_peak max v(x1_nb)",
            "meas tran nb_peak max v(x1_na)",
            "vecmax(v(x1_na))",
        ),
    )

    def _request(self, root: pathlib.Path, dut: str) -> dict:
        """One of the two requests under ``root``'s sim/ mirror.

        ``root`` is a sandbox, or ``SIM`` for a committed request.
        """
        return json.loads((root / self.KLT / f"request-{dut}.json").read_text())

    @staticmethod
    def _cards(request: dict) -> dict:
        """The request's `wave` step cards: ``{step name: spice}``."""
        step = request["analysis_steps"][0]
        return {m["name"]: m["spice"] for m in step["measurements"] if "spice" in m}

    def _replace_waveform(self, name, lines, tb):
        command = next(
            line for line in tb["analyses"] if line.startswith(f"let {name} =")
        )
        self._restated(tb, command, lines)

    @staticmethod
    def _wrap_parser(sim: pathlib.Path) -> None:
        """Wrap ``transient_analysis`` in the sandbox's ``harness/klt_drive.py``.

        The wrapper calls the real parser and appends a zero start time to
        the arguments it returns, so a request whose `wave` ``analysis``
        carries it took its command through that module's parser -- bound by
        ``from harness.klt_drive import transient_analysis`` or read off the
        module at the call, the wrapper being the name both resolve to once
        the module has run -- and one whose command stops at the step and
        stop times did not: a generator carrying a copy of the parser never
        reaches the sandbox's.
        """
        klt_drive = sim / "harness" / "klt_drive.py"
        klt_drive.write_text(
            klt_drive.read_text()
            + "\n\n_transient_analysis = transient_analysis\n"
            "\n\n"
            "def transient_analysis(tb):\n"
            "    analysis = _transient_analysis(tb)\n"
            '    return {**analysis, "args": analysis["args"] + " 0"}\n'
        )

    def _move(self, tb) -> None:
        """Move the cards, aggregates and ratios, swap the peak probes,
        and give each waveform a distinct probe."""
        for _, command, moved, _ in self.CARDS + self.PEAKS + self.RATIOS:
            self._restated(tb, command, [moved])
        for _, _, command, moved, _ in self.AGGREGATES:
            self._restated(tb, command, [moved])
        for name in self.WAVEFORMS:
            self._replace_waveform(
                name, [f"let {name} = v({name}_probe) - v(GND_LOGIC)"], tb
            )

    def test_manifest_edits_and_the_shared_parser_reach_both_wave_steps(self) -> None:
        """Both DUTs follow the edited stop time, five cards, two peaks,
        two aggregates, eleven waveforms and two ratios."""
        cards = {name: card for name, _, _, card in self.CARDS}
        peaks = {name: expr for name, _, _, expr in self.PEAKS}
        _, sim = self._sandbox((self.SLUG, self._lengthen), (self.SLUG, self._move))
        self._wrap_parser(sim)
        self._generate_ok(sim, self.GENERATOR)
        for dut in self.DUTS:
            with self.subTest(request=dut):
                regenerated = self._request(sim, dut)
                self.assertEqual(
                    self._wave(regenerated)["analysis"],
                    self.WRAPPED,
                    "the `wave` step must take its command through "
                    "harness/klt_drive's transient_analysis, which the sandbox "
                    "wraps to append a zero start time",
                )
                self.assertEqual(self._cards(regenerated), cards)
                exprs = {
                    m["name"]: m["expr"]
                    for m in self._wave(regenerated)["measurements"]
                    if "expr" in m
                }
                for name, expr in peaks.items():
                    self.assertEqual(
                        exprs[name],
                        expr,
                        f"the `wave` step's {name} must take its operand off "
                        "the manifest command its measure alias names",
                    )
                expected_request = self._request(SIM, dut)
                step = self._wave(expected_request)
                step["analysis"] = self.WRAPPED
                rows = {row["name"]: row for row in step["measurements"]}
                for name, card in cards.items():
                    rows[name]["spice"] = card
                for name, expr in peaks.items():
                    rows[name]["expr"] = expr
                for _, step_result, _, _, expr in self.AGGREGATES:
                    rows[step_result]["expr"] = expr
                for name in self.WAVEFORMS:
                    result = "vccomp_stack_max" if name == "dvcstack" else name
                    rows[result]["expr"] = f"vecmax(v({name}_probe) - v(GND_LOGIC))"
                columns = {row["name"]: row for row in expected_request["measurements"]}
                for column, _, _, expression in self.RATIOS:
                    columns[column]["expr"] = expression
                self.assertEqual(regenerated, expected_request)

        shutil.copy2(
            SIM / self.SLUG / "testbench" / "tb.json",
            sim / self.SLUG / "testbench" / "tb.json",
        )
        shutil.copy2(SIM / "harness" / "klt_drive.py", sim / "harness" / "klt_drive.py")
        self._generate_ok(sim, self.GENERATOR)
        for dut in self.DUTS:
            with self.subTest(request=f"{dut}, manifest and parser restored"):
                self.assertEqual(
                    (sim / self.KLT / f"request-{dut}.json").read_bytes(),
                    (SIM / self.KLT / f"request-{dut}.json").read_bytes(),
                )

    def test_invalid_waveform_definitions_preserve_both_requests(self) -> None:
        for name, lines in (
            ("dq5", []),
            ("dvc4", ["let dvc4 = v(A)", "let dvc4 = v(B)"]),
            ("dvcstack", ["let dvcstack =   "]),
        ):
            with self.subTest(name=name, lines=lines):
                edit = partial(self._replace_waveform, name, lines)
                _, sim = self._sandbox((self.SLUG, edit))
                self._assert_refusal_preserves_both_requests(sim, name)

    def test_each_aggregate_edit_alone_moves_only_its_own_result_in_both_requests(
        self,
    ) -> None:
        """One aggregate's ``let`` edited alone moves its own step result in
        both requests and nothing else."""
        for _, result, command, moved, expr in self.AGGREGATES:
            with self.subTest(aggregate=result):
                edit = partial(self._restated, command=command, lines=[moved])
                _, sim = self._sandbox((self.SLUG, edit))
                self._generate_ok(sim, self.GENERATOR)
                for dut in self.DUTS:
                    expected = self._request(SIM, dut)
                    rows = {m["name"]: m for m in self._wave(expected)["measurements"]}
                    rows[result]["expr"] = expr
                    self.assertEqual(
                        self._request(sim, dut),
                        expected,
                        f"the `wave` step's {result} must take its reduction off "
                        f"the manifest's `{command.split()[1]}`, and nothing else "
                        "may move",
                    )

    def test_a_result_label_follows_its_own_meas_max(self) -> None:
        """A label translates to the intermediate its own ``meas tran`` MAX
        names: with the waveforms behind ``mq1`` and ``mq2`` exchanged, both
        requests' thin-oxide maximum alone exchanges its first two
        intermediates."""
        _, sim = self._sandbox(
            *(
                (self.SLUG, partial(self._restated, command=was, lines=[now]))
                for was, now in (
                    ("meas tran mq1 max dq1", "meas tran mq1 max dq2"),
                    ("meas tran mq2 max dq2", "meas tran mq2 max dq1"),
                )
            )
        )
        self._generate_ok(sim, self.GENERATOR)
        for dut in self.DUTS:
            with self.subTest(request=dut):
                expected = self._request(SIM, dut)
                rows = {m["name"]: m for m in self._wave(expected)["measurements"]}
                rows["vgate_thinox_max"]["expr"] = (
                    "max(max(max(dq2,dq1),max(dq3,dq4)),max(dq5,dq6))"
                )
                self.assertEqual(self._request(sim, dut), expected)

    def test_unsupported_aggregates_preserve_both_requests(self) -> None:
        """An aggregate naming a result no ``wave`` intermediate stands for,
        or written as anything but two-argument ``max`` calls nested over
        such results, fails generation before either request is written."""
        thinox = self.AGGREGATES[0][2]
        vccomp = self.AGGREGATES[1][2]
        mq1 = "meas tran mq1 max dq1"
        mvc1 = "meas tran mvc1 max dvc1"
        stack = "meas tran vccomp_stack max dvcstack"
        for case, edits, expected in (
            (
                "naming an unknown result label",
                ((thinox, ["let thinox_worst = max(max(mq1,mq2),mq7)"]),),
                ("thinox_worst", "names `mq7`", "found 0"),
            ),
            (
                "naming a result over a waveform that is no intermediate",
                ((vccomp, ["let vccomp_dev = max(max(mvc1,mvc2),vccomp_stack)"]),),
                ("vccomp_dev", "names `vccomp_stack`", "over a `wave` intermediate"),
            ),
            (
                "naming a label with no MAX behind it",
                (("meas tran mq1 max dq1", ["meas tran mq1 min dq1"]),),
                ("thinox_worst", "names `mq1`", "unwindowed `meas tran mq1 max"),
            ),
            (
                "naming a label with a windowed MAX behind it",
                (
                    (
                        "meas tran mvc1 max dvc1",
                        ["meas tran mvc1 max dvc1 from=10n to=50n"],
                    ),
                ),
                ("vccomp_dev", "names `mvc1`", "unwindowed `meas tran mvc1 max"),
            ),
            (
                "naming another function",
                ((vccomp, ["let vccomp_dev = min(mvc1,mvc2)"]),),
                ("vccomp_dev", "`min(mvc1,mvc2)`"),
            ),
            (
                "giving max three operands",
                ((vccomp, ["let vccomp_dev = max(mvc1,mvc2,mvc3)"]),),
                ("vccomp_dev", "`max(mvc1,mvc2,mvc3)`"),
            ),
            (
                "adding two results",
                ((thinox, ["let thinox_worst = mq1 + mq2"]),),
                ("thinox_worst", "`mq1 + mq2`"),
            ),
            (
                "not parsing",
                ((thinox, ["let thinox_worst = max(max(mq1,mq2)"]),),
                ("thinox_worst", "does not parse"),
            ),
            (
                "reassigning a thin-oxide operand before use",
                ((thinox, ["let mq1 = 7", thinox]),),
                ("thinox_worst", "mq1", "let mq1 = 7"),
            ),
            (
                "reassigning a MiM operand before use",
                ((vccomp, ["LET MVC1=7", vccomp]),),
                ("vccomp_dev", "mvc1", "LET MVC1=7"),
            ),
            (
                "reassigning an element of the measured result",
                ((thinox, ["let mq1[0] = 7", thinox]),),
                ("thinox_worst", "mq1", "let mq1[0] = 7"),
            ),
            (
                "reassigning an operand on a second control line",
                ((vccomp, ["echo measured\nlet mvc1 = 7", vccomp]),),
                ("vccomp_dev", "mvc1", "let mvc1 = 7"),
            ),
            (
                "moving a thin-oxide measurement past its aggregate",
                ((mq1, []), (thinox, [thinox, mq1])),
                ("thinox_worst", "mq1", "found 0"),
            ),
            (
                "moving a MiM measurement past its aggregate",
                ((mvc1, []), (vccomp, [vccomp, mvc1])),
                ("vccomp_dev", "mvc1", "found 0"),
            ),
            (
                "leaving a trailing comma in the outer max",
                ((thinox, [thinox[:-1] + ",)"]),),
                ("thinox_worst", "does not parse"),
            ),
            (
                "leaving a trailing comma in a nested max",
                ((vccomp, [vccomp.replace("mvc2)", "mvc2,)")]),),
                ("vccomp_dev", "does not parse"),
            ),
            (
                "appending a Python comment to the thin-oxide expression",
                ((thinox, [thinox + " # stale"]),),
                ("thinox_worst", "does not parse"),
            ),
            (
                "appending a Python comment to the MiM expression",
                ((vccomp, [vccomp + " # stale"]),),
                ("vccomp_dev", "does not parse"),
            ),
            (
                "naming a label MAXed over two waveforms",
                ((stack, [stack, "meas tran mvc1 max dvc2"]),),
                ("vccomp_dev", "names `mvc1`", "found 2"),
            ),
            (
                "naming a MAX label shadowed by a MIN with different case",
                ((mq1, [mq1, "meas tran MQ1 min dq1"]),),
                ("thinox_worst", "names `mq1`", "found 2"),
            ),
            (
                "naming a MAX label shadowed by a windowed MAX",
                ((mvc1, [mvc1, "meas tran mvc1 max dvc1 from=10n to=50n"]),),
                ("vccomp_dev", "names `mvc1`", "found 2"),
            ),
            (
                "naming a MAX label declared twice with the same waveform",
                ((mq1, [mq1, mq1]),),
                ("thinox_worst", "names `mq1`", "found 2"),
            ),
            (
                "naming a MAX label shadowed by an abbreviated analysis",
                ((mq1, [mq1, "meas tr mq1 min dq1"]),),
                ("thinox_worst", "names `mq1`", "found 2"),
            ),
        ):
            with self.subTest(case=case):
                _, sim = self._sandbox(
                    *(
                        (self.SLUG, partial(self._restated, command=c, lines=l))
                        for c, l in edits
                    )
                )
                self._assert_refusal_preserves_both_requests(sim, *expected)

    def _assert_edit_preserves_both_requests(
        self, edit: Callable[[dict], None]
    ) -> None:
        """Stage ``edit``, run the generator, and hold both requests to their
        committed bytes.

        The one staging, run and comparison behind the aggregate
        operand-order check, the six aggregate spellings and the two ratio
        operand casings, so a change to the expected-output path or to the
        byte comparison has one place to reach, and each request is named on
        failure. Given ``edit``, a rewrite of the facet's ``tb.json`` as
        ``_sandbox`` takes it, this stages it, requires the generator to
        succeed, and holds each of ``DUTS``' requests to its committed file
        byte for byte under a ``subTest`` naming the request. Every call is
        a sandbox and a generator run of its own, so each edit is still
        staged and generated alone; an edit that moves an expression compares
        decoded documents instead and keeps its own.
        """
        _, sim = self._sandbox((self.SLUG, edit))
        self._generate_ok(sim, self.GENERATOR)
        for dut in self.DUTS:
            with self.subTest(request=dut):
                request = self.KLT + f"/request-{dut}.json"
                self.assertEqual(
                    (sim / request).read_bytes(), (SIM / request).read_bytes()
                )

    def _assert_refusal_preserves_both_requests(
        self, sim: pathlib.Path, *fragments: str
    ) -> None:
        """Seed both requests, run the oxide-safety CLI on ``sim``, and hold
        it to a refusal that leaves the seeds alone.

        The one staging, run and refusal check behind the malformed
        waveform, aggregate and ratio cases. Given ``sim``, a sandbox whose
        manifest carries one malformed edit, this writes ``previous
        request`` to each of ``DUTS``' request paths, requires the CLI to
        exit nonzero with every one of ``fragments`` in its stderr -- a
        nonzero exit alone is also an unrelated startup failure's -- and
        holds each path to its seeded bytes: the refusal must come before
        either write. The caller stages the sandbox and names the case in
        its ``subTest``, so each malformed edit keeps a CLI run of its own.
        """
        paths = [sim / self.KLT / f"request-{dut}.json" for dut in self.DUTS]
        for path in paths:
            path.write_bytes(b"previous request")
        proc = _run_generator(sim, self.GENERATOR)
        self.assertNotEqual(
            proc.returncode,
            0,
            f"the edited manifest must fail {self.GENERATOR} with a "
            f"diagnostic naming {fragments}, but it exited 0:\n"
            f"{proc.stdout}{proc.stderr}",
        )
        for fragment in fragments:
            self.assertIn(fragment, proc.stderr)
        for path in paths:
            self.assertEqual(path.read_bytes(), b"previous request", path)

    def test_aggregate_reads_its_operands_at_the_let(self) -> None:
        thinox = self.AGGREGATES[0][2]
        mq1 = "meas tran mq1 max dq1"

        def edit(tb):
            self._restated(tb, mq1, ["let mq1 = 7", mq1])
            self._restated(tb, thinox, [thinox, "let mq1 = 7", "meas tran mq1 min dq1"])

        self._assert_edit_preserves_both_requests(edit)

    def test_aggregate_spelling_preserves_both_requests(self) -> None:
        thinox = self.AGGREGATES[0][2]
        mq1 = "meas tran mq1 max dq1"
        for command, spelling in (
            (mq1, "meas tran MQ1 max dq1"),
            (mq1, "meas tran mq1 max DQ1"),
            (thinox, thinox.replace("mq1", "MQ1")),
            (thinox, thinox.replace("max", "MAX")),
            (thinox, thinox.replace("max(mq1,mq2)", "max ( (mq1), mq2 )")),
            ("meas tran mvc1 max dvc1", "MEAS TRAN MVC1 MAX DVC1"),
        ):
            with self.subTest(command=spelling):
                edit = partial(self._restated, command=command, lines=[spelling])
                self._assert_edit_preserves_both_requests(edit)

    def test_an_edited_quotient_moves_its_own_column_alone(self) -> None:
        """The issue's reproduction: a ratio's ``let`` edited alone moves that
        column's expression alone, in both requests."""
        for column, command, moved, expression in self.RATIOS:
            with self.subTest(ratio=column):
                edit = partial(self._restated, command=command, lines=[moved])
                _, sim = self._sandbox((self.SLUG, edit))
                self._generate_ok(sim, self.GENERATOR)
                for dut in self.DUTS:
                    with self.subTest(request=dut):
                        expected = self._request(SIM, dut)
                        columns = {
                            row["name"]: row for row in expected["measurements"]
                        }
                        columns[column]["expr"] = expression
                        self.assertEqual(self._request(sim, dut), expected)

    def test_ratio_operand_casing_preserves_both_requests(self) -> None:
        for command, changed_case in (
            (
                "let outhi_ratio = vout_hi_abs/vdrv_now",
                "let outhi_ratio = VOUT_HI_ABS/vdrv_now",
            ),
            (
                "let outlo_ratio = vout_lo_abs/vdrv_now",
                "let outlo_ratio = vout_lo_abs/VdRv_NoW",
            ),
        ):
            with self.subTest(command=changed_case):
                edit = partial(self._restated, command=command, lines=[changed_case])
                self._assert_edit_preserves_both_requests(edit)

    def test_invalid_ratio_definitions_preserve_both_requests(self) -> None:
        """A ratio ``let`` that is missing, doubled, empty, divides a sample
        the step does not take, or is not one sample over another stops
        generation before either request is written."""
        for _, command, moved, _ in self.RATIOS:
            name = command.split()[1]
            for case, lines, refused in (
                ("missing", [], name),
                ("doubled", [command, moved], name),
                ("empty", [f"let {name} =   "], name),
                (
                    "unknown numerator",
                    [f"let {name} = vout_unknown/vdrv_now"],
                    "vout_unknown",
                ),
                (
                    "unknown denominator",
                    [f"let {name} = vout_hi_abs/vdd_unknown"],
                    "vdd_unknown",
                ),
                (
                    "a bare sample",
                    [f"let {name} = vout_hi_abs"],
                    "found `vout_hi_abs`",
                ),
                (
                    "a product",
                    [f"let {name} = vout_hi_abs*vdrv_now"],
                    "found `vout_hi_abs*vdrv_now`",
                ),
                (
                    "a sum",
                    [f"let {name} = vout_hi_abs+vdrv_now"],
                    "found `vout_hi_abs+vdrv_now`",
                ),
                (
                    "a scaled quotient",
                    [f"let {name} = vout_hi_abs/vdrv_now*2"],
                    "vdrv_now*2",
                ),
                (
                    "a chained quotient",
                    [f"let {name} = vout_hi_abs/vdrv_now/vdrv_now"],
                    "vdrv_now/vdrv_now",
                ),
                (
                    "a constant numerator",
                    [f"let {name} = 2*vout_hi_abs/vdrv_now"],
                    "2*vout_hi_abs",
                ),
                ("a constant denominator", [f"let {name} = vout_hi_abs/2"], "`2`"),
            ):
                with self.subTest(ratio=name, case=case):
                    edit = partial(self._restated, command=command, lines=lines)
                    _, sim = self._sandbox((self.SLUG, edit))
                    self._assert_refusal_preserves_both_requests(sim, name, refused)

    def test_generation_refuses_a_missing_ambiguous_or_wrong_kind_command(
        self,
    ) -> None:
        """No, two, two of different kinds, or not a transient command of its
        kind behind a card's name stops generation before a write, for each
        of the five cards."""

        for name, command, moved, _ in self.CARDS:
            label = command.split()[2]
            other = command.split()
            other[3] = {"find": "trig", "trig": "find"}[other[3]]
            for case, lines in (
                ("missing", []),
                ("ambiguous", [command, moved]),
                (
                    "ambiguous across operations",
                    [command, f"meas tran {label} max v(IN_DRV)"],
                ),
                ("wrong kind", [" ".join(other)]),
                ("not transient", [command.replace("meas tran", "meas ac", 1)]),
            ):
                with self.subTest(card=name, case=case):
                    edit = partial(self._restated, command=command, lines=lines)
                    _, sim = self._sandbox((self.SLUG, edit))
                    self._assert_refusal_writes_no_requests(
                        sim,
                        self.GENERATOR,
                        f"`meas tran {label}` made {case}",
                        "meas tran",
                        label,
                    )

    def test_generation_refuses_an_unsupported_peak_command(self) -> None:
        """Both peak aliases require one unwindowed MAX of a direct voltage probe."""

        for name, command, moved, _ in self.PEAKS:
            label = command.split()[2]
            for case, lines in (
                ("missing", []),
                ("ambiguous", [command, moved]),
                ("wrong kind", [f"meas tran {label} min v(x1_na)"]),
                ("not transient", [command.replace("meas tran", "meas ac", 1)]),
                ("windowed", [f"{command} from=10n to=100n"]),
                ("no operand", [f"meas tran {label} max"]),
                ("two operands", [f"{command} v(IN_DRV)"]),
                (
                    "a parameter in place of the operand",
                    [f"meas tran {label} max val=1"],
                ),
                ("numeric literal", [f"meas tran {label} max 42"]),
                ("malformed probe", [f"meas tran {label} max v(x1_na"]),
                ("differential probe", [f"meas tran {label} max v(x1_na,x1_nb)"]),
                ("waveform expression", [f"{command}+v(IN_DRV)"]),
                (
                    "manifest-local vector",
                    ["let peak_probe = v(x1_na)", f"meas tran {label} max peak_probe"],
                ),
            ):
                with self.subTest(peak=name, case=case):
                    edit = partial(self._restated, command=command, lines=lines)
                    _, sim = self._sandbox((self.SLUG, edit))
                    self._assert_refusal_writes_no_requests(
                        sim,
                        self.GENERATOR,
                        f"`meas tran {label}` made {case}",
                        "meas tran",
                        label,
                    )

    def test_generator_refuses_a_drifted_measure_expression(self) -> None:
        """A mutated tb.json ``measure`` expression must fail generation.

        The committed requests restate the harness bench's nine ``measure``
        expressions; comparing only the column *names* (``list(tb["measure"])``)
        would let a mutated expression (``t_plh*1e9`` -> ``t_plh*1e6``) leave
        the generator exiting 0 with byte-identical requests -- silent drift.
        ``manifest()`` compares the full ``measure`` map, and this pins that
        the check actually fires. The map is the first thing the CLI reads,
        so the refusal is held to the guard's own drift diagnostic for the
        edited column and an empty request listing -- not to a nonzero exit
        alone, which an unrelated startup failure earns as well.
        """

        def drift(tb) -> None:
            """The edit: the rising delay's conversion, ``1e9`` -> ``1e6``."""
            tb["measure"]["t_plh_ns"] = "t_plh*1e6"

        _, sim = self._sandbox((self.SLUG, drift))
        self._assert_refusal_writes_no_requests(
            sim,
            self.GENERATOR,
            "a drifted tb.json `measure` expression",
            "tb.json `measure` map drifted from the generator's COLUMNS",
            "('t_plh_ns', 't_plh*1e6')",
        )


class OxideSafetyRequestsUseTheSharedBoundResolver(EditedManifestSandbox):
    SLUG = "level-shifter-oxide-safety-postlayout"
    GENERATOR = f"{SLUG}/klt/gen_requests.py"
    KLT = f"{SLUG}/klt"
    DUTS = ("norcx", "rc")
    SCRIPTS = (GENERATOR,)

    def test_differing_stretch_bound_refuses_generation_before_writing(self) -> None:
        for case, stretch in (
            ("stricter min", {"min": 0.98}),
            ("unset at stretch", {"min": None}),
        ):
            with self.subTest(case=case):
                _, sim = self._sandbox(
                    (
                        self.SLUG,
                        lambda tb, override=stretch: tb["checks"]["vout_hi_ratio"].update(
                            {"stretch": override}
                        ),
                    )
                )
                self._assert_refusal_writes_no_requests(
                    sim,
                    self.GENERATOR,
                    f"a differing stretch bound ({case})",
                    "vout_hi_ratio",
                    "combined",
                )

    def test_equivalent_stretch_override_reproduces_committed_requests(self) -> None:
        _, sim = self._sandbox(
            (
                self.SLUG,
                lambda tb: tb["checks"]["vout_hi_ratio"].update(
                    {"stretch": {"min": 0.95}}
                ),
            )
        )
        self._generate_ok(sim, self.GENERATOR)
        for dut in self.DUTS:
            with self.subTest(request=dut):
                self.assertEqual(
                    (sim / self.KLT / f"request-{dut}.json").read_bytes(),
                    (SIM / self.KLT / f"request-{dut}.json").read_bytes(),
                )

    def test_unknown_and_unbounded_checks_still_fail_before_writing(self) -> None:
        for case, edit, expected in (
            (
                "unknown check",
                lambda tb: tb["checks"].update({"unexpected_col": {"max": 1.0}}),
                "unexpected_col",
            ),
            (
                "no point bounds",
                lambda tb: tb["checks"]["vout_hi_ratio"].pop("min"),
                "vout_hi_ratio",
            ),
        ):
            with self.subTest(case=case):
                _, sim = self._sandbox((self.SLUG, edit))
                self._assert_refusal_writes_no_requests(
                    sim, self.GENERATOR, f"the `{case}` edit", expected
                )


class OxideBatchEnvelopesCoverTheGrid(unittest.TestCase):
    """Every committed oxide-safety envelope covers each DUT's grid exactly once.

    Each committed fleet report must hold the 60 unique corners of the
    harness grid (process x temperature x the four tied rail pairs), report
    all nine record columns at every corner, and pin the DUT it ran in
    ``environment.netlist_closure``. The sha256-vs-live-file match is the
    citing record's to state (bytes drift on a re-extraction; the envelope
    keeps the hash it ran) -- this pins only what cannot drift. More than
    one envelope per stem accumulates by design: the batch route is
    re-qualified over new DUTs, and every append-only envelope keeps pinning
    the bytes it ran.
    """

    SLUG = "level-shifter-oxide-safety-postlayout"
    ENVELOPES = {
        "norcx": ("oxide-norcx", "layout/lvs/gate_driver_core.extracted.spice"),
        "rc": ("oxide-rc", "layout/lvs/gate_driver_core.extracted-rc.spice"),
    }
    # The same nine record columns OxideSafetyRequestsMatchManifestAndGrid
    # pins the requests against -- one shared tuple, not a second copy (#606).
    COLUMNS = OxideSafetyRequestsMatchManifestAndGrid.COLUMNS
    GRID = {
        (p, t, vl, vd)
        for p in ("tt", "ff", "ss", "fs", "sf")
        for t in (-40.0, 27.0, 125.0)
        for vl, vd in ((2.97, 4.5), (3.3, 5.0), (3.63, 5.5), (3.3, 6.0))
    }

    def _envelopes(self, stem):
        matches = sorted((SIM / self.SLUG / "klt" / "envelopes").glob(
            f"*-{stem}.json"))
        self.assertGreaterEqual(
            len(matches), 1,
            f"expected at least one committed envelope for {stem}, found "
            f"{[m.name for m in matches]}",
        )
        return [(m.name, json.loads(m.read_text())) for m in matches]

    def test_each_envelope_covers_the_grid_exactly_once(self):
        for suffix, (stem, dut) in self.ENVELOPES.items():
            for name, env in self._envelopes(stem):
                with self.subTest(envelope=name):
                    seen = {
                        (
                            c["process"],
                            float(c["temperature_c"]),
                            float(c["supply_v"]["vsup_logic"]),
                            float(c["supply_v"]["vsup_drv"]),
                        )
                        for c in env["corners"]
                    }
                    self.assertEqual(len(env["corners"]), 60)
                    self.assertEqual(seen, self.GRID)
                    for c in env["corners"]:
                        # per corner, not accumulated: a union/overwrite across
                        # corners would examine only the last one
                        # the top-level record columns only -- the step-scoped
                        # `wave.*` results ride along in each corner entry
                        vals = {
                            m["name"]: m.get("value")
                            for m in c["measurements"]
                            if not m["name"].startswith("wave.")
                        }
                        self.assertEqual(set(vals), set(self.COLUMNS), c["corner_id"])
                        for name, value in vals.items():
                            self.assertIsNotNone(
                                value, f"{name} has no value at {c['corner_id']}"
                            )
                    closure = {
                        e["path"]: e["sha256"]
                        for e in env["environment"]["netlist_closure"]
                    }
                    self.assertIn(dut, closure)




if __name__ == "__main__":
    unittest.main()
