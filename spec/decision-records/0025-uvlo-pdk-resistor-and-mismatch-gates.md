# 0025: UVLO `Vbe`/`dVbe` reference — PDK-resistor gate passes, local-mismatch gate fails

- **Status**: proposed
- **Date**: 2026-11-20
- **Decided by**: Builder agent, issue #555 (draft — **awaiting operator ratification**)
- **Extends**: decision record 0024 (UVLO `Vbe`/`dVbe` reference, measured),
  which adopted nothing and named four adoption gates. This record measures
  gate 2 (PDK resistors, `res_*` sections live) and gate 1 (local-mismatch
  Monte Carlo combined with the corners). **Does not reopen or amend** 0001,
  0018, 0023 or 0024, **does not close 0018 Finding 2**, does not declare T1
  item 5 met, and **changes no bound** in `spec/gate-driver.md` or decision
  record 0001. Gates 3 (startup signoff) and 4 (layout cost) belong to #556.

**Pre-ratification finding (2026-12-21, #1214).** The per-device budget
attributes 94.8–96.2% of the linear MOS trip variance to core mirror
`MP1`/`MP2`. The 15 mV inferred below is an equivalent input offset.
Before ratification, revise the attribution and amplifier-only sizing
recommendation in Decision and Consequences. The installed 6 V PMOS also
has current-factor mismatch (`par_k = 0.00517`). [Study evidence and
per-corner budgets](../../sim/uvlo-reference-study/README.md#per-device-trip-mismatch-budget-1214).

**Pre-ratification finding (2026-12-22, #1234) — gate 2 restated on the
buildable flavour.** The gate-2 table below draws `Rdet` and `Rfb` in
`ppolyf_u_2k_6p0`, which the installed gf180mcuD build cannot make: its
LVS runner binds every named variant to `poly_res=1k`, as 0014 quotes for
this variant's MiM option. Re-measured with both resistors in
`ppolyf_u_1k_6p0` at the same 20 MOhm and 50 MOhm (`r_length` 19444.153u
and 48610.635u at 1u), same requests, same ratified windows:

- **On the graded 20 us ramp gate 2 is not satisfied: 9 of 15.** The
  falling trip passes 15 of 15 (3.358–3.429 V). The rising trip fails at
  six corners: `ss/-40C` releases at **4.623 V**, 0.423 V above the 4.2 V
  ceiling and 0.123 V above the 4.50 V low-line rail; `sf/-40C` at 4.265 V;
  and at `tt/125C`, `ss/27C`, `ss/125C` and `sf/125C` `lockout` never
  asserts on the ramp at all (record 0026's gate-3 note).
- **On the 200 us ramp it is satisfied: 15 of 15**, within 14 mV of the 2k
  rows on every trip (falling 3.647–3.700 V, rising 3.783–3.891 V), so the
  static placement the "15 of 15" above describes survives the flavour and
  the 20 us failure is lag.
- Gate 1 is unchanged: the mismatch campaign ran on the 2k device and was
  not re-run.

Before ratification, "Gate 2 (PDK resistors): satisfied" below must be read
as a statement about a device this build does not have; the 1k rows are the
ones a design iteration starts from. [Study evidence and per-corner
tables](../../sim/uvlo-reference-study/README.md#the-buildable-1k-high-sheet-flavour-issue-1234).

**Pre-ratification correction (2026-12-22, #1263).** Three statements in
Decision below are restated against the committed study-3 envelopes, which
the study's own text had misquoted: the gate-2 `ss/-40C` rising trip is
4.137 V (4.1374740381 V; 0.063 V under the 4.2 V ceiling); the worst rising
mean + 3 sigma is 5.879 V at `ss/125C`, with 5.848 V at `ss/-40C` the cold
corner's own bound; and `pfet_06v0` carries current-factor mismatch
(`par_k = 0.00517`). No bound or verdict changes. [Study-3
correction](../../sim/uvlo-reference-study/README.md#study-3-correction-2026-12-22-issue-1263).

**Pre-ratification correction (2026-12-22, #1290).** One statement in
Decision below is restated against the committed study-3 Monte Carlo
envelope, which gives a direct count: at `ss/-40C`, 253 of 1,000 rising
trips fall above the 4.50 V low-line floor (25.3 %), about a quarter of
units, not "roughly a third". No bound or verdict changes. [Study-3
correction](../../sim/uvlo-reference-study/README.md#study-3-correction-2026-12-22-issue-1290).

## Context

DR-0024's Consequences section says: "The next UVLO work is a
mismatch/Monte Carlo run on this candidate, not another topology search." Its
gate 1 rationale: the loop amplifier's input-pair offset is multiplied by
`Rsa/Rp = 10.19` into `Vref`, so ~10 mV of offset is ~8 % of the trip point —
"the measurement most likely to overturn the result above." Its gate 2
rationale: both candidates and `design/netlist/uvlo.spice` use ideal `R`
elements, so resistor process spread was never exercised and the PTAT gain is
a resistor ratio. Issue #555 measures both gates on the same harness, ramp,
corner grid and ratified bounds as 0018/0023/0024. Evidence:
`sim/uvlo-reference-study/` (candidate variant `uvlo_bandgap_ref_pdk_r.spice`,
the `klt sim`/`klt yield-campaign` requests, five committed envelopes under
`envelopes/`, and a study-3 README section with the per-corner tables and the
stated model coverage).

## Decision

**No design change is adopted by this record.** It records one satisfied gate
and one failed gate, and the numbers that a design iteration must answer to.
A failing gate is the valid outcome of #555; the response it points to is a
design iteration, never a wider trip window.

**Gate 2 (PDK resistors): satisfied.** With all seven ideal `R` elements
replaced by PDK poly devices (`ppolyf_u` for `Rsa`/`Rsb`/`Rp`/`R1`/`R2`;
`ppolyf_u_2k_6p0` — the 6.0 V-area high-sheet-rho flavor — for the
impractically large `Rdet` 20 MOhm and `Rfb` 50 MOhm) and the `res_*` corner
sections live for the first time:

- **15 of 15** corners pass both ratified windows; 0 fail, 0 error.
- Falling-trip spread **3.471-3.506 V (35 mV)** — tighter than 0024's
  nominal 91 mV; the load-bearing ratios (`Rsa/Rp`, `R1/R2`) track in one
  device flavor, and the absolute value shifts `Vbe` only logarithmically.
- Worst-case rising trip **4.137 V (`ss/-40C`)** against the 4.50 V low-line
  floor: **clears it** by 0.363 V (0024: 0.512 V). Margin to the 4.2 V
  ceiling narrows to 0.063 V at that corner (4.1374740381 V in the envelope).
- Hysteresis 0.428-0.661 V (0024: 0.284-0.348 V): the devices' own
  temperature coefficients and modelled `fox_sub` parasitics against the
  20 us ramp. The 0024 "not a static property" caveat applies a fortiori.

**Gate 1 (local mismatch): NOT satisfied.** `klt yield-campaign` on the batch
backend, `n = 1000` per corner x 15 corners (15,000 samples, seed 20261120,
`seed_scope: "point"`, `sw_stat_global = 0`, `mismatch_scale: 1`,
`window_scope: "per_corner"` with `k_sigma: 3`), plus a detected known-bad
control (`mismatch_scale: 2.5`, independently seeded) and an exact determinism
control (`mismatch_scale: 0`: per-corner sigma exactly 0, means reproduce the
gate-2 nominals to ten digits):

- Per-corner trip sigma is **0.471-0.570 V**; the 3-sigma windows **fail all
  15 corners on both windows**. Pooled yield against the ratified windows:
  **falling 43.1 %** (95 % CI 42.3-43.9), **rising 45.4 %** (CI 44.6-46.2);
  `sigma_to_spec` 0.48 / 0.22. `sample_size.verdict: sufficient` on both.
  The empirical yields are conditional on value-producing draws — `klt
  yield` excludes errored samples from the denominator (falling n=14,970
  nominal / 12,981 control of 15,000; unconditional over the whole draw,
  43.0 % / 18.2 % — the control is detected under either convention).
- **Worst-case rising trip including mismatch at 3 sigma: 5.879 V
  (`ss/125C`, mean 4.168 + 3 x 0.570)** — 1.379 V past the 4.50 V floor. At
  `ss/-40C`, the corner with the highest mean, the same bound is 5.848 V
  (mean 4.245 + 3 x 0.534), 1.35 V past the floor; even at mean + 1 sigma
  (4.779 V) that corner exceeds the floor, i.e. 253 of 1,000 units (25.3 %)
  there stay locked out at the legitimate low-line rail: 0018 Finding 2's
  failure mode, resurrected by mismatch. Sample extremes 1.477-5.999 V;
  the 6 V ramp ceiling clips the worst draws (30 nominal / 2,019 control
  samples errored and are counted as errored, not dropped).
- Model coverage, quoting the envelope's `family_mismatch`: MOS and BJT
  (`fets_mm`, `bjt_mc`) `active: true` — per DR-0017, `nfet_06v0` carries
  threshold mismatch only (`par_k = 0`) while `pfet_06v0` carries threshold
  and current-factor mismatch (`par_k = 0.00517`, so `mulu0` varies per
  instance); resistors and MIM capacitors
  `active: false` (the hooks ship disabled in the vendored deck,
  klayout-tools #355 / #2898). **Unmeasured residual:** `Rsa`/`Rp` and
  `R1`/`R2` ratio matching cannot be exercised on this PDK, and adding it can
  only widen the spread — gate 1 is not satisfied, and not even on its full
  input space.

Referred back through the loop, ~0.51-0.54 V of trip sigma is ~**15 mV** of
input-referred loop-amplifier offset (1 mV of offset is ~35 mV of trip at
`Rsa/Rp` = 10.19 and divider gain 0.319) — 0024's flagged amplification,
measured rather than estimated. Of 0024's two named follow-ups, the numbers
point primarily at **offset cancellation in the loop amplifier**: to hold a
3-sigma window inside the 0.30 V falling half-window at today's ratio needs
input-referred sigma <= ~2.8 mV (a ~5x reduction — larger input pair, or
chopping/auto-zero), whereas lowering `Rsa/Rp` to ~2 alone — giving up the
zero-TC ratio — still leaves ~0.41 V of 3-sigma window and fails. The
response to this record is that design iteration, scoped in a new issue; the
ratified trip windows do not move.

## Alternatives considered

- **Adopt the PDK-resistor variant on gate 2's strength** — rejected: gate 1
  fails by more than a factor of 10 in sigma-to-spec; 0024 conditions
  adoption on all four gates.
- **Widen the ratified trip windows to admit the mismatch spread** — rejected:
  the windows are ratified in `spec/gate-driver.md` and agents do not relax
  the ratified spec to make results pass (CLAUDE.md); the 4.50 V low-line
  floor is a system requirement.
- **Treat the failing campaign as a tool/PDK artifact** — rejected: the
  determinism control reproduces the nominal exactly with mismatch off, the
  independently seeded 2.5x control is detected with its sigma scaled up, and
  the sigma magnitude is consistent with 0024's own offset-amplification
  estimate.
- **Re-run as another topology search** — rejected: 0024's Consequences
  explicitly redirect to this measurement, and gate 2 shows the mechanism is
  not the problem; the offset multiplication is.

## Consequences

- The #457 candidate **cannot be adopted as sized**. Any future UVLO
  reference proposal must either cancel the loop amplifier's offset or
  re-architect the ratio, and must re-run this same campaign (spec, controls
  and all) — `klt/campaign-bandgap-pdk-r.json` is the reusable pattern.
- 0018 Finding 2 and T1 item 5 **remain open**; nothing in `design/`,
  `layout/`, `verification/signoff/` or `spec/gate-driver.md` changes, and
  `tier-report.json` is not regenerated.
- Gate 2's positive result stands on its own: `ppolyf_u` ratio tracking is
  now measured on this block (35 mV falling-trip spread with `res_*` live),
  and `pnp_05p00x05p00` plus the 6.0 V-area `ppolyf_u_2k_6p0` are now
  exercised devices for future 5 V-rail blocks on this PDK.
- Harness gaps remain recorded, none blocking: gf180mcu resistors/MIM caps
  have no local-mismatch model (klayout-tools #355, #2898), `fs`/`sf` select
  `bjt_typical` (BJT process spread at 9 of 15 points), and the trip
  measurement's hysteresis is ramp-rate-dependent. The measured resistor
  geometry is a schematic-level choice; its layout cost is gate 4 (#556).
- The gate-1 campaign demonstrates the repo can now run seeded, controlled
  Monte Carlo through `klt` on the batch backend (yield-native via
  `klayout-tools[yield]`), replacing the hand-rolled `sim/*-mismatch`
  scripts for future campaigns.
