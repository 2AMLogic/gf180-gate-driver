# Input pull-down study (issue #1209)

Schematic-level study of the weak on-die pull-down that decision record 0001
Decision 2 gives `IN` whenever `VDD_LOGIC` is present, so an unplugged or
high-impedance controller reads as logic-low and `OUT` defaults to off. The
assembled block has none: `IN` reaches three MOS gates only
(`design/netlist/gate_driver_core.spice:76-81`), so the charge an external
driver leaves on the pin is retained. Evidence only: no schematic, netlist,
layout or ratified spec text changes. The characterization report links the
study and the signoff chain that pins that report is refreshed with it; the
proposed decision record is
[`0032`](../../spec/decision-records/0032-input-weak-pulldown-measured-candidate.md).

**Result: positive.** One `ppolyf_u` body of 1.000 Mohm nominal from `IN` to
`GND_LOGIC`, 0.8 um wide, releases a retained-high input in **2.0-3.1 us**
after the controller disconnects (`IN` through the ratified VIL boundary,
0.3 x `VDD_LOGIC`) at all 45 mandated PVT points, while loading a controller
that holds `IN` high with **2.45-4.55 uA**. `OUT` has a falling crossing at
**43 of 45** points, **1.2-2.0 us** after the disconnect; at the other two
(`ss` and `sf`, -40 C, 2.97 / 4.50 V) the UVLO already held `OUT` low. The
unmodified block, on the same bench, retains the charge at all 45 points
(`IN` at 0.99999995 x `VDD_LOGIC` 99 us after the controller left), and `OUT`
stays at the drive rail at **42 of 45**; at the three UVLO-locked points it
ends at 0.240-0.334 V. A driven-high control reaches the full output level on
both DUTs at every point where the UVLO is not locked out.

| File | What |
|---|---|
| `klt/gen_requests.py` | Renders the eight circuit bodies and the nine `klt sim` requests below, deterministically. Process axis, envelope and measurement row from `sim/harness/klt_request.py`, the tied nominal rail grid from `sim/harness/klt_drive.py`, the OUT-low and lockout levels from `sim/harness/uvlo_levels.py`. Every body and request is pinned byte for byte by `sim/test_gen_requests.py`. |
| `klt/design.ngspice` | The PDK global switches every `klt sim` study in this repo carries (DR-0018's copy, unchanged). |
| `klt/body-{hi-disc,lo-disc,driven}-{unmodified,candidate}.spice` | One body per controller sequence per DUT: the live `design/netlist/gate_driver_core.spice` at deck level, the drive bench's rails, ground tie and 1 nF reference load, the controller-and-switch stimulus, the pin capacitance and rail-normalised monitors. |
| `klt/body-hi-disc-nmos.spice` | The measured alternative: a long-L `nfet_03v3` gated by `VDD_LOGIC` in place of the resistor. |
| `klt/body-hi-disc-tradeoff.spice` | An ideal `R` on the `corners.params` axis: 100 kohm / 1 Mohm / 10 Mohm at tt / 27 C. |
| `klt/request-*.json` | One request per body (`request-<sequence>-<variant>.json`), plus `request-cin-sensitivity.json`, which reuses the candidate's hi-disc body with `cin` swept 0.2 / 2 / 10 pF at tt / 27 C. |
| `envelopes/20261221-d7e475e-klt-sim-input-pulldown{,-r2,-r3,-r4,-r5,-r6}.json` (+ the `-input-pulldown*/` directories) | The first `klt sim --batch-set` evidence: nine member reports. Five are current; the four that ran the candidate body are superseded (see "Evidence"). |
| `envelopes/20261221-a5d84cc-klt-sim-input-pulldown-w800.json` (+ `-input-pulldown-w800/`) | The four candidate-body member reports at the 0.8 um geometry. |

## Candidate

```
xpd IN GND_LOGIC GND_LOGIC ppolyf_u r_width=0.8u r_length=2140.04u
```

- **Element**: one unsalicided p-poly resistor, `ppolyf_u`, the device class
  `layout/gen_gate_driver_core.py` already draws for the UVLO's four
  resistors and `klt gen res_array`'s `generic` gf180mcu flavour. Third
  terminal on `GND_LOGIC`, the logic-domain substrate identity.
- **Geometry**: 0.8 um wide, the gf180mcuD minimum for unsalicided poly
  (`PRES.1`), 2140.04 um long. Solved so the PDK model realises
  **1.000 Mohm at `res_typical` / 27 C** including its two modelled end
  resistors (the model's effective width is 0.749 um: `r_dw` = 25.5 nm a
  side), with a local single-point `.op` probe, the way DR-0025 solved its
  geometry. Measured on the fleet: the controller sources 2.970 / 3.300 /
  3.630 uA at the 2.97 / 3.30 / 3.63 V rail at tt / 27 C -- 1.0000 Mohm at
  all three. The repo's 0.42 um unit width (`RES_WIDTH_UM`) is below
  `PRES.1`; this study's first candidate used it and is superseded. The
  layout's existing resistors are tracked in issue #1205.
- **Area**: the poly body is 0.8 um x 2140.04 um = **1,712 um2**. `klt gen
  res_array` with 28 series units of 76.43 um at 0.8 um, 0.5 um spacing,
  folded into **four rows** with the default end dummies, has a bounding box
  of 623.26 um x 4.84 um = **3,017 um2** (545.29 um x 4.84 um = 2,639 um2
  with `dummy: 0`), 0.21 % of the block's 1.443 mm2 outline.
- **DRC of that cell** (gf180mcuD `gf180mcu.drc`, `-rd decks=pres`): no
  `PRES.1` violation; 30 `PRES.5` and 78 `PRES.6` violations remain, implant
  and salicide-block shapes the generated cell does not draw to rule (the
  same limit DR-0026 records for its base-poly probes). Physical
  qualification of the drawn resistor remains open.
- **Hand-off note for the layout change**: `resistor_ohms()` and
  `resistor_array_params()` in `layout/gen_gate_driver_core.py` use one
  drawn width, `RES_WIDTH_UM` = 0.42 um, so this body needs its own width.
  At 0.8 um the formula (350 ohm/sq x L / drawn width) reads this body as
  936 kohm, and a 2285.71 um body it would call 1.000 Mohm simulates as
  **1,068 kohm** at `res_typical` / 27 C (local `.op` probe). A layout
  change must convert through the model's effective width or accept landing
  7 % high.

**Why a resistor and not a gated NMOS.** The obvious smaller element is a
long-channel `nfet_03v3` with its gate on `VDD_LOGIC`. It was sized to the
candidate's hold current (0.24 x 25 um, 6 um2 of gate) and measured on the
same 45-point grid ("Alternative measured"). It passes every grade too, and
usually releases faster. It was not chosen because its hold current spans
**1.55-6.06 uA** over the same grid (3.9x) against the resistor's
**2.45-4.55 uA** (1.9x): its effective resistance moves -24 % at -40 C and
+36 % at 125 C (hold current 4.246 / 3.216 / 2.373 uA at -40 / 27 / 125 C,
tt / 3.3 V) where the poly body's moves +0.9 % / -0.2 %, and it depends on the rail
it is gated from (0.60-0.74 Mohm effective across the three rails at one
corner, against 0.807 Mohm flat for the resistor) and on the pin voltage
(1.03 Mohm effective at the rail against 0.39 Mohm at 0.3 V, tt / 27 C /
3.3 V, a local single-point `.op` probe). A fail-safe element a layout
change must implement to a number is the one whose number does not move.
The resistor's area cost, 0.21 % of the block, does not argue for the
transistor.

**Design value.** Decision 2 gives no number and leaves the settling time
open; the value below is chosen from the trade the issue names (tt / 27 C,
`cin` = 2 pF, ideal `R`):

| R | Controller load, 2.97-3.63 V | `IN` at VIL after disconnect | `OUT` at 50 % after disconnect |
|---|---|---|---|
| 100 kohm | 29.7-36.3 uA | 0.25 us | 0.16 us |
| **1 Mohm** | **2.97-3.63 uA** | **2.48 us** | **1.54 us** |
| 10 Mohm | 0.30-0.36 uA | 24.8 us | 15.4 us |

100 kohm loads the controller with about twice the block's own UVLO
quiescent current (17.95 uA, DR-0024's measurement) -- not the
"leakage-scale only" Decision 2 asks for. 10 Mohm saves 3 uA and pays
25 us; it also yields to 100 nA of external leakage (a tri-stated driver or
a contaminated board), which would lift `IN` to 1.0 V, above the 0.891 V VIL
boundary at the 2.97 V rail, where 1 Mohm holds `IN` at 0.1 V. At that rail
`IN` reaches VIL at 891 nA of leakage with the nominal 1 Mohm, and at
**736 nA** with the high-resistance corner's 1.211 Mohm. **1 Mohm** is the
middle of that trade and is this study's proposed design value.

## Method

The DUT is the live `design/netlist/gate_driver_core.spice` (sha256
`1d44250367d9…` in every report's `environment.netlist_closure`), included
at deck level so `x1`/`x2`/`x3` are top-level instances, with the drive
bench's rail sources, `GND_LOGIC`/`GND_DRV` milliohm tie and 1 nF reference
load behind `vimeas`. Each sequence uses the same bench for every DUT
variant. The clamp probe records whether the UVLO allowed the output to
switch at that corner.

- **Controller and switch.** The controller is `vdrv`, its own output; `s1`
  connects it to `IN` (`Ron` = 1 ohm, `Roff` = 1e15 ohm, the model of the
  issue's scratch transient). Disconnected, the pin leaks V / 1e15 ohm =
  **about 3 fA** back into the controller. `vdrv_meas` is a 0 V ammeter, so
  `i(vdrv_meas)` is the current the controller sources into `IN`, positive.
- **Sequences** (the scratch transient's times, kept). `hi-disc`: the
  controller holds `IN` at the logic rail from t = 0, disconnects at 1 us
  and returns its own output to 0 V at 1.1 us. `lo-disc`: it holds `IN` at
  0 V, disconnects at 1 us and returns its own output to the rail at 1.1 us.
  `driven`: it holds `IN` at the rail for the whole run, switch closed.
  Every run ends at 101 us with the end-state samples at 100 us; the "hold"
  samples are taken at 0.9 us, just before the disconnect.
- **Pin capacitance.** `cin IN GND_LOGIC {cin}` with `.param cin=2p`: 2 pF
  for pad, ESD, package and board, an explicit assumption the release times
  scale with (below). The DUT's three thin-oxide gates and the candidate's
  body add about **133 fF** of intrinsic capacitance on top of it (from the
  sweep: the time constant reads 2.133 pF at `cin` = 2 pF, 0.333 pF at
  0.2 pF).
- **Grid.** The mandated matrix: tt/ff/ss/fs/sf x -40/27/125 C x the tied
  two-rail points 2.97/4.50, 3.30/5.00, 3.63/5.50 V, 45 points per grid
  request; the resistor spread is live through each corner's `res_*`
  section. `vdrv` is tied to the logic rail by `corners.supply_waveforms`,
  so `IN` always charges to `VDD_LOGIC`. The trade and the capacitance sweep
  take tt / 27 C at the three rail points (9 points each). The 6 V stretch
  point is not run: every quantity here lives in the logic domain, and the
  drive rail enters only through the instant `OUT` turns off, which `IN`'s
  crossing of the level shifter's threshold sets.
- **Levels.** Graded, and all ratified or harness constants: `IN` at VIL,
  the literal 0.3 on `in_n = v(IN)/v(VDD_LOGIC)` (decision record 0001
  Decision 2); `OUT` low at `OUT_LOW_V` = 0.5 V; the UVLO released below
  `LOCKOUT_LEVEL_V` = 1.5 V; `IN` above VIH, 0.7 on `in_n`. This study's
  own reporting levels: `OUT` at 0.9 of the drive rail for "full output
  level", and the 0.5 and 0.1 crossings of `out_n` for "OUT turns off".
  No release-time bound is ratified, so every crossing time is reported,
  not graded, with `on_unreached: "null"`: the unmodified block's missing
  crossing is data, not a solver error.
- **Timestep.** `tran 5n 101u`. A local single-corner check (tt / 27 C /
  3.3 / 5.0 V, ideal 1 Mohm, 2 pF) moved `IN`'s VIL crossing by 10 ps and
  `OUT`'s 50 % crossing by 12 ps between 1 ns, 2 ns and 5 ns maximum steps
  (3.481418 / 3.481428 / 3.481426 us and 2.542410 / 2.542422 / 2.542419
  us); the fleet's 5 ns reading for that point is 3.4814 us.

## Result: high-to-disconnected (`hi-disc`)

| DUT | Points | Verdict |
|---|---|---|
| unmodified | 45 | **0 pass, 45 fail**, 0 error |
| candidate (1 Mohm `ppolyf_u`) | 45 | **45 pass**, 0 fail, 0 error |
| NMOS alternative | 45 | 45 pass, 0 fail, 0 error |

**Unmodified.** At 100 us -- 99 us after the controller left -- `IN` sits at
0.99999995 x `VDD_LOGIC` at every one of the 45 points and `OUT` at the full
drive rail, 4.50-5.50 V, at the 42 points where the UVLO is released. At the
other three (`ss/-40 C` at 2.97 / 4.50 V and 3.30 / 5.00 V, `sf/-40 C` at
2.97 / 4.50 V) the UVLO is locked out and `OUT` ends at 0.240-0.334 V; the
3.30 / 5.00 V point is outside DR-0022's 4.50 V rows. The three crossings
never happen (135 `not_reached`). This is the issue's scratch finding
(3.29999 V / 5.000 V at 101 us, tt / 27 C): wherever the drive was on, it
stays on.

**Candidate**, 45 of 45. Times are measured from the 1 us disconnect; `R` is
the hold current read back as a resistance and is the same at all three
rails to four digits, so one value is given per row.

| Corner | R at hold (Mohm) | Hold current, 2.97 / 3.63 V (uA) | `IN` at VIL (us) | `OUT` at 50 % (us) | UVLO |
|---|---|---|---|---|---|
| `ff/-40 C` | 0.807 | 3.68 / 4.50 | 2.07-2.07 | 1.25-1.30 | released |
| `ff/27 C` | 0.800 | 3.71 / 4.54 | 2.05-2.05 | 1.23-1.27 | released |
| `ff/125 C` | 0.799 | 3.72 / 4.55 | 2.04-2.05 | 1.18-1.23 | released |
| `tt/-40 C` | 1.009 | 2.94 / 3.60 | 2.59-2.59 | 1.60-1.65 | released |
| `tt/27 C` | 1.000 | 2.97 / 3.63 | 2.56-2.57 | 1.57-1.62 | released |
| `tt/125 C` | 0.998 | 2.98 / 3.64 | 2.56-2.56 | 1.52-1.58 | released |
| `ss/-40 C` | 1.211 | 2.45 / 3.00 | 3.12-3.12 | 1.95-1.98 | locked at 2.97 V |
| `ss/27 C` | 1.200 | 2.48 / 3.03 | 3.09-3.09 | 1.91-1.97 | released |
| `ss/125 C` | 1.198 | 2.48 / 3.03 | 3.08-3.08 | 1.87-1.92 | released |
| `fs/-40 C` | 1.009 | 2.94 / 3.60 | 2.58-2.59 | 1.77-1.83 | released |
| `fs/27 C` | 1.000 | 2.97 / 3.63 | 2.56-2.56 | 1.74-1.80 | released |
| `fs/125 C` | 0.998 | 2.98 / 3.64 | 2.56-2.56 | 1.68-1.76 | released |
| `sf/-40 C` | 1.009 | 2.94 / 3.60 | 2.59-2.60 | 1.44-1.46 | locked at 2.97 V |
| `sf/27 C` | 1.000 | 2.97 / 3.63 | 2.57-2.57 | 1.41-1.44 | released |
| `sf/125 C` | 0.998 | 2.98 / 3.64 | 2.57-2.57 | 1.37-1.40 | released |

(Ranges span the three rail points; `OUT` ranges cover the points with a
crossing. The `OUT` 10 % crossing follows the 50 % crossing by at most
4.4 ns (`ss/125 C`, 2.97 V); 19 of the 43 crossings exceed 3 ns.)

- **DC load on the controller holding `IN` high** ranges from 2.45 to
  4.55 uA over the grid. At tt / 3.30 V the hold currents are 3.27055,
  3.29999 and 3.30609 uA at -40, 27 and 125 C respectively. The resistance
  inferred from V / I is 0.9 % higher at -40 C and 0.2 % lower at 125 C
  than at 27 C. Its process spread is about +/-20 %.
- **`IN` crosses VIL** 2.04 us (`ff/125 C`) to 3.12 us (`ss/-40 C`) after the
  disconnect; **`OUT` turns off** 1.18 us to 1.98 us after it, before `IN`
  reaches the ratified boundary, because the level shifter switches at about
  0.47 x `VDD_LOGIC`. The release is a single RC time constant: at tt / 27 C
  the time constant reads 2.133 us with 2 pF on the pin.
- **End state**: `IN` at or below 6.6e-7 x `VDD_LOGIC`, `OUT` at or below
  8.9 uV, at every point.
- **UVLO lockout.** At `ss` and `sf`, -40 C, 2.97 / 4.50 V, the candidate's
  clamp is at 4.5 V before disconnect and `OUT` stays below 0.08 x the
  drive rail. Both falling thresholds report `not_reached` at each point.
  `IN` still releases and both end-state grades pass. These are the two
  corners in DR-0018 Finding 2 and DR-0022's proposed exception for four
  missing timing measurements. Two other lockouts fall outside that scope.
  The unmodified block also locks at `ss`, -40 C, 3.30 / 5.00 V. The NMOS
  alternative also locks at `ss`, 27 C, 2.97 / 4.50 V, where its
  [high-to-disconnected report](envelopes/20261221-d7e475e-input-pulldown-r2/request-hi-disc-nmos/report.json)
  measures `lockout_at_hold` at 4.49904 V.

## Result: low-to-disconnected (`lo-disc`)

| DUT | Points | Verdict |
|---|---|---|
| unmodified | 45 | 45 pass, 0 fail, 0 error |
| candidate | 45 | 45 pass, 0 fail, 0 error |

As the controller returns its output to the rail behind the open switch,
the maximum of `in_n_max_after` across the grid is 4.87765e-8 on the
unmodified block and 1.21077e-9 with the candidate (fractions of
`VDD_LOGIC`). `OUT` stays below 76 nV on both.

## Result: driven-high control (`driven`)

| DUT | Points | Verdict |
|---|---|---|
| unmodified | 45 | 42 pass, **3 fail** (UVLO locked), 0 error |
| candidate | 45 | 43 pass, **2 fail** (UVLO locked), 0 error |

With the controller holding `IN` at the rail, `OUT` reaches
0.99999945-1.000000 x `VDD_DRV` at every released point -- the same range
on both DUTs, so the pull-down costs no output level -- with `lockout` low
and `IN` at 0.999999 x `VDD_LOGIC` (the 1 ohm switch's drop under the
pull-down's 3 uA). The candidate's load while driven is the same
2.45-4.55 uA as above. Both decks lock at the two cold low-line corners
(`ss` and `sf`, -40 C, 2.97 / 4.50 V), with matching `OUT` levels. The
[unmodified driven-high report](envelopes/20261221-d7e475e-input-pulldown-r6/request-driven-unmodified/report.json)
also shows a third failure at nominal rails (`ss`, -40 C, 3.30 / 5.00 V).
It measures `lockout_at_end` at 4.73406 V and `out_at_end` at 0.28673 V.

## Result: the trade and the pin capacitance (tt / 27 C)

The trade table is under "Design value" (ideal `R`, 2 pF). The pin
capacitance sweep, on the candidate at the three rail points:

| `cin` | `IN` at VIL after disconnect (us) | `OUT` at 50 % (us) | Time constant read back (pF) |
|---|---|---|---|
| 0.2 pF | 0.40-0.40 | 0.24-0.25 | 0.330-0.335 |
| 2 pF | 2.56-2.57 | 1.57-1.62 | 2.130-2.135 |
| 10 pF | 12.20-12.20 | 7.47-7.70 | 10.13-10.14 |

The release time is 1.204 x R x (`cin` + 133 fF), so a board that puts 10 pF
on the pin releases in about 12 us and 0.2 pF in 0.4 us; the design value's
2.0-3.1 us is the populated-board figure. The trade table above uses an
ideal `R`, which lacks the body's capacitance.

## Alternative measured: `nfet_03v3` gated by `VDD_LOGIC`

`XMNPD IN VDD_LOGIC GND_LOGIC GND_LOGIC nfet_03v3 L=25u W=0.24u`: 6 um2 of
gate against the resistor's 1,712 um2 of body, and off when the logic rail is
away. Same 45-point `hi-disc` grid, **45 of 45 pass**. Hold current 1.55 uA
(`ss/125 C`, 2.97 V) to 6.06 uA (`ff/-40 C`, 3.63 V); `IN` at VIL 0.95-2.96
us after the disconnect; `OUT` at 50 % 0.66-2.11 us. Its effective
resistance at the hold point is 0.60-1.91 Mohm over the grid and moves
-24 % / +36 % over temperature, where the resistor's is 0.80-1.21 Mohm and
+0.9 % / -0.2 %. It reaches VIL sooner than the resistor at 43 of 45 points
-- 1.60 us against 2.57 us at tt / 27 C / 3.3 V -- but later at `ff/125 C`,
2.97 V (2.097 against 2.045 us) and `sf/125 C`, 2.97 V (2.772 against
2.567 us). It is usually faster because a MOSFET's conductance rises as the pin
falls (0.39 Mohm effective at 0.3 V against 1.03 Mohm at the rail), which is
also why "its" resistance is not one number. Not chosen; see "Candidate".

## Limitations of this measurement

Stated so a reader does not have to infer them:

- **Schematic level.** The pin capacitance is an ideal capacitor, not a
  modelled pad and ESD structure; the controller is an ideal source behind
  an ideal switch with no charge injection; its off-state leakage is the
  switch's 1e15 ohm. A real disconnected driver's leakage (nA to uA) is
  not modelled -- the design value's tolerance to it is argued from
  `V = I x R`, not measured.
- **The pin capacitance is an assumption.** 2 pF is a populated-board
  estimate; the sweep bounds the release time between 0.4 us (0.2 pF) and
  12 us (10 pF) at tt / 27 C only.
- **No release-time bound exists to grade against.** Decision 2 leaves the
  settling time open; the crossing times are reported, and the record
  proposes 2.0-3.1 us with 2 pF as the figure a ratifier can accept or bound.
- **The resistor model is linear and without mismatch.** `r_vc1`/`r_vc2`
  are 0 and `sw_stat_mismatch` is 0, so `R` is flat across the rail voltage
  by construction and the spread is the family's `res_ff`/`res_ss`
  corners; no Monte Carlo was run. The body's modelled field-oxide
  capacitance (71 fF at the `IN` end) is inside the 133 fF read back.
- **UVLO scope.** [DR-0022](../../spec/decision-records/0022-uvlo-low-line-lockout-no-value-timing-rows.md)
  proposes a timing exception only at `ss` and `sf`, -40 C, 2.97 / 4.50 V.
  The unmodified block's cold nominal-rail lockout and the NMOS
  alternative's room-temperature low-line lockout are separate findings.
  The clamp readings identify the locked states. Their causes remain open.
- **Nominal rails only.** The 6 V stretch point is not run (see "Method").
- **`batch_ngspice_init_unverified`** appears on every member: the fleet's
  runner does not report whether it applied `options.ngspice_init`. The
  printed readings carry 11 significant digits, as the init asks; the same
  advisory is on the committed drive envelopes.

## What this does and does not settle

- It settles that Decision 2's floating-pin default is implementable with
  one PDK resistor whose cost is 2.5-4.5 uA of controller load and about
  3,000 um2, and gives the number a schematic or layout change can lock to:
  **1.000 Mohm nominal, `ppolyf_u`, 0.8 um wide**, released in 2.0-3.1 us with
  a 2 pF pin.
- It does **not** change `design/gate_driver_core.sch`, the layout, or any
  ratified text. Adopting the element is the subsequent change the issue
  names, and the proposed decision record 0032 awaits operator
  ratification.
- It does not address `VDD_LOGIC` absent, which decision record 0001
  records as an open item: with the logic rail away this bench does not
  run, and a resistor to `GND_LOGIC` would hold a driven-high pin at
  V / 1 Mohm into the logic ground.
- T1 item 5 is not declared passing by this study.

## Evidence

Nine current member reports on the batch fleet: five from klt
`0.10.10.dev246+gee6e74a21e78` and the four candidate-body reports from klt
`0.10.11.dev33+gcaa7195755de`, all against runner `0.10.0` (`runner_compatibility: match`), ngspice `47`, PDK
`gf180mcuD` at the worker's stamp `open_pdks f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`
(`models_lib_sha256 f6f4a96e18…`, client and runner agreeing, the build
DR-0024 and DR-0026 ran). Per-unit timeout 60 s puts a 45-point request's
serial bound at 2,820 s, under the fleet's 3,600 s job ceiling; the longest
member ran 31 s.

| Member report | Points | Verdict | Job | Round |
|---|---|---|---|---|
| `request-hi-disc-unmodified` | 45 | fail (exit 3, graded) | `klt-sim-5caccc6bdae7` | r5 |
| `request-hi-disc-candidate` | 45 | pass | `klt-sim-741de4019d0a` | w800 |
| `request-hi-disc-nmos` | 45 | pass | `klt-sim-19fc64a6c141` | r2 |
| `request-hi-disc-tradeoff` | 9 | pass | `klt-sim-14314708305e` | r1 |
| `request-lo-disc-unmodified` | 45 | pass | `klt-sim-6e4b24119d98` | r1 |
| `request-lo-disc-candidate` | 45 | pass | `klt-sim-a2e12718c0d0` | w800 |
| `request-driven-unmodified` | 45 | fail (exit 3, 3 UVLO-locked points) | `klt-sim-41f62fff01b7` | r6 |
| `request-driven-candidate` | 45 | fail (exit 3, 2 UVLO-locked points) | `klt-sim-19d162f90ecd` | w800 |
| `request-cin-sensitivity` | 9 | pass | `klt-sim-c75c561651a6` | w800 |

**Superseded.** The candidate-body members of rounds r1, r3 and r4
(`klt-sim-ce21aa989267`, `-c5bb3e0838a6`, `-5479511a0ddf`, `-124dee57316d`)
ran a 0.42 um x 1054.13 um body, below `PRES.1`. They are retained as
append-only evidence and nothing above is quoted from them. The `w800` round
replaces them in one `--batch-set` with all four launched.

Rounds r1-r6 are one submission retried. The first `--batch-set` launched
three of its nine members and had six refused by the fleet's fail-closed
launch checks (`batch_launch_credentials`: the provision script's IMDS
calls timed out, and EC2 describe-instances throttled) while the fleet sat
over its vCPU budget; each retry launched what it could and was refused the
rest. Every member was produced exactly once; the aggregate envelope of
each round records its refusals beside the reports it collected, and the
stale pending jobs were cancelled. Nothing was run locally for the committed
evidence: the only local runs are the single-corner probes named in
"Method" and "Candidate".

## Reproduce

```bash
python3 sim/input-pulldown-study/klt/gen_requests.py   # regenerates the eight bodies and nine requests
cd sim/input-pulldown-study/klt
klt sim --backend batch --wait-for-capacity 600 --max-in-flight 4 \
  --batch-set request-hi-disc-unmodified.json request-hi-disc-candidate.json \
  request-hi-disc-nmos.json request-hi-disc-tradeoff.json \
  request-lo-disc-unmodified.json request-lo-disc-candidate.json \
  request-driven-unmodified.json request-driven-candidate.json \
  request-cin-sensitivity.json \
  --report-out ../envelopes/<date>-<sha>-klt-sim-input-pulldown.json \
  -o ../envelopes/<date>-<sha>-input-pulldown/ --format json
```

The aggregate reads `fail` by design: the unmodified block's `hi-disc`
member and the two `driven` members fail their graded limits. The committed
envelopes were produced in the rounds of "Evidence", each the same
command over the members it names.
