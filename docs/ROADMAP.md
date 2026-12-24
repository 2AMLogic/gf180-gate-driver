# Roadmap

gf180-gate-driver is a high-voltage gate driver (3.3 V logic in, 5 V drive
rail, 6 V stretch) on the gf180mcu open PDK, and the first block in its family
to exercise the medium-voltage devices with klayout-tools (`klt`), xschem and
ngspice. It is driving toward tier T1 (sim-validated) as graded mechanically by
`klt signoff`: 11 of 11 items `met` in
[`verification/signoff/tier-report.json`](../verification/signoff/tier-report.json),
against the ratified spec and without relaxing any ratified bound. Today that
report reads 9 of 11. Item 5 has failing UVLO checks and six gaps in corner
coverage. Item 7 is held by the UVLO and, separately, by the output stage's
peak sink current at 6 V and 125 C, which a UVLO redesign does not change.

Status as of 2026-12-21, `main` @ `2d880f82`. This file orders the work. It is
not evidence: the verdict of record is `tier-report.json`, which wins over this
file, and what each grade claims is in
[`verification/signoff/README.md`](../verification/signoff/README.md). Live
label state is in [`WORK_PLAN.md`](../WORK_PLAN.md).

## Where it stands

Facet (a), the gate driver (`spec/gate-driver.md`, ratified 2026-08-05):

- Schematic, PVT simulation, layout, DRC, LVS, ERC and post-layout records are
  committed. `layout/gate_driver_core.gds` is LVS `match` and DRC `clean` under
  the current curated deck (#362). That deck models no `_MV` rules, so this is
  not a medium-voltage signoff.
- Graded gap to T1 (tracker #370): **9 of 11 items met, tier `null`**.

| Item | Grade | What holds it |
|---|---|---|
| 1 Design sources, 2 Layout, 3 DRC, 4 LVS | met | |
| 5 Full corner verification | unmet, `check_failed` | 8 of 11 `klt sim` envelopes pass. The UVLO trip envelope passes 4 of 15 corners (decision record 0018), and two envelopes each carry one UVLO-locked corner (`sf` and `ss` at -40 C, 2.97 V / 4.5 V) whose four timing rows produce no value. |
| 6 Monte Carlo | met | four `klt yield` reports (decision record 0021 ratified) |
| 7 Post-layout verification | unmet, `check_failed` | `klt pex` on the current GDS (the December report, `klt 0.10.1.dev157`): 403 of 420 delta rows pass, 5 fail, 12 error. Three of the failures already fail on the schematic leg: `ipeak_source_a` at the UVLO-locked `ss`, -40 C, 2.97 V / 4.5 V corner, and stretch `ipeak_sink_a` at `ss` and `sf`, 3.3 V / 6.0 V, 125 C, an output-stage shortfall that does not involve the UVLO (decision record 0016). The other two, and four of the errors, are one corner (nominal `ss`, 2.97 V / 4.5 V, 27 C) where the extracted output stays low, consistent with UVLO lockout, while the schematic switches. |
| 8 Characterization, 9 Testbenches, 10 Hygiene, 11 Power delivery | met | |

- Two ratified, bounded exceptions stay in force (decision records 0016 and
  0020). Seven decision records have status `proposed` (0022 through 0027
  and 0030).
- The open design finding is the UVLO: falling trip 2.23 to 4.74 V against a
  3.3 to 3.9 V band, and `sf` / `ss` at -40 C stay locked out at the
  legitimate 4.5 V low-line rail (decision record 0018 Finding 2). A replay on
  2026-12-13 (#807) reproduced both lockouts to ten digits and diagnosed them
  as physical lockouts, not a measurement mismatch.
- Item 7 also carries a second shortfall, in the output stage and independent
  of the UVLO. Stretch `ipeak_sink_a` at `ss` and `sf`, 3.3 V / 6.0 V, 125 C
  is 0.8668 A and 0.9200 A on the extracted leg (0.8776 A and 0.9221 A on the
  schematic leg) against the 1 A stretch target. Decision record 0016
  reproduces it in the isolated output stage and ratifies a 0.85 A bound at
  those two corners. Item 5's shards apply that bound and pass there. Item 7
  grades every corner at the plain §3 bound and fails there. Proposed decision
  record 0027 would apply the 0.85 A floor to both legs at those two corners.
- The UVLO reference study (`sim/uvlo-reference-study/`) has measured two
  replacements. The 3-diode stack passes 2 of 15 corners and is recommended
  against (0023). The `Vbe`/`dVbe` reference passes 15 of 15 corners (0024),
  holds with PDK resistors (35 mV falling-trip spread) and has a verified
  startup path and a layout-cost estimate (0025, 0026), but **fails the
  local-mismatch gate**: per-corner trip sigma 0.471 to 0.570 V, pooled yield
  43.1 % falling and 45.4 % rising (0025). The PDK-resistor candidate also
  exceeds the 500 ns lockout-response limit at all three `ss` temperatures
  (546.8–559.7 ns). [Decision record 0030](../spec/decision-records/0030-uvlo-vbe-reference-response-time.md)

Facet (b), the low-side on-die power switch (`spec/low-side-power-switch.md`):
spec and test-structure plan ratified (decision records 0010, 0011, 0012);
`Ron·W` characterized across PVT with Monte Carlo evidence. No schematic,
layout or testbench exists for the OCP, thermal-sense or flyback structures.

Since the 2026-11-17 refresh the grade has stayed at 9 of 11. The tier report
itself was regenerated: its grader moved from `klt 0.8.1.dev55` to
`klt 0.9.3.dev1281` and its citation hashes changed. Merged work has
been the reference-study gates, the December PEX re-run and sink-current
attribution (#557), the cold-lockout replay (#807), and a long run of
test-suite and generator simplification under `sim/`.

## Now

[Tracker #370](https://github.com/2AMLogic/gf180-gate-driver/issues/370) lists the
current investigations. The two below and the
[trip placement study #1201](https://github.com/2AMLogic/gf180-gate-driver/issues/1201)
are examples.
The committed T1 grade remains 9 of 11.

- **Item 5. Measure the effect of a larger UVLO input pair.** The schematic
  study increases the loop amplifier's matched input-pair area at fixed W/L
  and resistor ratios. It repeats the nominal sweep and seeded mismatch
  campaign to see whether both three-sigma trip windows fit their bands.
  Decision record 0025 estimates that the falling window needs about 2.8 mV
  input-referred sigma, a centered-window figure: it assumes the falling trip
  sits mid-window. The committed 20 us PDK-resistor trip envelope leaves
  smaller margins (0.171 V falling at `fs`, 125 C; 0.063 V rising at `ss`,
  -40 C), so the budget depends on trip placement and 2.8 mV could still miss
  a window ([#1201](https://github.com/2AMLogic/gf180-gate-driver/issues/1201)).
  The per-device analysis attributes 94.8–96.2% of the linearized MOS trip
  variance to the core mirror (`MP1`/`MP2`). The sizing experiment tests
  whether changing the input pair alone improves the trip windows.
  [Decision record 0025](../spec/decision-records/0025-uvlo-pdk-resistor-and-mismatch-gates.md)
  and [sizing study #1183](https://github.com/2AMLogic/gf180-gate-driver/issues/1183).
- **Item 7. Measure the clamp state at 27 C.** The December PEX report shows
  low extracted OUT at nominal `ss`, 2.97 V / 4.5 V. The replay pairs the
  schematic with the same extraction at low line and at a passing control.
  On 2026-12-24 the replay reproduced the December reading digit for digit:
  the low-line extracted run, on the batch fleet, measured the clamp gate at
  4.39 V, and local single-unit runs of the schematic leg and both controls
  read the clamp released, which confirms the probe. The three batch
  counterparts are still owed while fleet capacity is short.
  [Clamp investigation #1184](https://github.com/2AMLogic/gf180-gate-driver/issues/1184)
  and [probe preparation PR #1192](https://github.com/2AMLogic/gf180-gate-driver/pull/1192).

## Next

- **Qualify a UVLO reference for adoption.** In addition to the four gates in
  0024, proposed record 0030 calls for the resistor netlist as drawn to meet
  the lockout-response limit at all 15 corners. A candidate that passes can
  go forward for a topology decision, schematic, layout, DRC/LVS and
  post-layout verification. Carry the startup grid and its `MKICK` negative
  control as a regression. This work addresses 0018 Finding 2 and the UVLO
  rows of items 5 and 7. The layout decision must select the width and flavour of `Rfb` and
  `Rdet`. The 1 kΩ/sq high-sheet resistor is one candidate in the area
  estimate. Physical qualification and a trip-grid run with that device
  are still open. [Decision record 0026](../spec/decision-records/0026-uvlo-vbe-reference-startup-and-layout-cost.md)
- **Re-grade after any UVLO change**: regenerate the item-5 envelopes and the
  item-7 `klt pex` report per the signoff README's refresh procedure.
- **Resolve item 7's two stretch sink-current rows** (`ss` and `sf`,
  3.3 V / 6.0 V, 125 C). They fail on both legs for an output-stage reason, so
  they stay failed after any UVLO change. Two routes exist. One is the item-7
  grading decision under "Blocked and waiting". The other is an output-stage
  change, which decision record 0016 considered and set aside as
  disproportionate: widening the final pull-down NMOS, with a layout redraw
  and full re-verification under its own decision record.

## Later

- **Facet (b) test structures** (decision record 0012): schematic capture and
  testbenches for the reduced-scale reference channel, OCP comparator,
  thermal sense and flyback variants. First question: how to split it into
  one-PR issues, and which of the open items in
  `spec/low-side-power-switch.md` §6 comes first.
- **Medium-voltage DRC coverage.** The curated deck has no `_MV` rules. Which
  ones klayout-tools can express remains an upstream question. The native
  runset found violations of two medium-voltage rules on the committed layout,
  `DV.1` and `DF.18`. Issue #1204 tracks those repairs, and #1205 and #1206
  cover the other layout violations. [Native DRC triage](../layout/drc/triage_native_runset.md)
- **Measured silicon** (`measurements/`, empty today). First question: which
  structures a shared-shuttle slot would carry.

## Blocked and waiting

- **Decision records 0022 through 0027 and 0030** await an operator decision (0022 since
  2026-10-28). Ratifying and encoding 0022 clears the no-value timing rows of
  item 5. It does **not** by itself make item 5 `met`: the UVLO trip envelope
  still fails 11 of 15 corners. 0023 to 0026 adopt no change.
- **Item 7's hot stretch sink-current floor.** PR #1233 closed #1200 with
  [proposed decision record 0027](../spec/decision-records/0027-item-7-hot-stretch-sink-current-floor.md).
  The operator can ratify, amend or reject applying 0016's 0.85 A floor to
  both the schematic and extracted legs at `ss` and `sf`, 3.3 V logic,
  6.0 V drive, 125 C. Record 0020's cold source-current exception is outside
  the proposal. Ratification would call for updated requests and a new PEX
  run. The December report still records 403 pass, 5 fail and 12 error.
- **Resistor and MIM local mismatch cannot be exercised on this PDK**
  (klayout-tools#355, klayout-tools#2898), so the reference study's mismatch
  gate is measured on MOS and BJT only (decision record 0025).
- **Chipalooza Challenge #5 proposal**
  ([`docs/chipalooza/challenge-5-proposal.md`](chipalooza/challenge-5-proposal.md))
  is written; submitting it is an operator action.
- **Live-verifying the hook launcher wiring** (#627) is held for the operator.
- **Item 5 corner coverage.** Even after the failing UVLO checks pass, item 5
  needs graded coverage for input levels, hysteresis and pull-down, the thin-
  and thick-oxide gate ceilings, and full-block lockout.
- Neither unmet T1 item can reach `met` by evidence, tooling or documentation
  work alone: each needs the UVLO design to change or a decision record to be
  ratified. Item 7 needs one thing more: its two stretch sink-current rows
  resolved, by the item-7 grading decision above or by an output-stage change.

## Not planned

- A CAN transceiver (rejected; see `CLAUDE.md`), or a high-side or half-bridge
  configuration (the ratified spec is low-side only).
- Relaxing a ratified bound, or widening the UVLO trip windows, to make a row
  pass. Failing corners keep reporting FAIL until the design changes or a
  decision record is ratified (decision record 0025, Alternatives considered).
- Adopting the 3-diode stacked UVLO reference as sized (decision record 0023),
  or the `Vbe`/`dVbe` reference as sized (decision record 0025).

## Open direction questions

1. If the `Vbe`/`dVbe` reference clears 0024's four gates and meets the
   500 ns lockout-response limit with the resistors as drawn (0030), should
   facet (a) adopt it or retain the present UVLO and consider decision record
   0022 for the missing timing crossings?
2. Which of the seven proposed decision records (0022 through 0027 and 0030) should the
   operator ratify as drafted, amend or reject?
3. Should the operator adopt 0027 and grade item 7's hot stretch sink current
   at 0016's 0.85 A floor on both legs at `ss` and `sf`, 3.3 V / 6.0 V,
   125 C? Both rows fail today's 1 A check even if the UVLO is fixed.
   Applying 0020's cold source-current exception would be a separate decision.
4. At nominal `ss`, 2.97 V / 4.5 V, 27 C, the December PEX report measured
   0.2789 V on extracted OUT at 200 ns against 4.5000 V on the schematic.
   It did not sample the clamp. The #1184 replay reproduced that reading and
   measured the clamp gate at 4.39 V, with the probe confirmed at the passing
   control. Does the asserted clamp call for a UVLO change or a separate
   investigation of the extracted circuit?
5. Should facet (b) test-structure work start while the item-5 sizing study
   (#1183) and item-7 clamp investigation (#1184) are open, or wait until
   facet (a) reaches T1?
