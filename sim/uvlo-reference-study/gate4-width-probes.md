# Gate 4 resistor-block measurements, 2026-12-21

These are excerpts from scratch GDS, `klt gen`, `klt drc --engine both` and
`klt extract` reports for the [gate 4 correction](README.md#gate-4-correction-at-runset-widths-2026-12-21).
All dimensions are in µm. The electrical lengths labelled *model* come from
the committed nominal 27 °C, `res_typical` arithmetic in the gate-2 trip
netlist header, re-solved for the device class the installed node builds.

## Pinned inputs

| Input | Revision or SHA-256 |
|---|---|
| klt | `0.10.10.dev246+gee6e74a21e78` (`ee6e74a21e78c4a4903c4823cc376e0f5fd8fba7`) |
| KLayout Python / standalone native runset | 0.30.14 / 0.30.12 |
| gf180mcuD open_pdks | `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7` |
| klt gf180mcu deck | `7c0dac6079468624089ff27ed55de0b45b9718653d7798c26fff1833df1f848c` |
| Native entry script `libs.tech/klayout/tech/drc/gf180mcu.drc` | `e7c7d2597890cfcb4cf0e5312f5652051a119fb3e1cc1772a6e5c04594bc65d8` |
| Included rule files `rule_decks/pres.rb` / `hres.rb` | `4a2d2806dad4e876f3629283caba67be8c3f00af10b2db36c6329dfb9bf37ff8` / `eaed4ddef8806d65425512a409a2f7dcdcbe2325a10e797a3cadcecdf9fedd4e` |
| Models `libs.tech/ngspice/sm141064.spice` | `f6f4a96e18fc5ad11270ad3451aaecc7ac37fc81eb61e15b0d7d94c7bc594a24` |
| Node description `.config/nodeinfo.json` / LVS runner `run_lvs.py` | `0097007c4c68a7a9d47e2281893156a9a1e63e00986ec36b6ee088d66afa983d` / `2efe3199e67b6693ccd8b2817a0aa341b76e9b3d10d1413f9484f81fc896c9d5` |

## Which high-sheet device the node builds

The gf180mcuD install offers the high-sheet p+ poly resistor at
**1 kΩ/sq only**. Its node description reads “2fF MiM + 1k high sheet rho
poly”; its LVS runner binds variants A to D to `poly_res=1K`; its magic
techfile and netgen setup define `ppolyf_u_1k` and `ppolyf_u_1k_6p0` and no
2k device. The model deck does carry a `ppolyf_u_2k_6p0` subcircuit at
2000 Ω/sq and the LVS deck a `poly_res=2k` branch, which is how the gate-2
trip netlist came to price `Rfb` and `Rdet` at 2 kΩ/sq (#1234). This study
prices them at the node's 1000 Ω/sq.

`klt gen res_array` draws the same geometry for `flavor` `1k`, `2k` and
`3k`: Poly2, SAB, RES_MK, RESISTOR (62/0), contacts and Metal1, with no
Pplus. The flavour string fixes no geometry; the device class is chosen at
extraction by `poly_res`, whose deck default is `1k`.

## Fold and device recognition

Each probe has sixteen 80 µm units, eight per row, with 0.5 µm spacing and
no dummies. As in the layout generator, units are independent at this stage.
Strip area is `16 × 80 × W`. Block area includes both contacted ends and the
unused space within the generator's bounding box. The high-sheet block was
measured before surrounding it with a shared voltage-domain marker.

| Flavour and width rule | W | Bbox (µm) | Strip (µm²) | Bbox (µm²) | Bbox / strip | Extracted devices |
|---|---:|---|---:|---:|---:|---|
| base, PRES.1 ≥ 0.8 | 0.8 | 651.82 × 2.44 | 1,024 | 1,590.44 | 1.553 | 16 × `ppolyf_u`, 35 kΩ each |
| base, PRES.1 ≥ 0.8 | 1.0 | 651.82 × 2.84 | 1,280 | 1,851.17 | 1.446 | 16 × `ppolyf_u`, 28 kΩ each |
| 1k, HRES.2 ≥ 1.0 | 1.0 | 651.82 × 2.84 | 1,280 | 1,851.17 | 1.446 | 16 × `ppolyf_u_1k_6p0`, 80 kΩ each, at the deck default `poly_res`. Outside Dualgate, 16 × `ppolyf_u_1k`. |

All three curated DRC reports have zero markers. Each native report has
one of each die-density marker (DCF.1b, M1.4, M2.4, M3.4, M4.4, M5.4,
MT.3). The table gives **all additional native markers**.

| Fixture | Native device-local markers |
|---|---|
| Base at 0.8 and at 1.0, each | PP.9 ×16, PRES.5 ×16, PRES.6 ×48. PRES.1 clears. |
| 1k at 1.0 inside Dualgate | None. The stream has zero Pplus shapes (31/0). |
| Same 1k fixture with Pplus added around the contacts as a control | HRES.4 ×16, HRES.8 ×32, HRES.9 ×16, HRES.10 ×64, HRES.12a ×16. HRES.2 clears. Curated DRC still has zero markers. |

The first HRES selection in `hres.rb` requires Poly2 interacting with
Pplus, SAB and RES_MK. The next selects the RESISTOR-marked bodies. With
Pplus absent the runset has no such bodies to check, so the empty native
report on the generated block is not a clean result. The LVS deck needs no
Pplus: it selects the 6 V high-sheet body by Poly2, SAB, RES_MK, RESISTOR
and Dualgate alone, which is why the block still extracts. The control
changes only the implant at the heads and makes the selection observable.
It does not model a repaired primitive. The installed PDK's own
`draw_ppolyf_u_high_Rs_res` draws Pplus at both heads. The missing heads
are filed as [klayout-tools#10214](https://github.com/2AMLogic/klayout-tools/issues/10214);
the base flavour's implant and SAB overlaps are
[klayout-tools#10168](https://github.com/2AMLogic/klayout-tools/issues/10168).

### Repeat the scratch probes

Use a scratch directory, the pinned klt environment and the installed
gf180mcuD PDK. The extra 2 µm around the high-sheet block on Dualgate (55/0)
selects the 6 V substrate variant. DNWELL is absent.

```sh
for spec in 'base08 generic 0.8' 'base1 generic 1' 'high1k 1k 1'; do
  set -- $spec
  klt gen res_array --pdk gf180mcuD --cell-name "$1" -o "$1.gds" --format json \
    --params "{\"flavor\":\"$2\",\"width_um\":$3,\"length_um\":80,\"num\":16,\"rows\":2,\"spacing_um\":0.5,\"dummy\":0}" > "$1.gen.json"
done
python - <<'PY'
import klayout.db as db
layout = db.Layout()
layout.read("high1k.gds")
cell = layout.top_cell()
cell.shapes(layout.layer(55, 0)).insert(cell.bbox().enlarged(round(2 / layout.dbu)))
layout.write("high1k_6v.gds")
contacts = db.Region(cell.begin_shapes_rec(layout.layer(33, 0)))
cell.shapes(layout.layer(31, 0)).insert(contacts.sized(round(0.20 / layout.dbu)))
layout.write("high1k_heads.gds")
PY
for block in base08 base1 high1k_6v high1k_heads; do
  klt drc "$block.gds" --engine both --deck gf180mcu --pdk gf180mcuD \
    --deck-var threads=2 --deck-var workers=1 --deck-var run_mode=deep \
    --format json > "$block.drc.json" || [ "$?" -eq 3 ] || exit 1
  jq '.reports | map_values({status, rule_counts})' "$block.drc.json"
done
for block in base08 base1 high1k high1k_6v; do
  klt extract "$block.gds" --deck gf180mcu --pdk gf180mcuD \
    -o "$block.spice" --format json > "$block.ext.json"
  jq '{device_counts, unit: .devices[0].params}' "$block.ext.json"
done
```

## Per-resistor block areas

The following GDS bounding boxes (areas in µm², rounded to the nearest µm²)
supply the sums in the study. Each distinct geometry was drawn. For sheet
sizing, use the fold in `layout/gen_gate_driver_core.py::resistor_array_params`
with the specified width and sheet resistance. Start with `L = R × W / Rs`
and `N = ceil(L / 80)`. For integral L, increase N to the first divisor of L.
For the model column, the five base resistors keep the gate-2 netlist lengths
and `Rfb`/`Rdet` take the lengths the same arithmetic gives
`ppolyf_u_1k_6p0` at `r_width=1u`: `rsh` 1000, `r_dw` 0.0148 µm, `r_dl`
3.85e-5 µm, end sheet 85.45 Ω/sq. That yields 48,610.635 µm for `Rfb` and
19,444.153 µm for `Rdet`, with `N = ceil(L / 80)`.
Pass `num=N`, `rows=ceil(N / 8)`, `length_um=round(L / N, 6)`, the tabulated
width and flavour to the probe command above, keeping zero dummies, 0.5 µm
spacing and the generator's default grid snap. Read the bbox before any
domain marker. Thus partially filled rows and shorter units carry their own
area cost.

| Candidate device | All base 0.8 (PRES.1) | All base 1.0 (PRES.1) | 1k 1.0 (HRES.2), sheet sizing | Model lengths, all 1.0 (PRES.1 / HRES.2) |
|---|---:|---:|---:|---:|
| Rsa, Rsb (each) | 794 | 1,136 | — | 1,079 |
| Rp | 78 | 113 | — | 106 |
| R1 | 2,705 | 3,934 | — | 3,960 |
| R2 | 1,376 | 1,961 | — | 1,766 |
| Rdet | 56,288 | 82,075 | 29,228 | 28,207 |
| Rfb | 139,994 | 204,399 | 72,117 | 69,337 |

For reference, the same two blocks priced at 2 kΩ/sq, the sheet value the
gate-2 trip netlist assumed, draw 14,627 and 13,687 µm² for `Rdet` and
36,339 and 34,635 µm² for `Rfb`. The installed node does not build that
device.

| Present device | As drawn at 0.42 (below PRES.1), µm² | Base 0.8 (PRES.1), µm² | Base 1.0 (PRES.1), µm² |
|---|---:|---:|---:|
| Rref (800 kΩ) | 821 | 2,358 | 3,623 |
| R1 (880 kΩ) | 907 | 2,671 | 3,612 |
| R2 (200 kΩ) | 210 | 578 | 840 |
| Rfb (16 MΩ) | 16,061 | 45,309 | 65,665 |

The as-drawn column uses `source_netlist.resistors_drawn[].bbox_um` in
the [committed provenance](../../layout/gate_driver_core.provenance.json).
The eleven `x3_` MOS entries in `placement` sum to 15,994.18 µm² in all
three present-UVLO comparisons. Totals use the unrounded entries.
