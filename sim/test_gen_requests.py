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
which committed files each generator is held to. Its measurement check (issue
#2493) reads every tracked request and campaign off the index and holds each
scope -- the document and each of its analysis steps -- to naming each row
once, and each row carrying a ``.meas`` card to opening it with its own name.
``RenderedDecksNameTheHarnessSchematic`` moves the schematic's path in the
harness and reads two generators' decks back (issue #2325).

Two conventions run through the per-area checks that stand beside the byte
comparison, in the sibling modules ``sim/test_gen_requests_uvlo.py``,
``sim/test_gen_requests_startup.py``, ``sim/test_gen_requests_drive.py`` and
``sim/test_gen_requests_oxide.py``. The byte comparison holds each request to
what its generator writes today, so it cannot see a value typed twice within one
generator move in one place and not the other: those classes read the parity off
the committed requests, then edit a sandbox input and read the requests back.
And they verify by output, not source shape (the operator's ruling, #796): a
check reads what a path writes or renders, never how its source imports or spells
a constant. Each class's docstring carries its own rationale. The sandbox,
loader and regression helpers those modules share with this one are
``sim/gen_requests_testlib.py``'s, and no test module imports another.

This file lives at ``sim/`` rather than inside one testbench's ``klt/`` directory
because the generators it runs live under multiple testbenches.

Each generator writes into ``Path(__file__).resolve().parent``, so the test
mirrors the parts of ``sim/`` they need into a temp tree -- the ``harness``
package plus the generator scripts at their real relative paths, and the inputs
``SCRIPT_INPUTS`` names for each -- and runs them there as subprocesses. The
byte comparison mirrors one generator at a time, holding the harness and that
script alone (issue #750), so a generator that reaches into another
testbench's ``klt/`` fails on its own merits, and refuses before the launch a
mirror that already holds a file the generator is about to be held to (issue
#2455). Nothing under ``sim/`` is written by this test.
"""

from __future__ import annotations

import errno
import json
import os
import pathlib
import shutil
import sys
import tempfile
import unittest
from unittest import mock


SIM = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(SIM))

import gen_requests_testlib  # noqa: E402
from gen_requests_testlib import (  # noqa: E402
    CORE_KLT,
    MOVED_DUT,
    SCHEMATIC_BENCH_INPUTS,
    SCHEMATIC_DUT,
    SCRIPT_INPUTS,
    SCRIPTS,
    SOURCE_DECKS,
    EditedManifestSandbox,
    _expect_moved_dut,
    _generated_bodies,
    _mirror_attribution,
    _mirror_generators,
    _run_in_sandbox,
    _stage_generator,
    _tracked_campaigns,
    _tracked_requests,
    _written_bodies,
    _written_campaigns,
    _written_files,
    _written_requests,
)
from harness.schematic_deck import cards, include_target  # noqa: E402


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
    ``_mirror_attribution``. What each generator's own sandbox holds before
    its launch is the byte comparison's as well (issue #2455): the script
    and the files ``SCRIPT_INPUTS`` names for it alone, none of them a file
    the run is then held to have written.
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


class GeneratorsReproduceCommittedRequests(unittest.TestCase):
    """Every registered generator reproduces the files git tracks beside it.

    The byte comparison the module docstring exists for: each generator in
    ``SCRIPTS`` runs alone in a sandbox and must write exactly the
    ``request-*.json`` files ``git ls-files`` tracks in its own directory,
    each byte for byte. The owned set is read off the index rather than
    typed out beside ``SCRIPTS``: a request a generator writes but nobody
    commits fails, so does a committed request its generator no longer
    writes, and so does a ``request-*.json`` tracked under ``sim/`` beside
    no registered generator. The ``campaign-*.json`` specs a generator
    writes under another name are discovered and held the same way
    (issue #1331; ``_tracked_campaigns``, ``_written_campaigns``): exactly
    the ones the index tracks in its directory, wherever in the sandbox
    they land, each byte for byte from a sandbox that held none of them
    before the run. The circuit bodies a generator renders are pinned like
    the requests: those of each generator in ``SOURCE_DECKS`` are the
    ``body*.spice`` files the index tracks beside it less its source decks
    (issues #1336, #1993 and #2173; ``_generated_bodies``), so a deck
    retired from the generator and left committed fails as not written,
    and one removed from Git but still rendered fails as not committed
    (``_written_bodies``).

    No file of the three families is read back as a copy (issues #2232
    and #2455). Before each launch the sandbox is checked as staged: it
    holds no request, campaign spec or rendered body the generator is about
    to be held to, and beside the harness exactly the script and the files
    ``SCRIPT_INPUTS`` names for it. An output listed among its own
    generator's inputs would be copied in ahead of the run and pass the
    file-name and byte comparisons after the generator stopped writing it;
    here it fails before the subprocess starts, naming the script and the
    file. The bodies are the index's less the ``SOURCE_DECKS`` entry, typed
    apart from ``SCRIPT_INPUTS``, so a rendered deck added to the inputs is
    still one of the bodies and is refused rather than passing as a source.

    The PEX generator's sandbox holds no item-5 CLI: the schematic request
    builder and PEX probe filter it needs are ``harness/klt_drive.py``'s.

    The other tests read the committed tree alone -- against a patched
    index, typed-out axes and the schematic manifest's bounds.
    """

    #: The study's generator, whose bodies are the index's (issue #1336).
    STARTUP = "uvlo-reference-study/klt/gen_startup_requests.py"

    def assert_writes_exactly_the_tracked_bodies(
        self, tmp: pathlib.Path, script_rel: str, bodies: tuple[str, ...]
    ) -> None:
        written = set(_written_bodies(tmp, script_rel))
        expected = set(bodies)
        self.assertEqual(
            written,
            expected,
            f"{script_rel} does not write exactly the body*.spice files "
            f"tracked beside it: {sorted(written - expected)} written but not "
            f"committed; {sorted(expected - written)} committed but no longer "
            "written. A committed request may name an uncommitted one as its "
            "netlist.",
        )

    def assert_reproduces_committed_files(
        self,
        tmp: pathlib.Path,
        script_rel: str,
        rels: tuple[str, ...] | list[str],
        mismatch: str,
    ) -> None:
        for rel in rels:
            produced = tmp / rel
            committed = SIM / rel
            self.assertTrue(
                produced.is_file(),
                f"{script_rel} did not write {rel}",
            )
            self.assertEqual(
                produced.read_bytes(),
                committed.read_bytes(),
                f"{script_rel} no longer reproduces {rel} byte-for-byte. {mismatch}",
            )

    def test_each_generator_reproduces_its_committed_files_byte_for_byte(self) -> None:
        tracked = _tracked_requests()
        campaigns = _tracked_campaigns()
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
        for kind, listing in (
            ("request-*.json", tracked),
            ("campaign-*.json", campaigns),
        ):
            unowned = sorted(
                rel
                for directory, files in listing.items()
                if directory not in owners
                for rel in files
            )
            self.assertEqual(
                unowned,
                [],
                f"{kind} files are tracked under sim/ beside no generator in "
                "SCRIPTS, so nothing pins them to one. Every committed one is an "
                "input of cited sign-off evidence: run their generator here "
                "(register it as a key of SCRIPT_INPUTS, beside the files it "
                "reads outside the harness), or stop committing them.",
            )
        for script_rel in SCRIPTS:
            directory = pathlib.Path(script_rel).parent.as_posix()
            with self.subTest(generator=script_rel):
                outputs = tracked.get(directory, [])
                specs = campaigns.get(directory, [])
                bodies = _generated_bodies(script_rel)

                def assert_stages_inputs_alone(tmp: pathlib.Path) -> None:
                    for rel in (*outputs, *specs, *bodies):
                        self.assertFalse(
                            (tmp / rel).exists(),
                            f"{script_rel}'s sandbox was staged with {rel}, so a byte "
                            "comparison would read a copy and not what the generator wrote",
                        )
                    staged = [
                        rel
                        for rel in _written_files(tmp)
                        if not rel.startswith("harness/")
                    ]
                    self.assertEqual(
                        staged,
                        sorted((script_rel, *SCRIPT_INPUTS[script_rel])),
                        f"{script_rel}'s sandbox does not hold, beside the harness, "
                        "exactly the script and the files SCRIPT_INPUTS names for it",
                    )

                tmp = _run_in_sandbox(self, script_rel, edit=assert_stages_inputs_alone)
                for kind, expected, listing in (
                    ("request-*.json", outputs, _written_requests(tmp)),
                    ("campaign-*.json", specs, _written_campaigns(tmp)),
                ):
                    written = set(listing)
                    self.assertEqual(
                        written,
                        set(expected),
                        f"{script_rel} does not write exactly the {kind} files "
                        f"tracked in its own directory: "
                        f"{sorted(written - set(expected))} written but not "
                        f"committed; {sorted(set(expected) - written)} committed "
                        "but no longer written. An uncommitted one is an unpinned "
                        "input of sign-off evidence; a committed one its generator "
                        "no longer writes is one nobody can regenerate.",
                    )
                self.assert_reproduces_committed_files(
                    tmp,
                    script_rel,
                    (*outputs, *specs),
                    "The committed requests and campaign specs are inputs of "
                    "cited, append-only sign-off evidence: either the generator "
                    "(or the shared harness/klt_request.py scaffolding it "
                    "builds on) regressed, or the change is deliberate and the "
                    "evidence measured against the old request must be re-run "
                    "and re-cited.",
                )
                if script_rel in SOURCE_DECKS:
                    self.assert_writes_exactly_the_tracked_bodies(
                        tmp, script_rel, bodies
                    )
                    self.assert_reproduces_committed_files(
                        tmp,
                        script_rel,
                        bodies,
                        "The committed body is an input of cited, append-only "
                        "sign-off evidence, its sha256 recorded in the report that "
                        "measured it: either the generator regressed, or the "
                        "schematic deck it renders from moved, or the change is "
                        "deliberate and the evidence measured against the old body "
                        "must be re-run and re-cited.",
                    )

    def test_each_request_s_measurements_are_uniquely_named_and_labelled_by_that_name(
        self,
    ) -> None:
        """Off the committed files: every tracked request and campaign, and
        each of its analysis steps, names each measurement once, and a row
        that carries a ``.meas`` card opens it with its own ``name``.

        ``harness/klt_request.measurement`` writes a row's SPICE label from
        its name, so the two agree until one is typed apart from the other;
        the committed files were held to that parity over the UVLO startup
        and trip requests alone. The byte comparison holds each request to
        what its generator writes today, so both of issue #2493's edits
        regenerated through it with every test green: the input hysteresis
        ramps named their falling crossing ``indrv_r`` as well as the rising
        one -- each step losing the ``indrv_f`` its graded width still
        reads -- and the logic-rail control's ``out_peak_v`` label was
        respelled alone, the name ``excursions.py`` reads the peak by.

        Read off the index (``_tracked_requests``, ``_tracked_campaigns``)
        and reported by filename and step. Each ramp step reuses the names
        its sibling steps do, so every scope -- the document and each of its
        analysis steps -- starts a fresh set. Other benches report rows klt
        evaluates from an expression or a crossing series rather than a
        ``.meas`` card, so only a row carrying ``spice`` is held to its
        label; the UVLO startup, trip and response requests, which carry
        nothing else, are held to carrying it in
        ``sim/test_gen_requests_uvlo.py``.
        """
        for listing in (_tracked_requests(), _tracked_campaigns()):
            for files in listing.values():
                for rel in files:
                    document = json.loads((SIM / rel).read_text())
                    for step, scope in (
                        (None, document),
                        *(
                            (entry["name"], entry)
                            for entry in document.get("analysis_steps", ())
                        ),
                    ):
                        where = rel if step is None else f"{rel}, step {step}"
                        with self.subTest(request=rel, step=step):
                            seen = set()
                            for row in scope["measurements"]:
                                name = row["name"]
                                self.assertNotIn(
                                    name,
                                    seen,
                                    f"{where}: two rows named {name}; a row or "
                                    "expression reading that name reaches one of "
                                    "them, and the name the other was meant to "
                                    "carry is gone",
                                )
                                seen.add(name)
                                if "spice" in row:
                                    self.assertTrue(
                                        row["spice"].startswith(f".meas tran {name} "),
                                        f"{where}: {name} is not its row's SPICE "
                                        f"label: {row['spice']}",
                                    )

    def test_a_body_tracked_beside_the_study_s_generator_is_one_it_must_render(
        self,
    ) -> None:
        """The study's generator is held to the ``body*.spice`` files the
        index tracks directly beside it, its two source decks excepted
        (issue #1336). A list of its outputs typed beside ``SCRIPTS`` could
        not see a deck retired from the generator and left committed: the
        byte comparison skipped it for want of a list entry. Read off the
        index, it is a body the generator did not write. The index is
        patched to carry such a deck under a name no committed file has;
        it is among the bodies, the two hand-kept sources -- read by the
        generator, not rendered -- are not, and nothing outside the
        directory's ``body*.spice`` is."""
        directory = f"{pathlib.Path(self.STARTUP).parent.as_posix()}/"
        retired = f"{directory}body-retired-variant.spice"
        tracked = gen_requests_testlib._tracked_paths
        self.assertNotIn(
            retired,
            tracked(retired),
            f"{retired} is committed; this test needs an unused name",
        )
        with mock.patch.object(
            gen_requests_testlib,
            "_tracked_paths",
            lambda pathspec: [*tracked(pathspec), retired],
        ):
            bodies = _generated_bodies(self.STARTUP)
        self.assertIn(
            retired,
            bodies,
            "a body the index tracks beside the generator is not held to it",
        )
        for source in ("body-bandgap-trip.spice", "body-bandgap-response.spice"):
            self.assertNotIn(f"{directory}{source}", bodies)
        self.assertTrue(
            all(
                rel.startswith(f"{directory}body-") and rel.endswith(".spice")
                for rel in bodies
            ),
            sorted(bodies),
        )

    def test_a_rendered_body_removed_from_git_is_one_too_many(self) -> None:
        """A deck the generator still renders but the index no longer
        tracks drops out of ``_generated_bodies``, so the byte comparison
        alone would skip it (issue #1993). The index is patched to omit one
        of the pull-down study's decks, which its committed request still
        names; the filename comparison must fail and name it."""
        script = "input-pulldown-study/klt/gen_requests.py"
        removed = "input-pulldown-study/klt/body-driven-candidate.spice"
        tracked = gen_requests_testlib._tracked_paths
        tmp = _run_in_sandbox(self, script)
        self.assert_writes_exactly_the_tracked_bodies(
            tmp, script, _generated_bodies(script)
        )
        with mock.patch.object(
            gen_requests_testlib,
            "_tracked_paths",
            lambda pathspec: [rel for rel in tracked(pathspec) if rel != removed],
        ):
            with self.assertRaisesRegex(AssertionError, "body-driven-candidate"):
                self.assert_writes_exactly_the_tracked_bodies(
                    tmp, script, _generated_bodies(script)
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


class RenderedDecksNameTheHarnessSchematic(EditedManifestSandbox):
    """Two generators' decks include and describe the schematic the harness names.

    The UVLO closure test's generator and the IN pull-down study's render
    every deck from a template of their own: three decks and eight. Each
    deck includes the schematic DUT fragment and names it once in its header,
    and until issue #2325 both templates typed that path out. It agreed with
    ``harness/schematic_deck.py``'s, so every byte was right, and nothing
    tied them: with the harness's path moved to another file both CLIs
    succeeded and all eleven decks still included and described the first.

    Neither generator opens the fragment or the schematic deck, so the case
    is ``_expect_moved_dut`` alone, in a sandbox holding the harness and the
    one script: the harness's single spelling of the path is respelled for
    the copy's name and the result is read off what the run writes. No file
    has to exist at either path. The include card is spelled for the drive
    bench's ``klt/`` directory, three levels below the repository root, so
    each deck's card is also resolved from the directory the deck is written
    into and held to the copy's path under the sandbox's root.

    The byte comparison above holds the same decks, with the path where it
    is, to their committed bytes.
    """

    #: Each generator, staged alone in its own sandboxes, and the number of
    #: decks it renders.
    DECKS = {
        "gate-driver-core-uvlo-closure-test/klt/gen_requests.py": 3,
        "input-pulldown-study/klt/gen_requests.py": 8,
    }

    def _rendered(
        self, script: str, moved: bool = False
    ) -> tuple[pathlib.Path, dict[str, str]]:
        """Run ``script`` alone in a fresh sandbox, its harness naming the
        copy when ``moved``; return the sandbox's root and the text of each
        deck and request the run wrote, by path relative to its ``sim/``."""
        root, sim = self._sandbox(scripts=(script,))
        if moved:
            _expect_moved_dut(self, root)
        self._generate_ok(sim, script)
        directory = pathlib.PurePosixPath(script).parent.as_posix()
        written = (*_written_bodies(sim, script), *_written_requests(sim, directory))
        return root, {rel: (sim / rel).read_text() for rel in written}

    def test_a_moved_schematic_reaches_every_deck_s_header_and_include(self) -> None:
        """Two runs of each generator, the second with the harness's path moved.

        Both runs must write the same files. Each deck of the first names
        the schematic on two lines, a header comment and its DUT include
        card, and the same deck of the second is that text with the copy's
        name in both places and nothing else changed. Its active includes
        are then the switch deck beside it and the copy, which the card
        reaches from the deck's own directory. The requests name the decks
        and never the schematic, so every one keeps its bytes.
        """
        card = f'.include "../../../{SCHEMATIC_DUT}"'
        for script, count in self.DECKS.items():
            with self.subTest(generator=script):
                _, expected = self._rendered(script)
                root, moved = self._rendered(script, moved=True)
                self.assertEqual(
                    list(moved),
                    list(expected),
                    "the move must not change which files are written",
                )
                decks = [rel for rel in expected if rel.endswith(".spice")]
                self.assertEqual(len(decks), count)
                for rel in decks:
                    naming = [
                        line
                        for line in expected[rel].splitlines()
                        if SCHEMATIC_DUT in line
                    ]
                    self.assertEqual(len(naming), 2, f"{rel}: {naming}")
                    self.assertTrue(naming[0].startswith("* "), f"{rel}: {naming[0]}")
                    self.assertEqual(naming[1], card, rel)
                    expected[rel] = expected[rel].replace(SCHEMATIC_DUT, MOVED_DUT)
                for rel, text in expected.items():
                    with self.subTest(output=rel):
                        self.assertEqual(moved[rel], text)
                for rel in decks:
                    with self.subTest(deck=rel):
                        includes = [
                            target
                            for target in map(include_target, cards(moved[rel]))
                            if target is not None
                        ]
                        self.assertEqual(
                            includes, ['"design.ngspice"', f'"../../../{MOVED_DUT}"']
                        )
                        deck = root / "sim" / rel
                        self.assertEqual(
                            (deck.parent / includes[1].strip('"')).resolve(),
                            (root / MOVED_DUT).resolve(),
                        )


if __name__ == "__main__":
    unittest.main()
