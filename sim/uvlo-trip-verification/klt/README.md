# `klt sim` requests for the `uvlo` and `drive_rail` rows of T1 item 5 (issue #377)

The standalone UVLO cell's ratified trip-voltage and response-time rows,
restated from `../run_uvlo_trip.py` as `klt sim` requests so the sign-off
grader can read them, plus the applied drive rail. The harness record in
`../records/` is untouched; these are fresh envelopes with provenance.

| File | What |
|---|---|
| `gen_requests.py` | Emits the four requests (deterministic). Bounds are the ones `run_uvlo_trip.py` scores -- `FALLING_RANGE`, `RISING_RANGE`, `RESPONSE_MAX_S` from decision record 0001 Decisions 4-5, imported by both from [`sim/harness/uvlo_limits.py`](../../harness/uvlo_limits.py) rather than re-typed (issue #727) -- and `spec/gate-driver.md` §3 for the rail; nothing is relaxed and decision record 0018's false-trip finding is not encoded as an exception. The two levels the `.meas` strings read at -- the 1.5 V lockout crossing and the 0.5 V OUT-low proxy -- are likewise shared with the runner, through [`sim/harness/uvlo_levels.py`](../../harness/uvlo_levels.py) (issue #744); the fixed response trigger (`FALLING_TYP`, 3.6 V) reads DR-0001's typical falling trip from [`sim/harness/uvlo_limits.py`](../../harness/uvlo_limits.py) (issue #809) while keeping the request side's fixed-trigger choice distinct from the runner's per-corner measured trip, see the `request-response.json` row. The process axis and the `engine`/`models`/`batch`/`options` envelope come from [`sim/harness/klt_request.py`](../../harness/klt_request.py), shared with the item-5 core-drive generator (issue #441); the temperature axis is [`sim/harness/corners.py`](../../harness/corners.py)'s `DEFAULT_TEMPERATURES_C`, the same definition `run_uvlo_trip.py` sweeps (issue #745). The UVLO corner envelope, that axis, the trip request and (since issue #1202) the response request are [`sim/harness/klt_uvlo.py`](../../harness/klt_uvlo.py)'s (issue #750), imported directly by this generator and by the reference-study generator alike — neither loads the other, so moving this script cannot break study regeneration; the study emits both builders over its candidates' bodies, so a candidate is graded on these rows themselves. The two rail requests' *stimulus* is the harness's own `vdrv` rail — its nominal points through `supply_points`, its opt-in stretch point — read off [`sim/harness/corners.py`](../../harness/corners.py) (issue #766); their grading limits stay §3's, so a harness rail that leaves the band fails rather than moving the band with it, and a `vdrv` rail with no stretch point fails generation. The `tran` step and stop of both transient rows — through `klt_uvlo.trip()` and `klt_uvlo.response()` — are [`sim/harness/uvlo_transient.py`](../../harness/uvlo_transient.py)'s (issue #768), the same arguments `run_uvlo_trip.py`'s hysteresis and response decks run, so the sign-off requests and the standalone sweep share one resolution and end time. |
| `body-trip.spice`, `body-response.spice`, `body-rail.spice`, `design.ngspice` | Circuit bodies (the first two `.include` `design/netlist/uvlo.spice`) and the PDK `design.ngspice` they need. |
| `request-trip.json` | 15 process x temperature points; 0 -> 6 V -> 0 V `VDD_DRV` triangle. Graded `falling_trip_v` 3.3-3.9 V and `rising_trip_v` 3.6-4.2 V (row `uvlo`); `hysteresis_v` is reported **ungraded** (decision record 0001 gives it a typical value only, 300 mV, no worst-case range). |
| `request-response.json` | Same 15 points; 6.0 -> 1.8 V step with a 1 ns edge. Graded `response_s` < 500 ns (row `uvlo`), timed from `VDD_DRV` crossing 3.6 V to `OUT` reaching 0.5 V. The harness times from each corner's own measured trip; over a 1 ns edge the two differ by about 1 ns against the 500 ns bound. |
| `request-rail-nominal.json`, `request-rail-stretch.json` | `op` assertion of the applied rail at the DUT pin (row `drive_rail`): 4.5-5.5 V over the 45-point tied matrix and 6.0 V at the 15 stretch points. |
| `envelopes/` | Committed `klt sim` reports (append-only), cited by `verification/signoff/manifest.json` item 5. |
| `.klt/sim/batch-receipt.json` | klt's own working state, committed with the evidence in `d72424f`. **Kept deliberately**: it is the only committed copy of the as-submitted `request_sha256` (`5af1515f...`) for job `klt-sim-8453c410117b`, the job behind `envelopes/20261028-d7a2b69-klt-sim-uvlo-rail-stretch.json`; that value is in no other tracked file. `.klt/` is gitignored, so this is the only one: any further `.klt/` file is tool scratch, not evidence. |

`drive_rail` is a condition of §3, not a measured bound, and `klt signoff`'s row
schema has only `{id}` and `{id, gap}`; so it is graded as a limited
measurement. The rail is an ideal source, so this **asserts the condition the
other envelopes ran under** (a corner whose applied rail left the band would
fail); it does not measure the design.

[`sim/test_gen_requests.py`](../../test_gen_requests.py) re-runs `gen_requests.py`
in a temp mirror of `sim/` holding the harness package and this script alone
(issue #750) and fails if it stops reproducing the four committed
request files byte-for-byte, or if the bounds and `.meas` thresholds they carry
stop matching what `../run_uvlo_trip.py` scores with (issue #441); since issue
#727 it also pins that both bind the shared `harness/uvlo_limits.py` objects and
that neither re-types a bound, since issue #744 (and by output across the
startup rows since issue #812) that editing `harness/uvlo_levels.py`'s levels
moves `../run_uvlo_trip.py`'s extraction, the trip and response requests and
every startup row that depends on them while holding the response trigger fixed,
and since issue #750 (by output since issue #855: read back off a sandbox
whose `harness/klt_uvlo.py` builders were wrapped to mark what they return)
that every request both UVLO generators write comes from the shared
`harness/klt_uvlo.py` builders, and since issue #766 that the
two rail requests take their stimulus from the harness's `vdrv` rail — read
back off a sandbox whose rail was edited, with the §3 limits and both
transient requests held — and that a rail without a stretch point fails
generation, and since issue #768 that the trip and response requests run the
`tran` arguments both UVLO generators take from `harness/uvlo_transient.py` —
read back off a sandbox whose step sizes were edited, with every other field
and the twelve startup and two rail requests held — the same arguments the
test reads off `../run_uvlo_trip.py`'s two decks; since issue #993 that the
response stop is one number there, `RESPONSE_STOP_S`, which
`response_tran_args()` renders in nanoseconds and `../run_uvlo_trip.py`'s
response deck ends its low hold at in seconds: with the stop moved to 2500 ns
the deck's endpoint, its `tran` line and the response request move together
and nothing else in any of them does; and since issue #809 that
editing `harness/uvlo_limits.py`'s `FALLING_TYP` moves both `../run_uvlo_trip.py`'s
target paragraph and `request-response.json`'s trigger clause while keeping
the runner's per-corner response extraction and the other three requests
unchanged; and since issue #1016 that every trip and response row is
labelled in `.meas` by its own JSON name and each hysteresis row reads its
request's two trip rows — read back off a sandbox whose falling-trip name
was edited, with the JSON name, the label and the hysteresis operand moving
together in the trip requests and every other request held. These requests
are inputs of cited, append-only sign-off evidence, so a generator that
silently stops reproducing them must fail in CI rather than be committed as if
nothing moved.

Reproduce (batch fleet; a Spot reclaim can interrupt a job, so shard it):

```bash
python3 sim/uvlo-trip-verification/klt/gen_requests.py
cd sim/uvlo-trip-verification/klt
for n in trip response rail-nominal rail-stretch; do   # one at a time: klt locks its outdir
  klt sim --backend batch --hosts 3 --report-out envelopes/<date>-<sha>-klt-sim-uvlo-$n.json --format json request-$n.json
done
```

Result and caveats: `verification/signoff/README.md` § "Item 5".
