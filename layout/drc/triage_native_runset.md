# DRC triage: the PDK's own runset on the committed layout (issue #1189)

The committed DRC verdict for `layout/gate_driver_core.gds` is `clean` under
klt's curated `gf180mcu` deck. That deck transcribes part of the design rule
manual. The PDK also ships its own KLayout runset
(`libs.tech/klayout/tech/drc/gf180mcu.drc`), which the curated verdict never
ran. This note records what that runset reports on the same GDS and classifies
every rule id it raises.

**Result: 1,825 markers in 17 rule ids. Eight ids are real violations in the
committed layout (1,813 markers), one is an artifact of how the runset derives
a MiM plate (4 markers), and eight are die-level density rules that do not
apply to a bare block (8 markers). None is left unresolved.** Both
medium-voltage ids, `DV.1` and `DF.18`, are real.

**Update (#1204, 2026-12-22).** `DV.1` and `DF.18` are fixed. A fresh record
on the regenerated GDS (`sha256:03ec0da6…`, see "The fix" below) has 1,821
markers in the same 15 remaining ids, with the same count for each, and no id
that the record below did not already carry:
`layout/drc/reports/gate_driver_core/20261222-000141-03bf5bb.drc-both.json`
(klt `0.10.11.dev49+g1eeaac579d13`, same PDK, same curated deck, same runset
tree and KLayout binary as the record below; the curated half is `clean`).

**Update (#1206, 2026-12-22).** `DF.9` and `DBU` are fixed too. A fresh
record on the regenerated GDS (`sha256:716bee57…`, see "The fix (#1206)" under
each id below) has **1,417 markers in the same 13 remaining ids**, with the
same count for each, and no id that the #1204 record did not already carry:
`layout/drc/reports/gate_driver_core/20261222-034143-7c35df1.drc-both.json`
(klt `0.10.11.dev103+gaeafef23df22`, same PDK, same curated deck, same runset
tree and KLayout application as the records above; the curated half is
`clean`). The rest of this note still describes the #1189 record and the GDS
it measured (`sha256:15fa5b64…`), which stays as the classification of the
other 13 ids.

Nothing in the layout, the curated deck, `spec/` or the signoff manifest
changes here. The real violations are filed as #1204, #1205 and #1206.

## The recorded run

```
python3 layout/drc/run_drc.py layout/gate_driver_core.gds --engine both \
    --pdk gf180mcuD --deck-var threads=2 --deck-var workers=1 --deck-var run_mode=deep
```

`--engine both` runs the curated deck and the PDK runset on the same file and
writes one cross-check envelope:
`layout/drc/reports/gate_driver_core/20261221-162417-1dd5bc6.drc-both.json`.

| Pinned | Value |
|---|---|
| Layout | `layout/gate_driver_core.gds`, `sha256:15fa5b64581549a8c46e60f0f7b444bbb0af77a5e98365ee5c655ca3730bf4aa`, stream dbu 0.0005 um |
| klt | `0.10.10.dev239+gd9d962590e15` |
| KLayout, curated engine | Python module 0.30.14 |
| KLayout, runset engine | standalone application 0.30.12, binary `sha256:1e67b171e2582f584cff1e719244bc14a9f24dda04d3228cab1a1c0af4005395` |
| PDK | `gf180mcuD`, open_pdks `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`, install `sha256:307fa030469edc6d1f7b3b8fa42d10dc41d19525bad49cb26a8572bf45fa4918` |
| Curated deck | `gf180mcu`, `sha256:7c0dac6079468624089ff27ed55de0b45b9718653d7798c26fff1833df1f848c`, 88 rules checked |
| Runset entry script | `gf180mcu.drc`, `sha256:e7c7d2597890cfcb4cf0e5312f5652051a119fb3e1cc1772a6e5c04594bc65d8` |
| Runset tree (entry script and its five helpers) | 6 files, `sha256:8af3b4875893f3ffbff639bd7e2966c5e3b9b27f70d03e86d6da46ca9510fbc4` |
| Runset rule files | 41 files under `rule_decks/`, not covered by the tree hash; see "Limits of the pin" |

Every runset option that was in effect:

| Option | Value | Source |
|---|---|---|
| `variant` | `gf180mcuD` | resolved by klt from `--pdk` |
| `metal_top` | `11K` | follows from the variant |
| `metal_level` | `5LM` | follows from the variant |
| `mim_option` | `B` | follows from the variant |
| `decks` | `all`: 177 selected, 177 started, 0 not reached | runset default |
| `threads` | `2` | passed |
| `workers` | `1` | passed (also the runset default) |
| `run_mode` | `deep` | passed (also the runset default) |

`threads`, `workers` and `run_mode` are passed explicitly because the report
records only the options the caller passes, and the runset's `threads` default
is the host's core count (2AMLogic/klayout-tools#10171).

The envelope's top-level status is `violations`. The curated half is `clean`
with 0 violations, the same verdict as the committed curated report. The
runset half is `violations`.

### Reproduction and stability

- **Counts.** The issue measured 1,825 markers in 17 ids with klt
  `0.10.10.dev226`. This record, made with `dev239`, has the same 17 ids and
  the same count for each.
- **Run to run.** A second record,
  `20261221-162458-1dd5bc6` (`--engine klayout --repeat 3`, same options,
  stored in the artifact store, manifest
  `manifests/artifacts/layout-drc-gate_driver_core-20261221-162458-1dd5bc6.manifest.json`),
  ran the runset three times. All three runs produced one marker set,
  `sha256:67aca63e0f8cbb2fd54134b7edd75af542a673f75aae31446f558abd7de4bbec`.
  It is a separate record because `--engine both` refuses `--repeat`
  (2AMLogic/klayout-tools#10170).
- **Hashes.** `klt drc --check <the committed envelope> --pdk gf180mcuD`
  returns `status: match` on all five hash checks.

### Limits of the pin

- **Rule files.** The runset loads its checks with a directory glob
  (`Dir[rule_decks/*.rb]` then `load`), which klt's tree hash does not follow
  (2AMLogic/klayout-tools#10169). To check the 41 rule files separately,
  run these commands in Bash with the pinned PDK installed. The second
  `sha256sum` hashes the listing, including the relative filenames in C
  locale order.

  ```bash
  cd ~/.ciel/gf180mcuD/libs.tech/klayout/tech/drc
  export LC_ALL=C
  printf '%s\n' rule_decks/*.rb | wc -l  # 41
  sha256sum rule_decks/*.rb | sha256sum
  # 42a2d7e19ee41565ceb6a9afcea130d421442535a0a8e5660d69bf2dc7154573  -
  ```

  Individual hashes for the seven files used in this triage follow.

  | File | sha256 |
  |---|---|
  | `dualgate.rb` | `6b316840af37314ab4a04b5a09bb8fec8ccf7ac09f17dd38fecee9a2e9ac17b0` |
  | `comp.rb` | `97030747eb619ac41c0294e389a5576a3a109ab007c9c60779b65ff9397ea232` |
  | `pres.rb` | `4a2d2806dad4e876f3629283caba67be8c3f00af10b2db36c6329dfb9bf37ff8` |
  | `pplus.rb` | `0cb0ea019125c68bf514c1c3a2c79ff87c87e8d740b695066bad6955e4444f7c` |
  | `mim_b.rb` | `79ac589f69f3a983e253e6c6e15df52180b2b9bf1d760aeb033312c45f1b1dc4` |
  | `geom.rb` | `928ecc923ca17857c50dec19eab74e88d2e922dcbcb7ce95b505e62cadf6957b` |
  | `density.rb` | `5934a174799e2c143934e156e6561f9a414f795d3ccf368e10b3b6eed9b41ec2` |

- **KLayout version.** klt was tested against KLayout 0.30.14 and the
  standalone application on this host is 0.30.12, so the envelope carries
  `klayout_version_mismatch: true`. The runset's own floor is 0.30.9. The
  counts were not cross-checked on a 0.30.14 application.

## Classification

Each id gets exactly one class: **real** (a real layout violation), **not
applicable** (the rule does not apply to a block-level GDS), **artifact** (a
run-option or tool artifact), or unresolved. Thresholds were read from the
runset's rule files and, where the published design rule manual has the
section, checked against it. Geometry was measured by loading the committed
GDS read-only with KLayout's `db` module.

| Rule | Markers | Class | Rule and threshold | Measured in the layout | Follow-up |
|---|---|---|---|---|---|
| `DV.1` | 1 | **real** (fixed, #1204) | Dualgate must enclose DNWELL by 0.5 um (DRM 7.6) | Dualgate was 2.0 um *inside* DNWELL on all four sides; now 0.50 um outside | #1204 |
| `DF.18` | 3 | **real** (fixed, #1204) | DNWELL to PCOMP outside Nwell and DNWELL, 2.5 um (DRM 7.5) | P+ guard ring was 1.5 um from DNWELL on three sides; now 2.50 um | #1204 |
| `PRES.1` | 271 | **real** | P+ poly resistor width, 0.8 um (DRM 10.1) | all 271 units are 0.42 um wide | #1205 |
| `PRES.5` | 271 | **real** | Pplus overlap of the resistor poly, 0.3 um (DRM 10.1) | 0 um: Pplus is flush with the poly | #1205 |
| `PRES.6` | 592 | **real** | SAB overlap of the resistor poly, 0.28 um (DRM 10.1) | 0.22 um at the sides, 0 um at the ends | #1205 |
| `PP.9` | 271 | **real** | Pplus overlap of unsalicided Poly2, 0.18 um (DRM 7.9) | 0 um, same geometry as `PRES.5` | #1205 |
| `DF.9` | 403 | **real** (fixed, #1206) | COMP area, 0.2025 um^2 (DRM 7.5) | 403 tap pads of 0.42 x 0.42 um, 0.1764 um^2; now 0.46 x 0.46 um, 0.2116 um^2 | #1206 |
| `DBU` | 1 | **real** (fixed, #1206) | stream database unit must be exactly 0.001 um | stream dbu was 0.0005 um; now 0.001 um | #1206 |
| `MIMTM.1` | 4 | **artifact** | MiM bottom plate to bottom-plate metal, 1.2 um | no Metal4 spacing under 1.2 um exists; the markers measure to a clip line inside one continuous plate | none |
| `DCF.1b` | 1 | **not applicable** | COMP density over the die, at least 25 % | 1.77 % of the block's bounding box | none |
| `PL.8` | 1 | **not applicable** | Poly2 density over the die, at least 14 % | 1.60 % | none |
| `M1.4` | 1 | **not applicable** | Metal1 density over the die, at least 30 % | 4.09 % | none |
| `M2.4` | 1 | **not applicable** | Metal2 density over the die, at least 30 % | 2.20 % | none |
| `M3.4` | 1 | **not applicable** | Metal3 density over the die, at least 30 % | 0.015 % | none |
| `M4.4` | 1 | **not applicable** | Metal4 density over the die, at least 30 % | 0.012 % | none |
| `M5.4` | 1 | **not applicable** | Metal5 density over the die, at least 30 % | 0.0012 % | none |
| `MT.3` | 1 | **not applicable** | top-metal density over the die, at least 30 % | 0.0012 % (Metal5 is the top metal on this stack) | none |

Totals: 8 ids and 1,813 markers real, 1 id and 4 markers artifact, 8 ids and
8 markers not applicable. Of the real ids, #1204 has since fixed `DV.1` and
`DF.18` (4 markers) and #1206 `DF.9` and `DBU` (404 markers); the four
resistor ids of #1205 remain open.

## Medium-voltage rules

### `DV.1`: Dualgate does not enclose DNWELL

The runset (`dualgate.rb`) flags Dualgate that encloses DNWELL by less than
0.5 um, and separately any DNWELL that touches Dualgate without being covered
by it:

```ruby
dualgate.enclosing(dnwell, 0.5.um, euclidian).polygons(0.001.um)
  .or(dnwell.not_outside(dualgate).not(dualgate))
```

The published manual states the same rule (7.6 Dualgate, `DV.1`, "Min.
Dualgate enclose DNWELL", 0.5).

In the layout the two are single boxes:

| Layer | Box (um) |
|---|---|
| DNWELL (12/0) | `(-5.23, 96.12)-(1029.44, 757.08)` |
| Dualgate (55/0) | `(-3.23, 98.12)-(1027.44, 755.08)` |

Dualgate sits 2.0 um inside the DNWELL edge on every side. The rule needs it
0.5 um outside, so the shortfall is 2.5 um per side, and a 2 um ring of
DNWELL (6,766.52 um^2) has no Dualgate over it. The single marker is that
ring. All COMP inside the DNWELL is under Dualgate, so no device sits in the
uncovered ring.

The cause is in `layout/gen_gate_driver_core.py`: `DUALGATE_MARGIN_UM = 2.0`
is smaller than `DNWELL_MARGIN_UM = 4.0`, and `voltage_domain_markers()`
draws both from the same device group.

The curated deck lists `DV.1` in `coverage.unmodeled_rules`, so its `clean`
verdict discloses that it did not check this rule.

### `DF.18`: the guard ring is too close to DNWELL

The runset (`comp.rb`):

```ruby
pcomp.not(nwell).not(dnwell).separation(dnwell, 2.5.um, euclidian)
```

The published manual (7.5 Comp, `DF.18`, "Min. DNWELL space to (PCOMP outside
Nwell and DNWELL)") gives 2.5 in both the 3.3 V and the 5 V/6 V column.

The P+ guard ring is a closed PCOMP annulus, outer box
`(-7.73, 93.62)-(1031.94, 792.98)`, hole `(-6.73, 94.62)-(1030.94, 791.98)`.
Its inner edge is 1.5 um from the DNWELL edge on the west, south and east
sides, which gives the three markers. On the north side it is 34.9 um away
and clean.

The cause is `GUARD_RING_MARGIN_UM = 5.5` against `DNWELL_MARGIN_UM = 4.0`,
which leaves 1.5 um. The `guard_ring()` docstring says the ring clears
`DF.18` with margin to spare. That sentence is wrong; correcting it belongs
with the layout fix in #1204, because the generator file is a pinned input of
the committed GDS.

The curated deck neither checks `DF.18` nor lists it as unmodeled
(2AMLogic/klayout-tools#10165).

### The fix (#1204)

Both offsets are set from `DNWELL_MARGIN_UM = 4.0` in
`layout/gen_gate_driver_core.py`: `DUALGATE_MARGIN_UM` 2.0 → 4.5 (the 0.5 um
`DV.1` enclosure) and `GUARD_RING_MARGIN_UM` 5.5 → 6.5 (the 2.5 um `DF.18`
space). The `guard_ring()` docstring, which said the ring cleared `DF.18`
with margin to spare, is corrected with them. Measured on the regenerated
GDS (`sha256:03ec0da6…`), with KLayout's `db` module as above:

| | Before (`15fa5b64…`) | After (`03ec0da6…`) |
|---|---|---|
| Dualgate (55/0) box (um) | `(-3.23, 98.12)-(1027.44, 755.08)` | `(-5.73, 95.62)-(1029.94, 757.58)` |
| Dualgate enclosure of DNWELL, each side | -2.00 um | 0.50 um |
| Guard ring outer box (um) | `(-7.73, 93.62)-(1031.94, 792.98)` | `(-8.73, 92.62)-(1032.94, 792.98)` |
| Guard ring hole (um) | `(-6.73, 94.62)-(1030.94, 791.98)` | `(-7.73, 93.62)-(1031.94, 791.98)` |
| Ring inner edge to DNWELL, W / S / E | 1.50 um | 2.50 um |
| Ring inner edge to DNWELL, N | 34.90 um | 34.90 um (unchanged; the north stroke sits above the jumper band) |

The two edits share a 2.5 um band, so the neighbouring Dualgate rules were
measured rather than assumed. `DV.3` (Dualgate to COMP outside Dualgate,
0.24 um): the nearest such COMP is the ring, 2.00 um away. `DV.6`/`DV.7`/
`DV.8` and the wrong-oxide hazard: the enlarged box reaches no 3.3 V geometry.
Every 3.3 V COMP shape is at least 14.69 um below its south edge and every
3.3 V Poly2 shape at least 16.98 um; no LVPWELL lies outside it, and the only
Nwell outside it is the 3.3 V pfet's, 68 um away. The runset reports no
marker on any `DV` id.

The GDS was regenerated under the committed generator's own klt
(`0.7.1.dev2599+geaf26f00df36`), after a no-change regeneration under that
build first reproduced the committed bytes exactly. A per-layer XOR against
the previous stream shows changes to Dualgate and the guard ring's COMP,
Pplus, contacts, metal straps and via. On Contact (33/0), the north and
south rows both shift laterally and each grows from 519 to 520 contacts.
The south row also moves 1 µm south. The net increase is two contacts.
Device geometry is identical in the two streams.

## Resistor rules

The runset (`pres.rb`) recognises a P+ poly resistor as Poly2 under Pplus
that touches SAB and the resistor marker:

```ruby
pres_poly = poly2_drawn.and(pplus).interacting(sab).interacting(res_mk).not_interacting(resistor)
```

All 271 `ppolyf_u` units match. They come from four `res_array` cells (12,
16, 3 and 240 units); 255 are 80.0 um long and 16 are 66.0 um.

| Rule | Runset check | Drawn |
|---|---|---|
| `PRES.1` | `pres_poly.width(0.8.um)` | 0.42 um on every unit |
| `PRES.5` | `pres_poly.enclosed(pplus, 0.3.um)` | Pplus is the body rectangle itself (80.0 x 0.42 um): flush with the poly's long edges, and it stops at the SAB ends, so the contact heads carry no Pplus |
| `PP.9` | `pplus.enclosing(poly2_drawn.not_interacting(resistor).and(sab), 0.18.um)` | the unsalicided poly and the Pplus coincide exactly |
| `PRES.6` | `pres_poly.enclosed(sab, 0.28.um)` | SAB overhangs the poly by 0.22 um at the sides and ends where the Pplus ends |

The 592 `PRES.6` markers are 542 at unit ends (two per unit) plus 50 along
exposed long sides at 0.22 um. Inner rows show no side marker because
neighbouring rows' SAB merges.

The published manual gives the same four thresholds (10.1 P+ Poly Resistor:
`PRES.1` 0.8, `PRES.5` 0.3, `PRES.6` 0.28; 7.9 Pplus: `PP.9` 0.18).

**One finding is masked.** `PRES.7` (SAB to a resistor contact, 0.22 um) has
no marker, but only because the runset tests contacts that lie on `pres_poly`
and the contact heads here are not implanted. The drawn SAB-to-contact space
is 0.15 um. Expect `PRES.7` to be evaluated once Pplus covers the heads.

**Cause.** The units are drawn by `klt gen res_array` (`flavor: generic`) at
`RES_WIDTH_UM = 0.42`, the generator's default. A probe with the current klt
separates the two parts of the problem:

- at width 0.42 um, `PRES.1`, `PRES.5`, `PRES.6` and `PP.9` all fire;
- at width 0.8 um, `PRES.1` clears and the other three still fire.

The width is this repository's choice. The Pplus and SAB overlaps are the
generator's geometry at any width (2AMLogic/klayout-tools#10168).

These are the same 271 units issue #358 triaged for the SAB rules. That
triage and its fix (#362) worked from the curated deck, which checks none of
the four rules above and lists none of them as unmodeled.

## `DF.9`: tap pads under the minimum COMP area

The runset (`comp.rb`) is `comp.not(otp_mk).with_area(nil, 0.2025.um)`; the
published manual (7.5 Comp) gives 0.2025 um^2 in both voltage columns.

403 of the layout's 439 merged COMP polygons are single-contact tap pads of
0.42 x 0.42 um, which is 0.1764 um^2. 368 are inside `mos_array*` cells and
are drawn by `klt gen mos_array`. The other 35 are in the interconnect cell
and are drawn by this repository's `_tap()` from `TAP_COMP_UM = 0.42` (the
0.22 um contact plus 0.10 um enclosure on each side). 248 are P+ and 155 are
N+.

A default `klt gen mos_array` cell from the current klt still has 0.42 x
0.42 um tap pads and still reports `DF.9`, so regenerating does not clear
the 368 (2AMLogic/klayout-tools#10166).

### The fix (#1206)

The stream is regenerated under the committed generator's own klt
(`0.7.1.dev2599+geaf26f00df36`), after a no-change regeneration under that
build first reproduced the #1204 bytes (`sha256:03ec0da6…`) exactly. Every
tap pad is now a 0.46 x 0.46 um square, 0.2116 um^2:

- the 35 pads this repository draws: `TAP_COMP_UM` 0.42 → 0.46 in
  `layout/gen_gate_driver_core.py`, with the #362 implant enclosure (0.16 um,
  NP.3/PP.3) following the pad as before;
- the 368 pads `klt gen mos_array` draws: a new
  `Interconnect.supplement_native_taps()` draws, from the interconnect cell, a
  COMP square concentric with each pad and its implant at the same 0.16 um
  enclosure — Nplus for the 140 pads in the pfet cells, Pplus for the 228 in
  the nfet cells, the choice `body_ties()` already makes for the per-device
  taps. The cell's own Metal1 pad, contact and implant stay as drawn;
  `native_tap_pads()` now reads the cell's COMP beside its Metal1 and refuses
  a pad whose COMP is not the Metal1 pad's own box.

Measured with KLayout's `db` module on the regenerated GDS
(`sha256:716bee57…`):

| | Before (`03ec0da6…`) | After (`716bee57…`) |
|---|---|---|
| merged COMP polygons | 439 | 439 |
| under the DF.9 area | 403 | 0 |
| single-contact pads | 403 at 0.42 x 0.42 um | 403 at 0.46 x 0.46 um |
| pad implant enclosure (248 P+, 155 N+) | 0.16 um | 0.16 um |
| nearest same-type implant to a pad | 0.4875 um (P+), 0.6705 um (N+) | 0.434 um (P+), 0.620 um (N+) |
| Metal1 pad and contact over each pad | 0.42 um, 0.22 um | unchanged |

A per-layer XOR of the two streams shows changes on COMP (+14.1856 um^2),
Pplus (+15.0784 um^2) and Nplus (+9.4240 um^2) and nothing else: those are the
403 pads' own 0.0352 um^2 and 0.0608 um^2 growth, every one an addition, with
no new merge. The implant spacing the enlargement eats into is the one to
`pplus.space.1`/`nplus.space.1` (0.4 um) between a cell's corner tap and the
per-device tap above it; 0.434 um remains, and the runset reports no `PP`,
`NP`, `CO` or `DF` marker. Device geometry, metal and labels are identical.

## `DBU`: the stream's database unit

The runset (`geom.rb`) emits one whole-design marker when the database unit
is not exactly 0.001 um. The committed stream is at 0.0005 um.

The committed GDS was generated by klt `0.7.1.dev2599`, which wrote gf180mcu
at the tech LEF's 0.0005 um. The current klt writes 0.001 um for this PDK.
All 27,042 drawn points and all 79 instance placements in the committed GDS
are on even database units, so every coordinate is exactly representable at
0.001 um and regenerating loses nothing.

This is classed real rather than artifact because the marker describes the
committed file, not this run: any flow that applies the PDK's runset rejects
the stream as committed. The cause is a tool version, and the remedy is
regeneration (#1206).

### The fix (#1206)

The remedy is not the klt move this note first pointed at. A stream from the
host klt (`0.10.11.dev103`) on the same generator code is at 0.001 um, but
its interconnect differs where the generator reads the cells: `klt gen
mos_array` there reports its tap pads as `TAP_PAD<k>` ports, so
`native_tap_pads()` no longer finds them, the `x2_n3`/`x2_n4`/`x3_lockout`
gate routes stay on Metal1 across them and `klt extract` reads
`VDD_DRV`/`GND_DRV` shorted onto those nets; `klt gen res_array` draws its
Pplus differently (+42.8 %); and that build's `klt lvs` returns `mismatch`
even on the committed GDS (2AMLogic/klayout-tools#10315, recorded in
`layout/README.md` "Regenerating" since #1204). Moving the pin is its own
change, not a database-unit fix.

Instead `build()` keeps the klt pin and, after `gen-compose`, rescales the
composed stream to 0.001 um itself (`rescale_gds_dbu`; no `klt` verb does this,
filed as 2AMLogic/klayout-tools#10340): every database-unit
integer in the file — the 142,598 coordinates of 14,234 polygons, 79 instance
offsets and 50 labels, and nothing else — is divided by exactly 2, and the
UNITS record is rewritten to the bytes KLayout itself writes for a 0.001 um
stream. A coordinate that would not divide evenly, a target that is not an
integer multiple, or a record the function does not know to be free of scaled
integers stops the generator; none occurred. The result is what the same
layout written natively at 0.001 um would be: a per-layer XOR against the
unrescaled composition is empty on all 24 layers, the 50 labels and the 40
top-level placements are identical, and under klt `0.7.1.dev2599` the
rescaled stream extracts and compares as before (LVS `match`, 2044/2044
devices, 295/295 nets, 25/25 pins) with the curated deck `clean`.
`provenance.layout.stream` records the unit, the unit klt composed at and the
factor.

## `MIMTM.1`: a clip line read as a plate edge

The runset (`mim_b.rb`) builds a "virtual bottom plate" for each capacitor by
growing the top plate and clipping it to Metal4, then measures Metal4 against
it:

```ruby
mimtm_virtual = fusetop.sized(1.06.um).and(topmin1_metal.interacting(fusetop))
topmin1_metal.separation(mimtm_virtual, transparent, 1.2.um)
```

The layout has four 5 x 5 um top plates (FuseTop), 2.4 um apart. Capacitors 2
and 3 share one Metal4 bottom plate, `(7.4, 804.98)-(21.0, 811.18)`. It is a
single polygon: two plate halves joined by a 3 um bridge, with a 1.2 um-wide
notch (x 13.6 to 14.8) above and below the bridge.

Growing each top plate by 1.06 um does not span the 2.4 um gap, so the clip
splits the shared plate into two virtual plates, one ending at x = 14.06 and
the other starting at x = 14.34. Neither line is a Metal4 edge; both run
through the bridge. The four markers, at x 13.6 to 14.34 and x 14.06 to 14.8,
each pair a real notch wall with one of those clip lines, 0.74 um apart at
the corner. The narrowest real Metal4 gap here is the notch itself, 1.2 um,
which meets the rule.

**Control.** Three two-capacitor fixtures, each with FuseTop
`(0.6, 0.6)-(5.6, 5.6)` and `(8.0, 0.6)-(13.0, 5.6)` and differing only in
Metal4, were run through the runset (`decks=mim_b`, `threads=2`):

| Fixture | Metal4 | `MIMTM.1` |
|---|---|---|
| solid shared plate | `(0, 0)-(13.6, 6.2)` | 0 |
| bridged shared plate, as in the layout | `(0, 0)-(6.2, 6.2)`, `(7.4, 0)-(13.6, 6.2)`, bridge `(6.1, 1.6)-(7.5, 4.6)` | 4 |
| two separate plates 1.2 um apart | `(0, 0)-(6.2, 6.2)`, `(7.4, 0)-(13.6, 6.2)` | 0 |

Two separate plates at exactly the layout's spacing are clean, and joining
them with a bridge produces the layout's four-marker pattern. Adding metal
between two plates cannot reduce a spacing, so the markers come from the
derivation, not from the geometry. (All three fixtures also report
`MIMTM.7` twice, because they omit the capacitor marker layer. That is a
property of the fixtures.)

klt's curated deck transcribes the same rule as `mim.space.1` and measures
between whole Metal4 polygons instead of clipped outlines. Its source notes
that the clipped form "would falsely split one shared bottom plate carrying
two top plates more than 2 x 1.06um apart into two plates with a gap between
them". `mim.space.1` is clean on this layout. The runset's own `MIMTM.11`
text allows a shared bottom plate.

Two limits on this classification. The published manual's MIM Option B page
was not found, so the rule text is the runset's, and the foundry was not
asked. And the marker disappears if the shared plate is drawn solid, which is
an option for whoever next changes the capacitor bank; it is not filed as a
defect.

## Density rules

`DCF.1b`, `PL.8`, `M1.4` to `M5.4` and `MT.3` each emit one whole-design
marker. The runset (`density.rb`) computes each ratio over the design's own
extent (`chip_area = extent.sized(0.0).area`) and compares it with a
chip-level minimum. Its rule text says "over the entire die" for the Poly2
and metal rules and "global density for active layers (COMP + Dummy COMP)"
for `DCF.1b`.

The block's bounding box is `(-44.8, -2.0)-(1729.66, 811.18)` um,
1,442,955.38 um^2. Ratios computed directly from the committed GDS, which
match the values the runset logs:

| Layer | Area (um^2) | Ratio | Minimum |
|---|---|---|---|
| COMP | 25,535.52 | 1.7697 % | 25 % |
| Poly2 | 23,138.97 | 1.6036 % | 14 % |
| Metal1 | 59,082.42 | 4.0945 % | 30 % |
| Metal2 | 31,796.63 | 2.2036 % | 30 % |
| Metal3 | 217.31 | 0.0151 % | 30 % |
| Metal4 | 169.36 | 0.0117 % | 30 % |
| Metal5 | 16.80 | 0.0012 % | 30 % |

A block is not a die. These minimums are met on a finished chip by dummy
fill, which is inserted at chip assembly and which this block does not carry.
Every bare cell reports the same eight ids, including a default
`klt gen mos_array` cell. They say nothing about this layout until it is
placed in a filled die.

Of the eight, the curated deck lists only `MT.3` as unmodeled.

## What the curated deck discloses about these ids

Of the 17 ids, the curated deck:

- transcribes one, `MIMTM.1`, as `mim.space.1` (clean);
- lists two in `coverage.unmodeled_rules`: `DV.1` and `MT.3`;
- neither checks nor lists the other 14.

So a reader of the curated `clean` report could learn from the report alone
that `DV.1` was unchecked, and could not learn it for `DF.18`, `DF.9`,
`PP.9` or the `PRES` rules (2AMLogic/klayout-tools#10165). The cross-check
envelope does not help: its `comparison` has one mapped group, contact
enclosure, which agrees clean, and its state is `not_comparable` because
every other rule on both sides is unmapped (2AMLogic/klayout-tools#10172).

## What this does not establish

- **It is not a signoff DRC.** Signoff item 3 still cites the curated report
  and its grade is unchanged. This note adds a second, independent reading of
  the same GDS; it does not replace or strengthen the first.
- **Zero markers on a rule is the runset's verdict, not the manual's.** The
  runset ran all 177 of its decks, including the `_MV` thresholds, and only
  these 17 ids fired. `PRES.7` above shows how a rule can stay silent because
  its selection misses the geometry. No other silent rule was audited.
- **The fixes are not all designed here.** #1204 to #1206 state the measured
  shortfall for each rule. Whether a fix disturbs another rule, LVS, or the
  post-layout results is for those issues to establish. #1204 has done so
  for `DV.1` and `DF.18` ("The fix" above); #1205 and #1206 are still open.

## Tool gaps filed

Under the friction protocol, at `2AMLogic/klayout-tools`:

| Issue | Gap |
|---|---|
| #10165 | the curated gf180mcu deck neither checks nor lists `DF.9`, `DF.18` and `PP.9`; the resistor, density and `DBU` rules sit outside its declared scope without a note |
| #10166 | `gen mos_array` draws gf180mcu tap pads under the `DF.9` minimum area |
| #10168 | `gen res_array` (`generic`) fails `PRES.5`, `PRES.6` and `PP.9` at every width, and its default width is under `PRES.1` |
| #10169 | the runset's tree hash leaves out rule files loaded through a directory glob |
| #10170 | `--engine both` refuses `--repeat` and `--keep-deck-artifacts` |
| #10171 | the report records only the runset options the caller passed |
| #10172 | native ids that fire outside a mapping group carry no curated disposition |

The `DBU` cause was already fixed upstream (klayout-tools #5721, #8845), and
the KLayout application version on this host is a worker-provisioning matter
that klt already reports, so neither is filed again.
