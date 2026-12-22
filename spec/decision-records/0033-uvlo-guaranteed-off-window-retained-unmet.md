# 0033: UVLO guaranteed-off window — the 3.3 V requirement is retained and recorded as unmet; `OUT` is evidenced forced low only at 2.00 V

- **Status**: proposed
- **Date**: 2026-12-21
- **Decided by**: Builder agent, issue #1257 (draft — **awaiting operator
  ratification**)
- **Supersedes**, on ratification: decision record 0018's confirmation of the
  guaranteed-off window (Finding 3, first bullet, and the guaranteed-off line
  of its Decision section) and the matching clause of `spec/gate-driver.md`
  §5's UVLO row. **Retains** decision record 0001 Decision 4's requirement,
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
| 2.00 V | `ff_125c` | 2.00 → 2.00 V, held, read at 59 µs | 1.99999813 V, locked | 0.12680528 V |
| **3.20 V** | **`ff_125c`** | **2.00 → 3.20 V**, 0.3 V/µs ramp | **4.6e-08 V, released** | **3.19999757 V** |
| **3.20 V** | **`ff_125c`** | **5.00 → 3.20 V**, same ramp | **4.6e-08 V, released** | **3.19999757 V** |

Records: `sim/gate-driver-core-drive-with-uvlo/records/20260826-013206-6299c36.md`
(first row) and
`sim/gate-driver-core-uvlo-guaranteed-off/records/20261221-202342-efc46870.md`
(other three). On the rising ramp the lockout node falls through 1.5 V at
`VDD_DRV` = 2.506 V; no assert crossing occurs between 5.00 V and 3.20 V.
Both approaches end in the same state 0.69 V above that release point,
outside the 0.27 V hysteresis band, so the released state does not depend on
how the rail arrived.

Provenance. The fifteen-point 2.00 V record is a harness record taken against
a dirty working tree at `6299c36`, the one record 0018 already cites, on
ngspice-46. The clean-tree control reproduces it at `ff_125c` only, on
ngspice-47, so the two compare at locked-or-released precision (`sim/README.md`,
"Decision record: simulator-version comparability"). The 3.20 V record is
clean-tree at `efc46870` on PR #1246's branch, open at drafting; it is
evidence on `main` only once that PR lands.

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

**Not measured**: the assembled driver at any voltage between 2.00 V and
3.20 V; below 3.3 V at the other fourteen corners; its assert point on a
falling rail, at any corner; any point below 2.00 V; any extracted-netlist
point below 3.3 V; `VDD_LOGIC` other than 3.30 V at 3.20 V.

## Decision (proposed)

**The requirement stays. Its status changes from confirmed to not met.**

1. **Retained, unchanged.** Decision record 0001 Decision 4's window,
   "`VDD_DRV` < 3.3 V", remains the requirement: below 3.3 V the block locks
   out at every corner. This record does not narrow it.
2. **Status: not met, an open deviation.** One counterexample decides a
   universal claim. The deviation: at `ff_125c` the block is released at
   3.20 V and, on a rising rail, from 2.506 V. It stays open until a netlist
   passes the check under "What closes it". It is not a bounded exception.
3. **Superseded.** On ratification the confirmation in each statement below
   is replaced, for the guaranteed-off claim only, by "not met: open
   deviation, see decision record 0033". The 2.00 V evidence itself stands,
   lockout at that one voltage at all fifteen points. What is withdrawn is the
   step from one voltage to a window.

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

**Guidance for a board designer on a falling drive rail.** With `IN` high,
the assembled driver is evidenced to force `OUT` low at a tested bias point of
2.00 V, at every process × temperature point. That point is a fixed rail, not
a falling one. That a rail falling to 2.00 V also ends locked out is an
inference from the standalone falling trips, the lowest of which is 2.2307 V;
it has not been measured in the assembled driver. Between 2.00 V and 3.3 V the
driver is not guaranteed to hold the switch off: at `ff_125c` it follows `IN`
from 2.506 V on a rising rail, and the standalone table puts five more corners'
falling trips below 3.3 V. Once the rail falls through a corner's assert point
the clamp engages in under 240 ns (record 0018 Finding 4, standalone). If the
switch must be off below 3.3 V, do not rely on UVLO alone: drive `IN` low or
disable it by another path. This is what today's evidence supports, not the
requirement, and it changes if the deviation closes.

**What closes it.** The adopted netlist, assembled driver, locked out up to the
3.3 V bound at all fifteen corners, on both supply histories: a ramp from
2.00 V up to 3.30 V and a ramp from 5.00 V down to 3.30 V, `VDD_LOGIC` 3.30 V,
`IN` high. In both, lockout node ≥ 1.5 V and `OUT` ≤ 0.5 V at the 3.30 V hold;
on the rising ramp no release crossing occurs on the way. The falling ramp
shows a falling trip of at least 3.3 V; the rising ramp shows that the block
is not released below it. The request
`sim/gate-driver-core-uvlo-guaranteed-off/klt/request-guaranteed-off-below-window.json`
supplies the testbench, ramp rate and limits, but it holds at 3.20 V, so
passing it as written does not close the deviation: its hold level has to move
to 3.30 V and its corners to all fifteen.

## Alternatives considered

- **Narrow the window to 2.00 V** — not proposed. It relaxes a ratified
  safety requirement to fit a measured miss, which an agent does not do
  (`CLAUDE.md`), and the full-block evidence is one voltage, not a window.
  The operator may take it. It should then be stated as "below the measured
  falling assert point" from a fifteen-corner falling-rail run on the
  assembled driver (5.00 → 1.50 V at 0.3 V/µs, `IN` high), not from the
  standalone 2.2307 V.
- **Restate the window per corner** — rejected. A board has no corner pin;
  the designer cannot know which row applies, so a per-corner table is a
  characterization, not a guarantee. Below 3.3 V it would also rest on
  standalone thresholds alone.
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
  this record's Status and amends `spec/gate-driver.md` §5's UVLO row.
  Records 0001 and 0018 are not rewritten (record 0020's precedent); that
  row is where a reader learns they are superseded in part.
- Ratify after PR #1246 lands. The 3.20 V record and the request named under
  "What closes it" are on that PR's branch, not yet on `main`.
- The retained 3.3 V window is an acceptance criterion for any UVLO reference
  revision, beside 0018's trip ranges and false trip. Record 0024's
  `Vbe`/`dVbe` candidate puts every corner's falling trip at 3.550–3.641 V,
  standalone; it is not adopted and has not been measured in the assembled
  block below 3.3 V.
- No T1 grade changes. Item 5's `uvlo` row grades the window's 3.3 V edge
  through the standalone trip bounds, which already fail at 11 of 15 corners,
  the six above among them.
- `docs/chipalooza/challenge-5-proposal.md` §4's guaranteed-off row reads
  "MET, with margin" on `main`. PR #1246 restates it as unmet as a universal
  window and defers the bound to this record.
- Bad consequence: a board designed against "confirmed down to 2.0 V" was
  told `OUT` is held low from 3.3 V down. At hot/fast corners that holds only
  below the corner's assert point, which is 2.506 V at `ff_125c` on a rising
  rail and is unmeasured on a falling one (standalone: 2.2307 V).
- The band between 2.00 V and 3.20 V, and the other fourteen corners below
  3.3 V, stay unmeasured. This record names no missing point as required; a
  specific one needs its own scope.
