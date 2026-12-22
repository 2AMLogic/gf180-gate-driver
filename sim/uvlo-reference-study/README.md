# UVLO reference studies

Schematic-level studies of the UVLO reference named in decision record 0018
("Why no design fix is undertaken here"), on one harness and one set of ratified
bounds. Both studies retain the design in `design/`, the layout in `layout/`
and the limits in `spec/gate-driver.md`.

Two candidates have been measured, both against the DR-0018 baseline:

| Candidate | Issue | Reference mechanism | Result |
|---|---|---|---|
| 3-diode stack | #412 (record 0023) | 3 diode-connected `nfet_06v0` in series: `N x Vgs` | **negative** — 2 of 15 corners, spread unchanged |
| `Vbe`/`dVbe` core | #457 (this study) | substrate PNPs `pnp_05p00x05p00`: junction `Vbe` + PTAT `dVbe` | **positive** — 15 of 15 corners, falling-trip spread 91 mV |
| same, adoption gates 3 + 4 | #556 (this study) | — | **gate 3 satisfied** (startup grid 165/165 units pass, `MKICK`-deleted control detected as failing); **gate 4 costed** (the 50 MOhm `Rfb` dominates; high-sheet flavour proposal below) |
| same, lockout response time | #1202 (this study, record 0030) | — | ideal-resistor candidate **passes 15 of 15** (58-161 ns against the ratified 500 ns); PDK-resistor variant **fails the three `ss` corners** (547-560 ns) — the divider tap sets the delay; recorded as a condition on adoption |
| same, loop-amplifier input-pair area | #1183 (study 4) | — | **negative** — input pair enlarged 25x in area: per-corner trip sigma falls about 2 %, all 15 corners still fail both 3-sigma windows; paired draws differ by 71.5-76.4 mV (falling trip, per corner) |

Read the two sections below in that order; the second is the follow-up record
0023's Consequences section asks for ("a reference with weaker
process/temperature dependence").

| File | What |
|---|---|
| `uvlo_stacked_ref.spice` | #412 candidate. Flat fragment like `design/netlist/uvlo.spice`. |
| `uvlo_bandgap_ref.spice` | #457 candidate. Same shape; `Vbe`/`dVbe` reference. |
| `uvlo_bandgap_ref_pdk_r.spice` | #555 variant of the #457 candidate: every ideal `R` replaced by a PDK poly-resistor device (DR-0024 gate 2). |
| `uvlo_bandgap_ref_pdk_r_bigpair.spice` | #1183 variant of the #555 PDK-resistor candidate: the loop amplifier's input pair enlarged from 10u x 2u to 50u x 10u per device, nothing else changed. |
| `uvlo_bandgap_ref_nokick.spice` | #556 gate-3 negative control: the #457 candidate with exactly `XMKICK` deleted. |
| `klt/request-trip.json`, `klt/body-trip.spice` | #412 trip request/body. |
| `klt/request-bandgap-trip.json`, `klt/body-bandgap-trip.spice` | #457 trip request/body. Copies of the #412 pair; only the `netlist` key and the DUT `.include` differ. |
| `klt/request-bandgap-pdk-r-trip.json`, `klt/body-bandgap-pdk-r-trip.spice` | #555 gate-2 trip request/body. Copies of the #457 pair; only the `netlist` key and the DUT `.include` differ. |
| `klt/request-bandgap-pdk-r-trip-slow.json`, `klt/body-bandgap-pdk-r-trip-slow.spice` | #1201 slow-ramp trip request/body: the #555 pair with the triangle at 200 us per edge. The request is the shared `trip()` at that edge — only the `netlist` key, the transient stop (`10n 400u`) and the falling search's `TD=200u` differ from the #555 request's. |
| `klt/request-bandgap-response.json`, `klt/body-bandgap-response.spice` | #1202 response request/body for the #457 candidate. The request is the sign-off `request-response.json` plus five appended rows; the body is the sign-off `body-response.spice` with only the DUT `.include` changed. |
| `klt/request-bandgap-pdk-r-response.json`, `klt/body-bandgap-pdk-r-response.spice` | #1202 response request/body for the #555 PDK-resistor variant. Same as the pair above; only the `netlist` key and the DUT `.include` differ. |
| `klt/campaign-bandgap-pdk-r.json` | #555 gate-1 `klt yield-campaign` spec (seeded mismatch campaign + negative control). |
| `klt/request-bandgap-pdk-r-trip-mc0.json` | #555 determinism-control request (`mismatch_scale: 0`). |
| `klt/request-bandgap-pdk-r-bigpair-trip.json`, `klt/request-bandgap-pdk-r-bigpair-trip-mc0.json`, `klt/body-bandgap-pdk-r-bigpair-trip.spice` | #1183 trip request, determinism control and body. The #555 requests and body; only the `netlist` key and the DUT `.include` differ. |
| `klt/campaign-bandgap-pdk-r-bigpair.json` | #1183 `klt yield-campaign` spec. The #555 campaign spec; only the `netlist` key differs (same draws, seeds, limits and negative control). |
| `klt/gen_startup_requests.py` | Generates 37 requests using `sim/harness/klt_uvlo.py`: twelve #556 startup cases, four earlier trip requests, the #1201 slow-ramp grid, two #1183 enlarged-pair trip requests, the #1214 device-budget and mirror diagnostics, two #1202 response requests, and the twelve startup and two trip requests for the #1234 1k-flavour candidate. The trip and response cases use the same builders as sign-off. The response cases append the study measurements. It also renders five of the bodies above — `body-trip.spice`, `body-bandgap-pdk-r-trip.spice`, `body-bandgap-pdk-r-trip-slow.spice`, `body-bandgap-pdk-r-bigpair-trip.spice` and `body-bandgap-pdk-r-response.spice` — from the #457 pair's shared text, each under its own header with the one documented card substituted, and the twelve `body-startup-*.spice` bodies below from the #457 trip body's boundary cards (its `.options`, the includes, the load and the ground tie), each under its own header with its supply card in place of the triangle and the negative control's DUT `.include` swapped for the MKICK-deleted copy; the #457 pair's two decks are the hand-kept sources. `sim/test_gen_requests.py` checks all 37 requests and those bodies byte-for-byte. |
| `klt/body-startup-*.spice`, `klt/request-startup-*.json` | #556 gate-3 startup grid: twelve stimulus request/body pairs (five ramp rates, three stuck rails, brown-out, two dead-init points, one negative control). The bodies are rendered by `klt/gen_startup_requests.py` from the #457 trip body's boundary cards, so the twelve stimuli share the trip envelope's load and simulator option; each keeps its own header and supply card. |
| `klt/body-bandgap-pdk-r-1k-trip*.spice`, `klt/body-startup-pdk-r-1k-*.spice` | `gen_startup_requests.py` derives the two 1k trips from the rendered PDK-resistor trip decks and the twelve 1k startup cases from their gate-3 decks. Each adds a provenance header and swaps the DUT include. The negative control uses the MKICK-deleted 1k DUT. |
| `klt/design.ngspice` | DR-0018 PDK globals, shared unchanged by all four studies. |
| `envelopes/20261106-453297f-klt-sim-uvlo-stacked-ref-trip.json` | #412 committed `klt sim` report (batch backend, 3 shards). |
| `envelopes/20261114-38154c7-klt-sim-uvlo-bandgap-ref-trip.json` | #457 committed `klt sim` report (batch backend, 3 shards). |
| `envelopes/20261120-e1cfcba-klt-sim-uvlo-bandgap-pdk-r-trip.json` | #555 gate-2 committed `klt sim` report (batch backend, 3 shards). |
| `envelopes/20261120-e1cfcba-klt-sim-uvlo-bandgap-pdk-r-trip-mc0.json` | #555 determinism-control `klt sim` MC report (batch backend). |
| `envelopes/20261120-e1cfcba-klt-sim-uvlo-bandgap-pdk-r-mc.json` | #555 gate-1 nominal mismatch campaign `klt sim` report (batch backend, 4 shards; 15,000 samples). |
| `envelopes/20261120-e1cfcba-klt-sim-uvlo-bandgap-pdk-r-mc-control.json` | #555 known-bad control campaign `klt sim` report (`mismatch_scale: 2.5`). |
| `envelopes/20261120-e1cfcba-klt-yield-uvlo-bandgap-pdk-r-mc.json` | #555 `klt yield` report over the nominal + control campaigns. |
| `envelopes/20261121-0160c0d-klt-sim-uvlo-bandgap-startup.json` (+ `20261121-0160c0d-uvlo-bandgap-startup/`) | #556 gate-3 committed `klt sim --batch-set` evidence: one aggregate envelope over twelve member reports (batch backend, 12 jobs, all done exit 0 — the negative-control member's job exit 3 is its graded FAIL, by design). |
| `envelopes/20261221-2bb4316-klt-sim-uvlo-bandgap-pdk-r-trip-ramp-rates.json` (+ `20261221-2bb4316-uvlo-bandgap-pdk-r-trip-ramp-rates/`) | #1201 committed `klt sim --batch-set` evidence: one aggregate envelope over two member reports, the #555 candidate's 15-corner trip grid at the 20 us harness ramp (re-run) and at 200 us per edge (batch backend, 2 jobs, both done exit 0). |
| `envelopes/20261221-59d082a-klt-sim-uvlo-baseline-response-control.json` | #1202 control: the sign-off `request-response.json` re-run on the present UVLO (batch backend, 3 shards). |
| `envelopes/20261221-59d082a-klt-sim-uvlo-bandgap-response.json` | #1202 committed `klt sim` report, #457 candidate (batch backend, 3 shards). |
| `envelopes/20261221-59d082a-klt-sim-uvlo-bandgap-pdk-r-response.json` | #1202 committed `klt sim` report, #555 PDK-resistor variant (batch backend, 3 shards; one shard's exit 3 is the graded FAIL of the `ss` corners). |
| `envelopes/20261221-bbe0897-klt-sim-uvlo-bandgap-pdk-r-bigpair-trip.json` | #1183 nominal trip sweep of the enlarged-pair variant (batch backend, 3 shards). |
| `envelopes/20261221-bbe0897-klt-sim-uvlo-bandgap-pdk-r-bigpair-trip-mc0.json` | #1183 determinism-control `klt sim` MC report (`mismatch_scale: 0`). |
| `envelopes/20261221-bbe0897-klt-sim-uvlo-bandgap-pdk-r-bigpair-mc.json` | #1183 seeded mismatch campaign `klt sim` report (batch backend, 4 shards; 15,000 samples on study 3's seeds). |
| `envelopes/20261221-bbe0897-klt-sim-uvlo-bandgap-pdk-r-bigpair-mc-control.json` | #1183 known-bad control campaign `klt sim` report (`mismatch_scale: 2.5`). |
| `envelopes/20261221-bbe0897-klt-yield-uvlo-bandgap-pdk-r-bigpair-mc.json` | #1183 `klt yield` report over the nominal + control campaigns. |

Both requests carry the same ramp (`tran 10n 40u`, a 0 -> 6 V -> 0 V triangle at
20 us per edge), the same 5 process x 3 temperature points, and the same
ratified bounds: falling trip 3.3-3.9 V, rising trip 3.6-4.2 V.

---

# Study 1: stacked-diode reference (issue #412)

Replace the single diode-connected `nfet_06v0` reference (divider gain about
5x) with a multi-diode stack, so the divider gain is near unity.

**Result: negative.** The 3-diode candidate does not improve the PVT spread. It
passes 2 of 15 corners, against 4 of 15 for the DR-0018 baseline, and its
worst-case rising trip is **5.110 V** (`ss/-40C`), above the 4.50 V low-line
floor. One corner (`fs/125C`) errors in ngspice.

## Candidate

Comparator, buffer and `MPD` devices are copied unchanged from
`design/netlist/uvlo.spice`. Changes:

- `MREF` becomes a stack of **N = 3** diode-connected `nfet_06v0` (each
  `L=0.7u W=10u`, bulk on `GND_DRV`, so the upper devices see body effect). The
  comparator reference input (`MINN` gate) is the top of the stack.
- `MTAIL`'s gate moves to the bottom tap (`nref1`, one Vgs). Left on the top of
  the stack it would see about 3 V and draw far more tail current. This is a
  connection change, not a device change; it is a deliberate deviation from
  "copy unchanged".
- `Rref` 800k -> 300k, `R1` 880k -> 150k, `R2` 200k -> 450k (divider gain 0.75
  instead of 0.185), `Rfb` 16000k -> 4000k (hysteresis about 0.30 V at tt/27 C).

Sizing was by single-corner `klt sim --backend local` probes at tt/27 C
(N = 4: stack never crosses the divider, because body effect puts it near
`VDD_DRV`; N = 3 with `Rfb` 800k/2000k/4000k/6000k gave 1.05/0.49/0.30/0.24 V
hysteresis). The sizing target was tt/27 C only; no corner-aware search was
done, so a different N/`Rref`/divider point is not excluded by this study.

## Result (15 corners)

DR-0018 baseline for reference: falling 2.23-4.74 V, 4 of 15 corners pass
(`sim/uvlo-trip-verification/klt/envelopes/20261028-d7a2b69-klt-sim-uvlo-trip.json`).

| Corner | Falling (V) | Rising (V) | Hysteresis (V) | Baseline falling / rising (V) | Status |
|---|---|---|---|---|---|
| `tt/-40C` | 4.069 | 4.350 | 0.281 | 4.005 / 4.333 | fail |
| `tt/27C` | 3.708 | 4.011 | 0.303 | 3.606 / 3.931 | pass |
| `tt/125C` | 3.149 | 3.494 | 0.346 | 3.017 / 3.341 | fail |
| `ff/-40C` | 3.342 | 3.598 | 0.256 | 3.260 / 3.542 | fail |
| `ff/27C` | 2.953 | 3.234 | 0.281 | 2.849 / 3.126 | fail |
| `ff/125C` | 2.330 | 2.664 | 0.334 | 2.231 / 2.503 | fail |
| `ss/-40C` | 4.798 | 5.110 | 0.312 | 4.737 / 5.115 | fail |
| `ss/27C` | 4.454 | 4.790 | 0.336 | 4.352 / 4.726 | fail |
| `ss/125C` | 3.933 | 4.308 | 0.375 | 3.786 / 4.162 | fail |
| `fs/-40C` | 2.892 | 3.692 | 0.800 | 3.468 / 3.775 | fail |
| `fs/27C` | 2.364 | 3.212 | 0.848 | 3.060 / 3.365 | fail |
| `fs/125C` | — | — | — | 2.449 / 2.757 | **error** (`ngspice_fatal`, measurement out of interval) |
| `sf/-40C` | 4.629 | 4.901 | 0.272 | 4.526 / 4.876 | fail |
| `sf/27C` | 4.300 | 4.576 | 0.276 | 4.137 / 4.481 | fail |
| `sf/125C` | 3.798 | 4.086 | 0.288 | 3.566 / 3.906 | pass |

(Baseline values are from the committed DR-0018-era envelope; the baseline
corner `fs/-40C` passes there, the candidate's does not.)

Counts against the ratified windows:

- Falling in 3.3-3.9 V: **3 of 15** (`tt/27C`, `ff/-40C`, `sf/125C`).
- Rising in 3.6-4.2 V: **3 of 15** (`tt/27C`, `fs/-40C`, `sf/125C`).
- Both windows (row passes): **2 of 15** (`tt/27C`, `sf/125C`). 12 fail, 1 errors.
- Falling-trip spread 2.33-4.80 V; baseline 2.23-4.74 V.
- **Worst-case rising trip 5.110 V (`ss/-40C`) vs the 4.50 V floor: does not
  clear it** (worse than the floor by 0.61 V). Rising trip exceeds 4.50 V at
  `ss/-40C`, `ss/27C`, `sf/-40C` and `sf/27C`.

## Reading

The trip point tracks N x Vgs(process, temperature) with a gain near one, so
the fractional spread of the reference is carried straight through; lowering
the divider gain removes the 5x multiplier on the *divider* but not the
absolute dependence of the threshold on the stack's Vgs, and body effect on
the upper devices adds process/temperature sensitivity. The hypothesis in
DR-0018 that the divider gain is the cause of the spread is not supported by
this measurement. The `fs` corners also show hysteresis of 0.8 V, i.e. the
comparator does not stay balanced there at the multi-Vgs common-mode level.

## Supply current

DC current drawn from `VDD_DRV` at 5 V, tt, 27 C, one `.op` (`vsup#branch`,
UVLO in the "ok" state): **34.5 uA**. This was a single local ngspice check, not
a `klt sim` corner, and the baseline was not measured here.

## Reproduce

```bash
cd sim/uvlo-reference-study/klt
klt sim --backend batch --hosts 3 \
  --report-out ../envelopes/<date>-<sha>-klt-sim-uvlo-stacked-ref-trip.json \
  --format json request-trip.json
```

The committed envelope was produced with klt `0.9.2.dev47+g581de87616d8`
against runner `0.9.0` (job ids under `environment.remote.fleet`).

---

# Study 2: `Vbe`/`dVbe` (bandgap-type) reference (issue #457)

The follow-up decision record 0023 names in its own Consequences section:
"A follow-up should evaluate a reference with weaker process/temperature
dependence before any schematic change is made." Study 1 showed the trip point
tracks `N x Vgs`, so the candidate here derives the reference from junction
physics instead — `Vbe` of a substrate PNP (CTAT) summed with a PTAT `dVbe`.

**Result: positive.** The `Vbe`/`dVbe` candidate passes **15 of 15 corners** on
both windows, with a falling-trip spread of **91 mV** (3.550-3.641 V) against
2.51 V for the DR-0018 baseline and 2.47 V for the 3-diode candidate. Its
worst-case rising trip is **3.988 V** (`ss/125C`), which **clears** the 4.50 V
low-line floor by 0.512 V — the failure Finding 2 of DR-0018 reported and
study 1 did not fix. No corner errors. DC supply current is 34.8 uA, within
0.3 uA of study 1's 34.5 uA and about 1.9x the DR-0018 baseline's 17.95 uA
(measured here for the first time; study 1 did not measure it).

This is a schematic-level measurement of a reference *mechanism*. It is not a
proposal to change `design/uvlo.sch`; see "What this does and does not settle".

## Where the mechanism came from

Per the issue's AC1 research question: the sibling `2AMLogic/gf180-bandgap`
core **cannot** be taken by reference at this block's supply range. All 42 of
its core MOS devices are `*_03v3` (`sim/dut/bandgap_top.spice`,
`sim/dut/bandgap_amp.spice`) and its ratified `spec/decision-records/0002-supply-voltage-scope.md`
reads "3.3V-only for wave 1 … No 5V-flavor work is undertaken in wave 1",
against `VDD_DRV`'s 4.5 / 5.0 / 5.5 V tolerance points here.

What *is* reusable is its reference mechanism and device choice: its core's
reference is three vertical substrate PNPs (`XQ1`/`XQ2`/`XQ3`, device
`pnp_05p00x05p00`, `m=1/4/1`), and both repos pin `gf180mcuD`, so the device is
available to this harness. This candidate borrows that — PNPs for the
reference, this block's own `*_06v0` devices for the mirror, amplifier and
comparator — and nothing else.

## Candidate

`uvlo_bandgap_ref.spice`. Comparator (`MTAIL`/`MINP`/`MINN`/`MLOADP`/`MLOADN`),
the two-inverter buffer and `MPD` are copied device-for-device from
`design/netlist/uvlo.spice`, so any movement in the result is attributable to
the reference. Two **connection** changes, of the same kind study 1 made to
`MTAIL`: `MINN`'s gate is the new reference node `nvref` and `MTAIL`'s gate is
the core's bias node `nib`, because the diode-connected-NMOS node `nref` that
both used no longer exists.

Replacing `Rref`/`MREF`:

- Two matched `pfet_06v0` mirror legs (`MP1`, `MP2`, `L=2u W=5u`, gates on
  `nfb`) feed leg A (`nvref` -> `Rsa` 275k -> `Q1`, `pnp_05p00x05p00` `m=1`) and
  leg B (`nvb` -> `Rsb` 275k -> `Rp` 27k -> `Q2`, same device at `m=8`).
- A loop amplifier (`nfet_06v0` input pair `MAMP1`/`MAMP2`, `pfet_06v0` mirror
  load `MALP1`/`MALP2`, tail `MATAIL` biased from `nib`) forces
  `V(nvref) = V(nvb)`. With equal mirror currents and an 8:1 emitter-area
  ratio that gives `I * Rp = Vbe1 - Vbe2 = (kT/q) * ln(8)`, so

      Vref = V(nvref) = Vbe1 + (Rsa/Rp) * (kT/q) * ln(8)

  — a CTAT term plus a PTAT term. `Rsa/Rp = 275k/27k = 10.19` is the
  first-order zero-TC ratio for this device: `dVbe/dT = (Vbe - Eg/q)/T -
  xti*(kT/q)/T = -1.83 mV/K` and `d(dVbe)/dT = ln(8)*k/q = +0.179 mV/K`.
  Measured at tt/27 C, 5 V, one `.op`: `Vref = 1.2264 V`, leg current
  `1.985 uA` in each of `MP1`/`MP2`, and `V(ne1) - V(ne2) = 53.9 mV` — i.e.
  `(kT/q)*ln(8)` as designed, within 0.4 mV.
- Putting the **same** `Rsa` in both legs is what raises the amplifier's input
  common mode from `Vbe` (0.70 V) to `Vref` (1.23 V) without changing the PTAT
  equation above. An `nfet_06v0` input pair cannot run at a 0.70 V common
  mode: the pair's measured `vth` at this operating point is **0.860 V**
  (`MAMP1`, `L=2u`), so at `Vbe` it would sit ~160 mV below threshold. At the
  1.23 V common mode it sits at `vgs = 0.873 V`, 13 mV of overdrive, carrying
  0.97 uA. This is the one structural departure from the sibling's 3.3 V cell,
  which does run its pair at `Vbe`.
- `XCC` (`cap_mim_2f0_m4m5_noshield`, 40u x 40u, 3.2 pF, `VDD_DRV` to `nfb`)
  compensates the loop. It is load-bearing: delete it and the same deck at the
  same sizing gives falling 3.071 V / rising 3.606 V at tt/27 C (the falling
  trip is then **outside** the 3.3 V floor), with `V(nvref)` wandering over
  1.131-1.193 V across the 15-25 us window instead of holding 1.22-1.24 V.
  This is the only non-ideal passive in either candidate, and it is the reason
  the request's `mimcap_*` corner sections now matter for this study.
- `Rdet`/`MSENSE`/`MKICK` are the startup circuit — see below.
- Divider re-valued for the 1.23 V reference instead of the baseline's single
  `Vgs` (measured `V(nref) = 0.756 V` at 5 V, tt, 27 C): `R1` 880k -> 960k,
  `R2` 200k -> 450k (gain 0.319 instead of 0.185), `Rfb` 16000k -> 50000k.

Sizing was by single-corner local `ngspice -b` probes at tt/27 C, the same way
study 1 sized its candidate: `Rsa`/`Rp` from the zero-TC ratio above, then
`R1` and `Rfb` to put the falling trip at the centre of 3.3-3.9 V and the
rising trip at the centre of 3.6-4.2 V. **The ratified bounds were not moved
and nothing was tuned per corner** — the 15-corner grid below was run once,
after the tt/27 C sizing was fixed and committed.

## Result (15 corners)

Both predecessors for reference: DR-0018 baseline falling 2.23-4.74 V, 4 of 15
corners pass (`sim/uvlo-trip-verification/klt/envelopes/20261028-d7a2b69-klt-sim-uvlo-trip.json`);
3-diode candidate falling 2.33-4.80 V, 2 of 15 (study 1 above).

| Corner | Falling (V) | Rising (V) | Hysteresis (V) | 3-diode falling / rising (V) | Baseline falling / rising (V) | Status |
|---|---|---|---|---|---|---|
| `tt/-40C` | 3.590 | 3.897 | 0.308 | 4.069 / 4.350 | 4.005 / 4.333 | pass |
| `tt/27C` | 3.593 | 3.905 | 0.312 | 3.708 / 4.011 | 3.606 / 3.931 | pass |
| `tt/125C` | 3.588 | 3.903 | 0.315 | 3.149 / 3.494 | 3.017 / 3.341 | pass |
| `ff/-40C` | 3.563 | 3.848 | 0.285 | 3.342 / 3.598 | 3.260 / 3.542 | pass |
| `ff/27C` | 3.562 | 3.848 | 0.286 | 2.953 / 3.234 | 2.849 / 3.126 | pass |
| `ff/125C` | 3.550 | 3.834 | 0.284 | 2.330 / 2.664 | 2.231 / 2.503 | pass |
| `ss/-40C` | 3.622 | 3.956 | 0.334 | 4.798 / 5.110 | 4.737 / 5.115 | pass |
| `ss/27C` | 3.634 | 3.975 | 0.341 | 4.454 / 4.790 | 4.352 / 4.726 | pass |
| `ss/125C` | 3.641 | 3.988 | 0.348 | 3.933 / 4.308 | 3.786 / 4.162 | pass |
| `fs/-40C` | 3.584 | 3.882 | 0.299 | 2.892 / 3.692 | 3.468 / 3.775 | pass |
| `fs/27C` | 3.586 | 3.890 | 0.303 | 2.364 / 3.212 | 3.060 / 3.365 | pass |
| `fs/125C` | 3.581 | 3.887 | 0.305 | — / — (**error**) | 2.449 / 2.757 | pass |
| `sf/-40C` | 3.596 | 3.914 | 0.318 | 4.629 / 4.901 | 4.526 / 4.876 | pass |
| `sf/27C` | 3.601 | 3.924 | 0.323 | 4.300 / 4.576 | 4.137 / 4.481 | pass |
| `sf/125C` | 3.597 | 3.923 | 0.327 | 3.798 / 4.086 | 3.566 / 3.906 | pass |

Counts against the ratified windows:

- Falling in 3.3-3.9 V: **15 of 15**.
- Rising in 3.6-4.2 V: **15 of 15**.
- Both windows (row passes): **15 of 15**. 0 fail, **0 error** — including
  `fs/125C`, the corner that errored (`ngspice_fatal`, measurement out of
  interval) for the 3-diode candidate. The envelope's `errored` and
  `inconclusive` counts are both 0 and `diagnostic_counts.by_code` is empty, so
  no corner was dropped.
- Falling-trip spread **3.550-3.641 V (91 mV)**; 3-diode 2.33-4.80 V
  (2.47 V), baseline 2.23-4.74 V (2.51 V). A 27x reduction against the
  baseline.
- **Worst-case rising trip 3.988 V (`ss/125C`) vs the 4.50 V floor: clears it**
  with 0.512 V of margin. No corner's rising trip exceeds 4.50 V. The 3-diode
  candidate exceeded it at four corners and the baseline at three.
- Hysteresis 0.284-0.348 V across all 15 corners, against 0.256-0.848 V for the
  3-diode candidate (whose `fs` corners reached 0.8 V).

## Reading

`Vbe` is set by `Is` and `Eg` rather than by `Vt`, and the PDK's `bjt_ss`/`bjt_ff`
sections move `Is` by only 0.65x/1.35x — which, through `Vbe = (kT/q) ln(I/Is)`,
is +11 mV / -8 mV of `Vbe`, against the hundreds of millivolts of `Vt` spread
the two `Vgs`-derived references carry. Summing a PTAT `dVbe` at the zero-TC
ratio then removes the first-order temperature term as well. So the result is
what the mechanism predicts, and it is the mechanism — not a sizing choice —
that record 0023 identified as the problem and this study changes.

The residual 91 mV of spread is **not** in the reference. Over the five
single-corner local ramp probes (`tt/27C`, `ss/-40C`, `ff/125C`, `fs/125C`,
`sf/-40C`), the min/max of `V(nvref)` across the whole 15-25 us window — which
includes the switching transient itself, so it is an upper bound on the
reference's variation rather than a settled spread — is 1.215-1.239 V, about
2%. On the tt/27 C ramp `V(nvref)` moves only 2 mV between `VDD_DRV` = 3.0 V
and 6.0 V. The trip ordering that remains
(`ss` highest, `ff` lowest) is the sign of the **comparator's** offset, which
is still `Vt`-dependent, divided by the 0.319 divider gain. If this reference
is ever taken toward a design change, the comparator offset — not the
reference — is the next thing to attack.

## Startup and the zero-current state

A `Vbe`/`dVbe` core has a degenerate zero-current operating point that the
3-diode candidate did not: `I = 0` also satisfies `V(nvref) = V(nvb)`. This is
safety-relevant for a UVLO, so it was measured rather than assumed.
`Rdet`/`MSENSE`/`MKICK` break it: with the core dead, `nvref` is low, `MSENSE`
is off, `Rdet` pulls `ndet` to `VDD_DRV`, and `MKICK` pulls the mirror gate
`nfb` to `GND_DRV`, forcing current into the legs.

Measured at 27 C with the core initialised dead
(`.ic v(nfb)=VDD v(nvref)=0 v(nvb)=0 v(nib)=0 …`, `tran … uic`, 200 us at a
fixed `VDD_DRV`), with and without `MKICK` present:

| `VDD_DRV` | `MKICK` | settled `V(nvref)` | settled `lockout` | `I(VDD_DRV)` |
|---|---|---|---|---|
| 5 V | present | 1.226 V | low (released — correct, 5 V is above trip) | 34.7 uA |
| 5 V | deleted | **0.373 V** | low | 3.6 uA |
| 3 V | present | 1.226 V | **high (locked out — correct)** | 59.6 uA |
| 3 V | deleted | **0.249 V** | **low (released — WRONG)** | 2.2 uA |
| 2 V | present | 1.225 V | **high (locked out — correct)** | 30.7 uA |
| 2 V | deleted | **0.117 V** | **low (released — WRONG)** | 1.4 uA |

(`I(VDD_DRV)` in that table includes the testbench's 100k `rpu` on `OUT`, which
is why the locked-out 3 V rows draw *more* than the released 5 V rows: with
`lockout` high, `MPD` pulls `OUT` low and `rpu` carries about 30 uA.)

Two things to state plainly:

1. **With the startup circuit, the core starts at every corner measured.** All
   15 envelope corners ramp from `VDD_DRV = 0`, so every one of them exercises
   startup, and all 15 produced both trip measurements. The five local
   single-corner probes settle `Vref` to 1.215-1.239 V. No zero-current
   latch-up was observed.
2. **`MKICK` is load-bearing, and its failure direction is the unsafe one.**
   When the core is left dead, `nvref` sits *below* the divider tap, so the
   comparator reads "supply is fine" and `lockout` stays low — the UVLO
   releases `OUT` at 2 V and 3 V. That is the opposite of the fail-safe
   direction. Any design that adopts this reference must treat the startup
   path as a signoff item, not an implementation detail; a single open in
   `MKICK`'s path disables the UVLO silently. The `Vgs`-stack references do not
   have this failure mode, which is the one respect in which they are safer.

## Supply current

DC current drawn from `VDD_DRV` at 5 V, tt, 27 C, one `.op` (`vsup#branch`,
UVLO in the "ok" state): **34.8 uA** — against 34.5 uA for the 3-diode
candidate, measured the same way. Measured breakdown from the same `.op`:

| Branch | Current | Note |
|---|---|---|
| `MTAIL` (comparator tail) | 23.07 uA | copied device `W=20u L=0.7u`, gate now on `nib` = 0.811 V |
| `MP1` + `MP2` + `MP3` (mirror legs) | 5.95 uA | the reference core proper |
| `MATAIL` (loop-amp tail) | 1.94 uA | |
| `R1`/`R2` divider | 3.52 uA | |
| `Rdet` | 0.25 uA | startup detector pull-up |
| `Rfb` | 0.07 uA | |
| **total** | **34.81 uA** | `vsup#branch` reads 34.84 uA |

For comparison, `design/netlist/uvlo.spice` itself — the DR-0018 baseline — was
measured the same way for this study and draws **17.95 uA** at 5 V, tt, 27 C
(`V(nref) = 0.756 V`). Study 1 did not measure the baseline, so this is the
first number for it; both candidates are about 1.9x the baseline.

So two thirds of the cell's current is the **copied comparator's** tail, not the
new reference: the `Vbe`/`dVbe` core and its amplifier together cost 7.9 uA. The
comparator tail is this large because `MTAIL` was copied unchanged at
`W=20u L=0.7u` and is now biased from `nib` rather than from the deleted `nref`
node; re-sizing it is a free lever for anything built on this, but re-sizing a
copied device would have broken the attribution this study depends on. Like
study 1's, this is a single local ngspice check, not a `klt sim` corner, and no
`Iq` bound for this cell is ratified — the number is reported, not targeted.

## Limitations of this measurement

Stated so a reader does not have to infer them:

- **`fs` and `sf` do not spread the BJT.** `request-bandgap-trip.json` inherits
  the #412 `corners` block unchanged (AC2), and only `tt`, `ff` and `ss` select
  a matching `bjt_typical`/`bjt_ff`/`bjt_ss` section; `fs` and `sf` both select
  `bjt_typical`. So 9 of the 15 points carry BJT process spread and 6 do not.
  Since the reference is now a BJT, the honest reading of "15 of 15" is: MOS
  spread is covered at all 15 points, BJT spread at 9.
- **Resistors are ideal `R` elements**, as in `design/netlist/uvlo.spice` and
  `uvlo_stacked_ref.spice`. The `res_*` corner sections therefore do not spread
  them. For this candidate the PTAT gain depends on the `Rsa/Rp` **ratio**,
  which tracks in a real poly resistor, but the absolute value sets `I` and so
  shifts `Vbe` logarithmically, and `R1`/`R2`'s ratio sets the divider gain
  directly. A candidate taken further should re-measure with `ppolyf_u`
  devices and the `res_*` sections live.
- **No mismatch and no Monte Carlo.** `klt/design.ngspice` sets
  `sw_stat_global=0` and `sw_stat_mismatch=0`, so these are nominal-corner
  runs. For this candidate that matters more than for study 1: the loop
  amplifier's input-pair offset is multiplied by `Rsa/Rp` = 10.19 on its way
  into `Vref`, so a 10 mV random offset is ~100 mV of `Vref` error, which is
  ~8% of the trip point. **Mismatch, not process corners, is the next
  measurement this candidate needs** — and it is the one that could still
  overturn the positive result above.
- **The 3-terminal `pnp_05p00x05p00` is a vertical substrate PNP**, so its
  collector is the substrate. Both its base and collector are tied to
  `GND_DRV`. In a block whose point is the 5 V/6 V devices, substrate current
  injection into a shared well is not modelled by this deck.
- **The measured hysteresis is not all `Rfb`.** With `Rfb` set to 100 GOhm (i.e.
  effectively removed) the same deck at the same sizing still shows 0.245 V of
  hysteresis at tt/27 C (falling 3.639 V, rising 3.884 V), against 0.312 V with
  `Rfb` = 50 MOhm. The residue is because the measurement probes `lockout`,
  which drives `MPD`'s
  ~15 pF gate (`W=10u m=800`), and the 20 us ramp is not slow enough for that
  transition to be instantaneous. The same artefact is present in the baseline
  and the 3-diode harness — the three columns above are comparable — but no
  hysteresis number from this harness should be read as a static property.
- **`klt` reports `06v0` as an `unmoved_devices` entry for `ff`/`ss`/`fs`/`sf`**
  in `environment.corner_coverage` (also true of the committed #412 envelope,
  where it went unremarked). **This is a false positive and the 15-corner grid
  above does skew the 6 V devices.** Verified two ways. (1) The installed deck:
  all five top-level sections set distinct `.param nfet_06v0_vth0` values
  (`typical` 0, `ff` -0.1298, `ss` +0.1193, `fs` `-0.1298*0.75`, `sf`
  `0.1193*0.75`), plus `nfet_06v0_vsat`/`tox` and `pfet_06v0_dvth0`, which the
  commonly-named `nfet_06v0_t`/`pfet_06v0_t` sub-libs then consume — so the
  skew is carried by `.param` override, not by sub-lib name, which is what the
  coverage classifier compares. (2) Committed evidence in this repo: the
  DR-0018 baseline UVLO is built entirely from `*_06v0` devices and ideal
  resistors, and its falling trip reads 2.849 V at `ff/27C`, 3.606 V at
  `tt/27C` and 4.352 V at `ss/27C` — which is impossible if the 6 V devices did
  not move. Filed upstream as `2AMLogic/klayout-tools#5663`, because the field
  reads as "your corner sweep did not move the devices you care about" on
  exactly this block's device flavor, and `klt signoff` consumes the same
  coverage block.

## What this does and does not settle

- It settles record 0023's open question: a reference that does not derive from
  `Vgs` **does** collapse the UVLO trip spread on this harness, from 2.5 V to
  91 mV, and it clears the 4.50 V low-line floor that DR-0018 Finding 2
  reported.
- It does **not** settle whether `design/uvlo.sch` should change. That needs a
  mismatch/Monte Carlo result (see Limitations), a real-resistor re-measurement,
  a startup-path signoff plan for the unsafe failure direction above, and a
  layout cost estimate for the PNPs, the MIM cap and the 50 MOhm `Rfb`. None of
  those is in this issue's scope, and `design/`, `spec/`, `layout/` and
  `verification/signoff/` are untouched by this PR.
- T1 item 5 is **not** declared passing by this study. It records what a
  compliant reference would have to be.

## Reproduce

```bash
cd sim/uvlo-reference-study/klt
klt sim --backend batch --hosts 3 --wait-for-capacity 600 \
  --report-out ../envelopes/<date>-<sha>-klt-sim-uvlo-bandgap-ref-trip.json \
  --format json request-bandgap-trip.json
```

The committed envelope was produced with klt `0.9.2.dev1022+g2a9c52b27ce7`
against runner `0.9.0` (`runner_compatibility: match`), ngspice `47`, PDK
`gf180mcuD` / `open_pdks f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`
(`models_lib_sha256 f6f4a96e…`), on three `c7i.4xlarge` spot shards — job ids
`klt-sim-684ba22165fe`, `klt-sim-a2ff758c8e9b`, `klt-sim-7f06c66bda66` under
`environment.remote.fleet`, all `state=done exit_code=0`.

Note that `klt` resolves `gf180mcuD` from `~/.ciel` while `sim/env.sh` /
`sim/run_corners.py` resolve it from `~/.volare` (a different `open_pdks`
build); the envelope records the ambiguity in `provenance.pdk.ambiguous_sources`.
The tt/27 C sizing probes were re-run against both installs and give identical
trips to ten digits, so nothing here depends on which one is read.

---

# Study 3: PDK resistors + local mismatch (issue #555, DR-0024 gates 2 and 1)

Decision record 0024 adopted nothing and named four gates. This study measures
gate 2 (a re-measurement with PDK resistor devices and the `res_*` corner
sections live) and gate 1 (a local-mismatch Monte Carlo campaign, combined with
the corners) on the #457 `Vbe`/`dVbe` candidate. It is evidence only: `design/`,
`layout/`, `verification/signoff/` and `spec/gate-driver.md` are untouched, and
no ratified bound moved — the requests are byte-identical copies of the #457
trip request except the `netlist` key (and, for the campaign, the `monte_carlo`
and control blocks the gate-1 spec requires).

**Result: gate 2 satisfied, gate 1 NOT satisfied.** The PDK-resistor variant
passes **15 of 15** corners with the resistor spread live (falling-trip spread
35 mV; worst-case rising trip 4.138 V clears the 4.50 V low-line floor). But
under per-instance mismatch the trip windows blow out at **every** corner:
per-corner trip sigma is **0.47-0.57 V**, the 3-sigma windows fail all 15
corners on both ratified windows, and the pooled yield against the windows is
**43.1 % (falling) / 45.4 % (rising)**. This is the negative outcome DR-0024
flagged as "the measurement most likely to overturn the result", recorded here
the way 0023 recorded its negative result. The device budget below identifies
the core mirror as the primary source of the spread.

## Study-3 correction (2026-12-22, issue #1263)

Three statements in this study disagree with the evidence they describe. No
verdict moves (gate 2 satisfied, gate 1 not satisfied), no envelope, request
or ratified bound changes, and the tables and bullets below stand as
recorded. Each figure was re-derived from the committed envelopes:

1. **The nominal `ss/-40C` rising trip is 4.137 V, not 4.138 V.** In
   `envelopes/20261120-e1cfcba-klt-sim-uvlo-bandgap-pdk-r-trip.json`,
   `rising_trip_v` at `ss/novdd/-40C` is 4.1374740381 V, the grid's `max` and
   `worst_case`, with margin 0.0625259619 V to the 4.2 V ceiling. At three
   decimals that is **4.137 V**, **0.363 V** under the 4.50 V floor (as
   printed) and **0.063 V** under the 4.2 V ceiling. The Result paragraph
   above, the bold gate-2 table cell, the gate-2 counts and the top of the
   20 us rising range in the #1201 section print 4.138 V or 0.062 V; the
   #1214 budget table, the #1201 placement and margin tables and study 4
   already print 4.137 V and 0.063 V.

2. **The worst rising mean + 3 sigma is 5.879 V at `ss/125C`, not 5.848 V
   at `ss/-40C`.** In
   `envelopes/20261120-e1cfcba-klt-sim-uvlo-bandgap-pdk-r-mc.json`,
   `max_by(.sigma_window.high)` over `rising_trip_v`'s
   `monte_carlo.by_corner` selects `ss/novdd/125C`: mean 4.1677060958176995
   V, sigma 0.5702652020047327 V, high **5.8785017018318975 V**, 5.879 V and
   1.379 V past the 4.50 V floor. The gate-1 bullet below names 5.848 V at
   `ss/-40C` as the worst case. That is the cold corner's own table entry
   (mean 4.245024729218899 V + 3 x 0.5343808211713521 V =
   5.848167192732956 V, 1.35 V past the floor) and it stands as the
   cold-corner observation: `ss/-40C` has the highest mean of the 15
   corners, not the highest upper bound. The mean + 1 sigma inference in
   that bullet (4.779 V) is `ss/-40C`'s alone. Study 4's campaign section
   already reports the 5.879 V baseline.

3. **MOS coverage: the NFET is threshold-only, the PFET is not.** The "What
   the campaign did and did not perturb" paragraph below already says so
   (corrected 2026-12-21, #1214): `nfet_06v0` has `par_k = 0`, `pfet_06v0`
   has `par_k = 0.00517`, so every PMOS instance also varies in `mulu0`.
   Confirmed against the deck the campaign ran,
   `gf180mcuD/libs.tech/ngspice/sm141064.spice` at open_pdks
   `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`, whose SHA-256
   `f6f4a96e18fc5ad11270ad3451aaecc7ac37fc81eb61e15b0d7d94c7bc594a24` is
   the envelopes' `models_lib_sha256`: `.lib fets_mm`, lines 46930-47015,
   which every process section includes. `nfet_06v0` has `par_vth = 0.01155`
   and `par_k = 0.0000`, so its `mulu0 = 1 - mis_k*sw_stat_mismatch` is
   identically 1; `pfet_06v0` has `par_vth = 0.01051` and `par_k =
   0.00517`, so both `delvto` and `mulu0` are drawn. The rest of that
   paragraph is unchanged: `bjt_mc` draws `mis_is`/`mis_bf` per instance
   under `sw_stat_mismatch`, the poly-resistor subcircuits default `mis_r`
   to 0, and `mimcap_statistical` references only `sw_stat_global`. Decision
   record 0025's Decision section repeated the threshold-only statement for
   both flavours and the two figures above; it is corrected in the same
   change.

## Study-3 correction (2026-12-22, issue #1290)

One figure in the gate-1 bullets below disagrees with the envelope it
describes. No verdict moves (gate 2 satisfied, gate 1 not satisfied), no
envelope, request or ratified bound changes, and the bullets stand as
recorded. The count was taken directly from the committed Monte Carlo
envelope `envelopes/20261120-e1cfcba-klt-sim-uvlo-bandgap-pdk-r-mc.json`:

```bash
jq '[.corners[] | select(.process=="ss" and .temperature_c==-40)
     | .measurements[] | select(.name=="rising_trip_v") | .value]
  | {n: length, over: (map(select(.>4.5)) | length)}' \
  envelopes/20261120-e1cfcba-klt-sim-uvlo-bandgap-pdk-r-mc.json
# {"n": 1000, "over": 253}
```

1. **At `ss/-40C`, 253 of 1,000 rising trips fall above the 4.50 V low-line
   floor: 25.3 %, about a quarter, not "roughly a third".** The second
   gate-1 bullet's fraction matches what a normal curve gives for that
   corner — the floor sits 0.48 sigma above its mean (4.245 V, sigma
   0.534 V), which leaves 31.7 % of a normal draw above it — but the draw
   is not normal: its median is 4.126 V, 0.12 V under its mean, consistent
   with the rail-clipped, nonlinear trip-versus-offset characteristic the
   last gate-1 bullet records. The count is the figure to quote, and its
   denominator is the whole draw: that corner's `rising_trip_v`
   `by_corner` entry is `n: 1000, errored: 0, inconclusive: 0`, with no
   null value. Decision record 0025's Decision section repeated "roughly a
   third"; it is corrected in the same change.

## Variant (gate 2 setup)

`uvlo_bandgap_ref_pdk_r.spice`: the #457 netlist with the seven ideal `R`
elements replaced by PDK devices; every MOS/BJT/MIM line and every node is
copied unchanged. Geometry is solved at 27 C / `res_typical` so each realized
nominal equals the ideal-R value (verified against a local `.op` probe to
2e-5 %):

| Element | Value | Device | `r_width` | `r_length` | Why |
|---|---|---|---|---|---|
| `Rsa`, `Rsb` | 275 k | `ppolyf_u` | 1u | 745.433u | the device `layout/gen_gate_driver_core.py` draws (350 ohm/sq typ) |
| `Rp` | 27 k | `ppolyf_u` | 1u | 72.880u | same |
| `R1` | 960 k | `ppolyf_u` | 1u | 2603.091u | same |
| `R2` | 450 k | `ppolyf_u` | 1u | 1220.017u | same |
| `Rdet` | 20 M | `ppolyf_u_2k_6p0` | 1u | 9580.433u | 57k squares in base `ppolyf_u` is impractical; the 2k ohm/sq high-Rs flavor on field oxide is the one qualified for the **6.0 V area**, and `Rdet` sees the full `VDD_DRV` rail |
| `Rfb` | 50 M | `ppolyf_u_2k_6p0` | 1u | 23951.412u | same (143k squares in base `ppolyf_u`) |

No series segmentation (`s=1`), no parallel multiplier (`par=1`); the
third terminal of every resistor is on `GND_DRV`, the same substrate identity
the NMOS bodies use. All five `ppolyf_u` resistors share `r_width=1u`, so each
target ratio (`Rsa`/`Rp` = 10.185 for the PTAT gain, `R1`/`R2` for the divider
gain) is exact and temperature-coefficient-free to first order. The
`ppolyf_u_2k_6p0` corner spread is the same +/-20 % family behavior as base
`ppolyf_u` (2000/1600/2400 ohm/sq at `res_typical`/`res_ff`/`res_ss`). Two
real-device effects the ideal-R candidate did not have are now in the
measurement: the models' own temperature coefficients (the 2k flavor moves
+12 %/-13 % over -40/125 C, so `Rfb`'s hysteresis contribution varies with
temperature), and each device's modelled `fox_sub` parasitic substrate
capacitance (cox 8.85e-5 F/m^2, half at each end — `R1`+`R2` put ~340 fF on
the divider tap, `Rfb`/`Rdet` ~2.1 pF/~850 fF total), which adds a real RC lag
against the 20 us ramp. Layout cost of these geometries (`Rfb` is 24 mm of 1u
poly) is gate 4, issue #556.

## Gate 2 result: PDK resistors, `res_*` sections live (15 corners)

`envelopes/20261120-e1cfcba-klt-sim-uvlo-bandgap-pdk-r-trip.json`, produced on
the batch backend (3 shards, all `done`/`exit 0`). DR-0024's ideal-R table
sits beside it:

| Corner | Falling (V) | Rising (V) | Hysteresis (V) | 0024 ideal-R falling / rising (V) | Status |
|---|---|---|---|---|---|
| `tt/-40C` | 3.487 | 4.006 | 0.519 | 3.590 / 3.897 | pass |
| `tt/27C` | 3.489 | 4.012 | 0.523 | 3.593 / 3.905 | pass |
| `tt/125C` | 3.478 | 4.014 | 0.535 | 3.588 / 3.903 | pass |
| `ff/-40C` | 3.506 | 3.933 | 0.428 | 3.563 / 3.848 | pass |
| `ff/27C` | 3.506 | 3.939 | 0.434 | 3.562 / 3.848 | pass |
| `ff/125C` | 3.495 | 3.937 | 0.442 | 3.550 / 3.834 | pass |
| `ss/-40C` | 3.477 | **4.138** | 0.661 | 3.622 / 3.956 | pass |
| `ss/27C` | 3.484 | 4.111 | 0.627 | 3.634 / 3.975 | pass |
| `ss/125C` | 3.480 | 4.102 | 0.622 | 3.641 / 3.988 | pass |
| `fs/-40C` | 3.481 | 3.988 | 0.507 | 3.584 / 3.882 | pass |
| `fs/27C` | 3.481 | 3.995 | 0.514 | 3.586 / 3.890 | pass |
| `fs/125C` | 3.471 | 3.996 | 0.525 | 3.581 / 3.887 | pass |
| `sf/-40C` | 3.494 | 4.028 | 0.534 | 3.596 / 3.914 | pass |
| `sf/27C` | 3.497 | 4.032 | 0.535 | 3.601 / 3.924 | pass |
| `sf/125C` | 3.488 | 4.035 | 0.547 | 3.597 / 3.923 | pass |

Counts against the ratified windows (unchanged from 0018/0023/0024):

- Falling in 3.3-3.9 V: **15 of 15**; rising in 3.6-4.2 V: **15 of 15**;
  0 fail, **0 error** — the envelope's `errored`/`inconclusive` counts are 0.
- Falling-trip spread **3.471-3.506 V (35 mV)** — tighter than 0024's 91 mV
  (nominal corner), because the ratio-tracking poly dividers now hold.
- Worst-case rising trip **4.138 V (`ss/-40C`)** vs the 4.50 V floor:
  **clears it** by 0.363 V (0024: 0.512 V). Margin to the ratified 4.2 V
  ceiling narrows to 0.062 V at that corner — the resistor spread and the
  2k-flavour `Rfb` tempco push `ss` hysteresis to 0.62-0.66 V.
- Hysteresis 0.428-0.661 V across corners (0024: 0.284-0.348 V): the
  real-resistor RC lag against the 20 us ramp plus `Rfb`'s device tempco.
  The 0024 caveat that this harness's hysteresis is not a static property
  applies a fortiori here.

Reading: the reference mechanism survives real poly resistors. The absolute
resistor value shifts `Vbe` only logarithmically, the load-bearing ratios
track in one device flavor, and the trip windows keep 15/15 with the `res_*`
spread live. Gate 2 is satisfied.

**Flavour caveat (2026-12-22, issue #1234).** This table's `Rdet` and `Rfb`
are `ppolyf_u_2k_6p0`, a model the installed gf180mcuD build cannot make.
Drawn in the build's 1 kOhm/sq flavour at the same ohms, the same candidate
passes **9 of 15** on this 20 us ramp and 15 of 15 at 200 us; see [The
buildable 1k high-sheet flavour](#the-buildable-1k-high-sheet-flavour-issue-1234)
below. The rows above stand as recorded.

**Rounding correction (2026-12-22, issue #1263).** The `ss/-40C` rising
trip is 4.1374740381 V in the envelope, 4.137 V at three decimals and
0.063 V under the 4.2 V ceiling; the bold cell and the 4.138 V / 0.062 V in
the counts are rounding slips. See [Study-3
correction](#study-3-correction-2026-12-22-issue-1263). The rows stand as
recorded.

## Gate 1: local-mismatch Monte Carlo (`klt yield-campaign`, batch backend)

Campaign spec `klt/campaign-bandgap-pdk-r.json`: a `klt sim` request over the
same 15 corners with `monte_carlo: {n: 1000, seed: 20261120, vary: "mismatch",
seed_scope: "point", mismatch_scale: 1, k_sigma: 3, window_scope:
"per_corner"}` and a `negative_control: {monte_carlo: {mismatch_scale: 2.5,
seed: 20261121}}`. `sw_stat_global` stays 0 (the `.lib` corner is the
global-skew axis, per `sim/README.md`); `mismatch_scale: 1` makes `klt` write
the gf180mcu override `.param sw_stat_mismatch=1` after the includes, so the
shared `klt/design.ngspice` default of 0 is superseded. 15,000 samples per
campaign (nominal + control), dispatched through `klt yield-campaign
--backend batch --hosts 4`; the yield report's `campaign` block records seeds,
backend, paths and both sim statuses.

**Result: gate 1 is NOT satisfied.** Per-corner statistics from
`measurements[].monte_carlo.by_corner[]` (falling / rising):

| Corner | falling mean ± sigma (V) | falling 3-sigma window | rising mean ± sigma (V) | rising 3-sigma window |
|---|---|---|---|---|
| `tt/-40C` | 3.571 ± 0.513 | [2.033, 5.109] fail | 4.107 ± 0.542 | [2.481, 5.732] fail |
| `tt/27C` | 3.533 ± 0.505 | [2.019, 5.047] fail | 4.060 ± 0.540 | [2.440, 5.680] fail |
| `tt/125C` | 3.538 ± 0.512 | [2.004, 5.073] fail | 4.071 ± 0.547 | [2.429, 5.712] fail |
| `ff/-40C` | 3.562 ± 0.503 | [2.054, 5.070] fail | 3.989 ± 0.537 | [2.378, 5.600] fail |
| `ff/27C` | 3.545 ± 0.471 | [2.133, 4.957] fail | 3.977 ± 0.501 | [2.475, 5.479] fail |
| `ff/125C` | 3.547 ± 0.489 | [2.080, 5.015] fail | 3.988 ± 0.518 | [2.434, 5.541] fail |
| `ss/-40C` | 3.554 ± 0.515 | [2.010, 5.098] fail | 4.245 ± 0.534 | [2.642, 5.848] fail |
| `ss/27C` | 3.540 ± 0.512 | [2.005, 5.074] fail | 4.199 ± 0.521 | [2.636, 5.761] fail |
| `ss/125C` | 3.545 ± 0.524 | [1.974, 5.116] fail | 4.168 ± 0.570 | [2.457, 5.879] fail |
| `fs/-40C` | 3.551 ± 0.501 | [2.049, 5.053] fail | 4.060 ± 0.552 | [2.403, 5.717] fail |
| `fs/27C` | 3.553 ± 0.510 | [2.024, 5.082] fail | 4.071 ± 0.543 | [2.442, 5.700] fail |
| `fs/125C` | 3.497 ± 0.476 | [2.069, 4.925] fail | 4.018 ± 0.507 | [2.496, 5.540] fail |
| `sf/-40C` | 3.570 ± 0.520 | [2.011, 5.128] fail | 4.125 ± 0.547 | [2.485, 5.765] fail |
| `sf/27C` | 3.550 ± 0.531 | [1.958, 5.143] fail | 4.099 ± 0.553 | [2.439, 5.759] fail |
| `sf/125C` | 3.508 ± 0.509 | [1.982, 5.035] fail | 4.044 ± 0.557 | [2.374, 5.715] fail |

- **All 15 corners fail both 3-sigma windows** (`failing_corners` lists all 15
  for both trip measurements). Pooled yield against the ratified windows:
  **falling 43.1 %** (Clopper-Pearson 95 % CI 42.3-43.9 %), **rising 45.4 %**
  (CI 44.6-46.2 %). `sigma_to_spec` is 0.48 (falling) / 0.22 (rising) —
  roughly a 0.25-sigma design against its own spec. These empirical yields
  are **conditional on the draws that produced a value, not over the whole
  draw** — the yield report's own warning: `klt yield` excludes errored
  samples from the denominator. Falling is 6,455/14,970 nominal — not of the
  15,000 drawn — and 2,735/12,981 control; rising errored no nominal draws,
  so 45.4 % is already over all 15,000. Unconditional over the whole draw,
  the falling yields would be 43.0 % nominal / 18.2 % control; the control
  is detected under either convention, and the unconditional figures are the
  more separated, not the less.
- **Worst-case rising trip including mismatch at 3 sigma: 5.848 V
  (`ss/-40C`, mean 4.245 + 3 x 0.534) — 1.35 V past the 4.50 V low-line
  floor.** Even at mean + 1 sigma (4.779 V) that corner exceeds the floor;
  i.e. roughly a third of units at `ss/-40C` would stay locked out at the
  legitimate low-line rail — 0018 Finding 2's failure mode, resurrected by
  mismatch. The observed sample extremes are 2.221-5.622 V (falling) and
  1.477-5.999 V (rising); the 5.999 V draws are clipped by the 6 V ramp
  ceiling (the release never happens inside the window).
- Sample counts: 15,000 per campaign; `sample_size.verdict: sufficient` on
  both windows (falling n=14,970, required >= 9,422; rising n=15,000,
  required >= 9,521; method normal-approximation at target_ci_halfwidth 0.01).
  30 nominal-campaign samples (0.2 %) errored (`ngspice_fatal` then
  measurement-out-of-interval) and are counted as errored, not dropped; the
  control's 2,019 errored falling draws (13.5 %, the defect driving draws out
  of the measurable regime) are likewise disclosed in the derivation echo.
- `hysteresis_v` is measured by the campaign but deliberately skipped by
  `klt yield`: the campaign spec declares no limits for it (there is no
  ratified hysteresis window to test — DR-0024's "not a static property"
  caveat applies), so the yield figures above cover the two trip
  measurements only; the skip is the yield report's first warning, not an
  oversight.
- The mismatch distribution is **not centred on the gate-2 nominal**: pooled
  means sit +57 mV (falling) / +64 mV (rising) above the mismatch-off values,
  consistent with the rail-clipped, nonlinear trip-versus-offset
  characteristic. The per-corner means above are the measured ones.

**Worst-corner correction (2026-12-22, issue #1263).** The largest rising
mean + 3 sigma is 5.879 V at `ss/125C`; the 5.848 V at `ss/-40C` the second
bullet quotes is the cold corner's own entry. See [Study-3
correction](#study-3-correction-2026-12-22-issue-1263). The table and
bullets stand as recorded.

**Lockout-fraction correction (2026-12-22, issue #1290).** The "roughly a
third" in the second bullet matches a normal-curve reading, not the count;
the envelope holds 253 of 1,000 rising trips above 4.50 V at `ss/-40C`
(25.3 %), about a quarter. See [Study-3
correction](#study-3-correction-2026-12-22-issue-1290). The bullets stand
as recorded.

### Controls (both recorded)

- **Determinism control** (`mismatch_scale: 0`, n=4/corner, seed 20261122,
  batch backend — `envelopes/20261120-e1cfcba-klt-sim-uvlo-bandgap-pdk-r-trip-mc0.json`):
  per-corner sigma is **exactly 0.0** on every measurement at all 15 corners,
  and each per-corner mean reproduces the gate-2 nominal trip **to all ten
  printed digits** (e.g. `tt/27C` falling 3.4886411725 in both envelopes;
  `ss/-40C` rising 4.1374740381). Between-corner spread persists with mismatch
  disabled (pooled falling sigma 0.010 V — the corner grid, not mismatch).
  `environment.monte_carlo.mismatch_scale` echoes `0.0` with
  `mismatch_param: sw_stat_mismatch`.
- **Known-bad negative control** (`mismatch_scale: 2.5`, independently seeded
  20261121): **detected** on both windows. Control yield 21.1 % (CI 20.4-21.8)
  falling / 21.1 % (CI 20.5-21.8) rising against the nominal's 43.1/45.4 % —
  the Clopper-Pearson intervals do not overlap. (Its falling yield is over
  the 12,981 control draws that produced a value — 18.2 % unconditional, per
  the conditional-yield note above.) Its sigma scales up
  (falling 0.506 -> 0.881, rising 0.543 -> 1.181; sub-2.5 because the extreme
  draws clip against the ramp ends and error out instead of producing
  values), confirming the measured spread is mismatch, not deck or solver
  noise.

### What the campaign did and did not perturb

Quoting the nominal envelope's `environment.monte_carlo.family_mismatch`
(family list built from the netlist's whole include closure):

- `mosfet` — `active: true` (the `fets_mm` include; per-device `delvto`/
  `mulu0` under `sw_stat_mismatch`). Every `*_06v0` MOS in the candidate is
  perturbed. Per DR-0017, both 6 V flavours carry threshold
  mismatch. The NFET has `par_k = 0` and the PFET has `par_k = 0.00517`,
  which also varies `mulu0` on each PMOS instance.
- `bipolar` — `active: true` (the `bjt_mc` include; the same switch). The
  `pnp_05p00x05p00` reference pair is perturbed per instance.
- `resistor` — **`active: false`**: the poly-resistor subcircuits' mismatch
  hook (`mis_r`) defaults to a hardcoded 0 and the Pelgrom sigma ships
  commented out in the vendored deck (klayout-tools #355), regardless of
  `sw_stat_mismatch`. `ppolyf_u`'s `(1 + mis_r*sw_stat_mismatch)` body term is
  therefore always 1.
- `capacitor` — `active: false` (MIM caps reference only global terms;
  klayout-tools #2898). The 3.2 pF compensation cap `XCC` sees only the
  `mimcap_*` corner spread.

**Unmeasured residual of gate 1:** because resistors have no local-mismatch
model, this campaign **cannot exercise `Rsa`/`Rp` or `R1`/`R2` ratio
matching** — the PTAT gain and the divider gain directly. Gate 1 is NOT
satisfied on the strength of this run, and the run that failed it did not
even include those terms; adding them can only widen the spread. `fs`/`sf`
also still select `bjt_typical`, so BJT process spread is exercised at 9 of
the 15 points (study-2 Limitations, unchanged).

## Reading

**The reference-core PMOS mirror, `MP1`/`MP2`, dominates at every corner.**
It accounts for 94.8–96.2% of the first-order MOS trip variance. At tt/27 °C
its falling/rising contributions are 0.488/0.524 V. The loop-amplifier
input pair contributes 0.090/0.095 V. Removing its mismatch entirely would
reduce total sigma there by only 1.6% on each trip. That is smaller than the
roughly 2.2% relative sampling error of a standard deviation from 1,000
independent normal draws. Read the larger-input-pair experiment (#1183)
against this prediction.

The ~15 mV in proposed DR-0025 is an *equivalent* offset obtained by dividing
the measured spread by the amplifier-to-trip gain. The model gives the input
pair 2.82 mV differential threshold sigma and the core mirror 3.47 mV.
Mirror imbalance changes the two reference branch currents and their resistor
drops even with a perfectly balanced amplifier. **DR-0025's attribution to the
loop amplifier and its resulting sizing recommendation need correcting before
ratification.** Gate 1 still fails both windows at every corner.

### Per-device trip mismatch budget (#1214)

Each point uses the gate-2 20 µs-per-edge triangle, 10 ns transient step,
and the same 1.5 V lockout crossings. Both statistical switches are zero.
The generator instruments a copy of the candidate with the MOS primitive
cards from `fets_mm` and changes one instance parameter at a time. The
signed steps are ±1 mV in `delvto` on all 21 MOS instances and ±0.001 in
the mobility multiplier `mulu0` on all nine PMOS instances. A signed step
in the latter is a fraction of unity. The remaining three probes vary
resistor ratios. All 15 zero cases match both gate-2 trips to the ten
printed decimals. All 1,005 cases produced both trips. Twenty perturbed
cases crossed a ratified limit and retain their failing grades in the
[probe envelope](envelopes/20261221-2048ac5-klt-sim-uvlo-bandgap-pdk-r-budget.json).

The [device budget](envelopes/20261221-2048ac5-uvlo-trip-device-budget.csv)
contains every corner, instance and mechanism, the actual shift for the positive
step, the signed central slope `(T+ − T−)/(2 step)`, and the absolute trip
sigma `|slope| × model_sigma`. For the two MOS families the per-instance sigma
is `0.7071 × coefficient / sqrt((L − dl)(W − dw))` with lengths in µm.
The `(par_vth, par_k, dl, dw)` tuples are (0.01155, 0, 0.4, −0.5) for NFET
and (0.01051, 0.00517, 0.3, −0.4) for PFET. The deck uses `par=1` here,
including the single `MPD` instance with electrical multiplier `m=800`.
The library digest matches the campaign. Each independent term enters the
variance sum once. At tt/27 °C PMOS mobility contributes 0.44% of falling
and 0.46% of rising variance. The PNP pair's saturation-current and
forward-beta draws occur in the campaign and are outside this MOS sum.

F/R means falling/rising. Allowances use the nearer ratified edge on each
side of the mismatch-off trip divided by three, the 20 µs placement basis
of #1201. They are local sizing budgets around the nominal trip. The campaign
grades around the measured sample mean. Its conditional tails, mean shifts
and the 6 V ramp ceiling matter when extrapolating a local slope.

| Process / °C | Zero trips F/R (V) | Allowance F/R (mV) | MOS budget F/R (V) | Campaign F/R (V) | Relative error F/R (%) |
|---|---:|---:|---:|---:|---:|
| tt / -40 | 3.487 / 4.006 | 62.5 / 64.7 | 0.505 / 0.536 | 0.513 / 0.542 | -1.5 / -1.1 |
| tt / 27 | 3.489 / 4.012 | 62.9 / 62.6 | 0.500 / 0.536 | 0.505 / 0.540 | -0.9 / -0.8 |
| tt / 125 | 3.478 / 4.014 | 59.5 / 62.2 | 0.500 / 0.532 | 0.512 / 0.547 | -2.2 / -2.7 |
| ff / -40 | 3.506 / 3.933 | 68.6 / 88.9 | 0.484 / 0.518 | 0.503 / 0.537 | -3.7 / -3.5 |
| ff / 27 | 3.506 / 3.939 | 68.5 / 86.9 | 0.478 / 0.505 | 0.471 / 0.501 | +1.6 / +0.8 |
| ff / 125 | 3.495 / 3.936 | 64.9 / 87.8 | 0.475 / 0.496 | 0.489 / 0.518 | -2.9 / -4.1 |
| ss / -40 | 3.477 / 4.137 | 59.0 / 20.8 | 0.518 / 0.455 | 0.515 / 0.534 | +0.6 / -14.8 |
| ss / 27 | 3.484 / 4.111 | 61.2 / 29.8 | 0.515 / 0.525 | 0.511 / 0.521 | +0.6 / +0.8 |
| ss / 125 | 3.480 / 4.102 | 60.0 / 32.6 | 0.515 / 0.576 | 0.524 / 0.570 | -1.7 / +1.0 |
| fs / -40 | 3.481 / 3.988 | 60.4 / 70.6 | 0.486 / 0.521 | 0.501 / 0.552 | -2.8 / -5.6 |
| fs / 27 | 3.481 / 3.995 | 60.5 / 68.2 | 0.482 / 0.515 | 0.510 / 0.543 | -5.5 / -5.2 |
| fs / 125 | 3.471 / 3.996 | 57.0 / 68.0 | 0.481 / 0.509 | 0.476 / 0.507 | +1.1 / +0.3 |
| sf / -40 | 3.494 / 4.028 | 64.7 / 57.5 | 0.524 / 0.547 | 0.520 / 0.547 | +0.9 / +0.1 |
| sf / 27 | 3.497 / 4.032 | 65.6 / 56.1 | 0.520 / 0.557 | 0.531 / 0.553 | -2.1 / +0.8 |
| sf / 125 | 3.488 / 4.035 | 62.6 / 55.2 | 0.521 / 0.557 | 0.509 / 0.557 | +2.3 / +0.1 |

With a ±10% relative closure tolerance, all falling and 14 of 15 rising
comparisons close. The largest absolute error among those 29 is 5.64%.
At ss/−40 °C the rising budget is 14.8% low. Its missing term is the
**nonlinear response to differential mirror threshold error**. A separate
[seven-point deterministic sweep](envelopes/20261221-2048ac5-klt-sim-uvlo-bandgap-pdk-r-mirror.json)
moves the two mirror thresholds by +d/2 and −d/2 while holding every other
offset at zero. At d = −6.008, 0 and +6.008 mV it measures 3.727, 4.137
and 5.406 V rising. These are the three-point normal quadrature nodes
(±√3 differential sigmas and zero). Weights 1/6, 2/3, 1/6 give **0.525 V**
for the standard deviation of that transfer. Replacing its linear differential
term (0.446 V) while retaining the 0.092 V RSS of common-mode and other terms
gives **0.533 V**, versus the campaign's **0.534 V**. This diagnoses the
first-order discrepancy. It does not establish a tail yield. At the outer
+9.910 mV probe the harness reports an early 1.483 V crossing and the
falling crossing is out of interval. The envelope retains this error, and
the three-point estimate uses only the complete readings at d = 0 and ±6.008 mV.

### Pair sizing and resistor sensitivity

The [pair budget](envelopes/20261221-2048ac5-uvlo-trip-pair-budget.csv)
gives the result at each corner. The factors below divide both members'
model sigmas and fit both trips. The pair-alone factors give that pair the
entire allowance. With other devices held at today's mismatch, the residual
variance remains even for a perfect pair. If its sigma is below the allowance
`A`, the required division is `max(1, pair_sigma / sqrt(A² − residual_sigma²))`,
taking the larger factor across the two trips.

| Matched pair | Share of MOS variance (%) | Pair alone, centred 98 mV | Pair alone, measured placement | Other devices at today's mismatch |
|---|---:|---:|---:|---|
| Core mirror MP1/MP2 | 94.84–96.20 | 4.94–5.74× | 6.79–21.43× | No single-pair solution at any corner |
| Amplifier input MAMP1/MAMP2 | 2.52–3.68 | 1.00–1.04× | 1.31–3.47× | Same |
| Amplifier load MALP1/MALP2 | 1.12–1.46 | 1.00× | 1.00–2.32× | Same |
| Comparator input MINP/MINN | 0.087–0.117 | 1.00× | 1.00× | Same |
| Comparator load MLOADP/MLOADN | 0.045–0.071 | 1.00× | 1.00× | Same |

For example, removing the core mirror's mismatch at tt/27 °C leaves
0.109/0.114 V F/R, already above even the centred 0.098 V allowance.
The most restrictive measured placement is 20.84 mV rising at ss/−40 °C.
The factors use local slopes near zero error, which is the regime a design
with reduced mismatch would approach.

The following are actual trip shifts for a **+1% ratio change**. Each probe
divides just the denominator resistance by 1.01, including both poly end
resistances, preserving substrate capacitance, temperature dependence and
the other two ratios. For `ppolyf_u`, scaling `s` scales the ends, keeping
`r_l` fixed preserves the capacitances, and scaling `r_n` applies the same
factor to the body. The device CSV also gives the central slope around zero
for each point. These rows have blank model sigmas because the PDK supplies
no distribution to propagate.

| Ratio | tt/27 °C shift F/R (mV) | Falling shift, all corners (mV) | Rising shift, all corners (mV) |
|---|---:|---:|---:|
| Rsa/Rsb | +185.4 / +203.9 | +142.3 to +249.1 | +141.2 to +278.6 |
| Rsa/Rp | +16.6 / +18.2 | +12.7 to +22.2 | +12.2 to +25.0 |
| R1/R2 | +24.7 / +24.8 | +24.5 to +25.2 | +21.5 to +26.4 |

### Reproduce the device budget

From `sim/uvlo-reference-study/klt` with ngspice 47 and `gf180mcuD`
at open_pdks `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`. The envelopes
record klt `0.9.2.dev111+g978f7464fae1`. The first command regenerates the
two requests and shared body that the request self-test pins. The expected
klt exits are 3 for the grid's limit violations and 4 for the diagnostic's
unmeasurable tail. Keep both reports.

```bash
python3 gen_startup_requests.py
klt sim --backend local-parallel --max-workers 3 --pdk-root ~/.ciel \
  --report-out /tmp/uvlo-budget.json request-bandgap-pdk-r-budget.json
klt sim --backend local --pdk-root ~/.ciel \
  --report-out /tmp/uvlo-mirror.json request-bandgap-pdk-r-mirror.json
python3 trip_budget.py /tmp/uvlo-budget.json
python3 trip_budget.py /tmp/uvlo-budget.json --table devices
python3 trip_budget.py /tmp/uvlo-budget.json --table pairs
```

The signed parameter axis requires an instrumented circuit, and
`yield-sensitivity` requires individual parameter draws absent from the
campaign envelope. The deterministic contribution request is tracked in
[klayout-tools #10179](https://github.com/2AMLogic/klayout-tools/issues/10179).
The related [#10175](https://github.com/2AMLogic/klayout-tools/issues/10175)
covers Monte Carlo selection on included devices.

## Reproduce

```bash
cd sim/uvlo-reference-study/klt
# gate 2: 15-corner PDK-resistor trip grid
klt sim --backend batch --hosts 3 --wait-for-capacity 600 \
  --report-out ../envelopes/<date>-<sha>-klt-sim-uvlo-bandgap-pdk-r-trip.json \
  --format json request-bandgap-pdk-r-trip.json
# determinism control (mismatch_scale 0)
klt sim --backend batch --hosts 1 --wait-for-capacity 600 \
  --report-out ../envelopes/<date>-<sha>-klt-sim-uvlo-bandgap-pdk-r-trip-mc0.json \
  --format json request-bandgap-pdk-r-trip-mc0.json
# gate 1: seeded mismatch campaign + known-bad control + yield analysis.
# klt yield-campaign needs the klt_yield_native extension (pip install
# 'klayout-tools[yield]'); a throwaway `uvx --from "klayout-tools[yield]"`
# env runs it without touching the host install.
uvx --from "klayout-tools[yield]" klt yield-campaign -o .klt/yield-campaign \
  --backend batch --hosts 4 --format json campaign-bandgap-pdk-r.json
```

Gate 2 was produced with klt `0.9.3.dev2572+g75c6350d487d` against runner
`0.9.0`, ngspice `47`, on three `m7i.4xlarge` spot shards (all
`state=done exit_code=0`). The gate-1 campaign and its control were dispatched
by `klt yield-campaign` from released klt `0.9.2` (the yield-native
extension's supported route) on four `c7i.8xlarge` spot shards each; the
shards' job-level `failed`/`exit 4` status is the units-failed exit code of a
campaign whose windows fail, not an infrastructure error — every unit is
accounted for in the committed sample sets (15,000 per campaign, 30 / 2,019
errored as stated above). `seed_scope: "point"` makes the draws split-stable,
so re-running the committed spec reproduces the same sample set under klt's
SHA-256 seed contract.

---

# Gate 3: startup path (issue #556)

Decision record 0024 gates adoption of the `Vbe`/`dVbe` candidate on, among
other things, "a signoff plan for the startup path", because the core has a
degenerate zero-current operating point whose failure direction is the unsafe
one: measured at 27 C with the kicker deleted and the core initialised dead,
`lockout` stays **low** — the UVLO releases `OUT` at 2 V and 3 V (the table in
"Startup and the zero-current state" above). That measurement was six local
ngspice rows at 27 C. This section is the committed plan and the committed
fleet evidence for it; the result is recorded in decision record
`spec/decision-records/0026-uvlo-vbe-reference-startup-and-layout-cost.md`.

## The plan

**Pass criterion, tied to the ratified windows of decision record 0001
Decision 4** (falling trip 3.3-3.9 V, rising trip 3.6-4.2 V; neither window is
moved): `lockout` must be asserted, and `OUT` unreleased, whenever `VDD_DRV`
is below the falling-trip window's **3.3 V floor**, on every stimulus and at
every one of the 15 process x temperature points. Operationally, graded by
`klt sim` limits on three quantities:

1. **Release level** — on every power-on ramp and re-ramp, the release
   decision (the `lockout` node falling through the harness's fixed 1.5 V
   absolute level, the same literal the trip requests use) must occur at
   `VDD_DRV` >= 3.3 V. A UVLO that never asserts during a ramp releases only
   at the rail the ramp parks at, so on the fast ramps (below) the same
   safety property is graded on the settled end state instead.
2. **Settled output state below the window** — on every stimulus that parks
   below 3.3 V, settled `lockout` >= 1.5 V and `OUT` <= 0.5 V (the response
   row's own low proxy, `OUT_LOW_V` in `sim/harness/uvlo_levels.py`).
3. **Core alive** — settled `V(nvref)` >= 1.1 V against the measured 15-corner
   settled range 1.216-1.241 V (> 100 mV margin); the dead core reads
   0.117-0.373 V (record 0024), so the floor separates the two states by more
   than a factor of three.

**Stated, not graded:** the pre-assert power-up interval. From cold, `lockout`
is a digital-chain output that cannot be driven high before the chain has
supply; every UVLO has an interval at rail startup where `lockout` reads low
trivially (the DR-0018 baseline included — its reference node also starts at
0 V with its tail off). The plan bounds it per corner by reporting `assert_v`
(the rail level at which `lockout` first rises through 1.5 V on the slow
ramps) instead of grading it: measured 1.501-1.613 V, far below the 3.3 V
floor, so the comparator decides "locked out" while the rail is still below
the window on every corner. The hazard the criterion targets is a *persisting*
wrongful release — the 0024 failure — and that is what items 1-3 grade.

**Conditions that must be shown to start** (each a request/body pair under
`klt/`, all 15 corners unless stated, `MKICK` present unless stated):

| Stimulus | Body/request | What it shows |
|---|---|---|
| 0 -> 6 V ramp, 200 us per edge | `ramp-slow` | quasi-static startup; graded on release + assert crossings |
| 0 -> 6 V ramp, 20 us per edge | `ramp-harness` | the trip envelopes' own ramp rate; same grades |
| 0 -> 6 V ramp, 2 us per edge | `ramp-fast` | core settles while the rail crosses the window |
| 0 -> 6 V ramp, 200 ns per edge | `ramp-vfast` | comparator cannot assert inside the ramp; settled grades |
| 0 -> 6 V step, 1 ns edge | `ramp-1ns` | `body-response.spice`'s own edge rate from cold; settled grades + reported `t_alive` |
| 0 -> 2.0 V ramp, hold | `hold-2v0` | stuck below the window at 0024's failure level |
| 0 -> 3.0 V ramp, hold | `hold-3v0` | 0024's middle row |
| 0 -> 5.0 V ramp, hold | `hold-5v0` | normal rail: released with core alive |
| 6 V -> 1.5 V in 1 ns, hold, re-ramp | `brownout` | partial discharge below the core's regulation headroom, then recovery |
| fixed 2.0 V, dead-init (`.ic nfb=2.0` + `uic`) | `deadinit-2v0` | 0024's adverse initial condition; restart + output grades |
| fixed 5.0 V, dead-init (`.ic nfb=5.0` + `uic`) | `deadinit-5v0` | 0024's 5 V probe; restart grade |
| same as `deadinit-2v0`, `XMKICK` deleted | `deadinit-2v0-nokick` | **negative control**, tt/27 C only: must FAIL the same checks |

The dead-initialised runs are expressed natively through
`options.initial_conditions` (`{match: {}, values: {nfb: <rail>}}`, rendered
by `klt` as a file-scope `.ic` card plus `uic`, klayout-tools #3881) — the
DUT netlists are not edited to force a start state. The `MKICK`-deleted
control uses a separate DUT copy, `uvlo_bandgap_ref_nokick.spice`, whose only
delta from the candidate is the deleted `XMKICK` instance; it carries the
same measurements and limits as `deadinit-2v0`.

**BJT-corner coverage, stated limit (inherited, not closed here):** the
requests inherit the #412 corners block (AC2 of study 2), so `fs` and `sf`
select `bjt_typical` — BJT process spread is exercised at 9 of the 15 points,
MOS spread at all 15. For gate 3 this limits the `assert_v`/`t_alive`
 absolutes (a spread BJT moves `Vbe`, hence the start level and time); it
does not affect the direction of any graded check, all of which are bounded
by margins (>= 0.44 V on the release level, >= 0.5 V on the settled states)
far larger than the +11/-8 mV of `Vbe` the `bjt_ff`/`bjt_ss` sections carry.
Carried as a limit of this gate's result rather than re-cornered.

## Result

All 165 units of the eleven `MKICK`-present members **pass** at every corner;
the negative control **fails** its three graded checks. Committed evidence:
`envelopes/20261121-0160c0d-klt-sim-uvlo-bandgap-startup.json` over the twelve
member reports in `envelopes/20261121-0160c0d-uvlo-bandgap-startup/` (batch
backend, 12 jobs, all `done`/exit 0 except the control member, whose exit 3
*is* its graded FAIL).

Release and assert levels on the slow ramps (release graded >= 3.3 V;
`assert_v` reported), and the cold-start time constant from the 1 ns step:

| Corner | 200 us: release | 200 us: assert | 20 us: release | 20 us: assert | 1 ns: `t_alive` |
|---|---|---|---|---|---|
| `tt/-40C` | 3.799 | 1.501 | 3.897 | 1.511 | 0.62 us |
| `tt/27C` | 3.805 | 1.501 | 3.905 | 1.513 | 0.68 us |
| `tt/125C` | 3.801 | 1.502 | 3.903 | 1.516 | 0.71 us |
| `ff/-40C` | 3.758 | 1.501 | 3.848 | 1.507 | **13.34 us** |
| `ff/27C` | 3.756 | 1.501 | 3.848 | 1.509 | 2.24 us |
| `ff/125C` | 3.741 | 1.501 | 3.834 | 1.511 | 1.23 us |
| `ss/-40C` | 3.849 | 1.502 | 3.956 | 1.548 | 0.64 us |
| `ss/27C` | 3.866 | 1.502 | 3.975 | 1.534 | 0.65 us |
| `ss/125C` | 3.877 | 1.502 | 3.988 | 1.526 | 0.70 us |
| `fs/-40C` | 3.793 | 1.501 | 3.882 | 1.514 | 0.66 us |
| `fs/27C` | 3.799 | 1.502 | 3.890 | 1.517 | 1.16 us |
| `fs/125C` | 3.794 | 1.613 | 3.887 | 1.520 | 0.81 us |
| `sf/-40C` | 3.806 | 1.501 | 3.914 | 1.509 | 0.62 us |
| `sf/27C` | 3.814 | 1.501 | 3.924 | 1.511 | 0.64 us |
| `sf/125C` | 3.811 | 1.501 | 3.923 | 1.513 | 0.69 us |

- Release level (graded): 3.741-3.988 V — every corner >= 3.3 V with >=
  0.44 V of margin. The 20 us values reproduce study 2's committed rising
  trips exactly (e.g. `ff/-40C` 3.848 vs 3.848, `ss/125C` 3.988 vs 3.988) —
  the release-on-startup *is* the rising trip, cross-validated.
- Assert level (reported): 1.501-1.613 V — the UVLO asserts while the rail is
  still below 1.7 V at every corner, bounding the pre-assert interval.
- Fast ramps (2 us, 200 ns, 1 ns): settled `V(nvref)` 1.2156-1.2392 V and
  settled `lockout` low (released — correct at the 6 V park) at all 45 units.
  Cold-start time from the 1 ns step: 0.62-13.34 us, slowest at `ff/-40C`.
- Stuck rails, below the window (2.0 V and 3.0 V): settled `lockout` holds
  the rail exactly (min 2.000 V / 2.9996 V over the settled window; graded
  >= 1.5 V), `OUT` <= 20.7 uV (graded <= 0.5 V), core alive 1.216-1.241 V —
  the dynamic, 15-corner form of 0024's 2 V and 3 V rows.
- Stuck 5.0 V rail: `lockout` never leaves low (max 3.1e-8 V) with the core
  alive — released, which is correct above every corner's rising trip.
- Brown-out (6 -> 1.5 V in 1 ns, hold 50 us, re-ramp): `OUT` <= 24.2 uV
  through the hold (graded <= 0.5 V), re-ramp release 3.815-3.967 V (graded
  >= 3.3 V), core alive again after the re-ramp. At the 1.5 V park
  `lockout` sits at the rail (reported `hold_lockout_min` 1.4999...-1.5 V)
  — exactly why the graded discriminator there is `OUT`, not `lockout`: at a
  1.5 V rail the inverters' own high level leaves no margin over the 1.5 V
  measurement level, while a wrongful release pulls `OUT` to the rail
  (the control shows 2.0 V) and cannot miss the 0.5 V bound.
- Dead-initialised core (`.ic nfb` = rail + `uic`): restarts in 0.35-1.01 us
  at 2.0 V and 0.14-0.55 us at 5.0 V, then satisfies the same settled grades
  as the power-on cases at all 15 corners — 0024's adverse initial condition
  is cleared by `MKICK` everywhere, not just at 27 C.

**Negative control (deterministic, from 0024):** the `MKICK`-deleted,
dead-initialised 2.0 V case at tt/27 C — the exact condition 0024 measured by
hand — run through the *same* measurements and limits as the passing
`deadinit-2v0` member. It **fails all three graded checks**:
`nvref_settled` = 0.198 V (< 1.1), `lockout_min` = 2.7e-6 V (< 1.5),
`out_max` = 1.99983 V (> 0.5 — `OUT` pulled to the rail), with `t_alive`
reported `not_reached`. The committed checks detect the known-bad circuit.

**One disclosed re-run:** the 1 ns member was first submitted with a 10 us
settle window and graded `ff/-40C` at `nvref` = 0.62 V — mid-startup, not a
start failure (the 200 ns member shows the same corner settled at 1.216 V by
18-20 us). The window was widened to 40 us and the whole twelve-member grid
re-run; the committed envelope is the re-run, and the first run's envelope
was discarded uncommitted. The widen is recorded in the body's own header.

**No `klt` capability gap was hit.** The plan needed exactly the three things
the issue anticipated might be missing, and all are native: dead-initialised
`.ic`/`uic` (`options.initial_conditions`, klayout-tools #3881), an
expected-fail negative control (ordinary limits on a known-bad DUT copy), and
a ramp-rate sweep (one request per rate, fanned out with `--batch-set`). No
local ngspice grid was run for the committed evidence, and no request JSON
was hand-copied — all twelve are generator output pinned byte-for-byte by
`sim/test_gen_requests.py`.

## Reading

With `MKICK` present, the core starts under every adverse condition the plan
covers: all 15 corners, ramp rates from quasi-static to a 1 ns cold step, a
1 ns deep brown-out to below the core's regulation headroom, and 0024's
dead initial condition. The unsafe direction 0024 measured is real but
entirely carried by `MKICK`: delete it and the same checks fail loudly on a
dead core that releases `OUT` at 2 V. So gate 3's answer is: **the startup
path is signable, on the condition that `MKICK` (a single minimum-size
nfet, `W=2u L=2u`) is treated as a safety element** — a single open in its
path silently disables the UVLO. A design change that adopts this reference
should carry this grid (and the control) as a regression and should consider
the fail-safe default 0024 suggests (hold `lockout` high until the core is
confirmed alive) if `MKICK` reliability cannot be argued at layout time;
that hardening is not required by the measured grid and is not proposed here.

**DUT caveat (2026-12-22, issue #1234).** Every member of this grid includes
the ideal-resistor candidate `uvlo_bandgap_ref.spice`; no PDK-resistor
flavour is in it. Run on the PDK-resistor candidate drawn in the high-sheet
flavour gf180mcuD builds, the same twelve requests give 161 pass, 0 fail and
**4 error** of 165 — the 20 us ramp member, where `lockout` never asserts —
with the control still failing; see [The buildable 1k high-sheet
flavour](#the-buildable-1k-high-sheet-flavour-issue-1234) below.

---

# Gate 4: layout cost (issue #556)

The [2026-12-21 correction](#gate-4-correction-at-runset-widths-2026-12-21)
supersedes the original 0.42 µm area estimates below, and prices the
high-sheet flavour at the 1 kΩ/sq the installed node builds rather than the
2 kΩ/sq the proposal assumed.

Drawn-area estimate for the candidate's additions over the present UVLO, per
device class. Sources: PDK GDS `libs.ref/gf180mcu_fd_pr/gds/
pnp_05p00x05p00.gds` (bbox 8.28 x 8.28 um, measured at dbu 1 nm); the
candidate netlist's own `c_width`/`c_length`; `layout/gen_gate_driver_core.py`'s
resistor constants (350 ohm/sq `ppolyf_u`, 0.42 um unit width, `res_array`
fold: units <= 80 um, 8 per row, 0.5 um unit spacing); the added MOS cells
drawn by `klt gen mos_array` at the same params shape the layout generator
uses; and the committed `layout/gate_driver_core.provenance.json` /
`klt stats layout/gate_driver_core.gds` for the present-day comparison.

| Added class | Count | Unit size | Unit area | Total |
|---|---|---|---|---|
| `pnp_05p00x05p00` (Q1 m=1, Q2 m=8) | 9 | 8.28 x 8.28 um | 68.6 um2 | **617 um2** |
| `cap_mim_2f0_m4m5_noshield` (`XCC`) | 1 | 40 x 40 um | 1600 um2 | **1600 um2** |
| small-signal MOS (MP1-3, MNIB, MAMP1/2, MALP1/2, MATAIL, MSENSE, MKICK) | 11 | W2-10 um, L=2 um | 31.8-75.0 um2 | **595 um2** |

The eleven MOS cells, drawn (`klt gen mos_array`, `gf180mcuD`): pfet W5 L2
48.5 um2 x5, nfet W5 L2 48.0 um2 x2, nfet W10 L2 75.0 um2 x3, nfet W2 L2
(MKICK) 31.8 um2. The candidate also *deletes* the baseline's `MREF`
(-51.9 um2, from the committed provenance).

Resistors, as base `ppolyf_u` (350 ohm/sq) at the layout generator's 0.42 um
unit width — strip length = R * w / rho, strip area = length * w, and a
folded-block estimate at the fold overhead the committed GDS itself realises
(the 16 MOhm `Rfb` block draws 16057 um2 for 8064 um2 of poly, 1.99x; the
800k `Rref` 2.04x — so ~2.0x throughout):

| Resistor | Value | Poly length | Units (<= 80 um) | Strip area | Block est. (~2x) |
|---|---|---|---|---|---|
| `Rsa` | 275 k | 330 um | 5 x 66 um | 138.6 um2 | 277 um2 |
| `Rsb` | 275 k | 330 um | 5 x 66 um | 138.6 um2 | 277 um2 |
| `Rp` | 27 k | 32.4 um | 1 | 13.6 um2 | 27 um2 |
| `R1` | 960 k | 1152 um | 16 x 72 um | 483.8 um2 | 968 um2 |
| `R2` | 450 k | 540 um | 9 x 60 um | 226.8 um2 | 454 um2 |
| `Rdet` | 20 M | 24000 um | 300 x 80 um | 10080 um2 | **20160 um2** |
| `Rfb` | 50 M | 60000 um | 750 x 80 um | 25200 um2 | **50400 um2** |

**Totals against the present UVLO and the block outline:**

| | Area |
|---|---|
| candidate additions, resistors (blocks) | ~72.6k um2 |
| candidate additions, PNP + MIM + MOS | ~2.8k um2 |
| **candidate additions, total** | **~75.4k um2** |
| present UVLO (sum of committed blocks: `MPD` 15315 + ten small devices 679 + four resistor blocks 17995) | ~34.0k um2 |
| block outline (`klt stats layout/gate_driver_core.gds` bbox 1774.46 x 813.18 um) | 1442.6k um2 |

So the candidate as measured would add **~2.2x the present UVLO's entire
footprint** (~5.2 % of the block outline), and **the 50 MOhm `Rfb` alone
(50.4k um2) is 67 % of that — larger than the whole present UVLO**. Together
the two rail-spanning megaohm resistors (`Rfb` + `Rdet`) are ~94 %. Everything
else — nine PNPs, the MIM cap, eleven MOS, five precision resistors — fits in
~4.9k um2, less than a third of the present UVLO.

## What limits the 50 MOhm, and the smaller-area proposal

The value is set by the hysteresis sizing on the 1.23 V reference at the
divider's ~3.5 uA operating point; the limit is the **sheet resistance
available**: base `ppolyf_u` at 350 ohm/sq makes 50 MOhm 143k squares, i.e.
60 mm of 0.42 um poly (the issue's own arithmetic). Lowering the value
instead would need a proportionally larger divider current (more Iq) or less
hysteresis — both change measured behaviour and are out of scope here.

**Proposal (analysis only, no layout edit): draw `Rfb` and `Rdet` in the
high-sheet flavour `ppolyf_u_2k_6p0`** (2000 ohm/sq typ, 1600/2400 ff/ss —
the same +/-20 % family spread as base `ppolyf_u`; the high-Rs flavour
qualified for the 6.0 V area, which matters because both resistors span the
full `VDD_DRV` rail). At the same 0.42 um width that drops `Rfb` to 10.5 mm /
4.4k um2 strip (~8.8k um2 block) and `Rdet` to 4.2 mm / 1.8k um2 strip
(~3.5k um2 block): the candidate's additions fall to **~17.2k um2 — about
half the present UVLO and 1.2 % of the block outline.** The trade, stated:

- *Behaviour kept:* the ohms are solved by geometry, so the measured
  hysteresis is unchanged by construction — and this is not hypothetical:
  the sibling gate-2 re-measurement (PR #564, record 0025, open at the time
  of writing) already runs the full 15-corner trip grid with `Rfb`/`Rdet`
  drawn as `ppolyf_u_2k_6p0` and passes 15/15 with a 35 mV falling spread.
  That measurement draws them at `r_width=1u` (24.0 mm for `Rfb`), chosen so
  the *ratio*-critical resistors share one exact width; at 0.42 um the same
  devices halve again, but the width tolerance of a non-ratio resistor is
  the implementer's call, not this estimate's.
- *Family spread:* +/-20 % on `Rfb` moves the `Rfb`-component of the
  hysteresis by +/-20 %. Hysteresis carries a typical value only in DR-0001
  Decision 4 (no ratified worst-case bound), and `Rfb` does not move either
  trip window (the `R1`/`R2` divider does), so no ratified quantity shifts.
- *Residual:* high-sheet poly generally matches and voltage-derates worse
  than base poly. `Rfb`/`Rdet` set no precision quantity here (hysteresis
  width and a kick-gate bias), which is why the trade is acceptable — but a
  layout that takes this should re-measure hysteresis over the `res_*`
  corners with the flavour live, exactly the way PR #564 did for the trips.

The PNPs are a non-issue: nine 8.28 um cells (617 um2) is 0.8 % of the
candidate's cost — "medium-voltage devices are the point" of this block, and
the first `pnp_05p00x05p00` fleet evidence on the 5 V rail is study 2's, not
a layout risk.

## Gate 4 correction at runset widths (2026-12-21)

**At the 1 µm width used for the trip measurements, with the two megaohm
resistors in the high-sheet flavour the installed node builds, the candidate
additions occupy an estimated 108.3k µm².** The present UVLO with its four
base resistors redrawn at 1 µm is 89.7k µm² by the same block-area
accounting. The additions are **1.21×** that width-matched baseline and
**3.2×** its 34.0k µm² as-drawn footprint. The original “about half”
comparison priced `Rfb` and `Rdet` at 2 kΩ/sq on 0.42 µm strips. The node
has no 2k device, and 0.42 µm is below both runset limits.

**Historical control.** At 0.42 µm the record used strip area
`R × W² / Rs` and twice that area for each folded block. The five base
resistors total 1,001.448 µm² of strip. The 50 MΩ and 20 MΩ strips add
25,200 + 10,080 µm² in base poly or 4,410 + 1,764 µm² at 2 kΩ/sq.
Adding the same 2,812 µm² for nine PNPs, the MIM and eleven MOS gives
`2 × 36,281.448 + 2,812 = 75,374.896` µm² all-base and
`2 × 7,175.448 + 2,812 = 17,162.896` µm² mixed. These reproduce the
75.4k and 17.2k figures.

**New estimates.** The installed gf180mcuD runset specifies 0.8 µm for
base P+ poly (PRES.1) and 1.0 µm for high-sheet poly (HRES.2). Its node
description, LVS runner, magic techfile and netgen setup offer the
high-sheet p+ poly resistor at 1 kΩ/sq only, `ppolyf_u_1k_6p0` in the 6 V
area (#1234). The sheet rows repeat the record's length calculation at
350 or 1,000 Ω/sq. In mixed rows only `Rfb` and `Rdet` use high-sheet
poly. The last row instead uses the lengths the gate-2 netlist's own model
arithmetic gives `ppolyf_u_1k_6p0`, which include the PDK model's width,
length, end and temperature terms; the five base resistors keep their
[gate-2 trip netlist](uvlo_bandgap_ref_pdk_r.spice) lengths.
Areas are in **thousands of µm²**. Each resistor-block sum uses its own
drawn GDS bounding boxes, including unused space in partial rows.

| Candidate sizing | Base W, µm (PRES.1 ≥ 0.8) | High-sheet W, µm (HRES.2 ≥ 1.0) | Strip area | Resistor blocks | Additions incl. 2.812 | Present UVLO at same base W | Additions / present |
|---|---:|---:|---:|---:|---:|---:|---:|
| All base, sheet | 0.8 | — | 131.63 | 202.03 | 204.84 | 66.91 | 3.06× |
| Mixed 1k, sheet | 0.8 | 1.0 | 73.63 | 107.09 | 109.90 | 66.91 | 1.64× |
| All base, sheet | 1.0 | — | 205.68 | 294.75 | 297.57 | 89.73 | 3.32× |
| Mixed 1k, sheet | 1.0 | 1.0 | 75.68 | 109.63 | 112.44 | 89.73 | 1.25× |
| Mixed 1k, model lengths | 1.0 | 1.0 | 73.44 | 105.53 | **108.34** | **89.73** | **1.21×** |

For the model-length row, `Rfb` and `Rdet` contribute 48,610.635 and
19,444.153 µm² of strip, and the other five total 5,386.854 µm². Their
68,054.788 µm² of poly alone is twice the entire as-drawn UVLO. Its
committed boxes sum to 33,993 µm² (17,999 resistors + 15,994 MOS). At base
widths of 0.8 and 1.0 µm the four resistor boxes alone occupy 50,916 and
73,740 µm². Both baseline estimates retain the present circuit's resistance
values and 350 Ω/sq layout sizing. As in the historical control,
“additions” counts all seven candidate resistors and added devices before
crediting removed parts. It excludes space between blocks, routing lanes
and shared well or domain enclosures. The 2 kΩ/sq pricing the gate-2
netlist assumed would give 56.3k µm² of blocks, 0.66× the width-matched
baseline; the [probe file](gate4-width-probes.md) records it for
reference, and it is not a buildable option.

In sixteen-unit test blocks, measured bbox/strip ratios were 1.553 for
base at 0.8 µm and 1.446 for both flavours at 1 µm. All three passed
curated DRC. The native runset still flagged PRES.5, PRES.6 and PP.9 on
both base probes. The 1k probe inside Dualgate extracted as sixteen
`ppolyf_u_1k_6p0` devices at the extraction deck's default. Its missing
Pplus heads left the native HRES body selection empty, so its clear native
report is not a result. Adding Pplus at the contacts exposed five HRES
rules. The [scratch measurements](gate4-width-probes.md) give the pinned
tools and runset, commands, marker counts and per-resistor areas.

Gate 4 supplies a cost estimate. A DRC-clean folded implementation and
its electrical behaviour after segmentation remain unverified. The trip
grid has not been re-run with `Rfb` and `Rdet` drawn as the 1k device
(#1234). Gate 1 (mismatch) remains the adoption blocker.

## Reproduce (gates 3 and 4)

```bash
cd sim/uvlo-reference-study/klt
python3 gen_startup_requests.py        # regenerates the twelve startup, nine trip and two response requests
klt sim --backend batch --wait-for-capacity 600 --max-in-flight 4 \
  --batch-set request-startup-ramp-slow.json request-startup-ramp-harness.json \
  request-startup-ramp-fast.json request-startup-ramp-vfast.json \
  request-startup-ramp-1ns.json request-startup-hold-2v0.json \
  request-startup-hold-3v0.json request-startup-hold-5v0.json \
  request-startup-brownout.json request-startup-deadinit-2v0.json \
  request-startup-deadinit-5v0.json request-startup-deadinit-2v0-nokick.json \
  --report-out ../envelopes/<date>-<sha>-klt-sim-uvlo-bandgap-startup.json \
  -o ../envelopes/<date>-<sha>-uvlo-bandgap-startup/ --format json
```

The committed envelope was produced with klt `0.9.3.dev2575+g6bd18bbc8637`
against runner `0.9.0` (`runner_compatibility: match`), ngspice `47`, PDK
`gf180mcuD` / `open_pdks f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`
(`models_lib_sha256 f6f4a96e…` — the same install and ambiguity the 0024
trip envelope records), 12 batch jobs, all `state=done`. The aggregate
envelope's `status: fail` is the negative-control member's graded FAIL — the
designed outcome; every `MKICK`-present member reports `pass`. The gate-4
tables re-derive from the PDK GDS, `klt gen mos_array`, and the committed
layout provenance as cited inline.

---

# Trip placement at two ramp rates (issue #1201)

Decision record 0025's sizing target — input-referred loop-amplifier offset
sigma <= 2.8 mV, about 0.098 V of trip sigma by the record's own
35 mV-per-mV conversion — assumes each trip sits mid-window with 0.30 V
either side. The committed gate-2 trips do not sit there: with the resistor
spread live they are 3.471-3.506 V (falling) and 3.933-4.138 V (rising) on
the 20 us harness ramp, and the study had already shown that ramp is not
slow enough for the transition the trip measurement probes (0.245 V of
hysteresis left with `Rfb` effectively removed in study 2; 0.09-0.11 V of
release-level shift between the 20 us and 200 us ramps on the ideal-resistor
candidate in the gate-3 table).
This section measures the PDK-resistor variant's 15-corner nominal trip grid
(mismatch off) at 200 us per edge — the startup grid's slow-ramp rate —
beside the 20 us grid, and states, for each corner and rate, the margin each
trip leaves to each window edge and to the 4.50 V low-line rail, and the
trip sigma that margin allows at three sigma. Schematic-only study evidence:
no resistor value, trip window or graded request changes here, and retuning
the candidate, choosing the graded ramp rate and adopting the reference stay
separate decisions.

## Result

Both grids ran as one `klt sim --batch-set` (two batch jobs, both
`done`/exit 0, 15 of 15 corners passing each). The 20 us member reproduces
the committed gate-2 envelope's trips **exactly** — all 30 values agree to
the ten printed digits — on klt `0.10.10` against the `0.9.3` that produced
it, so what follows compares the committed trips with the slow ones, not two
tool versions.

At 200 us the falling trip rises by 0.157-0.228 V and the rising trip falls
by 0.159-0.285 V at every corner; the hysteresis falls from 0.428-0.661 V to
0.112-0.172 V. The trips stay inside both ratified windows at all 15 corners
(falling 3.651-3.708 V, rising 3.774-3.881 V, 0 fail, 0 error).

### Placement: 20 us against 200 us

| Corner | Falling 20 us (V) | Falling 200 us (V) | Shift (V) | Rising 20 us (V) | Rising 200 us (V) | Shift (V) | Width 20 us (V) | Width 200 us (V) | Midpoint 20 us (V) | Midpoint 200 us (V) |
|---|---|---|---|---|---|---|---|---|---|---|
| `tt/-40C` | 3.487 | 3.675 | +0.188 | 4.006 | 3.807 | -0.199 | 0.519 | 0.132 | 3.747 | 3.741 |
| `tt/27C` | 3.489 | 3.680 | +0.191 | 4.012 | 3.817 | -0.195 | 0.523 | 0.138 | 3.750 | 3.748 |
| `tt/125C` | 3.478 | 3.673 | +0.195 | 4.014 | 3.818 | -0.195 | 0.535 | 0.145 | 3.746 | 3.746 |
| `ff/-40C` | 3.506 | 3.662 | +0.157 | 3.933 | 3.774 | -0.159 | 0.428 | 0.112 | 3.720 | 3.718 |
| `ff/27C` | 3.506 | 3.663 | +0.157 | 3.939 | 3.780 | -0.159 | 0.434 | 0.117 | 3.722 | 3.722 |
| `ff/125C` | 3.495 | 3.651 | +0.157 | 3.936 | 3.776 | -0.160 | 0.442 | 0.125 | 3.716 | 3.714 |
| `ss/-40C` | 3.477 | 3.695 | +0.218 | 4.137 | 3.853 | -0.285 | 0.661 | 0.158 | 3.807 | 3.774 |
| `ss/27C` | 3.484 | 3.706 | +0.222 | 4.111 | 3.870 | -0.241 | 0.627 | 0.164 | 3.797 | 3.788 |
| `ss/125C` | 3.480 | 3.708 | +0.228 | 4.102 | 3.881 | -0.221 | 0.622 | 0.172 | 3.791 | 3.795 |
| `fs/-40C` | 3.481 | 3.671 | +0.190 | 3.988 | 3.801 | -0.187 | 0.507 | 0.130 | 3.735 | 3.736 |
| `fs/27C` | 3.481 | 3.675 | +0.193 | 3.995 | 3.810 | -0.185 | 0.514 | 0.136 | 3.738 | 3.742 |
| `fs/125C` | 3.471 | 3.667 | +0.196 | 3.996 | 3.810 | -0.186 | 0.525 | 0.143 | 3.733 | 3.738 |
| `sf/-40C` | 3.494 | 3.680 | +0.186 | 4.028 | 3.815 | -0.213 | 0.533 | 0.134 | 3.761 | 3.748 |
| `sf/27C` | 3.497 | 3.686 | +0.189 | 4.032 | 3.826 | -0.206 | 0.535 | 0.140 | 3.764 | 3.756 |
| `sf/125C` | 3.488 | 3.681 | +0.193 | 4.035 | 3.829 | -0.206 | 0.547 | 0.148 | 3.761 | 3.755 |

- **The width narrows by 0.316-0.503 V across the 15 corners.** The midpoint of the
  two trips moves by at most 34 mV between the rates (`ss/-40C`; every other
  corner by 14 mV or less), 3.716-3.807 V at 20 us against 3.714-3.795 V at
  200 us, while the width falls from 0.428-0.661 V to 0.112-0.172 V.
- **The off-centre placement at 20 us disappears entirely, and nothing of it
  remains in its original direction.** On the 20 us ramp the falling trip
  sits 0.094-0.129 V below the 3.6 V centre of its window and the rising
  trip 0.033-0.237 V above the 3.9 V centre of its. On the 200 us ramp the
  slow rate has added 0.191 V to the falling trip and taken 0.200 V from the
  rising trip on average: 0.112 V and 0.118 V of that (the means) is the
  20 us placement, and the rest carries each trip through its centre.
- **What remains is a smaller placement of the opposite sign.** At 200 us
  the falling trip sits 0.051-0.108 V above its centre and the rising trip
  0.019-0.126 V below its — on average +0.078 V and -0.082 V, which is half
  of the 0.16 V by which the slow-rate hysteresis (mean 0.140 V) is narrower
  than the 0.30 V that centres both trips. The ideal-resistor candidate's
  release level moves 0.09-0.11 V between the same two rates (the gate-3
  table). This variant's rising trip moves 0.159-0.285 V. Parasitic
  capacitance on the 20 MOhm and 50 MOhm resistors is one possible
  contributor. Both PDK-resistor runs used the same devices, so the rate
  comparison does not isolate their capacitance.
- **Both grids exceed the nominal static width.** The divider model below
  gives 0.071 V of hysteresis at an assumed tap threshold of 1.20 V. The
  measured width exceeds that estimate by 0.04-0.10 V at 200 us and
  0.36-0.59 V at 20 us. Each difference includes any departure of the
  corner's static width from the nominal model as well as any ramp effect.
  Neither run measures the corner's static width.

### Margins, and the trip sigma each allows

Each edge column gives **margin (V) / allowed trip sigma (mV)**. A trip at
three sigma reaches that edge when sigma equals one third of the margin.
The allowances use the full-precision trips from the reports. Bold marks
the limiting allowance for each trip at that corner. The 20 us table also
gives the measured trip sigma from the gate-1 mismatch campaign
(`envelopes/20261120-e1cfcba-klt-sim-uvlo-bandgap-pdk-r-mc.json`).
Both trip-placement grids ran with mismatch off.

**20 us (gate-2 replay)**

| Corner | Falling (V) | To 3.3 V | To 3.9 V | Rising (V) | To 3.6 V | To 4.2 V | To 4.50 V rail | Measured sigma, fall / rise (V) |
|---|---|---|---|---|---|---|---|---|
| `tt/-40C` | 3.487 | 0.187 / **62.47** | 0.413 / 137.53 | 4.006 | 0.406 / 135.35 | 0.194 / **64.65** | 0.494 / 164.65 | 0.513 / 0.542 |
| `tt/27C` | 3.489 | 0.189 / **62.88** | 0.411 / 137.12 | 4.012 | 0.412 / 137.36 | 0.188 / **62.64** | 0.488 / 162.64 | 0.505 / 0.540 |
| `tt/125C` | 3.478 | 0.178 / **59.49** | 0.422 / 140.51 | 4.014 | 0.414 / 137.85 | 0.186 / **62.15** | 0.486 / 162.15 | 0.512 / 0.547 |
| `ff/-40C` | 3.506 | 0.206 / **68.60** | 0.394 / 131.40 | 3.933 | 0.333 / 111.11 | 0.267 / **88.89** | 0.567 / 188.89 | 0.503 / 0.537 |
| `ff/27C` | 3.506 | 0.206 / **68.55** | 0.394 / 131.45 | 3.939 | 0.339 / 113.05 | 0.261 / **86.95** | 0.561 / 186.95 | 0.471 / 0.501 |
| `ff/125C` | 3.495 | 0.195 / **64.91** | 0.405 / 135.09 | 3.936 | 0.336 / 112.15 | 0.264 / **87.85** | 0.564 / 187.85 | 0.489 / 0.518 |
| `ss/-40C` | 3.477 | 0.177 / **58.95** | 0.423 / 141.05 | 4.137 | 0.537 / 179.16 | 0.063 / **20.84** | 0.363 / 120.84 | 0.515 / 0.534 |
| `ss/27C` | 3.484 | 0.184 / **61.25** | 0.416 / 138.75 | 4.111 | 0.511 / 170.19 | 0.089 / **29.81** | 0.389 / 129.81 | 0.511 / 0.521 |
| `ss/125C` | 3.480 | 0.180 / **59.99** | 0.420 / 140.01 | 4.102 | 0.502 / 167.43 | 0.098 / **32.57** | 0.398 / 132.57 | 0.524 / 0.570 |
| `fs/-40C` | 3.481 | 0.181 / **60.37** | 0.419 / 139.63 | 3.988 | 0.388 / 129.43 | 0.212 / **70.57** | 0.512 / 170.57 | 0.501 / 0.552 |
| `fs/27C` | 3.481 | 0.181 / **60.47** | 0.419 / 139.53 | 3.995 | 0.395 / 131.79 | 0.205 / **68.21** | 0.505 / 168.21 | 0.510 / 0.543 |
| `fs/125C` | 3.471 | 0.171 / **56.99** | 0.429 / 143.01 | 3.996 | 0.396 / 131.99 | 0.204 / **68.01** | 0.504 / 168.01 | 0.476 / 0.507 |
| `sf/-40C` | 3.494 | 0.194 / **64.72** | 0.406 / 135.28 | 4.028 | 0.428 / 142.54 | 0.172 / **57.46** | 0.472 / 157.46 | 0.520 / 0.547 |
| `sf/27C` | 3.497 | 0.197 / **65.59** | 0.403 / 134.41 | 4.032 | 0.432 / 143.95 | 0.168 / **56.05** | 0.468 / 156.05 | 0.531 / 0.553 |
| `sf/125C` | 3.488 | 0.188 / **62.60** | 0.412 / 137.40 | 4.035 | 0.435 / 144.85 | 0.165 / **55.15** | 0.465 / 155.15 | 0.509 / 0.557 |

**200 us**

| Corner | Falling (V) | To 3.3 V | To 3.9 V | Rising (V) | To 3.6 V | To 4.2 V | To 4.50 V rail |
|---|---|---|---|---|---|---|---|
| `tt/-40C` | 3.675 | 0.375 / 125.09 | 0.225 / **74.91** | 3.807 | 0.207 / **69.05** | 0.393 / 130.95 | 0.693 / 230.95 |
| `tt/27C` | 3.680 | 0.380 / 126.54 | 0.220 / **73.46** | 3.817 | 0.217 / **72.38** | 0.383 / 127.62 | 0.683 / 227.62 |
| `tt/125C` | 3.673 | 0.373 / 124.41 | 0.227 / **75.59** | 3.818 | 0.218 / **72.72** | 0.382 / 127.28 | 0.682 / 227.28 |
| `ff/-40C` | 3.662 | 0.362 / 120.81 | 0.238 / **79.19** | 3.774 | 0.174 / **58.14** | 0.426 / 141.86 | 0.726 / 241.86 |
| `ff/27C` | 3.663 | 0.363 / 121.04 | 0.237 / **78.96** | 3.780 | 0.180 / **60.14** | 0.420 / 139.86 | 0.720 / 239.86 |
| `ff/125C` | 3.651 | 0.351 / 117.16 | 0.249 / **82.84** | 3.776 | 0.176 / **58.77** | 0.424 / 141.23 | 0.724 / 241.23 |
| `ss/-40C` | 3.695 | 0.395 / 131.61 | 0.205 / **68.39** | 3.853 | 0.253 / **84.18** | 0.347 / 115.82 | 0.647 / 215.82 |
| `ss/27C` | 3.706 | 0.406 / 135.27 | 0.194 / **64.73** | 3.870 | 0.270 / **89.98** | 0.330 / 110.02 | 0.630 / 210.02 |
| `ss/125C` | 3.708 | 0.408 / 136.13 | 0.192 / **63.87** | 3.881 | 0.281 / **93.62** | 0.319 / 106.38 | 0.619 / 206.38 |
| `fs/-40C` | 3.671 | 0.371 / 123.61 | 0.229 / **76.39** | 3.801 | 0.201 / **67.02** | 0.399 / 132.98 | 0.699 / 232.98 |
| `fs/27C` | 3.675 | 0.375 / 124.86 | 0.225 / **75.14** | 3.810 | 0.210 / **70.06** | 0.390 / 129.94 | 0.690 / 229.94 |
| `fs/125C` | 3.667 | 0.367 / 122.18 | 0.233 / **77.82** | 3.810 | 0.210 / **70.00** | 0.390 / 130.00 | 0.690 / 230.00 |
| `sf/-40C` | 3.680 | 0.380 / 126.81 | 0.220 / **73.19** | 3.815 | 0.215 / **71.58** | 0.385 / 128.42 | 0.685 / 228.42 |
| `sf/27C` | 3.686 | 0.386 / 128.63 | 0.214 / **71.37** | 3.826 | 0.226 / **75.39** | 0.374 / 124.61 | 0.674 / 224.61 |
| `sf/125C` | 3.681 | 0.381 / 127.10 | 0.219 / **72.90** | 3.829 | 0.229 / **76.30** | 0.371 / 123.70 | 0.671 / 223.70 |

- **The binding edge flips on both trips.** At 20 us the falling trip is
  limited by the 3.3 V floor (0.171 V at `fs/125C`) and the rising trip by
  the 4.2 V ceiling (0.063 V at `ss/-40C`); at 200 us the falling trip is
  limited by the 3.9 V ceiling (0.192 V at `ss/125C`) and the rising trip by
  the 3.6 V floor (0.174 V at `ff/-40C`).
- **The rising trip's margin to the 4.50 V low-line rail grows from
  0.363-0.567 V to 0.619-0.726 V**; at 20 us DR-0018 Finding 2's floor was
  cleared by 0.363 V at the worst corner, at 200 us by 0.619 V.

### The measured budget beside DR-0025's centred target

| Rate | Trip | Binding corner and edge | Smallest margin | Trip sigma allowed (margin / 3) | Input-referred, at 35 mV per mV | Trip sigma measured at that corner (20 us MC) | Measured / allowed |
|---|---|---|---|---|---|---|---|
| 20 us | falling | `fs/125C`, to 3.3 V | 0.171 V | 57 mV | 1.63 mV | 0.476 V | 8.4 |
| 20 us | rising | `ss/-40C`, to 4.2 V | 0.063 V | 21 mV | 0.60 mV | 0.534 V | 25.6 |
| 200 us | falling | `ss/125C`, to 3.9 V | 0.192 V | 64 mV | 1.82 mV | 0.524 V | 8.2 |
| 200 us | rising | `ff/-40C`, to 3.6 V | 0.174 V | 58 mV | 1.66 mV | 0.537 V | 9.2 |
| DR-0025 target | either | centred, 0.30 V either side | 0.300 V | 100 mV | 2.86 mV (the record's 2.8 mV, 0.098 V) | — | — |

- **The 2.8 mV target is necessary and not sufficient, at either rate.**
  Its 0.098 V of trip sigma is 0.294 V at three sigma, and no corner's
  smallest margin reaches 0.294 V on either trip at either rate (the
  largest are 0.267 V at 20 us and 0.281 V at 200 us, both rising): at the
  target's sigma, 0 of 15 corners fit either window on either ramp.
- **What the placement alone allows.** At 20 us the nominal rising trip
  leaves room for 0.60 mV of input-referred offset sigma at its binding
  corner — 4.7x tighter than the target — and the falling trip for
  1.63 mV. At 200 us the two allowances nearly meet, 1.66 mV (rising) and
  1.82 mV (falling): the slow ramp recovers a factor of 2.8 on the rising
  trip's allowance (21 -> 58 mV of trip sigma) and 1.1 on the falling
  trip's (57 -> 64 mV). Later sizing or offset-cancellation results —
  #1183's — should be read against these per-corner allowances, not against
  the 2.8 mV a centred trip would allow; a candidate is not inside the
  windows at three sigma until its input-referred sigma is below 0.60 mV at
  the binding corner if the 20 us ramp is graded, or below 1.66 mV if the
  200 us ramp is.
- **The measured sigma is the 20 us campaign's.** The 200 us rows pair the
  slow placement's allowance with the 20 us sigma at the same corner because
  that is the only measured sigma; whether the sigma itself moves with the
  ramp rate is not measured here (mismatch is off on the slow grid).

## Reading: the ratio that sets each trip

The divider is `R1` from `VDD_DRV` to the tap, `R2` from the tap to ground,
and `Rfb` from `uvlo_ok` to the tap; the comparator decides at the tap level
`Vth`. The state the output is already in decides what `Rfb` shunts, so the
two trips are set by the same three resistors seen two ways:

- **Falling trip** — measured on the way down with the UVLO released
  (`uvlo_ok` high), so `Rfb` shunts `R1`:
  `VDD_fall = Vth / (R2 / (R1|Rfb + R2))`, gain 0.3233 at the nominal values.
- **Rising trip** — measured on the way up from lockout (`uvlo_ok` low), so
  `Rfb` shunts `R2`:
  `VDD_rise = Vth / ((R2|Rfb) / (R1 + R2|Rfb))`, gain 0.3172.

So at the slow rate the ratio that sets **each** trip is `R1:R2`, through
the divider gain `R2/(R1+R2)` = 0.319 that fixes where the midpoint falls,
and the ratio that sets **how far apart** the two trips sit is `Rfb` against
`R1|R2` (306 kOhm), which fixes the width. First order, at the nominal
values and `Vth` = 1.20 V: 1 % on `R1` moves the midpoint +25 mV and 1 % on
`R2` -25 mV, the width by about 1 mV either way; `Rfb` 10 % lower moves the
width +7.8 mV and the midpoint -1.3 mV; and +10 mV on `Vth` moves both trips
+31 mV together.

Multiplying each 200 us supply trip by its nominal divider gain gives two
**model estimates** of the tap threshold. At `tt/27C` they are 1.1896 V
(falling) and 1.2108 V (rising), with a mean of 1.2002 V. Across all
corners these per-corner means span 1.189-1.215 V. For comparison, the
ideal-resistor candidate's 5 V operating point at `tt/27C` gave
`Vref = 1.2264 V`. The 11-37 mV difference compares reconstructed means
at the trips with a reference from a different circuit and supply point.
The reports record supply trips and hysteresis. Assigning any part of that
difference to comparator offset would require an independent offset measurement.

At 200 us the measured width is 0.112-0.172 V against the 0.30 V between
window centres, while the midpoint stays within 45 mV of 3.75 V at every
corner. With `R1:R2` fixed, the nominal static model widens hysteresis
roughly in proportion to `1/Rfb`. At `Vth` = 1.20 V it predicts about
11.5 MOhm for a 0.30 V width. A retuned variant would need a trip
measurement at the chosen grading rate to test that prediction.

## Reproduce

Run from the repository root with `KLT_BATCH_PROVISION_SCRIPT` set to the
path of `infra/aws/batch-fleet-provision.sh` in your `2am` checkout. The
aggregate report and both member reports will be under `$replay_dir`.

```bash
cd sim/uvlo-reference-study/klt
python3 gen_startup_requests.py
replay_dir=$(mktemp -d)
klt sim --backend batch --wait-for-capacity 600 --max-in-flight 2 \
  --batch-set request-bandgap-pdk-r-trip.json request-bandgap-pdk-r-trip-slow.json \
  -o "$replay_dir/members" --format json > "$replay_dir/trip-ramp-rates.json"
```

The committed envelopes were produced with klt `0.10.10.dev239+gd9d962590e15`
against runner `0.10.0` (`runner_compatibility: match`), ngspice `47`, PDK
`gf180mcuD` / `open_pdks f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`
(`models_lib_sha256 f6f4a96e…` — the same install the gate-2 envelope
records), on two `c6i.4xlarge` spot shards: `klt-sim-2e80886c47dc` for the
20 us grid (12 s) and `klt-sim-6308abc46a6b` for the 200 us grid (19 s), both
`state=done exit_code=0`. The slow deck is
`netlist_sha256 a2289790…`; the 20 us member ran the gate-2 deck
(`7825c440…`, the committed envelope's own hash) unchanged.

# The buildable 1k high-sheet flavour (issue #1234)

Every PDK-resistor measurement above draws `Rdet` and `Rfb` in
`ppolyf_u_2k_6p0`. The installed gf180mcuD build has only the 1 kOhm/sq
high-sheet option: its LVS runner binds every named variant to
`poly_res=1k`, and its magic tech and netgen setup define `ppolyf_u_1k(_6p0)`
and no 2k device. The ngspice library ships the 2k model regardless, so the
candidate simulates but cannot be fabricated or pass LVS here — the trap
decision record 0014 recorded for the MiM capacitor. This section
re-measures the candidate with the flavour the build has, at the same
nominal resistance, on the same grids, requests and ratified windows.
Nothing is resized: a failing row is recorded as failing, and what to do
about it is a design decision this section does not make.

## Variant

`uvlo_bandgap_ref_pdk_r_1k.spice`: `uvlo_bandgap_ref_pdk_r.spice` with TWO
element lines changed — `XRdet` and `XRfb`, `ppolyf_u_2k_6p0` to
`ppolyf_u_1k_6p0` at re-solved `r_length` — and nothing below the header.
Lengths are solved at 27 C / `res_typical` for the same 20 MOhm and 50 MOhm
(`r_length` 19444.153u and 48610.635u at `r_width` 1u; a local `.op` probe
reads 20.0000003 and 50.0000004 MOhm, and reproduces the 2k file's own
20 / 50 MOhm beside them). The decks are the 2k candidate's with the DUT
include swapped: `klt/body-bandgap-pdk-r-1k-trip.spice` (20 us),
`klt/body-bandgap-pdk-r-1k-trip-slow.spice` (200 us) and the twelve
`klt/body-startup-pdk-r-1k-*.spice`. The requests are generator output:
`trip()` at the two edges, and `over_1k_candidate()` — each committed
startup request with its deck swapped, so the 1k startup grid is the
committed gate-3 grid to the letter. `uvlo_bandgap_ref_pdk_r_1k_nokick.spice`
is the variant with `XMKICK` deleted, the negative control's DUT.

**One `klt` capability gap, filed.** `klt sim --dry-run` reports the 2k
candidate's request `valid`, and every committed 2k envelope carries an
empty `diagnostics`: nothing says the netlist instantiates a model the
resolved variant's process options exclude. Filed generically as
klayout-tools #10314.

What the flavour change carries, at the same ohms: twice the squares (19.4k
and 48.6k um2 of 1u poly against 9.6k / 24.0k), twice the modelled `fox_sub`
parasitic on the divider tap and the startup node (about 4.2 pF on `Rfb`,
1.7 pF on `Rdet`, against 2.1 / 0.81 pF), and a smaller temperature
coefficient (`r_temp` 1.0716 / 0.9981 / 0.9312 at -40 / 27 / 125 C against
1.1244 / 0.9967 / 0.8705). These runs include all three and separate none.

**One correction to the issue's premise.** The committed gate-3 grid's DUT
is the ideal-resistor candidate `uvlo_bandgap_ref.spice`, not the 2k device:
every `klt/body-startup-*.spice` includes it. So no PDK-resistor flavour had
a startup grid before this section, and the 1k startup numbers below are
compared with the committed ideal-R grid, which is the only committed one.
A 2k startup grid would separate the PDK-device effect from the flavour's
doubling of the capacitance; it was not run.

## Result: trips on the graded 20 us ramp (15 corners)

`envelopes/20261222-923cfe7-klt-sim-uvlo-bandgap-pdk-r-1k-trip-ramp-rates.json`
(batch backend, 2 jobs: the 20 us member `state=failed exit 3` — its graded
FAIL — and the 200 us member `done`/exit 0). **The 1k flavour fails 6 of 15
corners on the graded ramp, all on the rising trip; the falling trip passes
15 of 15.** The 2k rows are the committed gate-2 envelope's
(`20261120-e1cfcba-klt-sim-uvlo-bandgap-pdk-r-trip.json`).

| Corner | 2k falling (V) | 1k falling (V) | To 3.3 V | To 3.9 V | 2k rising (V) | 1k rising (V) | To 4.2 V | To 4.50 V rail | 1k hysteresis (V) | 1k status |
|---|---|---|---|---|---|---|---|---|---|---|
| `tt/-40C` | 3.487 | 3.3887 | 0.089 | 0.511 | 4.006 | **4.1842** | +0.016 | +0.316 | 0.795 | pass |
| `tt/27C` | 3.489 | 3.3929 | 0.093 | 0.507 | 4.012 | **4.0530** | +0.147 | +0.447 | 0.660 | pass |
| `tt/125C` | 3.478 | 3.3860 | 0.086 | 0.514 | 4.014 | **1.485** (a) | — | — | — (a) | **fail** |
| `ff/-40C` | 3.506 | 3.4266 | 0.127 | 0.473 | 3.933 | **4.0131** | +0.187 | +0.487 | 0.587 | pass |
| `ff/27C` | 3.506 | 3.4291 | 0.129 | 0.471 | 3.939 | **4.0145** | +0.186 | +0.486 | 0.585 | pass |
| `ff/125C` | 3.495 | 3.4215 | 0.122 | 0.478 | 3.936 | **4.0093** | +0.191 | +0.491 | 0.588 | pass |
| `ss/-40C` | 3.477 | 3.3582 | 0.058 | 0.542 | 4.137 | **4.6234** | -0.423 | -0.123 | 1.265 | **fail** |
| `ss/27C` | 3.484 | 3.3682 | 0.068 | 0.532 | 4.111 | **1.480** (a) | — | — | — (a) | **fail** |
| `ss/125C` | 3.480 | 3.3679 | 0.068 | 0.532 | 4.102 | **1.477** (a) | — | — | — (a) | **fail** |
| `fs/-40C` | 3.481 | 3.3824 | 0.082 | 0.518 | 3.988 | **4.1234** | +0.077 | +0.377 | 0.741 | pass |
| `fs/27C` | 3.481 | 3.3856 | 0.086 | 0.514 | 3.995 | **4.0695** | +0.130 | +0.430 | 0.684 | pass |
| `fs/125C` | 3.471 | 3.3782 | 0.078 | 0.522 | 3.996 | **3.9847** | +0.215 | +0.515 | 0.606 | pass |
| `sf/-40C` | 3.494 | 3.3955 | 0.095 | 0.505 | 4.028 | **4.2648** | -0.065 | +0.235 | 0.869 | **fail** |
| `sf/27C` | 3.497 | 3.4011 | 0.101 | 0.499 | 4.032 | **4.0013** | +0.199 | +0.499 | 0.600 | pass |
| `sf/125C` | 3.488 | 3.3954 | 0.095 | 0.505 | 4.035 | **1.487** (a) | — | — | — (a) | **fail** |

(a) Not a release level. `rising_trip_v` is the first falling crossing of
`lockout` through 1.5 V anywhere on the 0 -> 6 -> 0 V triangle. At these four
corners `lockout` never rises through 1.5 V while the rail comes up (the
20 us startup member below runs the same rising edge and reports no crossing
at all), so the crossing the row finds is on the power-down, after the 20 us
peak. A local single-corner replay of this deck at `tt/125C` (one ngspice
run, not fleet evidence) puts it at 35.05 us with the rail at 1.4848 V, and
`lockout` no higher than 0.20 V on the rising edge. The rows still fail the
rising-trip check. The startup grid grades the condition.

Counts against the ratified windows (3.3-3.9 V falling, 3.6-4.2 V rising,
unchanged):

- Falling in window: **15 of 15**, 3.358-3.429 V. The 1k falling trip sits
  0.073-0.119 V below the 2k one at every corner and its spread widens from
  35 to 71 mV; the smallest margin is 0.058 V to the 3.3 V floor (`ss/-40C`).
- Rising in window: **9 of 15**. Two corners release late: `ss/-40C` at
  **4.623 V**, 0.423 V above the 4.2 V ceiling and **0.123 V above the
  4.50 V low-line rail**, and `sf/-40C` at 4.265 V, 0.065 V above the
  ceiling. These are crossings on a ramp to 6 V: the -0.123 V margin does not
  show that a rail held at 4.50 V stays locked out. A local single-corner
  probe (one ngspice run, not fleet evidence; the 20 us startup deck at
  `ss/-40C` with the supply changed to `pwl(0 0 15u 4.5 60u 4.5)`, the same
  0.3 V/us slew) has `lockout` assert at 14.794 us and release at 15.428 us,
  during the hold, with `OUT` at 4.4996 V at 59 us. Four corners do not
  assert on the rising edge (a). 0 error.
- Where both trips are valid, hysteresis is 0.585-1.265 V (2k:
  0.428-0.661 V).

The three scratch points in the issue reproduce to the printed digit:
`tt/27C` 3.3929 / 4.0530 V, `ss/-40C` 3.3582 / 4.6234 V on the 20 us ramp,
and `ss/-40C` 3.6811 / 3.8652 V on the 200 us one.

## Result: trips on the 200 us ramp (15 corners)

Same envelope, second member. **15 of 15 corners pass both windows** on
the 200 us ramp, and the two flavours agree within 14 mV on every trip.

| Corner | 2k falling (V) | 1k falling (V) | Difference (V) | To 3.3 V | To 3.9 V | 2k rising (V) | 1k rising (V) | Difference (V) | To 3.6 V | To 4.2 V | To 4.50 V rail | 2k width (V) | 1k width (V) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `tt/-40C` | 3.675 | 3.6635 | -0.0118 | 0.363 | 0.237 | 3.807 | 3.8179 | +0.0108 | 0.218 | 0.382 | 0.682 | 0.132 | 0.154 |
| `tt/27C` | 3.680 | 3.6700 | -0.0096 | 0.370 | 0.230 | 3.817 | 3.8269 | +0.0097 | 0.227 | 0.373 | 0.673 | 0.138 | 0.157 |
| `tt/125C` | 3.673 | 3.6669 | -0.0063 | 0.367 | 0.233 | 3.818 | 3.8264 | +0.0082 | 0.226 | 0.374 | 0.674 | 0.145 | 0.159 |
| `ff/-40C` | 3.662 | 3.6526 | -0.0099 | 0.353 | 0.247 | 3.774 | 3.7834 | +0.0089 | 0.183 | 0.417 | 0.717 | 0.112 | 0.131 |
| `ff/27C` | 3.663 | 3.6553 | -0.0078 | 0.355 | 0.245 | 3.780 | 3.7884 | +0.0080 | 0.188 | 0.412 | 0.712 | 0.117 | 0.133 |
| `ff/125C` | 3.651 | 3.6468 | -0.0047 | 0.347 | 0.253 | 3.776 | 3.7829 | +0.0066 | 0.183 | 0.417 | 0.717 | 0.125 | 0.136 |
| `ss/-40C` | 3.695 | 3.6811 | -0.0138 | 0.381 | 0.219 | 3.853 | 3.8653 | +0.0127 | 0.265 | 0.335 | 0.635 | 0.158 | 0.184 |
| `ss/27C` | 3.706 | 3.6943 | -0.0115 | 0.394 | 0.206 | 3.870 | 3.8815 | +0.0116 | 0.282 | 0.318 | 0.618 | 0.164 | 0.187 |
| `ss/125C` | 3.708 | 3.7002 | -0.0081 | 0.400 | 0.200 | 3.881 | 3.8908 | +0.0100 | 0.291 | 0.309 | 0.609 | 0.172 | 0.191 |
| `fs/-40C` | 3.671 | 3.6590 | -0.0118 | 0.359 | 0.241 | 3.801 | 3.8118 | +0.0107 | 0.212 | 0.388 | 0.688 | 0.130 | 0.153 |
| `fs/27C` | 3.675 | 3.6649 | -0.0097 | 0.365 | 0.235 | 3.810 | 3.8198 | +0.0096 | 0.220 | 0.380 | 0.680 | 0.136 | 0.155 |
| `fs/125C` | 3.667 | 3.6601 | -0.0065 | 0.360 | 0.240 | 3.810 | 3.8181 | +0.0081 | 0.218 | 0.382 | 0.682 | 0.143 | 0.158 |
| `sf/-40C` | 3.680 | 3.6687 | -0.0118 | 0.369 | 0.231 | 3.815 | 3.8256 | +0.0109 | 0.226 | 0.374 | 0.674 | 0.134 | 0.157 |
| `sf/27C` | 3.686 | 3.6763 | -0.0096 | 0.376 | 0.224 | 3.826 | 3.8360 | +0.0098 | 0.236 | 0.364 | 0.664 | 0.140 | 0.160 |
| `sf/125C` | 3.681 | 3.6750 | -0.0063 | 0.375 | 0.225 | 3.829 | 3.8373 | +0.0084 | 0.237 | 0.363 | 0.663 | 0.148 | 0.162 |

- Falling 3.647-3.700 V, rising 3.783-3.891 V, 0 fail, 0 error. The 1k
  flavour sits 5-14 mV lower on the falling trip and 7-13 mV higher on the
  rising one, so its width is 11-26 mV wider (0.131-0.191 V against
  0.112-0.172 V) at a midpoint within 1 mV of the 2k one.
- Smallest margin to a window edge: 0.200 V (`ss/125C`, to the 3.9 V
  ceiling) falling and 0.183 V (`ff/-40C`, to the 3.6 V floor) rising, against
  the 2k grid's 0.192 and 0.174 V. Margin to the 4.50 V rail 0.609-0.717 V.

So the static placement is, as the issue put it, barely moved by the
flavour: on the 200 us ramp every corner releases below 4.50 V. What the 1k
flavour loses is on the 20 us ramp, and the startup grid says what that is.

## Result: the startup grid on the 1k flavour

`envelopes/20261222-923cfe7-klt-sim-uvlo-bandgap-pdk-r-1k-startup.json` over
the twelve member reports in
`envelopes/20261222-923cfe7-uvlo-bandgap-pdk-r-1k-startup/` (batch backend,
12 jobs, each submitted once). **Of the 165 `MKICK`-present units, 161 pass,
0 fail and 4 error; the negative control fails its three graded checks as
designed.** The 4 errors are the 20 us ramp member's, and they are a
release below the floor, not a tool fault.

**The 20 us power-on ramp (`ramp-harness`)** — the trip grids' own rate:

| Corner | 200 us release: ideal-R | 200 us release: 1k | 200 us assert: ideal-R | 200 us assert: 1k | 20 us release: ideal-R | 20 us release: 1k | 20 us assert: ideal-R | 20 us assert: 1k | 1 ns `t_alive`: ideal-R | 1 ns `t_alive`: 1k |
|---|---|---|---|---|---|---|---|---|---|---|
| `tt/-40C` | 3.799 | 3.818 | 1.501 | 1.501 | 3.897 | 4.1842 | 1.511 | 3.799 | 0.62 us | 4.22 us |
| `tt/27C` | 3.805 | 3.827 | 1.501 | 1.501 | 3.905 | 4.0530 | 1.513 | 3.589 | 0.68 us | 3.85 us |
| `tt/125C` | 3.801 | 3.826 | 1.502 | 1.502 | 3.903 | **error** | 1.516 | **error** | 0.71 us | 4.04 us |
| `ff/-40C` | 3.758 | 3.783 | 1.501 | 1.501 | 3.848 | 4.0131 | 1.507 | 3.141 | 13.34 us | 3.08 us |
| `ff/27C` | 3.756 | 3.788 | 1.501 | 1.501 | 3.848 | 4.0145 | 1.509 | 2.935 | 2.24 us | 2.86 us |
| `ff/125C` | 3.741 | 3.783 | 1.501 | 1.501 | 3.834 | 4.0093 | 1.511 | 2.930 | 1.23 us | 3.59 us |
| `ss/-40C` | 3.849 | 3.865 | 1.502 | 1.669 | 3.956 | 4.6234 | 1.548 | 4.438 | 0.64 us | 5.56 us |
| `ss/27C` | 3.866 | 3.882 | 1.502 | 1.561 | 3.975 | **error** | 1.534 | **error** | 0.65 us | 5.07 us |
| `ss/125C` | 3.877 | 3.891 | 1.502 | 1.502 | 3.988 | **error** | 1.526 | **error** | 0.70 us | 4.60 us |
| `fs/-40C` | 3.793 | 3.812 | 1.501 | 1.501 | 3.882 | 4.1234 | 1.514 | 3.594 | 0.66 us | 3.88 us |
| `fs/27C` | 3.799 | 3.820 | 1.502 | 1.502 | 3.890 | 4.0695 | 1.517 | 3.381 | 1.16 us | 3.56 us |
| `fs/125C` | 3.794 | 3.818 | 1.613 | 1.502 | 3.887 | 3.9847 | 1.520 | 3.607 | 0.81 us | 4.21 us |
| `sf/-40C` | 3.806 | 3.826 | 1.501 | 1.527 | 3.914 | 4.2648 | 1.509 | 3.981 | 0.62 us | 4.54 us |
| `sf/27C` | 3.814 | 3.836 | 1.501 | 1.501 | 3.924 | 4.0013 | 1.511 | 3.778 | 0.64 us | 4.13 us |
| `sf/125C` | 3.811 | 3.837 | 1.501 | 1.501 | 3.923 | **error** | 1.513 | **error** | 0.69 us | 4.04 us |

The ideal-R columns are the committed gate-3 envelope
(`20261121-0160c0d-klt-sim-uvlo-bandgap-startup.json`); both grids carry
the same requests but for the deck.

- **At 200 us the 1k flavour behaves like the committed grid.** 15 of 15
  pass; release 3.783-3.891 V, the 200 us rising trips to the digit;
  assert 1.501-1.669 V (committed: 1.501-1.613 V), so the pre-assert
  interval ends far below the window as before.
- **At 20 us `lockout` asserts late.** At the 11 corners that produce a
  crossing, `assert_v` is **2.930-4.438 V** against the committed grid's
  1.507-1.548 V, and the output reads released from the pre-assert level up
  to that point. At **eight** of them the assertion is above 3.3 V, so that
  interval spans the floor. At the other **three**, all `ff`, it ends below
  the floor: 3.141 V (-40 C), 2.935 V (27 C) and 2.930 V (125 C). A local
  single-corner replay at `ff/27C` (one ngspice run, not fleet evidence)
  reads `lockout` 3.296 V and `OUT` -10.4 uV as the rising rail passes 3.3 V.
  The release that follows is the 20 us rising trip above (3.985-4.623 V),
  so all 11 pass this member's release grade (>= 3.3 V); two of them, `ss/-40C` and `sf/-40C`, are above the 4.2 V ceiling of the
  trip window.
- **At 4 corners `lockout` never rises through 1.5 V at all** — `tt/125C`,
  `ss/27C`, `ss/125C`, `sf/125C`: both `release_v` and `assert_v` report no
  value (`out of interval`), which klt records as **error**, not fail. The
  settled state is correct (core alive, released at 6 V), so the error is
  the crossing's absence. A single-corner local probe at `tt/125C` (one
  ngspice run, not fleet evidence) shows the shape: `lockout` reaches only
  0.20 V at a 1.2 V rail, reads 0 V from a 1.8 V rail to the 6 V park and
  has `OUT` on the rail, while `nvref` stays below 0.2 V until 12.0 us (a
  3.6 V rail) and `ndet` climbs through the 20 MOhm at the RC the 1.7 pF
  parasitic gives it. The other three corners share the signature and were
  not probed.
- **The 1 ns cold start is slower and flatter:** `t_alive` 2.86-5.56 us at
  every corner, against the committed grid's 0.62-13.34 us (its slowest,
  `ff/-40C` at 13.34 us, starts in 3.08 us here — a difference between the
  ideal-R DUT and a PDK-device DUT that these runs do not isolate).

**The other ten members pass 150 of 150 units**, with the same readings as
the committed grid wherever the core is settled:

- Fast ramps (2 us, 200 ns, 1 ns): settled `V(nvref)` 1.2189-1.2344 V and
  `lockout` low at all 45 units, as committed.
- Stuck rails 2.0 V and 3.0 V: `lockout` at the rail (min 2.0000 /
  2.9997 V), `OUT` <= 20.7 uV, core alive — unchanged. 5.0 V: released
  (`lockout` max 3.1e-8 V), core alive.
- Brown-out: `OUT` <= 24.1 uV through the 1.5 V hold, re-ramp release
  3.954-4.145 V (graded >= 3.3 V; committed 3.815-3.967 V), core alive after.
- Dead-initialised core: **restarts take 7.1-17.5 us at 2.0 V and
  2.8-6.2 us at 5.0 V, against the committed grid's 0.35-1.01 and
  0.14-0.55 us** — an order of magnitude, the same `ndet` RC — and then meet
  the same settled grades at all 15 corners.

**Negative control:** the 1k variant with `XMKICK` deleted, dead-initialised
at 2.0 V, tt/27 C, through the same checks — **fails all three**:
`nvref_settled` 0.1157 V (< 1.1), `lockout_min` 2.5e-6 V (< 1.5), `out_max`
1.9998 V (> 0.5), `t_alive` not reached. The committed checks detect the
known-bad circuit on this DUT too.

## Reading

- **Gate 2 does not hold for the buildable flavour on the graded ramp.**
  The committed "15 of 15" was measured on a device this PDK build cannot
  make; the circuit it can make passes 9 of 15, with the `ss/-40C` release
  crossing above the 4.50 V low-line rail on that ramp (not evidence of a
  persistent lockout on a held rail; see the trip results). On the 200 us ramp it passes 15 of 15
  within 14 mV of the 2k rows, which is the issue's "lag, not placement"
  finding confirmed on the full grid.
- **Gate 3 does not hold for the buildable flavour at 20 us either.** On
  the trip grids' own ramp rate the output is released while the rail is
  below the 3.3 V floor. Of the 15 corners, eight assert only above 3.3 V,
  three (`ff`) assert late but below it (2.930-3.141 V), and four never
  assert on the rising edge.
  The committed gate-3 criterion's release grade does not see this when a
  later assert-release pair exists: it finds the first *falling* crossing
  and passes all 11 of those corners; the reported `assert_v` is what shows
  it.
  Whether a release that lasts a few microseconds of a 20 us power-up is the
  "persisting wrongful release" the plan grades is a question for whoever
  ratifies, not for this section; the readings are recorded either way.
- **The mechanism is consistent with the `ndet` RC and is not isolated.**
  `Rdet`'s modelled capacitance doubles with the flavour, the kicker acts
  when `ndet` rises, and the delay appears exactly where a ramp outruns that
  RC (20 us ramps, dead-init restarts) and vanishes where it does not
  (200 us, settled states). But the committed startup grid's DUT is the
  ideal-R candidate, so the PDK-device effect and the flavour's doubling
  are not separated, and no 2k startup grid exists to separate them.
- **What this does not change.** No ratified text, no trip window, no
  resistor value. Gate 1 (mismatch) remains the blocker to adoption as
  record 0025 records it. A later variant should start from the 1k netlist,
  and its startup must be judged on a ramp rate and with a release grade
  that see this.

## Reproduce

```bash
cd sim/uvlo-reference-study/klt
python3 gen_startup_requests.py   # regenerates the #1234 requests with the rest
replay_dir=$(mktemp -d)
klt sim --backend batch --wait-for-capacity 600 --max-in-flight 2 \
  --batch-set request-bandgap-pdk-r-1k-trip.json request-bandgap-pdk-r-1k-trip-slow.json \
  -o "$replay_dir/members" --format json > "$replay_dir/trip-ramp-rates.json"
klt sim --backend batch --wait-for-capacity 600 --max-in-flight 4 \
  --batch-set request-startup-pdk-r-1k-ramp-slow.json request-startup-pdk-r-1k-ramp-harness.json \
  request-startup-pdk-r-1k-ramp-fast.json request-startup-pdk-r-1k-ramp-vfast.json \
  request-startup-pdk-r-1k-ramp-1ns.json request-startup-pdk-r-1k-hold-2v0.json \
  request-startup-pdk-r-1k-hold-3v0.json request-startup-pdk-r-1k-hold-5v0.json \
  request-startup-pdk-r-1k-brownout.json request-startup-pdk-r-1k-deadinit-2v0.json \
  request-startup-pdk-r-1k-deadinit-5v0.json request-startup-pdk-r-1k-deadinit-2v0-nokick.json \
  -o "$replay_dir/startup" --format json > "$replay_dir/startup.json"
```

The committed envelopes were produced with klt `0.10.11.dev66+g31b075bdb681`
against runner `0.10.0` (`runner_compatibility: match`), ngspice `47`, PDK
`gf180mcuD` / `open_pdks f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`
(`models_lib_sha256 f6f4a96e…` — the same install the gate-2 and #1201
envelopes record), on `c7i.4xlarge` spot shards for 13 of the 14 jobs and a
`c6i.4xlarge` for the 1 ns member (12-88 s each). The 20 us trip deck is
`netlist_sha256 3e61f002…`, the 200 us one `3d00947b…`, the 20 us startup
deck `903589be…` and the 200 us startup deck `ee1a4096…`. No local ngspice
grid was run for the committed evidence: the one local run this section
cites is the `tt/125C` probe, and the two `.op` checks of the solved
lengths.

---

# Lockout response time (issue #1202)

Decision record 0001 Decision 5 ratifies a lockout response under 500 ns, from
the rail crossing the falling threshold to `OUT` reaching its low state. The
present UVLO meets it at 107-238 ns over the 15 corners
(`sim/uvlo-trip-verification/`). Neither candidate above had been measured on
it: every trip grid in this study ramps the rail at 20 us per edge, which
cannot show a response time. This section runs the sign-off response request
on the ideal-resistor candidate and on the PDK-resistor variant, with the
present UVLO re-run as the control. The outcome is recorded in decision record
`spec/decision-records/0030-uvlo-vbe-reference-response-time.md`.

**Result.** The ideal-resistor candidate passes at 15 of 15 corners, 58-161 ns,
faster than the present UVLO at every corner. The PDK-resistor variant passes
12 corners and **fails the three `ss` corners at 547-560 ns**. The divider tap
sets that delay, not the comparator bias: the tap alone takes 257-387 ns to
fall through the reference, 69-78 % of the response. Response time is
therefore recorded as a fifth condition on adoption. The 500 ns target is
unchanged.

## The request

`request-bandgap-response.json` and `request-bandgap-pdk-r-response.json` are
`sim/harness/klt_uvlo.py`'s `response()`, the builder the sign-off generator
emits `request-response.json` with, over a body that differs from the sign-off
`body-response.spice` in the DUT `.include` line and a four-line comment
header. The step (6.0 V to 1.8 V in 1 ns, starting at 500 ns), the load
(`rpu` 100k, `cload` 6 fF), the analysis (`tran 0.05n 2000n`), the 15 corners
and the graded row are the sign-off request's own: `response_s`, from
`VDD_DRV` falling through 3.6 V to `OUT` falling through 0.5 V, limit 500 ns.

The candidates' requests append five rows. They add `.meas` cards only; the
stimulus, options and timestep are untouched.

| Row | Measures | Limit |
|---|---|---|
| `start_lockout_max` | highest `lockout` over 0-500 ns, before the step | <= 1.5 V (graded) |
| `start_out_min` | lowest `OUT` over the same window | reported |
| `end_out_max` | highest `OUT` over the last 100 ns (1900-2000 ns) | <= 0.5 V (graded) |
| `end_lockout_min` | lowest `lockout` over the same window | reported |
| `tap_cross_s` | from the same 3.6 V trigger to the divider tap `ndiv` falling through the reference `nvref`, the comparator's two inputs crossing | reported |

The 1.5 V and 0.5 V levels are the harness's `LOCKOUT_LEVEL_V` and `OUT_LOW_V`
(`sim/harness/uvlo_levels.py`), the same literals the trip and startup
requests grade on.

## Result (15 corners)

`response_s` in ns, graded against 500 ns.

| Corner | Present UVLO (control) | Ideal-resistor candidate | PDK-resistor variant | PDK-resistor margin to 500 ns |
|---|---|---|---|---|
| `tt/-40C` | 165.0 | 92.0 | 430.9 | +69.1 |
| `tt/27C` | 154.6 | 90.8 | 435.7 | +64.3 |
| `tt/125C` | 141.2 | 88.3 | 441.5 | +58.5 |
| `ff/-40C` | 122.0 | 60.2 | 333.1 | +166.9 |
| `ff/27C` | 113.3 | 59.6 | 336.3 | +163.7 |
| `ff/125C` | 106.6 | 58.4 | 340.2 | +159.8 |
| `ss/-40C` | 237.7 | 161.5 | **546.8** | **-46.8 (FAIL)** |
| `ss/27C` | 225.4 | 156.8 | **553.6** | **-53.6 (FAIL)** |
| `ss/125C` | 206.1 | 147.0 | **559.7** | **-59.7 (FAIL)** |
| `fs/-40C` | 171.8 | 106.4 | 466.4 | +33.6 |
| `fs/27C` | 162.2 | 106.3 | 470.6 | +29.4 |
| `fs/125C` | 150.6 | 104.3 | 471.7 | +28.3 |
| `sf/-40C` | 161.6 | 87.0 | 413.6 | +86.4 |
| `sf/27C` | 150.7 | 84.1 | 417.8 | +82.2 |
| `sf/125C` | 136.7 | 80.0 | 425.1 | +74.9 |
| **range** | 106.6-237.7 | 58.4-161.5 | 333.1-559.7 | |

- **Control.** The present UVLO reproduces the committed sign-off envelope
  (`sim/uvlo-trip-verification/klt/envelopes/20261028-d7a2b69-klt-sim-uvlo-response.json`,
  107-238 ns). 14 of the 15 corners are identical to the last printed digit;
  `sf/-40C` differs in the eleventh significant digit (161.55421022 ns
  committed, 161.55421023 ns here). The committed envelope ran on ngspice 46
  and this one on ngspice 47, over the same staged netlist (SHA-256
  `3f76c8d9…`).
- **Start and end state.** Both candidates start released and end locked out
  at every corner. Before the step `lockout` stays below 37 nV and `OUT` above
  5.83 V (lowest at `ff/125C`); over the last 100 ns `OUT` stays below 22 uV
  and `lockout` above 1.79999 V. All 60 graded state rows pass, including at
  the three corners where the PDK-resistor variant's response row fails: those
  three are late lockouts, not missed ones.
- **Ideal-resistor candidate.** 0.49-0.71x the present UVLO's response at the
  same corner.
- **PDK-resistor variant.** 273-413 ns slower than the ideal-resistor
  candidate at the same corner. Its smallest passing margin is 28 ns
  (`fs/125C`).

## What sets the delay

`tap_cross_s` splits each response at the comparator's inputs: the time for
the divider tap to fall through the reference, and the remainder (comparator,
buffer, and `MPD` pulling `OUT` to 0.5 V). In ns:

| Corner | PDK-resistor: tap | PDK-resistor: remainder | Ideal-resistor: tap | Ideal-resistor: remainder |
|---|---|---|---|---|
| `tt/-40C` | 325.6 | 105.3 | 2.8 | 89.2 |
| `tt/27C` | 322.9 | 112.8 | 2.7 | 88.1 |
| `tt/125C` | 324.7 | 116.8 | 2.6 | 85.7 |
| `ff/-40C` | 259.3 | 73.8 | 2.4 | 57.8 |
| `ff/27C` | 257.0 | 79.3 | 2.4 | 57.2 |
| `ff/125C` | 258.6 | 81.7 | 2.3 | 56.1 |
| `ss/-40C` | 387.3 | 159.6 | 3.6 | 157.9 |
| `ss/27C` | 384.3 | 169.3 | 3.2 | 153.7 |
| `ss/125C` | 386.1 | 173.6 | 2.9 | 144.1 |
| `fs/-40C` | 326.2 | 140.1 | 2.4 | 104.0 |
| `fs/27C` | 323.5 | 147.1 | 2.4 | 103.9 |
| `fs/125C` | 325.9 | 145.9 | 2.3 | 102.0 |
| `sf/-40C` | 324.2 | 89.5 | 3.4 | 83.5 |
| `sf/27C` | 321.9 | 95.9 | 3.1 | 81.0 |
| `sf/125C` | 324.1 | 100.9 | 2.9 | 77.1 |
| **range** | 257.0-387.3 | 73.8-173.6 | 2.3-3.6 | 56.1-157.9 |

- **The tap is the delay.** In the PDK-resistor variant the tap takes
  257-387 ns, 69-78 % of the response. In the ideal-resistor candidate the
  same crossing takes 2.3-3.6 ns.
- **It follows the resistor section and little else.** 257-259 ns at `ff`
  (`res_ff`), 322-326 ns at `tt`, `fs` and `sf` (all three select
  `res_typical`), 384-387 ns at `ss` (`res_ss`): about -20 % and +20 %, the
  poly sheet spread. Across temperature and the MOS corners it moves by under
  5 ns.
- **The comparator bias is not the limit.** Everything after the tap crossing
  takes 74-174 ns in the PDK-resistor variant against 56-158 ns in the
  ideal-resistor candidate, 2-44 ns more at the same corner. The comparator
  tail is biased from the core's `nib` node in both netlists, and with that
  bias the ideal-resistor candidate is faster than the present UVLO at every
  corner.
- **Where the capacitance is.** The PDK model gives each poly resistor two
  `fox_sub` capacitors to its substrate terminal, one at each end, each for
  half the device's poly area at 8.85e-5 F/m2. On `ndiv` that is 109 fF from
  `R1`, 51 fF from `R2` and 1012 fF from `Rfb`: 1.17 pF on a divider source
  resistance `R1 || R2` of 306 kOhm, a time constant of about 0.36 us at
  `res_typical`. This is arithmetic on the model at the variant's
  `r_width=1u` geometry (24.0 mm for `Rfb`), not a separate measurement.

## Two single-corner probes (not fleet evidence)

Two local probes at the worst corner, `ss/125C` (`klt sim --backend local`,
one corner each, not committed), changed only the `XRfb` line of the
PDK-resistor variant:

| `Rfb` at `ss/125C` | `response_s` | `tap_cross_s` |
|---|---|---|
| one `ppolyf_u_2k_6p0`, `r_length=23951.412u` (the committed variant, fleet value) | 559.7 ns | 386.1 ns |
| ideal `Rfb uvlo_ok ndiv 50000k` | 206.8 ns | 59.2 ns |
| 32 series `ppolyf_u_2k_6p0` segments, `r_length=748.30105u` each (same total body length and total model capacitance) | 241.3 ns | 80.8 ns |

So the over-limit response comes from the feedback resistor's capacitance as
the model lumps it: half of the 2.0 pF of a 24 mm resistor sits directly on
the tap. Netlisted as a chain, most of that capacitance is behind the
resistor's own megaohms and the tap does not see it on this time scale. A
drawn 24 mm resistor is a chain of short units (the layout generator folds at
80 um), so the single-device netlist is probably the pessimistic one. That is
one corner per probe on one host. The 15-corner evidence above covers the
single-device netlist only, and a segmented variant has not been run on the
grid.

## Limits of this result

- Schematic only, `sw_stat_global=0` and `sw_stat_mismatch=0`, like every grid
  in this study. No layout and no extraction.
- `fs` and `sf` select `res_typical` and `bjt_typical` (the inherited #412
  corners block), so resistor spread is exercised at 9 of the 15 points.
- The PDK-resistor result holds for that variant's geometry and its
  one-device-per-resistor netlist. The model capacitance on the tap scales
  with drawn poly area; the gate-4 proposal's 0.42 um width would draw `Rfb`
  at about a fifth of the area measured here. That geometry is not measured.
- The ideal-resistor candidate's 58-161 ns has no resistor capacitance in it.
  It is a floor for an implementation of this candidate, not a prediction.

## Reading

Response time is a condition on adoption beside record 0024's four gates: the
netlist that is adopted, with its resistors as real devices in the form they
will be drawn, must pass the graded response request at all 15 corners. The
ideal-resistor pass does not discharge it, and the PDK-resistor variant as
netlisted for gate 2 does not meet it. The ratified target remains 500 ns
(record 0001, Decision 5). We re-attested T1 item 10 (repo hygiene) for the
edit to `sim/harness/README.md`. All sign-off items keep their previous grades.

## Reproduce (response time)

```bash
cd sim/uvlo-reference-study/klt
python3 gen_startup_requests.py        # regenerates the two response requests with the other twenty-one
klt sim --backend batch --hosts 3 --portable-paths \
  --report-out ../envelopes/<date>-<sha>-klt-sim-uvlo-bandgap-response.json \
  --format json request-bandgap-response.json
klt sim --backend batch --hosts 3 --portable-paths \
  --report-out ../envelopes/<date>-<sha>-klt-sim-uvlo-bandgap-pdk-r-response.json \
  --format json request-bandgap-pdk-r-response.json     # exits 3: the graded FAIL at ss
# control: the sign-off request, unchanged, on the present UVLO
cd ../../uvlo-trip-verification/klt
klt sim --backend batch --hosts 3 --portable-paths \
  --report-out ../../uvlo-reference-study/envelopes/<date>-<sha>-klt-sim-uvlo-baseline-response-control.json \
  --format json request-response.json
```

All three requests carry `batch.capacity_wait_s: 1800`, which the fleet
honoured as the capacity wait (`capacity_wait.source: request` in each
envelope; none of the nine jobs had to wait).

The committed envelopes were produced with klt `0.10.10.dev246+gee6e74a21e78`
against runner `0.10.0` (`runner_compatibility: match`), ngspice `47`, PDK
`gf180mcuD` / `open_pdks f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`
(`models_lib_sha256 f6f4a96e…`), on three `m6i.4xlarge` spot shards each. Job
ids under `environment.remote.fleet`: control `klt-sim-6f8fa684c3b7`,
`klt-sim-ccd19df77d31`, `klt-sim-47c35314de4d`; ideal-resistor candidate
`klt-sim-eaddf90a9f64`, `klt-sim-2f54c7257ee6`, `klt-sim-e71e22dbc340`;
PDK-resistor variant `klt-sim-fa75e081dc1f`, `klt-sim-e229a6d78204`,
`klt-sim-2692c1d39f4a`. Eight are `state=done exit_code=0`;
`klt-sim-e229a6d78204` is `state=failed exit_code=3`, which is the graded FAIL
of the three `ss` corners it carried, not a run error (0 errored corners).
Each envelope carries one `batch_ngspice_init_unverified` warning (the workers
report the requested `ngspice_init` contents but not that ngspice applied
them); the two candidates' envelopes also carry `dc_homotopy_recovery` info
diagnostics on 6 and 8 corners (the operating point was found by stepping),
and the control carries none.

---

# Study 4: loop-amplifier input-pair area (issue #1183)

Study 3 measured a per-corner trip sigma of 0.47-0.57 V on the PDK-resistor
candidate and decision record 0025 read it as about 15 mV of input-referred
loop-amplifier offset, to be brought to about 2.8 mV by a "larger input pair,
or chopping/auto-zero". This study tests the first of those directly: one
larger, matched input pair, nothing else changed, on the same ramp, model
sections, limits, draws and seeds as study 3. Evidence only — `design/`,
`layout/`, `verification/signoff/` and `spec/` are untouched, no ratified
bound moved, and adoption or a change to the signoff grade would need its own
decision.

**Result: negative — input-pair area is not the lever.** With the pair's
drawn area up 25x and its modelled offset sigma down 5.4x, the mismatch-off
circuit still passes 15 of 15 corners, and under the same 15,000 draws as
study 3 the per-corner trip sigma falls by about 2 % (falling 0.464-0.519 V
from 0.471-0.531 V; rising 0.497-0.556 V from 0.501-0.570 V). **All 15
corners still fail both ratified 3-sigma windows**, the worst rising mean +
3 sigma is 5.826 V, 1.33 V past the 4.50 V low-line floor, and 33 of 15,000
draws never release inside the 6 V ramp (30 before). The two campaigns are
the same draws on two circuits; draw by draw the falling trips differ by
71.5-76.4 mV (standard deviation, per corner). That difference is measured,
but it is not split by device here: attributing a share of the trip variance
to the pair would need the trip sensitivity to stay unchanged across the
geometry change, which these runs do not test. Which devices carry the
spread is not measured here; issue #1214 measures it.

## Variant

`uvlo_bandgap_ref_pdk_r_bigpair.spice` is `uvlo_bandgap_ref_pdk_r.spice` with
exactly two device lines changed — `XMAMP1` and `XMAMP2` — which
`sim/test_gen_requests.py` holds it to
(`test_the_enlarged_pair_experiment_differs_in_the_input_pair_alone`):

| | Study 3 (baseline) | This variant |
|---|---|---|
| `MAMP1`, `MAMP2` (`nfet_06v0`), W x L per device | 10 um x 2 um | **50 um x 10 um** |
| W/L | 5 | 5 (kept) |
| Drawn gate area per device | 20 um2 | 500 um2 (25x) |
| Drawn gate area, pair | 40 um2 | 1000 um2 — **960 um2 added** |
| Modelled `sigma(vth)` per device | 1.992 mV | 0.371 mV |
| Modelled sigma of the pair's `vth` difference | 2.818 mV | 0.525 mV (5.37x lower) |
| `Rsa`/`Rp`, `R1`/`R2`, every other device | — | unchanged |

The sigma rows are the deck's own formula, not a measurement: `fets_mm` draws
each `nfet_06v0` threshold from `agauss(0, 0.7071 * par_vth / sqrt((l - par_l)
* (w - par_w)), 1)` with `par_vth` = 11.55 mV um, `par_l` = 0.4 um, `par_w` =
-0.5 um, and no current-factor term (`par_k` = 0, DR-0017). The size was
chosen so the pair's own modelled sigma falls by the ratio record 0025's
guide asks of the whole input-referred offset (15 mV -> 2.8 mV is 5.36x):
the most the guide could ask of this pair alone. 50 um x 10 um is inside the
`nfet_06v0.0` model bin (l 0.7-50 um, w 0.3-100 um), so no bin boundary is
crossed. The 960 um2 is drawn gate only; diffusion, spacing and any guard
ring are not estimated. For scale, gate 4 above costs everything in the
candidate except the two megaohm resistors at about 4.9k um2.

## Nominal trip sweep (15 corners, mismatch off)

`envelopes/20261221-bbe0897-klt-sim-uvlo-bandgap-pdk-r-bigpair-trip.json`,
batch backend, 3 shards, all `done`/`exit 0`; `status: pass`, 15 passed, 0
failed, 0 errored. Study 3's gate-2 values sit beside it:

| Corner | Falling (V) | Rising (V) | Hysteresis (V) | 10u x 2u falling / rising (V) | Status |
|---|---|---|---|---|---|
| `tt/-40C` | 3.494 | 3.999 | 0.505 | 3.487 / 4.006 | pass |
| `tt/27C` | 3.495 | 4.009 | 0.514 | 3.489 / 4.012 | pass |
| `tt/125C` | 3.485 | 4.012 | 0.527 | 3.478 / 4.014 | pass |
| `ff/-40C` | 3.508 | 3.933 | 0.425 | 3.506 / 3.933 | pass |
| `ff/27C` | 3.508 | 3.939 | 0.431 | 3.506 / 3.939 | pass |
| `ff/125C` | 3.497 | 3.937 | 0.440 | 3.495 / 3.936 | pass |
| `ss/-40C` | 3.493 | **4.107** | 0.614 | 3.477 / 4.137 | pass |
| `ss/27C` | 3.499 | 4.099 | 0.600 | 3.484 / 4.111 | pass |
| `ss/125C` | 3.495 | 4.106 | 0.611 | 3.480 / 4.102 | pass |
| `fs/-40C` | 3.487 | 3.980 | 0.493 | 3.481 / 3.988 | pass |
| `fs/27C` | 3.487 | 3.989 | 0.502 | 3.481 / 3.995 | pass |
| `fs/125C` | 3.476 | 3.991 | 0.515 | 3.471 / 3.996 | pass |
| `sf/-40C` | 3.502 | 4.021 | 0.519 | 3.494 / 4.028 | pass |
| `sf/27C` | 3.504 | 4.031 | 0.527 | 3.497 / 4.032 | pass |
| `sf/125C` | 3.495 | 4.036 | 0.540 | 3.488 / 4.035 | pass |

- Falling in 3.3-3.9 V: **15 of 15**; rising in 3.6-4.2 V: **15 of 15**.
- Falling-trip spread 3.476-3.508 V (31 mV; baseline 3.471-3.506 V, 35 mV).
- Worst-case rising trip **4.107 V (`ss/-40C`)**: 0.393 V under the 4.50 V
  low-line floor and 0.093 V under the ratified 4.2 V ceiling (baseline
  4.137 V: 0.363 V and 0.063 V).
- Hysteresis 0.425-0.614 V (baseline 0.428-0.661 V).
- The largest move from the baseline is 30.5 mV (`ss/-40C` rising); falling
  trips move up by 2-16 mV. The variant has a different channel length and
  25x the gate capacitance on `nvref` and `nvb`; the shift is reported, not
  decomposed.

With mismatch off, enlarging the pair is harmless: the variant is a
15-of-15 circuit, as the baseline is.

## Seeded mismatch campaign (`klt yield-campaign`, batch backend)

Campaign spec `klt/campaign-bandgap-pdk-r-bigpair.json` is study 3's spec with
the `netlist` key changed and nothing else: `monte_carlo: {n: 1000, seed:
20261120, vary: "mismatch", seed_scope: "point", mismatch_scale: 1, k_sigma:
3, window_scope: "per_corner"}` over the same 15 corners, the same limits, and
`negative_control: {monte_carlo: {mismatch_scale: 2.5, seed: 20261121}}`.
Seeds are derived per point, so **all 15,000 samples carry the `mismatch_seed`
study 3's sample carried at the same corner and index**, and all 15,000
control samples carry the study-3 control's: the two studies are the same
draws on two circuits, and the comparison below is paired. Envelopes
`20261221-bbe0897-klt-sim-uvlo-bandgap-pdk-r-bigpair-mc.json` (nominal),
`...-bigpair-mc-control.json` (control) and
`20261221-bbe0897-klt-yield-uvlo-bandgap-pdk-r-bigpair-mc.json` (yield).

**Result: both windows still fail at every corner.** Per-corner statistics
from `measurements[].monte_carlo.by_corner[]`, with study 3's sigma beside
each:

| Corner | falling mean ± sigma (V) | falling 3-sigma interval | 10u x 2u falling sigma (V) | rising mean ± sigma (V) | rising 3-sigma interval | 10u x 2u rising sigma (V) |
|---|---|---|---|---|---|---|
| `tt/-40C` | 3.578 ± 0.503 | [2.068, 5.088] fail | 0.513 | 4.097 ± 0.546 | [2.460, 5.734] fail | 0.542 |
| `tt/27C` | 3.537 ± 0.496 | [2.049, 5.026] fail | 0.505 | 4.056 ± 0.532 | [2.461, 5.651] fail | 0.540 |
| `tt/125C` | 3.545 ± 0.502 | [2.038, 5.052] fail | 0.512 | 4.076 ± 0.532 | [2.479, 5.673] fail | 0.547 |
| `ff/-40C` | 3.565 ± 0.495 | [2.080, 5.049] fail | 0.503 | 3.988 ± 0.534 | [2.385, 5.592] fail | 0.537 |
| `ff/27C` | 3.547 ± 0.464 | [2.155, 4.938] fail | 0.471 | 3.976 ± 0.497 | [2.483, 5.468] fail | 0.501 |
| `ff/125C` | 3.546 ± 0.478 | [2.113, 4.978] fail | 0.489 | 3.982 ± 0.513 | [2.442, 5.521] fail | 0.518 |
| `ss/-40C` | 3.566 ± 0.503 | [2.055, 5.076] fail | 0.515 | 4.223 ± 0.534 | [2.620, **5.826**] fail | 0.534 |
| `ss/27C` | 3.548 ± 0.503 | [2.039, 5.057] fail | 0.511 | 4.186 ± 0.516 | [2.639, 5.733] fail | 0.521 |
| `ss/125C` | 3.555 ± 0.515 | [2.010, 5.100] fail | 0.524 | 4.183 ± 0.544 | [2.551, 5.816] fail | 0.570 |
| `fs/-40C` | 3.557 ± 0.486 | [2.097, 5.016] fail | 0.501 | 4.045 ± 0.556 | [2.379, 5.712] fail | 0.552 |
| `fs/27C` | 3.556 ± 0.498 | [2.061, 5.051] fail | 0.510 | 4.062 ± 0.538 | [2.447, 5.676] fail | 0.543 |
| `fs/125C` | 3.502 ± 0.469 | [2.095, 4.910] fail | 0.476 | 4.019 ± 0.497 | [2.527, 5.510] fail | 0.507 |
| `sf/-40C` | 3.574 ± 0.506 | [2.055, 5.093] fail | 0.520 | 4.111 ± 0.547 | [2.470, 5.752] fail | 0.547 |
| `sf/27C` | 3.556 ± 0.519 | [1.998, 5.113] fail | 0.531 | 4.091 ± 0.556 | [2.425, 5.758] fail | 0.553 |
| `sf/125C` | 3.511 ± 0.497 | [2.019, 5.004] fail | 0.509 | 4.049 ± 0.537 | [2.436, 5.661] fail | 0.557 |

- **All 15 corners fail both 3-sigma intervals** against 3.3-3.9 V falling
  and 3.6-4.2 V rising (`failing_corners` lists all 15 for both trip
  measurements). The narrowest falling interval is 2.78 V wide (`ff/27C`)
  against a 0.6 V window.
- **Sigma moved by about 2 %.** Falling 0.464-0.519 V against the baseline's
  0.471-0.531 V: 0.972-0.986 of it per corner, mean 0.980. Rising
  0.497-0.556 V against 0.501-0.570 V: 0.954-1.007, mean 0.989. Record 0025's
  guide needed about 5.4x.
- **That 2 % is resolved, because the draws are paired.** One corner's sigma
  from 1,000 independent draws is only good to about 2 %, but these are the
  same draws. Draw by draw, the falling trip of the variant differs from the
  baseline's by a per-corner standard deviation of 71.5-76.4 mV, with the
  paired falling trips correlated at 0.989 over all corners. Read as one
  deviate per device on a pair whose offset sigma fell by 2.293 mV (the two
  netlists declare the same devices in the same order), that is 31-33 mV of
  trip per millivolt of input-pair offset; study 3's hand figure is about
  35 mV per mV. **The 71.5-76.4 mV is the measurement; what follows is a
  first-order estimate, conditional on assumptions the shared seeds do not
  test**: that the geometry change leaves the trip's sensitivity to the pair
  and to every other mismatch source unchanged, and that the pair's deviates
  are the same draws in both campaigns. The nominal sweeps show the circuit
  response does change with mismatch off (at `ss/-40C` the rising trip moves
  from 4.137474 V to 4.106996 V); a constant shift drops out of a variance,
  but these runs do not show it stays constant as other devices vary. Under
  those assumptions the 10 um x 2 um pair's 2.818 mV would be worth 88-94 mV
  of falling-trip sigma, roughly 3 % of the baseline's variance, and the
  enlarged pair's 0.525 mV about 17 mV, roughly 0.1 %. That predicts a sigma
  ratio of 0.982-0.986 per corner against the 0.972-0.986 measured. The
  rising trips, never-released draws left out, give 28-38 mV per mV under
  the same assumptions. If the pair's deviates were instead independent
  between the two campaigns, the same differences would mean about 26 mV per
  mV. These figures are estimates, not a measured share of the variance.
- **Worst rising margin to 4.50 V: -1.326 V.** The largest rising mean +
  3 sigma is 5.826 V at `ss/-40C` (4.223 + 3 x 0.534), 1.326 V past the
  low-line floor. The baseline's largest on the same statistic is 5.879 V at
  `ss/125C` (study 3's text quotes 5.848 V at `ss/-40C`, the corner with the
  highest mean; its table has both). Counting draws instead of assuming a
  Gaussian tail: 2,983 of 15,000 (19.9 %) release above 4.50 V or not at all
  (baseline 3,061, 20.4 %); the worst corner is `ss/125C` at 267 of 1,000.
- **Draws without a crossing: 33 of 15,000** (baseline 30). Each has no
  `falling_trip_v` and is graded `error` with a `measurement` diagnostic
  ("the target was never reached inside the analysis window"), counted, not
  dropped. Per corner: `ss/-40C` 8, `fs/-40C` 6, `sf/-40C` 3; two each at
  `tt/-40C`, `ff/125C`, `ss/27C`, `ss/125C`, `sf/27C`, `sf/125C`; one each at
  `tt/27C`, `ff/-40C`, `ff/27C`, `fs/27C`; none at `tt/125C`, `fs/125C`. All
  33 are the same event: the lockout never releases inside the 6 V ramp. No
  draw lacks a `rising_trip_v`, but for these 33 the value reported
  (1.477-1.493 V) is the still-asserted lockout node following the supply
  back down through the 1.5 V measurement level, not a release. The rising
  statistics above are the envelope's and include those values, as study 3's
  include its 30; leaving them out moves the largest rising mean + 3 sigma to
  5.782 V (`ss/125C`). Two further draws release above 5.99 V.
- **Pooled yield against the ratified windows:** falling **44.2 %**
  (Clopper-Pearson 95 % CI 43.4-45.0 %; baseline 43.1 %), rising **45.9 %**
  (CI 45.1-46.7 %; baseline 45.4 %). Falling is 6,617 of the 14,967 draws
  with a value (44.1 % of all 15,000); rising is 6,883 of 15,000. Both
  windows at once: 4,448 of 15,000 (29.7 %; baseline 4,222, 28.1 %), the
  envelope's `passed` count. `sigma_to_spec` is 0.50 falling / 0.23 rising
  (baseline 0.48 / 0.22). `sample_size.verdict` is `sufficient` on both
  (required n 9,475 and 9,539 at a 0.01 half-width). The yield report rejects
  normality on both (Anderson-Darling) and says to prefer the empirical
  figures, as study 3's did.
- The distribution is still off-centre: pooled means sit 55 mV (falling) and
  64 mV (rising) above the mismatch-off values.
- `hysteresis_v` is measured and skipped by `klt yield` for the reason given
  in study 3: no ratified limits.

### Controls (both recorded)

- **Determinism control** (`mismatch_scale: 0`, n=4 per corner, seed
  20261122 — `envelopes/20261221-bbe0897-klt-sim-uvlo-bandgap-pdk-r-bigpair-trip-mc0.json`):
  `status: pass`, 60 of 60. Per-corner sigma is **exactly 0.0** on every
  measurement at all 15 corners, and each per-corner mean reproduces the
  nominal sweep to all ten printed digits (`tt/27C` falling 3.4946278711,
  `ss/-40C` rising 4.1069964135 in both envelopes).
  `environment.monte_carlo.mismatch_scale` echoes `0.0` with `mismatch_param:
  sw_stat_mismatch`; the envelope's `mc_no_spread` warning is this control
  reporting itself.
- **Known-bad negative control** (`mismatch_scale: 2.5`, independently
  seeded 20261121; no control sample shares a seed with the nominal sample at
  its corner and index): **detected** on both windows
  (`negative_control.verdict: detected`). Control yield 21.5 % (CI
  20.8-22.2 %) falling and 22.1 % (CI 21.4-22.8 %) rising against the
  nominal's 44.2 % and 45.9 %; the intervals do not overlap. Its falling
  figure is over the 12,993 control draws with a value (18.6 % of all
  15,000); of the 2,007 without one (13.4 %), 1,997 never release and 10
  release but do not relock before the ramp ends. Pooled sigma goes 0.496 ->
  0.867 V falling and 0.537 -> 1.168 V rising: less than 2.5x because the
  extreme draws leave the ramp instead of producing values.

### What the campaign did and did not perturb

`environment.monte_carlo.family_mismatch` in the nominal envelope, built from
the netlist's whole include closure (`family_mismatch_scan.not_scanned` is
empty):

- `mosfet` — `active: true`. Every `*_06v0` MOS is perturbed per instance.
  `nfet_06v0` carries threshold mismatch only (`par_k` = 0). `pfet_06v0`
  carries threshold mismatch **and a current-factor term** (`par_k` =
  0.00517, DR-0017's table), so the leg mirror, the amp load and the
  comparator load vary in both. Study 3's sentence that both flavours are
  threshold-only is right for the n-channel devices alone.
- `bipolar` — `active: true`. The `pnp_05p00x05p00` pair is perturbed per
  instance.
- `resistor` — **`active: false`**. `mis_r` is hardcoded to 0 and the Pelgrom
  sigma ships commented out (klayout-tools #355). No resistor mismatch was
  sampled.
- `capacitor` — **`active: false`**. The MIM models reference only global
  terms (klayout-tools #2898). `XCC` saw only its `mimcap_*` corner.

So the campaign covers MOS and BJT mismatch and **does not cover resistor or
MIM mismatch**. `Rsa`/`Rsb`, `Rsa`/`Rp` (the PTAT gain) and `R1`/`R2` (the
divider gain) are matched ratios with no mismatch term in the deck. None of
that is in any number above, and adding it can only widen the spread.
`fs`/`sf` also still select `bjt_typical`, so BJT process spread is
exercised at 9 of the 15 points (study 2, unchanged).

## Reading

**The sizing question is answered: no.** Twenty-five times the input-pair
area, sized to give the pair the whole 5.4x reduction record 0025's guide
asks for, leaves both ratified windows failing at all 15 corners with the
trip sigma 2 % lower. The sizing result stands on those runs alone. As a
first-order estimate only, conditional on the sensitivity assumptions in
the results above, the pair's share of the trip variance was small.

**For the choice between further sizing and offset cancellation, this says
where the spread is not.** Record 0025 read the trip sigma as about 15 mV of
input-referred loop-amplifier offset, to be brought to about 2.8 mV. The
input pair's own modelled offset sigma was 2.8 mV before this change and is
0.5 mV after it, and the trip sigma moved 2 %. This experiment does not
bound what cancelling the input pair's offset could remove: that would need
the trip sensitivity to be unchanged by the geometry change, which it does
not test. Chopping or auto-zeroing would also cancel the amplifier's mirror
load, and this experiment does not measure that pair's share or any other
device's: it changed one pair. Issue #1214 measures the trip sigma per
device, and that measurement, not this one, says where a design iteration
has to act. No chopped or auto-zeroed amplifier is simulated here.

What this study does not do:

- It moves no ratified window and proposes no adoption. The candidate still
  fails DR-0024's gate 1, essentially as it did before.
- It changes no signoff grade and no file under `spec/`. Record 0025's
  measured result stands and is reproduced; whether its pointer at the loop
  amplifier should be amended is a separate decision.
- It does not attribute the remaining spread to devices, and it does not
  measure resistor or MIM mismatch (not modelled) or layout effects.

## Reproduce

```bash
cd sim/uvlo-reference-study/klt
python3 gen_startup_requests.py   # regenerates the two #1183 requests with the other twenty
# nominal 15-corner sweep of the enlarged-pair variant
klt sim --backend batch --hosts 3 --wait-for-capacity 600 \
  --report-out ../envelopes/<date>-<sha>-klt-sim-uvlo-bandgap-pdk-r-bigpair-trip.json \
  --format json request-bandgap-pdk-r-bigpair-trip.json
# determinism control (mismatch_scale 0)
klt sim --backend batch --hosts 1 --wait-for-capacity 600 \
  --report-out ../envelopes/<date>-<sha>-klt-sim-uvlo-bandgap-pdk-r-bigpair-trip-mc0.json \
  --format json request-bandgap-pdk-r-bigpair-trip-mc0.json
# seeded mismatch campaign + 2.5x control + yield analysis; the capacity
# wait is `batch.capacity_wait_s` in the spec. Needs the klt_yield_native
# extension, hence the throwaway uvx environment.
uvx --from "klayout-tools[yield]" klt yield-campaign -o .klt/yield-campaign-bigpair \
  --backend batch --hosts 4 --format json campaign-bandgap-pdk-r-bigpair.json \
  > ../envelopes/<date>-<sha>-klt-yield-uvlo-bandgap-pdk-r-bigpair-mc.json
# then copy .klt/yield-campaign-bigpair/sample-set.json and control/sample-set.json
# to ../envelopes/ as ...-bigpair-mc.json and ...-bigpair-mc-control.json
```

The nominal sweep and the determinism control were produced with
klt `0.10.10.dev239+gd9d962590e15` against runner `0.10.0`
(`runner_compatibility: match`), ngspice `47`, PDK `gf180mcuD` / `open_pdks
f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7` (`models_lib_sha256 f6f4a96e…`):
three `m6i.4xlarge` batch-fleet shards for the sweep and one job for the
control, all `done`/`exit 0`. The campaign and its control were dispatched
by `klt yield-campaign` from released klt `0.10.9` against the same runner,
four shards each (`m7i.4xlarge` and `c6i.4xlarge`; `c7i.4xlarge`), each
campaign's 15,000 units done in under five minutes. Those shards report
`failed`/`exit 4`: the units-failed exit
code of a campaign whose windows fail and whose never-released draws are
graded `error`, not an infrastructure fault. Every unit is in the committed
sample sets.

Three things about those envelopes a reader should know:

- **The campaign client ran under a launcher that memoizes one lookup.**
  `klt sim` resolves the PDK once per Monte Carlo sample per model section
  while it prepares a request (klayout-tools #10187). Unmodified, the client
  spent 28 CPU-minutes (58 minutes of wall time on a shared host) preparing
  the 15,000-sample request and had not submitted it when it was stopped.
  The committed campaign was therefore started with `uvx --from
  "klayout-tools[yield]" python <launcher> yield-campaign ...`, where the
  launcher replaces `klayout_tools.pdk.find_pdk` with a per-process cache
  keyed on its arguments and `$PDK`/`$PDK_ROOT` and then calls the unmodified
  `klt` entry point; nothing on disk was changed. Two checks that it changes
  nothing else: a 60-sample dry run of this request (`n: 4`) prints
  byte-identical output (including every sample's seeds) with and without
  it, and all 30,000 committed seeds equal study 3's, which an unpatched klt
  `0.9.2` dispatched. The plain command above gives the same sample set, after a
  client preparation that was not seen to finish in 58 minutes here.
- **The yield report's `campaign` block holds absolute paths** of the
  worktree it was run in, because the command was given absolute paths. The
  spec is `klt/campaign-bandgap-pdk-r-bigpair.json`; the two sample sets it
  names are the two committed `-mc` envelopes, byte for byte.
- **Every envelope carries `batch_ngspice_init_unverified`**: the runner does
  not confirm that `options.ngspice_init` (`set measureprec=10`, `set
  numdgt=10`) was applied. The ten-digit values in every envelope, and the
  determinism control's ten-digit agreement with the nominal sweep, show
  that it was.

`seed_scope: "point"` makes the draws split-stable, so re-running the
committed spec reproduces the same sample set under klt's SHA-256 seed
contract.
