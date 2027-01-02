#!/usr/bin/env python3
"""The UVLO override study's generator: what it writes, read from what it writes.

Stdlib-only, no ``klt``, no PDK, no ngspice. The generator writes into the
directory it is handed, so nothing under ``sim/`` is written here; its one
committed output, ``dut-gated.spice``, is held to what it renders from the
committed design.
"""

from __future__ import annotations

import hashlib
import json
import pathlib
import re
from collections import Counter
from copy import deepcopy
import shutil
import sys
import tempfile
import unittest
from unittest import mock

SIM = pathlib.Path(__file__).resolve().parent
STUDY = pathlib.Path("uvlo-override-study") / "klt"
SCRIPT = STUDY / "gen_requests.py"
CORE_KLT = pathlib.Path("gate-driver-core-drive-with-uvlo") / "klt"
DUT = pathlib.Path("design/netlist/gate_driver_core.spice")
ARMS = ("committed", "gated")
# Each hold request's filename stem and the one (logic V, drive V) pair it runs at.
HOLD_RAILS = {
    "vdrv1p0": (3.3, 1.0),
    "vdrv2p0": (3.3, 2.0),
    "vdrv3p0": (3.3, 3.0),
    "vdrv4p0": (3.3, 4.0),
    "lowline": (2.97, 4.5),
}

sys.path.insert(0, str(SIM))
from gen_requests_testlib import (  # noqa: E402
    MOVED_DUT,
    MOVED_DUT_MARKER,
    _expect_moved_dut,
    _load_by_path,
    _seconds,
    _stage_moved_dut,
    run_output_generator,
)
from harness import klt_lockout_hold as bench  # noqa: E402
from harness.corners import CORNERS  # noqa: E402
from harness.schematic_deck import cards, include_target  # noqa: E402

# What the generator reads outside the harness, relative to sim/.
INPUTS = (
    SCRIPT,
    STUDY / "dut-gated.spice",
    CORE_KLT / "body.spice",
    CORE_KLT / "design.ngspice",
    CORE_KLT.parent / "testbench" / "tb.json",
)


def mirror(root: pathlib.Path) -> None:
    """Stage a sandbox: the harness, the generator's inputs, the committed DUT."""
    shutil.copytree(
        SIM / "harness", root / "sim" / "harness", ignore=shutil.ignore_patterns("__pycache__")
    )
    for rel in INPUTS:
        dest = root / "sim" / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(SIM / rel, dest)
    dest = root / DUT
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(SIM.parent / DUT, dest)


def measurements(request: dict) -> dict[str, dict]:
    return {row["name"]: row for row in request["measurements"]}


class OverrideStudyGenerator(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls._tmp.cleanup)
        cls.root = pathlib.Path(cls._tmp.name)
        mirror(cls.root)
        cls.out = cls.root / "out"
        # Generation also checks the committed dut-gated.spice against the committed design.
        run = run_output_generator(cls.root / "sim", SCRIPT, cls.out)
        assert run.returncode == 0, run.stderr
        cls.requests = {
            path.name: json.loads(path.read_text())
            for path in sorted(cls.out.glob("request-*.json"))
        }

    def test_the_variant_is_the_committed_design_with_four_edits(self) -> None:
        committed = (SIM.parent / DUT).read_text().split("\n")
        gated = (self.root / "sim" / STUDY / "dut-gated.spice").read_text().split("\n")
        self.assertEqual(gated[0], "* gate_driver_core_gated.spice -- STUDY VARIANT of design/netlist/gate_driver_core.spice")
        self.assertEqual(gated[14], "", "the header is fourteen comment lines and a blank one")
        body = gated[15:]
        continuation = "+ ps='2*int((nf+2)/2) * (W/nf + 0.18u)' nrd='0.18u / W' nrs='0.18u / W' sa=0 sb=0 sd=0 m=1"
        removed = Counter(
            [
                "x2 VDD_DRV IN_DRV OUT GND_DRV output_stage",
                "x3 VDD_DRV OUT GND_DRV uvlo",
                ".subckt output_stage VDD_DRV IN_DRV OUT GND_DRV",
                ".subckt uvlo VDD_DRV OUT GND_DRV",
                "XMN1 n1 IN_DRV GND_DRV GND_DRV nfet_06v0 L=0.70u W=2.0u nf=1 ad='int((nf+1)/2) * W/nf * 0.18u' as='int((nf+2)/2) * W/nf * 0.18u' pd='2*int((nf+1)/2) * (W/nf + 0.18u)'",
                "+ ps='2*int((nf+2)/2) * (W/nf + 0.18u)' nrd='0.18u / W' nrs='0.18u / W' sa=0 sb=0 sd=0 m=800",
            ]
        )
        added = Counter(
            [
                "x2 VDD_DRV IN_DRV OUT GND_DRV uvlo_ok output_stage",
                "x3 VDD_DRV OUT GND_DRV uvlo_ok uvlo",
                ".subckt output_stage VDD_DRV IN_DRV OUT GND_DRV UVLO_OK",
                "*.ipin UVLO_OK",
                ".subckt uvlo VDD_DRV OUT GND_DRV uvlo_ok",
                "*.opin uvlo_ok",
                "XMP1B n1 UVLO_OK VDD_DRV VDD_DRV pfet_06v0 L=0.55u W=4.4u nf=1 ad='int((nf+1)/2) * W/nf * 0.18u' as='int((nf+2)/2) * W/nf * 0.18u' pd='2*int((nf+1)/2) * (W/nf + 0.18u)'",
                "XMN1 n1 IN_DRV n1s GND_DRV nfet_06v0 L=0.70u W=4.0u nf=1 ad='int((nf+1)/2) * W/nf * 0.18u' as='int((nf+2)/2) * W/nf * 0.18u' pd='2*int((nf+1)/2) * (W/nf + 0.18u)'",
                "XMN1B n1s UVLO_OK GND_DRV GND_DRV nfet_06v0 L=0.70u W=4.0u nf=1 ad='int((nf+1)/2) * W/nf * 0.18u' as='int((nf+2)/2) * W/nf * 0.18u' pd='2*int((nf+1)/2) * (W/nf + 0.18u)'",
                "+ ps='2*int((nf+2)/2) * (W/nf + 0.18u)' nrd='0.18u / W' nrs='0.18u / W' sa=0 sb=0 sd=0 m=8",
                continuation,
                continuation,
            ]
        )
        self.assertEqual(Counter(body), Counter(committed) - removed + added)

    def test_each_body_includes_its_arm_dut_and_the_switch_deck(self) -> None:
        self.assert_bodies_include_their_sources(self.out, self.root)

    def test_drive_and_hold_bodies_use_one_read_of_the_source_deck(self) -> None:
        edited = self.root / "edited"
        mirror(edited)
        study = _load_by_path(edited / "sim" / SCRIPT, "uvlo_override_for_test")
        deck = study.CORE_KLT / "body.spice"

        read_text = pathlib.Path.read_text
        deck_reads = 0

        def edit_after_read(path, *args, **kwargs):
            nonlocal deck_reads
            text = read_text(path, *args, **kwargs)
            if path == deck:
                deck_reads += 1
                if deck_reads == 1:
                    deck.write_text("* edited during generation\n" + text)
            return text

        # Resolved, as the CLI does it: TMPDIR may be a symlink.
        out = (edited / "out").resolve()
        with mock.patch.object(pathlib.Path, "read_text", edit_after_read):
            study.generate(out)
        for arm in ARMS:
            for bench in ("drive", "hold"):
                name = f"body-{bench}-{arm}.spice"
                with self.subTest(body=name):
                    self.assertEqual((out / name).read_bytes(), (self.out / name).read_bytes())
        self.assertEqual(deck_reads, 1)

    def test_an_output_directory_beside_the_dut_still_includes_each_arm_dut(self) -> None:
        # There the relative DUT path is "../gate_driver_core.spice" (issue #1581).
        adjacent = self.root / "adjacent"
        mirror(adjacent)
        out = adjacent / DUT.parent / "study"
        run = run_output_generator(adjacent / "sim", SCRIPT, out)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assert_bodies_include_their_sources(out, adjacent)

    def assert_bodies_include_their_sources(
        self, out: pathlib.Path, root: pathlib.Path, dut: pathlib.Path | str = DUT
    ) -> None:
        """``dut`` is the committed arm's DUT, relative to the sandbox's root."""
        bodies = sorted(out.glob("body-*.spice"))
        self.assertEqual(len(bodies), 9)
        for path in bodies:
            if path.stem == "body-mpd-bleed":
                continue  # one card and no DUT include: tested below
            arm = path.stem.rsplit("-", 1)[1]
            included = [
                (out / target.strip('"')).resolve()
                for target in map(include_target, cards(path.read_text()))
                if target is not None
            ]
            with self.subTest(body=path.name):
                self.assertEqual(included[0], (root / "sim" / CORE_KLT / "design.ngspice").resolve())
                self.assertEqual(
                    included[1],
                    (
                        root / "sim" / STUDY / "dut-gated.spice"
                        if arm == "gated"
                        else root / dut
                    ).resolve(),
                )

    def test_the_bleed_bench_is_the_variants_hold_off_card_alone(self) -> None:
        body = (self.out / "body-mpd-bleed.spice").read_text()
        devices = [card for card in cards(body) if card.startswith("X")]
        variant = (self.root / "sim" / STUDY / "dut-gated.spice").read_text()
        self.assertEqual(len(devices), 1)
        self.assertTrue(devices[0].startswith("XMPD OUT lockout GND_DRV GND_DRV nfet_06v0 "))
        at = body.index(devices[0])
        card = "\n".join(body[at:].split("\n")[:2])
        self.assertTrue(card.endswith(" m=8"))
        self.assertIn(card, variant)
        request = self.requests["request-mpd-bleed.json"]
        self.assertEqual(request["netlist"], "body-mpd-bleed.spice")
        self.assertEqual(len(request["corners"]["process"]) * len(request["corners"]["temperature_c"]), 15)
        self.assertIn(1.8, request["corners"]["supply_v"]["vgate"])

    def test_an_earlier_local_xmpd_does_not_change_the_bleed_bench(self) -> None:
        edited = self.root / "local-xmpd"
        mirror(edited)
        dut = edited / DUT
        dut.write_text(
            ".subckt other out gate gnd\n"
            "XMPD out gate gnd gnd nfet_06v0 L=0.7u W=1u\n"
            "+ m=1\n"
            ".ends\n" + dut.read_text()
        )
        study = _load_by_path(edited / "sim" / SCRIPT, "uvlo_override_for_test")
        out = (edited / "out").resolve()
        study.generate(out, refresh_dut=True)
        bleed = "body-mpd-bleed.spice"
        self.assertEqual((out / bleed).read_bytes(), (self.out / bleed).read_bytes())

    def test_swapped_pull_up_and_series_cards_are_each_edited_in_place(self) -> None:
        swapped = self.root / "swapped"
        mirror(swapped)
        dut = swapped / DUT
        lines = dut.read_text().split("\n")
        at = next(i for i, line in enumerate(lines) if line.startswith("XMP1 n1 "))
        self.assertTrue(lines[at + 2].startswith("XMN1 n1 "), "the two cards are adjacent")
        lines[at : at + 4] = lines[at + 2 : at + 4] + lines[at : at + 2]
        dut.write_text("\n".join(lines))
        out = swapped / "out"
        run = run_output_generator(swapped / "sim", SCRIPT, out)
        self.assertEqual(run.returncode, 1)
        self.assertIn("does not match", run.stderr)
        self.assertFalse(out.exists())

        study = _load_by_path(swapped / "sim" / SCRIPT, "uvlo_override_for_test")
        study.generate(out.resolve(), refresh_dut=True)
        variant = (swapped / "sim" / STUDY / "dut-gated.spice").read_text()
        reviewed = (self.root / "sim" / STUDY / "dut-gated.spice").read_text()
        # Same cards, each with its continuation, whatever their order.
        for head in ("XMP1 ", "XMP1B ", "XMN1 ", "XMN1B "):
            with self.subTest(card=head.strip()):
                found = [card for card in cards(variant) if card.startswith(head)]
                self.assertEqual(found, [card for card in cards(reviewed) if card.startswith(head)])
                self.assertEqual(len(found), 1)
        bleed = "body-mpd-bleed.spice"
        self.assertEqual((out / bleed).read_bytes(), (self.out / bleed).read_bytes())

    def test_the_hold_bench_runs_on_both_arms_over_the_fifteen_corners(self) -> None:
        self.assertCountEqual(
            [name for name in self.requests if name.startswith("request-hold-")],
            [f"request-hold-{arm}-{stem}.json" for arm in ARMS for stem in HOLD_RAILS],
        )
        processes = [
            {"name": name, "sections": list(CORNERS[name].sections)}
            for name in ("tt", "ff", "ss", "fs", "sf")
        ]
        for stem, (logic, drive) in HOLD_RAILS.items():
            with self.subTest(rails=stem):
                # Each rail's request carries the whole grid itself, so no other
                # rail's request can supply a corner this one leaves out. Order
                # within an axis is left to the generator.
                committed = self.requests[f"request-hold-committed-{stem}.json"]
                self.assertEqual(committed["netlist"], "body-hold-committed.spice")
                self.assertEqual(
                    [step["name"] for step in committed["analysis_steps"]],
                    ["op_low", "op_high", "hold"],
                )
                axes = committed["corners"]
                self.assertEqual(set(axes), {"process", "temperature_c", "supply_v"})
                self.assertCountEqual(axes["process"], processes)
                self.assertCountEqual(axes["temperature_c"], [-40.0, 27.0, 125.0])
                self.assertEqual(axes["supply_v"], {"vsup_logic": [logic], "vsup_drv": [drive]})
                # The gated request is the committed one on the gated body, reading
                # uvlo_ok as the variant's top-level net, not as x3's internal node.
                expected = deepcopy(committed)
                expected["netlist"] = "body-hold-gated.spice"
                for step in expected["analysis_steps"]:
                    if step["name"] in ("op_low", "op_high"):
                        rows = measurements(step)
                        self.assertIn("uvlo_ok_v", rows, step["name"])
                        self.assertEqual(rows["uvlo_ok_v"]["expr"], "v(x3.uvlo_ok)", step["name"])
                        rows["uvlo_ok_v"]["expr"] = "v(uvlo_ok)"
                self.assertEqual(expected, self.requests[f"request-hold-gated-{stem}.json"])

    def test_hold_comparisons_follow_the_last_window_of_each_input_state(self) -> None:
        study = _load_by_path(SIM / SCRIPT, "uvlo_override_for_test")
        out = self.root / "split"
        with mock.patch.multiple(
            bench,
            HIGH_WINDOWS=bench.HIGH_WINDOWS[:-1] + (("h5", 4000, 4500), ("h6", 4500, 5000)),
            LOW_WINDOWS=bench.LOW_WINDOWS[:-1] + (("l2", 5600, 5800), ("l3", 5800, 6000)),
        ):
            study.generate(out)
        for path in self.out.glob("request-hold-*.json"):
            with self.subTest(request=path.name):
                request = json.loads((out / path.name).read_text())
                self.assertEqual(
                    [row["expr"] for row in request["measurements"]],
                    ["hold.idrv_h6_a - op_high.idrv_a", "hold.idrv_l3_a - op_low.idrv_a"],
                )

    def test_ramp_and_response_stimuli_are_seconds_and_voltages(self) -> None:
        for name, request in self.requests.items():
            if not name.startswith(("request-ramp-", "request-response-")):
                continue
            for step in request["analysis_steps"]:
                pwl = step["alter"]["vsup_drv"]["pwl"]
                with self.subTest(request=name, step=step["name"]):
                    times, levels = pwl[0::2], pwl[1::2]
                    stop = _seconds(step["analysis"]["args"].split()[1])
                    self.assertEqual(times, sorted(times))
                    self.assertAlmostEqual(times[-1], float(stop), delta=1e-15)
                    self.assertEqual(min(levels), 0.0)
                    self.assertLess(max(levels), 6.1)
                    self.assertTrue(step["reset"])
        self.assert_default_ramps(self.out, edge_s=20e-6, peak_v=5.5)

    def assert_drive_pwl(self, body: str, pwl: list[float]) -> None:
        card = next(line for line in cards(body) if line.startswith("vsup_drv "))
        literals = card.split("pwl(")[1].removesuffix(")").split()
        self.assertEqual(len(literals), len(pwl))
        for i in range(0, len(pwl), 2):
            time, volts = literals[i : i + 2]
            # Both decks start at a bare zero and suffix the later times.
            seconds = float(time) if i == 0 else float(_seconds(time))
            self.assertAlmostEqual(seconds, pwl[i], delta=1e-15)
            self.assertAlmostEqual(float(volts), pwl[i + 1], delta=1e-15)

    def assert_default_ramps(self, out: pathlib.Path, *, edge_s: float, peak_v: float) -> None:
        for arm in ARMS:
            with self.subTest(arm=arm, peak_v=peak_v):
                request = json.loads((out / f"request-ramp-{arm}-full.json").read_text())
                slow = next(step for step in request["analysis_steps"] if step["name"] == "slow")
                pwl = slow["alter"]["vsup_drv"]["pwl"]
                self.assertAlmostEqual(pwl[2], edge_s, delta=1e-15)
                self.assertEqual(pwl[3], peak_v)

                body = (out / f"body-ramp-{arm}.spice").read_text()
                self.assertIn(f"* VDD_DRV ramps 0 -> {peak_v} -> 0 V", body)
                self.assert_drive_pwl(body, pwl)

    def test_ramp_decks_and_energies_follow_changed_ramps(self) -> None:
        study = _load_by_path(self.root / "sim" / SCRIPT, "uvlo_override_for_test")
        out = self.root / "changed-ramp"
        measurement = study.measurement

        def renamed_power(name, *args, **kwargs):
            if name == "pdrv_avg_up_w":
                name = "pdrv_rise_w"
            return measurement(name, *args, **kwargs)

        tops = (("full", 5.75, 4.5), ("lowline", 4.5, 4.0))
        with mock.patch.multiple(
            study,
            RAMP_NS=(("slow", 23750), ("fast", 2000)),
            RAMP_TOPS=tops,
            measurement=renamed_power,
        ):
            study.generate(out)
        self.assert_default_ramps(out, edge_s=23.75e-6, peak_v=5.75)
        for arm in ARMS:
            for stem, peak_v, _ in tops:
                name = f"request-ramp-{arm}-{stem}.json"
                request = json.loads((out / name).read_text())
                steps = request["analysis_steps"]
                self.assertEqual([step["name"] for step in steps], ["slow", "fast"], name)
                self.assertEqual(len(request["measurements"]), len(steps), name)
                for step, energy in zip(steps, request["measurements"]):
                    rate = step["name"]
                    with self.subTest(request=name, rate=rate):
                        pwl = step["alter"]["vsup_drv"]["pwl"]
                        self.assertEqual(pwl[3], peak_v)
                        rise_s = pwl[2] - pwl[0]
                        power = measurements(step)["pdrv_rise_w"]
                        self.assertEqual(power["unit"], "W")
                        self.assertEqual(
                            power["spice"],
                            f".meas tran pdrv_rise_w AVG pdrv FROM=0 TO={rise_s * 1e9:g}n",
                        )
                        self.assertEqual(energy["name"], f"e_ramp_up_{rate}_j")
                        self.assertEqual(energy["unit"], "J")
                        self.assertEqual(energy["expr"], f"{rate}.pdrv_rise_w * {rise_s:g}")

    def test_default_response_follows_named_deep_step(self) -> None:
        study = _load_by_path(self.root / "sim" / SCRIPT, "uvlo_override_for_test")
        out = self.root / "changed-response"
        response_steps = (
            ("lowline", 4.8, 4.2, None),
            ("deep", 5.9, 1.7, study.FALLING_TYP),
        )

        # Timing that differs from the module's settings: the renderers must
        # take it from the points they are given.
        def edited_points(start_v, end_v):
            return ((0, 0), (1200, start_v), (2400, start_v), (2402, end_v), (4000, end_v))

        with mock.patch.multiple(study, RESPONSE_STEPS=response_steps, response_points=edited_points):
            study.generate(out)

        for arm in ARMS:
            with self.subTest(arm=arm):
                name = f"request-response-{arm}.json"
                steps = json.loads((out / name).read_text())["analysis_steps"]
                self.assertEqual([step["name"] for step in steps], ["lowline", "deep"])
                pwl = steps[1]["alter"]["vsup_drv"]["pwl"]
                self.assertEqual(pwl[1::2], [0, 5.9, 5.9, 1.7, 1.7])
                for step in steps:
                    self.assertEqual(step["analysis"]["args"], "0.05n 4000n")
                    rows = measurements(step)
                    if step["name"] == "lowline":
                        self.assertIn("TRIG v(VDD_DRV) VAL=4.5 FALL=1", rows["response_s"]["spice"])
                    for row in ("response_s", "t_uvlo_ok_fall_s", "t_vout_fall_s"):
                        self.assertEqual(
                            re.findall(r"TD=(\S+)", rows[row]["spice"]),
                            ["2400n"] * (2 if row == "response_s" else 1),
                            row,
                        )
                    for row in ("vout_start_v", "lockout_start_v"):
                        spice = rows[row]["spice"]
                        self.assertTrue(spice.endswith(" AT=2300n"), spice)
                    for row in ("vout_end_v", "lockout_end_v", "uvlo_ok_end_v", "idrv_end_a"):
                        spice = rows[row]["spice"]
                        self.assertTrue(spice.endswith(" AT=3900n"), spice)

                body = (out / f"body-response-{arm}.spice").read_text()
                self.assertIn("to the rail over 1200n, holds to 2400n, then", body)
                self.assertIn("steps down with a 2n edge", body)
                self.assert_drive_pwl(body, pwl)

    def test_drive_requests_restate_the_item5_shards_on_both_arms(self) -> None:
        probe_nodes = {
            "committed": {"uvlo_ok": "x3.uvlo_ok"},
            "gated": {"uvlo_ok": "uvlo_ok", "n1s": "x2.n1s"},
        }
        for shard in sorted((SIM / CORE_KLT).glob("request-*.json")):
            stem = shard.stem.removeprefix("request-")
            item5 = json.loads(shard.read_text())
            for arm in ARMS:
                name = f"request-drive-{arm}-{stem}.json"
                with self.subTest(arm=arm, shard=stem):
                    study = self.requests[name]
                    self.assertEqual(study["corners"], item5["corners"])
                    self.assertEqual(study["analysis"], item5["analysis"])
                    probes = [
                        {
                            "name": f"{signal}_{extreme}_v",
                            "unit": "V",
                            "expr": f"vec{extreme}(v({node}))",
                        }
                        for signal, node in probe_nodes[arm].items()
                        for extreme in ("min", "max")
                    ]
                    self.assertCountEqual(study["measurements"], item5["measurements"] + probes)
                    self.assertEqual(study["netlist"], f"body-drive-{arm}.spice")

    def test_drive_requests_build_shards_once_and_isolate_arm_edits(self) -> None:
        study = _load_by_path(SIM / SCRIPT, "uvlo_override_for_test")
        tb = study.manifest(study.CORE_KLT)
        bases = study.item5_shard_requests(tb)
        original_bases = deepcopy(bases)
        with mock.patch.object(study, "item5_shard_requests", return_value=bases) as build:
            requests = study.drive_requests(tb)
        build.assert_called_once_with(tb)
        self.assertEqual(
            list(requests),
            [f"request-drive-{arm}-{stem}.json" for arm in ARMS for stem, _ in bases],
        )

        committed = requests["request-drive-committed-nominal-main.json"]
        gated = requests["request-drive-gated-nominal-main.json"]
        original_gated = deepcopy(gated)
        committed["corners"]["temperature_c"].clear()
        committed["measurements"][0]["limits"].clear()
        committed["options"]["timeout_s"] = 1
        committed["batch"]["max_units_per_job"] = 1
        self.assertEqual(gated, original_gated)
        self.assertEqual(bases, original_bases)

    def test_requests_do_not_depend_on_the_output_directory(self) -> None:
        other = self.root / "nested" / "elsewhere"
        run = run_output_generator(self.root / "sim", SCRIPT, other)
        self.assertEqual(run.returncode, 0)
        for name in self.requests:
            self.assertEqual((other / name).read_bytes(), (self.out / name).read_bytes(), name)

    def test_a_deck_mismatch_refuses_before_anything_is_written(self) -> None:
        study = _load_by_path(self.root / "sim" / SCRIPT, "uvlo_override_for_test")
        render = study.bodies
        ramp_decks = [f"body-ramp-{arm}.spice" for arm in ARMS]

        def without_ramp(*args):
            return {name: text for name, text in render(*args).items() if name not in ramp_decks}

        def with_orphan(*args):
            return {**render(*args), "body-orphan.spice": ""}

        for label, renderer, message in (
            ("missing", without_ramp, f"not rendered {ramp_decks}, not requested []"),
            ("orphan", with_orphan, "not rendered [], not requested ['body-orphan.spice']"),
        ):
            with self.subTest(label):
                out = self.root / f"deck-{label}"
                with mock.patch.object(study, "bodies", renderer):
                    with self.assertRaisesRegex(ValueError, re.escape(message)):
                        study.generate(out)
                self.assertFalse(out.exists())

    def test_a_stale_variant_refuses_before_anything_is_written(self) -> None:
        stale = self.root / "stale"
        mirror(stale)
        (stale / "sim" / STUDY / "dut-gated.spice").write_text(
            (stale / "sim" / STUDY / "dut-gated.spice").read_text().replace("m=8", "m=9")
        )
        out = stale / "out"
        run = run_output_generator(stale / "sim", SCRIPT, out)
        self.assertEqual(run.returncode, 1)
        self.assertIn("does not match", run.stderr)
        self.assertFalse(out.exists())

    def test_a_moved_design_card_refuses_before_anything_is_written(self) -> None:
        moved = self.root / "moved"
        mirror(moved)
        (moved / DUT).write_text((moved / DUT).read_text().replace("W=2.0u", "W=2.2u"))
        out = moved / "out"
        run = run_output_generator(moved / "sim", SCRIPT, out)
        self.assertEqual(run.returncode, 1)
        self.assertIn("XMN1", run.stderr)
        self.assertFalse(out.exists())

    def test_a_marked_copy_of_the_design_under_another_name_reaches_both_arms(self) -> None:
        # Issue #2303. The generator validates the drive deck's DUT include,
        # then opens the design itself: the committed arm includes it and the
        # variant is rendered from it. The design is kept and a marked copy
        # under another name is what the deck includes and the harness
        # expects, so a generator with a path of its own would still find the
        # original, pass the stale check against it and write as before.
        moved = self.root / "moved-dut"
        mirror(moved)
        sim = moved / "sim"
        variant = sim / STUDY / "dut-gated.spice"
        reviewed = variant.read_text()
        # Both output directories sit directly under the sandbox's root, so a
        # body in either reaches the design one level up.
        before = moved / "out-before"
        run = run_output_generator(sim, SCRIPT, before)
        self.assertEqual(run.returncode, 0, run.stderr)

        # The deck alone: it no longer names the file the harness holds it to.
        _stage_moved_dut(self, moved)
        out = moved / "out"
        run = run_output_generator(sim, SCRIPT, out)
        self.assertEqual(run.returncode, 1)
        self.assertIn(f'one active .include "../../../{DUT.as_posix()}", found 0', run.stderr)
        self.assertFalse(out.exists())

        # Deck and harness: the reviewed variant is stale against the copy.
        _expect_moved_dut(self, moved)
        run = run_output_generator(sim, SCRIPT, out)
        self.assertEqual(run.returncode, 1)
        self.assertIn(f"does not match the variant rendered from {MOVED_DUT};", run.stderr)
        self.assertFalse(out.exists())
        self.assertEqual(variant.read_text(), reviewed, "a refusal must not rewrite the variant")

        run = run_output_generator(sim, SCRIPT, out, "--refresh-dut")
        self.assertEqual(run.returncode, 0, run.stderr)
        # The variant names the copy, carries its hash and renders its text.
        expected = reviewed.split("\n")
        self.assertTrue(expected[0].endswith(f" STUDY VARIANT of {DUT.as_posix()}"), expected[0])
        expected[0] = expected[0].replace(DUT.as_posix(), MOVED_DUT)
        self.assertTrue(expected[4].startswith("* sha256 is "), expected[4])
        copy = (moved / MOVED_DUT).read_bytes()
        expected[4] = f"* sha256 is {hashlib.sha256(copy).hexdigest()}."
        expected.insert(15, MOVED_DUT_MARKER.rstrip("\n"))
        self.assertEqual(variant.read_text().split("\n"), expected)

        # The committed arm's four bodies include the copy; the other 36
        # outputs -- the gated bodies, the bleed body and every request --
        # never included the design and keep their bytes.
        names = sorted(path.name for path in before.iterdir())
        self.assertEqual(sorted(path.name for path in out.iterdir()), names)
        include = f'.include "../{DUT.as_posix()}"'
        followed = []
        for name in names:
            text = (before / name).read_text()
            if include in text:
                self.assertEqual(text.count(include), 1, name)
                text = text.replace(include, f'.include "../{MOVED_DUT}"')
                followed.append(name)
            with self.subTest(output=name):
                self.assertEqual((out / name).read_text(), text)
        self.assertEqual(
            followed,
            [f"body-{kind}-committed.spice" for kind in ("drive", "hold", "ramp", "response")],
        )
        self.assert_bodies_include_their_sources(out, moved, MOVED_DUT)


if __name__ == "__main__":
    unittest.main()
