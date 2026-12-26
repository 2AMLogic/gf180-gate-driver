# `klt sim` requests for the `uvlo` and `drive_rail` rows of T1 item 5 (issue #377)

The standalone UVLO cell's ratified trip-voltage and response-time rows as
`klt sim` requests the sign-off grader can read, plus the applied drive
rail. They were restated from the standalone runner `../run_uvlo_trip.py`,
which issue #1284 retired: these requests are now the one way to reproduce
the trip and response rows. The harness record that runner produced
(`../records/20260826-013053-6299c36.md`, with its corner logs and netlist
snapshot) is untouched, and reproducing it means checking out the commit
that made it; the envelopes here are fresh ones with their own provenance.

| File | What |
|---|---|
| `gen_requests.py` | Emits the four requests (deterministic). Bounds are the ratified ones -- `FALLING_RANGE`, `RISING_RANGE`, `RESPONSE_MAX_S` from decision record 0001 Decisions 4-5, read from [`sim/harness/uvlo_limits.py`](../../harness/uvlo_limits.py) rather than re-typed (issue #727) -- and `spec/gate-driver.md` §3 for the rail; nothing is relaxed and decision record 0018's false-trip finding is not encoded as an exception. The two levels the `.meas` strings read at -- the 1.5 V lockout crossing and the 0.5 V OUT-low proxy -- are [`sim/harness/uvlo_levels.py`](../../harness/uvlo_levels.py)'s (issue #744); the fixed response trigger (`FALLING_TYP`, 3.6 V) reads DR-0001's typical falling trip from [`sim/harness/uvlo_limits.py`](../../harness/uvlo_limits.py) (issue #809), see the `request-response.json` row. The process axis and the `engine`/`models`/`batch`/`options` envelope come from [`sim/harness/klt_request.py`](../../harness/klt_request.py), shared with the item-5 core-drive generator (issue #441); the temperature axis is [`sim/harness/corners.py`](../../harness/corners.py)'s `DEFAULT_TEMPERATURES_C`, the harness's default (issue #745). The UVLO corner envelope, that axis, the trip request and (since issue #1202) the response request are [`sim/harness/klt_uvlo.py`](../../harness/klt_uvlo.py)'s (issue #750), imported directly by this generator and by the reference-study generator alike — neither loads the other, so moving this script cannot break study regeneration; the study emits both builders over its candidates' bodies, so a candidate is graded on these rows themselves. The two rail requests' *stimulus* is the harness's own `vdrv` rail — its nominal points through `supply_points`, its opt-in stretch point — read off [`sim/harness/corners.py`](../../harness/corners.py) (issue #766); their grading limits stay §3's, so a harness rail that leaves the band fails rather than moving the band with it, and a `vdrv` rail with no stretch point fails generation. The `tran` step and stop of both transient rows — through `klt_uvlo.trip()` and `klt_uvlo.response()` — are [`sim/harness/uvlo_transient.py`](../../harness/uvlo_transient.py)'s (issue #768), so the sign-off requests and the study's run at one resolution over one window. |
| `body-trip.spice`, `body-response.spice`, `body-rail.spice`, `design.ngspice` | Circuit bodies (the first two `.include` `design/netlist/uvlo.spice`) and the PDK `design.ngspice` they need. |
| `request-trip.json` | 15 process x temperature points; 0 -> 6 V -> 0 V `VDD_DRV` triangle. Graded `falling_trip_v` 3.3-3.9 V and `rising_trip_v` 3.6-4.2 V (row `uvlo`); `hysteresis_v` is reported **ungraded** (decision record 0001 gives it a typical value only, 300 mV, no worst-case range). |
| `request-response.json` | Same 15 points; 6.0 -> 1.8 V step with a 1 ns edge. Graded `response_s` < 500 ns (row `uvlo`), timed from `VDD_DRV` crossing 3.6 V to `OUT` reaching 0.5 V. The harness record timed from each corner's own measured trip; over a 1 ns edge the two differ by about 1 ns against the 500 ns bound. |
| `request-rail-nominal.json`, `request-rail-stretch.json` | `op` assertion of the applied rail at the DUT pin (row `drive_rail`): 4.5-5.5 V over the 45-point tied matrix and 6.0 V at the 15 stretch points. |
| `envelopes/` | Committed `klt sim` reports (append-only), cited by `verification/signoff/manifest.json` item 5. |
| `.klt/sim/batch-receipt.json` | klt's own working state, committed with the evidence in `d72424f`. **Kept deliberately**: it is the only committed copy of the as-submitted `request_sha256` (`5af1515f...`) for job `klt-sim-8453c410117b`, the job behind `envelopes/20261028-d7a2b69-klt-sim-uvlo-rail-stretch.json`; that value is in no other tracked file. `.klt/` is gitignored, so this is the only one: any further `.klt/` file is tool scratch, not evidence. |

`drive_rail` is a condition of §3, not a measured bound, and `klt signoff`'s row
schema has only `{id}` and `{id, gap}`; so it is graded as a limited
measurement. The rail is an ideal source, so this **asserts the condition the
other envelopes ran under** (a corner whose applied rail left the band would
fail); it does not measure the design.

[`sim/test_gen_requests.py`](../../test_gen_requests.py) re-runs
`gen_requests.py` in a temporary mirror of `sim/` and checks that it
reproduces the four committed request files byte for byte. The generator's
per-area checks are in
[`sim/test_gen_requests_uvlo.py`](../../test_gen_requests_uvlo.py), each
described in the docstring of the test class that makes it. These requests
are inputs of cited, append-only sign-off evidence, so a generator that
silently stops reproducing them must fail in CI rather than be committed as
if nothing moved.

Reproduce (batch fleet; a Spot reclaim can interrupt a job, so shard it):

```bash
python3 sim/uvlo-trip-verification/klt/gen_requests.py
cd sim/uvlo-trip-verification/klt
for n in trip response rail-nominal rail-stretch; do   # one at a time: klt locks its outdir
  klt sim --backend batch --hosts 3 --report-out envelopes/<date>-<sha>-klt-sim-uvlo-$n.json --format json request-$n.json
done
```

Result and caveats: `verification/signoff/README.md` § "Item 5".
