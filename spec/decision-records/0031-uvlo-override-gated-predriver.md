# 0031: Force `OUT` low in UVLO lockout by gating the pre-driver with `uvlo_ok`, and shrink `MPD` to a hold-off

- **Status**: proposed
- **Date**: 2026-12-21
- **Decided by**: Builder agent, issue #1225 (draft — **awaiting operator
  ratification**)
- **Extends**: decision record 0001 Decision 5 (how `OUT` is forced low) and
  bears on decision record 0020 (the locked-corner `ipeak_source_a` bound).
  **Does not reopen or amend** either while `proposed`, and **changes no
  bound** in `spec/gate-driver.md`. Nothing here takes effect until the
  operator ratifies it. Numbered past the records open PRs already carry
  (0028–0030) to avoid a collision.

## Context

Decision 5 chose to force `OUT` low during lockout "through a low-impedance
pull-down dominant over the normal output stage", and `MPD` was sized to
`m=800` to win against the output stage's 5000 µm `MP6`. Issue #1208 measured
what that costs: with `IN` high the pull-up stays on, and at `ss`, −40 °C,
2.97 / 4.50 V the drive rail supplies 0.828 A into the asserted clamp while
`OUT` rests at 0.240 V. `MPD` is also 45 % of the block's placed device area
and 1,026 µm long. Issue #1225 asked for the alternative to be measured
before the UVLO re-spin (`docs/ROADMAP.md`): let the lockout signal switch
the pull-up off. The study is `sim/uvlo-override-study/`; nothing under
`design/` changed.

## Measured comparison

Both arms are the committed block on the same `klt sim` benches, schematic
DUT, mismatch off, `reltol=1e-4`. The variant makes the output stage's first
inverter a NAND of `IN_DRV` and `uvlo_ok` (two 4.0 µm series nfets, two 4.4 µm
parallel pfets) and sets `MPD` to `m=8`.

| Quantity | Committed | Gated |
|---|---|---|
| Locked, `IN` high, `ss` −40 °C, 2.97 / 4.50 V: drive current, `OUT` | 0.828 A, 0.240 V | 10.2 µA, 13 nV |
| Worst drive current over the 49 locked points (`lockout` within 1 mV of the rail) | 1.147 A (`sf` −40 °C, 4.5 V) | 11.8 µA (same corner) |
| `ss` 125 °C, 4.0 V, outside that definition (`lockout` 3.87 V, `OUT` low) | 0.466 A, 0.274 V | 75.1 µA, 80 nV (the UVLO's own current) |
| Worst locked `OUT` | 0.334 V | 2.5 µV |
| Ramp 0 → 4.5 V, `IN` high, `ss` −40 °C: `OUT` peak, 2 µs / 20 µs per edge | 1.546 V / 1.263 V | 5.2 mV / 3.8 mV |
| Same ramp: energy drawn, 2 µs / 20 µs | 1.77 µJ / 17.7 µJ | 0.13 nJ / 0.36 nJ |
| Ramp 0 → 5.5 V, `IN` high, at the 4.5 V crossing, 18 readings | 0.29 mA – 1.007 A | 13 µA – 4.6 mA |
| Response, 6.0 → 1.8 V step, 15 corners | 123 – 241 ns, all 15 complete | 70 – 119 ns at the 12 that complete; **3 abort** |
| `MPD` alone, 1 nF from 5 V to 0.5 V, `ss` −40 °C, gate 4.5 V / 1.8 V (`m=8`) | not measured | 179 ns / **1.152 µs** against 500 ns |
| Released §3 rows, 58 corners | reference | within 2.6 % on every row |
| Transient units that aborted | 0 of 33 ramp and response units | 12 of 33 (ramps 4, response 8), all in a released hold after a ramp |
| `MPD` placement box | 15,315 µm², 1,026 µm strip | about 155 µm², 10 µm strip |

The full tables, the rail points and the corners behind each range are in
`sim/uvlo-override-study/README.md`.

## Failure-mode difference

- **The committed clamp acts on `OUT` directly.** It holds `OUT` low if the
  taper chain is stuck, if `IN_DRV` is wrong, or if the chain is starved;
  its cost is that it must be stronger than the output stage, so every
  locked point with `IN` high is a contention point and the locked state
  depends on a resistor ratio between two devices.
- **The variant relies on the chain.** `uvlo_ok` gates the first stage; five
  inverters must deliver the decision to `MN6`. The `m=8` residual pull-down
  is not an independent backup at low rails (below). The study found two things
  the committed design does not have: the series node `n1s` undershoots to
  −140 mV at the 6 V rail, the `uvlo_ok` gate peaks 12 mV further above the
  6.0 V ceiling there than the committed node does (6.014 V), and the gated
  arm's transient aborted at 12 of 33 ramp and response units, always in a
  released hold after a supply ramp and never at a step. The cause was not
  isolated: a solver artefact on a high-gain chain fed by a slowly settling
  `uvlo_ok`, or a real crowbar through `MP6` and `MN6` while that input sits
  between the rails. An intermediate `lockout` in the committed design only
  changes how hard `MPD` pulls.

## Decision (proposed)

If ratified, decision record 0001 Decision 5's parenthetical "a
low-impedance pull-down dominant over the normal output stage" would be
superseded for the UVLO re-spin by: **`OUT` is forced low by gating the
pre-driver with `uvlo_ok`, so that the output stage's own pull-down holds
`OUT` low in lockout; a residual pull-down holds `OUT` against the output
stage's off-state leakage and bleeds the load if the chain does not.**
At `m=8` the second clause is met at 4.5 V of gate drive and **not met at
1.8 V** (`ss`, −40 °C; the study's item 5). Other corners and rails are
unmeasured.
Decision 5's choice itself — `OUT` forced low, not high-impedance, not
tracking `IN` — stands; only the mechanism changes, and its wording would
need amending because "dominant over" would no longer describe the design.

**Recommendation: adopt the gated mechanism for the re-spin, conditional on
the aborts and on the residual pull-down.** The measured case is one-sided on
the full-block quantities the issue
named — contention current, `OUT` level, area, response time — and the
released state is unchanged within 3 %. The condition is not optional: the
mechanism cannot be adopted until the ramp and response aborts are
reproduced under a converged solver setting and explained, and the chain is
shown to hold `OUT` low in every locked state the clamp covers today,
including rails too low for the comparator. The `m=8` size is not part of the
recommendation: the re-spin must either size `MPD` to meet the bleed budget
over the rail range it claims, or state that range and the failing rails.

## Consequence for decision record 0020

Decision record 0020 bounds `ipeak_source_a` at `ss`/−40 °C/low line at
≥ 0.45 A because the block is locked there and the reading is the contention
spike. The variant has no spike: at both locked corners it reads 1.0 – 1.6 µA
of peak source and sink current and fails that bound by construction. If the
mechanism is adopted, that bound no longer describes the corner and 0020
should be superseded in the same record that adopts it, with the two locked
corners excepted by the locked signature decision record 0022 proposes
(`lockout` at the rail, `OUT` near ground) rather than by a current floor.
Until then 0020 stands unchanged.

## Alternatives considered

- **Keep the dominant clamp.** No new failure mode, no aborts to explain, and
  `OUT` held low even with a stuck chain; at the cost measured here, 0.07 –
  1.15 A of contention at every locked point with `IN` high, `OUT` at
  0.24 – 0.33 V on the low line, and 45 % of the placed device area.
- **Gate both output devices off and keep a small pull-down.** Decision 5
  rejected a high-impedance output; this is that, with a bleed.
- **Keep `MPD` at a size that still wins against `MP6`.** Reintroduces the
  contention the mechanism removes; the hold-off criterion in the study
  sizes the device for the job it has left and no more.
- **A NOR of `IN_DRV` and `lockout` in place of the first inverter.** Not
  equivalent: with `lockout` high the NOR output is low, and the five
  inverters behind it drive `OUT` **high**. It would need an added inversion;
  not measured.

## Consequences

- If adopted: the UVLO re-spin's schematic and layout drop a 1,026 µm strip
  for a 10 µm one, add two transistors, resize one, and add one route at the output
  stage's input, and re-plan the block outline around `MP6`'s 568 µm. Every
  locked-corner figure in `spec/gate-driver.md` §3 and §5 and in decision
  records 0018, 0020 and 0022 that describes contention must be re-measured
  on the new schematic and on extraction.
- The pre-driver gate is a second input to the same gate: a drive-domain
  default-low device from the logic-rail sequencing study (#1213) can be
  weighed as another series input when that lands.
- Bad consequence, to be carried into the design: `OUT` low in lockout
  becomes a property of a six-stage chain rather than of one device. The
  re-spin needs a stuck-at analysis of the chain and a resolved explanation
  of the aborts before the clamp is allowed to shrink.
- Nothing changes while this is `proposed`: no request, envelope, grading
  file or ratified bound moves with it.
