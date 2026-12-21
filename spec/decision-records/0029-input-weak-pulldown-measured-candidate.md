# 0029: Input weak pull-down — a measured 1 Mohm `ppolyf_u` candidate for Decision 2's floating-pin default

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
nine committed `klt sim` batch reports under `envelopes/`, and a README with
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
0.42 um wide and sized to **1.000 Mohm nominal** (`r_length` 1054.13 um
under the SPICE model; 443 um2 of poly body, about 1,000 um2 as
`klt gen res_array` draws it), third terminal on the logic ground.

Measured on the 45-point grid:

- **High-to-disconnected**: **45 of 45** pass -- `IN` crosses the ratified
  VIL boundary (0.3 x `VDD_LOGIC`) **1.99-3.04 us** after the controller
  disconnects and `OUT` turns off **1.15-1.93 us** after it, ending below
  6.5e-7 x `VDD_LOGIC` on `IN` and 9.4 uV on `OUT`. The unmodified block,
  same bench, **0 of 45**: `IN` at 0.99999995 x `VDD_LOGIC` and `OUT` at the
  drive rail 99 us after the controller left.
- **DC load on a controller holding `IN` high**: **2.45-4.55 uA** over the
  grid (3.30 uA at tt / 27 C / 3.3 V); V / R at every rail, the poly
  family's +/-20 % by process, +0.9 % / -0.2 % at -40 / 125 C.
- **Low-to-disconnected**: 45 of 45 pass with and without the candidate --
  the retained-low state was already safe; `IN` stays below 1.2e-9 x
  `VDD_LOGIC` after the disconnect.
- **Driven-high control**: `OUT` at 0.99999945-1.0 x `VDD_DRV` with `uvlo`
  released at every point where the UVLO is not locked out, the same range
  with and without the pull-down; the candidate fails 2 of 45 and the
  unmodified control 3 of 45, all at the cold low-line UVLO-locked points
  decision record 0022 owns.
- **The trade** (tt / 27 C, 2 pF): 100 kohm loads the controller with
  30-36 uA and releases in 0.25 us; 1 Mohm, 3.0-3.6 uA and 2.5 us; 10 Mohm,
  0.3-0.4 uA and 25 us. Release scales as 1.204 x R x (`cin` + 78 fF): 0.3 us
  at 0.2 pF, 12 us at 10 pF.

**1 Mohm is proposed** as the middle of that trade: a load any logic driver
dominates by three orders of magnitude, a sub-3-us release on a populated
board, and about 800 nA of tolerated external leakage before `IN` reaches
VIL at the low rail (10 Mohm yields to 100 nA). This reads "leakage-scale
only" as a few microamperes; ratification confirms or sets that reading.

**Settling time**: Decision 2 leaves it open and this record proposes no
bound. The measured figure a ratifier can accept or bound is **2-3 us to
VIL with a 2 pF pin**.

## Alternatives considered

- **A long-L `nfet_03v3` gated by `VDD_LOGIC`** — measured on the same grid
  (0.24 x 25 um, 45 of 45 pass, 6 um2 of gate) and not chosen: its hold
  current spans 1.55-6.06 uA (3.9x) against the resistor's 2.45-4.55 uA
  (1.9x), moving -24 % / +36 % over temperature where the poly body moves
  +0.9 % / -0.2 %, and it depends on the rail it is gated from and on the
  pin voltage (1.03 Mohm effective at the rail, 0.39 Mohm at 0.3 V). A
  fail-safe element implemented to a number should be the one whose number
  does not move; the resistor's 0.07 % of the block outline does not argue
  for the transistor.
- **The high-sheet poly flavours (`ppolyf_u_2k` and kin)** — not chosen:
  HRES.2 sets their minimum width at 1 um, so at 1 Mohm the body is no
  smaller than the base flavour drawn at 0.42 um, while carrying +13 % at
  -40 C and -13 % at 125 C against `ppolyf_u`'s under 1 % (local `.op`
  probes), and the repo's layout flow has only ever drawn the base flavour.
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
  **1.000 Mohm `ppolyf_u`, 0.42 um wide**, releasing a 2 pF pin in 2-3 us
  for 2.5-4.5 uA of controller load, demonstrated against the unmodified
  block on the mandated grid. A schematic change can lock to that value
  once this record is ratified.
- **A layout change must mind the width convention.** `resistor_ohms()` in
  `layout/gen_gate_driver_core.py` prices a drawn body as 350 ohm/sq x L /
  0.42 um, the drawn width; the SPICE model corrects the width by 25.5 nm a
  side. A body the layout formula calls 1.000 Mohm simulates as 1,138 kohm.
  The layout work should convert through the model's effective width, or
  state that it accepts landing 14 % high.
- The release time is proportional to the pin capacitance, which is an
  assumption here (2 pF): 0.3 us on a bare die, 12 us with 10 pF of board.
  A ratified settling-time bound, if one is wanted, has to name the pin
  capacitance it holds at.
- No schematic, netlist, layout or ratified spec text changes. The
  characterization report links the study, and the signoff chain that pins
  that report (item 8's envelope and manifest pin, item 10's re-attestation
  and the tier report) is refreshed with it, under the CI-pinned grader.
  The `VDD_LOGIC`-absent case stays decision record 0001's open item, and
  the marginal cold low-line UVLO lockout these decks also show stays
  decision record 0022's.
- `sim/README.md`'s facet table gains the study as a seventeenth entry,
  and `design/gate-driver-characterization.md` links it so the subsequent
  layout change has the measured design to implement.
