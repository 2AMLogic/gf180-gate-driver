# 0032: Input weak pull-down — a measured 1 Mohm `ppolyf_u` candidate for Decision 2's floating-pin default

- **Status**: proposed
- **Date**: 2026-12-21
- **Decided by**: Builder agent, issue #1209 (draft — **awaiting operator
  ratification**)
- **Extends**: decision record 0001 Decision 2, whose "Floating-input
  behavior" sentence gives `IN` a weak on-die pull-down whenever `VDD_LOGIC`
  is present but names no element and no value. **Does not reopen or amend**
  0001, **does not adopt the element into `design/` or the layout**, and
  **changes no bound** in `spec/gate-driver.md` or any decision record.

## Context

Decision 2 ratified that an undriven `IN` reads logic-low and `OUT` defaults
to off with `VDD_LOGIC` present, and left the element, its value and its
settling time open. The assembled block has none: `IN` reaches three MOS
gates only, and the full-block benches drive it from an ideal source
throughout. A retained-high pin keeps the gate drive on.

Issue #1209 sized and measured a candidate on the assembled block. Evidence:
`sim/input-pulldown-study/` — the generator-produced requests and circuit
bodies under `klt/` (pinned byte for byte by `sim/test_gen_requests.py`),
committed `klt sim` batch reports under `envelopes/` (nine current, plus four
superseded ones for an undersized first body), and a README with
the per-corner tables, the method and the stated limitations. The bench is
the live `design/netlist/gate_driver_core.spice` with its 1 nF reference
load; an external controller holds `IN`, disconnects at 1 us behind a
1 ohm / 1e15 ohm switch and returns its own output 0.1 us later; the pin
carries 2 pF. The grid is the mandated 45 points (tt/ff/ss/fs/sf x
-40/27/125 C x the tied 2.97/4.50, 3.30/5.00, 3.63/5.50 V rails), resistor
spread live through each corner's `res_*` section.

## Decision

**No design change is adopted by this record.** It records the measured
candidate and the value it proposes for a subsequent schematic and layout
change.

**Proposed element**: one `ppolyf_u` resistor from `IN` to `GND_LOGIC`,
0.8 um wide (the `PRES.1` minimum) and sized to **1.000 Mohm nominal**
(`r_length` 2140.04 um under the SPICE model; 1,712 um2 of poly body,
623.26 x 4.84 um = 3,017 um2 with `klt gen res_array` folding 28 series
units into four rows with end dummies), third terminal on the logic ground. The drawn
cell has no `PRES.1` violation; `PRES.5` / `PRES.6` implant and
salicide-block violations of the generated cell remain open.

Measured on the 45-point grid:

- **High-to-disconnected**: **45 of 45** pass -- `IN` crosses the ratified
  VIL boundary (0.3 x `VDD_LOGIC`) **2.04-3.12 us** after the controller
  disconnects, ending at or below 6.6e-7 x `VDD_LOGIC` on `IN` and 8.9 uV on
  `OUT`. `OUT` has a falling crossing at **43 of 45**, **1.18-1.98 us** after
  the disconnect; at `ss` and `sf`, -40 C, 2.97 / 4.50 V the UVLO already
  held it low. The unmodified block, same bench, is **0 of 45**: `IN` at
  0.99999995 x `VDD_LOGIC` at every point 99 us after the controller left,
  and `OUT` at the drive rail at **42 of 45** (0.240-0.334 V at the three
  UVLO-locked points).
- **DC load on a controller holding `IN` high**: **2.45-4.55 uA** over the
  grid (3.30 uA at tt / 27 C / 3.3 V); V / R at every rail, the poly
  family's +/-20 % by process; resistance +0.9 % / -0.2 % at -40 / 125 C.
- **Low-to-disconnected.** Both controls pass all 45 points. The peak
  `IN` / `VDD_LOGIC` after disconnect is 4.87765e-8 on the unmodified
  block and 1.21077e-9 with the candidate.
- **Driven-high control.** With the UVLO released, `OUT` reaches
  0.99999945-1.0 x `VDD_DRV` on both DUTs. Both lock at `ss` and `sf`,
  -40 C, 2.97 / 4.50 V. The unmodified block also locks at `ss`, -40 C,
  3.30 / 5.00 V (`lockout_at_end` 4.73406 V, `out_at_end` 0.28673 V).
  That leaves 43 of 45 passes for the candidate and 42 for the unmodified
  control.
- **The trade** (tt / 27 C, 2 pF): 100 kohm loads the controller with
  30-36 uA and releases in 0.25 us; 1 Mohm, 3.0-3.6 uA and 2.5 us; 10 Mohm,
  0.3-0.4 uA and 25 us (ideal `R`). With the drawn body, release scales as
  1.204 x R x (`cin` + 133 fF): 0.4 us at 0.2 pF, 12 us at 10 pF.

**1 Mohm is proposed** as the middle of that trade: a load any logic driver
dominates by three orders of magnitude, a release within 3.12 us with 2 pF
on the pin, and 891 nA of external leakage before `IN` reaches VIL at the
low rail with the nominal value (736 nA at the 1.211 Mohm corner; 10 Mohm
yields to 100 nA). This reads "leakage-scale
only" as a few microamperes; ratification confirms or sets that reading.

**Settling time**: Decision 2 leaves it open and this record proposes no
bound. The measured figure a ratifier can accept or bound is **2.0-3.1 us to
VIL with a 2 pF pin**.

## Alternatives considered

- **A long-L `nfet_03v3` gated by `VDD_LOGIC`** — measured on the same grid
  (0.24 x 25 um, 45 of 45 pass, 6 um2 of gate) and not chosen: its hold
  current spans 1.55-6.06 uA (3.9x) against the resistor's 2.45-4.55 uA
  (1.9x), its effective resistance moving -24 % / +36 % at -40 / 125 C where
  the poly body's moves +0.9 % / -0.2 %, and it depends on the rail it is gated from and on the
  pin voltage (1.03 Mohm effective at the rail, 0.39 Mohm at 0.3 V). A
  fail-safe element implemented to a number should be the one whose number
  does not move; the resistor's 0.21 % of the block outline does not argue
  for the transistor.
- **The high-sheet poly flavour the installed node builds
  (`ppolyf_u_1k`, 1 kohm/sq)** — not chosen: at its `HRES.2` minimum width
  of 1.0 um, 1 Mohm takes 972.05 um, a 972 um2 body against the base
  flavour's 1,712 um2, but its resistance moves +7.4 % at -40 C and -6.7 %
  at 125 C against `ppolyf_u`'s under 1 % (local `.op` probes). The saving
  of about 740 um2 of body does not buy that drift back, and the repo's
  layout flow has only ever drawn the base flavour.
- **100 kohm or 10 Mohm** — rejected by the trade above.
- **Grade a release-time limit** — rejected: none is ratified. The crossing
  times are reported, with `on_unreached: "null"` so the unmodified block's
  missing crossing is data rather than a solver error.
- **Run the grid as local ngspice loops** — rejected: committed evidence is
  `klt sim` on the batch fleet only; the local runs are the single-corner
  probes the README names (geometry solve, timestep check, the alternative's
  operating point).
- **Hand-copy the request JSON per sequence** — rejected: `klt/gen_requests.py`
  renders eight bodies from one template and nine requests over the shared
  harness scaffolding, pinned byte for byte by `sim/test_gen_requests.py`.
- **Edit `design/gate_driver_core.sch` to add the element** — out of scope:
  the issue asks for a schematic study and names the schematic and layout
  change as subsequent work.

## Consequences

- Decision 2's floating-pin default now has a measured design to implement:
  **1.000 Mohm `ppolyf_u`, 0.8 um wide**, releasing a 2 pF pin in 2.0-3.1 us
  for 2.5-4.5 uA of controller load, demonstrated against the unmodified
  block on the mandated grid. A schematic change can lock to that value
  once this record is ratified.
- **A layout change must mind the width convention.** `resistor_ohms()` in
  `layout/gen_gate_driver_core.py` prices a drawn body as 350 ohm/sq x L /
  0.42 um for every resistor; this one needs its own 0.8 um width (the
  existing 0.42 um resistors are issue #1205). The SPICE model also corrects
  the width by 25.5 nm a side: a 0.8 um body the formula calls 1.000 Mohm
  simulates as 1,068 kohm. The layout work should convert through the
  model's effective width, or state that it accepts landing 7 % high.
- The release time is proportional to the pin capacitance, which is an
  assumption here (2 pF): 0.4 us with 0.2 pF, 12 us with 10 pF of board.
  A ratified settling-time bound, if one is wanted, has to name the pin
  capacitance it holds at.
- No schematic, netlist, layout or ratified spec text changes. The
  characterization report links the study, and the signoff chain that pins
  that report (item 8's envelope and manifest pin, item 10's re-attestation
  and the tier report) is refreshed with it, under the CI-pinned grader.
  The `VDD_LOGIC`-absent case stays decision record 0001's open item.
- [DR-0022](0022-uvlo-low-line-lockout-no-value-timing-rows.md) proposes
  an exception for four missing timing measurements only at `ss` and `sf`,
  -40 C, 2.97 / 4.50 V. The unmodified block's lockout at `ss`, -40 C,
  3.30 / 5.00 V and the NMOS alternative's lockout at `ss`, 27 C,
  2.97 / 4.50 V (`lockout_at_hold` 4.49904 V) are separate findings.
- `sim/README.md`'s facet table includes the study,
  and `design/gate-driver-characterization.md` links it so the subsequent
  layout change has the measured design to implement.
