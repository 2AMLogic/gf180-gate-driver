# 0036: UVLO guaranteed-off window — the closure test for the retained 3.3 V requirement

- **Status**: proposed
- **Date**: 2026-12-24
- **Decided by**: Builder agent, issue #1387 (draft — **awaiting operator
  ratification**)
- **Extends**: decision record 0001 Decisions 4 and 5, which this record
  neither reopens nor narrows: "`VDD_DRV` < 3.3 V" stays the window, down to
  0 V, and `OUT` stays "forced low (actively, through a low-impedance
  pull-down dominant over the normal output stage)". **Changes no bound** in
  `spec/gate-driver.md` or any decision record, **adopts no design change**,
  and does not edit PR #1259 or its proposed record 0033, which it cites as
  proposed. What it defines is the test a netlist has to pass for the open
  deviation to be called closed.

## Context

The window is not met. At `ff`, 125 °C with 3.30 V logic and `IN` high, the
assembled driver is released with `OUT` at the rail at 3.20 V, whether the
rail came from 2.00 V or from 5.00 V
(`sim/gate-driver-core-uvlo-guaranteed-off/records/20261222-025859-274de936.md`,
clean tree, ngspice-47). The operator's ruling of 2026-12-24 on #1259 accepted
carrying the deviation, kept the requirement, and moved the closure test out
of that PR after three review rounds each found the proposed test passing a
driver whose output floats. The committed probe beside that record
(`request-guaranteed-off-below-window.json`) is a starting point only: one
corner, 3.30 V logic, holds at 2.00 or 3.20 V, no limit on the start state,
no stimulus on `OUT`.

The false passes, each reproduced by a reviewer in an isolated deck or by
hand and none yet answered by a committed testbench:

- **Discharged load.** Every node starts discharged and only `OUT` ≤ 0.5 V is
  graded: a high-impedance output passes, because the 1 nF load stays near
  0 V.
- **Already-asserted clamp.** A falling check that grades only the hold
  passes without a falling trip. At `ss`, −40 °C the state at 5.00 V depends
  on the rail's history
  (`sim/gate-driver-core-drive-with-uvlo/klt/rail-history/README.md`).
- **Pull-down lost at low rails.** With a 100 kΩ pull-up from `VDD_DRV`, a
  pull-down that stops working below 0.40 V peaks at 0.30 V and passes.
- **Pull-down lost over a narrow band.** The same stimulus, pull-down open
  only from 1.00 to 1.04 V on a 1 V/ms ramp: `OUT` peaks at 0.337 V and
  passes. A ramp alone does not show a static rail is held.
- **Disconnected `OUT` as the control.** It is not a connected, undriven
  `OUT`: `XMP6` has source and body at `VDD_DRV`, so its drain junction holds
  that node near a low rail.

## Decision

**No design change and no bound change is adopted.** This record defines the
closure test: the bench, its limits and the verdict that closes the
deviation. The numbers it sets that 0001 does not give are proposals, to be
ratified or changed with it.

**Testbench.** `sim/gate-driver-core-uvlo-closure-test/klt/`: the assembled
schematic (`design/netlist/gate_driver_core.spice`, `x3` = uvlo), the 1 nF
reference load, and **a stimulus on `OUT`: a 100 kΩ resistor to a fixed
5.0 V source** that does not collapse with `VDD_DRV`. 100 kΩ is the pull-up
the standalone `uvlo` benches put on `OUT`
(`sim/uvlo-trip-verification/testbench/uvlo_trip_tb.spice`); with the 1 nF
load its time constant is 100 µs. Every request runs all fifteen process ×
temperature points, and `VDD_LOGIC` at 2.97, 3.30 and 3.63 V with `IN` tied
to it, because 0001 Decision 1 specifies that range, asks for Decisions 4
and 5 to be verified over ±10 % supply, and `OUT` also depends on the
level shifter that `VDD_LOGIC` powers.

**The graded quantity is the clamp, then the voltage.** Two limits, both at
every graded instant, in every leg:

1. **`I(XMPD)` ≥ 45 µA**, the drain current of the OUT pull-down
   (`@m.x3.xmpd.m0[id]`): the current the 100 kΩ pull-up delivers into `OUT`
   at 0.5 V. This is the active pull-down 0001 Decision 5 requires, given a
   number. Current that leaves `OUT` through `XMP6`'s drain junction into
   `VDD_DRV` does not pass it.
2. **`OUT` ≤ 0.5 V** (`harness/uvlo_levels.py` `OUT_LOW_V`). At a settled
   point the first limit implies this one; the reverse fails at low rails,
   where the same junction holds an undriven `OUT` at about half a volt.

The lockout node is not graded on the staircase: it is the output of an
inverter supplied from `VDD_DRV` and cannot reach its 1.5 V level while the
rail is below 1.5 V.

**Leg 1, the staircase (`request-closure-staircase.json`).** Every
drive-domain node opens at 0 V with the stimulus live. The rail climbs to
3.30 V in 100 mV steps at 1 V/ms, dwelling 500 µs on every step (five time
constants of the stimulus into the load), holds 1 ms on the 3.30 V bound and
descends the same way to 0 V. Both directions are graded over their whole
length. The bound itself is held, which is marginally the stricter claim.
Two rows report where the pull-down takes over: `v_low_up` and `v_low_down`,
the first rail of the transient at which `I(XMPD)` rises through and
falls through 45 µA. For a clamp that asserts once and holds they are the
lower edge of the held interval in each direction; for one that releases and
re-asserts they read at its first crossing, and its graded rows have already
failed.

**Leg 2, falling at 0.3 V/µs (`request-closure-trip-falling.json`).** The
transient opens at the DC operating point of 5.00 V and ramps down to
3.30 V. Graded: **released at the settled start** (`x3.lockout` ≤ 1.5 V and
`OUT` ≥ 4.5 V, both static over 10–19 µs); **the lockout node rises through
1.5 V at `VDD_DRV` ≥ 3.30 V on the way down**; and at the hold, both limits
of the graded quantity. A corner that is not released at 5.00 V is invalid,
not a pass: it is repeated from a start level at which it is, 6.00 V if
needed, and the request states it.

**Leg 3, rising at 0.3 V/µs (`request-closure-trip-rising.json`).** Opens at
2.00 V. Graded: **locked at the settled start** (`x3.lockout` ≥ 1.5 V,
`OUT` ≤ 0.5 V, `I(XMPD)` ≥ 45 µA); **no release crossing below 3.30 V** (a
crossing is graded ≥ 3.30 V; not reached is the pass); and both limits from
the start window through the hold.

**The negative control (`request-closure-staircase-control.json`).** The
staircase deck and one added card, a 0 V source on `x3.lockout`: `XMPD` held
off, every other device connected. It carries the DUT's rows and limits and
**has to fail the two graded rows at every corner**. A run whose control
passes anywhere is inconclusive there and closes nothing.

**Mismatch leg.** Legs 2 and 3 at fifteen corners say nothing about
within-die mismatch, and the trip is mismatch-dominated: 0.471–0.570 V of
per-corner trip sigma on the reference candidate of record 0025. The closure
therefore also requires a `klt yield-campaign` on Leg 2's crossing, in the
form of record 0025's Gate 1: `sw_stat_global = 0`, `window_scope:
"per_corner"`, `k_sigma: 3`, `n` per corner at the campaign's
`sample_size.verdict: sufficient`, with the known-bad (`mismatch_scale: 2.5`)
and determinism (`mismatch_scale: 0`) controls detected. Its limit: the
per-corner 3-sigma lower bound of the falling crossing ≥ 3.30 V. The
campaign spec is the trip-falling request under the campaign fields and is
not yet committed. **What that leg cannot see:** the PDK draws local
mismatch for MOS threshold only; resistors have no local model and
`nfet_06v0` has no β mismatch (record 0017). Resistor mismatch of the
divider is a blind spot of the model, declared here, not of the test.

**Verdict.** The deviation is closed at a corner when every leg passes there
and its control fails there, and closed when it is closed at all forty-five
corner × logic-rail points with the mismatch leg. Passing the legs while
failing below one rail at every corner narrows the open interval to below
that rail and does not close it.

### Points between the tested voltages

- **Static rails** are held at 34 levels, 0.0 to 3.3 V in 100 mV steps, on
  the way up and again on the way down, each for 500 µs. The current row is
  graded at every step of every dwell, so a pull-down that is absent at a
  held level reads zero there however little `OUT` has had time to move.
- **Between levels** the rail moves at 1 V/ms and is graded at every step of
  the transient, 1 µs at most: a pull-down lost over a band of rail is read
  as zero current for the whole of the 1 ms per 1 V the band takes to cross.
  A 40 µs band, the counterexample above, spans forty steps.
- **What stays open:** a static band narrower than 100 mV that contains no
  dwell level, and that the ramp crosses faster than the clamp's own
  response time, is not excluded by this test. It is declared open at that
  resolution, not passed. Narrowing it means a finer step, not an argument.

### Below the device threshold

`XMPD`'s gate is driven by an inverter supplied from `VDD_DRV`, so its drive
falls with the rail. Below roughly a threshold the pull-down cannot sink the
stimulus, whatever the netlist, and the stimulus shows it: on today's
netlist at `tt`, 27 °C the clamp holds `I(XMPD)` ≥ 45 µA and `OUT` ≤ 0.5 V
from a 0.70 V rail upward and until 0.40 V downward, and not below
(`sim/gate-driver-core-uvlo-closure-test/records/20261224-161000-40e3da57.md`,
Finding 3). **The test grades from 0 V and this record excludes nothing.**
0001 Decision 4 gives the window no lower bound. Whether the interval below
the measured `v_low` is excluded is put to the operator with this record,
not adopted by it. The two ways to take it:

- **Keep 0 V.** Then a netlist closes the window only with a pull-down whose
  gate drive does not come from the rail under test, which is a design
  change, and the test as written grades it.
- **Ratify a floor.** That narrows a ratified window. The staircase reports
  `v_low` at every corner so the number is in front of the operator when
  they decide; the verdict then reads "closed down to the floor".

### Known false passes, answered

| False pass | Answer |
|---|---|
| Discharged load | The pull-up delivers 45 µA into a floating `OUT`; the current row reads zero and fails. The control's `OUT` floats to the rail at every dwell above the threshold (3.30 V at the edge, both corners run). |
| Already-asserted clamp | Leg 2 grades the released start and the crossing during descent. A run that starts locked fails `lockout_start_v` ≤ 1.5 V before any hold is read. |
| Pull-down lost at low rails | Graded on the current, not on the peak of `OUT`: 0.27 µA and 45 pA read against 45 µA at the 0 V start, where the control's `OUT` reads 0.302 V at `ff`, 125 °C and 0.501 V at `tt`, 27 °C. The voltage limit alone passes the first; the current limit fails both. |
| Pull-down lost over a narrow band | Graded at every step on the ramp and at every dwell. The residual band is stated under "Points between the tested voltages" and stays open. |
| Disconnected `OUT` as the control | The control holds `XMPD` off with every device connected. The demonstration: `I(XMPD)` at most 0.27 µA over both windows at both corners, against 0.483 A for the DUT at the `tt`, 27 °C edge. |

**The demonstration, and what the test reads today.** The committed run at
`40e3da57` (`sim/gate-driver-core-uvlo-closure-test/klt/records/20261224-161000-40e3da57.md`,
four single-unit `klt sim` envelopes): the control fails both graded rows at
`ff`, 125 °C and `tt`, 27 °C; the DUT passes both limits from 0.70 V to
3.30 V at `tt`, 27 °C and fails below; and at `ff`, 125 °C the DUT reads as
the control does above 2.448 V: the clamp releases there on the rising
staircase and `OUT` sits at the rail from there to the bound and down the
whole descent to 0 V. The recorded counterexample is reproduced on the
staircase and the test fails today's netlist for it. One leg, two corners and one
logic rail were run; the other legs, corners and rails were not.

## Alternatives considered

- **Keep the committed probe and move its hold to 3.30 V** — rejected. It
  has no stimulus on `OUT`, grades the voltage alone, records the start
  state without a limit and accepts an unreached crossing: the discharged
  load and the already-asserted clamp pass it unchanged.
- **Grade `OUT` under a pull-up from `VDD_DRV`** — rejected. That source
  collapses with the rail, so below about 0.75 V no floating output can be
  lifted past 0.5 V and the low-rail false pass stands.
- **A fixed lower bound on the window, taken here** — not this record's to
  take. It narrows a ratified requirement (`CLAUDE.md`) and belongs to the
  operator; the test reports `v_low` so the question can be put with a
  number.
- **A static dwell grid without the ramps, or ramps without the dwells** —
  rejected. The dwells alone leave the intervals between them ungraded; the
  ramps alone do not show a static rail is held. Both are needed, and the
  current row is what lets the ramp see a short loss.
- **A stiffer stimulus (a 1 kΩ pull-up, about 4.5 mA)** — not chosen now. It
  would show the pull-down's strength, which the clamp has (0.483 A at the
  edge) and which is not what the deviation is about; a weaker pull-down
  that still sinks 45 µA is an active pull-down. The number is the
  operator's with this record.
- **Mismatch left as a blind spot** — not chosen for MOS mismatch, which the
  PDK models and `klt yield-campaign` measures. It is declared for resistor
  mismatch, which the PDK does not model.
- **Relax or restate the 3.3 V requirement** — out of scope (#1257, #1259).

## Consequences

- **Nothing changes while this is `proposed`.** The window stays not met,
  as record 0033 (proposed) would record it, until a netlist passes this
  test and the operator accepts the result.
- **On today's netlist the staircase fails at both corners it was run**,
  and the fifteen-corner grid would fail at least at `ff`, 125 °C, where the
  clamp releases at 2.448 V on the way up. The trip legs were not run. That
  is the test working, not a new finding.
- **The grid is not cheap**: four requests of forty-five units each, about
  40 ms of transient per unit on the staircase, plus the mismatch campaign,
  on the batch fleet. The committed demonstration is one leg at two corners.
- **A closure claim now has a fixed shape**: the three legs, the control at
  every corner, the logic rails, and the mismatch leg. A UVLO reference
  revision is measured against it beside 0018's trip ranges.
- **Bad consequence, stated**: a netlist that passes everything above
  0.70 V and fails below it does not close the window under this record.
  The operator is asked to choose between a floor and a pull-down driven
  from a rail that stays up; until then the interval below the measured
  `v_low` is open at every corner.
- **What was not shown**: the other thirteen corners, the 2.97 V and 3.63 V
  logic rails, the two trip legs, any extracted netlist, and the mismatch
  leg. The record says so; nothing here generalises to them.
