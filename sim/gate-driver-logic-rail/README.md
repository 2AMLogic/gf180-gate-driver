# Logic-rail sequencing at the assembled driver

This experiment measures the output of the schematic gate driver with a 1 nF
load when its 3.3 V logic supply and its drive supply come up in different
orders, or when the logic supply fails. Decision 5 of [DR-0001](../../spec/decision-records/0001-block-interface-and-uvlo-parameters.md)
defers monitoring the logic rail pending evidence of risk.

| Case | Drive rail | Logic rail | IN |
|---|---|---|---|
| `absent` | Ramp in 100 µs | Held at 0 V | 0 V |
| `collapse-low` | Valid throughout | 3.3 V for 100 µs, falls to zero over 100 µs, stays there for 100 ms | 0 V |
| `collapse-high` | Same | Same | Held externally at 3.3 V, including after collapse |
| `late-rise` | Ramp in 100 µs | Zero until 1 ms, rises to 3.3 V over 100 µs | 0 V |
| `control` | Ramp in 100 µs | 3.3 V throughout | 0 V |
| `absent-fast`, `absent-slow` | Ramp in 10 µs or 1 ms | Held at 0 V | 0 V |
| `open` | Ramp in 100 µs | 1 GΩ to ground, no logic-rail voltage source | 0 V |
| `collapse-low-hold` | Valid throughout | Same as `collapse-low`, then zero for 1 s | 0 V |

The first five cases each sweep tt/ff/ss/fs/sf, −40/27/125 °C and
4.5/5.0/5.5 V on the drive rail. The three sensitivity cases use tt,
27 °C and 5 V. The hold case repeats `collapse-low` at ff/sf/ss,
27/125 °C and the three rails: the 100 ms grid left `x1.ncb` still
climbing at 27 °C for `ff`, and the hot points are the ones this study
set out to resolve. All eight decks include the same assembled DUT, ground tie,
model switches and output load. The simulator solves the initial DC
operating point. Neither latch node has an imposed initial condition.

## Read the measurements

The report samples `OUT`, `IN_DRV`, `x1.nca`, `x1.ncb`, `x3.lockout`,
both rails and the input at the end of every run. The late-rise case also
samples just before and after logic power-up. Collapse cases sample at the
start and end of the fall and after 0.1, 1 and 10 ms at zero, the hold
case again after 100 ms. Compare the latch voltages across those decades.
The 100 ms hold spans the delayed change seen at the nominal corner;
`collapse-low-hold` extends it by one decade. Extend the observation
again if late drift still leaves the off-state outcome unresolved. After
the 1 s hold no point of `collapse-low` is unresolved; the `tt` and `fs`
points at 125 °C, which it did not run, showed no drift at 100 ms.

The excursion window is 0–2 ms for startups and 0.1–100.2 ms for collapse
(1000.2 ms for the hold case), so time spent high before the collapse
begins is excluded. Each report
contains the peak voltage, its time, and all interpolated crossings of
the harness's 0.5 V output-low proxy. `klt/excursions.py` gives the
duration of the **continuous excursion containing the peak** at each point.
An excursion reaching either window boundary is clipped there. Zero
duration means the peak stayed within the proxy. Only the valid-logic
control grades peak voltage against this level. The other sequences
characterize behavior outside the specified logic supply range.

## Reproduce

From `sim/gate-driver-logic-rail/klt/`, these commands regenerate the
requests and run the 228-point grid and the 18-point hold on the batch fleet,
one job per request so each needs a single admission. Keep the per-request
envelopes and job receipts with the new dated record.

```sh
python3 gen_requests.py
mkdir -p .klt
run_dir=$(mktemp -d .klt/rail-grid.XXXXXX)
for request in request-*.json; do
    name=${request%.json}
    klt sim "$request" --backend batch --wait-for-capacity 600 --max-units-per-job 45 \
        --outdir "$run_dir/$name" --report-out "$run_dir/$name.json" || exit 1
    python3 excursions.py "$request" "$run_dir/$name.json" > "$run_dir/$name.csv" || exit 1
done
```

A refused submit leaves its job pending ([klayout-tools#11029](https://github.com/2AMLogic/klayout-tools/issues/11029));
cancel it with `klt sim --cancel <job-id>` before retrying, so it does not
hold fleet budget.

`klt/summarize.py` renders the dated record's tables from the reports:
`python3 summarize.py "$run_dir" --prefix request- --points` during a run, or
`python3 summarize.py envelopes --prefix <record-id>- --points` on the
committed envelopes.

## Records

- [20261221-195400-bb208aa9](records/20261221-195400-bb208aa9.md): the eight
  cases at tt / 27 °C / 5.0 V, run locally.
- [20261226-001740-2b04d494](records/20261226-001740-2b04d494.md) gives the corrected
  interpretation of the 228-point grid. The [original fleet record](records/20261225-232539-75c88ca8.md)
  contains the per-point tables and job receipts, and names `collapse-low-hold`
  as not run.
- [20261226-085808-a4a251c4](records/20261226-085808-a4a251c4.md): the 1 s hold,
  `collapse-low-hold`, 18 points on the batch fleet. The three `ff` points at
  27 °C settle without switching (`x1.ncb` stops at 1.07 to 1.43 V), the nine
  125 °C points stay low, and the points that switched within 100 ms stay at
  the drive rail. No point changes state after 100 ms, and the run agrees
  with the grid at every shared sample.

For a one-corner bench check, generate the same eight requests restricted
to tt / 27 °C / 5 V. For example, reproduce the drive-first result with

```sh
python3 gen_requests.py --nominal
klt sim .klt/request-absent.json --backend local --report-out .klt/absent.json
python3 excursions.py .klt/request-absent.json .klt/absent.json
```
