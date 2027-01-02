#!/usr/bin/env python3
"""Regression tests for the netlist-interpretation layer of the layout generator.

    python3 layout/test_gen_gate_driver_core.py     # or: python3 -m unittest ...

Standard-library ``unittest`` only, and deliberately **PDK-free and klt-free**:
everything under test here is pure arithmetic over a netlist or over an already
captured `klt` response, so this suite runs on a bare runner (the `test` job in
``.github/workflows/ci.yml``) with nothing but ``python3``.

Four things are pinned here, for four different reasons:

* the **netlist interpretation** in ``gen_gate_driver_core.py`` (issue #129) --
  see below;
* the **ground-rail isolation verdict** in ``check_gate_driver_core.py``
  (issue #132) -- ``ground_rail_isolation_verdict()`` is the only remaining
  automated signal that would catch a real short between ``GND_LOGIC`` and
  ``GND_DRV`` in the drawn interconnect, and its failing directions cannot be
  produced from the committed (correct) GDS, so they are exercised against
  synthetic ``klt components`` responses instead.  That function is pure by
  design precisely so this suite can reach it;
* the **MiM stack verdict** in ``check_gate_driver_core.py`` (issue #166) --
  ``mim_stack_verdict()`` is what states, mechanically, that the compensation
  stack's interior nodes are genuinely floating and that the four capacitors
  are in *series* rather than merely present.  Same argument as above: every
  one of its failing directions is unreachable from the committed GDS, so they
  are exercised from synthetic extraction facts, and the function is pure so
  they can be;
* the **extracted-netlist reader** in ``check_gate_driver_core.py`` (issue
  #600) -- ``parse_extraction()`` reads one `klt extract` netlist once and
  derives the device multiset and the MOS terminal set from the *same*
  recognized transistors, so the ``devices`` and ``mim_stack`` verdicts cannot
  disagree about which instances are transistors.  Only a real `klt` run can
  produce that netlist, so the properties the one reader has to preserve are
  pinned here against short synthetic extractions shaped like klt's output.

Why this file exists (issue #129)
---------------------------------

``check_gate_driver_core.py`` audits the committed GDS independently for
geometry, placement, connectivity and shorts -- but it imports
``parse_netlist_full`` and ``_spice_number`` from the generator, so it derives
its *expected* device list from the very interpretation the generator drew
from. A misreading of ``W``/``nf``/``m`` is therefore common-mode: expected
and extracted would agree and the ``devices`` check would pass on a wrong
layout.

This suite closes that blind spot by asserting the **hand-computed** result of
that interpretation. Every expected number below is written out literally; none
of them is produced by calling ``_spice_number`` or ``parse_netlist_full`` on
the same input, because those are the helpers under test.

The interpretation being pinned (both halves confirmed, not assumed):

* SPICE side -- ``W`` is a device's *total* width, split across ``nf`` fingers,
  and ``m`` replicates the whole device. gf180mcu's own model cards pass
  ``w=w nf=nf`` straight into the BSIM core and size their drift resistors on
  ``w/nf``; ``gate_driver_core.spice``'s own geometry expressions
  (``ad='int((nf+1)/2) * W/nf * 0.18u'``) use ``W/nf`` as the per-finger width.
* klt side -- ``klt gen mos_array``'s ``w_um`` is the *per-finger* width: with
  ``finger_topology: "parallel"`` the unit device is "one folded transistor of
  width ``fingers * w_um``" (klayout-tools ``docs/cli/gen.md``, and the same
  sentence in ``gen.py``'s ``_mos_unit_strapped_layout`` docstring). Confirmed
  empirically on klt 0.2.0: ``{"w_um": 1.0, "fingers": 2}`` extracts back as
  two parallel transistors of ``w_um: 1.0`` each.

So a netlist device must be drawn as ``nf*m`` fingers of width ``W/nf`` --
total drawn width ``W*m``, independent of ``nf``.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import check_gate_driver_core  # noqa: E402  (path set above)
import check_layout_provenance  # noqa: E402  (path set above)
from check_gate_driver_core import (  # noqa: E402  (path set above)
    check_dnwell_partition,
    check_voltage_domain,
    devices_verdict,
    expected_devices,
    ground_rail_isolation_verdict,
    mim_stack_verdict,
    parse_extraction,
    routed_nets,
)
from gen_gate_driver_core import (  # noqa: E402  (path set above)
    GUARD_RING_MARGIN_UM,
    GUARD_RING_STROKE_COUNT,
    GUARD_RING_WIDTH_UM,
    L_COMP,
    L_DNWELL,
    L_DUALGATE,
    L_METAL1,
    L_NPLUS,
    L_PPLUS,
    LANDING_UM,
    METAL1_SPACE_UM,
    NETLIST_PATH,
    TAP_COMP_UM,
    TAP_IMPLANT_ENCLOSURE_UM,
    Device,
    GenError,
    Interconnect,
    Passive,
    Resistor,
    RES_SHEET_RHO_OHM_SQ,
    RES_WIDTH_UM,
    _device_from_tokens,
    _generator_dep_modules,
    _resistor_from_tokens,
    native_tap_pads,
    parse_netlist_full,
    resistor_array_params,
    resistor_ohms,
)

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "lvs"))

from make_reference import mim_capacitance_f  # noqa: E402  (path set above)

# gf180mcu DRM thresholds the curated klt deck does not check, read from the
# PDK's own runset (dualgate.rb / comp.rb); MediumVoltageWellRuleTest pins
# the drawn markers against them (#1204).
DV1_DUALGATE_ENCLOSURE_UM = 0.5  # DRM 7.6: min. Dualgate enclose DNWELL
DV3_DUALGATE_TO_COMP_UM = 0.24  # DRM 7.6: min. Dualgate space to COMP outside Dualgate
DF18_DNWELL_TO_PCOMP_UM = 2.5  # DRM 7.5: min. DNWELL space to PCOMP outside Nwell and DNWELL
PRES1_MIN_WIDTH_UM = 0.8  # DRM 10.1: min. P+ poly resistor width (the PDK runset's PRES.1)


def _device_line(params: str) -> list[str]:
    """One ``X<name> d g s b model <params>`` device line, as split tokens."""
    return f"XMTEST d g s b nfet_06v0 {params}".split()


def _extracted(text: str):
    """``parse_extraction()`` over ``text``, standing in for a `klt extract` file."""
    handle = tempfile.NamedTemporaryFile(
        "w", suffix=".spice", delete=False, encoding="utf-8"
    )
    try:
        handle.write(text)
        handle.close()
        return parse_extraction(handle.name)
    finally:
        os.unlink(handle.name)


class MultiFingerInterpretationTest(unittest.TestCase):
    """``nf>1`` must split ``W`` across fingers, not repeat it ``nf`` times."""

    def test_nf2_m1_splits_width_across_two_fingers(self):
        # W=20u split across nf=2 fingers -> 2 fingers of 10.0 um each.
        device = _device_from_tokens(
            _device_line("L=0.7u W=20u nf=2 m=1"), {}, prefix="x1_"
        )
        self.assertEqual(device.fingers, 2)
        self.assertAlmostEqual(device.w_um, 10.0, places=9)

    def test_nf2_m1_total_drawn_width_equals_netlist_W(self):
        # The invariant that makes the layout match the schematic: the total
        # width klt draws (fingers * w_um) is W*m -- here 20.0 um, NOT 40.0.
        device = _device_from_tokens(
            _device_line("L=0.7u W=20u nf=2 m=1"), {}, prefix="x1_"
        )
        self.assertAlmostEqual(device.fingers * device.w_um, 20.0, places=9)

    def test_nf4_m3_folds_fingers_and_multiplicity(self):
        # W=12u / nf=4 -> 3.0 um per finger; nf*m = 4*3 = 12 fingers drawn;
        # total drawn width 36.0 um = W*m.
        device = _device_from_tokens(
            _device_line("L=0.7u W=12u nf=4 m=3"), {}, prefix="x1_"
        )
        self.assertEqual(device.fingers, 12)
        self.assertAlmostEqual(device.w_um, 3.0, places=9)
        self.assertAlmostEqual(device.fingers * device.w_um, 36.0, places=9)

    def test_nf_does_not_change_total_width(self):
        # Same device, three legal finger splits of the same 24 um total.
        for nf, expected_w_um in ((1, 24.0), (2, 12.0), (3, 8.0)):
            with self.subTest(nf=nf):
                device = _device_from_tokens(
                    _device_line(f"L=0.7u W=24u nf={nf} m=2"), {}, prefix="x1_"
                )
                self.assertEqual(device.fingers, nf * 2)
                self.assertAlmostEqual(device.w_um, expected_w_um, places=9)
                self.assertAlmostEqual(
                    device.fingers * device.w_um, 48.0, places=9
                )


class SingleFingerUnchangedTest(unittest.TestCase):
    """``nf=1`` (every device in the committed netlist) must not move at all."""

    def test_nf1_m1_is_one_finger_of_full_width(self):
        device = _device_from_tokens(
            _device_line("L=0.55u W=4.4u nf=1 m=1"), {}, prefix="x2_"
        )
        self.assertEqual(device.fingers, 1)
        self.assertAlmostEqual(device.w_um, 4.4, places=9)

    def test_nf1_m500_is_500_fingers_of_full_width(self):
        # x2_XMP6, the final output pfet: W=10u, nf=1, m=500.
        device = _device_from_tokens(
            _device_line("L=0.55u W=10.0u nf=1 m=500"), {}, prefix="x2_"
        )
        self.assertEqual(device.fingers, 500)
        self.assertAlmostEqual(device.w_um, 10.0, places=9)

    def test_missing_nf_and_m_default_to_one(self):
        device = _device_from_tokens(_device_line("L=0.28u W=5u"), {}, prefix="x1_")
        self.assertEqual(device.fingers, 1)
        self.assertAlmostEqual(device.w_um, 5.0, places=9)


class DegenerateParamsTest(unittest.TestCase):
    """``nf``/``m`` below 1 are netlist errors, not silently-clamped values."""

    def test_nf_zero_raises(self):
        with self.assertRaises(GenError):
            _device_from_tokens(
                _device_line("L=0.7u W=20u nf=0 m=1"), {}, prefix="x1_"
            )

    def test_m_zero_raises(self):
        with self.assertRaises(GenError):
            _device_from_tokens(
                _device_line("L=0.7u W=20u nf=1 m=0"), {}, prefix="x1_"
            )


class CommittedNetlistTest(unittest.TestCase):
    """The committed netlist is all ``nf=1``; this pins the netlist-side count.

    Both numbers also match ``layout/README.md`` and
    ``gate_driver_core.provenance.json`` (35 devices / 1769 transistors) --
    they are the same fact read two ways, so a netlist edit that changes the
    drawn transistor count fails this suite instead of silently invalidating
    the committed GDS's ``sha256``.
    """

    def test_every_committed_device_line_is_nf1(self):
        # Read as raw text rather than through parse_netlist_full -- this
        # assertion is what licenses the "no behavior change [to nf]" claim,
        # so it must not go through the parser under test.
        with open(NETLIST_PATH, encoding="utf-8") as handle:
            text = handle.read()
        nf_values = re.findall(r"\bnf=(\S+)", text)
        self.assertEqual(len(nf_values), 35)
        self.assertEqual(set(nf_values), {"1"})

    def test_committed_netlist_device_and_transistor_counts(self):
        _ports, devices, _passives, _resistors = parse_netlist_full(NETLIST_PATH)
        self.assertEqual(len(devices), 35)
        self.assertEqual(sum(d.fingers for d in devices), 1769)


class PassiveDeviceTest(unittest.TestCase):
    """Non-MOS device lines are classified, not misread as transistors.

    Issue #155 added ``XCCOMP``, a MIM feedforward compensation capacitor, to
    the netlist. It carries ``c_width``/``c_length`` and two terminals rather
    than a MOSFET's ``W``/``L`` and four, which the position-based parser read
    as "model = ``c_width=3.0u``" and then crashed on with ``KeyError: 'W'``.
    The parser now locates the model as the last token before the first
    parameter, so both device shapes parse, and a capacitor is returned as a
    :class:`Passive` -- a distinct type from :class:`Device`, so it can never
    reach ``klt gen mos_array`` as if it were a transistor.

    Issue #192 (spec/decision-records/0014) then replaced that single device
    with **four series** ``cap_mim_2f0_m4m5_noshield`` devices at the DRM
    minimum 5.0 um x 5.0 um: ``gf180mcuD`` fixes the MiM density at
    2 fF/um^2, so the ``cap_mim_1f0_*`` model has no fabricable or
    LVS-recognizable device here, and DRM rule MIMTM.8a's 25 um^2 minimum MIM
    area makes the smallest legal single device ~54.5 fF -- four times too
    large for this node. This suite therefore also pins that the passive
    *chain* is read end to end (``x1.ncb`` -> ``nccomp1..3`` -> ``IN_DRV``),
    since a parser that silently dropped one link would leave a plausible but
    wrong effective capacitance.

    Issue #166 then drew them: ``klt gen`` still has no capacitor generator,
    so ``Interconnect.mim_caps()`` draws the plate/marker/via geometry through
    ``klt draw`` instead.  What this suite pins is the *parsing* half of that
    handoff -- each capacitor appears in ``parse_netlist_full``'s third return
    value (a :class:`Passive`, never a :class:`Device`), which is what keeps
    it out of ``klt gen mos_array``'s hands and gives ``mim_caps()`` the chain
    it draws from.
    """

    CAP_LINE = "XCCOMP1 ncb nccomp1 cap_mim_2f0_m4m5_noshield c_width=5.0u c_length=5.0u m=1"

    def test_mim_cap_line_parses_as_a_passive(self):
        passive = _device_from_tokens(self.CAP_LINE.split(), {}, prefix="x1_")
        self.assertIsInstance(passive, Passive)
        self.assertNotIsInstance(passive, Device)
        self.assertEqual(passive.name, "x1_XCCOMP1")
        self.assertEqual(passive.model, "cap_mim_2f0_m4m5_noshield")
        self.assertAlmostEqual(passive.w_um, 5.0, places=9)
        self.assertAlmostEqual(passive.l_um, 5.0, places=9)
        self.assertEqual(passive.multiplicity, 1)

    def test_passive_terminals_resolve_through_the_instance_mapping(self):
        # `out` is a formal port of level_shifter, wired to IN_DRV at the top
        # level; `ncb` and the stack's internal `nccomp*` nodes are internal,
        # so they take the instance prefix.
        last_link = (
            "XCCOMP4 nccomp3 out cap_mim_2f0_m4m5_noshield "
            "c_width=5.0u c_length=5.0u m=1"
        )
        passive = _device_from_tokens(
            last_link.split(), {"out": "IN_DRV"}, prefix="x1_"
        )
        self.assertEqual(passive.plus, "x1_nccomp3")
        self.assertEqual(passive.minus, "IN_DRV")

    def test_committed_netlist_has_four_passives_in_series(self):
        _ports, devices, passives, _resistors = parse_netlist_full(NETLIST_PATH)
        self.assertEqual(len(devices), 35)
        self.assertEqual(
            [p.name for p in passives],
            ["x1_XCCOMP1", "x1_XCCOMP2", "x1_XCCOMP3", "x1_XCCOMP4"],
        )
        # Every device is the one MIM `gf180mcuD` can actually build, at the
        # DRM MIMTM.8a minimum area (25 um^2) -- decision record 0014.
        for p in passives:
            self.assertEqual(p.model, "cap_mim_2f0_m4m5_noshield")
            self.assertAlmostEqual(p.w_um, 5.0, places=9)
            self.assertAlmostEqual(p.l_um, 5.0, places=9)
            self.assertGreaterEqual(p.w_um * p.l_um, 25.0)
        # The chain must run end to end: x1.ncb -> nccomp1..3 -> IN_DRV. A
        # dropped or mis-ordered link would still simulate, just at the wrong
        # effective capacitance, so pin the topology and not only the count.
        self.assertEqual(
            [(p.plus, p.minus) for p in passives],
            [
                ("x1_ncb", "x1_nccomp1"),
                ("x1_nccomp1", "x1_nccomp2"),
                ("x1_nccomp2", "x1_nccomp3"),
                ("x1_nccomp3", "IN_DRV"),
            ],
        )
        # The MOS list the layout is generated from must contain no passive.
        self.assertTrue(all(isinstance(d, Device) for d in devices))
        self.assertNotIn("cap_mim_2f0_m4m5_noshield", {d.model for d in devices})
        # The non-fabricable 1 fF/um^2 model must not come back.
        self.assertNotIn(
            "cap_mim_1f0_m4m5_noshield",
            {d.model for d in devices} | {p.model for p in passives},
        )


class ResistorDeviceTest(unittest.TestCase):
    """``uvlo``'s bare-``R`` bias resistors parse and size correctly (issue #221).

    ``design/netlist/uvlo.spice``'s ``Rref``/``R1``/``R2``/``Rfb`` are ideal
    SPICE ``R`` elements (an ohms value, no drawn geometry) -- unlike
    :class:`Device`/:class:`Passive`, which both come from ``X`` lines naming
    a model.
    """

    def test_bare_resistor_line_parses(self):
        resistor = _resistor_from_tokens(
            "Rref VDD_DRV nref 800k m=1".split(), {}, prefix="x3_"
        )
        self.assertIsInstance(resistor, Resistor)
        self.assertEqual(resistor.name, "x3_Rref")
        self.assertAlmostEqual(resistor.value_ohm, 800000.0, places=3)
        self.assertEqual(resistor.plus, "x3_VDD_DRV")
        self.assertEqual(resistor.minus, "x3_nref")

    def test_resistor_terminals_resolve_through_the_instance_mapping(self):
        resistor = _resistor_from_tokens(
            "Rref VDD_DRV nref 800k m=1".split(), {"VDD_DRV": "VDD_DRV"}, prefix="x3_"
        )
        self.assertEqual(resistor.plus, "VDD_DRV")
        self.assertEqual(resistor.minus, "x3_nref")

    def test_m_other_than_one_raises(self):
        with self.assertRaises(GenError):
            _resistor_from_tokens("R1 a b 100k m=2".split(), {}, prefix="")

    def test_committed_netlist_has_four_resistors(self):
        _ports, devices, _passives, resistors = parse_netlist_full(NETLIST_PATH)
        self.assertEqual(len(devices), 35)
        self.assertEqual(
            [(r.name, r.value_ohm, r.plus, r.minus) for r in resistors],
            [
                ("x3_Rref", 800000.0, "VDD_DRV", "x3_nref"),
                ("x3_R1", 880000.0, "VDD_DRV", "x3_ndiv"),
                ("x3_R2", 200000.0, "x3_ndiv", "GND_DRV"),
                ("x3_Rfb", 16000000.0, "x3_uvlo_ok", "x3_ndiv"),
            ],
        )

    def test_resistor_array_params_reproduce_the_target_value_exactly(self):
        """``resistor_ohms`` inverts ``resistor_array_params`` bit-for-bit.

        This is what makes the LVS reference (``make_reference.py`` transform
        7) and the drawn geometry agree: both call these two functions on the
        same ``value_ohm``.
        """
        for value_ohm in (800000.0, 880000.0, 200000.0, 16000000.0, 1.0, 1e9):
            num, rows, length_um = resistor_array_params(value_ohm)
            self.assertGreaterEqual(num, 1)
            self.assertGreaterEqual(rows, 1)
            self.assertGreater(length_um, 0.0)
            self.assertAlmostEqual(resistor_ohms(num, length_um), value_ohm, delta=value_ohm * 1e-9)

    def test_resistor_array_params_folds_a_large_value_into_multiple_rows(self):
        # Rfb=16 Mohm would be a single ~38.4mm strip undrawn -- must fold.
        num, rows, length_um = resistor_array_params(16_000_000.0)
        self.assertGreater(num, 1)
        self.assertGreater(rows, 1)
        self.assertLessEqual(length_um, 80.0 + 1e-9)

    def test_unit_width_meets_pres1_and_keeps_every_unit_length_whole(self):
        """``RES_WIDTH_UM`` is this repository's own choice (#1205).

        PRES.1 (DRM 10.1) wants a P+ poly resistor at least 0.8 um wide, and
        ``R * W / 350`` has to be a whole number of um for every committed
        value so :func:`resistor_array_params` takes its integer-divisor path:
        that is what gives one chain the same, round-number unit length, and
        its comment records the real LVS mismatch the other path produced.
        """
        self.assertGreaterEqual(RES_WIDTH_UM, PRES1_MIN_WIDTH_UM)
        for value_ohm in (800000.0, 880000.0, 200000.0, 16000000.0):
            total_um = value_ohm * RES_WIDTH_UM / RES_SHEET_RHO_OHM_SQ
            self.assertAlmostEqual(total_um, round(total_um), delta=1e-6)
            _num, _rows, length_um = resistor_array_params(value_ohm)
            self.assertAlmostEqual(length_um, round(length_um), delta=1e-9)

    def test_zero_or_negative_value_raises(self):
        with self.assertRaises(GenError):
            resistor_array_params(0.0)
        with self.assertRaises(GenError):
            resistor_array_params(-100.0)


class MalformedDeviceLineTest(unittest.TestCase):
    """An unclassifiable device line raises ``GenError``, never a bare KeyError.

    Silently dropping a netlist device would produce a GDS that does not
    implement the schematic, so every rejection here is deliberate and loud.
    """

    def test_mos_line_without_W_raises_gen_error_not_keyerror(self):
        with self.assertRaises(GenError) as ctx:
            _device_from_tokens("XMTEST d g s b nfet_06v0 L=0.7u m=1".split(), {}, "x1_")
        self.assertIn("W", str(ctx.exception))

    def test_unknown_two_terminal_model_raises(self):
        with self.assertRaises(GenError):
            _device_from_tokens("XRTEST a b res_generic r=1k".split(), {}, "x1_")

    def test_passive_without_geometry_raises(self):
        with self.assertRaises(GenError):
            _device_from_tokens("XCTEST a b cap_mim_1f0_m4m5_noshield m=1".split(), {}, "x1_")

    def test_passive_with_wrong_terminal_count_raises(self):
        with self.assertRaises(GenError):
            _device_from_tokens(
                "XCTEST a b c cap_mim_1f0_m4m5_noshield c_width=3.0u c_length=3.0u".split(),
                {},
                "x1_",
            )


class DeviceKeyGroundDomainTest(unittest.TestCase):
    """The ``devices`` check tells ``GND_LOGIC`` from ``GND_DRV`` (issue #221).

    ``check_gate_driver_core.py`` used to run every net name in its device
    comparison key through a ``_canon_net`` helper that collapsed the two
    ground rails onto one token, because the `klt` build of the day merged
    them in the extracted netlist (klayout-tools #1128).  Issue #221 showed
    that merge no longer happens on any *ordinary* terminal (#1149), and the
    collapse was removed -- otherwise a device wired to the wrong domain's
    ground would produce a key identical to the correct one, and this
    independent audit would silently stop covering the cross-domain property
    CLAUDE.md calls this design's central problem.

    That regression cannot be demonstrated from the committed GDS (the layout
    is correct), so it is pinned here against synthetic input, on the
    schematic/extraction shape several real devices in this netlist have: an
    NMOS whose *source* sits directly on one of the two ground rails.  Both
    halves of the ``devices`` verdict are exercised as they run in the real
    check -- ``expected_devices`` over the schematic side, ``parse_extraction``
    over a one-line extracted netlist.
    """

    @staticmethod
    def _device(ground: str) -> Device:
        return Device(
            name="MTEST",
            model="nfet_03v3",
            w_um=10.0,
            l_um=0.6,
            fingers=1,
            d="x1_inb",
            g="IN",
            s=ground,
            b=ground,
        )

    @staticmethod
    def _extracted_line(ground: str, bulk: str = "GND_LOGIC") -> str:
        """One device as klt writes it: ``X<id> <t1> <gate> <t3> <bulk> <model>``.

        ``bulk`` defaults to ``GND_LOGIC`` for *either* rail on purpose: the
        key compares gate and source/drain only, so the bulk written here
        decides nothing.  The body terminal is `klt lvs`'s to compare
        (``lvs/make_reference.py``'s transform 3).
        """
        return f"XMTEST x1_inb IN {ground} {bulk} nfet_03v3 W=10u L=0.6u\n"

    def _found(self, text: str):
        return _extracted(text).devices

    def test_correctly_wired_device_matches_on_either_rail(self):
        """The check still passes a correct device on either ground domain."""
        for ground in ("GND_LOGIC", "GND_DRV"):
            with self.subTest(ground=ground):
                self.assertEqual(
                    expected_devices([self._device(ground)]),
                    self._found(self._extracted_line(ground)),
                )

    def test_cross_wired_ground_domain_is_flagged(self):
        """Logic ground where the schematic says driver ground must not match."""
        expected = expected_devices([self._device("GND_LOGIC")])
        found = self._found(self._extracted_line("GND_DRV"))
        self.assertNotEqual(expected, found)
        # Reads out of the check exactly as a real miswire would: one device
        # missing from the layout, one unexpected device found in it.
        self.assertEqual(sum((expected - found).values()), 1)
        self.assertEqual(sum((found - expected).values()), 1)

    def test_devices_verdict_reports_the_miswire_as_missing_and_unexpected(self):
        """The record the checker commits, read off the same two halves."""
        extraction = _extracted(self._extracted_line("GND_DRV"))
        verdict = devices_verdict([self._device("GND_LOGIC")], extraction, {})
        self.assertFalse(verdict["passed"])
        self.assertEqual(
            verdict["missing"],
            [{"device": "nfet_03v3 W=10.0u L=0.6u g=IN d/s={GND_LOGIC, x1_inb}", "count": 1}],
        )
        self.assertEqual(
            verdict["unexpected"],
            [{"device": "nfet_03v3 W=10.0u L=0.6u g=IN d/s={GND_DRV, x1_inb}", "count": 1}],
        )
        self.assertEqual(verdict["netlist_devices"], 1)
        self.assertEqual(verdict["expected_transistors"], 1)
        self.assertEqual(verdict["extracted_transistors"], 1)
        self.assertEqual(verdict["extracted_netlist"], extraction.path)
        for ground in ("GND_LOGIC", "GND_DRV"):
            with self.subTest(ground=ground):
                correct = devices_verdict(
                    [self._device(ground)], _extracted(self._extracted_line(ground)), {}
                )
                self.assertTrue(correct["passed"])
                self.assertEqual((correct["missing"], correct["unexpected"]), ([], []))


class DeviceKeyModelTest(unittest.TestCase):
    """The ``devices`` check tells a 6 V transistor from a 3.3 V one (issue #2469).

    `klt extract --pdk` names a transistor's model by where it is drawn:
    ``nfet_06v0``/``pfet_06v0`` inside ``Dualgate``, ``nfet_03v3``/``pfet_03v3``
    outside it.  The device key used to shorten every model to ``nfet`` or
    ``pfet``, from when klt extracted every device as a 3.3 V model.  A 6 V
    device drawn without its thick-oxide marker then had the same key as a
    correct one, and `klt lvs` compares generic ``nfet``/``pfet`` classes, so
    neither check failed on it.

    The committed GDS is correct, so both wrong directions are pinned here on
    synthetic input, through ``devices_verdict`` as the real check runs it.
    The extracted line is a 6 V NMOS of the committed GDS's own extraction
    (klt 0.10.19.dev244), with the model swapped in.
    """

    GEOMETRY = "W=20.0u L=0.7u g=VDD_LOGIC d/s={x1_na, x1_nca}"

    @staticmethod
    def _device(model: str, fingers: int = 1) -> Device:
        return Device(
            name="MTEST",
            model=model,
            w_um=20.0,
            l_um=0.7,
            fingers=fingers,
            d="x1_nca",
            g="VDD_LOGIC",
            s="x1_na",
            b="GND_DRV",
        )

    @staticmethod
    def _extracted_as(*models: str):
        """One finger per model, as klt writes each."""
        return _extracted(
            "".join(
                f"X${index} x1_nca VDD_LOGIC x1_na GND_DRV {model} "
                "L=0.7U W=20U AS=10P AD=10P PS=41U\n"
                for index, model in enumerate(models, start=5)
            )
        )

    def test_a_device_extracted_as_its_own_model_passes(self):
        for model in ("nfet_03v3", "nfet_06v0", "pfet_03v3", "pfet_06v0"):
            with self.subTest(model=model):
                verdict = devices_verdict(
                    [self._device(model)], self._extracted_as(model), {}
                )
                self.assertTrue(verdict["passed"])
                self.assertEqual((verdict["missing"], verdict["unexpected"]), ([], []))

    def test_a_6v_device_extracted_as_a_3v3_model_fails(self):
        """What a 6 V device drawn without ``Dualgate`` over it extracts as."""
        for polarity in ("nfet", "pfet"):
            with self.subTest(polarity=polarity):
                verdict = devices_verdict(
                    [self._device(f"{polarity}_06v0")],
                    self._extracted_as(f"{polarity}_03v3"),
                    {},
                )
                self.assertFalse(verdict["passed"])
                self.assertEqual(
                    verdict["missing"],
                    [{"device": f"{polarity}_06v0 {self.GEOMETRY}", "count": 1}],
                )
                self.assertEqual(
                    verdict["unexpected"],
                    [{"device": f"{polarity}_03v3 {self.GEOMETRY}", "count": 1}],
                )

    def test_a_3v3_device_extracted_as_a_6v_model_fails(self):
        """The reverse fault: ``Dualgate`` drawn over a thin-oxide device."""
        for polarity in ("nfet", "pfet"):
            with self.subTest(polarity=polarity):
                verdict = devices_verdict(
                    [self._device(f"{polarity}_03v3")],
                    self._extracted_as(f"{polarity}_06v0"),
                    {},
                )
                self.assertFalse(verdict["passed"])
                self.assertEqual(
                    verdict["missing"],
                    [{"device": f"{polarity}_03v3 {self.GEOMETRY}", "count": 1}],
                )
                self.assertEqual(
                    verdict["unexpected"],
                    [{"device": f"{polarity}_06v0 {self.GEOMETRY}", "count": 1}],
                )

    def test_one_wrong_finger_of_a_folded_device_fails_with_its_count(self):
        """The marker missing from one finger of three is one device, not three."""
        verdict = devices_verdict(
            [self._device("nfet_06v0", fingers=3)],
            self._extracted_as("nfet_06v0", "nfet_03v3", "nfet_06v0"),
            {},
        )
        self.assertFalse(verdict["passed"])
        self.assertEqual(
            (verdict["expected_transistors"], verdict["extracted_transistors"]), (3, 3)
        )
        self.assertEqual(
            verdict["missing"], [{"device": f"nfet_06v0 {self.GEOMETRY}", "count": 1}]
        )
        self.assertEqual(
            verdict["unexpected"], [{"device": f"nfet_03v3 {self.GEOMETRY}", "count": 1}]
        )


class ParseExtractionTest(unittest.TestCase):
    """``check_gate_driver_core.parse_extraction`` reads one extraction (issue #600).

    The ``devices`` and ``mim_stack`` checks used to open the same extracted
    netlist four times, and each decided for itself which ``X`` instances are
    transistors -- two copies of the MOS predicate, which a change to klt's
    syntax had to reach together for the two verdicts to agree about which
    transistors touch a net.  Both now read the facts ``parse_extraction()``
    derives in a single pass.  This pins what that consolidation had to carry
    over unchanged; like the verdicts next door, it needs neither `klt` nor
    the PDK.

    Lines naming an ``X$…`` instance are copied verbatim from the committed
    GDS's real extraction (klt 0.9.3.dev5358); the rest are shaped like them.
    """

    #: A MOS whose parameters wrap onto a ``+`` line; a MiM capacitor, whose
    #: model sits one token earlier than a MOS's; and a poly resistor, seven
    #: tokens with ``r_length=80U`` where a MOS has its model.
    MOS = (
        "X$1 x1_inb IN GND_LOGIC GND_LOGIC nfet_03v3 "
        "L=0.28U W=5U AS=2.5P AD=2.5P PS=11U\n"
        "+ PD=11U\n"
    )
    CAP = "X$1770 x1_ncb \\$293 cap_mim_2f0_m4m5_noshield c_length=5U c_width=5U\n"
    RES = "X$1774 VDD_DRV \\$21 GND_LOGIC ppolyf_u r_length=80U r_width=0.42U\n"

    def test_source_and_drain_order_does_not_change_the_device_key(self):
        """A folded device alternates drain and source finger to finger."""
        a = _extracted("XM x1_inb IN GND_LOGIC GND_LOGIC nfet_03v3 W=10u L=0.6u")
        b = _extracted("XM GND_LOGIC IN x1_inb GND_LOGIC nfet_03v3 W=10u L=0.6u")
        self.assertEqual(a.devices, b.devices)
        self.assertEqual(sum(a.devices.values()), 1)
        self.assertEqual(a.mos_nets, b.mos_nets)

    def test_every_terminal_lands_in_the_mos_net_set_bulk_included(self):
        """The bulk terminal is how ``mim_stack`` sees a body tie on a node."""
        extraction = _extracted("XM x1_inb IN GND_LOGIC VSS nfet_03v3 W=10u L=0.6u")
        self.assertEqual(extraction.mos_nets, {"x1_inb", "IN", "GND_LOGIC", "VSS"})
        # The key keeps only the gate and the source/drain pair: a body on the
        # deck's substrate global is not a wiring difference (issue #221).
        self.assertEqual(
            extraction.devices,
            _extracted("XM x1_inb IN GND_LOGIC GND_LOGIC nfet_03v3 W=10u L=0.6u").devices,
        )

    def test_escaped_generated_net_names_are_unescaped_in_every_fact(self):
        """klt escapes an unlabeled net's generated name: ``\\$18`` is ``$18``."""
        extraction = _extracted(
            "X$1 \\$18 IN GND_LOGIC GND_LOGIC nfet_03v3 W=10u L=0.6u\n"
            "X$2 \\$18 \\$19 cap_mim_2f0_m4m5_noshield c_length=5U c_width=5U\n"
            ".SUBCKT gate_driver_core IN \\$19\n"
        )
        self.assertEqual(extraction.mos_nets, {"IN", "$18", "GND_LOGIC"})
        gate, ds = next(iter(extraction.devices))[3:]
        self.assertEqual((gate, ds), ("IN", frozenset({"$18", "GND_LOGIC"})))
        capacitor = extraction.capacitors[0]
        self.assertEqual((capacitor["a"], capacitor["b"]), ("$18", "$19"))
        self.assertEqual(extraction.pins, ["IN", "$19"])

    def test_the_netlist_is_read_once_however_many_facts_are_derived(self):
        text = self.MOS + self.CAP + self.RES + ".SUBCKT gate_driver_core x1_ncb\n"
        with mock.patch.object(
            check_gate_driver_core,
            "_extracted_lines",
            wraps=check_gate_driver_core._extracted_lines,
        ) as reader:
            _extracted(text)
        self.assertEqual(reader.call_count, 1)

    def test_only_transistors_feed_the_device_multiset_and_mos_net_set(self):
        """Capacitors and resistors are ``X`` instances too, and are not MOS."""
        extraction = _extracted(self.MOS + self.CAP + self.RES)
        self.assertEqual(
            dict(extraction.devices),
            {("nfet_03v3", 5.0, 0.28, "IN", frozenset({"x1_inb", "GND_LOGIC"})): 1},
        )
        self.assertEqual(extraction.mos_nets, {"x1_inb", "IN", "GND_LOGIC"})
        capacitor = extraction.capacitors[0]
        self.assertEqual(
            (capacitor["name"], capacitor["a"], capacitor["b"], capacitor["params"]),
            ("X$1770", "x1_ncb", "$293", {"c_length": "5U", "c_width": "5U"}),
        )
        self.assertEqual(extraction.pins, [])

    def test_first_subcircuit_pins_keep_the_file_order(self):
        extraction = _extracted(
            "* extracted by klt extract --deck gf180mcu\n"
            ".SUBCKT gate_driver_core VDD_LOGIC x3_uvlo_ok\n"
            "+ x1_inb IN\n"
            ".SUBCKT nested B A\n"
            "XM A G B VSS nfet_03v3 W=1u L=0.28u\n"
            ".ENDS nested\n"
            ".ENDS gate_driver_core\n"
        )
        self.assertEqual(extraction.pins, ["VDD_LOGIC", "x3_uvlo_ok", "x1_inb", "IN"])

    def test_a_transistor_on_an_interior_node_fails_the_stack_from_the_same_read(self):
        """The transistor ``devices`` counts is the one ``mim_stack`` sees."""
        nodes = [("x1_ncb", "$293"), ("$293", "IN_DRV")]
        passives = [
            Passive(
                name=f"x1_XCCOMP{index + 1}",
                model="cap_mim_2f0_m4m5_noshield",
                w_um=5.0,
                l_um=5.0,
                multiplicity=1,
                plus=nodes[index][0],
                minus=nodes[index][1],
            )
            for index in range(2)
        ]
        stack = self.CAP + "X$1771 \\$293 IN_DRV cap_mim_2f0_m4m5_noshield c_length=5U c_width=5U\n"
        clean = _extracted(stack)
        verdict = mim_stack_verdict(clean.capacitors, clean.mos_nets, clean.pins, passives)
        self.assertTrue(verdict["passed"], verdict["failures"])

        strapped = _extracted(stack + "X$9 \\$293 IN VSS VSS nfet_06v0 L=0.5U W=2U\n")
        self.assertIn("$293", strapped.mos_nets)
        self.assertNotIn("$293", clean.mos_nets)
        verdict = mim_stack_verdict(
            strapped.capacitors, strapped.mos_nets, strapped.pins, passives
        )
        self.assertFalse(verdict["passed"])
        self.assertIn(
            "interior series node $293 also lands on a transistor terminal",
            " ".join(verdict["failures"]),
        )


class GroundRailIsolationVerdictTest(unittest.TestCase):
    """``check_gate_driver_core.ground_rail_isolation_verdict`` rules correctly.

    This check rules on the *drawn* Metal1/Via1/Metal2 interconnect alone --
    no deck, no device recognition, no substrate global -- which is what
    makes it independent of whatever the extraction deck merges in any given
    `klt` build (klayout-tools #1128, and the #1149 drift issue #221 found:
    the two rails extract separately again on ordinary terminals, so `klt
    lvs` and the ``devices`` check can see a cross-domain short too).  DRC
    never could: two overlapping same-layer shapes on different nets merge
    into one polygon with no spacing violation to raise.  Its *failing*
    directions have to be pinned, not just its passing one.

    The failing cases cannot be produced from the committed stream by
    construction (the layout is correct), so they are exercised here against
    synthetic ``klt components`` responses.  The verdict function is pure --
    response dict in, check record out -- so this stays PDK-free and klt-free
    like the rest of this suite, and runs on the bare CI runner.
    """

    NETS = ["GND_DRV", "GND_LOGIC", "OUT", "VDD_DRV"]

    @staticmethod
    def _component(cid, nets):
        return {
            "id": cid,
            "labels": list(nets),
            "conductors": [
                {"name": "m1", "layer": [34, 0], "shape_count": 7},
                {"name": "m2", "layer": [36, 0], "shape_count": 2},
            ],
            "vias": [{"name": "via1", "layer": [35, 0], "shape_count": 4}],
        }

    def _response(self, grouping):
        return {
            "components": [
                self._component(f"gate_driver_core:{index}", nets)
                for index, nets in enumerate(grouping)
            ]
        }

    def test_one_component_per_net_passes(self):
        """The shape the committed GDS actually has: 4 nets, 4 components."""
        verdict = ground_rail_isolation_verdict(
            self._response([[net] for net in self.NETS]), self.NETS
        )
        self.assertTrue(verdict["passed"], verdict["failures"])
        self.assertEqual(verdict["failures"], [])
        self.assertEqual(verdict["component_count"], 4)
        self.assertNotEqual(
            verdict["ground_components"]["GND_DRV"],
            verdict["ground_components"]["GND_LOGIC"],
        )

    def test_shorted_grounds_fail(self):
        """The exact failure this check exists for, ruled on the drawn metal."""
        verdict = ground_rail_isolation_verdict(
            self._response([["GND_DRV", "GND_LOGIC"], ["OUT"], ["VDD_DRV"]]), self.NETS
        )
        self.assertFalse(verdict["passed"])
        joined = " ".join(verdict["failures"])
        self.assertIn("GND_DRV", joined)
        self.assertIn("GND_LOGIC", joined)
        self.assertIn("shorted", joined)

    def test_shorted_signal_pair_also_fails(self):
        """The ruling is over all nets, not special-cased to the two grounds."""
        verdict = ground_rail_isolation_verdict(
            self._response([["GND_DRV"], ["GND_LOGIC"], ["OUT", "VDD_DRV"]]), self.NETS
        )
        self.assertFalse(verdict["passed"])
        self.assertIn("OUT, VDD_DRV", " ".join(verdict["failures"]))

    def test_missing_net_fails_instead_of_passing_vacuously(self):
        """A dropped rail/label must fail, not make "no two names" trivially true."""
        verdict = ground_rail_isolation_verdict(
            self._response([["GND_DRV"], ["OUT"], ["VDD_DRV"]]), self.NETS
        )
        self.assertFalse(verdict["passed"])
        self.assertIn("GND_LOGIC", " ".join(verdict["failures"]))

    def test_split_net_fails(self):
        """One net across two unconnected components is a drawn open."""
        verdict = ground_rail_isolation_verdict(
            self._response([["GND_DRV"], ["GND_LOGIC"], ["OUT"], ["VDD_DRV"], ["OUT"]]),
            self.NETS,
        )
        self.assertFalse(verdict["passed"])
        self.assertIn("split across 2", " ".join(verdict["failures"]))

    def test_unnamed_metal_is_counted_but_gets_no_row(self):
        """Metal with no net label adds to the count, not to the table.

        The committed stream has hundreds of such pieces (pads inside device
        cells, links between resistor units).  One has no labels at all, the
        other only a blank one, which the verdict drops the same way.
        """
        verdict = ground_rail_isolation_verdict(
            self._response([[net] for net in self.NETS] + [[], [""]]), self.NETS
        )
        self.assertTrue(verdict["passed"], verdict["failures"])
        self.assertEqual(verdict["component_count"], 6)
        self.assertEqual(
            [row["nets"] for row in verdict["components"]],
            [[net] for net in self.NETS],
        )

    def test_unnamed_metal_does_not_hide_a_short(self):
        """A shorted component always has names, so its row stays."""
        verdict = ground_rail_isolation_verdict(
            self._response([[], ["GND_DRV", "GND_LOGIC"], ["OUT"], [], ["VDD_DRV"]]),
            self.NETS,
        )
        self.assertFalse(verdict["passed"])
        self.assertIn("shorted", " ".join(verdict["failures"]))
        self.assertEqual(verdict["component_count"], 5)
        self.assertEqual(
            [row["nets"] for row in verdict["components"]],
            [["GND_DRV", "GND_LOGIC"], ["OUT"], ["VDD_DRV"]],
        )

    def test_routed_nets_matches_the_generators_own_rail_set(self):
        """The expected-net list is the same {d, g, s} set the generator rails."""
        _ports, devices, _passives, _resistors = parse_netlist_full(NETLIST_PATH)
        nets = routed_nets(devices)
        self.assertEqual(nets, sorted(set(nets)))
        for ground in ("GND_LOGIC", "GND_DRV"):
            self.assertIn(ground, nets)


class CommittedChecksReportTest(unittest.TestCase):
    def test_report_keeps_named_rails_and_marker_counts(self):
        """Catch a stale report from before either #2477 or #2469."""
        path = os.path.join(os.path.dirname(__file__), "gate_driver_core.checks.json")
        with open(path, encoding="utf-8") as handle:
            checks = {check["name"]: check for check in json.load(handle)["checks"]}

        _, devices, _, _ = parse_netlist_full(NETLIST_PATH)
        rows = checks["ground_rail_isolation"]["components"]
        self.assertCountEqual(
            [row["nets"] for row in rows], [[net] for net in routed_nets(devices)]
        )

        domain = checks["voltage_domain"]
        self.assertNotIn("klt_voltage_domain_warnings", domain)
        for marker in ("DNWELL", "LVPWELL", "Dualgate"):
            self.assertGreater(domain["marker_shape_counts"][marker], 0)


class VoltageDomainVerdictTest(unittest.TestCase):
    @mock.patch.object(check_gate_driver_core.klt_report, "run_klt_json")
    def test_missing_dualgate(self, run_klt_json):
        """Use literal gf180mcu layer pairs so the fixture is independent of the generator."""
        wells = [
            {"layer": 12, "datatype": 0, "shapes": 1},
            {"layer": 204, "datatype": 0, "shapes": 2, "flattened_shapes": 17},
        ]
        dualgate = {"layer": 55, "datatype": 0, "flattened_shapes": 3}
        run_klt_json.return_value = {"layers": wells + [dualgate]}
        verdict = check_voltage_domain("unused.gds")
        self.assertTrue(verdict["passed"], verdict["failures"])
        self.assertEqual(
            verdict["marker_shape_counts"], {"DNWELL": 1, "LVPWELL": 17, "Dualgate": 3}
        )

        run_klt_json.return_value = {"layers": wells}
        verdict = check_voltage_domain("unused.gds")
        self.assertFalse(verdict["passed"])
        self.assertEqual(
            verdict["failures"], ["voltage-domain marker layer Dualgate carries no geometry"]
        )


class DnwellPartitionVerdictTest(unittest.TestCase):
    """``check_dnwell_partition`` rules on a stubbed ``klt components`` response."""

    DEVICES = [
        SimpleNamespace(model="nfet_06v0", fingers=3),
        SimpleNamespace(model="nfet_03v3", fingers=2),
    ]

    @staticmethod
    def _component(bbox, **counts):
        return {
            "bbox_um": bbox,
            "conductors": [
                {"name": name, "shape_count": count} for name, count in counts.items()
            ],
        }

    def _verdict(self, *components):
        with mock.patch.object(
            check_gate_driver_core.klt_report,
            "run_klt_json",
            return_value={"components": list(components)},
        ):
            return check_dnwell_partition("unused.gds", self.DEVICES)

    def _summary(self, verdict):
        return (
            verdict["dnwell_regions"],
            verdict["gate_regions_in_dnwell"],
            verdict["gate_regions_outside_dnwell"],
            verdict["dnwell_bbox_um"],
        )

    def test_one_well_passes(self):
        verdict = self._verdict(
            self._component([0, 0, 1, 1], active=2),  # no dnwell entry
            self._component([2, 2, 3, 3], dnwell=1, active=3),
        )
        self.assertTrue(verdict["passed"], verdict["failures"])
        self.assertEqual(self._summary(verdict), (1, 3, 2, [2, 2, 3, 3]))

    def test_no_well_fails(self):
        verdict = self._verdict(self._component([0, 0, 1, 1], dnwell=0, active=2))
        self.assertEqual(self._summary(verdict), (0, 0, 2, None))
        self.assertEqual(
            verdict["failures"],
            [
                "expected exactly one DNWELL region, found 0",
                "0 gate region(s) inside DNWELL, expected 3 "
                "(the fingers of 1 5V/6V device(s))",
            ],
        )

    def test_multiple_wells_report_the_first_box(self):
        verdict = self._verdict(
            self._component([0, 0, 1, 1], active=2),
            self._component([4, 4, 5, 5], dnwell=1, active=1),
            self._component([2, 2, 3, 3], dnwell=1, active=2),
        )
        self.assertEqual(self._summary(verdict), (2, 3, 2, [4, 4, 5, 5]))
        self.assertEqual(
            verdict["failures"], ["expected exactly one DNWELL region, found 2"]
        )


class MimStackVerdictTest(unittest.TestCase):
    """``check_gate_driver_core.mim_stack_verdict`` rules correctly (issue #166).

    The compensation stack's three interior nodes (``nccomp1``..``3``) are
    floating plate-to-plate nets with no DC path.  A stray strap, tie or
    shield on one of them changes the effective series capacitance without
    necessarily failing anything else: DRC rules on geometry, and LVS compares
    against a reference built from the same netlist.  ``mim_stack_verdict()``
    is what states the property mechanically -- so, exactly like the
    ground-rail verdict above, its *failing* directions have to be pinned even
    though the committed GDS cannot produce them.

    The function is pure (extraction facts in, check record out), so this
    stays PDK-free and klt-free.
    """

    CHAIN = ["x1_ncb", "x1_nccomp1", "x1_nccomp2", "x1_nccomp3", "IN_DRV"]
    #: The three interior nodes as `klt extract` actually reports them: the
    #: layout labels none of them, so they come back as generated names.
    ANON = ["$18", "$19", "$20"]

    def _passives(self):
        return [
            Passive(
                name=f"x1_XCCOMP{index + 1}",
                model="cap_mim_2f0_m4m5_noshield",
                w_um=5.0,
                l_um=5.0,
                multiplicity=1,
                plus=self.CHAIN[index],
                minus=self.CHAIN[index + 1],
            )
            for index in range(4)
        ]

    @staticmethod
    def _cap(name, a, b, width="5U", length="5U"):
        return {
            "name": name,
            "model": "cap_mim_2f0_m4m5_noshield",
            "a": a,
            "b": b,
            "params": {"c_width": width, "c_length": length},
        }

    def _series(self):
        """The shape the committed GDS actually has: a 4-deep series chain."""
        nodes = ["x1_ncb", *self.ANON, "IN_DRV"]
        return [
            self._cap(f"X$96{index}", nodes[index], nodes[index + 1])
            for index in range(4)
        ]

    PINS = ["x1_ncb", "IN_DRV", "OUT"]
    MOS_NETS = {"x1_ncb", "IN_DRV", "OUT", "VDD_DRV"}

    def _verdict(self, capacitors, mos_nets=None, pins=None):
        return mim_stack_verdict(
            capacitors,
            self.MOS_NETS if mos_nets is None else mos_nets,
            self.PINS if pins is None else pins,
            self._passives(),
        )

    def test_series_chain_passes(self):
        verdict = self._verdict(self._series())
        self.assertTrue(verdict["passed"], verdict["failures"])
        self.assertEqual(verdict["chain"], ["x1_ncb", *self.ANON, "IN_DRV"])
        self.assertEqual(
            [node["capacitor_terminals"] for node in verdict["interior_nodes"]],
            [2, 2, 2],
        )

    def test_missing_capacitor_fails(self):
        verdict = self._verdict(self._series()[:3])
        self.assertFalse(verdict["passed"])
        self.assertIn("3 capacitor(s) extracted", " ".join(verdict["failures"]))

    def test_parallel_stack_fails_despite_the_right_device_count(self):
        """Four caps between the same two nodes: same count, wrong topology."""
        verdict = self._verdict(
            [self._cap(f"X$96{index}", "x1_ncb", "IN_DRV") for index in range(4)]
        )
        self.assertFalse(verdict["passed"])
        self.assertIn("unvisited capacitor", " ".join(verdict["failures"]))

    def test_interior_node_tied_to_a_transistor_fails(self):
        """The primary correctness risk: a floating node that is not floating."""
        verdict = self._verdict(
            self._series(), mos_nets=self.MOS_NETS | {self.ANON[1]}
        )
        self.assertFalse(verdict["passed"])
        joined = " ".join(verdict["failures"])
        self.assertIn(self.ANON[1], joined)
        self.assertIn("not floating", joined)

    def test_interior_node_promoted_to_a_pin_fails(self):
        """A label (or a real connection) on a plate-to-plate node."""
        verdict = self._verdict(self._series(), pins=[*self.PINS, self.ANON[0]])
        self.assertFalse(verdict["passed"])
        self.assertIn("top-level pin", " ".join(verdict["failures"]))

    def test_wrong_plate_geometry_fails(self):
        """A plate drawn at the pre-#192 size would still extract and still be
        wrong -- 3.0 x 3.0 um is 9 um^2, under DRM MIMTM.8a's 25 um^2 floor."""
        capacitors = self._series()
        capacitors[2] = self._cap(
            capacitors[2]["name"],
            capacitors[2]["a"],
            capacitors[2]["b"],
            width="3U",
            length="3U",
        )
        verdict = self._verdict(capacitors)
        self.assertFalse(verdict["passed"])
        self.assertIn("which no schematic capacitor asks for", " ".join(verdict["failures"]))


class MimSeriesChainDrawTest(unittest.TestCase):
    """``Interconnect._mim_series_chain`` refuses to draw a chain it misread.

    ``mim_caps()``'s whole scheme -- every interior series node is a *shared
    plate*, so it cannot be strapped to anything -- only holds if the passives
    really are one even-length series chain.  Drawing from a misread chain
    would produce four legal-looking, DRC-clean capacitors implementing a
    different effective capacitance than spec/decision-records/0014 ratified,
    so each way of misreading it raises instead.
    """

    @staticmethod
    def _cap(name, plus, minus, model="cap_mim_2f0_m4m5_noshield", m=1):
        return Passive(
            name=name, model=model, w_um=5.0, l_um=5.0, multiplicity=m,
            plus=plus, minus=minus,
        )

    def _interconnect(self, passives):
        """An ``Interconnect`` with only the two attributes the chain check reads."""
        obj = Interconnect.__new__(Interconnect)
        obj.passives = passives
        obj.left_rail_x = {"a": -6.0, "e": -7.6}
        return obj

    def _chain(self, passives):
        return Interconnect._mim_series_chain(self._interconnect(passives))

    def test_valid_chain_returns_its_nodes(self):
        nodes = self._chain(
            [
                self._cap("C1", "a", "b"),
                self._cap("C2", "b", "c"),
                self._cap("C3", "c", "d"),
                self._cap("C4", "d", "e"),
            ]
        )
        self.assertEqual(nodes, ["a", "b", "c", "d", "e"])

    def test_broken_link_raises(self):
        with self.assertRaises(GenError):
            self._chain(
                [
                    self._cap("C1", "a", "b"),
                    self._cap("C2", "x", "c"),
                    self._cap("C3", "c", "d"),
                    self._cap("C4", "d", "e"),
                ]
            )

    def test_loop_raises(self):
        with self.assertRaises(GenError):
            self._chain(
                [
                    self._cap("C1", "a", "b"),
                    self._cap("C2", "b", "a"),
                    self._cap("C3", "a", "b"),
                    self._cap("C4", "b", "e"),
                ]
            )

    def test_odd_length_chain_raises(self):
        # Odd counts would leave one chain end on Metal5, which mim_caps()
        # does not draw an escape for -- it refuses rather than guessing.
        with self.assertRaises(GenError):
            self._chain([self._cap("C1", "a", "b"), self._cap("C2", "b", "e")][:1])

    def test_unknown_model_raises(self):
        with self.assertRaises(GenError):
            self._chain(
                [
                    self._cap("C1", "a", "b", model="cap_mim_1f0_m4m5_noshield"),
                    self._cap("C2", "b", "e"),
                ]
            )

    def test_endpoint_without_a_rail_raises(self):
        with self.assertRaises(GenError):
            self._chain([self._cap("C1", "a", "b"), self._cap("C2", "b", "nowhere")])


class TapImplantEnclosureTest(unittest.TestCase):
    """Body-tie implants enclose their Comp pad (NP.3/PP.3, issue #362)."""

    @staticmethod
    def _tap_shapes(implant):
        obj = Interconnect.__new__(Interconnect)
        obj.shapes = []
        obj._landings = {}
        obj.left_rail_x = {"GND": -10.0}
        Interconnect._tap(obj, 0.0, 0.0, implant, "GND")
        return obj.shapes

    def test_tap_implant_extends_past_comp_on_every_side(self):
        for implant in (L_NPLUS, L_PPLUS):
            shapes = self._tap_shapes(implant)
            comp = next(s for s in shapes if s["layer"] == [22, 0])["rect_um"]
            imp = next(s for s in shapes if s["layer"] == list(implant))["rect_um"]
            self.assertAlmostEqual(comp[2] - comp[0], TAP_COMP_UM, places=4)
            self.assertAlmostEqual(comp[0] - imp[0], TAP_IMPLANT_ENCLOSURE_UM, places=4)
            self.assertAlmostEqual(comp[1] - imp[1], TAP_IMPLANT_ENCLOSURE_UM, places=4)
            self.assertAlmostEqual(imp[2] - comp[2], TAP_IMPLANT_ENCLOSURE_UM, places=4)
            self.assertAlmostEqual(imp[3] - comp[3], TAP_IMPLANT_ENCLOSURE_UM, places=4)

    def test_enclosure_meets_the_deck_minimum(self):
        self.assertGreaterEqual(TAP_IMPLANT_ENCLOSURE_UM, 0.16)


class NativeTapRoutingTest(unittest.TestCase):
    """The cell's own body-tap pads are never crossed or left too close (#362)."""

    def _placement(self, pads):
        return type("P", (), {"native_tap_pads": pads})()

    def test_gate_bar_over_a_tap_pad_is_detected(self):
        pad = (16.95, 13.11, 17.37, 13.53)
        hit = Interconnect._gate_bar_hits_native_tap(self._placement([pad]), 17.16, 12.25, 15.0)
        self.assertTrue(hit)

    def test_gate_bar_clear_of_every_tap_pad_is_not_detected(self):
        pads = [(-0.86, 13.11, -0.44, 13.53), (34.76, 13.11, 35.18, 13.53)]
        hit = Interconnect._gate_bar_hits_native_tap(self._placement(pads), 17.16, 12.25, 15.0)
        self.assertFalse(hit)

    def test_gate_bar_ending_below_the_pad_is_not_detected(self):
        pad = (16.95, 13.11, 17.37, 13.53)
        hit = Interconnect._gate_bar_hits_native_tap(self._placement([pad]), 17.16, 5.0, 8.0)
        self.assertFalse(hit)

    def test_close_landings_on_one_rail_are_bridged(self):
        obj = Interconnect.__new__(Interconnect)
        obj.shapes = []
        obj._landings = {}
        Interconnect._via_stack(obj, 5.0, 10.0)
        before = len(obj.shapes)
        Interconnect._via_stack(obj, 5.0, 10.0 + LANDING_UM + METAL1_SPACE_UM / 2)
        bridge = obj.shapes[before]
        self.assertEqual(bridge["layer"], list(L_METAL1))
        self.assertAlmostEqual(bridge["rect_um"][1], 10.0 + LANDING_UM / 2, places=4)
        self.assertAlmostEqual(
            bridge["rect_um"][3], 10.0 + LANDING_UM + METAL1_SPACE_UM / 2 - LANDING_UM / 2, places=4
        )

    def test_far_landings_on_one_rail_are_not_bridged(self):
        obj = Interconnect.__new__(Interconnect)
        obj.shapes = []
        obj._landings = {}
        Interconnect._via_stack(obj, 5.0, 10.0)
        Interconnect._via_stack(obj, 5.0, 20.0)
        self.assertEqual(len(obj.shapes), 4)  # two landings + two vias, no bridge

    #: ``klt components`` over one real ``mos_array`` cell's Metal1 (34/0):
    #: the two S/D straps, the gate pad and one corner tap pad.
    COMPONENTS = {
        "components": [
            {
                "bbox_um": {"left": 0.0, "bottom": 0.0, "right": 18.34, "top": 10.82},
                "conductors": [{"name": "m1", "shape_count": 17}],
            },
            {
                "bbox_um": {"left": 8.96, "bottom": 12.04, "right": 9.38, "top": 12.46},
                "conductors": [{"name": "m1", "shape_count": 1}],
            },
            {
                "bbox_um": {"left": -0.86, "bottom": -1.07, "right": -0.44, "top": -0.65},
                "conductors": [{"name": "m1", "shape_count": 1}],
            },
        ]
    }
    TAP_PAD = (-0.86, -1.07, -0.44, -0.65)

    def _native_tap_pads(self, ports):
        report = {"gds_path": "cell.gds", "ports": ports}
        with mock.patch(
            "gen_gate_driver_core.klt_report.run_klt_json", return_value=self.COMPONENTS
        ) as run:
            pads = native_tap_pads(report)
        run.assert_called_once()
        return pads

    def test_unported_metal1_components_are_the_tap_pads(self):
        """Older klt reports only S/D/G: a component carrying none is a tap."""
        ports = [
            {"name": "U0_S", "x_um": 0.21, "y_um": 0.21},
            {"name": "U0_D", "x_um": 18.13, "y_um": 11.43},
            {"name": "U0_G", "x_um": 9.17, "y_um": 12.25},
        ]
        self.assertEqual(self._native_tap_pads(ports), [self.TAP_PAD])

    def test_reported_tap_pad_ports_do_not_hide_the_tap_pads(self):
        """klt >= 0.9 reports each corner pad as a ``TAP_PAD<k>`` port
        (klayout-tools #4143). Treating every reported port as a signal port
        returned no pads at all, so the straps were dropped and the gate and
        S/D routes ran straight over the cells' own body taps (#1205)."""
        ports = [
            {"name": "U0_S", "x_um": 0.21, "y_um": 0.21},
            {"name": "U0_G", "x_um": 9.17, "y_um": 12.25},
            {"name": "TAP_PAD0", "net": None, "x_um": -0.65, "y_um": -0.86, "width_um": 0.42},
        ]
        self.assertEqual(self._native_tap_pads(ports), [self.TAP_PAD])

    def test_no_gds_path_needs_no_components_run(self):
        with mock.patch("gen_gate_driver_core.klt_report.run_klt_json") as run:
            self.assertEqual(native_tap_pads({"ports": []}), [])
        run.assert_not_called()


class MimReferenceCapacitanceTest(unittest.TestCase):
    """``make_reference.mim_capacitance_f`` restates the deck's two-term model.

    The LVS reference has to carry the *same* capacitance `klt extract`
    measures, because ``kdb.NetlistComparer`` compares a matched pair's
    parameters directly -- but it must get there by deriving from the
    schematic's own geometry, not by copying an extracted number back (which
    would make the compare circular).  These are hand-computed from the two
    published coefficients.
    """

    def test_five_by_five_plate(self):
        # 1.99e-15 F/um^2 * 25 um^2 + 2.383e-16 F/um * 20 um
        #   = 4.975e-14 + 4.766e-15 = 5.4516e-14 F
        self.assertAlmostEqual(
            mim_capacitance_f(5.0, 5.0), 5.4516e-14, delta=1e-19
        )

    def test_area_and_perimeter_terms_are_both_present(self):
        """A one-term (area-only) model would give 4.975e-14 -- 8.7% low."""
        self.assertGreater(mim_capacitance_f(5.0, 5.0), 1.99e-15 * 25.0)

    def test_committed_stack_is_about_twelve_femtofarads_in_series(self):
        """Four of these in series is decision record 0014's ~12-14 fF target."""
        single = mim_capacitance_f(5.0, 5.0)
        series = single / 4.0
        self.assertGreater(series, 12e-15)
        self.assertLess(series, 14e-15)


class GuardRingStrokeCountTest(unittest.TestCase):
    """``guard_ring()`` draws ``GUARD_RING_STROKE_COUNT`` Comp strokes (#454).

    DN.3 is a connectivity rule -- the DNWELL has to sit inside the *hole* of a
    closed PCOMP annulus -- so the stroke count is what makes the ring a ring.
    Nothing asserted it: the ``strokes`` list is a four-element literal, and a
    ring drawn three-sided would still produce legal-looking geometry, still
    pass every check in this suite, and fail DRC only as an open annulus, long
    after the generator reported success. ``GUARD_RING_STROKE_COUNT`` carried
    that number as a comment wearing a constant's clothes; it is now checked in
    ``guard_ring()``, and this is the test that the drawn output agrees with it.
    """

    @staticmethod
    def _ring():
        """Run ``guard_ring()`` over one MV device; return the drawn shapes."""
        obj = Interconnect.__new__(Interconnect)
        obj.shapes = []
        obj._landings = {}
        obj.substrate_net = "GND_LOGIC"
        obj.left_rail_x = {"GND_LOGIC": -10.0}
        obj.jumper_y = {}
        obj.north_edge_y = 0.0
        mv = type("D", (), {"is_mv": True})()
        obj.placements = [
            type("P", (), {"device": mv, "x0": 0.0, "y0": 0.0, "x1": 20.0, "y1": 10.0})()
        ]
        Interconnect.guard_ring(obj)
        return obj.shapes

    def _comp_strokes(self, shapes):
        return [
            shape
            for shape in shapes
            if shape["layer"] == list(L_COMP) and shape.get("name") == "GUARD_RING_DRV"
        ]

    def test_ring_draws_exactly_the_documented_number_of_comp_strokes(self):
        strokes = self._comp_strokes(self._ring())
        self.assertEqual(len(strokes), GUARD_RING_STROKE_COUNT)

    def test_each_stroke_is_paired_with_its_own_pplus(self):
        """Comp alone is not PCOMP -- every stroke needs its Pplus twin."""
        shapes = self._ring()
        pplus = [
            shape
            for shape in shapes
            if shape["layer"] == list(L_PPLUS) and shape.get("name") == "GUARD_RING_DRV"
        ]
        self.assertEqual(len(pplus), GUARD_RING_STROKE_COUNT)

    def test_the_four_strokes_close_around_the_mv_group(self):
        """The strokes' union encloses the group's bbox with the stated margin.

        A count on its own would pass for four coincident rectangles, so this
        pins that they are the N/S/E/W of one annulus: the ring's outer extent
        sits ``GUARD_RING_MARGIN_UM + GUARD_RING_WIDTH_UM`` outside the MV
        bbox, and its hole still contains that bbox.
        """
        strokes = [s["rect_um"] for s in self._comp_strokes(self._ring())]
        offset = GUARD_RING_MARGIN_UM + GUARD_RING_WIDTH_UM
        self.assertAlmostEqual(min(r[0] for r in strokes), 0.0 - offset, places=4)
        self.assertAlmostEqual(min(r[1] for r in strokes), 0.0 - offset, places=4)
        self.assertAlmostEqual(max(r[2] for r in strokes), 20.0 + offset, places=4)
        self.assertAlmostEqual(max(r[3] for r in strokes), 10.0 + offset, places=4)

        # The hole: every stroke lies outside the MV bbox it surrounds.
        for x0, y0, x1, y1 in strokes:
            outside = x1 <= 0.0 or x0 >= 20.0 or y1 <= 0.0 or y0 >= 10.0
            self.assertTrue(
                outside,
                f"stroke {(x0, y0, x1, y1)} overlaps the MV group bbox it rings",
            )

    def test_a_ring_without_mv_devices_draws_nothing(self):
        obj = Interconnect.__new__(Interconnect)
        obj.shapes = []
        lv = type("D", (), {"is_mv": False})()
        obj.placements = [
            type("P", (), {"device": lv, "x0": 0.0, "y0": 0.0, "x1": 1.0, "y1": 1.0})()
        ]
        Interconnect.guard_ring(obj)
        self.assertEqual(obj.shapes, [])


class MediumVoltageWellRuleTest(unittest.TestCase):
    """``DV.1`` and ``DF.18`` hold on the drawn markers (#1204).

    The curated klt deck checks neither rule -- it lists ``DV.1`` as
    unmodeled and does not mention ``DF.18`` at all -- so an offset edit
    that broke either would still produce a `clean` curated verdict. The
    PDK's own runset flagged both on the committed GDS: Dualgate sat *inside*
    ``DNWELL_DRV`` where ``DV.1`` needs it 0.5 um outside, and the P+ guard
    ring's inner edge sat 1.5 um from ``DNWELL_DRV`` where ``DF.18`` needs
    2.5 um. These pin the relationships on the geometry the two methods
    draw, not on the constants alone.
    """

    @staticmethod
    def _markers():
        """``DNWELL_DRV`` + ``DUALGATE_DRV`` + the ring over one MV nfet strip."""
        obj = Interconnect.__new__(Interconnect)
        obj.shapes = []
        obj._landings = {}
        obj.substrate_net = "GND_LOGIC"
        obj.left_rail_x = {"GND_LOGIC": -10.0}
        obj.jumper_y = {}
        obj.north_edge_y = 0.0
        mv = type("D", (), {"is_mv": True, "flavor": "nfet", "name": "M"})()
        obj.placements = [
            type("P", (), {"device": mv, "x0": 0.0, "y0": 0.0, "x1": 20.0, "y1": 10.0})()
        ]
        Interconnect.voltage_domain_markers(obj)
        Interconnect.guard_ring(obj)
        return obj.shapes

    def test_dualgate_encloses_dnwell_by_the_dv1_minimum_on_every_side(self):
        """Dualgate extends at least 0.5 um past ``DNWELL_DRV`` on all four sides."""
        shapes = self._markers()
        dnwell = _named_rect(shapes, L_DNWELL, "DNWELL_DRV")
        dualgate = _named_rect(shapes, L_DUALGATE, "DUALGATE_DRV")
        enclosure = {
            "west": dnwell[0] - dualgate[0],
            "south": dnwell[1] - dualgate[1],
            "east": dualgate[2] - dnwell[2],
            "north": dualgate[3] - dnwell[3],
        }
        for side, value in enclosure.items():
            self.assertGreaterEqual(
                value,
                DV1_DUALGATE_ENCLOSURE_UM,
                f"{side}: Dualgate encloses DNWELL_DRV by {value} um",
            )

    def test_guard_ring_comp_is_df18_clear_of_dnwell(self):
        """Every stroke's Comp sits at least 2.5 um from ``DNWELL_DRV`` (DF.18)."""
        shapes = self._markers()
        dnwell = _named_rect(shapes, L_DNWELL, "DNWELL_DRV")
        strokes = _ring_comp_strokes(shapes)
        self.assertEqual(len(strokes), GUARD_RING_STROKE_COUNT)
        for stroke in strokes:
            gap = _rect_separation(stroke, dnwell)
            self.assertGreaterEqual(
                gap,
                DF18_DNWELL_TO_PCOMP_UM,
                f"stroke {stroke} is {gap} um from DNWELL_DRV",
            )

    def test_guard_ring_comp_is_dv3_clear_of_dualgate(self):
        """The ring is COMP outside Dualgate, at least 0.24 um away (DV.3)."""
        shapes = self._markers()
        dualgate = _named_rect(shapes, L_DUALGATE, "DUALGATE_DRV")
        strokes = _ring_comp_strokes(shapes)
        self.assertEqual(len(strokes), GUARD_RING_STROKE_COUNT)
        for stroke in strokes:
            gap = _rect_separation(stroke, dualgate)
            self.assertGreaterEqual(
                gap,
                DV3_DUALGATE_TO_COMP_UM,
                f"stroke {stroke} is {gap} um from DUALGATE_DRV",
            )


def _named_rect(shapes, layer, name):
    """The one ``rect_um`` drawn on ``layer`` under ``name``."""
    found = [
        tuple(s["rect_um"])
        for s in shapes
        if s["layer"] == list(layer) and s.get("name") == name
    ]
    assert len(found) == 1, (layer, name, found)
    return found[0]


def _ring_comp_strokes(shapes):
    """The ring's Comp strokes as ``rect_um`` tuples."""
    return [
        tuple(s["rect_um"])
        for s in shapes
        if s["layer"] == list(L_COMP) and s.get("name") == "GUARD_RING_DRV"
    ]


def _rect_separation(a, b):
    """Gap between two axis-aligned boxes; 0 when they overlap (any axis)."""
    dx = max(b[0] - a[2], a[0] - b[2], 0.0)
    dy = max(b[1] - a[3], a[1] - b[3], 0.0)
    return max(dx, dy)


class GeneratorDepModulesTest(unittest.TestCase):
    """``_generator_dep_modules`` walks the ``layout/common/`` closure (#528).

    Since PR #517 the generator's klt argv assembly (``klt_report``) and
    binary resolution (``klt_env``) live outside the pinned generator file;
    the provenance record pins that closure, and this walker is what
    enumerates it -- transitively, so ``klt_report``'s own ``import klt_env``
    is included even when the generator names only ``klt_report``.
    """

    def test_closure_is_transitive_deterministic_and_hashed(self):
        with tempfile.TemporaryDirectory() as tmp:
            common = os.path.join(tmp, "common")
            os.makedirs(common)
            klt_env = os.path.join(common, "klt_env.py")
            klt_report = os.path.join(common, "klt_report.py")
            with open(klt_env, "w", encoding="utf-8") as handle:
                handle.write("import shutil\n")
            with open(klt_report, "w", encoding="utf-8") as handle:
                handle.write("import klt_env\n")
            with open(os.path.join(common, "unused.py"), "w", encoding="utf-8") as handle:
                handle.write("pass\n")
            gen = os.path.join(tmp, "gen_gate_driver_core.py")
            with open(gen, "w", encoding="utf-8") as handle:
                handle.write(
                    "import argparse\n"
                    "import klt_report\n"
                    "from klt_env import require_klt\n"
                    "import pathlib\n"
                )
            expected_hashes = {}
            for source in (klt_env, klt_report):
                with open(source, "rb") as handle:
                    expected_hashes[source] = hashlib.sha256(handle.read()).hexdigest()
            entries = _generator_dep_modules(gen)

        self.assertEqual(
            [e["module"] for e in entries], ["klt_env", "klt_report"]
        )
        # Paths are recorded REPO_ROOT-relative; a scratch tree outside the
        # repo yields a ../ chain that still names the walked file.
        self.assertTrue(
            all(
                e["path"].endswith(f"common/{e['module']}.py") for e in entries
            ),
            entries,
        )
        for entry, source in zip(entries, (klt_env, klt_report)):
            self.assertEqual(entry["sha256"], expected_hashes[source])

    def test_no_common_imports_yields_no_entries(self):
        with tempfile.TemporaryDirectory() as tmp:
            common = os.path.join(tmp, "common")
            os.makedirs(common)
            with open(os.path.join(common, "klt_env.py"), "w", encoding="utf-8") as handle:
                handle.write("import shutil\n")
            gen = os.path.join(tmp, "gen_gate_driver_core.py")
            with open(gen, "w", encoding="utf-8") as handle:
                handle.write("import argparse\nimport json\n")
            entries = _generator_dep_modules(gen)
        self.assertEqual(entries, [])

    def test_committed_writer_entries_are_the_checkers_live_closure(self):
        # #966: both sides call the one shared walk, so on the committed tree
        # the writer's entries and the checker's live closure name the same
        # modules at the same repo-relative paths -- the walker itself
        # included, being a layout/common/ module the generator imports --
        # and the committed record is exactly what the writer emits today.
        checker = check_layout_provenance
        with open(checker.PROVENANCE, encoding="utf-8") as handle:
            record = json.load(handle)
        repo_root = checker.REPO_ROOT
        live = checker.import_closure.common_import_closure(
            repo_root / record["generator"]["path"]
        )
        entries = _generator_dep_modules()
        self.assertEqual(
            {e["module"]: e["path"] for e in entries},
            {module: path.relative_to(repo_root).as_posix() for module, path in live.items()},
        )
        self.assertLessEqual({"import_closure", "klt_env", "klt_report"}, set(live))
        self.assertEqual(record["generator_deps"], entries)


if __name__ == "__main__":
    unittest.main(verbosity=2)
