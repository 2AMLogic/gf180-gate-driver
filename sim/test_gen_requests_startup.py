#!/usr/bin/env python3
"""The UVLO reference study's startup requests and decks read one definition.

    python3 sim/test_gen_requests_startup.py    # or: python3 -m unittest ...

The per-area sibling of ``sim/test_gen_requests.py`` (issue #1266), which
holds the byte comparison the study's generator
(``uvlo-reference-study/klt/gen_startup_requests.py``) is held to. The byte
comparison cannot see a value typed twice within one path move in one place
and not the other, so the classes here read those parities off the committed
startup requests and decks instead: the variant trip and response bodies
rendered from the #457 pair, the twelve startup bodies of each grid, the
measurement definitions, windows and stops the repeated stimuli share, the
row and request names, and the 1k-flavour candidate's requests against the
committed grid's. An edit goes into a sandbox input and the requests or
decks are read back; a check reads what a path writes or renders, never how
its source imports or spells a constant (the operator's ruling, #796). Each
class's docstring carries its own rationale.

Standard-library ``unittest`` only, PDK-free and klt-free, like the byte
comparison; the sandbox, loader and regression helpers are
``sim/gen_requests_testlib.py``'s, and nothing under ``sim/`` is written.
"""

from __future__ import annotations

import json
import pathlib
import re
import sys
import unittest
from collections.abc import Callable, Iterable

SIM = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(SIM))

from gen_requests_testlib import (  # noqa: E402
    _WINDOW,
    LMOS_CAMPAIGN_LENGTHS,
    SCRIPT_INPUTS,
    STARTUP_1K_INFIX,
    STARTUP_BELOW_WINDOW_REQUESTS,
    STARTUP_BIGMIRROR_INFIX,
    STARTUP_KLT,
    STARTUP_LMOS_INFIX,
    STARTUP_LOCKOUT_SETTLED_REQUESTS,
    STARTUP_PREFIXES,
    STARTUP_RAMP_REQUESTS,
    _all_twins,
    _compare_regenerated,
    _deck_cards,
    _generated_bodies,
    _grid_deck,
    _grid_twin,
    _install_above_entry_point,
    _load_harness,
    _parse_request,
    _regenerate_under_edit,
    _replace_once,
    _rewindowed,
    _run_generator,
    _run_in_sandbox,
    _stage_generator,
    _startup_prefix,
    _tracked_campaigns,
    _tracked_requests,
    _tracked_startup_requests,
    _twins,
    _window_ends,
    _window_starts,
    _without_window,
    _written_files,
)


def _committed_startup_outputs(
    generator: str, directory: str
) -> tuple[tuple[str, ...], set[str]]:
    """Ordered decks and the full set of committed output paths, relative to sim/."""
    decks = _generated_bodies(generator)
    return decks, {
        *decks,
        *_tracked_requests()[directory],
        *_tracked_campaigns()[directory],
    }


def _staged_and_present(
    tmp: pathlib.Path, generator: str, directory: str
) -> tuple[set[str], set[str]]:
    """The paths staged under ``directory`` for ``generator`` and every file
    the sandbox ``tmp`` holds under it, both as sets relative to ``sim/``.

    Staged is the script and those of its ``SCRIPT_INPUTS`` filed under
    ``directory``, by path: an input staged elsewhere -- the instrumented
    DUT, one level up -- is not staged here, so a copy of it under
    ``directory`` is a file the run left there and not one to set aside by
    its name (issue #2322). The stop-edit and rename checks both read the
    sandbox through this, so they classify its files alike.
    """
    staged = {
        rel for rel in (*SCRIPT_INPUTS[generator], generator)
        if rel.startswith(f"{directory}/")
    }
    present = {f"{directory}/{name}" for name in _written_files(tmp / directory)}
    return staged, present


class StartupGeneratorRendersTheVariantDecks(unittest.TestCase):
    """The study's variant trip and response bodies come from the #457 pair.

    The byte comparison holds each rendered body to its committed bytes, and
    ``UvloGeneratorsShareTheTripRequest`` reads the enlarged pair's body off
    the committed files -- neither can tell a body rendered from
    ``body-bandgap-trip.spice`` from one typed out in full beside it that
    agrees with it today (issue #1273). The read-back that can is the shared
    load card edited in the sandbox's source deck: the edit must reach every
    trip body -- the mismatch-budget body included, which is the PDK-resistor
    trip body instrumented -- in that one card and nothing else, each variant
    keeping its own DUT ``.include`` and the slow deck its own triangle, with
    the response bodies, whose source is the other deck, and every request
    and campaign spec keeping their committed bytes. That run reads the
    startup decks back too, so it lives with them
    (``StartupGeneratorRendersTheStartupDecks``, issue #1316) over the
    variants and response bodies named here. A source deck without a card
    the study documents, or an instrumented DUT without the matched mirror
    pair the budget body's diagnostic steps, is refused before any write.
    """

    GENERATOR = "uvlo-reference-study/klt/gen_startup_requests.py"
    DIRECTORY = "uvlo-reference-study/klt"
    SOURCE = "body-bandgap-trip.spice"
    RESPONSE_SOURCE = "body-bandgap-response.spice"
    BUDGET_BODY = "body-bandgap-pdk-r-budget.spice"
    #: The DUT the budget body inlines, relative to the staged ``sim/``, and
    #: the mirror pair the #1214 diagnostic steps equal and opposite.
    INSTRUMENTED_DUT = "uvlo-reference-study/uvlo_bandgap_ref_pdk_r.spice"
    MIRROR_PAIR = ("XMP1", "XMP2")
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
        # The intermediate mirror lengths' trip bodies (issue #1317): the
        # parameterised DUT on the harness triangle, the length fixed by the
        # card after the include.
        *(
            (
                f"body-bandgap-pdk-r-bigmirror-lmos{length}-trip.spice",
                '.include "../uvlo_bandgap_ref_pdk_r_bigmirror_lmos.spice"',
                "vsup VDD_DRV 0 pwl(0 0 20u 6 40u 0)",
            )
            for length in LMOS_CAMPAIGN_LENGTHS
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
                _replace_once(
                    self, tmp / self.DIRECTORY / self.SOURCE, committed, edited
                )
                before = _written_files(tmp / self.DIRECTORY)
                proc = _run_generator(tmp, self.GENERATOR)
                self.assertNotEqual(
                    proc.returncode,
                    0,
                    f"a missing or ambiguous {expected} must fail generation, but "
                    f"it exited 0:\n{proc.stdout}\n{proc.stderr}",
                )
                self.assertIn(expected, proc.stderr)
                self.assertEqual(
                    _written_files(tmp / self.DIRECTORY),
                    before,
                    "a refused generator must write nothing",
                )

    def test_a_bad_trip_card_is_reported_before_a_missing_response_header(self) -> None:
        tmp = _stage_generator(self, self.GENERATOR)
        directory = tmp / self.DIRECTORY
        _replace_once(self, directory / self.SOURCE, self.IDEAL_DUT, "")
        (directory / self.RESPONSE_SOURCE).write_text("")
        before = _written_files(directory)

        proc = _run_generator(tmp, self.GENERATOR)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn(f"expected one active {self.IDEAL_DUT} in {self.SOURCE}", proc.stderr)
        self.assertEqual(_written_files(directory), before)

    def test_a_trip_edge_edit_without_the_source_card_writes_nothing(self) -> None:
        """``TRIP_EDGE_S`` moved to 25 us while the source deck still drives
        the 20 us triangle is refused, naming the 25/50 us card expected."""
        tmp = _stage_generator(self, self.GENERATOR)
        shared = tmp / "harness" / "uvlo_transient.py"
        shared.write_text(shared.read_text() + "\nTRIP_EDGE_S = 25e-6\n")
        before = _written_files(tmp / self.DIRECTORY)
        proc = _run_generator(tmp, self.GENERATOR)
        self.assertNotEqual(proc.returncode, 0, f"{proc.stdout}\n{proc.stderr}")
        self.assertIn("vsup VDD_DRV 0 pwl(0 0 25u 6 50u 0)", proc.stderr)
        self.assertEqual(
            _written_files(tmp / self.DIRECTORY),
            before,
            "a refused generator must write nothing",
        )

    def test_a_dut_without_the_mirror_pair_writes_nothing(self) -> None:
        """The instrumented DUT without one of the mirror pair is refused
        before any write.

        ``budget_requests()`` once wrote the budget body as soon as it was
        rendered and only then checked that MP1 and MP2 are both probed with
        one threshold sigma, so a DUT without MP2 left a new budget deck
        beside the prior run's budget and mirror requests. The body is
        rendered with its two requests and written with the other bodies, so
        the refusal names the check and leaves every output absent.
        """
        tmp = _stage_generator(self, self.GENERATOR)
        dut = tmp / self.INSTRUMENTED_DUT
        lines = dut.read_text().splitlines(keepends=True)
        for device in self.MIRROR_PAIR:
            self.assertEqual(sum(line.startswith(device + " ") for line in lines), 1)
        (second,) = [
            index
            for index, line in enumerate(lines)
            if line.startswith(self.MIRROR_PAIR[1] + " ")
        ]
        end = second + 1
        while lines[end].startswith("+"):
            end += 1
        del lines[second:end]
        dut.write_text("".join(lines))
        before = _written_files(tmp / self.DIRECTORY)
        proc = _run_generator(tmp, self.GENERATOR)
        self.assertNotEqual(
            proc.returncode,
            0,
            f"a DUT without {self.MIRROR_PAIR[1]} must fail generation, but it "
            f"exited 0:\n{proc.stdout}\n{proc.stderr}",
        )
        self.assertIn("two matched devices", proc.stderr)
        self.assertEqual(
            _written_files(tmp / self.DIRECTORY),
            before,
            f"a refused generator must write nothing, {self.BUDGET_BODY} included",
        )


class TheMirrorSweepIsSpacedByThePairItSteps(unittest.TestCase):
    """The #1214 mirror diagnostic steps one pair of thresholds and spaces
    its sweep by that same pair's sigmas (issue #2317).

    The generator named the core mirror twice: ``mismatch_probes()`` compared
    each instance with ``XMP1`` and ``XMP2`` to add the half-steps, and
    ``budget_requests()`` selected ``MP1`` and ``MP2`` for the matched-sigma
    check and the seven sweep points. The byte comparison holds both to
    today's bytes, which two spellings that agree today satisfy. With the
    negative half-step's name mistyped, generation exited 0 and wrote the
    committed mirror request over a deck that stepped one threshold alone,
    the matched-pair check still reading the device the deck no longer
    stepped.

    The pair is one signed mapping now, so it is moved in the sandbox
    generator and both readers are read back: onto another matched pair, the
    half-steps and the sweep spacing move together and nothing else does;
    onto a device the DUT does not carry, or with the DUT's pair resized
    apart, generation is refused before any write. The committed budget body
    is read too, for the stimulus the study reports: equal and opposite
    half-steps on the core mirror and no other instance.
    """

    GENERATOR = StartupGeneratorRendersTheVariantDecks.GENERATOR
    DIRECTORY = StartupGeneratorRendersTheVariantDecks.DIRECTORY
    BUDGET_BODY = StartupGeneratorRendersTheVariantDecks.BUDGET_BODY
    INSTRUMENTED_DUT = StartupGeneratorRendersTheVariantDecks.INSTRUMENTED_DUT
    MIRROR_PAIR = StartupGeneratorRendersTheVariantDecks.MIRROR_PAIR
    MIRROR_REQUEST = "request-bandgap-pdk-r-mirror.json"
    #: The amplifier input pair: matched like the core mirror, at another
    #: model and size, so its threshold sigma is its own.
    MOVED_PAIR = ("XMAMP1", "XMAMP2")
    SWEEP_DEFAULT = ".param probe=0 mirror_delta=0"
    #: An instance card's threshold offset that ends in a signed half-step.
    HALF_STEP = re.compile(r"( dv='[^']*)([+-]mirror_delta/2)'")

    def _pair(self, positive: str, negative: str) -> Callable[[pathlib.Path], None]:
        """The sandbox edit naming ``positive`` and ``negative``, probe names,
        as the pair the diagnostic steps."""
        return _install_above_entry_point(
            self.GENERATOR, f'MIRROR_SIGN = {{"{positive}": "+", "{negative}": "-"}}'
        )

    def _half_steps(self, body: pathlib.Path) -> dict[str, str]:
        """Each instance of ``body`` whose card carries ``mirror_delta``, with
        the signed half-step its threshold offset ends in."""
        cards = _deck_cards(body)
        self.assertEqual(cards.count(self.SWEEP_DEFAULT), 1)
        steps = {}
        for card in cards:
            if card == self.SWEEP_DEFAULT or "mirror_delta" not in card:
                continue
            self.assertEqual(card.count("mirror_delta"), 1, card)
            step = self.HALF_STEP.search(card)
            self.assertIsNotNone(step, card)
            steps[card.split()[0]] = step.group(2)
        return steps

    def _threshold_sigma(self, device: str) -> float:
        """The Pelgrom threshold sigma of ``device``'s card in the committed
        instrumented DUT."""
        (card,) = [
            line
            for line in (SIM / self.INSTRUMENTED_DUT).read_text().splitlines()
            if line.startswith(device + " ")
        ]
        size = re.search(r" L=([.\d]+)u W=([.\d]+)u ", card)
        self.assertIsNotNone(size, card)
        length, width = map(float, size.groups())
        return _load_harness("uvlo_mismatch").model_sigma(
            card.split()[5], length, width, "delvto"
        )

    def _assert_refused(self, tmp: pathlib.Path, why: str) -> None:
        """Run the staged generator: it must fail on the matched-pair check
        and leave the sandbox's outputs as they were."""
        before = _written_files(tmp / self.DIRECTORY)
        proc = _run_generator(tmp, self.GENERATOR)
        self.assertNotEqual(
            proc.returncode,
            0,
            f"{why} must fail generation, but it exited 0:\n"
            f"{proc.stdout}\n{proc.stderr}",
        )
        self.assertIn("two matched devices", proc.stderr)
        self.assertEqual(
            _written_files(tmp / self.DIRECTORY),
            before,
            f"a refused generator must write nothing, {self.BUDGET_BODY} included",
        )

    def test_the_committed_body_steps_the_core_mirror_alone(self) -> None:
        """``+mirror_delta/2`` on the first of the pair, ``-mirror_delta/2``
        on the second, no other instance, and the sweep parameter zero
        unless a request sets it."""
        positive, negative = self.MIRROR_PAIR
        self.assertEqual(
            self._half_steps(STARTUP_KLT / self.BUDGET_BODY),
            {positive: "+mirror_delta/2", negative: "-mirror_delta/2"},
        )

    def test_a_moved_pair_moves_the_half_steps_and_the_spacing_together(
        self,
    ) -> None:
        """The pair named as the amplifier input pair: the budget body steps
        those two thresholds alone, the mirror request's sweep is the
        committed one rescaled to their sigma, and every other body, request
        and campaign spec keeps its committed bytes."""
        positive, negative = self.MOVED_PAIR
        tmp = _run_in_sandbox(
            self, self.GENERATOR, self._pair(positive[1:], negative[1:])
        )
        body = tmp / self.DIRECTORY / self.BUDGET_BODY
        self.assertEqual(
            self._half_steps(body),
            {positive: "+mirror_delta/2", negative: "-mirror_delta/2"},
        )
        # Below the half-steps the deck is the committed one: the probes
        # keep their instances, order and steps.
        self.assertEqual(
            self.HALF_STEP.sub(r"\1'", body.read_text()),
            self.HALF_STEP.sub(
                r"\1'", (STARTUP_KLT / self.BUDGET_BODY).read_text()
            ),
        )
        for rel in _generated_bodies(self.GENERATOR):
            if pathlib.PurePosixPath(rel).name == self.BUDGET_BODY:
                continue
            with self.subTest(body=rel):
                self.assertEqual((tmp / rel).read_bytes(), (SIM / rel).read_bytes())

        committed_sigma = self._threshold_sigma(self.MIRROR_PAIR[0])
        self.assertEqual(committed_sigma, self._threshold_sigma(self.MIRROR_PAIR[1]))
        moved_sigma = self._threshold_sigma(positive)
        self.assertEqual(moved_sigma, self._threshold_sigma(negative))
        self.assertNotEqual(
            moved_sigma,
            committed_sigma,
            "the moved pair must have a sigma of its own for the sweep to show it",
        )
        ((before, after),) = _compare_regenerated(
            self, tmp, self.DIRECTORY, (self.MIRROR_REQUEST,), campaigns=True
        ).values()
        committed_axis = before["corners"]["params"].pop("mirror_delta")
        moved_axis = after["corners"]["params"].pop("mirror_delta")
        self.assertEqual(after, before, "the sweep axis alone may move")
        self.assertEqual(len(moved_axis), len(committed_axis))
        for moved, committed in zip(moved_axis, committed_axis):
            self.assertAlmostEqual(
                moved, committed * moved_sigma / committed_sigma, delta=1e-15
            )

    def test_a_pair_naming_a_device_the_dut_lacks_writes_nothing(self) -> None:
        """One name of the pair mistyped: the deck would step one threshold
        alone, so the matched-pair check, reading the same names, refuses."""
        tmp = _stage_generator(self, self.GENERATOR)
        positive, negative = self.MIRROR_PAIR
        self._pair(positive[1:], negative[1:] + "0")(tmp)
        self._assert_refused(tmp, f"a pair naming {negative}0, which the DUT lacks,")

    def test_a_pair_resized_apart_writes_nothing(self) -> None:
        """One of the DUT's pair widened: unequal sigmas are not an equal and
        opposite step, so nothing is written."""
        tmp = _stage_generator(self, self.GENERATOR)
        card = f"{self.MIRROR_PAIR[1]} nvb nfb VDD_DRV VDD_DRV pfet_06v0 L=2u W="
        _replace_once(self, tmp / self.INSTRUMENTED_DUT, card + "5u", card + "10u")
        self._assert_refused(tmp, f"a DUT with {self.MIRROR_PAIR[1]} widened")


class StartupResponseWindowsEndWhereTheRailStartsFalling(unittest.TestCase):
    """The candidate response requests' released-state windows end at the
    onset of the step in the study's source deck (issue #1987).

    The byte comparison holds them to the committed 500 ns, which a second
    copy of that time would satisfy too. So the step is moved in the sandbox
    source deck and the requests are read back.
    """

    GENERATOR = "uvlo-reference-study/klt/gen_startup_requests.py"
    DIRECTORY = "uvlo-reference-study/klt"
    SOURCE = "body-bandgap-response.spice"
    CARD = "vsup VDD_DRV 0 pwl(0 6 500n 6 501n 1.8 2000n 1.8)"
    MOVED = "vsup VDD_DRV 0 pwl(0 6 600n 6 601n 1.8 2000n 1.8)"
    REQUESTS = (
        "request-bandgap-pdk-r-response.json",
        "request-bandgap-response.json",
    )
    DECKS = (SOURCE, "body-bandgap-pdk-r-response.spice")

    def test_an_onset_edit_moves_the_decks_and_the_released_windows(self) -> None:
        def move_step(tmp: pathlib.Path) -> None:
            _replace_once(
                self, tmp / self.DIRECTORY / self.SOURCE, self.CARD, self.MOVED
            )

        tmp = _run_in_sandbox(self, self.GENERATOR, move_step)
        documents = _compare_regenerated(
            self, tmp, self.DIRECTORY, self.REQUESTS
        )
        for name, (before, after) in documents.items():
            with self.subTest(request=name):
                expected = json.loads(json.dumps(before))
                moved = 0
                for row in expected["measurements"]:
                    if row["name"] in ("start_lockout_max", "start_out_min"):
                        self.assertEqual(row["spice"].count("TO=500n"), 1)
                        row["spice"] = row["spice"].replace("TO=500n", "TO=600n")
                        moved += 1
                self.assertEqual(moved, 2)
                self.assertEqual(after, expected)
        for deck in self.DECKS:
            with self.subTest(deck=deck):
                committed = (SIM / self.DIRECTORY / deck).read_text()
                self.assertEqual(committed.count(self.CARD), 1)
                self.assertEqual(
                    (tmp / self.DIRECTORY / deck).read_text(),
                    committed.replace(self.CARD, self.MOVED),
                )

    def test_an_absent_or_ambiguous_step_card_writes_nothing(self) -> None:
        edits = (
            f"* {self.CARD}",
            f"{self.CARD}\n{self.CARD}",
            "vsup VDD_DRV 0 pwl(0 6 500n 1.8 2000n 1.8)",
            "vsup VDD_DRV 0 pwl(0 1.8 500n 1.8 501n 6 2000n 6)",
        )
        for edited in edits:
            with self.subTest(edit=edited):
                tmp = _stage_generator(self, self.GENERATOR)
                _replace_once(
                    self, tmp / self.DIRECTORY / self.SOURCE, self.CARD, edited
                )
                before = _written_files(tmp / self.DIRECTORY)
                proc = _run_generator(tmp, self.GENERATOR)
                self.assertNotEqual(proc.returncode, 0, proc.stdout)
                self.assertIn("vsup VDD_DRV 0 pwl card", proc.stderr)
                self.assertEqual(_written_files(tmp / self.DIRECTORY), before)


class StartupSlowTripsRampOnTheEdgeTheyAreTimedTo(unittest.TestCase):
    """Each slow trip deck ramps on the edge its request is timed to.

    The three #1201 slow-triangle requests start their falling search at the
    triangle's peak and stop their transient at its return to zero, both
    taken from the study's one slow edge through ``trip()``; the supply card
    of the deck each names states the same two times (issue #1378). The byte
    comparison and ``StartupGeneratorRendersTheVariantDecks`` hold both to
    the committed 200 us, so a card typed apart from the edge passes them
    and stays behind when the edge moves: the request then opens its search
    and closes its window on a ramp the simulated circuit does not see.

    So the edge is edited in the sandbox and each request is read back
    against the supply card of the deck it names. The edit is applied by
    value -- the one ``200e-6`` in the sandbox script, wherever the script
    states it.
    """

    GENERATOR = "uvlo-reference-study/klt/gen_startup_requests.py"
    DIRECTORY = "uvlo-reference-study/klt"
    # The edit is the issue's own: the slow edge, 200 us -> 250 us.
    COMMITTED_EDGE = "200e-6"
    PATCHED_EDGE = "250e-6"
    COMMITTED_RAMP = StartupGeneratorRendersTheVariantDecks.SLOW_RAMP
    PATCHED_RAMP = "vsup VDD_DRV 0 pwl(0 0 250u 6 500u 0)"
    #: The requests timed to the slow edge.
    SLOW_REQUESTS = (
        "request-bandgap-pdk-r-1k-trip-slow.json",
        "request-bandgap-pdk-r-bigmirror-headroom.json",
        "request-bandgap-pdk-r-trip-slow.json",
    )
    #: The triangle's peak and its return to zero, off a deck's supply card.
    TRIANGLE = re.compile(r"vsup VDD_DRV 0 pwl\(0 0 (\S+) 6 (\S+) 0\)")

    def test_an_edge_edit_moves_each_request_and_its_deck_together(self) -> None:
        """The generator, run once with the slow edge at 250 us: each slow
        request's falling search starts at the peak on its own deck's supply
        card and its transient stops at that card's return to zero; the
        three decks move in that card alone, and every other body, request
        and campaign spec keeps its committed bytes."""
        def lengthen_edge(tmp: pathlib.Path) -> None:
            _replace_once(
                self, tmp / self.GENERATOR, self.COMMITTED_EDGE, self.PATCHED_EDGE
            )

        tmp = _run_in_sandbox(self, self.GENERATOR, lengthen_edge)
        documents = _compare_regenerated(
            self, tmp, self.DIRECTORY, self.SLOW_REQUESTS, campaigns=True
        )
        slow_decks = set()
        for name, (before, after) in documents.items():
            with self.subTest(request=name):
                self.assertEqual(after["netlist"], before["netlist"])
                slow_decks.add(after["netlist"])
                (triangle,) = [
                    match.groups()
                    for card in _deck_cards(tmp / self.DIRECTORY / after["netlist"])
                    if (match := self.TRIANGLE.fullmatch(card))
                ]
                (falling,) = [
                    row["spice"]
                    for row in after["measurements"]
                    if row["name"] == "falling_trip_v"
                ]
                (delay,) = re.findall(r"TD=(\S+)", falling)
                stop = after["analysis"]["args"].split()[1]
                self.assertEqual(
                    (delay, stop),
                    triangle,
                    f"{name} is not timed to the ramp {after['netlist']} drives",
                )
        self.assertEqual(len(slow_decks), len(self.SLOW_REQUESTS))
        for rel in _generated_bodies(self.GENERATOR):
            with self.subTest(body=rel):
                expected = (SIM / rel).read_text()
                if pathlib.Path(rel).name in slow_decks:
                    self.assertEqual(expected.count(self.COMMITTED_RAMP), 1)
                    expected = expected.replace(self.COMMITTED_RAMP, self.PATCHED_RAMP)
                self.assertEqual((tmp / rel).read_text(), expected)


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
    bodies are read back, the trip bodies in the same run (issue #1316: one
    sandbox for the one edit): the edit reaches every trip body -- the
    budget body included -- in that one card alone, each variant keeping
    its own DUT ``.include`` and its own triangle, and every startup body
    likewise, each keeping its header and its own supply card, with the
    negative control still differing from the 2.0 V dead-init case, below
    the header, in its DUT include alone; the response bodies, whose source
    is the other deck, and every request and campaign spec keep their
    committed bytes. A second run reads which bodies the generator renders:
    the twelve stimuli on each DUT that the startup requests run, and no
    other.
    """

    GENERATOR = "uvlo-reference-study/klt/gen_startup_requests.py"
    DIRECTORY = "uvlo-reference-study/klt"
    SOURCE = "body-bandgap-trip.spice"
    #: The load card every trip and startup body shares with the source
    #: deck, and the edit each of them must carry.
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

    def test_a_shared_load_edit_reaches_every_deck_in_that_card_alone(
        self,
    ) -> None:
        """The source deck's ``rpu`` card edited in the sandbox, one run for
        every deck: every trip body, including the 1k variants and the
        budget body, is its committed cards with that one card replaced,
        each variant still carrying its own DUT ``.include`` and its own
        triangle, and the two response bodies keep their committed bytes;
        each of the twelve startup bodies on each DUT is its committed text
        with that one card replaced, so its header and every other card are
        kept and its own supply card is still there once; the control's
        cards are still the case's with the DUT include alone swapped; and
        every request and campaign spec keeps its committed bytes."""

        def edit(tmp: pathlib.Path) -> None:
            _replace_once(
                self, tmp / self.DIRECTORY / self.SOURCE, self.LOAD, self.EDITED_LOAD
            )

        tmp = _run_in_sandbox(self, self.GENERATOR, edit)
        klt = tmp / self.DIRECTORY
        trip_decks = StartupGeneratorRendersTheVariantDecks
        for name in (trip_decks.BUDGET_BODY,) + tuple(
            name for name, _, _ in trip_decks.TRIP_VARIANTS
        ):
            with self.subTest(body=name):
                committed = _deck_cards(STARTUP_KLT / name)
                self.assertEqual(
                    _deck_cards(klt / name),
                    [
                        self.EDITED_LOAD if card == self.LOAD else card
                        for card in committed
                    ],
                )
        for name, include, ramp in trip_decks.TRIP_VARIANTS:
            with self.subTest(body=name):
                cards = _deck_cards(klt / name)
                self.assertEqual(cards.count(include), 1)
                self.assertEqual(cards.count(ramp), 1)
        for name in trip_decks.RESPONSE_BODIES:
            with self.subTest(body=name):
                self.assertEqual(
                    (klt / name).read_bytes(), (STARTUP_KLT / name).read_bytes()
                )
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
        # No request or campaign carries the load card.
        _compare_regenerated(self, tmp, self.DIRECTORY, (), campaigns=True)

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
        cls.levels = _load_harness("uvlo_levels")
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
    ``request-startup-deadinit-2v0.json`` once and derives its MKICK-deleted
    negative control from it, replacing only the netlist and the grid (the
    single point), so every other request field is the case's own. The byte
    comparison above pins each request to its own committed file, so a pair
    built from two ``base()`` calls could be edited and regenerated to move
    the case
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

    def test_a_rail_edit_moves_each_deck_card_with_its_request(self) -> None:
        """Each dead-init rail edited in a sandbox of its own: every request
        it moves, on both grids, starts ``nfb`` at the voltage on the DC card
        of the deck that request runs, names that voltage in its header, and
        nothing else in it moves."""
        for constant, moved, volts in (
            ("DEADINIT_2V0_RAIL_V", self.PAIR, 2.1),
            ("DEADINIT_5V0_RAIL_V", (self.FIVE_VOLT,), 5.1),
        ):
            with self.subTest(constant=constant):
                # The definition line itself is rewritten: the case
                # declarations render their cards on import, before anything
                # spliced above the entry point would run.
                def edit(tmp: pathlib.Path) -> None:
                    _replace_once(
                        self,
                        tmp / self.GENERATOR,
                        f"\n{constant} = {round(volts - 0.1, 1)!r}\n",
                        f"\n{constant} = {volts!r}\n",
                    )

                tmp = _run_in_sandbox(self, self.GENERATOR, edit)
                documents = _compare_regenerated(
                    self, tmp, self.DIRECTORY, moved + _all_twins(moved)
                )
                for name, (before, after) in documents.items():
                    with self.subTest(request=name):
                        deck = tmp / self.DIRECTORY / after["netlist"]
                        self.assertIn(f"vsup VDD_DRV 0 dc {volts:g}", _deck_cards(deck))
                        header = [
                            line
                            for line in deck.read_text().splitlines()
                            if line.startswith("*")
                        ]
                        # A grid deck carries its own header above the
                        # case's, so look through every comment line.
                        comments = "\n".join(header)
                        if name in (self.CONTROL, *_all_twins((self.CONTROL,))):
                            self.assertIn(f"MKICK deleted, {volts} V.", comments)
                        else:
                            self.assertIn(f"fixed {volts} V rail", comments)
                            self.assertIn(f"vsup dc {volts:g};", comments)
                            self.assertIn(f"nfb = {volts} V", comments)
                        if constant == "DEADINIT_5V0_RAIL_V":
                            self.assertIn(f"at {volts:g} V the settled", comments)
                        self.assertEqual(
                            after["options"]["initial_conditions"],
                            [{"match": {}, "values": {"nfb": volts}}],
                        )
                        self.assertEqual(
                            {**after, "options": before["options"]}, before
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
            self, self.GENERATOR, install_step,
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

    The ramp's deck states the stop twice more, in its supply card's final
    PWL point and in its header's hold description (issue #1843), so each
    ramp has one stop constant that renders all of them.

    Two checks: the parity off the committed requests, which survives a
    deliberate re-pin, and an edit of each ramp's one stop in a sandbox,
    which the bytes cannot show. The committed parity is read off the five ramps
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
    # Per ramp: its stop constant, the committed and edited stops (each
    # +20 us), and the deck's text ahead of the stop's figure -- the supply
    # card up to its final point, then the header phrases that describe the
    # current hold. The 1 ns header's "not 10 us" and "18-20 us" are history
    # and must not follow.
    RAMPS = {
        "slow": (
            "RAMP_SLOW_STOP_US", 240, 260, "200u 6 ",
            ("then hold 6 V to {} us.",),
        ),
        "harness": (
            "RAMP_HARNESS_STOP_US", 60, 80, "20u 6 ",
            ("then hold to {} us --",),
        ),
        "fast": (
            "RAMP_FAST_STOP_US", 60, 80, "2u 6 ",
            ("then hold to {} us.",),
        ),
        "vfast": (
            "RAMP_VFAST_STOP_US", 20, 40, "200n 6 ",
            ("then hold to {} us.",),
        ),
        "1ns": (
            "RAMP_1NS_STOP_US", 40, 60, "501n 6 ",
            ("then hold to {} us.", "The {} us hold (not 10 us)"),
        ),
    }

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

    def test_each_stop_edit_moves_its_decks_and_requests_alone(self) -> None:
        """The generator, run once per ramp with that ramp's one stop
        20 us later: on the committed grid and the three derived ones, the
        deck's final PWL point and hold description and the request's
        transient stop and settled windows move together. Nothing else in
        those four pairs does, and every other generated file keeps its
        bytes."""
        self.assertEqual(
            {f"request-startup-ramp-{ramp}.json" for ramp in self.RAMPS},
            STARTUP_RAMP_REQUESTS,
        )
        for ramp, (constant, stop, patched, edge, holds) in self.RAMPS.items():
            with self.subTest(ramp=ramp):
                self._check_stop_edit(ramp, constant, stop, patched, edge, holds)

    def _check_stop_edit(self, ramp, constant, stop, patched, edge, holds) -> None:
        request = f"request-startup-ramp-{ramp}.json"
        body = f"body-startup-ramp-{ramp}.spice"
        edited_requests = tuple(
            f"{self.DIRECTORY}/{name}" for name in (request, *_twins(request))
        )
        edited_decks = (body, *_twins(body, _grid_deck))
        tmp = _run_in_sandbox(
            self, self.GENERATOR,
            _install_above_entry_point(
                self.GENERATOR, f"{constant} = {patched}"
            ),
        )
        decks, pinned = _committed_startup_outputs(self.GENERATOR, self.DIRECTORY)
        staged, present = _staged_and_present(tmp, self.GENERATOR, self.DIRECTORY)
        self.assertEqual(sorted(present), sorted(staged | pinned))
        for rel in sorted(pinned.difference(decks, edited_requests)):
            with self.subTest(file=rel):
                self.assertEqual((tmp / rel).read_bytes(), (SIM / rel).read_bytes())
        for rel in edited_requests:
            with self.subTest(request=rel):
                self.assertIn(rel, pinned)
                # Type-aware, so a ``false`` rewritten as ``0`` does not pass.
                before = _parse_request((SIM / rel).read_bytes())
                after = _parse_request((tmp / rel).read_bytes())
                self.assertEqual(before["analysis"]["args"].split()[1], f"{stop}u")
                step = before["analysis"]["args"].split()[0]
                self.assertEqual(
                    after,
                    {
                        **before,
                        "analysis": {"kind": "tran", "args": f"{step} {patched}u"},
                        "measurements": [
                            _rewindowed(row, None, f"{patched}u")
                            for row in before["measurements"]
                        ],
                    },
                )
                ends = _window_ends(after)
                self.assertTrue(ends, f"{rel} carries no settled window")
                self.assertEqual(set(ends), {f"{patched}u"})

        for rel in decks:
            name = pathlib.Path(rel).name
            with self.subTest(deck=name):
                expected = (SIM / rel).read_bytes()
                if name in edited_decks:
                    for text, moved in (
                        (f"{edge}{stop}u 6)", f"{edge}{patched}u 6)"),
                        *(
                            (hold.format(stop), hold.format(patched))
                            for hold in holds
                        ),
                    ):
                        self.assertEqual(expected.count(text.encode()), 1, text)
                        expected = expected.replace(text.encode(), moved.encode())
                self.assertEqual((tmp / rel).read_bytes(), expected)

class StartupRampsStateEachEdgeOnce(unittest.TestCase):
    """Each zero-origin ramp's deck reads one edge duration (issue #1939).

    The supply card's edge point and the header's references to it render
    from one local value per ramp in ``startup_cases()``. An edit of that
    value in a sandbox, which the byte comparison cannot show, must move all
    of them in the base and derived decks and nothing else. The 1 ns step
    does not start at time zero, and its header's "200 ns-edge member" is the
    history of a run, so neither follows.
    """

    GENERATOR = "uvlo-reference-study/klt/gen_startup_requests.py"
    DIRECTORY = "uvlo-reference-study/klt"
    # Per ramp: its local's name, the committed and edited durations, and
    # every text of its deck that states the edge.
    EDGES = {
        "slow": (
            "slow_edge_us", 200, 210,
            ("at {} us per edge", "pwl(0 0 {}u 6 ", "over {} us, then"),
        ),
        "harness": (
            "harness_edge_us", 20, 21,
            ("at {} us per edge", "pwl(0 0 {}u 6 ", "over {} us, then"),
        ),
        "fast": (
            "fast_edge_us", 2, 3,
            ("at {} us per edge", "pwl(0 0 {}u 6 ", "over {} us, then"),
        ),
        "vfast": (
            "vfast_edge_ns", 200, 210,
            (
                "at {} ns per edge", "pwl(0 0 {}n 6 ", "over {} ns, then",
                "inside a {} ns cold ramp",
            ),
        ),
    }

    def test_each_edge_edit_moves_its_decks_alone(self) -> None:
        for ramp, (local, edge, patched, texts) in self.EDGES.items():
            with self.subTest(ramp=ramp):
                body = f"body-startup-ramp-{ramp}.spice"
                decks = (body, *_twins(body, _grid_deck))
                tmp = _run_in_sandbox(
                    self, self.GENERATOR,
                    lambda tmp: _replace_once(
                        self, tmp / self.GENERATOR,
                        f"    {local} = {edge}\n", f"    {local} = {patched}\n",
                    ),
                )
                # No request or campaign carries an edge duration.
                _compare_regenerated(
                    self, tmp, self.DIRECTORY, (), campaigns=True
                )
                for rel in _generated_bodies(self.GENERATOR):
                    name = pathlib.Path(rel).name
                    with self.subTest(deck=name):
                        expected = (SIM / rel).read_text()
                        if name in decks:
                            for text in texts:
                                old = text.format(edge)
                                self.assertEqual(expected.count(old), 1, old)
                                expected = expected.replace(
                                    old, text.format(patched)
                                )
                        self.assertEqual((tmp / rel).read_text(), expected)


class StartupBrownoutSandbox(unittest.TestCase):
    """The brown-out regressions' sandbox run, one definition for the two
    classes that edit it.

    ``GENERATOR`` and ``DIRECTORY`` name the startup generator and the
    directory whose tracked requests it must write; ``BROWNOUT`` is the one
    request of them the edits move, with its grid twins.
    ``_regenerate_brownout`` takes a class's edit, launches the generator
    once under it and compares; it returns the sandbox and each brown-out
    request's documents. Which edit a class applies, and what it reads back
    off them, stay the class's own -- each
    edit in a sandbox of its own, so neither class's can stand in for the
    other's. A fixture, not a test: no ``test_*`` method is defined here.
    """

    GENERATOR = "uvlo-reference-study/klt/gen_startup_requests.py"
    DIRECTORY = "uvlo-reference-study/klt"
    BROWNOUT = "request-startup-brownout.json"

    def _regenerate_brownout(
        self, edit: Callable[[pathlib.Path], None]
    ) -> tuple[pathlib.Path, dict[str, tuple[dict, dict]]]:
        """The generator run once in a sandbox under ``edit``: that sandbox,
        and ``{name: (committed, generated)}`` for the brown-out request and
        its grid twins.

        The comparison is ``_compare_regenerated``'s: the launcher's one run
        is the edited one, it must write exactly the requests tracked beside
        it, and every request but the brown-out and its grid twins (the same
        request with the deck swapped, e.g. the 1k grid's, issue #1234)
        keeps its committed bytes -- an edit that reaches another request
        fails there, naming it, whichever class's edit it was.
        """
        tmp = _run_in_sandbox(self, self.GENERATOR, edit)
        documents = _compare_regenerated(
            self, tmp, self.DIRECTORY, (self.BROWNOUT, *_twins(self.BROWNOUT))
        )
        return tmp, documents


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
        """Peak OUT catches even a brief release. Measure it and minimum
        lockout exactly once each over the same window."""
        request = json.loads((STARTUP_KLT / self.BROWNOUT).read_text())
        windows = []
        for name, probe in (
            (self.GRADED, "MAX v(OUT)"),
            (self.REPORTED, "MIN v(lockout)"),
        ):
            (row,) = self._rows_called(request, name)
            (window,) = (match.group(0) for match in _WINDOW.finditer(row["spice"]))
            self.assertEqual(row["spice"], f".meas tran {name} {probe} {window}")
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

        _, documents = self._regenerate_brownout(shorten_hold)
        before, request = documents[self.BROWNOUT]
        for name in (self.GRADED, self.REPORTED):
            (row,) = self._rows_called(request, name)
            self.assertEqual(
                [match.group(0) for match in _WINDOW.finditer(row["spice"])],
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
        documents = _regenerate_under_edit(self, self.GENERATOR, install, moved)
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
    """The brown-out transient's stop is the end of its recovery window and
    of its deck's supply card.

    ``startup_cases()`` formats ``BROWNOUT_TRAN_STOP_US`` once for the final
    supply PWL point, the transient stop and the end of the post-ramp
    ``nvref_settled`` window (issue #990). The deck header describes the
    same stop in microseconds.
    The byte comparison above holds each file to what its generator writes
    today, so a stop typed twice could be edited and regenerated to leave the
    deck describing a different run from the one its request asks for, or the
    recovery check asking for samples past the end of the run.

    The request's other windows are not the stop and must not follow it: the
    two hold probes over the 1.5 V park and the re-release crossing keep
    their fixed times, so this class reads the parity off the recovery row
    alone rather than off every windowed row as the ramp and dead-init
    classes do.

    The parity off the committed request, which survives a deliberate
    re-pin, and an edit of the one stop in a sandbox, which the bytes cannot
    show. The sandbox run is ``StartupBrownoutSandbox``'s; the edit and what
    is read back off the documents stay its own.
    """

    RECOVERY = "nvref_settled"
    STEP = "5n"
    # The edit is the issue's own: the stop, 180 us -> 175 us.
    COMMITTED = "BROWNOUT_TRAN_STOP_US = 180\n"
    PATCHED = "BROWNOUT_TRAN_STOP_US = 175\n"
    STOP = "175u"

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

    def test_a_single_stop_edit_moves_the_request_and_its_deck(self) -> None:
        """The generator, run once with the brown-out's one stop at 175 us:
        in all four brown-out pairs the transient stop, the recovery row, the
        deck's supply card and its header move together; the rest of each
        request and deck, and the remaining requests, keep their content."""
        def shorten_stop(tmp: pathlib.Path) -> None:
            _replace_once(self, tmp / self.GENERATOR, self.COMMITTED, self.PATCHED)

        tmp, documents = self._regenerate_brownout(shorten_stop)
        # All four brown-out pairs: the committed one and its three twins.
        self.assertEqual(len(documents), 4)
        for name, (before, request) in documents.items():
            with self.subTest(request=name):
                self.assertEqual(
                    request["analysis"],
                    {"kind": "tran", "args": f"{self.STEP} {self.STOP}"},
                )
                # The hold probes and the re-release crossing carry no
                # stop: their rows keep their content.
                self.assertEqual(
                    request["measurements"],
                    [
                        _rewindowed(row, None, self.STOP)
                        if row["name"] == self.RECOVERY
                        else row
                        for row in before["measurements"]
                    ],
                )
                self.assertEqual(
                    _window_ends(
                        {"measurements": [self._recovery(request)]}
                    ),
                    [self.STOP],
                )
                self.assertEqual(
                    {
                        **request,
                        "analysis": before["analysis"],
                        "measurements": before["measurements"],
                    },
                    before,
                )
                body = before["netlist"]
                generated = tmp / self.DIRECTORY / body
                (supply,) = [
                    card
                    for card in _deck_cards(generated)
                    if card.startswith("vsup ")
                ]
                self.assertTrue(supply.endswith("130u 6 175u 6)"), supply)
                # The supply card and the header's hold description are
                # the whole of the deck's change.
                committed = (STARTUP_KLT / body).read_text()
                for old in ("130u 6 180u 6)", "hold to 180 us."):
                    self.assertEqual(committed.count(old), 1, old)
                self.assertEqual(
                    generated.read_text(),
                    committed.replace(
                        "130u 6 180u 6)", "130u 6 175u 6)"
                    ).replace("hold to 180 us.", "hold to 175 us."),
                )


class StartupBrownoutReRampOnsetHasOneDefinition(StartupBrownoutSandbox):
    """The re-release search starts where the supply re-ramp does.

    The PWL's re-ramp breakpoint and ``rerelease_v``'s ``TD`` gate are one
    onset (issue #1742): a gate left behind a longer hold would search inside
    it, and one left after a shorter hold could miss the recovery crossing.
    """

    COMMITTED = "BROWNOUT_RERAMP_ONSET_US = 110\n"
    PATCHED = "BROWNOUT_RERAMP_ONSET_US = 112\n"

    def test_an_onset_edit_moves_the_stimulus_and_the_search_gate(self) -> None:
        """The generator, run once with the onset at 112 us: the deck's
        re-ramp becomes 112..132 us and ``TD`` follows; nothing else in the
        request or the deck's cards moves."""
        def delay_reramp(tmp: pathlib.Path) -> None:
            _replace_once(self, tmp / self.GENERATOR, self.COMMITTED, self.PATCHED)

        tmp, documents = self._regenerate_brownout(delay_reramp)
        # All four brown-out pairs: the committed one and its three twins.
        for name, (before, request) in documents.items():
            with self.subTest(request=name):
                self.assertEqual(
                    request,
                    {
                        **before,
                        "measurements": [
                            {
                                **row,
                                "spice": row["spice"].replace("TD=110u", "TD=112u"),
                            }
                            for row in before["measurements"]
                        ],
                    },
                )
                self.assertNotEqual(request, before)
                body = before["netlist"]
                cards = _deck_cards(tmp / self.DIRECTORY / body)
                self.assertEqual(
                    cards,
                    [
                        card.replace("110u 1.5 130u 6", "112u 1.5 132u 6")
                        for card in _deck_cards(STARTUP_KLT / body)
                    ],
                )
                (supply,) = [card for card in cards if card.startswith("vsup ")]
                self.assertIn("112u 1.5 132u 6", supply)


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
            + "(netlist, step, to_s, graded_output, rail):\n"
            + f"    if netlist == {FIVE_VOLT_BODY!r}:\n"
            + f"        to_s = {PATCHED_FIVE_VOLT!r}\n"
            + "    return _unshortened("
            + "netlist, step, to_s, graded_output, rail)",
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
    # step, 10 ns -> 5 ns, #976's. The stop is edited at its definition, by
    # ``test_a_stop_definition_edit_moves_each_deck_with_its_request``.
    EDITS = ((STEP, "5n"), (START, "130u"))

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

    def test_a_stop_definition_edit_moves_each_deck_with_its_request(
        self,
    ) -> None:
        """The generator, run once with the stop's definition edited to
        240 us: in each hold, on every grid, the deck's active PWL card ends
        where its request's transient does, its header says so, and no other
        card of the deck moves. The definition is edited where it stands:
        the decks are declared at import, ahead of any override installed
        above the entry point."""
        committed = f'{self.STOP} = "220u"\n'

        def lengthen_stop(tmp: pathlib.Path) -> None:
            _replace_once(
                self, tmp / self.GENERATOR, committed, f'{self.STOP} = "240u"\n'
            )

        tmp = _run_in_sandbox(self, self.GENERATOR, lengthen_stop)
        documents = _compare_regenerated(
            self, tmp, self.DIRECTORY, self.HOLDS + _all_twins(self.HOLDS)
        )
        for name, (before, after) in documents.items():
            with self.subTest(request=name):
                self.assertEqual(
                    after, self._replayed(before, self.STOP, "240u")
                )
                body = before["netlist"]
                cards = _deck_cards(STARTUP_KLT / body)
                (supply,) = [card for card in cards if card.startswith("vsup ")]
                volts = supply.removesuffix(")").split()[-1]
                moved = supply.replace(f" 220u {volts})", f" 240u {volts})")
                self.assertNotEqual(moved, supply)
                self.assertEqual(
                    _deck_cards(tmp / self.DIRECTORY / body),
                    [moved if card == supply else card for card in cards],
                )
                text = (tmp / self.DIRECTORY / body).read_text()
                self.assertIn(f"hold {volts} V to 240 us.", text)
                self.assertNotIn("220 us", text)

    def test_a_shared_timing_edit_moves_all_three_holds(self) -> None:
        """The generator, run once for the step and once for the settled
        start: in all three holds alike the value moves wherever it is set --
        ``analysis`` alone for the step, every windowed row's ``FROM=`` alone
        for the start -- and nothing else in them changes, each row keeping
        its measurements and limits; every other study request keeps its
        committed bytes. The stop, which the decks read too, has a test of
        its own above."""
        for edited, patched in self.EDITS:
            with self.subTest(edited=edited):
                install = _install_above_entry_point(
                    self.GENERATOR, f"{edited} = {patched!r}"
                )
                # The 1k-grid holds (issue #1234) share the three timings:
                # that grid is this one with the deck swapped.
                documents = _regenerate_under_edit(
                    self, self.GENERATOR, install,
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
        cls.levels = _load_harness("uvlo_levels")
        cls.limits = _load_harness("uvlo_limits")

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
            self, self.GENERATOR, take_second_edge,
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

    The three grids derived from those cases -- the 1k-flavour candidate's,
    the resized-mirror variant's and the mirror-length sweep's -- are each
    one call of one derivation (issue #1326), which computes a member's
    deck name once: the file its body is rendered under, its request's
    ``netlist`` and, through ``_startup_request_name()``, its request's
    file. Their decks and requests were two derivations before, each handed
    the grid's infix on its own.

    The parity off the committed requests, which survives a deliberate
    re-pin, and the renames in a sandbox -- one case, then one grid -- which
    the bytes cannot show.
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
    # The grid rename (issue #1326): a derived grid's infix, rebound in the
    # sandbox's script to one no committed file carries.
    RENAMED_GRID = "renamed-grid"
    # Each derived grid: the name the generator gives its infix, which the
    # rename rebinds; the infix its committed files carry; and its cases --
    # the committed twelve over a candidate, or the mirror-length sweep's
    # graded eleven.
    DERIVED_GRIDS = (
        ("STARTUP_1K_INFIX", STARTUP_1K_INFIX, 12),
        ("STARTUP_BIGMIRROR_INFIX", STARTUP_BIGMIRROR_INFIX, 12),
        ("STARTUP_LMOS_INFIX", STARTUP_LMOS_INFIX, 11),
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

    def _written_with_renames(
        self, tmp: pathlib.Path, old: set[str], renamed: set[str], what: str
    ) -> list[str]:
        """The files a sandbox run wrote, relative to the sandbox and sorted,
        held to exactly the generator's committed files with ``old`` --
        file names in the study directory -- written as ``renamed``: the old
        ones are not written, the renamed ones are, and every other request,
        deck and campaign keeps its committed bytes. ``what`` names the
        rename, for the message."""
        staged, present = _staged_and_present(tmp, self.GENERATOR, self.DIRECTORY)
        written = sorted(present - staged)
        _, pinned = _committed_startup_outputs(self.GENERATOR, self.DIRECTORY)
        gone = {f"{self.DIRECTORY}/{name}" for name in old}
        moved = {f"{self.DIRECTORY}/{name}" for name in renamed}
        expected = (pinned - gone) | moved
        self.assertEqual(
            written,
            sorted(expected),
            f"{self.GENERATOR} does not write exactly its committed files with "
            f"{what}: "
            f"{sorted(set(written) - expected)} written but not expected; "
            f"{sorted(expected - set(written))} expected but not written",
        )
        for rel in sorted(pinned - gone):
            with self.subTest(kept=rel):
                self.assertEqual((tmp / rel).read_bytes(), (SIM / rel).read_bytes())
        return written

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
        self._written_with_renames(
            tmp, old, renamed,
            f"{self.THREE_VOLT} and its deck renamed on each grid",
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

    def test_a_grid_renamed_once_moves_its_decks_and_requests_together(
        self,
    ) -> None:
        """The generator, run once per derived grid with that grid's infix
        renamed to an unused one -- its constant rebound above the guard --
        so the rename reaches the grid's decks and its requests alike (issue
        #1326). Each case of the grid -- twelve, or the sweep's graded
        eleven -- is written under the new infix: its request filed under
        its deck's name and running the deck rendered in that run, as the
        committed request with the deck swapped, and its deck with the
        committed deck's bytes, a derived body's header naming its source
        and its DUT and not its own file. The grid's old requests and decks
        are not written, every other file keeps its committed bytes, and
        every startup request of the run runs a deck that run wrote.

        The infix has one name, and that is all rebinding it can show: a
        grid whose decks and requests came from two calls handed the same
        constant passes this as the one derivation does. On those two calls
        it was the infix changed at the deck call alone that left every
        request of the grid on a deck never written, the generator exiting
        0; one call per grid leaves no second place to change, and this
        holds what that call writes. A second typed copy of the infix does
        not follow the name, so what it feeds fails here: a request left on
        a deck the run did not write, or a file not written under the new
        infix. The script's text is not read for it (issue #1330)."""
        for constant, infix, cases in self.DERIVED_GRIDS:
            with self.subTest(grid=infix):
                self._assert_grid_renamed_once(constant, infix, cases)

    def test_a_comment_quoting_a_grid_leaves_its_rename_unchanged(
        self,
    ) -> None:
        """The same run per derived grid, on a script whose comments quote
        every derived grid's infix -- one comment ahead of the script's
        first statement and one after its last (issue #1330). A comment is
        not a place a grid is named: the generator writes the same files
        with it or without it, so the rename moves the grid as it does on
        the committed script. Read off the script's text, the rename
        counted each quote as a typed copy of the infix and failed, and
        replacing the first of them renamed a comment and no grid."""
        quoted = ", ".join(f'"{infix}"' for _, infix, _ in self.DERIVED_GRIDS)

        def comment(tmp: pathlib.Path) -> None:
            script = tmp / self.GENERATOR
            mention = f"# The derived startup grids: {quoted}.\n"
            script.write_text(mention + script.read_text() + mention)

        for constant, infix, cases in self.DERIVED_GRIDS:
            with self.subTest(grid=infix):
                self._assert_grid_renamed_once(constant, infix, cases, comment)

    def _assert_grid_renamed_once(
        self,
        constant: str,
        infix: str,
        cases: int,
        before: Callable[[pathlib.Path], None] | None = None,
    ) -> None:
        """One sandbox run with the grid ``infix`` names renamed -- the
        generator's ``constant`` rebound above its entry point -- held to
        what ``test_a_grid_renamed_once_moves_its_decks_and_requests_together``
        states for a grid of ``cases`` members. ``before`` is a sandbox edit
        applied ahead of the rename."""
        rename = _install_above_entry_point(
            self.GENERATOR, f"{constant} = {self.RENAMED_GRID!r}"
        )

        def edit(tmp: pathlib.Path) -> None:
            if before is not None:
                before(tmp)
            rename(tmp)

        tmp = _run_in_sandbox(self, self.GENERATOR, edit)
        klt = tmp / self.DIRECTORY

        committed = _tracked_startup_requests(infix)
        self.assertEqual(len(committed), cases)
        old, renamed = set(), set()
        for path in committed:
            case = path.name.removeprefix(_startup_prefix(infix)).removesuffix(".json")
            old_deck = _grid_deck(f"body-startup-{case}.spice", infix)
            new_deck = _grid_deck(f"body-startup-{case}.spice", self.RENAMED_GRID)
            new_request = f"{_startup_prefix(self.RENAMED_GRID)}{case}.json"
            old |= {old_deck, path.name}
            renamed |= {new_deck, new_request}
            with self.subTest(request=new_request):
                # The renamed request runs the deck rendered under the new
                # infix, and is the committed request with the deck swapped
                # ...
                request = _parse_request((klt / new_request).read_bytes())
                self.assertEqual(request["netlist"], new_deck)
                before = _parse_request(path.read_bytes())
                self.assertEqual(before["netlist"], old_deck)
                self.assertEqual({**request, "netlist": old_deck}, before)
                # ... over the committed deck's own bytes.
                self.assertEqual(
                    (klt / new_deck).read_bytes(),
                    (STARTUP_KLT / old_deck).read_bytes(),
                )

        # Exactly the files the generator commits, the one grid renamed:
        # its old requests and decks are not written and the renamed ones
        # are, and every other file -- the other grids, the trip requests
        # and decks and the campaigns -- keeps its committed bytes.
        written = self._written_with_renames(
            tmp, old, renamed, f"the {infix} startup grid renamed"
        )

        # Every startup request of the run, the renamed grid's and the
        # other three grids' alike, runs a deck that run wrote and is filed
        # under that deck's name; the renamed grid carries its cases.
        startup = [
            pathlib.Path(rel).name
            for rel in written
            if pathlib.Path(rel).name.startswith(_startup_prefix(""))
        ]
        renamed_prefix = _startup_prefix(self.RENAMED_GRID)
        self.assertEqual(
            sum(name.startswith(renamed_prefix) for name in startup), cases
        )
        for name in startup:
            with self.subTest(request=name):
                deck = json.loads((klt / name).read_text())["netlist"]
                self.assertIn(
                    f"{self.DIRECTORY}/{deck}",
                    written,
                    f"{name} runs a deck {self.GENERATOR} did not render",
                )
                case = deck.removeprefix("body-").removesuffix(".spice")
                self.assertEqual(name, f"request-{case}.json")


class CandidateStartupGridParity:
    """The parity a candidate's startup grid is held to, one definition for
    the two candidate classes that read it off the committed files.

    ``INFIX`` names the grid -- the infix its decks carry between
    ``startup-`` and the stimulus -- and ``VARIANT`` and ``CONTROL`` the
    candidate's DUT and its no-kick twin under ``STUDY``; ``KICK`` is the
    instance the control does without. ``_dut_lines`` reads a DUT below its
    header, and ``_over`` a deck as the deck it was written over with one
    include swapped; the two ``test_*`` methods read a candidate's grid
    through them, so a rule changed here moves for both candidates. What
    the variant changes in its baseline, and the rest of what a study holds
    its own files to, stay the class's own. A mixin, not a test case: it is
    not a ``TestCase``, so it runs only through the classes that use it.
    """

    STUDY = STARTUP_KLT.parent
    KICK = "XMKICK"

    @classmethod
    def _dut_lines(cls, name: str) -> list[str]:
        # Below the header: from the commented ``.subckt`` card on.
        lines = (cls.STUDY / name).read_text().splitlines()
        (start,) = [
            index for index, line in enumerate(lines) if line.startswith("*.subckt uvlo ")
        ]
        return lines[start:]

    def _over(self, baseline: str, twin: str, dut: str, base_dut: str) -> None:
        """``twin`` is ``baseline`` -- two deck names under ``STARTUP_KLT`` --
        with its DUT include of ``base_dut`` swapped for ``dut``, and every
        line it adds above the baseline is a comment."""
        include = f'.include "../{base_dut}"'
        self.assertEqual(_deck_cards(STARTUP_KLT / baseline).count(include), 1, baseline)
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

    def test_the_negative_control_is_the_variant_without_the_kicker(self) -> None:
        """The grid's control DUT is the variant with the ``XMKICK`` instance
        (and its continuation) deleted, as the committed control's is the
        committed candidate's."""
        variant = self._dut_lines(self.VARIANT)
        control = self._dut_lines(self.CONTROL)
        (kick,) = [i for i, line in enumerate(variant) if line.startswith(self.KICK)]
        self.assertTrue(variant[kick + 1].startswith("+"), "the kicker has no continuation")
        self.assertEqual(control, variant[:kick] + variant[kick + 2 :])
        self.assertFalse(any(line.startswith(self.KICK) for line in control))

    def test_the_startup_grid_is_the_committed_grid_over_the_variant(self) -> None:
        """Twelve startup requests over the candidate, one per committed
        stimulus, each its twin parsed-equal but for ``netlist``, and each
        netlist the twin's deck with the candidate's infix; each deck is the
        twin's deck with the DUT include swapped -- the control's for the
        control's nokick DUT -- and nothing else."""
        twins = {path.name: path for path in _tracked_startup_requests(self.INFIX)}
        self.assertEqual(len(twins), 12)
        self.assertEqual(
            sorted(twins),
            sorted(_grid_twin(p.name, self.INFIX) for p in _tracked_startup_requests()),
        )
        for name, path in sorted(twins.items()):
            committed_name = name.replace(_startup_prefix(self.INFIX), _startup_prefix(""))
            committed = _parse_request((STARTUP_KLT / committed_name).read_text())
            netlist = _grid_deck(committed["netlist"], self.INFIX)
            with self.subTest(request=name):
                self.assertEqual(
                    _parse_request(path.read_text()),
                    {**committed, "netlist": netlist},
                )
            nokick = "nokick" in committed_name
            self._over(
                committed["netlist"],
                netlist,
                self.CONTROL if nokick else self.VARIANT,
                "uvlo_bandgap_ref_nokick.spice" if nokick else "uvlo_bandgap_ref.spice",
            )


class The1kFlavourExperimentDiffersInTheTwoResistorsAlone(
    CandidateStartupGridParity, unittest.TestCase
):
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
    deliberate re-pin. The kicker deletion and the startup grid are
    ``CandidateStartupGridParity``'s; the two resistors and the trip decks
    are its own.
    """

    INFIX = STARTUP_1K_INFIX
    BASELINE = "uvlo_bandgap_ref_pdk_r.spice"
    VARIANT = "uvlo_bandgap_ref_pdk_r_1k.spice"
    CONTROL = "uvlo_bandgap_ref_pdk_r_1k_nokick.spice"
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

    def test_the_trip_decks_are_the_candidates_decks_over_the_variant(self) -> None:
        """Both of the variant's trip decks are the PDK-resistor candidate's
        -- the graded 20 us one and the 200 us one -- with the DUT include
        swapped and nothing else."""
        for baseline, twin in self.TRIPS:
            with self.subTest(deck=twin):
                self._over(baseline, twin, self.VARIANT, self.BASELINE)


class TheResizedMirrorExperimentDiffersInTheFiveDevicesAlone(
    CandidateStartupGridParity, unittest.TestCase
):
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
    committed files, so it survives a deliberate re-pin. The kicker
    deletion and the startup grid are ``CandidateStartupGridParity``'s; the
    five devices, the sweep DUT, the trip decks, the campaign and the
    length axis are its own, as are the intermediate mirror lengths'
    campaigns (issue #1317): each length's trip body is the variant's over
    the parameterised DUT with the length fixed by one card, and its
    campaign, trip request and control are the variant's with the deck
    swapped.
    """

    INFIX = STARTUP_BIGMIRROR_INFIX
    BASELINE = "uvlo_bandgap_ref_pdk_r_bigpair.spice"
    VARIANT = "uvlo_bandgap_ref_pdk_r_bigmirror.spice"
    CONTROL = "uvlo_bandgap_ref_pdk_r_bigmirror_nokick.spice"
    SWEEP_DUT = "uvlo_bandgap_ref_pdk_r_bigmirror_lmos.spice"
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
        cards = _deck_cards(self.STUDY / self.SWEEP_DUT)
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
                cards = _deck_cards(STARTUP_KLT / baseline)
                self.assertEqual(cards.count(include), 1, baseline)
                self.assertEqual(
                    _deck_cards(STARTUP_KLT / twin),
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

    def test_the_intermediate_lengths_are_the_variant_at_a_fixed_length(self) -> None:
        """Each intermediate mirror length (issue #1317) is the variant at
        that length and nothing else, read off the committed files.

        Its trip body is the variant's trip body's cards with the DUT
        include swapped for the parameterised DUT's and one ``.param`` card
        right after it fixing ``lmos`` -- the deck's last definition of the
        parameter, so the one ngspice applies over the DUT's own default of
        20; its trip request and determinism control are the variant's with
        the deck swapped; and its campaign is the variant's campaign --
        draws, seeds, corner sections, ramp, limits and negative control --
        over that body, so it is study 5's draws on the circuit at that
        length. The sweep's ``corners.params`` axis is deliberately not the
        route: a campaign carrying it would differ from the committed spec
        in more than ``netlist`` and would move the per-point seeds.
        """
        variant_cards = _deck_cards(STARTUP_KLT / self.TRIP_DECK)
        include = f'.include "../{self.VARIANT}"'
        (position,) = [i for i, card in enumerate(variant_cards) if card == include]
        (declared,) = [
            card
            for card in _deck_cards(self.STUDY / self.SWEEP_DUT)
            if card.startswith(".param ")
        ]
        self.assertEqual(declared, ".param lmos=20", "the DUT's own default")
        campaign = json.loads((STARTUP_KLT / self.CAMPAIGN).read_text())
        self.assertEqual(campaign["netlist"], self.TRIP_DECK)
        for length in LMOS_CAMPAIGN_LENGTHS:
            deck = f"body-bandgap-pdk-r-bigmirror-lmos{length}-trip.spice"
            with self.subTest(length=length):
                cards = _deck_cards(STARTUP_KLT / deck)
                self.assertEqual(
                    cards,
                    variant_cards[:position]
                    + [f'.include "../{self.SWEEP_DUT}"', f".param lmos={length}"]
                    + variant_cards[position + 1 :],
                )
                # ... the card is the deck's only and last definition of the
                # parameter it fixes.
                self.assertEqual(
                    [card for card in cards if card.startswith(".param ")],
                    [f".param lmos={length}"],
                )
                for kind in ("trip", "trip-mc0"):
                    committed = _parse_request(
                        (STARTUP_KLT / f"request-bandgap-pdk-r-bigmirror-{kind}.json").read_text()
                    )
                    twin = STARTUP_KLT / f"request-bandgap-pdk-r-bigmirror-lmos{length}-{kind}.json"
                    self.assertEqual(
                        _parse_request(twin.read_text()),
                        {**committed, "netlist": deck},
                        kind,
                    )
                self.assertEqual(
                    json.loads(
                        (
                            STARTUP_KLT
                            / f"campaign-bandgap-pdk-r-bigmirror-lmos{length}.json"
                        ).read_text()
                    ),
                    {**campaign, "netlist": deck},
                )


if __name__ == "__main__":
    unittest.main()
