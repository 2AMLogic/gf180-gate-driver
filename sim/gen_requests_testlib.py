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
  ``SOURCE_DECKS`` and ``*_INPUTS`` listings derived from or standing beside
  it, ``STUDY_RESPONSES``, the reference study's candidate response
  requests keyed to each one's deck and DUT, and ``UNSHARDED_DRIVE_CORNERS``,
  the corner grid the PEX and post-layout drive requests are held to;
- the tracked-tree readers (``_tracked_*``, ``_written_*``), the request
  comparison (``_parse_request``) and the sandbox staging and launching
  helpers (``_mirror_*``, ``_run_*``, ``run_output_generator``,
  ``_stage_generator``, ``_install_above_entry_point``,
  ``_compare_regenerated``, ``_regenerate_under_edit``), the guarded edit
  of a sandbox file (``_replace_once``) and the two steps of the
  moved-schematic case (``_stage_moved_dut``, ``_expect_moved_dut``);
- ``EditedManifestSandbox``, the shared setup of the classes that edit a
  manifest and regenerate;
- ``_load_by_path`` for a fresh generator module and ``_load_harness`` for
  the harness module the tests patch;
- ``_seconds`` for SPICE times, the startup grids, observation window helpers,
  ``_retimed_trip`` for a trip request under an edge edit, ``_is_comment``,
  ``_deck_cards``, ``_uvlo_dut_lines`` and ``_assert_dut_swap``;
- ``DriveTransientEdit`` and ``OxideTransientEdit``, the transient-edit
  fixtures the drive and oxide-safety classes apply.

Standard library only, no ``klt``, no PDK and no ngspice, and nothing under
``sim/`` is written: every helper that runs a generator does so in a
temporary mirror of ``sim/`` or hands it a temporary output directory.
"""

from __future__ import annotations

import importlib.util
import json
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

# Found from SIM, so a test module run directly from any cwd resolves it.
sys.path.append(str(SIM.parent / "scripts"))
from tracked_paths import tracked_paths  # noqa: E402

from harness.corners import CORNERS  # noqa: E402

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

# The reference study's candidate response requests (issue #2432), one per
# ``Vbe``/``dVbe`` candidate and by file name beside the study's startup
# grid: each keyed to the body it runs and the DUT that body includes in
# place of the sign-off one. Typed here rather than read off the generator,
# and typed once: the builder-marker check, the DUT comparison, the stop,
# trigger and onset edits and the row renames all read these rows, so a
# candidate cannot keep its place in one check and drop out of another. A
# row left out fails the marker check in ``UvloGeneratorsShareTheTripRequest``,
# which allows the response builder's marker on these requests and the
# sign-off one alone.
STUDY_RESPONSES = {
    "request-bandgap-response.json": (
        "body-bandgap-response.spice",
        "../uvlo_bandgap_ref.spice",
    ),
    "request-bandgap-pdk-r-response.json": (
        "body-bandgap-pdk-r-response.spice",
        "../uvlo_bandgap_ref_pdk_r.spice",
    ),
}

# The generators registered for deck comparison, keyed to the hand-written
# source decks beside them, relative to sim/, that each reads and does not
# render (issue #1336). The bodies each renders are every ``body*.spice``
# the index tracks directly beside it less its source decks
# (``_generated_bodies``), so which decks those are is Git's to say and no
# list here names them (issue #2173): a deck it retires is not left
# committed unseen, and a new one needs no entry. They are pinned like the
# requests, since committed reports cite their exact bytes. The glob takes
# the PEX generator's ``body.spice``, the schematic bench's body with its two
# includes swapped (issue #1057), and the named variants; the PEX
# ``dut.spice`` wrapper falls outside it, and rail history's extracted decks
# sit one level below. The reference study's generator reads two source
# decks: its #457 pair's trip and response bodies (issue #1273), the text its
# trip and response variants take under each deck's own header and the
# boundary cards its startup grids take under theirs, the 1k, resized-mirror
# and mirror-length derivations included (issues #1293 and #1219). The
# input-transfer generator's hysteresis body is hand-written. The IN
# pull-down study's (issues #1209 and #1993) renders every circuit body from
# its own template, and the PEX, closure and rail-history generators read
# none beside them. Typed apart from the ``SCRIPT_INPUTS`` entries, which
# stage the source decks: a rendered deck added there is still one of the
# bodies, so it fails the staging check instead of passing as a source.
SOURCE_DECKS = {
    "uvlo-reference-study/klt/gen_startup_requests.py": (
        "uvlo-reference-study/klt/body-bandgap-trip.spice",
        "uvlo-reference-study/klt/body-bandgap-response.spice",
    ),
    "input-pulldown-study/klt/gen_requests.py": (),
    "gate-driver-core-drive-with-uvlo/klt/pex/gen_pex_requests.py": (),
    "gate-driver-core-uvlo-closure-test/klt/gen_requests.py": (),
    "gate-driver-core-drive-with-uvlo/klt/rail-history/gen_rail_history_requests.py": (),
    "input-transfer-characteristic/klt/gen_requests.py": (
        "input-transfer-characteristic/klt/body-hysteresis.spice",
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

# The whole ``corners`` object of every unsharded drive request, by tier: the
# PEX pair and both facets above. Five processes, three temperatures and the
# rails tied by index, so 45 nominal points and 15 stretch. Typed out on
# purpose, with each process's model sections taken from the harness by name
# and not from the request builder, so a request that runs other models under
# a corner's name differs from this (issue #2497). A new sweep axis has to be
# added here.
UNSHARDED_DRIVE_CORNERS = {
    tier: {
        "process": [
            {"name": name, "sections": list(CORNERS[name].sections)}
            for name in ("tt", "ff", "ss", "fs", "sf")
        ],
        "temperature_c": [-40.0, 27.0, 125.0],
        "supply_v": {"vsup_logic": vlogic, "vsup_drv": vdrv},
    }
    for tier, vlogic, vdrv in (
        ("nominal", [2.97, 3.3, 3.63], [4.5, 5.0, 5.5]),
        ("stretch", [3.3], [6.0]),
    )
}


def _tracked_paths(pathspec: str) -> list[str]:
    """The paths git tracks under ``sim/`` that ``pathspec`` selects,
    relative to ``sim/``.

    The one selection behind each tracked-fixture selector: the committed
    requests and campaign specs (``_tracked_requests`` and
    ``_tracked_campaigns``) and the circuit bodies beside a generator
    (``_generated_bodies``). The query is ``scripts/tracked_paths.py``'s,
    shared with ``scripts/run_tests.py``.
    """
    return tracked_paths(pathspec, cwd=SIM)


def _tracked_json(prefix: str) -> dict[str, list[str]]:
    """The ``<prefix>*.json`` files git tracks under ``sim/``, by directory.

    The one filing behind ``_tracked_requests`` and ``_tracked_campaigns``.
    Keys and values are relative to ``sim/``; the values are sorted; only a
    directory with at least one is a key. Read from the index, as
    ``scripts/run_tests.py`` reads its module set, so a file is pinned by
    being committed, not by being listed here as well.
    """
    tracked: dict[str, list[str]] = {}
    for rel in _tracked_paths(f":(glob)**/{prefix}*.json"):
        tracked.setdefault(pathlib.Path(rel).parent.as_posix(), []).append(rel)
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
# one, so ``_startup_infix`` must know them all.
STARTUP_PREFIXES = (*STARTUP_GRIDS, STARTUP_LMOS_INFIX)


def _startup_prefix(infix: str) -> str:
    """The file-name prefix of one grid's startup requests."""
    return f"request-startup-{infix}-" if infix else "request-startup-"


def _startup_infix(name: str) -> str | None:
    """The infix of the grid that owns a request file name -- the one of
    ``STARTUP_PREFIXES`` with the longest matching ``_startup_prefix``, empty
    for the committed grid -- or ``None`` for a name no grid owns."""
    matches = [
        infix
        for infix in STARTUP_PREFIXES
        if name.startswith(_startup_prefix(infix))
    ]
    return max(matches, key=lambda i: len(_startup_prefix(i)), default=None)


def _grid_twin(name: str, infix: str) -> str:
    """A committed startup request's twin in the grid ``infix`` names: the
    same request over the grid whose decks carry the infix."""
    if _startup_infix(name) != "":
        raise ValueError(f"{name} is not a committed-grid startup request")
    return _startup_prefix(infix) + name.removeprefix(_startup_prefix(""))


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
    the study directory's entries the grid owns (``_startup_infix``), and
    returns each as the path of the working-tree file the checks read. Only
    which files are read: what a check holds them to, the twelve-count
    included, stays the check's own.

    ``infix`` is one of ``STARTUP_PREFIXES``: the committed gate-3 grid's
    requests alone by default -- a candidate's grid is not the committed
    grid's thirteenth member -- or another grid's own.
    """
    directory = STARTUP_KLT.relative_to(SIM).as_posix()
    return [
        SIM / rel
        for rel in _tracked_requests()[directory]
        if _startup_infix(pathlib.Path(rel).name) == infix
    ]


# The file name of a circuit body, rendered or hand-written: the one pattern
# the index selection (``_generated_bodies``) and the sandbox selection
# (``_written_bodies``) both glob for directly beside a generator.
BODY_PATTERN = "body*.spice"


def _less_source_decks(rels: Iterable[str], script_rel: str) -> tuple[str, ...]:
    """``rels`` less the source decks ``SOURCE_DECKS`` names for
    ``script_rel``, sorted: the one exclusion behind ``_generated_bodies``
    and ``_written_bodies``, so the two cannot disagree on which paths are
    sources. Both sides are relative to the tree's root, ``sim/`` or a
    sandbox of it."""
    return tuple(sorted(set(rels).difference(SOURCE_DECKS[script_rel])))


def _generated_bodies(script_rel: str) -> tuple[str, ...]:
    """The circuit bodies a generator renders, relative to ``sim/``.

    For a generator ``SOURCE_DECKS`` names, every ``body*.spice`` the index
    tracks directly beside it less its source decks (issue #1336); none for
    any other. The one set the byte comparison, the staging check and the
    startup rename checks hold a generator to: a body is pinned by being
    committed, not by being listed here as well, so a deck retired from the
    generator and left in the index is one it did not write rather than one
    no check names. Which files is the index's (``_tracked_paths``), as
    for the requests; the bytes are read where each check reads them.
    """
    if script_rel not in SOURCE_DECKS:
        return ()
    directory = pathlib.Path(script_rel).parent.as_posix()
    return _less_source_decks(
        _tracked_paths(f":(glob){directory}/{BODY_PATTERN}"), script_rel
    )


def _written_bodies(root: pathlib.Path, script_rel: str) -> tuple[str, ...]:
    """The ``body*.spice`` files under ``root`` directly beside
    ``script_rel``, less its ``SOURCE_DECKS`` entry, relative to ``root`` in
    posix form and sorted.

    ``_generated_bodies``' counterpart for a sandbox. That selection is the
    index's, so a deck removed from Git and still rendered is not in it;
    comparing the two sets is what names it (issue #1993). The source decks
    are left out because the sandbox holds staged copies the generator did
    not write.
    """
    directory = root / pathlib.Path(script_rel).parent
    return _less_source_decks(
        (
            path.relative_to(root).as_posix()
            for path in directory.glob(BODY_PATTERN)
        ),
        script_rel,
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
    comparison and the shared refusal check
    (``EditedManifestSandbox._assert_refusal_writes_no_requests``) scan the
    whole tree to catch a stray request, an edited-input test its
    generator's directory, and a refusal test with a check of its own the
    facet whose generator it refuses.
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
    ``_run_generator`` runs from the staged ``sim/`` directory.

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
    sim: pathlib.Path, script_rel: str, *args: str
) -> subprocess.CompletedProcess[str]:
    """Run a generator from the staged sim/ tree and capture its output."""
    # Normal script invocation keeps the generator's directory on sys.path.
    return subprocess.run(
        [sys.executable, str(sim / script_rel), *args],
        cwd=sim,
        capture_output=True,
        text=True,
        check=False,
    )


def run_output_generator(
    sim: pathlib.Path, script: pathlib.Path, out: pathlib.Path, *args: str
) -> subprocess.CompletedProcess[str]:
    """Run, into ``out``, a generator that takes an output directory.

    ``script`` is relative to ``sim``, and ``out`` is the generator's own
    positional argument, which any ``args`` -- its own options -- follow;
    the working directory is left the test's own. ``_run_generator`` sets
    its working directory to the staged ``sim/``.

    The process comes back unchecked; each test keeps its own runs, output
    directories and assertions.
    """
    return subprocess.run(
        [sys.executable, "--", str(sim / script), str(out), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def _replace_once(
    case: unittest.TestCase, path: pathlib.Path, old: str, new: str
) -> None:
    """Rewrite ``path`` with its single ``old`` replaced by ``new``.

    The guarded edit of a sandbox file, whichever test makes it (issue
    #2324): ``path`` must hold ``old`` exactly once, and any other count
    fails ``case`` before the file is written.
    """
    text = path.read_text()
    case.assertEqual(text.count(old), 1, f"{path.name} should carry {old!r} once")
    path.write_text(text.replace(old, new))


# The moved-schematic case (issue #2303), staged alike for the attribution
# CLI and the UVLO override study: the schematic DUT fragment stays where it
# is, and a marked copy under another name is what the schematic deck
# includes and the harness expects. Both generators validate the deck's DUT
# include and then open the fragment themselves; one that kept a path of its
# own would pass the lookup and go on reading the original, still on disk,
# so only the marker and the copy's name in what it writes say which file it
# read. Both paths are relative to the repository root. The original's is
# typed out on purpose: it is what the edits look for in the staged deck and
# harness, not something read back from the harness under test.
#
# The UVLO closure test's and the IN pull-down study's generators open
# neither file: each writes the harness's path into the decks it renders
# (issue #2325). Their case is the second step alone, ``_expect_moved_dut``
# in a sandbox that holds no schematic deck and no fragment.
SCHEMATIC_DUT = "design/netlist/gate_driver_core.spice"
MOVED_DUT = "design/netlist/gate_driver_core_moved.spice"
MOVED_DUT_MARKER = "* the schematic DUT under another name (issue #2303)\n"


def _stage_moved_dut(case: unittest.TestCase, root: pathlib.Path) -> None:
    """Keep a sandbox's schematic DUT and include a marked copy in its deck.

    ``root`` is the sandbox's repository root: it holds the fragment at
    ``SCHEMATIC_DUT`` and the schematic deck under ``sim/``. The copy at
    ``MOVED_DUT`` is ``MOVED_DUT_MARKER`` above the fragment's text, and the
    deck's one DUT include card is respelled for it; the deck's header
    comment, which names the fragment in prose, is left as it is. The
    harness still expects the original here, so a generator run at this
    point must refuse the deck. ``_expect_moved_dut`` completes the move.
    """
    original = root / SCHEMATIC_DUT
    (root / MOVED_DUT).write_text(MOVED_DUT_MARKER + original.read_text())
    deck = root / "sim" / "gate-driver-core-drive-with-uvlo/klt/body.spice"
    _replace_once(
        case, deck, f'"../../../{SCHEMATIC_DUT}"', f'"../../../{MOVED_DUT}"'
    )


def _expect_moved_dut(case: unittest.TestCase, root: pathlib.Path) -> None:
    """Respell the schematic DUT's path in a sandbox's harness for the copy.

    The staged ``harness/schematic_deck.py`` must spell the path exactly
    once: that one string is what the deck's expected include card and each
    generator's own path to the fragment are derived from, so a second
    spelling there would be a second file the two could disagree about.
    """
    _replace_once(
        case, root / "sim" / "harness/schematic_deck.py", SCHEMATIC_DUT, MOVED_DUT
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
) -> pathlib.Path:
    """Run one generator in a temp mirror of ``sim/``; return that tree.

    The one setup behind every isolated-generator run -- the temporary
    tree, the one-generator mirror, the generator subprocess and its failure
    message -- so how an isolated CLI is staged, run or reported has one
    place to change. The mirror holds the harness and ``script_rel`` alone,
    staged by ``_stage_generator``. The test case owns cleanup and can use
    ``edit`` to change the mirrored inputs before the generator runs.
    """
    tmp = _stage_generator(case, script_rel)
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
    not named in ``moved`` byte for byte, each named one returned. A
    directory that tracks none must write none. Off by default, for the
    callers whose checks read the requests alone.
    """
    written = _written_requests(tmp, directory)
    tracked = _tracked_requests()[directory]
    if campaigns:
        written += _written_campaigns(tmp, directory)
        tracked += _tracked_campaigns().get(directory, [])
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
    edit: Callable[[pathlib.Path], None],
    moved: tuple[str, ...],
    *,
    campaigns: bool = False,
) -> dict[str, tuple[dict, dict]]:
    """Run the edited generator once and compare the fixtures in its directory.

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
    directory = pathlib.PurePosixPath(script_rel).parent.as_posix()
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

    ``_wrap_parser`` is the shared transient parser fixture: it rewrites
    the sandbox's ``harness/klt_drive.py`` so ``transient_analysis``
    appends a zero start time to the ``args`` it returns, and adds a
    test-only field under ``mark``, so a request's ``analysis`` shows
    whether it took its command, timing arguments and all, through that
    parser. ``DriveRequestsFollowTheManifestUvloProbes`` passes its mark
    and ``OxideSafetyRequestsFollowTheManifestMeasCards`` passes none.

    ``_attribution_refuses`` is the attribution CLI's refusal check on a
    tree the registry CLIs have already refused in: it stages the
    attribution inputs beside the edited manifest or deck rather than a
    second sandbox, and keeps the nonzero exit, the diagnostic and the
    empty output directory in one place for
    ``GeneratorsRejectMalformedTransientCommands``,
    ``DriveRequestsFollowTheManifestUvloProbes`` and
    ``Item7GeneratorsShareTheSourceIncludeLookup``.

    ``_assert_refusal_writes_no_requests`` is a registry generator's own
    refusal check (issue #2421): it keeps the nonzero exit with the CLI's
    output in the failure message, the named stderr fragments, a sandbox
    that holds no request and, for a generator ``SOURCE_DECKS`` names, no
    circuit body beside it in one place for those three classes,
    ``OxideSafetyRequestsFollowTheManifestMeasCards``,
    ``OxideSafetyRequestsUseTheSharedBoundResolver`` and
    ``PexBodyFollowsTheSchematicDeck``, which stands here for this check
    and keeps its own ``_stage_generator`` trees.
    """

    SCRIPTS = SCRIPTS

    def _sandbox(
        self,
        *edits,
        attribution: bool = False,
        scripts: Iterable[str] | None = None,
    ) -> tuple[pathlib.Path, pathlib.Path]:
        """A fresh mirror of the repo whose manifests ``edits`` have rewritten.

        ``edits`` are ``(slug, edit, ...)`` groups: a facet and one or more
        edits of its ``testbench/tb.json``, which is read once, rewritten in
        place by each ``edit`` in the order given, and written once, so a
        group's later edits see its earlier ones. Returns ``(root, sim)``: the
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
        for slug, *group in edits:
            tb_path = sim / slug / "testbench" / "tb.json"
            tb = json.loads(tb_path.read_text())
            for edit in group:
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

    def _wrap_parser(self, sim: pathlib.Path, mark: str | None = None) -> None:
        """Wrap ``transient_analysis`` in the sandbox's ``harness/klt_drive.py``.

        The one parser wrapper behind the two suites that read the shared
        parser's reach off what a generator writes:
        ``DriveRequestsFollowTheManifestUvloProbes`` over all 17 drive
        requests and ``OxideSafetyRequestsFollowTheManifestMeasCards`` over
        both oxide-safety `wave` steps. The wrapper calls the real parser,
        appends a zero start time to the ``args`` it returns and, given
        ``mark``, adds that field to the ``analysis`` as well, so a request
        whose ``analysis`` carries them took its command through that
        module's parser -- bound by ``from harness.klt_drive import
        transient_analysis`` or read off the module at the call, the
        wrapper being the name both resolve to once the module has run --
        and one whose ``analysis`` was assembled off the manifest, or
        anywhere but that function, did not, its bytes matching or not. The
        timing edit catches what a marker alone cannot: a writer that keeps
        the parser's result but rebuilds its timing arguments off the
        manifest leaves the manifest's ``args``, with no zero start time,
        under the marker. A generator carrying a copy of the parser never
        reaches the sandbox's. Call it after ``_sandbox`` and before the
        generators run.
        """
        extra = f", {mark!r}: True" if mark is not None else ""
        klt_drive = sim / "harness" / "klt_drive.py"
        klt_drive.write_text(
            klt_drive.read_text()
            + "\n\n_transient_analysis = transient_analysis\n"
            "\n\n"
            "def transient_analysis(tb):\n"
            "    analysis = _transient_analysis(tb)\n"
            f'    return {{**analysis, "args": analysis["args"] + " 0"{extra}}}\n'
        )

    def _attribution_refuses(
        self, root: pathlib.Path, named: str, fault: str
    ) -> None:
        """The attribution CLI refuses the schematic bench staged under
        ``root`` and writes nothing.

        ``root`` is a ``_sandbox`` tree whose manifest or deck is edited and
        whose registry CLIs have already refused there: the attribution
        inputs are added to that tree here rather than the fault staged a
        second time for the CLI alone, and the CLI runs into a fresh output
        directory. The faults it checks this way -- a bare ``tran`` command,
        a lockout probe without exactly one FIND command, a source include
        lost, commented out or doubled -- must leave no derived poly DUT
        behind either, so the listing is ``_written_files``: no file at
        all. ``fault`` names the edit in the failure message; ``named`` is
        what the refusal's stderr carries.
        """
        _mirror_attribution(root)
        out = root / "attribution-out"
        proc = _run_attribution(root, out)
        self.assertNotEqual(
            proc.returncode,
            0,
            "gen_attribution_requests.py accepted a schematic bench with "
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

        The one run and refusal check behind a registry generator's
        rejected inputs: the oxide-safety generator's edited manifests, a
        malformed transient command or lockout probe in a drive or
        oxide-safety manifest, and a source include the PEX generator
        cannot place. Each must stop the CLI before a write. It requires a
        nonzero exit -- with the CLI's output in the failure message, so an
        accepted input reports what the CLI said, not a bare return code --
        every one of ``fragments`` in its stderr, and no ``request-*.json``
        anywhere under ``sim``, wherever a refused run would have left one.
        For a generator ``SOURCE_DECKS`` names it also requires no rendered
        ``body*.spice`` beside the script (``_written_bodies``, issue
        #2421): the PEX generator renders its body before it checks the
        command or the probe, so a body written where it is rendered would
        outlive a refusal that left no request. ``edit`` names the edit in
        the failure message; ``fragments`` are what the refusal's stderr
        carries.

        Both listings are held empty, so the sandbox must hold neither
        before the run: the caller stages the generators it launches and no
        other -- the rail-history generator's inputs include the PEX body --
        and names the case in its ``subTest``, so each edit keeps a CLI run
        of its own. ``_attribution_refuses`` lists every file of an output
        directory, and ``_assert_refusal_preserves_both_requests`` seeds
        the requests and holds a refusal to their seeded bytes.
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
            _written_requests(sim), [], f"{edit} must leave no requests"
        )
        if script in SOURCE_DECKS:
            self.assertEqual(
                _written_bodies(sim, script),
                (),
                f"{edit} must leave no circuit body beside {script}",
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


_TIME_EXPONENT = {"n": -9, "u": -6, "m": -3}


def _seconds(literal: str) -> Decimal:
    # Equivalent times such as 1100u and 1.1m must compare equal.
    return Decimal(literal[:-1]).scaleb(_TIME_EXPONENT[literal[-1]])


# A ``.meas`` observation window; the groups are its two endpoints.
_WINDOW = re.compile(r"FROM=(\S+) TO=(\S+)")

# The startup stimuli that grade the below-window output state: the two
# stuck rails below the window, the 2.0 V dead-init case and its MKICK-deleted
# negative control (issue #737).
STARTUP_BELOW_WINDOW_REQUESTS = {
    "request-startup-hold-2v0.json",
    "request-startup-hold-3v0.json",
    "request-startup-deadinit-2v0.json",
    "request-startup-deadinit-2v0-nokick.json",
}

# The five power-on ramps grade the settled lockout average as the
# released end state (issue #999).
STARTUP_RAMP_REQUESTS = {
    "request-startup-ramp-slow.json",
    "request-startup-ramp-harness.json",
    "request-startup-ramp-fast.json",
    "request-startup-ramp-vfast.json",
    "request-startup-ramp-1ns.json",
}


def _window_ends(request: dict) -> list[str]:
    """The ``TO=`` end of every windowed row of a request, in row order."""
    return [
        end
        for row in request["measurements"]
        for _, end in _WINDOW.findall(row["spice"])
    ]


def _window_starts(request: dict) -> list[str]:
    """The ``FROM=`` start of every windowed row of a request, in row order."""
    return [
        start
        for row in request["measurements"]
        for start, _ in _WINDOW.findall(row["spice"])
    ]


def _rewindowed(row: dict, start: str | None, stop: str | None) -> dict:
    """A measurement row as a window edit leaves it: every window of it
    starts at ``start`` and ends at ``stop`` where each is given, and keeps
    its own endpoint where it is ``None``."""

    def moved(match: re.Match) -> str:
        origin, end = match.groups()
        if start is not None:
            origin = start
        return f"FROM={origin} TO={stop or end}"

    return {**row, "spice": _WINDOW.sub(moved, row["spice"])}


def _retimed_trip(
    case: unittest.TestCase, baseline: dict, old_peak: str, peak: str, stop: str
) -> dict:
    """A trip request as a move of its triangle's edge leaves it.

    ``baseline`` is a request timed to a triangle that peaks at ``old_peak``;
    the return is that document timed to one that peaks at ``peak`` and is
    back at zero at ``stop``, each a SPICE time as a request spells it
    (``200u``). Two things move: the falling-crossing search starts at the
    new peak, and the transient stops at the return to zero. The step is the
    10 ns typed here whatever the window, so a request whose resolution
    follows its ramp fails the caller's comparison (issue #2380), and every
    other field, row, limit and corner is ``baseline``'s own.

    ``baseline`` must carry one ``falling_trip_v`` row and one
    ``rising_trip_v`` row, each a card reading ``.meas tran <its own name>
    FIND v(VDD_DRV) WHEN v(lockout)=<the shared level>`` and then its
    crossing clause alone. The falling search takes ``RISE=1`` -- lockout
    rises as the supply falls -- with ``TD=<old_peak>``, in either order; the
    rising search takes ``FALL=1`` and nothing else. Two rows timing one
    crossing read the same trip twice, meet their bounds and report no
    hysteresis (issue #2479), so a row that is missing, repeated, labelled
    apart from its name, timed to another peak, run together with the clause
    before its ``TD`` or set to the other crossing fails ``case``: an
    expectation built on it would say nothing about the edit, whether or not
    the generator and its committed output agree. The document is parsed
    JSON, ``json.loads``'s or ``_parse_request``'s alike. A caller that also
    swaps the netlist does so on what this returns.
    """
    rows = baseline["measurements"]
    falling = [row for row in rows if row["name"] == "falling_trip_v"]
    rising = [row for row in rows if row["name"] == "rising_trip_v"]
    case.assertEqual(len(falling), 1, "a trip request has one falling_trip_v row")
    case.assertEqual(len(rising), 1, "a trip request has one rising_trip_v row")
    level = f"v(lockout)={_load_harness('uvlo_levels').LOCKOUT_LEVEL_V:g}"

    def clause(row: dict) -> list[str]:
        """A trip card's crossing clause: its tokens after ``.meas tran
        <name> FIND v(VDD_DRV) WHEN <level>``, the label being the row's own
        name."""
        name = row["name"]
        tokens = row["spice"].split()
        head = [".meas", "tran", name, "FIND", "v(VDD_DRV)", "WHEN", level]
        case.assertEqual(
            tokens[: len(head)],
            head,
            f"{name} should read '.meas tran {name} FIND v(VDD_DRV) WHEN {level}'",
        )
        return tokens[len(head) :]

    case.assertCountEqual(
        clause(falling[0]),
        ["RISE=1", f"TD={old_peak}"],
        f"the falling search should wait for TD={old_peak} and time lockout's "
        "rising crossing, each stated once",
    )
    case.assertCountEqual(
        clause(rising[0]),
        ["FALL=1"],
        "the rising search should time lockout's falling crossing alone",
    )
    return {
        **baseline,
        "analysis": {"kind": "tran", "args": f"10n {stop}"},
        "measurements": [
            {**row, "spice": row["spice"].replace(f"TD={old_peak}", f"TD={peak}")}
            if row is falling[0]
            else row
            for row in rows
        ],
    }


def _is_comment(line: str) -> bool:
    """Whether ngspice skips the line: it runs ``*#`` as a control command,
    indented or not."""
    text = line.lstrip()
    return text.startswith("*") and not text.startswith("*#")


def _deck_cards(body: pathlib.Path) -> list[str]:
    """The deck's cards: its lines below the comments."""
    return [
        line
        for line in body.read_text().splitlines()
        if line and not _is_comment(line)
    ]


def _uvlo_dut_lines(
    case: unittest.TestCase, name: str, *, default: str | None = None
) -> list[str]:
    """Check the study DUT's header and keep every line from the marker on.

    The commented subcircuit marker does not disable circuitry above it.
    Only the mirror sweep declares a parameter there, and a later declaration
    would override its default.
    """
    lines = (STARTUP_KLT.parent / name).read_text().splitlines()
    markers = [
        i for i, line in enumerate(lines) if line.startswith("*.subckt uvlo ")
    ]
    case.assertEqual(len(markers), 1, f"{name} needs one *.subckt uvlo marker")
    start = markers[0]
    header_cards = [
        line
        for line in lines[:start]
        if line.strip() and not _is_comment(line)
    ]
    case.assertEqual(header_cards, [] if default is None else [default], name)
    body = lines[start:]
    if default is not None:
        for line in body:
            case.assertNotRegex(line, r"(?i)^\s*\.param\b", name)
    return body


def _assert_dut_swap(
    case: unittest.TestCase,
    baseline: pathlib.Path,
    candidate: pathlib.Path,
    old_dut: str,
    new_dut: str,
) -> None:
    """The candidate adds a comment header and swaps only the DUT include."""
    expected = baseline.read_text().splitlines()
    actual = candidate.read_text().splitlines()
    include = f'.include "{old_dut}"'
    case.assertEqual(
        expected.count(include), 1, f"{baseline.name} should carry {include} once"
    )
    expected[expected.index(include)] = f'.include "{new_dut}"'

    header_size = len(actual) - len(expected)
    case.assertGreater(header_size, 0, f"{candidate.name} needs a header")
    case.assertTrue(
        all(_is_comment(line) for line in actual[:header_size]),
        f"{candidate.name} adds non-comment lines above {baseline.name}",
    )
    case.assertEqual(actual[header_size:], expected, candidate.name)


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
