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
newest committed `klt sim` envelope,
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

One row per limit class. "Documented" is what the PDK publishes, re-fetched
2026-12-21 (D1–D7 under "Reproduce"); "Deck" is the installed PDK (M1)
unless marked. `--` is the table's own "not listed". **Every breakdown
figure here (BVox, BVDSS, junction, `bv`) is a breakdown rating, not an
operating limit.**

| # | Limit class (devices) | Documented number, and source | Deck | This repo's simulation | Withstand is established today by |
|---|---|---|---|---|---|
| 1 | Thin-oxide gate node (`nfet_03v3`/`pfet_03v3`) | DC gate-node ceiling 3.63 V (D1); supply 3.3 V + 10 % (D1) | none found | Decision record 0002: cascode-protected thin-oxide drains 1.88–2.78 V at all 60 points; the worst thin-oxide gate node reaches 3.66533 V at the +10 % logic corner. Exception 1 bounded at ≤ 40 mV above the rail (0003, 0015). Post-layout: 0019 | Documentation, for the ceiling only. Using the duty-cycle excursion allowance needs foundry TDDB data, which the open PDK does not carry; survival needs silicon |
| 2 | Thick-oxide gate node (`nfet_06v0`/`pfet_06v0`, and the `*_05v0` wrappers) | "6.5V/6V for 5V/6V process thick gate" (D1); **adopted 6.0 V** (§2.3, unchanged); supply 5 V/6 V + 10 % (D1) | none found | Decision record 0004: taper nodes exceed 6.0 V at all 15 stretch-rail points and at none of the 4.5/5.0/5.5 V points. Exception 2 bounded at ≤ 175 mV (0005, 0013). Exception 3 on `IN_DRV` bounded at ≤ 10 mV, measured 6.00266 V (0006, 0007, 0014). Post-layout: 0019 | Documentation, for the ceiling only; as row 1 |
| 3 | Gate-oxide hard breakdown (BVox) | 3.3 V gate: NCH -- / −9 / −7 V, PCH 7 / 8.8 / -- V. 6 V gate: NCH -- / −16 / −12 V, PCH 12 / 16 / -- V (D4). A row for any other gate: none found | none found | Nothing: no testbench approaches it, and ngspice would not flag it — issue #5 biased every gate to its ceiling with no warning or clamp | Nothing beyond a documented breakdown point: no TDDB or margin data |
| 4 | Drain-to-source (Vds) | **Operating limit: none found.** Supply rule only, Vddmax + 10 %, i.e. 6.6 V / 5.5 V / 3.63 V (D1 §14.1.2); §14.1.4.1 is HCI guidance with no number. *Breakdown*, BVDSS: 6 V and 5 V NCH 8.5 / 11 / -- V, PCH -- / −10.5 / −8.5 V; 3.3 V NCH 7 / 9 / -- V, PCH -- / −8.5 / −6.5 V (D6) | none found | Nothing measures Vds as a limit. Facet (a)'s output-stage and level-shifter drains are biased by the drive rail (4.5–6.0 V) and the output swing; facet (b)'s switch drain is clamped at ≈ 6.04 V (row 5) | Nothing: no operating limit is published. Needs foundry reliability data or silicon |
| 5 | Drain/source-to-bulk junction | **Operating limit: none found.** *Breakdown*: N+/P- (6V NMOS) 8.5 / 11 / -- V; P+/N- (6V PMOS) -- / −10.5 / −8.5 V; 3.3 V N+/P- 7 / 11 / -- V, P+/N- -- / −10.5 / −6.5 V (D5) | Standalone diodes carry `bv`, equal to the table's **typical** in every matched row: `diode_nd2ps_06v0` 11 V, `diode_pd2nw_06v0` 10.5 V, `diode_nd2ps_03v3` 11 V, `diode_pd2nw_03v3` 10.5 V | Facet (b): the `diode_pd2nw_06v0` clamp drops 0.8687–1.0418 V at 1 A (0011), so the switch drain sits at ≈ 6.04 V, about 2.46 V under the documented 8.5 V minimum — arithmetic, not a design claim. The same diode is reverse-biased at 5.0 V while the switch is on; that leakage is unmeasured | Nothing: no operating limit is published. Needs foundry reliability data, or silicon (facet (b)'s shuttle plan, 0012) |
| 6 | Well and DNWELL isolation | *Breakdown*, Nwell/P-Substrate: 10 / 14 / -- V (D5). **DNWELL-to-substrate and LVPWELL-to-DNWELL ratings: none found.** DRM §7.2 gives geometry and one placement rule — "Both 3.3V and 5V/6V transistors are not allowed in the same DNWELL" — and no voltage rating (D2) | `diode_nw2ps_06v0` `bv` = 14 V (the typical). `diode_pw2dw` `bv` = 14.732 V and `diode_dw2ps` `bv` = 30.48 V, with no documented counterpart found | Nothing: no testbench biases a well or DNWELL junction. Layout keeps one `DNWELL_DRV` under the twenty thick-oxide devices and the four thin-oxide devices outside every DNWELL (`layout/README.md`), which satisfies DRM §7.2 | Nothing for DNWELL; a documented breakdown point for Nwell/P-substrate. Needs foundry reliability data or silicon |
| 7 | `nfet_10v0_asym`/`pfet_10v0_asym` (10 V LDMOS) | §8.1/§8.2 at W/L = 25/0.6 (D7): BVDSS 13.2 / 14.5 / -- V (LDNMOS) and -- / −14.5 / −13.2 V (LDPMOS); `Idsat` at \|Vgs\| = 6 V, \|Vds\| = 10 V; `Ioff` at \|Vds\| = 11 V. **Gate-node ceiling, BVox and junction breakdown: none found** (D1 lists thin and 5 V/6 V thick gate only) | (M2): BSIM4 core plus a drift resistance, the model for the devices Appendix A lists under spec `SM-BB-000149` (D3); rating parameter: none found | Nothing: this repo never simulates them, and its harness never loads (M2) | Nothing beyond the documented breakdown figures. Needs characterization on (M2) first, then foundry reliability data or silicon |

Three things the table records that the repo did not record before:

- **Rows 4–6 are the gap.** The PDK's only device-level operating limits
  are its gate-node limits. For a drain, a junction or an isolation well it
  publishes breakdown figures, and for the drain one supply rule. DRM
  §14.1.2 (D1):

  > The nominal power supply voltage for this 0.18 μm HV process is 3.3V for
  > LV and 5V/6V for HV devices with a supply overshoot tolerance of 10%. …
  > it is important to control the power supply voltage so that it does not
  > exceed Vddmax.
  > Similarly high voltage case drain and gate voltages shall not exceed
  > more that 10% from the maximum operating voltages.

  Vddmax + 10 % is 6.6 V for the 6 V option, 5.5 V for 5 V and 3.63 V for
  3.3 V — also the bias at which the elec-spec tables characterize `Ioff`
  (D6). It is supply guidance. No drain, junction or well operating limit
  was found in D1–D7.
- **The deck's `bv` is a typical, not a minimum.** `spec/low-side-power-switch.md`
  §5.3 and decision record 0011 read "`bv` = 10.5 V" off `diode_pd2nw_06v0`
  and concluded that 5.0 V reverse "is well inside breakdown". That still
  holds against the documented 8.5 V minimum, with 3.5 V of margin, but the
  number those two ratified texts quote is the typical column. This record
  notes it and edits neither.
- **Facet (b) §6 item 4** — which rule governs the ≈ 6.04–6.1 V clamped
  drain — is the consumer of row 5. Row 5 is the documentation half of
  that item: no operating limit is published; the documented breakdown
  minima are 8.5 V (6 V junctions) and 10 V (Nwell/P-substrate); the supply
  rule and the HCI guidance are the only other drain guidance. Decision
  record 0012 left this half open as "a documentation-research task, not a
  measurement one". Item 4's other half, the bound, stays open: no rule is
  published to bound it.

The two breakdown tables, verbatim (D4, D5). The 3.3 V junction rows carry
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

Simulation evidence the ledger cites, all committed and unchanged:
`sim/level-shifter-oxide-safety/` (and `-postlayout/`),
`sim/gate-driver-core-drive/` (and `-postlayout/`, `-with-uvlo/`,
`-with-uvlo-postlayout/`), `sim/device-mv-fet/`,
`sim/low-side-power-switch/`.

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
- **D2** DRM §7.2 Dnwell —
  <https://gf180mcu-pdk.readthedocs.io/en/latest/physical_verification/design_manual/drm_07_03.html>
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
- **Write "none found" for every drain and junction row** — not chosen. A
  DRM-only reading finds no Vds or junction number, and DRM §14.1 has none.
  The elec-spec tables are a different document, and re-reading them found
  published BVDSS and junction-breakdown figures. A ledger row must cite a
  documented number where one exists, labelled as breakdown rather than as
  an operating limit.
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
- The repo now records that the PDK's only device-level operating limits
  are its gate-node limits. Drain, junction and isolation withstand rest on
  one supply rule and on breakdown figures. Both facets' recorded drain
  biases (the 6.0 V rail, facet (b)'s ≈ 6.04 V clamp) sit below the
  worst-case column of every published breakdown figure. That is a
  statement about breakdown, not about an operating limit, and none is
  published for those nodes.
- Facet (b) §6 item 4 gains its documentation half here. Its bound half
  stays open, because no operating rule is published to bound it.
- The ledger is a snapshot of the PDK revision named in §1. A deck whose
  digest differs from `f6f4a96e…` needs the "Reproduce" block re-run before
  its line numbers are trusted.
- Ratification is the operator's. Until then this record is a draft, and
  the pointer in §7 says so.

### For a future CAN or LIN block

This does not reopen the CAN rejection (`README.md`). For anyone weighing
such a block later, the ledger says:

- **Unestablished, and not answerable from public documentation: any
  operating limit on a drain, a junction or an isolation well (rows 4–6).**
  Foundry reliability data would close it, or silicon.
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
