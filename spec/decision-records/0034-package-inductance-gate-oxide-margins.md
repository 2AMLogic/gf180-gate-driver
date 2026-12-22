# 0034: Package inductance on the supply, ground and output pins exceeds the thick-oxide ceiling and `inb`'s bound at nominal rail points — measured, responses laid out, none adopted

- **Status**: proposed
- **Date**: 2026-12-21
- **Decided by**: Builder agent, issue #1224 (draft — **awaiting operator ratification**)
- **Extends**: decision record 0001 Decision 1 (the two-pin ground split, here
  quantified), 0013 / 0014 / 0015 (the exception bounds, here measured with a
  package) and 0018 / 0020 / 0022 (the UVLO-locked corners, here seen with a
  package). **Amends none of them, relaxes no bound in `spec/gate-driver.md`,
  adopts no design change and changes no sign-off grade.** Every number below is
  a measurement of the block as it stands, behind a package model the block was
  never simulated with before.

## Context

Every committed simulation of the driver feeds it from ideal rails, and three
ratified claims rest on that: the output-stage analysis argues no node can
leave the range of its driving sources because the network has "no inductance"
and tabulates +1.00 V / +0.50 V of margin to the 6.0 V ceiling at the 5.0 V and
5.5 V rail points (`design/output-stage-sizing.md` §4); `spec/gate-driver.md`
§5 scopes Exceptions 2 and 3 to the 6 V stretch rail; and decision record 0001
Decision 1 splits `GND_LOGIC` from `GND_DRV` to keep ground bounce off the
input reference, calling the board tie "a verification-testbench requirement".
The block switches ~1 A in a few nanoseconds and will first be measured
packaged, on a daughterboard (`docs/chipalooza/challenge-5-proposal.md` §5).

Issue #1224 measured it. Evidence:
`sim/gate-driver-package-inductance/records/20261221-201505-d32df1d.md` — the
assembled schematic block (UVLO instantiated, 1 nF load), a series R + L on
each of the five supply, ground and output pins between ideal board-side
sources and the die, no decoupling, 420 `klt sim` units on the batch fleet
(nominal grid and 6 V stretch grid, each crossed with four package rows, plus
the nominal grid again with one shared ground pin). The package rows are a
bracket, not a cited package — the brief names no package class — of 0, 1, 2
and 5 nH per pin at 50 mΩ per nH: about 1, 2 and 5 mm of bond wire. The
zero-inductance control reproduces the committed item-5 envelopes at every
shared row (timing within 0.09 %, currents within 1 %) and the committed
exception figures at the stretch rail; the one differing point
(`ss_-40c_vlogic3p30v-vdrv5p00v`, locked here, released in October) is the
open false-trip band of decision record 0018, and the record explains it.

## Measurement

Split grounds, nominal rail points, corners where the block switches
(`IN_DRV` is the level shifter's output and the worst thick-oxide gate node;
`inb` is the pre-driver inverter output and the thin-oxide node decision record
0015 bounds):

| Package, per pin | 4.50 V rail: `IN_DRV` worst | 5.00 V rail: `IN_DRV` worst | 5.50 V rail: `IN_DRV` worst | `inb` above `VDD_LOGIC`, worst (bound 40 mV) | on-die rail, min / max |
|---|---|---|---|---|---|
| 0 (control) | 4.532 V (+1.468) | 5.022 V (+0.978) | 5.517 V (+0.483) | 19.0 mV | 4.5 / 4.5 – 5.5 / 5.5 V |
| 1 nH | 5.073 V (+0.927) | 5.681 V (+0.319) | **6.258 V (−0.258)**, 5 of 15 points over 6.0 V | **73.8 mV**, 16 of 42 points over | 2.38 / 6.26 V |
| 2 nH | 5.428 V (+0.572) | **6.070 V (−0.070)**, 2 of 14 over | **6.709 V (−0.709)**, 11 of 15 over | **73.2 mV**, 32 of 41 over | 2.04 / 6.71 V |
| 5 nH | 5.850 V (+0.150) | **6.520 V (−0.520)**, 8 of 15 over | **7.237 V (−1.237)**, 15 of 15 over | **146.4 mV**, 39 of 42 over | 1.68 / 7.24 V |

Worst cases at 1 nH are at `ff_-40c_vlogic3p63v-vdrv5p50v` (`IN_DRV`, `inb`)
and `ff_-40c_vlogic2p97v-vdrv4p50v` / `ff_4.5 V` (rail minimum). Four more
facts the same record carries:

- **`inb`'s bound is exceeded at every rail point**, not only at the
  `vlogic3p63v` corner Exception 1 is scoped to: 48 mV at the 4.50 V rail and
  62 mV at 5.00 V at 1 nH, against ≤ 19 mV at the control. Against die ground
  `inb` reaches 3.7212 V, 91 mV over the 3.63 V thin-oxide ceiling.
- **`OUT` swings beyond both die rails** — 0.88 V above `VDD_DRV` and 0.86 V
  below `GND_DRV` at 1 nH, for 4.7 ns and 4.6 ns — enough to forward-bias the
  output devices' drain junctions; the control stays within 6 mV. The **die pin
  rings** through its half-rail level up to 9 times per edge while the
  **board-side load switches exactly once per edge** at every corner and row.
- **One shared ground pin puts a thin-oxide gate a volt over its ceiling.**
  With both die grounds on one package pin, `GND_LOGIC` carries the 1 A return
  and bounces to −0.85 … −1.28 V against the board ground `IN` is referenced
  to; the input inverter's gate-to-source voltage reaches 4.672 V at
  `tt_-40c_vlogic3p63v-vdrv5p50v` at 1 nH (over 3.63 V at 42 of 43 corners)
  against 3.760 V with the split. The drive side is unchanged either way:
  **decision record 0001 Decision 1's split is worth ~0.8–1.1 V of thin-oxide
  margin.**
- **The UVLO-locked corners ring the on-die rail to 13–15 V.** At the locked
  low-line corners the output stage and the UVLO pulldown draw a sustained
  ~1.1 A contention current (the DC form of decision record 0020's artifact;
  the ideal-rail benches measure load current, not supply current). With
  package inductance the `IN` falling edge interrupts it and the on-die rail
  spans 0.7 – 12.95 V at 1 nH, up to 15.5 V at 2–5 nH, the taper nodes `n1` /
  `n3` / `n5` reaching 12.4 – 14.8 V. This is the pessimistic edge of a model
  with no decoupling and no clamp structures, and the bench plan's step 4
  sweeps `VDD_DRV` through these corners with `IN` held high.

What the package does **not** do, in the same record: it never asserts lockout
on a corner that is released before the edge (lockout peak ≤ 0.93 V at every
such corner, every row, either ground arrangement), and it moves the §3
board-side rows by tens of percent at most — at 1 nH, `ipeak` +0.7 … +18 %,
delays +3.5 … +19 %, rise/fall −2 … −12 %, all inside the §3 targets where the
block switches; at tt / 27 °C / 5.0 V, `ipeak_source` 1.049 → 1.130 A and
`tpdlh` 4.209 → 4.597 ns. The stretch rail passes its exception bounds at the
control and misses them at every package row; the stretch rail already has
zero analytical margin and this record is scoped to the nominal rail points.

## Decision (proposed)

**No design change is adopted by this record.** If ratified, it records that
the thick-oxide ceiling (6.0 V, §2.3) is exceeded at the 5.5 V nominal rail
point and `inb`'s 40 mV bound at every nominal rail point, inside a bracket
that starts at 1 nH per pin — about the least a wire-bonded pin can have — and
it lays out the responses for the operator to choose among, with what the
measurement says about each:

1. **On-die decoupling** on `VDD_DRV`–`GND_DRV` at the output stage. Addresses
   the on-die rail excursion, the `IN_DRV` overshoot and the locked-corner kick
   together, and leaves the §3 rows alone. Costs area (gf180mcuD's MiM is
   2 fF/µm²: 10 pF is 5000 µm²) and should ride the UVLO re-spin pass, since
   both are schematic and layout changes. Its sizing needs a package class and
   a decoupling-aware repeat of this record; neither exists yet.
2. **Edge-rate control** — slowing the final output stage or the pre-driver
   slew, or series resistance in the `OUT` path. Lowers every di/dt-driven
   figure above in proportion; spends the §3 rise/fall and delay margins, which
   have an order of magnitude of headroom (5 ns edges and ~4 ns delay against
   50 ns bounds) but are graded evidence that a change would re-open. Also a
   schematic change for the same pass.
3. **A stated package-inductance limit** in the spec or the brief. The
   measurement bounds it: below ~1 nH per pin at the 5.5 V rail point (no
   wire-bonded package meets that), between 1 and 2 nH at 5.0 V, above 5 nH at
   4.50 V. A limit alone therefore only covers a reduced rail range (≤ 5.0 V
   with ≤ 1 nH per pin, which clears the thick-oxide ceiling but still not
   `inb`'s bound) and should be stated as such if it is chosen.

Two consequences do not wait for that choice: the bench plan's comparison of
measured peak current and edge times with the simulated grid should expect the
board-side numbers of the ideal-rail grid, because the package leaves them
within tens of percent; and the two-pin ground split stays — the measurement
quantifies decision record 0001 Decision 1 at ~1 V of thin-oxide margin and
gives no reason to revisit it. The locked-corner contention current (fact 4) is
a separate hazard this record surfaces for the operator and does not resolve.

## Alternatives considered

- **Add the package model to the graded item-5 requests** — rejected: that
  changes the evidence under bounds ratified on ideal rails.
- **Adopt decoupling or edge-rate control now** — rejected: a design change
  ahead of the measurement that would size it, and ahead of a package class.
- **Leave it to the bench** — rejected: the test plan compares silicon with a
  simulation that has no package in it.
- **Relax a bound to cover a package** — not considered: agents do not relax
  the ratified spec to make results pass (`CLAUDE.md`).

## Consequences

- **No ratified figure moves.** `spec/gate-driver.md`, decision records 0001,
  0013, 0014, 0015 and the sign-off grade are unchanged; the graded item-5
  requests and every existing `sim/` record are untouched. The margins tabulated
  on ideal rails remain correct for ideal rails; they are not margins under a
  package.
- **The model is a bracket with two known biases.** No decoupling, no pad or
  ESD structures and ideal board sources make the locked-corner kick
  pessimistic; no die- or package-level damping makes the rings optimistic; and
  the two grounds share the p-substrate on silicon, so the shared-pin bounce is
  likely smaller than one pin in a netlist reports. The sign of every finding is
  not in doubt; the magnitudes will move with a real package class and a
  decoupling-aware repeat.
- **What becomes harder:** the UVLO re-spin now has a companion decision, and
  a post-layout repeat of this record (the extracted netlist, then a real
  package) is needed before either response is sized. What becomes possible: a
  package-aware prediction exists for the bench comparison, and the Chipalooza
  brief's §4 grid now states which package model its numbers assume.
- **Not this record's to close:** decision record 0018's false-trip finding
  (the bistable `ss_-40c` 5.0 V point is reproduced, not resolved), and the
  ~1.1 A locked-corner contention current, which needs its own sizing
  decision.
