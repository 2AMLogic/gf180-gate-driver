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

The first five cases each sweep tt/ff/ss/fs/sf, −40/27/125 °C and
4.5/5.0/5.5 V on the drive rail. The three sensitivity cases use tt,
27 °C and 5 V. All eight decks include the same assembled DUT, ground tie,
model switches and output load. The simulator solves the initial DC
operating point. Neither latch node has an imposed initial condition.

## Read the measurements

The report samples `OUT`, `IN_DRV`, `x1.nca`, `x1.ncb`, `x3.lockout`,
both rails and the input at the end of every run. The late-rise case also
samples just before and after logic power-up. Collapse cases sample at the
start and end of the fall and after 0.1, 1, 10 and 100 ms at zero. Compare
the latch voltages across those decades, especially at 125 °C. The
100 ms hold spans the delayed change seen at the nominal corner. Extend
the observation if late drift still leaves the off-state outcome unresolved.

The excursion window is 0–2 ms for startups and 0.1–100.2 ms for collapse,
so time spent high before the collapse begins is excluded. Each report
contains the peak voltage, its time, and all interpolated crossings of
the harness's 0.5 V output-low proxy. `klt/excursions.py` gives the
duration of the **continuous excursion containing the peak** at each point.
An excursion reaching either window boundary is clipped there. Zero
duration means the peak stayed within the proxy. Only the valid-logic
control grades peak voltage against this level. The other sequences
characterize behavior outside the specified logic supply range.

## Reproduce

From `sim/gate-driver-logic-rail/klt/`, these commands regenerate the
requests and run the 228 points on a batch-capable worker. Keep the
per-request envelopes and job receipts with the new dated record.

```sh
python3 gen_requests.py
mkdir -p .klt
run_dir=$(mktemp -d .klt/rail-grid.XXXXXX)
for request in request-*.json; do
    name=${request%.json}
    klt sim "$request" --backend batch --wait-for-capacity 600 \
        --outdir "$run_dir/$name" --report-out "$run_dir/$name.json" || exit 1
    python3 excursions.py "$request" "$run_dir/$name.json" > "$run_dir/$name.csv" || exit 1
done
```

For a one-corner bench check, generate the same eight requests restricted
to tt / 27 °C / 5 V. For example, reproduce the drive-first result with

```sh
python3 gen_requests.py --nominal
klt sim .klt/request-absent.json --backend local --report-out .klt/absent.json
python3 excursions.py .klt/request-absent.json .klt/absent.json
```
