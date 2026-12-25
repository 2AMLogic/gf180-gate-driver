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
4.5/5.0/5.5 V) the latch changed state at 39 points; at the 35 of them
the UVLO did not clamp, `OUT` crossed 0.5 V for good 56 to 98 µs after
the drive ramp began and sat at the drive rail at 2 ms. At four
UVLO-locked points only the drive-domain clamp kept `OUT` down; at `ff`
and `fs` at 125 °C the latch did not change. With logic already at
3.3 V, the same ramp peaked at 4.03 mV at the worst of the same 45
points. When logic instead fell to zero with the drive rail valid and
`IN` still low, `OUT` stayed low at first, then crossed 0.5 V at 23 of 45
points, 29 to 70 ms after the rail reached zero, and ended at the drive
rail. At four more points the latch changed state the same way and only
the clamp held `OUT` below 0.5 V. At the other 18 the latch was still in
its off state at 100 ms: all 15 at 125 °C and `ff` at 27 °C, where the
undriven node kept climbing. With `IN` held high, `OUT` stayed at the
rail through the collapse at every point, and when logic returned after
a drive-first start it recovered to low at every point within 40 µs.
[Nominal point](../../sim/gate-driver-logic-rail/records/20261221-195400-bb208aa9.md)
and [45-point grid](../../sim/gate-driver-logic-rail/records/20261225-232539-75c88ca8.md).

Both level-shifter cascode gates are tied to `VDD_LOGIC`. Loss of that
rail removes their active pull-down paths. The drive-domain UVLO remained
released at the end of these runs. The modeled latch history and
leakage can therefore affect the output even with a low input. The
undriven latch node climbs fastest at −40 °C and hardly at all at 125 °C
in this deck, which is not what junction leakage alone would give, so
the time to switch is a figure of the models' leakage, not a prediction
for silicon. Silicon startup state and the time to switch after a
brownout remain unmeasured.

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
