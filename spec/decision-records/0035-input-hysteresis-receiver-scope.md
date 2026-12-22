# 0035: Input hysteresis — scope of the receiver change for the typical band

- **Status**: proposed
- **Date**: 2026-12-22
- **Decided by**: Builder agent, issue #1260 (draft — **awaiting operator
  ratification**)
- **Extends**: decision record 0001 Decision 2, which gives the input a
  typical Schmitt band of at least 10 % of `VDD_LOGIC` (about 330 mV at
  3.3 V). **Does not reopen or amend** 0001, **changes no bound** in
  `spec/gate-driver.md` or any decision record, and **adopts no circuit
  change**: nothing under `design/` or `layout/` moves until a design issue
  implements what is ratified here.

## Context

Decision 2 ratified three input properties together: guaranteed ratiometric
levels (`VIH >= 0.7 x VDD_LOGIC`, `VIL <= 0.3 x VDD_LOGIC`), a typical
hysteresis band of at least 10 % of `VDD_LOGIC` "to reject board-level noise
on a signal crossing into a level-shifter that references a 5–6.5 V rail",
and the floating-input pull-down. The receiver as built is a plain 3.3 V
inverter (`XMNINV` / `XMPINV` in `design/netlist/level_shifter.spice`) whose
output, with the pin, drives the differential pull-downs of the cross-coupled
level-shifter latch. No stage of it has memory: the latch regenerates after
the inverter has decided, so it adds delay and not hysteresis.

The input transfer-characteristic bench (issue #1210,
`sim/input-transfer-characteristic/`) measured both properties on the
assembled block, and #1260 bound them to T1 item 5:

- **Levels pass**: 45 of 45 corners, `IN_DRV` reading high at 0.7 x
  `VDD_LOGIC` and low at 0.3 x it from both approaches. The single
  switching threshold sits at 1.4275 V to 1.7252 V over the fifteen
  nominal-supply corners, 0.433 to 0.523 of `VDD_LOGIC`; the closest approach
  to a guaranteed level is about 0.133 x `VDD_LOGIC` above `VIL` (`fs`,
  -40 C) and about 0.177 x `VDD_LOGIC` below `VIH` (`sf`, 125 C).
- **Hysteresis fails**: the quasi-static width (1 ms per edge) is -0.011 mV
  at `IN_DRV` and +0.013 mV at `OUT` at `tt` / 27 C / 3.30 / 5.00 V against
  the 330 mV minimum, and within -0.03 to +0.07 mV at all fifteen corners
  (records `20261221-223316-363345bd.md` and `20261222-004646-abc6b26f.md`).
  The item-5 row `input_hysteresis` now reports `check_failed` with that
  row under `failed_rows`; the bound is not relaxed.

Item 5 cannot become `met` while the row fails, and no evidence, grading or
documentation work can make a receiver without memory show a band. This
record scopes the design change the row needs: the constraints a new
receiver must hold, the topology it should take, and the evidence an adopted
change invalidates.

## Decision

**No design change is adopted by this record.** It states the scope a
receiver change is held to and recommends the topology a design issue should
carry once this record is ratified.

**Target and constraints.** Whatever the topology, a replacement receiver
shall:

1. **Meet the typical band**: a quasi-static width >= 0.33 V at `tt` / 27 C /
   3.30 / 5.00 V, read at `IN_DRV` and at `OUT` by the 1 ms ramp of the
   transfer bench. The fifteen-point and one-corner requests are the graded
   method; no other method is adopted.
2. **Preserve the guaranteed levels at every corner**: the rising threshold
   <= 0.7 x `VDD_LOGIC` and the falling threshold >= 0.3 x `VDD_LOGIC` on the
   45-corner tied nominal-rail grid (2.97 to 3.63 V), so the levels request
   keeps passing 45 of 45 from both approaches. A band centred on the present
   trip point (about 0.47 x `VDD_LOGIC`) puts the falling threshold about
   0.12 x `VDD_LOGIC` above `VIL` and the rising threshold about 0.18 x
   `VDD_LOGIC` below `VIH`; the present trip point itself moves +/-0.045 x
   `VDD_LOGIC` over process and temperature, and a Schmitt band adds its own
   ratio-dependent spread. The thresholds' placement over PVT, not the
   typical width, is the binding sizing problem, and the levels request is
   its check.
3. **Stay inside the thin-oxide gate ceiling**: built from `nfet_03v3` /
   `pfet_03v3` with every terminal between `GND_LOGIC` and `VDD_LOGIC`
   (`spec/gate-driver.md` §2.3, 3.63 V DC), adding no fourth exception to
   §5. Section 2.3's standing choice — no thin-oxide terminal designed to
   exceed 3.63 V even momentarily — applies to the new nodes as it does to
   `inb`.
4. **Set the receiver thresholds in the logic domain.** Reference the
   Schmitt thresholds and feedback to `VDD_LOGIC` / `GND_LOGIC` alone.
   `IN_DRV` remains the drive-domain observation point for the level
   shifter. Its high level is pulled up to `VDD_DRV` by `XMPBUF2`. The UVLO
   clamp (`x3`) acts on `OUT` downstream of `IN_DRV`, so the levels
   verdict can be read at `IN_DRV` even at the two cold low-line corners
   (`ss` and `sf`, -40 C, 2.97 / 4.50 V) where the clamp holds `OUT` low.
5. **Keep delay inside its bounds**: `propagation_delay` and `rise_fall_time`
   stay within §3 (< 50 ns nominal, < 25 ns stretch for delay). They stood at
   4.21 / 4.07 ns at `tt` / 27 C / 3.30 / 5.00 V before any change
   (`…-klt-sim-nominal-main.json`).

**Recommended topology.** A non-inverting CMOS Schmitt trigger of thin-oxide
devices between the `IN` pin and the existing inverter, supplied from
`VDD_LOGIC` only, its feedback ratio set for the band. The inverter
`XMNINV` / `XMPINV`, the pull-downs and the latch stay as they are: the
Schmitt's output drives the inverter's input and the pull-down `XMNPDA`
reads the same cleaned signal, so the latch still sees complementary
full-swing gates and the band is decided upstream of it. This is the
conventional circuit for decision record 0001's own reading — "the standard
convention for a simple CMOS/Schmitt input buffer built from the same rail
it's thresholding against (no extra reference generator needed)" — and it
introduces no device flavour the block does not already use.

**Interaction with the input pull-down (decision record 0032, proposed).**
Both changes land on the `IN` net and should be adopted in one netlist
re-spin. The 1 Mohm pull-down discharges the pin through the receiver's input
capacitance, and the Schmitt adds input gate area to it, so 0032's release
time (2.0–3.1 us to `VIL` with 2 pF on the pin) grows with the added
capacitance; and `OUT` then releases when the pin passes the falling
threshold, which sits below the present single trip point. Both figures are
to be measured on the pull-down bench with the two changes together, not
inferred from either alone.

## Alternatives considered

- **Leave the row unmet** — the zero-cost option: no netlist, layout or
  evidence moves, and the item-5 report keeps naming `input_hysteresis` as
  a failed row. Not chosen as the recommendation because it fixes item 5
  short of `met` for good and leaves `IN` with a single switching threshold
  (0.43 to 0.52 of `VDD_LOGIC` over the corners) that board-level noise near
  it crosses in either direction — the noise decision record 0001 added the
  band to reject. It stays the default until a design issue is funded:
  nothing here is adopted by itself.
- **Size a band out of the existing latch** — rejected. The pull-down gates
  are driven by full-swing logic (`in` and `inb`), so the latch flips where
  the inverter trips, in both directions; resistive ratios between pull-downs
  and the cross-coupled pair move that one trip point and add no
  state-dependent feedback to it. The measured nil band at all fifteen
  corners is this argument's evidence.
- **Feed the latch state back into the receiver** — rejected. Direct
  feedback from the drive-domain nodes (`nca`, `ncb`, `IN_DRV`) would make
  the receiver thresholds depend on `VDD_DRV`, contrary to constraint 4.
  Returning the latch state to the 3.3 V domain would require a
  level-shifting path that also meets §4's oxide constraints. The latch and
  `IN_DRV` are upstream of the UVLO clamp on `OUT`.
- **Relax the band or restate it as a worst-case range** — not this record's
  to make. `CLAUDE.md` forbids relaxing a ratified spec to make a result
  pass; whether 330 mV is the right number is a spec decision for the
  operator through the normal process, and the row keeps failing until
  either the receiver changes or decision record 0001 is superseded.

## Consequences

- **A design issue can lock to this scope**: a thin-oxide Schmitt front-end,
  `VDD_LOGIC`-referenced, sized so the band is >= 330 mV at typical with the
  rising threshold <= 0.7 x and the falling threshold >= 0.3 x
  `VDD_LOGIC` at every corner of the levels grid, verified by the transfer
  bench's own requests. The new thin-oxide devices join the 3.3 V group
  outside any DNWELL (`design/level-shifter-partition.md`, §2.4).
- **Delay.** The front-end adds one to two thin-oxide gate delays, and the
  output crossing moves by the threshold's offset from half the rail over
  the input slew — tens of picoseconds on the drive bench's 1 ns edges for
  an offset of a few hundred millivolts. Both are small against a 50 ns
  budget on a path that measures about 4 ns, but the rows are graded, so
  they are re-measured, not argued.
- **What an adopted change re-runs.** The netlists change, so every pin that
  names them moves:
  - *Design sources*: `design/netlist/level_shifter.spice` and
    `gate_driver_core.spice` re-netlisted; the item-1 and item-9 inventories
    re-audited and their envelopes re-minted.
  - *Layout*: `layout/gen_gate_driver_core.py` re-run for the added devices;
    DRC (curated deck, and the native-runset triage of #1189 / #1204–#1206
    re-read, since two of its real violations are DNWELL and guard-ring
    rules), LVS and ERC re-minted (items 2, 3, 4 and 11), the GDS pin moving
    with them.
  - *Schematic `klt sim` benches on the full block*: the transfer
    characteristic (levels, the fifteen-point characterisation and the
    typical row), the seven item-5 drive shards and the cold-lockout and
    lockout-hold replays, the core-drive bench that carries §5 Exceptions 2
    and 3, the 60-point oxide-safety bench that carries Exception 1, the
    logic-rail study (decision record 0029), the package-inductance study
    (0034) and the pull-down study if 0032 is ratified with it. The item-6
    Monte Carlo campaigns re-run against the new netlist. The standalone
    UVLO benches simulate `design/netlist/uvlo.spice` or their own study
    DUTs and do not move.
  - *Post-layout*: `klt pex` (item 7) and the two drive facets and the
    oxide-safety facet on the extracted DUT, no-RC and RC.
  - *Thin-oxide probes*: update the schematic and extracted oxide-safety
    benches to follow the Schmitt's internal nodes and the rewired gates of
    `XMNINV`, `XMPINV` and `XMNPDA`. Measure peak absolute gate-to-source,
    gate-to-drain and gate-to-bulk voltages for every new or rewired
    thin-oxide device across the oxide-safety sweep. Check these against the
    3.63 V ceiling and apply the existing overshoot allowance only to
    `inb` at the ratified `vlogic3p63v` condition. Report `inb` separately
    so its allowance cannot mask another excursion.
  - *Sign-off*: the manifest pins for items 1–4, 6–9 and 11, item 10's
    re-attestation, the item-5 envelopes and the tier report.
- **Three ratified exceptions are re-verified, not assumed.** Exception 1
  (`inb`, decision record 0015, <= 40 mV above the rail at `vlogic3p63v`)
  depends on how the inverter holds `inb` while the latch flips, and the
  inverter's input edge changes; Exceptions 2 and 3 (decision records 0013
  and 0007, the taper nodes and `IN_DRV` at the 6 V stretch rail) depend on
  the `IN_DRV` edge the `XCCOMP` stack was sized against. If any measured
  figure leaves its bound, that is a new decision record's finding, not a
  licence to edit the bound.
- **Cost is the reason to bundle.** Each of the receiver change, the
  pull-down (0032) and any UVLO reference change independently invalidates
  the same evidence chain. Landing the receiver in the same netlist re-spin
  as the pull-down, and after the UVLO decision, pays for one sweep rather
  than three.
- Until the change is ratified, implemented and measured, T1 item 5 stays
  `unmet` with `input_hysteresis` under `failed_rows`.
