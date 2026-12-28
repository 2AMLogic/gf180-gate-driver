# 0029: Output state while the logic supply is absent

- **Status**: proposed
- **Date**: 2026-12-21
- **Decided by**: pending operator decision

## Question for the operator

Does the measured output excursion meet the condition for revisiting the
logic-rail monitoring deferral in [DR-0001, Decision 5](0001-block-interface-and-uvlo-parameters.md)?

With `IN` held low and a 1 nF load, the assembled schematic drove `OUT`
to 5.000 V when the drive rail rose to 5 V while the logic rail was at
zero. Across the 45-point grid (tt/ff/ss/fs/sf, −40/27/125 °C,
4.5/5.0/5.5 V), the level shifter drove `IN_DRV` high at 39 points.
At 35 of those, `OUT` crossed 0.5 V for the last time 56 to 98 µs into
the drive ramp and was still at the drive rail at 2 ms. The UVLO clamp
held `OUT` below 0.5 V at 2 ms at the other four, two of which had
brief pulses during the drive ramp. At `ff` and `fs` at 125 °C, `IN_DRV`
stayed low. With logic already at 3.3 V, the worst `OUT` peak across
the same 45 points was 4.03 mV.

When logic fell to zero with the drive rail valid and `IN` low, the
rise of `x1.ncb` switched the level-shifter buffer high at 27 points.
At 23, `OUT` crossed 0.5 V **28.7067–69.9416 ms after the logic rail
reached zero** and stayed high through the 100 ms hold. At four, the
UVLO clamp kept `OUT` below 0.5 V. At the other 18, `IN_DRV` stayed
low through the hold: all 15 points at 125 °C and the three `ff`
points at 27 °C. A 1 s hold at `ff`, `sf` and `ss` at 27 and 125 °C
resolved what the 100 ms grid left open at those 18 points. The five
`sf` and `ss` points at 27 °C that crossed stayed at the drive rail to
1 s, and the nine points at 125 °C stayed low. The three `ff` points
at 27 °C settled without switching: `x1.ncb` stopped at 1.07 to 1.43 V.
No point changed state after 100 ms.

With `IN` held high, `IN_DRV` stayed at the rail through collapse at
all 45 points. `OUT` stayed at the rail at 42. At −40 °C, lockout was
asserted before and after collapse at `ss` / 4.5 V, `ss` / 5.0 V and
`sf` / 4.5 V, holding `OUT` at 0.2404, 0.2867 and 0.3337 V respectively.

When logic returned after a drive-first start, the 35 outputs that
were high at 1 ms fell below 0.5 V 27.35–40.20 µs into the logic
ramp. All 45 ended low.
[Nominal point](../../sim/gate-driver-logic-rail/records/20261221-195400-bb208aa9.md),
[corrected 45-point grid findings](../../sim/gate-driver-logic-rail/records/20261226-001740-2b04d494.md)
and [the 1 s hold](../../sim/gate-driver-logic-rail/records/20261226-085808-a4a251c4.md).

Both level-shifter cascode gates are tied to `VDD_LOGIC`. Loss of that
rail removes their active pull-down paths. For each of the four grid
sequences with `IN` low, the drive-domain UVLO was released at 41 of
45 points at the end of the run. At those points latch history and
leakage can affect `OUT` even with a low input. At tt / 27 °C / 5.0 V
after collapse, `x1.nca` remained at 5.000 V while `x1.ncb` rose to
2.562 V and `IN_DRV` reached 5.000 V. The buffer switched while
`x1.nca` remained above `x1.ncb`.

The undriven latch node climbs fastest at −40 °C and hardly at all at
125 °C in this deck. This temperature dependence differs from that of
junction leakage alone. The switching delays and the level the
undriven node settles at depend on the leakage models. Silicon startup
state and brownout timing remain unmeasured.

## Responses for consideration

1. **Keep the deferral and specify rail sequencing.** Require valid logic
   with `IN` low before enabling drive and require drive to be disabled
   before planned removal of logic power. An integrator would also need
   a system response to unexpected logic loss while drive power remains
   available. Startup order alone does not cover the measured collapse.
2. **Define a drive-domain default-low state.** If the operator reopens
   Decision 5, specify when a drive-powered circuit must hold `OUT` low
   during logic loss and when it may release on recovery. Implementation
   and verification across the existing operating range would follow the
   operator's choice.

The bring-up brief describes the measured dependency on rail order across
the grid while the operator considers these responses.
