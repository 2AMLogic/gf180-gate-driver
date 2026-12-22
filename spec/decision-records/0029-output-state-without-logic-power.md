# 0029: Output state while the logic supply is absent

- **Status**: proposed
- **Date**: 2026-12-21
- **Decided by**: pending operator decision

## Question for the operator

Does the measured output excursion meet the condition for revisiting the
logic-rail monitoring deferral in [DR-0001, Decision 5](0001-block-interface-and-uvlo-parameters.md)?

With `IN` held low and a 1 nF load, the assembled schematic drove `OUT`
to 5.000 V when the drive rail rose to 5 V while the logic rail was at
zero. The excursion containing the peak stayed above 0.5 V for the final
1.922 ms of the 2 ms run. With logic already at 3.3 V, the same ramp
produced a peak of 3.03 mV. When logic instead fell to zero with the drive
rail valid and `IN` still low, `OUT` initially stayed low, then crossed
0.5 V at 36.45 ms and ended at 5.000 V. All three observations are at
tt / 27 °C. The other PVT points and the hot hold remain open in
[issue 1213](https://github.com/2AMLogic/gf180-gate-driver/issues/1213).
[Measurement record](../../sim/gate-driver-logic-rail/records/20261221-195400-bb208aa9.md)

Both level-shifter cascode gates are tied to `VDD_LOGIC`. Loss of that
rail removes their active pull-down paths. The drive-domain UVLO remained
released at the end of these nominal runs. The modeled latch history and
leakage can therefore affect the output even with a low input. Silicon
startup state and the time to switch after a brownout remain unmeasured.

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

The bring-up brief describes the measured nominal dependency while the
operator considers these responses.
