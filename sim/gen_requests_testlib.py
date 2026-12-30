"""The plumbing the ``klt sim`` request-generator self-tests share.

Not a test module, and named so on purpose: no class here defines a
``test_*`` method, and ``scripts/run_tests.py`` discovers ``test_*.py``
alone, so nothing here runs by itself. ``sim/test_gen_requests.py``, its
``sim/test_gen_requests_<area>.py`` siblings and the lockout-hold and UVLO
override request tests import what each needs from here, and no test module
imports another (issue #1266): what two of them share lives in this module.
Top to bottom:

- the paths and the registry: ``SIM`` and the testbenches' ``klt/`` trees,
  and ``SCRIPT_INPUTS``, every generator relative to ``sim/`` keyed to the
  files it reads that the harness does not carry, with the ``SCRIPTS``,
  ``GENERATED_BODIES``, ``SOURCE_DECKS`` and ``*_INPUTS`` listings derived
  from or standing beside it;
- the tracked-tree readers (``_tracked_*``, ``_written_*``), the request
  comparison (``_parse_request``) and the sandbox staging and launching
  helpers (``_mirror_*``, ``_run_*``, ``run_output_generator``,
  ``_stage_generator``, ``_install_above_entry_point``,
  ``_compare_regenerated``, ``_regenerate_under_edit``);
- ``EditedManifestSandbox``, the shared setup of the classes that edit a
  manifest and regenerate;
- the ``_load_*`` functions, which import a generator or harness module the
  way the tests patch it and re-load what binds it;
- the startup grids and windows, the guaranteed-off probe's constants and
  ``_deck_cards``;
- ``DriveTransientEdit`` and ``OxideTransientEdit``, the transient-edit
  fixtures the drive and oxide-safety classes apply.

Standard library only, no ``klt``, no PDK and no ngspice, and nothing under
``sim/`` is written: every helper that runs a generator does so in a
temporary mirror of ``sim/`` or hands it a temporary output directory.
"""

from __future__ import annotations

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
from collections.abc import Callable, Iterable
from decimal import Decimal


SIM = pathlib.Path(__file__).resolve().parent
CORE_KLT = SIM / "gate-driver-core-drive-with-uvlo" / "klt"
UVLO_KLT = SIM / "uvlo-trip-verification" / "klt"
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
    "input-transfer-characteristic/klt/gen_requests.py": (
        "input-transfer-characteristic/klt/body-hysteresis.spice",
    ),
    "gate-driver-core-uvlo-closure-test/klt/gen_requests.py": (),
}

# Every registered generator, relative to sim/: SCRIPT_INPUTS' keys in the
# order it lists them (issue #1171). The byte comparison below runs each
# one, and each owns the ``request-*.json`` files tracked in its own
# directory. Each does ``sys.path.insert(0, HERE.parents[1])`` and imports
# the harness package from sim/, which every sandbox carries whole.
SCRIPTS = tuple(SCRIPT_INPUTS)

# The intermediate mirror lengths the mismatch campaign runs at (issue
# #1317): the two the #1219 evidence brackets -- 6 um, the longest the
# startup grid passes at, and 8 um, the first it fails. Each has its own
# trip body over the parameterised DUT, a trip request and determinism
# control over it, and a campaign spec that is the committed resized-mirror
# campaign's with ``netlist`` changed.
LMOS_CAMPAIGN_LENGTHS = (6, 8)

# The circuit bodies a generator renders from its inputs, relative to sim/,
# by generator, for the generators whose bodies are listed: the PEX body is
# the schematic bench's body with its two includes swapped (issue #1057).
# Pinned like the requests, and read off the generator's committed outputs
# the same way: the cited item-7 report records the committed body's sha256
# beside its request's. The study's generator is not listed here -- its
# bodies are the index's (``SOURCE_DECKS``, ``_generated_bodies``, issue
# #1336).
GENERATED_BODIES = {
    "gate-driver-core-drive-with-uvlo/klt/pex/gen_pex_requests.py": (
        "gate-driver-core-drive-with-uvlo/klt/pex/body.spice",
    ),
    # The UVLO guaranteed-off closure test (issue #1387) renders its two
    # staircase decks -- the DUT's and the negative control's -- from one
    # template, so the rail's 136-point PWL is never typed twice.
    "gate-driver-core-uvlo-closure-test/klt/gen_requests.py": (
        "gate-driver-core-uvlo-closure-test/klt/body-closure-staircase.spice",
        "gate-driver-core-uvlo-closure-test/klt/body-closure-staircase-control.spice",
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

# The generators whose rendered bodies are the index's rather than
# ``GENERATED_BODIES``' list, keyed to the hand-written source decks beside
# them, relative to sim/, that each reads and does not render (issue
# #1336). The study's generator is the one: its #457 pair's trip and
# response bodies (issue #1273), the text its trip and response variants
# take under each deck's own header and the boundary cards its startup
# grids take under theirs, the 1k, resized-mirror and mirror-length
# derivations included (issues #1293 and #1219). The bodies it renders are
# every ``body-*.spice`` the index tracks directly beside it less these two
# (``_generated_bodies``), so a deck it retires is not left committed
# unseen, and a new grid needs no entry here. Typed apart from the
# generator's ``SCRIPT_INPUTS`` entry, which stages the same two: a
# rendered deck added there is still one of the bodies, so it fails the
# staging check instead of passing as a source.
SOURCE_DECKS = {
    "uvlo-reference-study/klt/gen_startup_requests.py": (
        "uvlo-reference-study/klt/body-bandgap-trip.spice",
        "uvlo-reference-study/klt/body-bandgap-response.spice",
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
    requests and campaign specs (``_tracked_requests`` and
    ``_tracked_campaigns``) file these by directory, and the circuit bodies
    beside a generator (``_tracked_files``) are read straight off it.
    """
    listing = subprocess.run(
        ["git", "ls-files", "-z"], cwd=SIM, capture_output=True, check=True
    )
    return [os.fsdecode(raw) for raw in listing.stdout.split(b"\0") if raw]


def _tracked_json(prefix: str) -> dict[str, list[str]]:
    """The ``<prefix>*.json`` files git tracks under ``sim/``, by directory.

    The one filing behind ``_tracked_requests`` and ``_tracked_campaigns``.
    Keys and values are relative to ``sim/``; the values are sorted; only a
    directory with at least one is a key. Read from the index, as
    ``scripts/run_tests.py`` reads its module set, so a file is pinned by
    being committed, not by being listed here as well.
    """
    tracked: dict[str, list[str]] = {}
    for rel in _tracked_paths():
        path = pathlib.Path(rel)
        if path.name.startswith(prefix) and path.name.endswith(".json"):
            tracked.setdefault(path.parent.as_posix(), []).append(rel)
    return {directory: sorted(files) for directory, files in tracked.items()}


def _tracked_requests() -> dict[str, list[str]]:
    """The ``request-*.json`` files git tracks under ``sim/``, by directory.

    The request-only selector: the simulation requests alone, without the
    ``campaign-*.json`` specs ``_tracked_campaigns`` files beside them, for
    the checks that inspect the requests themselves.
    """
    return _tracked_json("request-")


def _tracked_campaigns() -> dict[str, list[str]]:
    """The ``campaign-*.json`` files git tracks under ``sim/``, by directory.

    ``_tracked_requests``'s sibling (issue #1331) for the ``klt sim``
    request documents a generator writes under a name the ``request-*.json``
    glob does not match: the study's seeded mismatch campaigns, the shared
    trip request over each candidate's trip body under the campaign's
    scheduling, Monte Carlo and sample-criteria fields (issues #555, #1183
    and #1219). Inputs of cited, append-only evidence like any request --
    the committed yield reports were measured against these specs -- and
    pinned the same way, off the index rather than a list typed beside the
    generator: a campaign is committed in its generator's directory, and
    the byte comparison holds the generator that owns that directory to
    exactly these, from a sandbox that staged none of them.
    """
    return _tracked_json("campaign-")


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

    Globbed off the working directory, an untracked draft beside the
    committed files would become a fixture before anyone had reviewed it.
    ``directory`` is under ``sim/``; which files are fixtures is the
    index's (``_tracked_paths``), and each comes back as its working-tree
    path, so a caller reads a staged addition or an edit as it stands
    there. The order is the glob's, and which files a caller reads, and
    what it holds them to, stay the caller's.
    """
    prefix = directory.relative_to(SIM).as_posix() + "/"
    return [
        SIM / rel
        for rel in sorted(_tracked_paths())
        if rel.startswith(prefix)
        and "/" not in rel[len(prefix) :]
        and rel.endswith(suffix)
    ]


def _generated_bodies(script_rel: str) -> tuple[str, ...]:
    """The circuit bodies a generator renders, relative to ``sim/``.

    ``GENERATED_BODIES``' entry for a generator it lists; for one
    ``SOURCE_DECKS`` names, every ``body-*.spice`` the index tracks
    directly beside it less its source decks (issue #1336). The one set
    the byte comparison, the staging check and the startup rename checks
    hold a generator to: for the study's, a body is pinned by being
    committed, not by being listed here as well, so a deck retired from the
    generator and left in the index is one it did not write rather than one
    no check names. Which files is the index's (``_tracked_files``), as
    for the requests; the bytes are read where each check reads them.
    """
    sources = SOURCE_DECKS.get(script_rel)
    if sources is None:
        return GENERATED_BODIES.get(script_rel, ())
    kept = {pathlib.Path(rel).name for rel in sources}
    directory = (SIM / script_rel).parent
    return tuple(
        path.relative_to(SIM).as_posix()
        for path in _tracked_files(directory, ".spice")
        if path.name.startswith("body-") and path.name not in kept
    )


def _written_json(
    root: pathlib.Path, prefix: str, directory: str = ""
) -> list[str]:
    """The ``<prefix>*.json`` files under ``root/directory``, each relative
    to ``root`` in posix form and sorted: the one glob, path form and
    ordering behind ``_written_requests`` and ``_written_campaigns``."""
    return sorted(
        path.relative_to(root).as_posix()
        for path in (root / directory).rglob(f"{prefix}*.json")
    )


def _written_requests(root: pathlib.Path, directory: str = "") -> list[str]:
    """The ``request-*.json`` files staged under ``root``, in sorted order.

    The glob, the relative path and the ordering are ``_written_json``'s
    alone, over the ``request-`` prefix given here, so which files count as
    generated requests has one place to change.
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
    return _written_json(root, "request-", directory)


def _written_campaigns(root: pathlib.Path, directory: str = "") -> list[str]:
    """The ``campaign-*.json`` files staged under ``root``, in sorted order.

    ``_written_requests``'s sibling for the request documents a generator
    writes under a name that glob does not match (``_tracked_campaigns``):
    the same ``root`` and ``directory``, so a caller lists a sandbox's
    campaigns exactly as it lists its requests, and the byte comparison --
    which scans the whole tree -- lists a campaign a generator wrote but
    nobody committed beside the committed ones, wherever in the sandbox it
    landed. The request-only selector stays ``_written_requests``', for the
    checks that inspect the simulation requests themselves.
    """
    return _written_json(root, "campaign-", directory)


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


def run_output_generator(
    sim: pathlib.Path, script: pathlib.Path, out: pathlib.Path
) -> subprocess.CompletedProcess[str]:
    """Run, into ``out``, a generator that takes an output directory.

    ``script`` is relative to ``sim``, and ``out`` is the generator's own
    positional argument; the working directory is left the test's own.
    Neither is ``_run_generator``'s, which runs a script from the staged
    ``sim/`` with no argument and sets its working directory there.

    The process comes back unchecked; each test keeps its own runs, output
    directories and assertions.
    """
    return subprocess.run(
        [sys.executable, "--", str(sim / script), str(out)],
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


def _compare_regenerated(
    case: unittest.TestCase,
    tmp: pathlib.Path,
    directory: str,
    moved: tuple[str, ...],
    campaigns: bool = False,
) -> dict[str, tuple[dict, dict]]:
    """Compare what a generator run in the sandbox ``tmp`` wrote in
    ``directory`` with what is committed there.

    The run must have written exactly the requests git tracks in
    ``directory``, and every request not named in ``moved`` keeps its
    committed bytes, each under a ``subTest`` naming it. Returns each of
    ``moved`` as JSON beside its committed document -- ``{name: (before,
    after)}``, in the listing's order -- for the caller's field assertions,
    which stay the caller's own.

    ``campaigns`` holds the directory's ``campaign-*.json`` specs to the
    same rules beside its requests: exactly the tracked ones written, each
    not named in ``moved`` byte for byte, each named one returned. Off by
    default, for the callers whose checks read the requests alone.
    """
    written = _written_requests(tmp, directory)
    tracked = _tracked_requests()[directory]
    if campaigns:
        written += _written_campaigns(tmp, directory)
        tracked += _tracked_campaigns()[directory]
    case.assertEqual(written, tracked)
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


def _regenerate_under_edit(
    case: unittest.TestCase,
    script_rel: str,
    directory: str,
    edit: Callable[[pathlib.Path], None],
    moved: tuple[str, ...],
    *,
    campaigns: bool = False,
) -> dict[str, tuple[dict, dict]]:
    """A generator run once in a sandbox under ``edit``, and compared.

    The one sequence behind every edit-a-shared-input regression: the
    startup timing edits (the dead-init pair's step, the slow ramp's stop,
    the brown-out fixture, the dead-init window and the stuck-rail timing),
    the release-crossing edit, the two UVLO regressions that edit shared
    inputs of their generator (the step-size edit and the trip-edge and
    ``FALLING_TYP`` edit of ``UvloTransientArgumentsHaveOneDefinition``), the
    drive-rail edit (``UvloRailRequestsTakeTheHarnessRailStimulus``) and the
    measurement renames. What each test reads back off its documents stays
    its own, and a refusal keeps its own launch, for an exit this helper
    would not accept.

    Given ``edit``, a ``_run_in_sandbox`` input, and ``moved``, the names
    of the requests the edit is expected to move, this launches the
    generator the once and hands the sandbox to
    ``_compare_regenerated``, whose checks and ``{name: (before, after)}``
    return are this function's own. Every call is a sandbox of
    its own, so no two calls share a run; an ``edit`` that applies two
    changes together, as the paired measurement renames do, gets the one
    launch.

    ``campaigns`` is ``_compare_regenerated``'s. A test that also reads the
    sandbox back calls ``_run_in_sandbox`` and that comparison itself.
    """
    tmp = _run_in_sandbox(case, script_rel, edit)
    return _compare_regenerated(case, tmp, directory, moved, campaigns)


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


def _load_uvlo_trip_generator():
    return _load_by_path(UVLO_KLT / "gen_requests.py", "uvlo_trip_gen_for_test")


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


def _deck_cards(body: pathlib.Path) -> list[str]:
    """The deck's cards: its lines below the comments."""
    return [
        line
        for line in body.read_text().splitlines()
        if line and not line.startswith("*")
    ]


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
