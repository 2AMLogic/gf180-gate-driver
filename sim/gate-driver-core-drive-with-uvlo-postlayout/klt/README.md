# `klt sim` requests for gate-driver-core-drive-with-uvlo-postlayout (issue #560)

The same end-to-end bench as `../testbench/` (logic-in (IN) -> level shifter
-> output stage -> 1 nF, plus x3=uvlo actively pulling OUT low below the trip
point, against the extracted netlist of layout/gate_driver_core.gds),
restated as `klt sim` requests so the 60-point matrix can run on the Spot
batch fleet instead of a dispatch worker (#558's drive deliverable; #485
reruns both drive facets through this route). The harness records in
`../records/` are untouched. Conventions shared with the schematic item-5
route are documented once in
[`sim/README.md`](../../README.md#post-layout-drive-facets-on-the-batch-fleet-issue-560).

| File | What |
|---|---|
| `gen_requests.py` | Emits the four requests (deterministic). Every bound is read from `../testbench/tb.json`'s `checks` at generate time (not re-typed, issue #686; 23 checks; four with a `stretch` override), the three UVLO probes' included, the transient command from the manifest's one `analyses` `tran` line (issue #761), and the probes' own `FIND` commands from the manifest's `analyses` lines behind their `measure` aliases (issue #784), and the 16 voltage extrema from its `measure` map (issue #1020: each `maximum(v(node))` / `minimum(v(node))` translated to KLT's `vecmax` / `vecmin`; a row whose expression is missing, under the other reduction or not one node's voltage fails the run, naming the row), so regenerating after a manifest edit is enough to move the requests; the `engine`/`models`/`batch`/`options` envelope comes from [`sim/harness/klt_request.py`](../../harness/klt_request.py), shared with the other generators (issue #441), and the sweep grid -- process set, temperatures, tied nominal and 6 V stretch rail points -- is the harness's own, read through [`sim/harness/klt_drive.py`](../../harness/klt_drive.py) (issue #731). The measurement assembly, request builder and four-file writer are that module's too (issue #760), imported directly by this generator and by the plain drive generator alike -- neither CLI loads the other, so moving either script cannot break the other's regeneration. The manifest is read once per run, and the one parsed object feeds the probes and the writer alike (issue #793), so a manifest saved mid-run cannot leave a request mixing two revisions of the testbench. |
| `body.spice`, `body-rc.spice` | Circuit body per DUT: identical stimulus, 1 nF reference load, `vimeas` ammeter polarity and `reltol=1e-4` as the harness fragment; they differ only in which extracted DUT they `.include` at deck level — `layout/lvs/gate_driver_core.extracted.spice` (no-RC, `--combine`) and `.extracted-rc.spice` (`--parasitics`). Deck-level inclusion (no `.subckt` re-wrap) keeps the flat extracted probe names (`v(x2_n1)`..`v(x2_n5)`, `v(x3_lockout)`) addressable, exactly as the harness deck `.include`s the DUT ahead of the testbench fragment; each run's `environment.netlist_closure` pins the DUT sha256 it actually used. |
| `design.ngspice` | The PDK global-switch include the corner `.lib` sections need, copied so the batch worker can stage it (same copy as `../../gate-driver-core-drive-with-uvlo/klt/design.ngspice`). |
| `request-nominal.json` / `request-nominal-rc.json` | tt/ff/ss/fs/sf x {-40, 27, 125} C x 3 tied rail points (2.97/4.5, 3.3/5.0, 3.63/5.5 V) = 45 corners, nominal bounds — no-RC and RC DUT respectively. |
| `request-stretch.json` / `request-stretch-rc.json` | tt/ff/ss/fs/sf x {-40, 27, 125} C at 3.3/6.0 V = 15 corners, stretch bounds. |

`measurements[].limits` is min/max only and applies to every corner of a
request, so the tier split **is** the sharding: the 6 V rows — the only
stretch points of the grid (`sim/README.md` "Two-tier checks") — are their own
request, and the union of the two is the harness grid exactly, each point
once. No corner-scoped exception is encoded: this facet's `tb.json` carries
none (its `ipeak_sink_a` entry notes DR-0016 as record-narrative context, not
a bound), so the stretch sink bound is 1 A even at ss/sf 125 C — the same
un-sharded policy as the PEX requests (signoff item 7).
`sim/test_gen_requests.py` pins both the committed bytes and the manifest
equality.

All three 200 ns probes of the harness bench are kept
(`uvlo_lockout_at_in_high` on the flat extracted `v(x3_lockout)`,
`uvlo_vout_at_in_high_v`, `uvlo_vdrv_at_in_high_v`), each its manifest's own
`meas tran` `FIND` command read through its `measure` alias (issue #784), so
the requests sample where the local sweep samples: they are FIND-based
(crossing-free), so they return a value at every corner, UVLO-locked
included. The timing rows are not: at a locked corner the rail-normalised
10/50/90 % crossings never fire and the row reports **no value** — a
failing, honestly-recorded corner — where the harness's swing-relative
thresholds would score a delay on a glitch (the same asymmetry signoff Item
5 records for the schematic facet, bounded there by draft DR-0022). The
probes' lockout/OUT correlation is what separates "locked" from "switching"
in the envelope.

Other method differences from the harness bench (same list as the drive
facet, signoff Item 5): rail-normalised monitors with literal thresholds, IN
pulse scaled by `v(VDD_LOGIC)`, body-level `.options reltol=1e-4`, and
`vin_max_v` / `vin_min_v` carried ungraded (record columns, not `tb.json`
checks).

Reproduce (all four requests are multi-unit — 45 / 15 corners each — so they
go to the batch fleet; `capacity_wait_s=1800` is in the shared envelope):

```bash
python3 sim/gate-driver-core-drive-with-uvlo-postlayout/klt/gen_requests.py
cd sim/gate-driver-core-drive-with-uvlo-postlayout/klt
for r in nominal nominal-rc stretch stretch-rc; do
  klt sim --report-out envelopes/<date>-<sha>-klt-sim-$r.json --format json request-$r.json
done
```

Envelopes are committed append-only under `envelopes/`; a record citing one
still states the GDS sha256 and the DUT sha256 it ran (the latter from the
envelope's `environment.netlist_closure`) — the #558 citation rule.

## `challenge5/` — the Challenge #5 rail pairs (issue #1197)

The same bench on the supply axis `docs/chipalooza/challenge-5-proposal.md`
§4 states its rows on: logic / drive 2.97 / 3.30, 3.30 / 4.15 and
3.63 / 5.00 V, RC DUT only. It is its own directory because a directory has
one generator, and these requests are not part of the spec grid above.

| File | What |
|---|---|
| `challenge5/gen_challenge5_requests.py` | Emits both requests. Each is the RC request `harness.klt_drive` builds for the spec grid — same `../body-rc.spice`, same measurement rows, same `tb.json` nominal bounds — with `corners.supply_v` replaced by the three Challenge pairs (drive rail 4.15 V ± (4.15 − 3.30)/4.15, tied by index to the logic rail's ±10 %). |
| `challenge5/request-challenge5-rc.json` | tt/ff/ss/fs/sf x {-40, 27, 125} C x the 3 Challenge rail pairs = 45 points, nominal bounds. |
| `challenge5/request-challenge5-rc-crossings.json` | Two of those points (sf and tt at 27 C, 3.30 / 4.15 V) with the four timing cards set to `on_unreached: "null"` and, beside them, eight `crossings` rows on the un-normalised `v(IN)` / `v(OUT)` at the same fractions of each point's own supplies: the pin-level check of what the timing cards time. |
| `challenge5/challenge5_timing.py` | Reads a report of the 45-point request and prints the timing disposition per rail pair: points with all four crossings, how many of those are within target, points with none (split by whether the UVLO pulldown enable is asserted), and each timing row's range over the points that have it. `--table` prints the per-point table; `--crossings <report>` adds the two-point check. A row with no value enters no range and no count. |

At the low rail pairs UVLO holds OUT low at some process/temperature points,
so the timing rows there report no value, as described above for a locked
corner; the 200 ns lockout probe is what tells that apart from an edge that
did not arrive. Record `../records/20261221-164829-38feaee.md` is the first
run of these requests.

```bash
python3 sim/gate-driver-core-drive-with-uvlo-postlayout/klt/challenge5/gen_challenge5_requests.py
cd sim/gate-driver-core-drive-with-uvlo-postlayout/klt/challenge5
klt sim --wait-for-capacity 600 --portable-paths \
  --report-out ../envelopes/<date>-<sha>-klt-sim-challenge5-rc.json --format json request-challenge5-rc.json
klt sim --wait-for-capacity 600 --portable-paths -o .klt/sim-crossings \
  --report-out ../envelopes/<date>-<sha>-klt-sim-challenge5-rc-crossings.json --format json request-challenge5-rc-crossings.json
python3 challenge5_timing.py ../envelopes/<date>-<sha>-klt-sim-challenge5-rc.json \
  --crossings ../envelopes/<date>-<sha>-klt-sim-challenge5-rc-crossings.json
```
