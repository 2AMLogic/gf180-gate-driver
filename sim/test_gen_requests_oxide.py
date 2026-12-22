#!/usr/bin/env python3
"""The oxide-safety generator's requests follow its manifest and the harness.

    python3 sim/test_gen_requests_oxide.py    # or: python3 -m unittest ...

The per-area sibling of ``sim/test_gen_requests.py`` (issue #1266), which
holds the byte comparison the oxide-safety generator
(``level-shifter-oxide-safety-postlayout/klt/gen_requests.py``) is held to.
The byte comparison cannot see a value typed twice within one path move in
one place and not the other, so the classes here read those parities off the
committed requests, envelopes and manifest instead: the harness bench and
grid the two DUTs' requests restate, the one build both share, the `wave`
step's cards and sample times, the shared bound resolver, the grid each
committed envelope covers, and the refusal of a malformed transient command,
which the drive CLIs' manifests are held to as well. An edit goes into a
sandbox manifest or harness module and the requests are read back; a check
reads what a path writes or renders, never how its source imports or spells
a constant (the operator's ruling, #796). Each class's docstring carries its
own rationale.

Standard-library ``unittest`` only, PDK-free and klt-free, like the byte
comparison; the sandbox, loader and regression helpers are
``sim/gen_requests_testlib.py``'s, and nothing under ``sim/`` is written.
"""

from __future__ import annotations

import json
import pathlib
import shutil
import sys
import tempfile
import unittest
from collections.abc import Callable
from functools import partial
from unittest import mock


SIM = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(SIM))

from gen_requests_testlib import (  # noqa: E402
    DriveTransientEdit,
    EditedManifestSandbox,
    OxideTransientEdit,
    _load_by_path,
    _load_harness,
    _run_generator,
    _written_requests,
)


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
