# `klt sim` requests for T1 item 5 (issue #367)

The same end-to-end bench as `../testbench/` (logic-in -> level shifter -> output
stage -> 1 nF, `uvlo` instantiated), restated as `klt sim` requests so the
sign-off grader can read it. The harness records in `../records/` are untouched.

| File | What |
|---|---|
| `gen_requests.py` | Emits all seven requests (deterministic). Each shard reads its six §3 drive bounds from [the testbench manifest](../testbench/tb.json) at its nominal or stretch tier, its two UVLO probes' `FIND` commands through the manifest's `measure` aliases (issue #784), and its transient command from the manifest's one `analyses` `tran` line (issue #761), so regenerating after a manifest edit moves the requests. DR-0020 and DR-0016 override one current minimum each on the shards listed below. The process axis and the `engine`/`models`/`batch`/`options` envelope come from [`sim/harness/klt_request.py`](../../harness/klt_request.py), shared with the UVLO generator (issue #441). |
| `cold_lockout_regression.py` | Focused three-point cold-lockout regression (issue #807): slices `request-nominal-main.json`, `request-nominal-ss-cold-low.json` and `sim/uvlo-trip-verification/klt/request-trip.json` down to the two -40 C low-line points (`sf`/`ss` at 2.97/4.50 V), the `sf` 3.30/5.00 V passing control and the paired standalone UVLO trip sweep, and reports closure hashes, provenance, thresholds and lockout diagnosis. The repo-scoped closure selection and live-file hashing behind those closure hashes come from [`sim/harness/netlist_closure.py`](../../harness/netlist_closure.py), shared with the signoff checker (issue #887). See `verification/signoff/README.md` § "Cold-lockout three-point replay". |
| `gen_lockout_hold_requests.py` | Drive-rail current with the UVLO clamp asserted (issue #1208): renders `body.spice` with its IN pulse swapped for a 5 us hold into an output directory and writes two requests there, `ss` / -40 C at 2.97/4.5 V and `tt` / 27 C at 3.3/2.0 V and 3.3/5.0 V. Each corner solves the IN-low and IN-high operating points and the hold transient from a fresh circuit and averages the drive-source current over successive windows. Command and result: `design/gate-driver-characterization.md` § "Drive-rail current while the UVLO clamp is asserted". |
| [`rail-history/`](rail-history/README.md) | The drive rail ramped to each grid point, from 0 V and from the 6.0 V stretch rail, before IN moves (issue #1227): `gen_rail_history_requests.py` renders `body.spice` with its drive rail scaled as IN is and writes every request and body into that directory -- the nominal 45-point grid from both approaches, two slower-ramp rate controls, and the December extraction at four points from both. The graded requests, bounds and envelopes above are untouched. |
| `body.spice`, `design.ngspice` | Circuit body (includes `design/netlist/gate_driver_core.spice`) and the PDK `design.ngspice` it needs, copied so the batch worker can stage them. |
| `request-nominal-main.json` | tt/ff/fs/sf x 3 temperatures x 3 tied rail points (2.97/4.5, 3.3/5.0, 3.63/5.5 V) = 36 corners, §3 target bounds. |
| `request-nominal-ss-warm-hot.json` | ss x {27, 125} C x 3 rail points = 6 corners, §3 target bounds. |
| `request-nominal-ss-cold-mid-high.json` | ss x -40 C x {3.3/5.0, 3.63/5.5 V} = 2 corners, §3 target bounds. |
| `request-nominal-ss-cold-low.json` | ss / -40 C / 2.97 V logic / 4.5 V drive = 1 corner. **Decision record 0020:** `ipeak_source_a` >= 0.45 A (§3: 0.5 A). Every other limit is the §3 bound. |
| `request-stretch-main.json` | tt/ff/fs x 3 temperatures at 3.3/6.0 V = 9 corners, stretch bounds (>= 1 A, < 25 ns). |
| `request-stretch-slow-cold-mid.json` | ss/sf x {-40, 27} C at 3.3/6.0 V = 4 corners, stretch bounds. |
| `request-stretch-hot-slow.json` | ss/sf x 125 C at 3.3/6.0 V = 2 corners. **Decision record 0016:** `ipeak_sink_a` >= 0.85 A (§3 stretch: 1 A). Every other limit is the stretch bound. |
| `envelopes/` | Committed `klt sim` reports (append-only), cited by `verification/signoff/manifest.json` item 5. The `20261027-*` pair is the superseded un-sharded run (#367); it is kept as evidence but no longer cited. The `20261221-*-lockout-hold-*` pair is the issue #1208 drive-rail measurement, the `20261222-*-rail-history-*` set the issue #1227 rail-history measurement and the `20261224-*-lockout-replay-*` envelope the issue #1184 clamp replay; none is cited. |

`measurements[].limits` is min/max only and applies to every corner of a request,
so a corner-scoped ratified bound is expressed by giving those corners their own
request. The shards partition the original 45 + 15 corners exactly (no corner in
two requests, none dropped). DR-0020 bounds only `ipeak_source_a`; rise/fall/propagation
at `ss`/-40 C/low line and at `sf`/-40 C/low line keep the §3 bound and are
reported as failing (no ratified exception; issue #378).

Reproduce (single-unit shards stay local; multi-unit shards go to the batch fleet):

```bash
python3 sim/gate-driver-core-drive-with-uvlo/klt/gen_requests.py
cd sim/gate-driver-core-drive-with-uvlo/klt
for r in nominal-main nominal-ss-warm-hot nominal-ss-cold-mid-high nominal-ss-cold-low \
         stretch-main stretch-slow-cold-mid stretch-hot-slow; do
  klt sim --report-out envelopes/<date>-<sha>-klt-sim-$r.json --format json request-$r.json
done
```

Result and caveats: `verification/signoff/README.md` § "Item 5".

## `pex/` (issue #369)

The same bench restated for `klt pex` (T1 item 7): `dut.spice` wraps the DUT
fragment as `.subckt gate_driver_core`, `body.spice` instantiates it as `xdut`
and carries the single DUT `.include`, and `gen_pex_requests.py` builds both
requests with the schematic bench's request builder, `schematic_request` in
[`sim/harness/klt_drive.py`](../../harness/klt_drive.py) (issue #778) -- the
builder `gen_requests.py` emits the item-5 shards with, fed this bench's own
manifest, so the corner construction, transient command and measurement set
are the same. It then drops the probe the flat netlist cannot resolve
(`pex_measurements`, same module) and sets `remote.hosts` because `klt pex`
has no `--hosts` flag; the sweep axes are the harness's own grid, read through
the same module (issue #731). Neither `gen_pex_requests.py` nor
`gen_attribution_requests.py` (the four attribution controls, built the same
way) imports `gen_requests.py`. The diagnostic `uvlo_lockout_at_in_high` probe
is omitted. Command and result: `verification/signoff/README.md` § "Item 7".

The same generator also writes `pex/body.spice` (issue #1057). It is
`../body.spice` carried through with its two includes swapped: the PDK switch
include becomes the active cards of `../design.ngspice` inlined under a note,
and the schematic DUT include gives way to `.include "dut.spice"` and the
`xdut` instance -- so the item-7 comparison cannot drift from the item-5
stimulus. The generator refuses a schematic body that has lost either include,
or a rendered body that would carry more than the one `.include` `klt pex`
swaps, before it writes anything. The committed body is the bytes the cited
report's `netlist_sha256` attests.

The two includes are located by their active cards -- a commented-out card is
no card, and `.inc` reads as `.include` -- through
[`sim/harness/schematic_deck.py`](../../harness/schematic_deck.py), which
`gen_attribution_requests.py` uses for the same two in the control bodies it
renders from `../body.spice` (issue #1078). One edit to the deck therefore
reads the same way in both generators, and the attribution CLI refuses a deck
without exactly one active card for each before it writes anything. It builds
its four requests from the manifest before it writes as well, so a malformed
`tran` command or a lockout probe without exactly one `FIND` command refuses
the run with no output -- not the derived poly DUT alone (issue #1092).

The attribution CLI also opens the schematic itself: control (a) includes it
and control (d)'s poly DUT is derived from its text. It takes that path from
`DUT_REPO_PATH` in `schematic_deck.py`, the one string the expected DUT
include is spelled from, so the file it reads is the file the deck was found
to name (issue #2303). `sim/uvlo-override-study/klt/gen_requests.py` takes
its committed arm, and the source of its gated variant, from the same string.
The UVLO closure test's and the IN pull-down study's generators render
their own decks and read neither file; each spells its DUT include card and
the path in its deck headers from that string as well (issue #2325).

**The PEX requests are not the shards above.** `request-nominal.json` and
`request-stretch.json` are the *un-sharded* 45 + 15 corner matrices at the plain
§3 bounds -- `ipeak_source_a` >= 0.5 A nominal and `ipeak_sink_a` >= 1 A stretch
at every corner, with no DR-0016 / DR-0020 exception. Those are the stricter of
the two, so item 7 relaxes nothing; whether it *should* adopt the shards is a spec
and verification question (it would change graded evidence), not a property of the
generator.

[`sim/test_gen_requests.py`](../../test_gen_requests.py) re-runs each
generator listed in `SCRIPTS` in a temporary mirror of `sim/` and checks
that it reproduces its committed request files byte for byte (issues #424,
#441) -- and, for `gen_pex_requests.py`, its committed circuit body too
(#1057). The suite lives at `sim/` because it covers several testbenches.

## `rail-history/` (issue #1227, 2026-12-22)

The benches above start every run with the drive rail already at its grid
value, and the UVLO's hysteresis makes two states valid where that value
falls between a corner's trips. [`rail-history/`](rail-history/README.md)
runs the same bench with the rail ramped to each grid value first, from 0 V
and from 6.0 V, on the batch fleet. Result on the nominal grid, schematic
DUT: **2 of 45 points change state with the approach**, the two the
standalone trip table predicts (`ss`, 27 °C at 2.97 / 4.50 V and `ss`,
−40 °C at 3.30 / 5.00 V). A power-up from 0 V leaves both locked, with no
crossing and 0.2681 V / 0.2867 V at OUT; from 6.0 V all 45 points match the
committed flat-rail rows. A 100 µs ramp gives the same states, lockout, OUT
and crossings as the 2 µs one at all four rate-control points; the peak
currents differ by up to 2.4 mA on source and 5.1 mA on sink.

On the December extraction (GDS `15fa5b64…`, not the regenerated
`03ec0da6…` main now carries) at `ss`, 27 °C, 2.97 / 4.50 V the two legs
agree once the history is the same: both locked from 0 V, and the extracted leg's
0 V readings (OUT 0.2781 V, 0.4254 / 0.4945 A) are its flat-rail readings
in the item-7 report, so that corner's six failing item-7 rows are the
present UVLO's lockout after a power-up. At `ss`, −40 °C, 3.30 / 5.00 V the
legs still differ after a 0 V approach: the schematic stays locked (OUT
0.2867 V) and the extracted leg releases (OUT 5.0000 V). Tables, envelopes,
batch job ids and the reproduction command are in
[`rail-history/README.md`](rail-history/README.md). No grade, bound,
manifest entry or decision record changes.
