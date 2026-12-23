#!/usr/bin/env python3
"""Tests for the committed extracted DUTs and ``mk_extracted_dut.py``'s transforms.

Each committed DUT must match its extraction report, and the report must
name the committed GDS by hash. The transform tests use pinned reports and
synthetic extracts. Both run with the standard library on the PDK-free runner.

The merged-ground tests pin a transform whose *wrong* form still
produces a plausible-looking, simulatable netlist: since issue #132 the
extraction deck reports both drawn ground rails under one merged identity
(``GND_DRV|GND_LOGIC``, klayout-tools #1128), and that net's parasitic star
must be emitted with **each leg's hub rebound to that leg's own device's real
rail**. Two failure modes it guards against, both silent:

* **A shared hub** (any single node standing in for the merged identity) --
  known wrong per ``MERGED_GROUND_RAW``'s docstring: it puts the 6 V output
  stage's return current on the same node as the 3.3 V logic's, routing it
  through the testbench's inter-rail tie resistor instead of straight to the
  load's own return, and a full-PVT regression measured worse undershoot at
  nearly every corner as a result.
* **Skipping the star** (issue #184's original report) -- leaves both rails
  as ideal zero-ohm nodes, which is optimistic, not conservative, for the
  ground-bounce/undershoot checks the RC record exists to make.

Neither shows up as an error, a warning, or a convergence failure: both just
quietly change what the evidence means.
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import mk_extracted_dut as mk  # noqa: E402  (path set above)

REPORTS = Path(__file__).resolve().parent / "reports" / "gate_driver_core"

#: A pre-#166 (pre-XCCOMP) pair of committed reports, pinned independently
#: of the reports named by the current DUTs (issue #201). The counts pinned
#: below (297 legs, 2877 R / 17 C, the 294/3 domain split, 16 "other"
#: ground-referenced capacitors) describe the merged-ground star transform
#: on *MOS terminals* and are unaffected by #166's XCCOMP MiM
#: stack. Re-pointing these constants at a post-#166 report would also pull
#: in T7's four series MiM device cards, which the "capacitors" fixture below
#: cannot yet distinguish from T5's per-net ground-star cards (both emit `C*`
#: cards) without the several assertions below being taught that
#: distinction -- left as a real, separate refactor rather than folded into
#: #201's netlist-regeneration scope.
RC_REPORT = REPORTS / "20260817-232634-dc66e49.pex-extract.json"
FLAT_REPORT = REPORTS / "20260817-232502-dc66e49.extract.json"

MERGED_LEG_PREFIX = mk.MERGED_GROUND_NODE + "__"


def _cards(lines: list[str]) -> list[list[str]]:
    return [line.split() for line in lines if line and not line.startswith("*")]


class CommittedDutSyncTest(unittest.TestCase):
    def assert_dut_in_sync(self, dut: Path) -> Path:
        header = re.search(
            r"^\* regenerate +: .* --extract (\S+)( --combine)? -o \S+$",
            dut.read_text(),
            re.MULTILINE,
        )
        self.assertIsNotNone(header, f"{dut}: missing or malformed regenerate header")
        report, combine = header.groups()
        args = [sys.executable, mk.__file__, "--check", "--extract", report]
        if combine:
            args.append("--combine")
        result = subprocess.run(
            [*args, "-o", dut],
            cwd=mk.REPO_ROOT,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        self.assertEqual(result.returncode, 0, result.stdout)
        return mk.REPO_ROOT / report

    def test_committed_duts_match_their_reports(self) -> None:
        layout = mk.REPO_ROOT / "layout/gate_driver_core.gds"
        layout_hash = "sha256:" + hashlib.sha256(layout.read_bytes()).hexdigest()
        for name in ("gate_driver_core.extracted.spice", "gate_driver_core.extracted-rc.spice"):
            with self.subTest(dut=name):
                report = self.assert_dut_in_sync(Path(__file__).with_name(name).resolve())
                source = json.loads(report.read_text())["provenance"]["input"]
                self.assertEqual(source["content_hash"], layout_hash, str(report))

    def test_detects_device_and_header_edits(self) -> None:
        # The generator records its output path relative to the repository.
        with tempfile.TemporaryDirectory(dir=mk.REPO_ROOT) as tmp:
            dut = Path(tmp) / "fixture.spice"
            subprocess.run(
                [sys.executable, mk.__file__, "--extract", FLAT_REPORT, "-o", dut],
                check=True, stdout=subprocess.DEVNULL,
            )
            self.assert_dut_in_sync(dut)
            original = dut.read_text()
            header = next(line for line in original.splitlines() if line.startswith("* regenerate"))
            changed_report = header.replace(FLAT_REPORT.name, RC_REPORT.name)
            edited_device = re.sub(r"^X", "Xedited", original, count=1, flags=re.MULTILINE)
            for case, edited, error in (
                ("edited device", edited_device, "is stale"),
                ("changed report", original.replace(header, changed_report), "is stale"),
                ("deleted header", original.replace(header + "\n", ""), "regenerate header"),
            ):
                with self.subTest(case=case):
                    dut.write_text(edited)
                    with self.assertRaisesRegex(AssertionError, error):
                        self.assert_dut_in_sync(dut)


class MergedGroundParasiticsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.extract = json.loads(RC_REPORT.read_text())
        cls.lines, cls.info = mk.emit(cls.extract)
        cls.cards = _cards(cls.lines)
        cls.devices = [c for c in cls.cards if c[0].startswith("X")]
        cls.resistors = [c for c in cls.cards if c[0].startswith("R")]
        cls.capacitors = [c for c in cls.cards if c[0].startswith("C")]
        cls.merged_net = next(
            n for n in cls.extract["parasitics"]["nets"] if n["net"] == mk.MERGED_GROUND_RAW
        )
        #: leg node -> (model, body rail) as it appears on the device card
        cls.leg_device = {}
        for card in cls.devices:
            drain, gate, source, body, model = card[1:6]
            for node in (drain, gate, source):
                if node.startswith(MERGED_LEG_PREFIX):
                    cls.leg_device[node] = (model, body)
        #: leg node -> hub node as it appears on the R card
        cls.leg_hub = {c[1]: c[2] for c in cls.resistors if c[1].startswith(MERGED_LEG_PREFIX)}

    # -- the star exists at all (issue #184's original report) ---------------

    def test_merged_ground_star_is_emitted_for_every_non_body_terminal(self) -> None:
        """297 ground-rail R legs -- the same count as the pre-#132 RC DUT.

        The extractor reports 596 terminals on the merged net; 299 are body
        terminals, which T4 binds directly to a real rail with no series R on
        every net, merged or not. The remaining 297 (144 D + 153 S) are the
        ground-rail legs #184 reported as missing.
        """
        non_body = [t for t in self.merged_net["terminals"] if t["terminal"].upper() != "B"]
        self.assertEqual(len(non_body), 297)
        self.assertEqual(len(self.leg_hub), 297)
        self.assertEqual(set(self.leg_hub), set(self.leg_device))

    def test_body_terminals_get_no_leg_resistor(self) -> None:
        body = [t for t in self.merged_net["terminals"] if t["terminal"].upper() == "B"]
        self.assertEqual(len(body), 299)
        emitted = {c[1] for c in self.resistors}
        for terminal in body:
            leg = mk.MERGED_GROUND_NODE + terminal["leg_net"][len(mk.MERGED_GROUND_RAW) :]
            self.assertNotIn(leg, emitted)

    def test_totals_match_the_pre_132_rc_dut(self) -> None:
        """2877 R restores the pre-#132 total exactly; C is 17, not 18.

        Pre-#132 the two rails were two nets, so the star loop emitted a cap
        for each: one between GND_DRV and the ground reference, and one from
        GND_LOGIC to the ground reference -- which *is* GND_LOGIC (BA3), i.e.
        a degenerate cap-to-itself card. The merged net has one measured
        capacitance and one non-degenerate place to put it, hence 17.
        """
        self.assertEqual(self.info["parasitics"], {"r": 2877, "c": 17})

    # -- per-device rebind, never a shared hub -------------------------------

    def test_each_leg_hub_is_that_legs_own_device_rail(self) -> None:
        """The whole point: hub is per-device, keyed by the device's own flavor.

        A shared hub would show up here as a hub node that does not match the
        device's own (class, L)-derived rail -- including the "plausible"
        wrong answers (one of the two real rails for *every* leg, or a fresh
        synthesized node standing in for the merged identity).
        """
        self.assertTrue(self.leg_hub, "no merged-ground legs emitted at all")
        for leg, hub in self.leg_hub.items():
            model, body = self.leg_device[leg]
            self.assertEqual(
                hub,
                body,
                f"leg {leg} ({model}) hubs on {hub}, not its own device's rail {body}",
            )

    def test_both_ground_domains_are_represented(self) -> None:
        """294 legs on GND_DRV, 3 on GND_LOGIC -- the pre-#132 split, exactly.

        Pre-#132 the extractor reported the two rails separately: GND_DRV with
        294 non-body terminals (150 S + 144 D) and GND_LOGIC with 3 (3 S). A
        single-rail collapse in either direction (297/0 or 0/297) is the
        signature of a shared hub and fails here.
        """
        self.assertEqual(Counter(self.leg_hub.values()), {"GND_DRV": 294, "GND_LOGIC": 3})
        by_model = Counter((self.leg_device[leg][0], hub) for leg, hub in self.leg_hub.items())
        self.assertEqual(by_model, {("nfet_06v0", "GND_DRV"): 294, ("nfet_03v3", "GND_LOGIC"): 3})

    def test_no_node_carries_the_merged_identity_or_a_shared_hub(self) -> None:
        """No card ever names the merged identity as a node.

        Covers both the raw form (illegal as an ngspice node name -- `|` is
        not a legal node character) and the renamed hub form: the merged
        identity may appear as a *leg* (`GND_DRV_GND_LOGIC__t<n>`) and as a
        card *name*, never as a bare hub node.
        """
        for card in self.cards:
            nodes = card[1:5] if card[0].startswith("X") else card[1:3]
            for node in nodes:
                self.assertNotIn("|", node)
                self.assertNotEqual(node, mk.MERGED_GROUND_NODE)
                self.assertNotEqual(node, mk.MERGED_GROUND_RAW)

    def test_every_merged_leg_node_is_referenced_exactly_twice(self) -> None:
        """One device terminal + one leg resistor: no dangling, no sharing.

        The dangling-island risk is what motivated skipping the star in the
        first place, so pin that the per-device form does not reintroduce it,
        and that two device terminals never end up sharing one leg node.
        """
        refs: Counter[str] = Counter()
        for card in self.cards:
            nodes = card[1:5] if card[0].startswith("X") else card[1:3]
            for node in nodes:
                refs[node] += 1
        for leg in self.leg_hub:
            self.assertEqual(refs[leg], 2, f"leg {leg} referenced {refs[leg]}x, expected 2")

    def test_no_dangling_node_anywhere_in_the_dut(self) -> None:
        refs: Counter[str] = Counter()
        for card in self.cards:
            nodes = card[1:5] if card[0].startswith("X") else card[1:3]
            for node in nodes:
                refs[node] += 1
        self.assertEqual([node for node, count in refs.items() if count < 2], [])

    # -- the inter-rail capacitance ------------------------------------------

    def test_inter_rail_capacitor_spans_the_two_real_rails(self) -> None:
        inter_rail = [c for c in self.capacitors if set(c[1:3]) == {"GND_DRV", "GND_LOGIC"}]
        self.assertEqual(len(inter_rail), 1, "expected exactly one GND_DRV<->GND_LOGIC cap")
        card = inter_rail[0]
        self.assertEqual(
            float(card[3]),
            float(mk._fmt(self.merged_net["capacitance_ff"] * 1e-15)),
            "the merged net's measured capacitance must be carried whole",
        )

    def test_every_other_capacitor_still_references_the_ground_reference(self) -> None:
        others = [c for c in self.capacitors if set(c[1:3]) != {"GND_DRV", "GND_LOGIC"}]
        self.assertEqual(len(others), 16)
        for card in others:
            self.assertEqual(card[2], mk.GROUND_REF)

    # -- the non-parasitic DUT is unaffected ---------------------------------

    def test_without_parasitics_merged_terminals_bind_straight_to_their_rail(self) -> None:
        """The `--combine` DUT has no legs to route through, so nothing changes.

        Its extraction carries no `parasitics` block, so a merged-ground
        terminal has no measured leg; it must still bind directly to the
        device's own real rail (the behavior issue #132 established), never
        to a leg node that no resistor would then terminate.
        """
        extract = json.loads(FLAT_REPORT.read_text())
        self.assertIsNone(extract.get("parasitics"))
        lines, info = mk.emit(extract, combine=True)
        self.assertEqual(info["parasitics"], {"r": 0, "c": 0})
        for card in _cards(lines):
            for node in card[1:5]:
                self.assertNotIn("|", node)
                self.assertFalse(node.startswith(MERGED_LEG_PREFIX))
        grounds = Counter(
            node
            for card in _cards(lines)
            for node in card[1:5]
            if node in ("GND_DRV", "GND_LOGIC")
        )
        self.assertTrue(grounds["GND_DRV"] and grounds["GND_LOGIC"])

    # -- the guard on an unexpected device flavor ----------------------------

    def test_a_pmos_terminal_on_the_merged_identity_is_an_error(self) -> None:
        """Never silently rebind a PMOS terminal to a *supply* rail.

        `_model_and_body` returns VDD_LOGIC/VDD_DRV for PMOS, so a PMOS
        terminal landing on the merged ground identity would otherwise be
        rebound to a supply -- a short, emitted without complaint.
        """
        extract = copy.deepcopy(self.extract)
        pfet = next(d for d in extract["devices"] if d["class"] == "pfet")
        terminal = next(
            t
            for n in extract["parasitics"]["nets"]
            if n["net"] == mk.MERGED_GROUND_RAW
            for t in n["terminals"]
            if t["terminal"].upper() != "B"
        )
        terminal["device"] = pfet["name"]
        terminal["terminal"] = "S"
        pfet["nets"]["s"] = mk.MERGED_GROUND_RAW
        with self.assertRaises(SystemExit):
            mk.emit(extract)


class SpiceNameCollisionTest(unittest.TestCase):
    @staticmethod
    def rc_report(other_net: str, device: str = "$1") -> dict:
        # Each end of one physical resistor has a measured leg to its own hub.
        nets = {"a": "x1_na", "b": other_net}
        return {
            "devices": [{
                "class": "ppolyf_u", "name": device, "nets": nets, "params": {"r_ohm": 10},
            }],
            "nets": [{"name": net} for net in nets.values()],
            "parasitics": {"nets": [
                {
                    "net": net, "hub_net": net, "capacitance_ff": 1,
                    "terminals": [{
                        "device": device, "terminal": terminal,
                        "leg_net": f"{net}__t0", "resistance_ohm": 1,
                    }],
                }
                for terminal, net in nets.items()
            ]},
        }

    def test_physical_hub_cannot_share_a_spice_node_with_another_nets_leg(self) -> None:
        for hub in ("X1_NA__T0", "x1_na__t0"):
            with self.subTest(hub=hub):
                with self.assertRaisesRegex(SystemExit, "SPICE node") as error:
                    mk.emit(self.rc_report(hub))
                self.assertIn(hub, str(error.exception))
                self.assertIn("x1_na__t0", str(error.exception))

    def test_extracted_and_parasitic_resistors_cannot_share_an_element_name(self) -> None:
        # The node names are distinct. Only the two resistor card names collide.
        for device in ("X1_NA__T0", "x1_na__t0"):
            with self.subTest(device=device):
                with self.assertRaisesRegex(SystemExit, "SPICE element") as error:
                    mk.emit(self.rc_report("OUT", device=device))
                self.assertIn("R" + device, str(error.exception))
                self.assertIn("Rx1_na__t0", str(error.exception))

    def test_body_uses_the_layout_spelling_of_a_single_supply(self) -> None:
        for report, combine in ((RC_REPORT, False), (FLAT_REPORT, False), (FLAT_REPORT, True)):
            with self.subTest(report=report.name, combine=combine):
                extract = json.loads(report.read_text().replace("VDD_LOGIC", "vdd_logic"))
                lines, _ = mk.emit(extract, combine=combine)
                bodies = {
                    c[4] for c in _cards(lines) if c[0].startswith("X") and c[5] == "pfet_03v3"
                }
                self.assertEqual(bodies, {"vdd_logic"})

    def test_merged_ground_and_capacitor_references_use_the_physical_rail(self) -> None:
        for report in (FLAT_REPORT, RC_REPORT):
            with self.subTest(report=report.name):
                extract = json.loads(report.read_text())
                original, _ = mk.emit(extract)
                # These fixtures have a merged ground. Also expose a separate
                # physical rail for the schematic ground references to bind to.
                extract["nets"].append({"name": "gnd_logic"})
                lines, _ = mk.emit(extract)
                expected = [
                    ["gnd_logic" if token == "GND_LOGIC" else token for token in card]
                    for card in _cards(original)
                ]
                self.assertEqual(_cards(lines), expected)

    def test_two_physical_supply_nets_are_still_ambiguous(self) -> None:
        for second_label in ("VDD_LOGIC", "vdd_logic"):
            with self.subTest(second_label=second_label):
                report = self.rc_report("vdd_logic")
                report["nets"].append({"name": second_label})
                with self.assertRaisesRegex(SystemExit, "ambiguous SPICE node"):
                    mk.emit(report)

    def test_generated_ground_reference_cannot_alias_an_rc_leg(self) -> None:
        report = self.rc_report("OUT")
        report["parasitics"]["nets"][0]["terminals"][0]["leg_net"] = "gnd_logic"
        with self.assertRaisesRegex(SystemExit, "ambiguous SPICE node"):
            mk.emit(report)


class AnonymousNetNameTest(unittest.TestCase):
    """``klt extract`` names an internal net with no schematic label ``$N``
    (its own anonymous-net convention) -- this design's first real case is
    issue #166's XCCOMP series stack, whose three inter-cap nodes (schematic
    ``nccomp1..3``) carry no label anywhere in the layout. A bare SPICE
    token that *starts* with ``$`` is an inline-comment marker to ngspice, so
    emitting one of these nets directly as a node silently truncates the
    rest of that card -- no simulator error, just a per-card ``... is not a
    valid ... line, ignored!`` warning outside this script's or
    ``run_corners.py``'s own PASS/FAIL summary (confirmed against a real
    post-#166 extraction: all four XCCOMP capacitor cards, plus every R/C
    leg on their own inter-cap nets, were silently dropped, and the
    resulting DUT measured *zero* effect from XCCOMP on any PVT corner,
    bit-for-bit -- issue #201). Built from a synthetic extract dict (not the
    RC_REPORT/FLAT_REPORT fixtures above, which predate #166 and carry no
    anonymous net) so this pins the transform even if those fixtures are
    never refreshed.
    """

    def test_spice_node_rewrites_a_leading_dollar(self) -> None:
        self.assertEqual(mk._spice_node("$18"), "ANON18")
        self.assertEqual(mk._spice_node("GND_DRV"), "GND_DRV")
        self.assertEqual(mk._spice_node("x1_ncb"), "x1_ncb")
        # mid-token '$' (e.g. an already-safe leg/instance name) is untouched
        self.assertEqual(mk._spice_node("R$18__t0"), "R$18__t0")

    @staticmethod
    def _synthetic_extract(*, with_parasitics: bool) -> dict:
        devices = [
            {
                "class": "nfet",
                "name": "M1",
                "params": {
                    "l_um": 0.28, "w_um": 5.0,
                    "ad_um2": 1.0, "as_um2": 1.0, "pd_um": 1.0, "ps_um": 1.0,
                },
                "nets": {"d": "$5", "g": "IN", "s": "GND_LOGIC", "b": "GND_LOGIC"},
            },
            {
                "class": "cap_mim_2f0_m4m5_noshield",
                "name": "$6",
                "params": {"c_f": 1e-14},
                "nets": {"a": "$5", "b": "OUT"},
            },
        ]
        extract: dict = {"devices": devices, "parasitics": None}
        if with_parasitics:
            extract["parasitics"] = {
                "nets": [
                    {
                        "net": "$5",
                        "hub_net": "$5",
                        "capacitance_ff": 1.0,
                        "terminals": [
                            {
                                "device": "M1", "terminal": "D",
                                "leg_net": "$5__t0", "resistance_ohm": 1.0,
                            },
                            {
                                "device": "$6", "terminal": "a",
                                "leg_net": "$5__t1", "resistance_ohm": 1.0,
                            },
                        ],
                    },
                ],
            }
        return extract

    def _assert_no_bare_dollar_token(self, lines: list[str]) -> None:
        for line in lines:
            if not line or line.startswith("*"):
                continue
            for token in line.split():
                self.assertFalse(
                    token.startswith("$"),
                    f"bare node/instance token starts with '$' (an ngspice "
                    f"inline-comment marker -- silently truncates the rest "
                    f"of the card): {line!r}",
                )

    def test_no_bare_dollar_token_without_parasitics(self) -> None:
        lines, _ = mk.emit(self._synthetic_extract(with_parasitics=False))
        self.assertTrue(lines)
        self._assert_no_bare_dollar_token(lines)

    def test_no_bare_dollar_token_with_parasitics(self) -> None:
        lines, _ = mk.emit(self._synthetic_extract(with_parasitics=True))
        self.assertTrue(lines)
        self._assert_no_bare_dollar_token(lines)

    def test_spice_node_rewrites_the_backslash_escaped_form_too(self) -> None:
        """Issue #222: `klt` 0.3.0+g3f98b441bf2f escapes an anonymous net's
        `$N` as `\\$N` (a literal backslash) in every net-name JSON field --
        confirmed against a real re-extraction of the #221-extended GDS, and
        inconsistent with the *device*-name field for the same device, which
        stays unescaped `$N` (see `_spice_node`'s own docstring). Both
        spellings must resolve to the same `ANON<N>` node so this script
        works against either a fresh extraction or an older committed
        report/fixture.
        """
        self.assertEqual(mk._spice_node("\\$22"), "ANON22")
        self.assertEqual(mk._spice_node("$22"), "ANON22")
        # a bare backslash with no following '$' is not this convention and
        # must pass through unchanged (no false-positive rewrite)
        self.assertEqual(mk._spice_node("x1\\ncb"), "x1\\ncb")


class ResistorDeviceTest(unittest.TestCase):
    """Issue #221/#222: `uvlo`'s bias-resistor network (`Rref`/`R1`/`R2`/`Rfb`,
    drawn as a chain of `ppolyf_u` unit resistors via `klt gen res_array`)
    extracts as a new, three-terminal (`a`/`b`/`w`) device class with no
    `_model_and_body` entry -- ``RES_CLASSES`` pulls it out of the MOS loops
    the same way ``CAP_CLASSES`` already does for the XCCOMP MiM stack (T7),
    and emits it as a plain two-terminal ``R`` card (T9). Built from a
    synthetic extract dict, like ``AnonymousNetNameTest`` above, so this stays
    covered independent of whether a committed report happens to exercise it.
    """

    @staticmethod
    def _synthetic_extract(*, with_parasitics: bool) -> dict:
        devices = [
            {
                "class": "ppolyf_u",
                "name": "$100",
                "params": {
                    "r_ohm": 66666.666667, "l_um": 80.0, "w_um": 0.42,
                    "area_um2": 33.6, "perimeter_um": 160.84,
                },
                "nets": {"a": "VDD_DRV", "b": "\\$101", "w": "GND_LOGIC"},
            },
            {
                "class": "ppolyf_u",
                "name": "$102",
                "params": {
                    "r_ohm": 66666.666667, "l_um": 80.0, "w_um": 0.42,
                    "area_um2": 33.6, "perimeter_um": 160.84,
                },
                "nets": {"a": "\\$101", "b": "GND_DRV", "w": "GND_LOGIC"},
            },
        ]
        extract: dict = {"devices": devices, "parasitics": None}
        if with_parasitics:
            extract["parasitics"] = {
                "nets": [
                    {
                        "net": "\\$101",
                        "hub_net": "\\$101",
                        "capacitance_ff": 1.0,
                        "terminals": [
                            {
                                "device": "$100", "terminal": "b",
                                "leg_net": "\\$101__t0", "resistance_ohm": 1.0,
                            },
                            {
                                "device": "$102", "terminal": "a",
                                "leg_net": "\\$101__t1", "resistance_ohm": 1.0,
                            },
                        ],
                    },
                ],
            }
        return extract

    EXPECTED_R_CARDS = [
        ["R100", "VDD_DRV", "ANON101", "66666.7"],
        ["R102", "ANON101", "GND_DRV", "66666.7"],
    ]

    def test_series_resistor_cards_and_count_in_both_combine_modes(self) -> None:
        """One plain two-terminal `R` card per unit resistor, with or without --combine.

        Unlike MOS fingers (T6), --combine must not attempt to fold two
        electrically-distinct series unit resistors into one card -- there is
        no simulation-cost case for it (T9), and folding would silently
        change the circuit (two distinct series resistors are not the same
        as one resistor with `m=2`). The complete cards are compared, not
        just the count, so a combine-only wiring change that still emits two
        cards fails here as well.

        ``EXPECTED_R_CARDS`` is the full card: name, `a`, `b`, value. Each
        fixture resistor ties its `w` terminal (the device's own guard/tap
        net) to GND_LOGIC, which no `a`/`b` net in the fixture names, so the
        same equality also rejects a stray guard/tap token on the card or a
        guard/tap node standing in for an `a`/`b` endpoint (BA4: the `R` card
        has no node for `w`).
        """
        for combine in (False, True):
            with self.subTest(combine=combine):
                lines, info = mk.emit(
                    self._synthetic_extract(with_parasitics=False), combine=combine
                )
                r_cards = [c for c in _cards(lines) if c[0].startswith("R")]
                self.assertEqual(r_cards, self.EXPECTED_R_CARDS)
                self.assertEqual(info["devices"]["ppolyf_u"], 2)

    def test_resistor_terminals_route_through_t5_parasitic_legs(self) -> None:
        lines, info = mk.emit(self._synthetic_extract(with_parasitics=True))
        r_cards = [c for c in _cards(lines) if c[0].startswith("R")]
        # both unit resistors' shared internal node is now a parasitic leg,
        # not the bare net name -- confirms T9's terminals flow through the
        # same leg_of() lookup as any MOS/CAP_CLASSES terminal.
        self.assertTrue(any("ANON101__t0" in card for card in r_cards))
        self.assertTrue(any("ANON101__t1" in card for card in r_cards))
        self.assertEqual(info["parasitics"]["r"], 2)

    def test_unknown_passive_class_still_fails_loudly(self) -> None:
        """A genuinely new, un-modeled device class must raise through
        `_model_and_body`, not be silently mistaken for a resistor -- the
        same guarantee `CAP_CLASSES`/`RES_CLASSES` already give each other.
        """
        extract = self._synthetic_extract(with_parasitics=False)
        extract["devices"][0]["class"] = "some_future_passive"
        with self.assertRaises(SystemExit):
            mk.emit(extract)


class ReportFilePathRenderingTest(unittest.TestCase):
    """The `* layout gds` header must read the same across klt schema shapes.

    klt's extract-report ``file`` field moved from a bare string (report
    schema <= 2) to the committable ``{path, scope}`` envelope
    (schema_version 4, klayout-tools#2659), and the pinned fixtures carry
    both shapes live: the ``dc66e49`` pair is schema 2 with ``file`` a
    ``str``, the ``cbf0cd4`` pair is schema 4 with ``file`` a ``dict``
    (issue #510). The header is a provenance line in generated signoff
    evidence, so no Python ``dict``/``None`` repr may reach it under any
    shape -- including ``{"path": null, "scope": "external"}``, which no
    report in this tree exercises.
    """

    def test_legacy_string(self) -> None:
        self.assertEqual(mk._render_report_path("layout/g.gds"), "layout/g.gds")

    def test_repo_scoped_object(self) -> None:
        obj = {"path": "layout/g.gds", "scope": "repo"}
        self.assertEqual(mk._render_report_path(obj), "layout/g.gds")

    def test_external_object_has_no_none_repr(self) -> None:
        out = mk._render_report_path({"path": None, "scope": "external"})
        self.assertEqual(out, "<external>")
        self.assertNotIn("None", out)

    def test_unknown_shape_fails_loudly(self) -> None:
        with self.assertRaises(SystemExit):
            mk._render_report_path(["layout/g.gds"])

    def test_legacy_and_v4_reports_render_the_same_header_text(self) -> None:
        legacy = json.loads(FLAT_REPORT.read_text())["file"]
        v4 = json.loads(
            (REPORTS / "20261114-194101-cbf0cd4.extract.json").read_text()
        )["file"]
        self.assertIsInstance(legacy, str)
        self.assertIsInstance(v4, dict)
        self.assertEqual(mk._render_report_path(legacy), mk._render_report_path(v4))


if __name__ == "__main__":
    unittest.main()
