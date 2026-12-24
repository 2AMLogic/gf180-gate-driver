# 0033: UVLO guaranteed-off window — the 3.3 V requirement is retained and recorded as unmet; `OUT` is evidenced forced low only at 2.00 V

- **Status**: proposed
- **Date**: 2026-12-21 (revised 2026-12-23, before ratification)
- **Decided by**: Builder agent, issue #1257 (draft — **awaiting operator
  ratification**)
- **Supersedes**, on ratification: decision record 0018's confirmation of the
  guaranteed-off window (Finding 3, first bullet, and the guaranteed-off line
  of its Decision section) and the matching clause of `spec/gate-driver.md`
  §5's UVLO row, whose status cell is amended to name this deviation.
  **Retains** decision record 0001 Decision 4's requirement,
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
| 2.00 V | `tt_27c` | fixed rail, `IN` high for 5 µs, read at the DC operating point and averaged over 4–5 µs | 2.0000 V, locked | 0.094409 V at both |
| 2.00 V | `ff_125c` | 2.00 → 2.00 V, held, read at 59 µs | 1.99999813 V, locked | 0.12680528 V |
| **3.20 V** | **`ff_125c`** | **2.00 → 3.20 V**, 0.3 V/µs ramp | **4.6e-08 V, released** | **3.19999757 V** |
| **3.20 V** | **`ff_125c`** | **5.00 → 3.20 V**, same ramp | **4.6e-08 V, released** | **3.19999757 V** |

Records: `sim/gate-driver-core-drive-with-uvlo/records/20260826-013206-6299c36.md`
(first row); the issue #1208 drive-rail current measurement (second row),
`design/gate-driver-characterization.md` § "Drive-rail current while the UVLO
clamp is asserted", envelope
`sim/gate-driver-core-drive-with-uvlo/klt/envelopes/20261221-be7c8258-klt-sim-lockout-hold-tt-room.json`;
and
`sim/gate-driver-core-uvlo-guaranteed-off/records/20261222-025859-274de936.md`
(last three). On the tested rising ramp the lockout node falls through 1.5 V
at `VDD_DRV` = 2.506 V; no assert crossing occurs between 5.00 V and 3.20 V.
Both approaches end in the same state 0.69 V above that release point,
outside the standalone 0.27 V hysteresis band, so the released state does not
depend on how the rail arrived. The 2.506 V crossing is where the clamp
released on that ramp. It is not a level below which lockout is guaranteed: a
comparator with hysteresis can hold either state below its rising trip,
depending on history. At this corner the boundary below which lockout holds
whatever the history is undetermined.

Provenance. The fifteen-point 2.00 V record is a harness record taken against
a dirty working tree at `6299c36`, the one record 0018 already cites, on
ngspice-46. It says of itself that it is "not citable as a clean-tree
result". Two ngspice-47 runs reproduce the lock at 2.00 V, at one corner
each. The `ff_125c` control is a clean-tree record. The `tt_27c` point is a
`klt sim` envelope from the issue #1208 measurement: its worker-verified
netlist closure pins the same DUT bytes (sha256 `1d442503…`) and its
generator ran at `be7c8258`. It carries no clean-tree statement, and it
declares no limit, so its locked state is read from the values and not from a
grade. Both compare with the ngspice-46 grid at locked-or-released precision
(`sim/README.md`, "Decision record: simulator-version comparability"). The
other thirteen corners have the dirty-tree record alone at 2.00 V. The 3.20 V
record is on `main`
(PR #1246, merged). It supersedes `20261221-202342-efc46870` in
interpretation only: no simulation was re-run, and its envelopes, measured
values and grades are those of the superseded record, taken on a clean tree
at `efc46870` on ngspice-47.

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

**Not measured**: a settled hold of the assembled driver between 2.00 V and
3.20 V at `ff_125c`; any hold above 2.00 V and below 3.3 V at the other
fourteen corners, each of which has the fixed 2.00 V point above; its assert
point on a falling rail, at any corner; any point below 2.00 V; any
extracted-netlist point below 3.3 V; `VDD_LOGIC` other than 3.30 V at any
hold below 3.3 V.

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
   netlist passes the check under "What closes it". It is not a bounded
   exception.
3. **Superseded.** On ratification the confirmation in each statement below
   is replaced, for the guaranteed-off claim only, by "not met: open
   deviation, see decision record 0033". The 2.00 V evidence is not
   withdrawn: lockout at that one voltage at all fifteen points. It is
   dirty-tree evidence on ngspice-46, from a record that calls itself "not
   citable as a clean-tree result". ngspice-47 runs that pin the same DUT by
   hash reproduce it at two of the fifteen, `ff_125c` and `tt_27c`. What is
   withdrawn is the step from one voltage to a window.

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
   is **not met**: open deviation, see decision record 0033."

   The same row's status cell is what a reader scans first, and it names one
   open finding: "**In scope, implemented and PVT-verified, with an open
   false-trip finding (decision record 0001 Decisions 4–5; measured and
   superseded in part by decision record 0018)**". After this record there
   are two. The amendment replaces the cell with: "**In scope, implemented
   and PVT-verified, with two open findings: the false trip (decision record
   0018) and the unmet guaranteed-off window (decision record 0033)
   (decision record 0001 Decisions 4–5; measured and superseded in part by
   decision records 0018 and 0033)**".

**Guidance for a board designer on a falling drive rail.** With `IN` high,
the assembled driver is evidenced to force `OUT` low at a tested bias point of
2.00 V, at every process × temperature point. That evidence is the dirty-tree
record cited above, "not citable as a clean-tree result"; ngspice-47 runs
that pin the same DUT by hash reproduce the lock at 2.00 V at `ff_125c` and
`tt_27c` only. The point is a fixed rail, not a falling one, and it is not a
level to design a board against. That a rail falling to 2.00 V also ends
locked out is an
inference from the standalone falling trips, the lowest of which is 2.2307 V;
it has not been measured in the assembled driver. Below 2.00 V nothing has
been measured in the assembled driver. Between 2.00 V and 3.3 V the driver is
not guaranteed to hold the switch off: at `ff_125c` it is released at 3.20 V
whichever way the rail arrived, it releases at 2.506 V on the tested rising
ramp, and the standalone table puts five more corners' falling trips below
3.3 V. A rail falling from above can stay released below 2.506 V; the
standalone falling trip at that corner is 2.2307 V. Once the rail falls
through a corner's assert point the clamp engages in under 240 ns (record
0018 Finding 4, standalone). If the switch must be off below 3.3 V, do not
rely on UVLO alone: drive `IN` low or disable it by another path. This is
what today's evidence supports, not the requirement, and it changes if the
deviation closes.

**What closes it.** The adopted netlist, assembled driver, holding `OUT` low
over the whole retained window, from 0 V up to the 3.3 V bound, at all fifteen
corners and at each of `VDD_LOGIC` 2.97, 3.30 and 3.63 V, with `IN` high at
that logic rail: forty-five points. 0001 Decision 1 gives `VDD_LOGIC` that
range, and 0001's "Status of the numbers" asks for ±10 % supply verification
of Decisions 4 and 5. The `uvlo` cell is supplied from `VDD_DRV` alone, but
the check grades `OUT`, and the level shifter that drives the output stage is
supplied from both rails. No committed hold below 3.3 V was taken at a logic
supply other than 3.30 V, so nothing bounds the two endpoints. Each point
takes three supply histories:

- A ramp from 2.00 V up to 3.30 V. It starts locked, graded at 2.00 V before
  the ramp: lockout node ≥ 1.5 V and `OUT` ≤ 0.5 V. No release crossing
  occurs on the way, and the same two limits hold at the 3.30 V hold. This
  shows that a rising rail does not release the block below the bound.
- A ramp from 5.00 V down to 3.30 V. It starts released, graded at 5.00 V
  before the ramp: lockout node below 1.5 V and `OUT` within 0.5 V of the
  rail. The lockout node then rises through 1.5 V during the descent, at
  `VDD_DRV` ≥ 3.30 V, and the crossing is a measured value with that limit on
  it. At the 3.30 V hold, lockout node ≥ 1.5 V and `OUT` ≤ 0.5 V. This shows
  a falling trip of at least 3.3 V. A run with no crossing fails: a clamp
  already asserted at 5.00 V meets the hold limits without showing any
  falling trip. That start exists today. At `ss`, −40 °C, 3.30 / 5.00 V the
  schematic reads `OUT` 5.0000 V on a flat rail and arriving from 6.0 V, and
  0.2867 V arriving from 0 V
  (`sim/gate-driver-core-drive-with-uvlo/klt/rail-history/README.md`). A
  corner that is not released at 5.00 V needs a start level at which it is,
  stated in the request. If no level up to the 6 V stretch rail releases it,
  this leg cannot pass there and that corner needs its own disposition.
- A dead start: the rail at 0 V with every internal node discharged, a ramp up
  to 3.30 V, then a ramp back down to 0 V, with a pull-up stimulus on `OUT`
  throughout: a resistor from `OUT` to a source that does not depend on
  `VDD_DRV`. `OUT` ≤ 0.5 V at every sample. The stimulus is what separates a
  held output from an undriven one. 0001 Decision 5 requires `OUT` "forced
  low (actively, through a low-impedance pull-down dominant over the normal
  output stage)". Without a stimulus the 1 nF load starts discharged and
  stays at 0 V whether the pull-down conducts or the output is high
  impedance, so both pass. With one, an undriven output charges toward the
  stimulus source and fails. The leg needs two checks of its own. A control
  run of the same deck with the DUT disconnected from `OUT` has to exceed
  0.5 V within one sample interval, so the stimulus is shown able to fail the
  limit. And the stimulus current has to be shown returning through the
  block's pull-down to `GND_DRV`: with `OUT` above a collapsed rail, the
  output stage's pull-up (`XMP6`, drain on `OUT`, body on `VDD_DRV`) can
  carry it into the `VDD_DRV` source instead, which is not a pull-down. That
  path is read from the netlist, not simulated. The request states the
  resistor and source values. 0001 Decision 5 gives the pull-down no
  impedance figure, so this record sets none, and the closing record states
  the stimulus current its result holds for. This leg is graded on `OUT` and
  that current path, not on the lockout node: the lockout node cannot exceed
  the rail, so it cannot reach its 1.5 V level while the rail is below 1.5 V.
  The window has no lower bound, and the two ramps above say nothing below
  2.00 V. There the divider, the `Vt` reference and the comparator, all
  supplied from `VDD_DRV`, lose bias as the rail falls; what `OUT` does then
  has not been simulated. The pull-down device's gate is that same lockout
  node, so with the rail near 0 V it has no gate drive. That predicts a floor
  below which `OUT` is not held; no simulation has tested the prediction. If
  the leg finds one, the deviation does not close over the window as
  written, and a lower bound is the operator's to take (Alternatives).

The request
`sim/gate-driver-core-uvlo-guaranteed-off/klt/request-guaranteed-off-below-window.json`
supplies the testbench, ramp rate and hold limits for the first two ramps,
but passing it as written does not close the deviation. It holds at 3.20 V,
at one corner and one logic supply: the hold has to move to 3.30 V, the
corners to all fifteen and `VDD_LOGIC` to the three levels. It records the
start state without a limit and lets the assert crossing go unmeasured
(`assert_v`, `on_unreached: null`): both have to be graded. It has no
dead-start case and no stimulus on `OUT`; that leg has to be added.

## Alternatives considered

- **Narrow the window to 2.00 V** — not proposed. It relaxes a ratified
  safety requirement to fit a measured miss, which an agent does not do
  (`CLAUDE.md`), and the full-block evidence is one voltage, not a window.
  The operator may take it. It should then be stated as "below the measured
  falling assert point" from a fifteen-corner falling-rail run on the
  assembled driver (5.00 → 1.50 V at 0.3 V/µs, `IN` high, at the three
  `VDD_LOGIC` levels and from a graded released start, as under "What closes
  it"), not from the standalone 2.2307 V.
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
  2.00 V exists to set one from. The dead-start leg under "What closes it" is
  the measurement that would supply one; the operator may then take a bound.
- **Keep "confirmed" and read 3.20 V as within tolerance** — rejected: it is
  100 mV under the bound and the block is fully released with `OUT` at the
  rail, the state the requirement forbids.
- **Block on more measurement before deciding** — not needed for this
  disposition. One counterexample settles the universal claim, and the status
  correction does not depend on the other fourteen corners. #1227's
  rail-history runs stay at the nominal grid, 4.50–5.50 V, and do not reach
  below 3.3 V.

## Consequences

- Nothing changes while this is `proposed`. To ratify, the operator flips
  this record's Status and amends `spec/gate-driver.md` §5's UVLO row, both
  its status cell and its rationale sentence, as Decision item 3 gives them.
  Records 0001 and 0018 are not rewritten (record 0020's precedent); that
  row is where a reader learns they are superseded in part.
- The retained 3.3 V window is an acceptance criterion for any UVLO reference
  revision, beside 0018's trip ranges and false trip. Record 0024's
  `Vbe`/`dVbe` candidate puts every corner's falling trip at 3.550–3.641 V,
  standalone; it is not adopted and has not been measured in the assembled
  block below 3.3 V.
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
- Settled holds between 2.00 V and 3.20 V at `ff_125c`, holds above 2.00 V
  and below 3.3 V at the other fourteen corners, and every point below 2.00 V
  stay unmeasured. Each of the fourteen has its fixed 2.00 V point. This
  record names no missing point as required; a specific one needs its own
  scope.
