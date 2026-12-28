# 0028: HV-device withstand ledger — §7's open gate-ceiling question is answered against the installed PDK source

- **Status**: proposed
- **Date**: 2026-12-21
- **Decided by**: Builder agent, issue #1194 (draft — **awaiting operator ratification**)
- **Extends**: `spec/gate-driver.md` §7 (bullet 1), §2.3 and §5; re-runs and
  widens the §7 finding of `design/device-characterization.md` (issue #5).
  **Supersedes**: none. **Changes no ratified bound**: §2.3's adopted 6.0 V
  ceiling, the three §5 exception bounds and every signoff grade are
  untouched, and no `sim/` evidence is added or edited.

## Context

`spec/gate-driver.md` §7 bullet 1 has carried since ratification that the
§2.3 6.0 V thick-oxide DC gate ceiling is "a deliberately cautious reading,
not a confirmed PDK number", to be re-verified against the PDK's
`.model`/techfile source before it became load-bearing for a DRC/LVS-clean
layout. The layout is now LVS `match` and DRC `clean` under the current
curated deck (`docs/ROADMAP.md`; that deck models no `_MV` rules, so this is
not a medium-voltage signoff), and the condition has arrived.

The answer already existed, but not where the spec can use it. Issue #5
found the model deck and the magic techfile silent, then stopped short of
`spec/` on purpose: "that is a decision-record question for a future spec
revision" (`design/device-characterization.md`, "§7"). No record was written,
and neither `spec/gate-driver.md` nor `spec/README.md` links the report.

The gap is wider than one bullet. `CLAUDE.md` asks that what the gf180mcu HV
devices can actually withstand be recorded in `spec/`. What exists is a
gate-ceiling number and excursions measured against it, spread over decision
records 0002–0007 and 0013–0015, with nothing that says which limit classes
are established, which are documented only, and which are not covered at
all. That distinction matters because simulation cannot establish
withstand here: ngspice enforces no gate limit and the deck carries no
rating parameter, so a clean run shows that an excursion stayed inside a
documented number, not that a device survives it.

## Decision

### 1. §7 bullet 1 is closed: the source is silent, and 6.0 V stays

Re-run on 2026-12-21 against the PDK revision this repo's tools actually
load: `~/.ciel/gf180mcuD`, open_pdks `f6eeac7d`, the install
`sim/harness/pdk.py` resolves. The batch fleet runs the same bytes: the
committed `klt sim` envelope
`sim/uvlo-trip-verification/klt/envelopes/20261213-c35b0902-klt-sim-uvlo-trip-cold-lockout.json`,
records its workers on `open_pdks f6eeac7d…` with `sm141064.ngspice`
content hash `sha256:f6f4a96e…`, the digest of the file grepped here. Issue
#5's line numbers belong to the older `c6d73a35` install and are not reused.

- **The model deck (M1) is silent.** No `vgs`, `vgmax`, `vmax`, `vdsmax`,
  `breakdown`, `reliab`, `tddb`, `rating` or `absolute` token in 47,741
  lines. The `nfet_06v0`/`pfet_06v0` cards are BSIM4 (`level=54`) I-V/C-V
  parameter sets. `nfet_05v0`/`pfet_05v0` are still thin wrappers whose only
  active element instantiates the `*_06v0` card (lines 46959–47014), which
  re-confirms §2.2 on this revision.
- **The 10 V deck (M2) is silent too.** `smbb000149.ngspice` holds the
  `nfet_10v0_asym`/`pfet_10v0_asym` models in a separate file that issue
  #5's search did not cover. Same nine search terms, zero hits.
- **Techfiles are silent.** In the magic techfile (M3) `breakdown`,
  `reliab`, `tddb` and `gate oxide` score zero hits; its `volt` hits are
  device-list comments, and its `6.6` and `3.63` hits are `defaultoverlap`
  geometry. The KLayout tech this repo's `klt` layout flow loads mentions
  "operating voltage" only as a PCell flavour selector (3.3 V, 5 V, 6 V).

The number §2.3 adopts is therefore a **documentation-derived limit**, not a
model-confirmed one. Its whole source is DRM §14.1.4.2 (D1), quoted by
§2.3:

> Maximum absolute value of DC voltage allowed between the gate and any
> other FET node (gate-node voltage) is 3.63V (for thin oxide), 6.5V/6V for
> 5V/6V process thick gate.

§2.3's 6.0 V ceiling, its reading of that sentence, and every bound drawn
from it are unchanged by this record.

### 2. Withstand ledger

One row per limit class. The source column gives what the PDK publishes,
re-fetched 2026-12-21 (D1–D7 under "Reproduce"), and explicitly labels
limits derived from those sources. "Deck" is the installed PDK (M1)
unless marked. `--` is the table's own "not listed". Read the triplets as MIN / TYP / MAX in source order.
Use the DRM operating limits for voltage checks. BVox, BVDSS, BVDSF,
junction breakdown and model `bv` describe behavior at breakdown.

| # | Limit class (devices) | Source and derived limits | Deck | This repo's simulation | Withstand is established today by |
|---|---|---|---|---|---|
| 1 | Thin-oxide gate node (`nfet_03v3`/`pfet_03v3`) | DC gate-node ceiling 3.63 V (D1 §14.1.4.2). Supply 3.3 V + 10 % (D1 §14.1.2). The latter section’s +10 % drain and gate clause applies to HV devices. The LV gate-node ceiling follows §14.1.4.2 (see interpretation below) | none found | [DR 0002](0002-level-shifter-oxide-safety-result.md) reports 1.88–2.78 V on the cascode-protected drains and a 3.66512 V thin-gate peak. [DR 0015](0015-predriver-inverter-overshoot-bound.md) measures 3.66533 V on the default `reltol=1e-4` grid and 3.66567 V at the binding corner with `reltol=1e-5`. The [extracted RC oxide bench](../../sim/level-shifter-oxide-safety-postlayout/records/20261123-135600-266b013.md) gives a maximum `vgate_thinox_max` of 3.64186 V across 60 corners. Exception 1 bounds the excursion to ≤ 40 mV above the rail (0003, 0015) | Documentation, for the ceiling only. Using the duty-cycle excursion allowance needs foundry TDDB data, which the open PDK does not carry; survival needs silicon |
| 2 | Thick-oxide gate node (`nfet_06v0`/`pfet_06v0`, and the `*_05v0` wrappers) | "6.5V/6V for 5V/6V process thick gate" (D1); **adopted 6.0 V** (§2.3, unchanged). Supply 5 V/6 V + 10 % (D1 §14.1.2), which also limits HV drain and gate voltages to +10 % of the operating reference. The gate-node checks use §14.1.4.2 and §2.3 (see interpretation below) | none found | Decision record 0004: taper nodes exceed 6.0 V at all 15 stretch-rail points and at none of the 4.5/5.0/5.5 V points. Exception 2 bounded at ≤ 175 mV (0005, 0013). Exception 3 on `IN_DRV` bounded at ≤ 10 mV, measured 6.00266 V (0006, 0007, 0014). Post-layout: 0019. These benches report node extrema. No bench extracts a per-device gate-to-drain differential through turn-off. Facet (b)'s flyback \|Vgd\| peak and duration are unmeasured (§6 item 4 below) | Documentation, for the ceiling only; as row 1 |
| 3 | Gate-oxide hard breakdown (BVox) | 3.3 V gate: NCH -- / −9 / −7 V, PCH 7 / 8.8 / -- V. 6 V gate: NCH -- / −16 / −12 V, PCH 12 / 16 / -- V (D4). D4 reports only negative gate bias for NCH and positive gate bias for PCH. It gives no BVox for positive NMOS gate drive as used here, or for negative PMOS gate drive | none found | Nothing: no testbench approaches it, and ngspice would not flag it — issue #5 biased every gate to its ceiling with no warning or clamp | Nothing beyond a documented breakdown point: no TDDB or margin data |
| 4 | Drain-to-source (Vds) | **Derived HV drain overshoot ceiling** (D1 §14.1.2): 1.1 × nominal supply, or 6.6 V for the 6 V option and 5.5 V for 5 V, using the conservative interpretation below. §14.1.4.1 relates hot-carrier degradation to Vds and time under stress. D6 gives separate punch-through (BVDSS) and field-assisted (BVDSF) breakdown measurements by geometry, tabulated below | none found | Nothing measures Vds as a limit. Facet (a)'s output-stage and level-shifter drains are biased by the drive rail (4.5–6.0 V) and the output swing; facet (b)'s diode sweep gives only the static clamp level at 1 A (row 5). The turn-off drain peak and its margin to the proposed 6.6 V ceiling are unmeasured | The derived ceiling gives a conservative comparison for HV drain voltage. A lifetime or safe operating area at a given Vds, current, temperature and duty cycle needs foundry reliability data or silicon stress testing |
| 5 | Drain/source-to-bulk junction | **Operating limit: none found.** *Breakdown*: N+/P- (6V NMOS) 8.5 / 11 / -- V; P+/N- (6V PMOS) -- / −10.5 / −8.5 V; 3.3 V N+/P- 7 / 11 / -- V, P+/N- -- / −10.5 / −6.5 V (D5) | The four diffusion-to-bulk diode models match the magnitudes of D5's **typical** figures: `diode_nd2ps_06v0` 11 V, `diode_pd2nw_06v0` 10.5 V, `diode_nd2ps_03v3` 11 V, `diode_pd2nw_03v3` 10.5 V | Facet (b): the `diode_pd2nw_06v0` clamp drops 0.8687–1.0418 V at 1 A (0011), giving a worst-corner DC clamp level of 6.0418 V at a 5.0 V cell. The transient junction bias is unmeasured. The same diode is reverse-biased at 5.0 V while the switch is on; that leakage is unmeasured | Nothing: no operating limit is published. Needs foundry reliability data, or silicon (facet (b)'s shuttle plan, 0012) |
| 6 | Well and DNWELL isolation | *Breakdown*, Nwell/P-Substrate: 10 / 14 / -- V (D5). **DNWELL-to-substrate and LVPWELL-to-DNWELL ratings: none found.** DRM §7.2 gives geometry and one placement rule — "Both 3.3V and 5V/6V transistors are not allowed in the same DNWELL" — and no voltage rating (D2) | `diode_nw2ps_06v0` has `bv` = 14 V, matching the D5 typical. `diode_nw2ps_03v3` has `bv` = 11 V. D5 gives one Nwell/P-substrate row for both comparisons. `diode_pw2dw` `bv` = 14.732 V and `diode_dw2ps` `bv` = 30.48 V, with no documented counterpart found | Nothing: no testbench biases a well or DNWELL junction. Layout keeps one `DNWELL_DRV` under the 31 thick-oxide MOS instances and the four thin-oxide devices outside every DNWELL (`design/netlist/gate_driver_core.spice`, `layout/README.md`), which satisfies the mixed-voltage placement guidance in DRM §7.2 Note 1. DN.1 (width), DN.2 (spacing) and DN.3 (substrate-tied guard ring) require separate geometry checks | Nothing for DNWELL; a documented breakdown point for Nwell/P-substrate. Needs foundry reliability data or silicon |
| 7 | `nfet_10v0_asym`/`pfet_10v0_asym` (10 V LDMOS) | §8.1/§8.2 at W/L = 25/0.6 (D7): BVDSS 13.2 / 14.5 / -- V (LDNMOS) and -- / −14.5 / −13.2 V (LDPMOS); `Idsat` at \|Vgs\| = 6 V, \|Vds\| = 10 V; `Ioff` at \|Vds\| = 11 V. **Gate-node ceiling, BVox and junction breakdown: none found** (D1 lists thin and 5 V/6 V thick gate only) | (M2): BSIM4 core plus a drift resistance, the model for the devices Appendix A lists under spec `SM-BB-000149` (D3); rating parameter: none found | Nothing: this repo never simulates them, and its harness never loads (M2) | Nothing beyond the documented breakdown figures. Needs characterization on (M2) first, then foundry reliability data or silicon |

**Interpreting DRM §14.1.2 (rows 1, 2 and 4).** D1 states the
nominal LV and HV supplies and a 10 % supply overshoot tolerance. It also
limits HV drain and gate voltages to 10 % above the maximum operating
voltages. That phrase is ambiguous about the reference for the 10 %.
Applying it once to the nominal 5 V and 6 V options gives 5.5 V and
6.6 V. Applying it to the already raised supply maximum (Vddmax) would
give 6.05 V and 7.26 V, respectively. D1 does not print these derived
numbers or explicitly distinguish the two readings. This record adopts
the lower, single-overshoot interpretation for the drain comparison.
This is consistent with §14.1.4.1's guidance to control supply voltage
within 10 % over Vdd and to limit the time spent above Vddmax across a FET.

For gates, the general HV clause of §14.1.2 supplies context for voltage
overshoot. It provides no gate-to-each-terminal DC rating or quantified
duty-cycle allowance. Section 14.1.4.2 specifically limits the absolute
DC differential between a gate and any other FET node and makes periodic
excursions dependent on TDDB lifetime and duty cycle. The design therefore
continues to check against the thin-oxide 3.63 V and adopted thick-oxide
6.0 V gate-node ceilings in spec §2.3. The general HV overshoot clause
does not grant an additional allowance on those differential ceilings.
The three exceptions in spec §5 retain their existing measured-excursion
bounds and evidence scope (§3).

**Drain breakdown (row 4).** D6 gives the following measurements. W/L is
drawn width/length in µm. The 5 V table has no BVDSF entry.

| Device option | Breakdown test | W/L (NCH, PCH) | NCH MIN / TYP / MAX (V) | PCH MIN / TYP / MAX (V) |
|---|---|---|---|---|
| 3.3 V | BVDSS | 10/0.28, 10/0.28 | 7 / 9 / -- | -- / −8.5 / −6.5 |
| 3.3 V | BVDSF | 210/0.28, 210/0.28 | 6.5 / 8.5 / -- | -- / −8.5 / −6.5 |
| 5 V | BVDSS | 10/0.6, 10/0.5 | 8.5 / 11 / -- | -- / −10.5 / −8.5 |
| 6 V | BVDSS | 10/0.7, 10/0.55 | 8.5 / 11 / -- | -- / −10.5 / −8.5 |
| 6 V | BVDSF | 200/0.36, 200/0.36 | 8.5 / 11 / -- | -- / −10.5 / −8.5 |

The wide-device BVDSF result is relevant to the core's lockout pulldown.
Its `XMPD` instance uses 800 parallel copies at W/L = 10/0.7 µm
(`design/netlist/gate_driver_core.spice`). Neither multiplying the width
nor comparing the drain voltage to the table qualifies that array for avalanche.

**Facet (b) §6 item 4.** DRM §14.1.2 (D1) sets a 10 % supply overshoot
tolerance and explicitly applies the 10 % bound to HV drain and gate
voltages. For the grounded-source `nfet_06v0` switch the drain voltage
also equals Vds. At a 5.0 V cell, the largest diode drop in the
[1 A DC sweep](../../sim/low-side-power-switch/records/20260818-011754-03afe04.md)
gives a static clamp level of 5.0 + 1.0418 = 6.0418 V. This is a floor
for the worst-case peak estimate. The sweep omits diode forward recovery
and the L·di/dt voltage across the commutation path. The 0.5582 V
difference to the proposed 6.6 V ceiling cannot establish transient margin.

Turn-off pulls the gate toward ground while the drain rises. At 0 V gate
and the static clamp level, the expected |Vgd| exceeds the adopted 6.0 V
DC gate-node ceiling by 41.8 mV. This is a pending facet (b) exception.
Its disposition requires simultaneous gate and drain waveforms to measure
peak drain voltage, peak |Vgd| and duration above 6.0 V. The bench
provides none of those quantities. DR 0012's shuttle plan includes a
measurement of the clamped drain voltage.
Lifetime at the flyback current, temperature and repetition rate still
requires reliability evidence. D1 §14.1.4.1 specifically identifies time
spent conducting at high Vds as a factor in hot-carrier degradation.

**Interpreting diode `bv` (rows 5–6).** The 10.5 V quoted in facet (b)
§5.3 and DR 0011 for `diode_pd2nw_06v0` matches the magnitude of D5's
typical P+/N− breakdown. At 5.0 V reverse bias the difference to the
smallest specified breakdown magnitude (8.5 V) is 3.5 V. For the
Nwell/P-substrate junction only the 6 V diode model matches D5's typical.
Use the D5 column for a published breakdown value. The model parameter
alone gives no guaranteed minimum or operating limit.

Oxide and junction breakdown tables (D4, D5). The 3.3 V junction rows carry
no unit in the source.

| BVox | XTORs | Gate | MIN | TYP | MAX | Units |
|---|---|---|---|---|---|---|
| BVox | NCH (NE2) | 3.3V GATE | -- | −9 | −7 | V |
| BVox | PCH (PE2) | 3.3V GATE | 7 | 8.8 | -- | V |
| BVox | NCH (NE2) | 6V GATE | -- | −16 | −12 | V |
| BVox | PCH (PE2) | 6V GATE | 12 | 16 | -- | V |

| Junction | MIN | TYP | MAX | Units |
|---|---|---|---|---|
| N+ / P- (3.3V NMOS) | 7 | 11 | -- | |
| P+ / N- (3.3V PMOS) | -- | −10.5 | −6.5 | |
| N+ / P- (6V NMOS) | 8.5 | 11 | -- | V |
| P+ / N- (6V PMOS) | -- | −10.5 | −8.5 | V |
| Nwell/P-Substrate | 10 | 14 | -- | V |

### 3. What the three gate-ceiling exceptions claim

Exceptions 1–3 (§5; decision records 0003/0015, 0005/0013 and
0006/0007/0014) are claims about **excursions measured in simulation
relative to a documentation-derived ceiling**. Each bound says how far the
simulated node went past a documented number. None says whether the device
survives the excursion: ngspice enforces no gate limit and the deck carries
no rating parameter (§1), so simulation cannot answer that. None of the
three invokes the DRM's duty-cycle TDDB allowance, and §2.3 declines it.

The operator's ruling on the three facet (a) bounds (40 mV, 175 mV and
10 mV) and on the facet (b) flyback excursion is recorded in §4. For a
catalog comparison, the ST ULN2064B specifies a maximum clamp-diode
forward drop of 1.75 V at 1 A. The comparable quantity here is the
simulated 0.8687–1.0418 V drop above the cell rail. The output-pin specification
provides no evidence for internal gate-oxide lifetime or for the pending
facet (b) flyback exception. [ST ULN2064B datasheet, electrical characteristics](https://www.st.com/resource/en/datasheet/uln2064b.pdf)

Simulation evidence the ledger cites, all committed and unchanged:
`sim/level-shifter-oxide-safety/` (and `-postlayout/`),
`sim/gate-driver-core-drive/` (and `-postlayout/`, `-with-uvlo/`,
`-with-uvlo-postlayout/`), `sim/device-mv-fet/`,
`sim/low-side-power-switch/`.

### 4. Operator ruling on the gate-stress exceptions (2026-12-23)

@rjwalters ruled on 2026-12-23, in attended `/fleet:decide` round
`20261223-r49` (`r48-p10`), at head
`3b7defbcfb80494baa9101fbc42cec18d6c73252`
([ruling](https://github.com/2AMLogic/gf180-gate-driver/pull/1238#issuecomment-8016359259)):

- The three existing gate-stress exceptions (40 mV, 175 mV and 10 mV) carry
  forward unchanged as simulation-only claims with no lifetime rating.
- The new 41.8 mV flyback excursion (facet (b) §6 item 4) is **not
  accepted**. It stays pending transient waveforms.

This ruling does not change the status of this record.

### Reproduce

Against the PDK this repo resolves, from the repo root. Line numbers are
specific to the digests below.

```bash
PDK="$(python3 sim/run_corners.py --print-env | sed -n 's/^export GF180_PDK_PATH="\(.*\)"$/\1/p')"
cat "$PDK/SOURCES"                            # open_pdks f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7
D="$PDK/libs.tech/ngspice/sm141064.ngspice"   # (M1)
H="$PDK/libs.tech/ngspice/smbb000149.ngspice" # (M2)
T="$PDK/libs.tech/magic/gf180mcuD.tech"       # (M3)
sha256sum "$D" "$H" "$T"   # f6f4a96e… / 8a8d44d5… / f0c3a445…
wc -l "$D" "$H" "$T"       # 47741 / 794 / 4235
grep -c -i -E 'vgs|vgmax|vmax|vdsmax|breakdown|reliab|tddb|rating|absolute' "$D" "$H" || true   # 0 / 0
grep -c -i -E 'breakdown|reliab|tddb|gate oxide' "$T" || true                           # 0
grep -n -E '^\.subckt (nfet|pfet)_0[56]v0 ' "$D"    # 46959 46973 46987 47001
grep -n -E '^m0 d g s b (nfet|pfet)_06v0 ' "$D"     # 46971 46985 46999 47013
awk '/^\.model /{n=$2} /^[[:space:]]*[+][[:space:]]*bv=/{print NR": "n" "$2}' "$D"
```

Documentation, fetched 2026-12-21. The CSVs are under
`docs/analog/spice/elec_specs/tables_clear/` in `google/gf180mcu-pdk` (`main`
at `de3240d7`).

- **D1** DRM §14.1 Chip Operating Conditions (§14.1.2, §14.1.4.1, §14.1.4.2) —
  <https://gf180mcu-pdk.readthedocs.io/en/latest/physical_verification/design_manual/drm_14_1.html>
  ([source at de3240d7](https://github.com/google/gf180mcu-pdk/blob/de3240d7/docs/physical_verification/design_manual/drm_14_1.rst))
- **D2** DRM §7.2 Dnwell —
  <https://gf180mcu-pdk.readthedocs.io/en/latest/physical_verification/design_manual/drm_07_03.html>
  ([rule table at de3240d7](https://github.com/google/gf180mcu-pdk/blob/de3240d7/docs/physical_verification/design_manual/tables_clear/11_DNWELL28.csv))
- **D3** DRM Appendix A, Device List for Model and LVS Deck —
  <https://gf180mcu-pdk.readthedocs.io/en/latest/physical_verification/design_manual/drm_15.html>
- **D4** Elec-spec §5.4 Oxide Breakdown Voltage —
  `5_General_Specification4.csv`
- **D5** Elec-spec §5.5 Junction Breakdown Voltage —
  `5_General_Specification5.csv`
- **D6** Elec-spec §2.0 MV (6 V) `2_Medium_Voltage_Devices6v.csv`, §3.0 MV
  (5 V) `3_Medium_Voltage_Devices5v.csv`, §1.0 LV `1_Low_Voltage_Devices.csv`
- **D7** Elec-spec §8.1 LDNMOS (10.0 V) `8_LDMOS1.csv`, §8.2 LDPMOS
  (10.0 V) `8_LDMOS2.csv`

## Alternatives considered

- **Leave the finding in `design/`** — the report defers to a decision
  record by its own text, and `CLAUDE.md` names `spec/` as the home for
  withstand knowledge.
- **Raise the adopted ceiling from 6.0 V to 6.5 V** — relaxes a ratified
  bound, which agents do not do; and a silent source gives nothing new to
  relax it against.
- **Characterize the 10 V asymmetric devices now** — new device work for a
  block nobody has planned. The ledger only needs to say what is and is not
  established for them.
- **Use model validity as an operating ceiling.** The proposed sky130 gate
  driver grades SOA.1 and SOA.2 per operating point against published
  per-terminal VDS, VGS and VBS model-validity ranges (§§3.1–3.4 of its
  [target spec](https://github.com/2AMLogic/sky130-gate-driver/blob/79d4320/spec/target-spec.md)).
  GF180's model guide gives device dimensions and bias conditions for
  extraction and comparison to measured data. For example, its 6 V Idsat
  comparison sets Vbs = 0 and uses 6 V magnitudes for Vgs and Vds. These
  test conditions supply no corresponding terminal-validity ranges for
  rows 4–6. This ledger uses D1's explicit drain rule and leaves
  junction and isolation operating limits open. [GF180 model guide §2.1](https://github.com/google/gf180mcu-pdk/blob/de3240d7/docs/analog/model_parameters/LV/LV_2_1.rst),
  [§2.5](https://github.com/google/gf180mcu-pdk/blob/de3240d7/docs/analog/model_parameters/LV/LV_2_5.rst).
- **Reword the `bv` = 10.5 V sentence in facet (b) §5.3 and decision record
  0011** — not chosen. Both are ratified; this record notes the
  typical-versus-minimum reading beside them instead.

## Consequences

- §7 bullet 1 is no longer open, and a reader of the spec is one pointer
  from the answer. §2.3's ceiling, every exception bound and every signoff
  grade are unchanged, so no testbench, corner set or `sim/` record changes
  and nothing is re-run.
- The three exceptions are now scoped for what they are: simulation claims
  against a documentation ceiling. A bound on an excursion cannot be read as
  a demonstrated survival margin.
- Facet (b) §6 item 4 stays open. The 1 A DC clamp level establishes
  neither transient margin to the proposed 6.6 V drain ceiling nor the
  peak and duration of the expected gate-to-drain excursion. The 8.5 V
  minimum BVDSS and BVDSF figures in D6 characterize breakdown of the test
  devices. Repetitive-flyback lifetime still needs reliability evidence.
- The ledger is a snapshot of the PDK revision named in §1. A deck whose
  digest differs from `f6f4a96e…` needs the "Reproduce" block re-run before
  its line numbers are trusted.
- Ratification is the operator's. Until then this record is a draft, and
  the pointer in §7 says so.

### For a future CAN or LIN block

This does not reopen the CAN rejection (`README.md`). For anyone weighing
such a block later, the ledger says:

- **Drain, junction and isolation (rows 4–6).** The conservative reading
  of D1 §14.1.2 gives derived HV drain overshoot ceilings for the 5 V
  and 6 V options. D1–D7 supply no junction or well
  operating limit and no drain safe operating area for repetitive bus
  faults. A future block would need foundry qualification data or silicon
  stress measurements for its voltage, current, temperature and duty cycle.
- **No published gate-node ceiling covers a 10 V device.** DRM §14.1.4.2
  lists thin and 5 V/6 V thick gate only; the LDMOS tables characterize at
  \|Vgs\| = 6 V (D7). A ceiling would have to come from the foundry.
- **The 10 V asymmetric devices are untested here (row 7).** A model deck
  exists in the installed PDK, but this repo has never loaded it. Closing
  the row starts with a device-level sweep on (M2), like issue #5's on
  (M1), and that gives electrical behavior, not withstand.
- **No row covers a CAN bus node.** By `README.md`'s own arithmetic (roughly
  ±12 V bus common-mode, fault tolerance well beyond 6 V), the largest
  documented breakdown minimum in the ledger, 13.2 V for LDNMOS, is not an
  operating limit and leaves no margin.
