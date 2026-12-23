# 0033: UVLO guaranteed-off window — the 3.3 V requirement is retained and recorded as unmet; `OUT` is evidenced forced low only at 2.00 V

- **Status**: proposed
- **Date**: 2026-12-21 (revised 2026-12-23, before ratification)
- **Decided by**: Builder agent, issue #1257 (draft — **awaiting operator
  ratification**)
- **Supersedes**, on ratification: decision record 0018's confirmation of the
  guaranteed-off window (Finding 3, first bullet, and the guaranteed-off line
  of its Decision section) and the matching clause and status cell of
  `spec/gate-driver.md` §5's UVLO row. **Retains** decision record 0001 Decision 4's requirement,
  "Guaranteed-off window: `VDD_DRV` < 3.3 V", and records it as not met. No
  bound is relaxed, neither ratified record is rewritten, and nothing takes
  effect until the operator ratifies it.

## Context

Decision record 0001 Decision 4 states "Guaranteed-off window: `VDD_DRV` <
3.3 V (worst-case-low falling threshold)". It was a design target when
written. Decision record 0018 Finding 3 then read it as confirmed "with
margin (down to 2.0 V, not just up to 3.3 V)" from one full-block point:
`VDD_DRV` fixed at 2.00 V at all fifteen process × temperature points.
`spec/gate-driver.md` §5's UVLO row repeats "confirmed".

Issue #1196 (PR #1246) probed the assembled driver just under the bound and
found the claim false at one corner. It left `spec/` untouched, because
restating a ratified requirement is a spec decision. This is that decision.
Nothing was simulated for it.

## Evidence

**Measured in the assembled driver** (schematic,
`design/netlist/gate_driver_core.spice` sha256 `1d442503…`, 1 nF load,
`VDD_LOGIC` 3.30 V, `IN` high):

| `VDD_DRV` | Corner | How the rail got there | Lockout node | `OUT` |
|---|---|---|---|---|
| 2.00 V | all 15 | fixed rail, `IN` pulsed, read at 200 ns, mid-way through its first high pulse | 2.00000–2.00142 V, locked | 0.054–0.175 V |
| 2.00 V | `tt_27c` | fixed rail: DC point with `IN` high, and a 5 µs `IN`-high hold averaged over 4–5 µs | 2.0000 V, locked (both) | 0.094409 V (both) |
| 2.00 V | `ff_125c` | 2.00 → 2.00 V, held, read at 59 µs | 1.99999813 V, locked | 0.12680528 V |
| **3.20 V** | **`ff_125c`** | **2.00 → 3.20 V**, 0.3 V/µs ramp | **4.6e-08 V, released** | **3.19999757 V** |
| **3.20 V** | **`ff_125c`** | **5.00 → 3.20 V**, same ramp | **4.6e-08 V, released** | **3.19999757 V** |

Records: `sim/gate-driver-core-drive-with-uvlo/records/20260826-013206-6299c36.md`
(first row), the envelope
`sim/gate-driver-core-drive-with-uvlo/klt/envelopes/20261221-be7c8258-klt-sim-lockout-hold-tt-room.json`
(second row, tabulated in `design/gate-driver-characterization.md`,
"Drive-rail current while the UVLO clamp is asserted") and
`sim/gate-driver-core-uvlo-guaranteed-off/records/20261222-025859-274de936.md`
(other three). On the tested rising ramp the lockout node falls through 1.5 V
at `VDD_DRV` = 2.506 V; no assert crossing occurs between 5.00 V and 3.20 V.
Both approaches end in the same state 0.69 V above that release point,
outside the standalone 0.27 V hysteresis band, so the released state does not
depend on how the rail arrived. The 2.506 V crossing is where the clamp
released on that ramp. It is not a level below which lockout is guaranteed: a
comparator with hysteresis can hold either state below its rising trip,
depending on history. At this corner the boundary below which lockout holds
whatever the history is undetermined.

Provenance. The fifteen-point 2.00 V record is a harness record taken against a
dirty working tree at `6299c36`, the one record 0018 already cites, on
ngspice-46. It says of itself that it is "not citable as a clean-tree result".
Its DUT (`1d442503…`) and testbench (`f48e84d8…`) hashes both match the
committed files, so the circuit and the stimulus are pinned. What the dirty
tree leaves unpinned is how they were run. The manifest's hash, `71f75904…`,
matches no committed file (the committed `tb.json` is `62813d6f…`), and the
harness code is identified only by the dirty commit. The rail does not rest on
the manifest: the record measures it, 2 V at every point. Two later runs
reproduce the lock at one corner each. Both used ngspice-47, so they compare
with it at locked-or-released precision (`sim/README.md`, "Decision record:
simulator-version comparability"). The `ff_125c` control was taken on a clean
tree. The `tt_27c` envelope pins the same DUT bytes, `1d442503…`, in a
worker-verified closure, but it does not state whether the tree was clean, and
it declares no limits, so its `pass` means only that every solve completed. At
2.00 V the other thirteen corners rest on the dirty-tree record alone. The
3.20 V record is on `main` (PR #1246, merged). It supersedes
`20261221-202342-efc46870` in interpretation only: no simulation was re-run,
and its envelopes, measured values and grades are those of the superseded
record, taken on a clean tree at `efc46870` on ngspice-47.

**Standalone `uvlo` cell, not the assembled driver** (decision record 0018
Finding 1). Six corners have a falling trip below 3.3 V: `ff_125c` 2.2307,
`fs_125c` 2.4490, `ff_27c` 2.8487, `tt_125c` 3.0168, `fs_27c` 3.0599, `ff_-40c`
3.2605 V. Three have a rising trip below 3.3 V: `ff_125c` 2.5034, `fs_125c`
2.7571, `ff_27c` 3.1258 V. The worst-case-low falling trip, the quantity 0001
Decision 4 defined the window by, is 2.2307 V. At 3.30 V itself, the bound and
not below it, the Challenge #5 rail record
(`sim/gate-driver-core-drive-with-uvlo/records/20260826-013219-6299c36.md`,
`VDD_LOGIC` 2.97 V, dirty tree) reads `OUT` following `IN` at five of those
six, all but `ff_-40c`, and locked at the other ten.

**Not measured** in the assembled driver:

- at `ff_125c`, any settled hold between 2.00 V and 3.30 V except the one at
  3.20 V;
- at the other fourteen corners, any hold between 2.00 V and 3.30 V. Each
  has a fixed 2.00 V point and a 3.30 V point, both cited above;
- the assert point on a falling rail, at any corner;
- `OUT` at any rail below 2.00 V. Issue #1227's rail-history runs ramp up
  from 0 V, but with `IN` low, and save nothing before the settled hold at
  4.50 V or above;
- any extracted-netlist point below 3.3 V;
- any point below 3.3 V with `VDD_LOGIC` other than 3.30 V.

## Decision (proposed)

**The requirement stays. Its status changes from confirmed to not met.**

1. **Retained, unchanged.** Decision record 0001 Decision 4's window,
   "`VDD_DRV` < 3.3 V", remains the requirement: below 3.3 V the block locks
   out at every corner. This record does not narrow it.
2. **Status: not met, an open deviation.** One counterexample decides a
   universal claim. The deviation: at `ff_125c` the block is released at
   3.20 V, whether the rail arrived from 2.00 V or from 5.00 V. On the tested
   rising ramp it releases at 2.506 V, which is a crossing on that ramp and
   not a boundary below which lockout holds. The deviation stays open until a
   netlist meets both conditions under "What closes it": the three supply
   histories, and evidence that the pull-down acts at rails below 0.75 V, which
   those histories cannot show. Passing the three histories alone narrows the
   deviation to rails below 0.75 V and does not close it. It is not a bounded
   exception.
3. **Superseded.** On ratification the confirmation in each statement below
   is replaced, for the guaranteed-off claim only, by "not met: open
   deviation, see decision record 0033". The 2.00 V evidence is not
   withdrawn, and the amended §5 row keeps it: lockout at that one voltage at
   all fifteen points. It is dirty-tree evidence on ngspice-46, from a record
   that calls itself "not citable as a clean-tree result", with the DUT and
   testbench bytes pinned. Later runs reproduce it at two of the fifteen:
   `ff_125c`, on a clean tree, and `tt_27c`, with the DUT bytes pinned but the
   tree state not stated. What is withdrawn is the step from one voltage to a
   window.

   | Statement | Location |
   |---|---|
   | "Confirms decision record 0001's literal "`VDD_DRV` < 3.3 V" guaranteed-off claim with margin (down to 2.0 V, not just up to 3.3 V)" | decision record 0018, Finding 3, first bullet |
   | "**Guaranteed-off** (`VDD_DRV` < 3.3 V forces lockout at every corner) is **confirmed**, with margin (verified down to 2.0 V)" | decision record 0018, Decision |
   | "the guaranteed-off claim (`VDD_DRV` < 3.3 V forces lockout, verified with margin down to 2.0 V)" is "**confirmed**" | `spec/gate-driver.md` §5, UVLO row |

   The §5 row states response time and guaranteed-off in one sentence under one
   "are both **confirmed**". The amendment splits that sentence, so that the
   response-time confirmation (record 0018 Finding 4) is not withdrawn:
   "Response time (< 240 ns at every corner, target < 500 ns) is
   **confirmed**. The guaranteed-off claim (`VDD_DRV` < 3.3 V forces lockout)
   is **not met**: open deviation, see decision record 0033. At 3.20 V the
   block is released at `ff`/125 °C. Lockout is evidenced at 2.00 V at all 15
   process × temperature points, which is a characterization point and not a
   level to design to. UVLO alone does not guarantee the external switch off
   below 3.3 V."

   The same row's status cell counts one open finding: "**In scope,
   implemented and PVT-verified, with an open false-trip finding (decision
   record 0001 Decisions 4–5; measured and superseded in part by decision
   record 0018)**". Left alone, it would still say so above a body recording
   two. The amendment replaces it with: "**In scope, implemented and
   PVT-verified, with two open findings: a false trip (decision record 0018)
   and an unmet guaranteed-off window (decision record 0033). Decision record
   0001 Decisions 4–5 are superseded in part by decision record 0018**".

**Guidance for a board designer on a falling drive rail.** With `IN` high, the
assembled driver is evidenced to force `OUT` low at a tested bias point of
2.00 V, at every process × temperature point. That is a characterization point.
Do not design to 2.00 V as a guaranteed level. The fifteen-corner evidence is
the dirty-tree record cited above, "not citable as a clean-tree result"; later
runs reproduce the lock at two corners, `ff_125c` on a clean tree and `tt_27c`.
The point is a fixed rail, not a falling one. That a rail falling to 2.00 V
also ends locked out is an inference from the standalone falling trips, the
lowest of which is 2.2307 V; it has not been measured in the assembled driver.
Below 2.00 V nothing has been measured in the assembled driver. Between 2.00 V
and 3.3 V the driver is not guaranteed to hold the switch off: at `ff_125c` it
is released at 3.20 V whichever way the rail arrived, it releases at 2.506 V on
the tested rising ramp, and the standalone table puts five more corners'
falling trips below 3.3 V. A rail falling from above can stay released below
2.506 V; the standalone falling trip at that corner is 2.2307 V.

The "under 240 ns" response time (record 0018 Finding 4) is not a delay to
expect on a board's own falling rail. It was measured on the standalone cell,
from `VDD_DRV` crossing the corner's falling trip to `OUT` reaching 0.5 V, with
the rail stepped from 6.0 V to 1.8 V in 1 ns and `OUT` loaded by 6 fF and a
100 kΩ pull-up. The assembled driver, a 1 nF gate load and a slower rail are
each outside that measurement.

If the switch must be off below 3.3 V, do not rely on UVLO alone: drive `IN`
low or disable the switch by another path. `IN` low is measured to bring `OUT`
low on a released block at 3.30 V (the Challenge #5 rail record above), not
below it. This is what today's evidence supports, not the requirement, and it
changes if the deviation closes.

**What closes it.** The adopted netlist, assembled driver, holding `OUT` low
over the whole retained window, from 0 V up to the 3.3 V bound, at all fifteen
corners and at `VDD_LOGIC` of 2.97, 3.30 and 3.63 V, with `IN` held high at
that `VDD_LOGIC`. Two conditions have to be met: the three supply histories
below, and evidence of the pull-down at rails below 0.75 V, set out after them.
The logic rail is an axis because 0001 Decision 1 specifies that range, 0001
asks for Decisions 4 and 5 to be verified over ±10 % supply, and `OUT` also
depends on the level shifter, which `VDD_LOGIC` powers. "Locked" is lockout
node ≥ 1.5 V and `OUT` ≤ 0.5 V; "released" is lockout node ≤ 1.5 V and `OUT` ≥
4.5 V at a 5.00 V rail. These are the limits of the two committed requests.

- **Rising, 2.00 V to 3.30 V.** Locked at the settled 2.00 V start, no release
  crossing on the ramp, locked at the 3.30 V hold.
- **Falling, 5.00 V to 3.30 V.** Released at the settled 5.00 V start. During
  the descent the lockout node rises through 1.5 V at a measured `VDD_DRV` of
  3.30 V or more; a missing crossing fails. Locked at the 3.30 V hold. The
  hold alone is not enough: a clamp already asserted at 5.00 V would meet it
  without showing a falling trip. Today's netlist can start that way. At
  `ss_-40c` and `VDD_LOGIC` 3.30 V, `OUT` at 5.00 V reads 0.2867 V if the rail
  came up from 0 V and 5.0000 V if it came down from 6.0 V
  (`sim/gate-driver-core-drive-with-uvlo/klt/rail-history/README.md`,
  "Schematic grid: state"). A run that starts locked is invalid, not a pass;
  repeat it with the rail brought to 5.00 V from 6.0 V.
- **Dead start, 0 V to 3.30 V and back to 0 V.** Every drive-domain node starts
  discharged, the ramps are 1 V/ms, and a 100 kΩ resistor runs from `VDD_DRV`
  to `OUT` beside the 1 nF load. `OUT` ≤ 0.5 V at every sample. This leg is
  graded on `OUT` alone. On a ramp this slow the lockout node, the output of an
  inverter supplied from `VDD_DRV`, does not rise above the rail, so it cannot
  reach 1.5 V while the rail is below 1.5 V. That holds for the quasi-static
  ramp only: §5 records other nodes in this block that pass their rails on fast
  edges.

The resistor separates the active pull-down that 0001 Decision 5 requires from
a floating output. Without it, a discharged 1 nF load holds a high-impedance
`OUT` near 0 V and the leg passes. The standalone `uvlo` benches use the same
100 kΩ pull-up (`sim/uvlo-trip-verification/testbench/uvlo_trip_tb.spice`).
With 1 nF its time constant is 100 µs, so the ramp has to be slow. By
calculation, not simulation, a floating `OUT` trails a 1 V/ms ramp by 0.1 V;
at the first two legs' 0.3 V/µs it would reach only 0.17 V by 3.30 V and pass.
A control run, the same ramp, resistor and load with the block's `OUT`
disconnected, has to exceed 0.5 V by a 0.75 V rail on the way up. If it does
not, the leg is inconclusive. Where the block's own pull-up conducts, `IN`
high also tests that the clamp dominates it.

The dead-start leg shows an active pull-down only at rails of 0.75 V and above.
By the same calculation, a floating `OUT` passes 0.5 V from a 0.60 V rail on the
rising ramp, but on the falling ramp only if the clamp lets go at 0.71 V or
higher. Above 0.75 V it has a resolution: a pull-down lost over less than about
0.14 V of rail near 0.75 V, or 0.02 V near 3 V, recovers before `OUT` reaches
0.5 V and is not seen.

**Below 0.75 V the deviation stays open after all three legs pass.** There the
dead-start leg shows `OUT` ≤ 0.5 V and nothing about what holds it. By
calculation, a pull-down that stops working below a 0.40 V rail still passes,
with `OUT` peaking at 0.30 V. The control run does not catch that: it has no
pull-down at any rail, so it shows that the stimulus lifts a floating `OUT` by
0.75 V, not that the leg notices a pull-down lost only at a lower rail. What
then remains is an unverified interval, not a measured miss. §5 is amended to
say that and does not return to "confirmed". Closing the interval takes a
measurement of the pull-down itself, at rails from 0 V to 0.75 V and over the
same corners and logic rails, that meets three conditions:

- `OUT` is pulled up from a source that does not collapse with `VDD_DRV`.
- The negative control is the same block with the UVLO clamp `XMPD` held off
  and everything else connected. At every rail point credited with a pass, that
  control has to fail the same limit. Where it does not, the point is
  inconclusive and the interval stays open there. Disconnecting `OUT` is not a
  substitute: the output stage's pull-up `XMP6` has its body at `VDD_DRV`, so
  its drain junction holds a connected but undriven `OUT` near a low rail.
- The limit is on the current the pull-down sinks to `GND_DRV`. Current that
  leaves `OUT` through `XMP6` into `VDD_DRV` does not count. For the same
  reason, `OUT` ≤ 0.5 V alone may not separate the two cases.

No such limit exists yet. 0001 Decision 5 asks for "a low-impedance pull-down
dominant over the normal output stage" and gives no number, so the limit is its
own spec decision, taken before the run. The interval may prove hard to close.
The window has no lower bound, and the divider, the `Vt` reference and the
comparator, all supplied from `VDD_DRV`, lose bias as the rail falls; what
`OUT` does then with `IN` high has not been measured. A netlist that fails at a
low rail raises the lower-bound question under "Alternatives considered". It is
not a reason to weaken the stimulus.

The request
`sim/gate-driver-core-uvlo-guaranteed-off/klt/request-guaranteed-off-below-window.json`
supplies the testbench, ramp rate and hold limits for the first two legs.
Passing it as written does not close the deviation. It holds at 3.20 V, not
3.30 V. It runs one corner, with `VDD_LOGIC` and `IN` fixed at 3.3 V. It
records the start state without a limit and accepts a missing `assert_v`. It
has no dead-start case and no measurement of the pull-down below 0.75 V. Each
of these has to change.

## Alternatives considered

- **Narrow the window to 2.00 V** — not proposed. It relaxes a ratified
  safety requirement to fit a measured miss, which an agent does not do
  (`CLAUDE.md`), and the full-block evidence is one voltage, not a window.
  The operator may take it. It should then be stated as "below the measured
  falling assert point" from a fifteen-corner falling-rail run on the
  assembled driver (5.00 → 1.50 V at 0.3 V/µs, `IN` high, with the
  `VDD_LOGIC` levels and start-state check of the falling leg above), not
  from the standalone 2.2307 V.
- **Restate the window per corner** — rejected. A board has no corner pin;
  the designer cannot know which row applies, so a per-corner table is a
  characterization, not a guarantee. Below 3.3 V it would also rest on
  standalone thresholds alone.
- **State the guarantee against the part's own release level** — not
  proposed. `2AMLogic/sky130-gate-driver`'s target spec
  (`spec/target-spec.md` at `e99c991b`, itself `Status: proposed`) writes the
  analogous row that way: "`OUT` < 0.2 V while `VDDH` is below the release
  level" (UVL.5), with hysteresis capped "so that `V_UVLO,F` ≥ 3.25 V"
  (UVL.2). That form gives a board designer a rail voltage only through the
  bound on the threshold, and the threshold bound is what this block misses:
  its falling trips measure 2.2307–4.7370 V, standalone. Against those the
  relative form guarantees nothing above 2.2307 V, which is the narrowing
  declined above, on standalone evidence. The absolute form is also the
  ratified one (0001 Decision 4). A reference revision with a bounded falling
  trip can take the relative form as its target; that is its own spec
  decision.
- **Bound the window below** — not proposed. 0001 Decision 4 gives the window
  no lower bound, and adding one narrows it. No assembled-driver point below
  2.00 V exists to set one from. The dead-start leg under "What closes it" can
  support one down to 0.75 V and no lower; below that it takes the pull-down
  measurement described there. The operator may then take a bound.
- **Keep "confirmed" and read 3.20 V as within tolerance** — rejected: it is
  100 mV under the bound and the block is fully released with `OUT` at the
  rail, the state the requirement forbids.
- **Block on more measurement before deciding** — not needed for this
  disposition. One counterexample settles the universal claim, and the status
  correction does not depend on the other fourteen corners. #1227's
  rail-history runs record only the settled nominal grid, 4.50–5.50 V, so
  they add nothing below 3.3 V.

## Consequences

- Nothing changes while this is `proposed`. To ratify, the operator flips
  this record's Status and amends `spec/gate-driver.md` §5's UVLO row, its
  status cell included, as worded in Decision item 3.
  Records 0001 and 0018 are not rewritten (record 0020's precedent); that
  row is where a reader learns they are superseded in part.
- The retained 3.3 V window, down to 0 V, is an acceptance criterion for any
  UVLO reference revision, beside 0018's trip ranges and false trip. A revision
  that passes the three supply histories still carries the interval below
  0.75 V as open. Record 0024's `Vbe`/`dVbe` candidate puts every corner's
  falling trip at 3.550–3.641 V, standalone; it is not adopted and has not been
  measured in the assembled block below 3.3 V.
- No T1 grade changes. Item 5's `uvlo` row grades the window's 3.3 V edge
  through the standalone trip bounds, which already fail at 11 of 15 corners,
  the six above among them.
- `docs/chipalooza/challenge-5-proposal.md` §4's guaranteed-off row reads
  "UNMET as a universal window" on `main` since PR #1246, and its §6 item 6
  leaves the 3.3 V bound to a spec decision. This record is that decision and
  keeps the bound, so the row's verdict stands.
- Bad consequence: a board designed against "confirmed down to 2.0 V" was
  told `OUT` is held low from 3.3 V down. At hot/fast corners it is not. At
  `ff_125c` the block is released at 3.20 V. 2.506 V is its release point on
  the tested rising ramp, not an assert point and not a level below which
  `OUT` is held low. Its assert point on a falling rail is unmeasured in the
  assembled driver (standalone falling trip: 2.2307 V).
- The points listed under "Not measured" stay unmeasured. This record orders
  no run for them now; "What closes it" sets what a run has to cover to close
  the deviation.
