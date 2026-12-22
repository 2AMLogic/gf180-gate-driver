# sim/ — evidence record format

This directory holds simulation testbenches and their results. Results are
**append-only evidence**: once a record is written, it is never edited or
deleted. A re-run — even one that corrects a mistake — mints a new record
with a new ID; a correction references the record it supersedes rather than
overwriting it in place.

This convention exists because `CLAUDE.md` commits this repo to two rules that
need a concrete schema to be enforceable:

- **Verification is the product.** No claim without a testbench. Every
  recorded result carries the full PVT corner matrix (−40/27/125 °C, ±10 %
  on every supply rail, process corners) unless the record explicitly states
  why a subset was used.
- **`sim/` is append-only evidence.** Re-runs get new records; records are
  never edited or deleted.

This file is ported from `2AMLogic/gf180-bandgap`'s `sim/README.md` (per
`CLAUDE.md`: "Harness bootstrap: copy the sim-harness pattern from
2AMLogic/gf180-bandgap rather than reinventing it") and adapted for this
repo's **two-rail** design. **This file is the authoritative convention.**
The corner runner that produces records in this format — how to run it, how
to write a testbench, PDK resolution, corner definitions — is documented in
[`sim/harness/README.md`](harness/README.md). If the harness and this
document ever disagree, this document wins and the harness is the thing that
gets fixed.

## Decision record: the two-rail `<corner-id>` grammar

`2AMLogic/gf180-bandgap` is single-supply, so its `<corner-id>` carries one
bare `<volts>v` (or `<node><volts>v` for a testbench that names an extra
swept node, e.g. that repo's resistor-characterization `nwell2p97v`). This
design has two independent rails that must both appear on every point:
the 3.3 V logic rail (±10 % → 2.97/3.30/3.63 V) and the 5 V drive rail
(±10 % → 4.50/5.00/5.50 V, per spec §3 and DRM 14.1.2).

| | |
|---|---|
| Options considered | (a) extend the existing `<node><volts>v` form to two named tokens; (b) full-factorial cross product of both rails' tolerance points (9 supply points instead of 3); (c) tie both rails together at the same relative offset (3 points, like the single-rail convention) |
| Trade-offs | (a) vs. leaving supply unnamed: gf180-bandgap already establishes a "name the node when there is more than one thing that could be `<volts>v`" convention (`nwell2p97v`, from that repo's resistor device-characterization script) — reusing it rather than inventing new punctuation keeps one grammar across both repos. (b) vs. (c): a full 3×3 cross product records the two rails moving independently (worst-case skew between them), but triples the point count of every corner/temperature combination CLAUDE.md's PVT matrix already commits to, and spec §3's own phrasing treats "±10% supply" as one axis, not two. (c) preserves the existing axis-count contract (temp × supply × process, same shape as the single-rail harness) while still recording the exact two-rail pair present at each point. |
| Chosen | (a) + (c): `<corner-id> ::= <process>_<temp>c_<rail1><v1>v-<rail2><v2>v[-...]`, e.g. `tt_27c_vlogic3p30v-vdrv5p00v`, with the decimal point rendered as `p` per the existing `nwell2p97v` precedent so the whole supply field stays one underscore-free token. The rails are swept **together**: point 0 is every rail at its low tolerance bound, point 1 is every rail at nominal, point 2 is every rail at its high bound — see `sim/harness/corners.py`'s `tied_supply_grid`. |
| Rationale | Keeps the mandated PVT matrix's size identical to the single-rail convention (no silent widening, per `CLAUDE.md`/this file's append-only-adjacent "don't narrow or widen the axis" spirit) while making the two-rail voltage pair explicit and hand-checkable in every corner-id and log filename. A rail's independent-sweep / stretch-voltage needs (e.g. the 5 V rail's 6 V stretch target from spec §3) are supported as an explicit, opt-in extra composite point (`stretch_points`, `"stretch": true` in a manifest) rather than folded into the default matrix, so a reader can tell "the mandated matrix" from "an extra point this testbench chose to also record" at a glance. |

This decision is implemented in [`sim/harness/corners.py`](harness/corners.py)
(`Rail`, `tied_supply_grid`, `PvtPoint.corner_id`) and enforced in
[`sim/harness/evidence_lint.py`](harness/evidence_lint.py) (`parse_corner_id`,
`_SUPPLY_RE`).

## Directory / naming convention

Each testbench topic gets its own experiment directory (this is the **legacy**
committed-bytes layout; new runs are manifest-backed, see "Stored evidence"):

```
sim/
  <experiment-slug>/                 # e.g. smoke-mv-inverter, output-stage-drive, level-shifter-vgs
    testbench/                       # testbench netlist(s) / xschem export used
    netlist-snapshots/
      <record-id>.spice              # frozen DUT netlist used for this record
    corners/
      <record-id>/
        <corner-id>.log              # raw ngspice output per PVT point
                                      # e.g. ss_-40c_vlogic2p97v-vdrv4p50v.log
    records/
      <record-id>.md                 # append-only summary record
```

- **`<experiment-slug>`** — short, descriptive, kebab-case name for what is
  being verified (`smoke-mv-inverter`, `output-stage-drive`,
  `level-shifter-vgs`, ...). One directory per distinct claim being tested,
  not per run.
- **`<record-id>`** — unique and traceable:
  `<YYYYMMDD>-<HHMMSS>-<short-git-sha>` (e.g. `20260808-153000-1a7ef75`).
  Re-runs simply mint a new `<record-id>`; nothing under `records/` is ever
  edited in place. The same `<record-id>` ties together the netlist snapshot,
  the raw per-corner logs, and the summary record for one run.
- **`<corner-id>`** — `<process-corner>_<temp>c_<supply>`, where `<supply>`
  is one or more `<rail><volts>v` tokens joined by `-` (one per rail declared
  on the testbench; this repo's default two rails are `vlogic` and `vdrv`),
  decimal point rendered as `p`: e.g.
  `ss_-40c_vlogic2p97v-vdrv4p50v.log`, `tt_27c_vlogic3p30v-vdrv5p00v.log`,
  `ff_125c_vlogic3p63v-vdrv5p50v.log`. See the decision record above. A
  device-level testbench that drives its DUT from an ideal source with no
  swept rail at all may use the literal `nosupply` in place of the supply
  field (inherited from gf180-bandgap's device-characterization scripts;
  the record's Corner matrix run field must say why).
- **`testbench/`** is not versioned per record — it holds the current
  testbench netlist(s)/xschem export(s) used to generate records. If the
  testbench itself changes in a way that could affect comparability across
  records, note that in the new record's summary (e.g. under Claim or a
  free-text note).

## Summary record format

Each run produces one `records/<record-id>.md` file with the following
fields:

- **Record ID** — the `<record-id>` for this run (matches the filename and
  the corresponding `netlist-snapshots/` / `corners/` subdirectory).
- **Claim** — which spec parameter/line this record substantiates (reference
  the ratified spec, e.g. `spec/gate-driver.md#<anchor>`).
- **Netlist provenance** — `schematic` (`design/...`) or `extracted`
  (post-layout, `layout/...`). Required so post-layout re-runs are
  distinguishable from the original schematic-level record.
- **Corner matrix run** — explicit list of (process corner, temperature,
  vlogic, vdrv) points actually executed. Must be the full PVT matrix from
  `CLAUDE.md` (−40/27/125 °C, ±10 % on every rail, process corners) unless the
  record states why a subset was used.
- **Statistical convention** (when applicable, e.g. Monte Carlo mismatch
  analysis) — N samples and sigma level reported. Used for distribution
  claims that are not a per-corner pass/fail.
- **Result** — per-corner pass/fail, plus an overall pass/fail against the
  ratified spec value. Where the spec states two tiers for a parameter, each
  point is judged against the tier that applies *at that point* — see
  [Two-tier (nominal / stretch) checks](#two-tier-nominal--stretch-checks)
  below.
- **Links** — paths to the testbench file(s), the frozen netlist snapshot,
  and the raw per-corner logs used to produce this record.
- **Timestamp / author** — when the record was created and who (human or
  agent) created it.
- **Supersedes** (optional) — the prior `<record-id>` this record supersedes,
  for corrections or for a post-layout extracted re-run that reports a
  schematic-vs-extracted delta against the schematic-level record.

## Two-tier (nominal / stretch) checks

`spec/gate-driver.md` §3 states two bounds for several parameters — a
**Target** and a **Stretch** target (peak source/sink current ≥ 0.5 A / 1 A;
propagation delay < 50 ns / < 25 ns) — and the stretch column of that same
table is what the 6 V `vdrv` point in the decision record above *is*. A
record that runs the stretch point must therefore say which of the two
bounds each point was judged against; a single loose bound applied across
the whole grid records a stretch-corner point that misses the stretch target
as PASS, which reads as evidence for a claim the run did not substantiate
(issue #125).

The convention:

- A point sitting at a rail's opt-in `extra_v` voltage (the 6 V `vdrv`
  stretch point) is judged against the **stretch** bound for that parameter.
- Every other point in the grid is judged against the **nominal** bound.
- A parameter with no stretch target in the spec (`—`) keeps its nominal
  bound everywhere, stretch point included. A stretch bound is never
  invented for a spec row that does not state one, and the nominal bound is
  never left standing in for one that does.
- The record makes the tier visible rather than implicit: the limits column
  carries both (`min=0.5, stretch min=1`) and a stretch-tier failure is
  tagged `[stretch]`.

This is implemented in [`sim/harness/report.py`](harness/report.py)
(`is_stretch_point`, `evaluate_checks`) and expressed per testbench as a
`"stretch": {...}` override inside a `checks` entry — see
[`sim/harness/README.md`](harness/README.md#corner-scoped-bounds-nominal-vs-stretch)
for the manifest syntax and the load-time rules that keep such a bound from
being declared where it could never fire.

## Decision record: transient tolerance convention

Every §2.3 gate-ceiling number recorded so far (decision records 0003, 0004,
0005, 0006) is the peak of a narrow capacitive-coupling spike, measured by a
generated `tran <tstep> <tstop>` deck with no maximum-timestep argument and
ngspice's own factory-default `reltol` (1e-3). Re-solving the same point with
a bounded maximum timestep, or a tighter `reltol`, moves the peak *outward*
by ~25% — the harness-default figure is a **lower bound** on the true
excursion, not an upper one, which is the opposite of what a conservative
reliability bound needs (issue #156).

| | |
|---|---|
| Worst-case point measured | `ss_125c_vlogic3p30v-vdrv6p00v` of `sim/gate-driver-core-drive/`, node `IN_DRV`, ngspice-46/gf180mcuD @ open_pdks `c6d73a35f524070e85faff4a6a9eef49553ebc2b` |
| Options considered | (a) an explicit `tran` `maxstep` argument in the generated deck; (b) a tightened `.options reltol` default; (c) per-testbench overrides via the manifest's existing `options` key with no harness-wide default; (d) a documented "peaks are resolution-limited" caveat with no deck change |
| Comparison table (single worst-case point) | harness default (`tran 0.1n 700n`): 6.11823 V (−118.2 mV margin) · `maxstep` 20 ps: 6.14362 V · `maxstep` 10 ps: 6.14767 V · `reltol` 1e-4: 6.14569 V · `reltol` 1e-5: 6.14801 V · `maxstep` ≤ 5 ps (± tighter `reltol`): run aborts ("timestep too small") at 57–133 ns of the 700 ns run |
| Full-grid check (issue #156's own follow-up) | `reltol=1e-5` looked safe on the single worst-case point above but, run across all 60 mandated `sim/gate-driver-core-drive` points, aborted on 7 of 60 with ngspice's "Timestep too small" on `vimeas#branch`/`vgnd_logic#branch` — a *different* device/branch-equation failure mode than the sub-5 ps `maxstep` abort the single-point table found, and one single-point testing alone would not have caught. `reltol=1e-4` completed all 60 points with no aborts. |
| Chosen | (b): a harness-wide default of `.options reltol=1e-4`, applied by `compose_deck` to every generated deck unless a testbench's own manifest already opts into a `reltol` value via `"options": ["reltol=..."]` (per-testbench override stays available for a future point that needs something tighter or looser) |
| Rationale | `reltol=1e-4` recovers nearly all of the outward peak movement a tighter setting would (6.14569 V vs. 6.14801 V @ `reltol`=1e-5, both against the 6.11823 V harness-default baseline) with a one-line, deck-global change — no per-testbench `tran` edit — and, unlike `reltol=1e-5`, completes the full mandated PVT grid with zero aborts. A caveat-only fix (option d) was rejected because it leaves every *existing* recorded number silently understated; a per-testbench-only opt-in (option c) was rejected because every testbench in this repo's grid measures the same class of coupling-transient peak, so a harness-wide default is the more conservative choice by default, with the override still available for a testbench that needs to diverge |

Every generated deck's `.options reltol=...` line, and whether it is the
harness default or a manifest override, is recorded on the record's
**Environment** block (`Transient tolerance: reltol=... (harness default |
manifest override)`) — see the worked example below — so a later reader can
tell which convention produced a given number without cross-referencing this
repo's git history. Implemented in
[`sim/harness/runner.py`](harness/runner.py) (`DEFAULT_TRAN_RELTOL`,
`effective_reltol`, `compose_deck`) and
[`sim/harness/report.py`](harness/report.py) (`environment`, `render_record`).

## Decision record: Monte Carlo / local-mismatch convention

Every recorded result in this repo before issue #204 was a **global process
corner** claim (`tt`/`ff`/`ss`/`fs`/`sf`) — die-to-die and wafer-to-wafer
skew, applied uniformly to every device in the deck. That says nothing about
**within-die local mismatch** between two nominally-identical devices on the
same die at the same corner, which is the statistic that matters for a
matched pair or a small, precision-cancelled margin. The **Statistical
convention** field above has always reserved a place for that evidence
class; this section ratifies how the harness produces it.

**What the installed PDK ships** (read off `gf180mcuD`, open_pdks
`c6d73a35f524070e85faff4a6a9eef49553ebc2b`, not assumed):

| Device class | Local (intra-die) mismatch model | Notes |
|---|---|---|
| `nfet_03v3` / `pfet_03v3` / `nfet_05v0` / `pfet_05v0` / `nfet_06v0` / `pfet_06v0` | **Yes** — `sm141064.ngspice`'s `.lib fets_mm` wrappers carry `delvto='mis_vth*sw_stat_mismatch'` and `mulu0='1-mis_k*sw_stat_mismatch'`, drawn per *instance* from `agauss(0, σ, 1)` with σ ∝ 1/√(W_eff·L_eff) | `fets_mm` is already pulled in by all five MOS corner sections, and this repo's netlists instantiate those subcircuit names directly, so no netlist edit is needed |
| MiM capacitors (`cap_mim_*`) | **No** — the `mc_c_cox_{1p0,1p5,2p0}fF` hooks exist but are hardcoded to `0` in every `mimcap_*` section, and are `.LIB`-scope (one value for all instances) rather than per-instance | Global ±10 % density skew *is* modelled, via `mimcap_ss`/`mimcap_ff` |
| Resistors | **No** — `.lib res_statistical` draws `agauss` sheet-rho deviations but gates them on `sw_stat_global`, not `sw_stat_mismatch` | Die-level skew only, already covered by `res_ff`/`res_ss` |
| `nfet_05v0` / `nfet_06v0` β mismatch | **No** — `par_k = 0.0000` for these two families only, so `mulu0` ≡ 1 | Threshold mismatch only for the thick-oxide nFETs; recorded as a medium-voltage model-fidelity finding per `CLAUDE.md` |

**Convention** (implemented in [`sim/harness/montecarlo.py`](harness/montecarlo.py),
`runner.compose_deck(..., mc=...)`, `runner.run_samples`):

- **One ngspice invocation is one sample.** ngspice evaluates `agauss` at
  netlist-parse time and draws independently per subcircuit instance, so the
  existing "one PVT point is one ngspice run" model carries over unchanged.
- **`sw_stat_global` stays 0.** The deterministic `.LIB` process corner is
  this harness's global-skew axis; letting the PDK *also* draw a random
  global skew would double-count it and make "mismatch at the `ss` corner"
  mean something else. Monte Carlo is therefore always run **on top of** the
  corner matrix, never instead of it.
- **Seeds are derived, not ad hoc.** `seed = base_seed + point_index ×
  10000 + sample`, pinned into the deck as `.options seed=<n>`; the base seed
  and sample count on the record regenerate the whole distribution.
- **A deterministic negative control is mandatory.** Sample index 0 is
  reserved for a `sw_stat_mismatch = 0` run, which must reproduce the plain
  (`mc=None`) harness deck for the same PVT point **bit-for-bit**, on every
  measurement, at two different seeds. Without it a "Monte Carlo" record
  cannot distinguish mismatch from a deck difference or solver noise.
- **Corner-ids stay inside the ratified grammar.** The sample token rides in
  the *process* field — `ss_mc0042_125c_vlogic3p30v-vdrv6p00v` — rather than
  adding a fourth field the evidence linter would reject.
- **Raw evidence is filtered, not dropped.** A campaign is thousands of runs;
  committing one `.log` per draw is unreadable and committing none is
  unauditable. The convention is a real `.log` for each cited run (the
  baseline, the zero-sigma control, and the worst-case draw at each PVT
  point) plus a flat `samples-<corner-id>.csv` sidecar under
  `corners/<record-id>/` carrying every draw's seed and parsed measurements.
  `corners/<record-id>/` deliberately does not forbid non-`.log` sidecars.
- **The Statistical convention field must state** N, the sigma level of the
  *underlying model* (the PDK's per-device draws are 1 σ, not a 3 σ corner
  pull), the base seed, and whether a reported worst case is an observed
  maximum or a fitted quantile.

First record under this convention:
`sim/gate-driver-indrv-mismatch/records/` (issue #204,
`spec/decision-records/0017-pdk-local-mismatch-model-coverage.md`).

## Decision record: simulator-version comparability

Decision record 0017's "Second finding" (issue #204) measured a **zero-sigma
Monte Carlo control leg** — the same deck as a plain harness run, mismatch
off — diverging from the committed `ngspice-46` corner-matrix record it
should reproduce bit-for-bit, by up to **1.32 mV** at `IN_DRV`, purely
because the campaign ran under `ngspice-47`. Issue #210 followed up with a
second, independent A/B: a full 60-point `sim/gate-driver-core-drive/`
re-run, same DUT/testbench/PDK/`reltol`, `ngspice-46` vs. `ngspice-47`
(`sim/gate-driver-core-drive/records/20260821-113949-d2ba4d8.md`,
superseding `20260818-060517-673fcf0.md`).

| | |
|---|---|
| Residue magnitude | Up to **3.62 mV** on the worst §2.3-class coupling-peak measurement seen (`n1_max_v`, `sf_27c_vlogic3p30v-vdrv6p00v`); most measurements' worst-case residue across the grid is sub-mV. See the linked record's "Finding" section for the full per-measurement table. |
| Shape | **Scattered, not systematic.** Every measurement column's sign split across the 60-point grid is mixed (both directions present, no one-sided bias), and the largest-residue points share no common process/temperature corner — this is solver/output-precision noise, not a directional physics difference between simulator versions. |
| Effect on ratified bounds | **None observed, but not exhaustively checked.** At `spec/gate-driver.md` §5 Exception 3's binding corner (`ss_125c_vlogic3p30v-vdrv6p00v`, the only ratified bound this repo currently measures at sub-mV precision), the residue is ≈10 µV — two orders of magnitude below the bound's 7.34 mV of unspent headroom (decision record 0017 §4) — corroborating decision record 0017's own conclusion independently. Exceptions 1 and 2's facets (`sim/level-shifter-oxide-safety/`) were not re-run under this issue; their headroom (4.67 mV and 27 mV respectively against the currently-recorded worst case) is larger than this facet's worst observed residue, but that is inference from a different facet's numbers, not a direct measurement. |
| Options considered | (a) pin an exact `ngspice` version the way `sim/pdk.json` pins a PDK variant, rejecting/warning on any other version; (b) require a simulator-version match before two records' millivolt-precision figures may be compared numerically, without forcing every environment onto one binary; (c) do nothing beyond the existing per-record Environment block (already states the version) and rely on readers to check it |
| Chosen | (b): **a simulator-version match is required before two records are compared at sub-mV precision; no version pin is imposed.** A hard pin (option a) would fail every environment that cannot install that exact build (this issue itself had to build `ngspice-47` from source because neither `apt` nor the environment's preinstalled binary offered it) and gains little over a documented comparability rule, since the residue is small relative to every bound's headroom measured so far. Doing nothing (option c) was rejected because decision record 0017 already showed a reader can be misled by a number's precision without being told the version boundary is there — the rule needs to be stated as a requirement, not left implicit in a field nobody is prompted to cross-check. |
| Rule | A record's **Environment** block already states its `ngspice` version (`ngspice: ngspice-<N> : ...`). Before citing two records' figures against each other at sub-mV / sub-percent precision, confirm both Environment blocks name the same `ngspice-<N>`. Comparisons across a version boundary are valid at coarser precision (pass/fail, order-of-magnitude, or figures the ratified bound's headroom comfortably exceeds) but not for a millivolt-level "this changed by X" claim — mint a same-version re-run instead, as this decision record's own linked A/B did, rather than diffing two records that already differ. This is a documentation/process rule, not a lint check: nothing in `sim/check_records.py` currently enforces it, because enforcing "compare only same-version records" requires the *comparison* to be inspectable, not just one record in isolation. |

If a future facet's re-run under this rule finds a residue that *does*
exceed a ratified bound's recorded headroom, that is a spec matter and needs
its own decision record — this section documents a comparability
convention, not a re-opening of any bound (`spec/gate-driver.md` §5's
Exceptions 1–3 are unchanged by this record).

## Decision record: raw-log nondeterminism (`Reference value` progress-heartbeat lines)

Issue #266: two same-machine, same-deck ngspice runs of
`sim/gate-driver-indrv-mismatch/run_indrv_mismatch.py --smoke` (corner
`ss_125c_vlogic3p30v-vdrv6p00v`) produce raw `.log` files that differ
byte-for-byte in lines of the form:

```
 Reference value :  1.44105e-07
```

with the numeric value differing by tens of percent run to run, while every
`m_<name> = ...` line — the only thing the harness parses — and the
resulting `records/<record-id>.md` are unaffected.

| | |
|---|---|
| Reproduction | `sim/gate-driver-indrv-mismatch/run_indrv_mismatch.py --smoke` run twice at `ss_125c_vlogic3p30v-vdrv6p00v` (ngspice-46, `gf180mcuD` @ open_pdks `c6d73a35f524070e85faff4a6a9eef49553ebc2b`): the two logs differ **only** in three ` Reference value :` lines; every `m_<name> = ...` line, the parsed `measurements` dict, and the record's "Deterministic negative control" / distribution tables are byte-identical between runs. |
| What the underlying `.meas` result does | **Nothing — it is stable.** The four `trig`/`targ` measurements (`trise10_90`, `tfall10_90`, `tpdlh`, `tpdhl`, from `sim/gate-driver-core-drive/testbench/tb.json`'s `analyses`) each print their own `<name> = ... targ=... trig=...` line once, after the transient completes; those lines, and every `m_<name>` line derived from them, were confirmed byte-identical across both runs. |
| Root cause | The `Reference value :` lines are **not** part of any `.meas` computation at all. ngspice's batch-mode transient writer (`src/frontend/outitf.c`, `OUTpData()`, both the `run->writeOut` and interactive branches) prints the current value of the analysis's reference vector — **simulation time**, for a `tran` analysis — to stdout every time `0.25` **CPU-clock seconds** (`clock()`, not simulation time) elapse while writing result points, purely as an interactive progress indicator (`ft_norefprint`/`cp_background` gate it off only in truly non-interactive contexts, which `ngspice -b` piped through `subprocess` does not trigger here). Because the gate is real CPU/wall time, not anything about the circuit, the exact simulation-time value captured at each `~250 ms` tick — and even how many ticks occur — depends on system load and scheduling, which is why the printed numbers (and occasionally the count) vary run to run on a shared host. This was traced directly against the installed `ngspice-46` source (`~/ngspice-build/ngspice-46/src/frontend/outitf.c:669,683,781,784`), not inferred. |
| Confirms | `sim/gate-driver-core-drive`'s deck (`tran 0.1n 700n`, the full signal chain) takes ≈1 s of wall/CPU time per corner — long enough to cross one or more 250 ms ticks, hence 2-3 `Reference value` lines per log. `sim/output-stage-drive`'s deck (`tran 0.05n 160n`, driven by an ideal source, no level-shifter) completes in ≈0.2 s — under the first tick — so it **never** prints a `Reference value` line, confirming `sim/output-stage-taper-mismatch`'s absence of the pattern: it is not that its `.meas` statements are a different shape (they use the same `trig`/`targ` form as `gate-driver-core-drive`'s), it is that the underlying deck is fast enough to finish before the first heartbeat fires. |
| Convention | `Reference value :` lines (and their count) are an **ngspice batch-mode progress heartbeat, gated on wall/CPU clock, not simulation content** — expect them to vary between any two runs of the same deck on a shared or loaded machine, and do not treat a difference confined to those lines as evidence of a changed result. A byte-diff of two `.log` files for reproduction purposes should therefore either exclude lines matching `^ Reference value :` or compare only the `m_<name> = ...` lines (which is exactly what `sim/harness/runner.py`'s `parse_measurements()`/`_MEAS_RE` already does — it never reads a `Reference value` line, so no recorded measurement has ever been affected by this). No suppression or normalization of the raw ngspice log is made at write time: the log is committed verbatim, as ngspice produced it, and this note is the reader-facing explanation for the one line class in it that is expected to be non-reproducible. |

## Stored evidence (manifest-backed records)

Issue #333. New runs no longer commit raw output. The harness (`run_corners.py`,
the mismatch campaigns, and the `sim/*/run_*.py` bench scripts) stages the
netlist snapshot, per-corner logs and sample sidecars in git-ignored scratch
(`sim/.work/evidence/<experiment-slug>/<record-id>/`, laid out as the tree above)
and stores them with `klt artifact put`. Git gains exactly two files per run:

```
manifests/artifacts/<experiment-slug>-<record-id>.manifest.json   # sha256 + artifact:<key> uri + name per object
sim/<experiment-slug>/records/<record-id>.md                      # summary, plus a "Stored evidence" table
```

Each manifest `name` is the path the bytes would have had under `sim/` (for
example `sim/<slug>/corners/<record-id>/<corner-id>.log`). Fetch one with
`klt artifact get <manifest>#<name> -o <out>`; check them all with
`klt artifact verify <manifest>` (needs `$KLT_ARTIFACT_BROKER`).

- **Fail closed.** With `$KLT_ARTIFACT_BROKER` unset, `klt` lacking `artifact
  put` or older than klayout-tools `7e3561f`, or the broker unreachable, the
  run exits 10 before simulating (or, if the put itself fails, commits nothing
  and keeps the staged bytes in scratch). There is no flag or fallback that
  commits the bytes instead. `--no-write` still runs without recording.
- **Lint.** `sim/check_records.py` treats a record as manifest-backed when its
  manifest exists: the snapshot and at least one `.log` must be among the
  manifest `name`s, and the head-record log-count rule counts manifest entries.
  CI (`scripts/check_artifact_manifests.py check`) validates the manifest schema,
  accepts only `artifact:` uris, and fails if a stored object's bytes are also
  committed. CI cannot reach the broker, so it does not hash-verify.
- **Legacy layout.** Records created before this change keep their committed
  `netlist-snapshots/` and `corners/` bytes, still lint as before, and are not
  moved or rewritten (append-only). The layout in the tree above is the
  *legacy* layout; new records use the manifest-backed layout.
- Zero-byte logs cannot be stored; they are listed in the "Stored evidence"
  table with the empty-input digest.

## Append-only rule

`records/*.md` files are never edited or deleted after creation. A re-run or
a correction always creates a new record with a new `<record-id>`. If it
corrects or replaces a prior result, it references that prior record via
**Supersedes** rather than overwriting it. This applies even to typo fixes —
the append-only guarantee is what makes `sim/` usable as an evidence trail;
"fixing" an existing record in place would defeat that. Enforced in CI by
`sim/check_records.py` (see `.github/workflows/ci.yml`'s `lint` job).

The same check covers `manifests/artifacts/*.manifest.json`, because for a
manifest-backed record the manifest stands in for the snapshot and per-corner
logs that are not committed: editing or deleting one is editing or deleting
that evidence. Supersede a stored run by storing a fresh one and committing
its manifest, never by rewriting the old manifest.

## Worked example

`sim/smoke-mv-inverter/records/<record-id>.md` (see
[`sim/harness/README.md`](harness/README.md#smoke-mv-inverter) for what this
experiment proves):

```markdown
# Record 20260808-153000-1a7ef75

- **Record ID**: 20260808-153000-1a7ef75
- **Claim**: None — harness self-verification, not a spec claim. Proves the
  two-rail PVT plumbing (parameter substitution on both `vlogic` and `vdrv`,
  `.lib` corner sections reaching the thick-oxide 06v0 device family, `.temp`)
  actually takes effect, so later records against ratified spec lines can be
  trusted.
- **Netlist provenance**: schematic (`sim/smoke-mv-inverter/testbench/smoke_mv_inverter.spice`)
- **Corner matrix run**:
  - Process: tt, ff, ss, fs, sf
  - Temperature: −40 °C, 27 °C, 125 °C
  - Supply (vlogic, nominal 3.30 V): 2.97 V, 3.30 V, 3.63 V
  - Supply (vdrv, nominal 5.00 V): 4.50 V, 5.00 V, 5.50 V
  - 45 point grid (5 process corners x 3 temperatures x 3 tied two-rail
    supply points), 45 completed
  - Full PVT matrix per CLAUDE.md (−40/27/125 °C, ±10 % on every rail,
    process corners).
- **Statistical convention**: N/A (corner-matrix claim, not a distribution claim)
- **Result**: PASS at every point — see the full per-corner table in the
  record itself.
  - **Overall: PASS**
- **Links**:
  - Testbench: `sim/smoke-mv-inverter/testbench/smoke_mv_inverter.spice`, `sim/smoke-mv-inverter/testbench/tb.json`
  - Netlist snapshot: `sim/smoke-mv-inverter/netlist-snapshots/20260808-153000-1a7ef75.spice`
  - Raw logs: `sim/smoke-mv-inverter/corners/20260808-153000-1a7ef75/`
- **Timestamp / author**: 2026-08-08T15:30:00Z, agent-builder
- **Supersedes**: (none — first record for this claim)
```

A later post-layout extracted re-run of a spec-line claim would live under
its own experiment directory (e.g. `sim/output-stage-drive/`) with its own
`<record-id>`, `Netlist provenance: extracted (layout/... -> extracted
netlist)`, and a `Supersedes: <prior-record-id>` field carrying a
schematic-vs-extracted delta summary in its Result section — the same
supersession convention `sim/smoke-mv-inverter/` itself would use for a
correction re-run.

## Facets in this repo: cold-start invocation and PDK pin (issue #22 item 9)

Every experiment directory under `sim/` uses one of three entry points (the
`run_corners.py` harness, a dedicated runner script, or — for the schematic
reference study — `klt sim`), and every record or committed envelope it
produces pins the exact PDK build it ran against — this is
the per-facet index the [T1 checklist](https://github.com/2AMLogic/gf180-gate-driver/issues/22)
"item 9" acceptance criterion asks for, confirming the convention already
documented above and in [`sim/harness/README.md`](harness/README.md) is
actually followed by every facet, not just described in the abstract.

| Facet (`sim/<slug>/`) | Cold-start invocation | Spec claim |
|---|---|---|
| `smoke-mv-inverter` | `python3 sim/run_corners.py smoke-mv-inverter` | none — harness self-test |
| `gate-driver-core-drive` | `python3 sim/run_corners.py gate-driver-core-drive` | `spec/gate-driver.md` §3, §2.3 |
| `gate-driver-core-drive-postlayout` | `python3 sim/run_corners.py gate-driver-core-drive-postlayout --dut layout/lvs/gate_driver_core.extracted.spice` (no-RC) or `--dut layout/lvs/gate_driver_core.extracted-rc.spice` (RC); batch-fleet route via [`klt/`](gate-driver-core-drive-postlayout/klt/README.md) (issue #560), see [below](#post-layout-drive-facets-on-the-batch-fleet-issue-560) | `spec/gate-driver.md` §3, §2.3 |
| `gate-driver-core-drive-with-uvlo` | `python3 sim/run_corners.py gate-driver-core-drive-with-uvlo` | `spec/gate-driver.md` §3, §2.3, §5; decision record 0001 Decision 5 |
| `gate-driver-core-drive-with-uvlo-postlayout` | `python3 sim/run_corners.py gate-driver-core-drive-with-uvlo-postlayout --dut layout/lvs/gate_driver_core.extracted.spice` (no-RC) or `--dut layout/lvs/gate_driver_core.extracted-rc.spice` (RC); Challenge #5 rails via a temporary `tb.json` `rails`/`stretch`/`checks` override, see decision record 0019; batch-fleet route via [`klt/`](gate-driver-core-drive-with-uvlo-postlayout/klt/README.md) (issue #560), see [below](#post-layout-drive-facets-on-the-batch-fleet-issue-560) | `spec/gate-driver.md` §3, §2.3, §5; decision record 0001 Decision 5 |
| `output-stage-drive` | `python3 sim/run_corners.py output-stage-drive` | `spec/gate-driver.md` §3 |
| `level-shifter-oxide-safety` | `python3 sim/run_corners.py level-shifter-oxide-safety` | `spec/gate-driver.md` §4, §2.3 |
| `level-shifter-oxide-safety-postlayout` | `python3 sim/run_corners.py level-shifter-oxide-safety-postlayout --dut layout/lvs/gate_driver_core.extracted.spice` (no-RC) or `--dut layout/lvs/gate_driver_core.extracted-rc.spice` (RC); batch-fleet route via [`klt/`](level-shifter-oxide-safety-postlayout/klt/README.md) (issue #559), see [below](#the-oxide-safety-facet-on-the-batch-fleet-and-envelope-backed-records-issue-559) | `spec/gate-driver.md` §4, §2.3, §5 Exception 1 |
| `device-mv-fet` | `PDK_ROOT=... PDK=gf180mcuD sim/device-mv-fet/run_device_mv_fet.py` (dedicated script — see its own module docstring; `python3 sim/run_corners.py device-mv-fet` runs only a small representative subset for `--list`/`--check-env` discovery) | `spec/gate-driver.md` §2.5 |
| `low-side-power-switch` | `PDK_ROOT=... PDK=gf180mcuD sim/low-side-power-switch/run_low_side_power_switch.py` (dedicated script, same convention as `device-mv-fet`; `python3 sim/run_corners.py low-side-power-switch` runs only a representative subset) | `spec/low-side-power-switch.md` §2.1 |
| `gate-driver-indrv-mismatch` | `PDK_ROOT=... PDK=gf180mcuD sim/gate-driver-indrv-mismatch/run_indrv_mismatch.py` (dedicated script, same convention as `device-mv-fet`; a **Monte Carlo local-mismatch** campaign layered on the corner matrix, not a grid — it has no `tb.json` of its own and is not discoverable via `run_corners.py`, because it reuses `sim/gate-driver-core-drive/`'s testbench verbatim) | `spec/gate-driver.md` §5 Exception 3, §2.3 |
| `low-side-power-switch-ronw-mismatch` | `PDK_ROOT=... PDK=gf180mcuD sim/low-side-power-switch-ronw-mismatch/run_ronw_mismatch.py` (dedicated script, same convention as `device-mv-fet`; a **Monte Carlo local-mismatch** campaign layered on the corner matrix, not a grid — it has no `tb.json` of its own and is not discoverable via `run_corners.py`, because it reuses `sim/low-side-power-switch/`'s testbench verbatim) | `spec/low-side-power-switch.md` §2.1, §2.2 |
| `uvlo-trip-verification` | `klt sim` on `sim/uvlo-trip-verification/klt/request-trip.json` and `request-response.json` (the trip and response rows; `request-rail-nominal.json` / `request-rail-stretch.json` assert the applied rail), run from `sim/uvlo-trip-verification/klt/` on the batch fleet — full command lines in that directory's [README](uvlo-trip-verification/klt/README.md); the requests are rendered by `klt/gen_requests.py`. The standalone runner that produced record `20260826-013053-6299c36` was retired by issue #1284: reproducing that record means checking out the commit that made it. `python3 sim/run_corners.py uvlo-trip-verification` runs only a small representative op-point subset for `--list`/`--check-env` discovery | `spec/gate-driver.md` §5; decision record 0001 Decisions 4-5 |
| `level-shifter-inb-mismatch` | `PDK_ROOT=... PDK=gf180mcuD sim/level-shifter-inb-mismatch/run_inb_mismatch.py` (dedicated script, same convention as `device-mv-fet`; a **Monte Carlo local-mismatch** campaign layered on the corner matrix, not a grid — it has no `tb.json` of its own and is not discoverable via `run_corners.py`, because it reuses `sim/level-shifter-oxide-safety/`'s testbench verbatim) | `spec/gate-driver.md` §5 Exception 1; decision records 0003/0015 |
| `output-stage-taper-mismatch` | `PDK_ROOT=... PDK=gf180mcuD sim/output-stage-taper-mismatch/run_output_stage_mismatch.py` (dedicated script, same convention as `device-mv-fet`; a **Monte Carlo local-mismatch** campaign layered on the corner matrix, not a grid — it has no `tb.json` of its own and is not discoverable via `run_corners.py`, because it reuses `sim/output-stage-drive/`'s testbench verbatim) | `spec/gate-driver.md` §5 Exception 2; decision record 0013 |
| `uvlo-reference-study` | `klt sim` on `sim/uvlo-reference-study/klt/request-trip.json` (issue #412 study) / `request-bandgap-trip.json` (issue #457 study), run from `sim/uvlo-reference-study/klt/` — full command lines in that directory's [README](uvlo-reference-study/README.md) Reproduce sections; **not** driven by `sim/run_corners.py` and so not discoverable via `--list` | none — evidence-only schematic reference studies recorded as decision records 0023 (issue #412) and 0024 (issue #457) against the record-0018 baseline; no claim in `spec/gate-driver.md` |
| `input-pulldown-study` | `klt sim --batch-set` on the nine `sim/input-pulldown-study/klt/request-*.json` (issue #1209 study), run from `sim/input-pulldown-study/klt/` — full command line in that directory's [README](input-pulldown-study/README.md) Reproduce section; the requests and circuit bodies are rendered by `klt/gen_requests.py`; **not** driven by `sim/run_corners.py` and so not discoverable via `--list` | none — evidence-only schematic study of decision record 0001 Decision 2's floating-pin default, recorded as decision record 0032 (proposed); no claim in `spec/gate-driver.md` |
| `gate-driver-core-uvlo-guaranteed-off` | `klt sim` on `sim/gate-driver-core-uvlo-guaranteed-off/klt/request-guaranteed-off-below-window.json` / `request-guaranteed-off-released-control.json`, run from the repository root — full command lines in that directory's [README](gate-driver-core-uvlo-guaranteed-off/klt/README.md); **not** driven by `sim/run_corners.py` and so not discoverable via `--list` | none — decision record 0001 Decision 4's guaranteed-off window probed in the assembled driver at one corner (record `20261222-025859-274de936`, which supersedes `20261221-202342-efc46870`; issue #1196); no claim in `spec/gate-driver.md` is changed |
| `input-transfer-characteristic` | `klt sim` on `sim/input-transfer-characteristic/klt/request-hysteresis.json`, `request-hysteresis-typical.json` and `request-levels.json`, run from `sim/input-transfer-characteristic/klt/` — full command lines in that directory's [README](input-transfer-characteristic/klt/README.md) Reproduce section (the typical request is one corner and runs on the local engine); **not** driven by `sim/run_corners.py` and so not discoverable via `--list` | `spec/decision-records/0001-block-interface-and-uvlo-parameters.md` Decision 2 (typical input hysteresis band; guaranteed ratiometric input levels), separate verdicts in `sim/input-transfer-characteristic/records/`; the levels and typical hysteresis envelopes are the T1 item-5 `input_levels` and `input_hysteresis` evidence (`verification/signoff/manifest.json`) |

All nineteen entries (as of 2026-12-22) run against the same PDK variant, but
they resolve it through two paths: the `run_corners.py` and dedicated-runner
facets through `sim/harness/README.md`'s `GF180_PDK_PATH` → `PDK_ROOT`/`PDK` →
`sim/pdk.local.json` → `sim/pdk.json` → built-in search-root order (the
dedicated scripts read the resolved `PDK_ROOT`/`PDK` from the environment per
their own module docstrings), and the `klt sim`-driven facets
`uvlo-reference-study`, `input-pulldown-study`, `input-transfer-characteristic`
and `gate-driver-core-uvlo-guaranteed-off`, and `uvlo-trip-verification`'s
trip and response requests,
through `klt`'s own PDK search; `sim/pdk.json` commits this repo's default
variant (`gf180mcuD`), and `sim/env.sh` exports the resolved path/variant to
an interactive shell. That is the *prospective* pin (which variant a fresh
clone should install); the *retrospective* pin — which exact `open_pdks`
build actually produced a given number — is per-record, not per-facet:
every `records/<record-id>.md` file's **Environment** section states the
PDK path, variant and `open_pdks` git hash, the `ngspice` version, the
harness version, and the git commit the record was produced from (see the
worked example above, or any record under any facet listed here) — that is
what makes a given record reproducible, since the PDK a facet resolves at
run time can differ record to record as `open_pdks` itself advances. CI
never installs a PDK or mints a record (`.github/workflows/ci.yml`'s own
top-of-file comment; `sim/` results are minted by a human or agent, not a
CI robot, per `CLAUDE.md`'s append-only-evidence convention).

## Post-layout drive facets on the batch fleet (issue #560)

The two post-layout drive facets were originally runnable only through
`sim/run_corners.py` (direct ngspice on the local host) — exactly what parked
[#510](https://github.com/2AMLogic/gf180-gate-driver/issues/510) and
[#485](https://github.com/2AMLogic/gf180-gate-driver/issues/485): their
acceptance criteria need a full re-run of the 60-point matrix, too heavy for a
dispatch worker and impossible to hand the Spot batch fleet without a request.
The route (#560, the drive deliverable of
[#558](https://github.com/2AMLogic/gf180-gate-driver/issues/558)) is the same
`klt sim` request pattern the schematic facets already use: each of
`sim/gate-driver-core-drive-postlayout/klt/` and
`sim/gate-driver-core-drive-with-uvlo-postlayout/klt/` carries a deterministic
`gen_requests.py`, four committed requests (nominal / 6 V stretch × no-RC /
RC extracted DUT) and a README with the exact invocation.

Conventions the two generators share with the schematic item-5 route —
`verification/signoff/README.md` § "Item 5" records the same differences for
that facet:

- **Corner sharding is the tier mechanism.** `klt sim` limits are min/max only
  and apply to every corner of a request, so the 15 6 V stretch rows — the
  only points the stretch tier applies to (see "Two-tier checks" above) — are
  their own request; the 45 nominal points keep the nominal bounds. The union
  is the harness grid exactly, each point once, and no corner-scoped decision
  record is imported: the post-layout `tb.json`s carry no DR-0016 / DR-0020
  exception, so the stretch sink bound is 1 A even at ss/sf 125 °C and the
  nominal source bound is 0.5 A even at ss / −40 °C / low line.
- **Timing thresholds are rail-normalised, not swing-relative.** The harness
  manifests time 10/50/90 % crossings against each run's own measured swing
  (`let outlo = minimum(v(OUT)) + 0.1*outswing`); the request bodies monitor
  rail-normalised copies (`vout_n = v(OUT)/v(VDD_DRV)`) so the `.meas` cards
  carry literal 0.1/0.5/0.9 thresholds that are right at every rail point.
  Wherever OUT actually switches the two give the same number; at a
  UVLO-locked corner the difference is visible by design — a block that never
  switches produces **no value** (a failing, honestly-recorded corner, as on
  the schematic route; draft DR-0022 there) instead of the swing-relative
  score the harness would take on a glitch. The UVLO facet's three 200 ns
  `FIND` probes (`uvlo_lockout_at_in_high`, `uvlo_vout_at_in_high_v`,
  `uvlo_vdrv_at_in_high_v`) are crossing-free and return a value at every
  corner, locked included — that is how a locked corner is told apart from a
  switching one in the envelope.
- **The DUT is the actual extracted file, included flat.** `body.spice`
  includes `layout/lvs/gate_driver_core.extracted.spice` and `body-rc.spice`
  the `--parasitics` RC variant, both at deck level (no `.subckt` re-wrap):
  that is what keeps the flat extracted probe names (`v(x2_n1)`..`v(x2_n5)`,
  `v(x3_lockout)`) addressable, exactly as the harness deck includes the DUT
  fragment ahead of the testbench. Each envelope's
  `environment.netlist_closure` therefore pins the sha256 of the extraction
  the run actually used.
- **Stimulus, load and solver settings are the harness bench's.** Same IN
  pulse shape (20 ns delay, 1 ns edges, 300 ns high, 700 ns period, built
  from a unit pulse scaled by `v(VDD_LOGIC)` because `supply_v` alters DC
  sources only), same 1 nF reference load behind the same-polarity `vimeas`
  ammeter, same harness-default `reltol=1e-4` as a body-level `.options`
  card (the batch runner drops `options.ngspice_options`).

Every check of the two `tb.json` manifests (20 for the drive facet, 23 with
UVLO) is carried as a request limit at its tier-appropriate bound, and
`sim/test_gen_requests_drive.py` asserts that the requests still equal the
manifests, and `sim/test_gen_requests.py` that the generators still reproduce
the committed request bytes. No measurement of these two facets had to stay on
the harness: none is derived from another `.meas` result (the batch-backend gap
[2AMLogic/klayout-tools#4902](https://github.com/2AMLogic/klayout-tools/issues/4902)),
each is either a raw `.meas` card or a `vecmax`/`vecmin` expression over
waveform vectors.

**Envelope citation rule (#558).** A post-layout record that runs through this
route commits each `klt sim` report append-only under the facet's
`klt/envelopes/` and cites it by filename; the record's netlist-provenance
line still states the GDS sha256 and the DUT sha256 it ran, the latter read
from the envelope's `environment.netlist_closure`. The live campaigns and the
records themselves are #485's to mint; this section defines the route and the
citation rule they will use.

## The oxide-safety facet on the batch fleet, and envelope-backed records (issue #559)

`sim/level-shifter-oxide-safety-postlayout/klt/` extends the #560 route to
the oxide-safety bench — the first `klt sim` route whose graded figures
include one `.meas` result divided by another (`vout_hi_ratio` /
`vout_lo_ratio`: `v(IN_DRV)` sampled at 59 ns or 19 ns over `v(VDD_DRV)` at
59 ns). That shape had no batch-portable expression while `klt sim` requests
carried a single `analysis` (the gap
[2AMLogic/klayout-tools#4902](https://github.com/2AMLogic/klayout-tools/issues/4902)
tracks for that form); the requests instead declare one `wave` transient
step (`tran 20p 200n`, the harness's own transient) whose step-scoped
measurements carry the `FIND ... AT=` samples, the TRIG/TARG delay cards and
the `vecmax`/`abs` waveform reductions, with the nine record columns as
top-level **derived** expressions over `wave.*` results (`wave.hi /
wave.drv` for the ratios). See that directory's README.md for the full
method note. Every check of the facet's `tb.json` is tier-independent, so
unlike the drive facets there is no nominal/stretch split: one request per
DUT, 60 corners each, the harness grid exactly.

**Envelope-backed records.** A harness-route record is backed by its frozen
netlist snapshot and per-corner logs; a manifest-backed record (issue #333)
by its artifact manifest; a record that runs through a `klt/envelopes/`
route is backed by the committed envelope itself. `sim/harness/evidence_lint.py`
therefore accepts a record that cites one or more committed
`sim/<slug>/klt/envelopes/*.json` files (normally in **Links**): each cited
envelope must exist, parse, carry a non-empty `corners[]` of corner-identified
units, and its `environment.netlist_closure` must contain the (DUT path,
sha256) pair the record's **Netlist provenance** states in full — a record
claiming an extraction the envelope never ran fails the lint, not just the
reader's attention. A record with at least one fully-validating envelope is
exempt from the snapshot and per-corner-log requirements; a citation of
another facet's envelope, a missing or unreadable envelope, an envelope with
no corners, or a provenance that states no closure pair are each lint
problems. `sim/test_evidence_store.py` (`EnvelopeBackedLint`) pins all of
those cases.
