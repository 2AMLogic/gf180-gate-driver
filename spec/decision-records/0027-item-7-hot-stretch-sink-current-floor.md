# 0027: Grade T1 item 7's two hot stretch sink-current rows at decision record 0016's 0.85 A floor, as item 5 already does

- **Status**: proposed
- **Date**: 2026-12-21
- **Decided by**: Builder agent, issue #1200 (draft — **awaiting operator
  ratification**)
- **Extends**: decision record 0016, by saying how T1 item 7 reads it.
  **Does not reopen or amend** 0016, 0019 or 0020, and **changes no bound**
  in `spec/gate-driver.md`. Nothing here takes effect until the operator
  ratifies it. Merging the PR that adds this file does not ratify it, and no
  request, report or grading file changes with it.

## Context

Items 5 and 7 of the T1 checklist (tracker #370) grade the same six drive
measurements at the same 60 corners, but not against the same bounds. At
three corners item 5 uses a bound from a ratified decision record and item 7
does not. This record is about two of the three, the hot stretch corners,
where the two items read peak sink current like this:

- **Item 5** (`klt sim`, schematic) grades the spec as ratified. Issue #376
  asked for envelopes that "grade the spec as ratified (§3 plus decision
  records 0016 and 0020) rather than §3 alone", so
  `sim/gate-driver-core-drive-with-uvlo/klt/request-stretch-hot-slow.json`
  carries `ipeak_sink_a` ≥ 0.85 A for `ss` and `sf` at 125 °C on the 6 V
  stretch rail.
- **Item 7** (`klt pex`, schematic against extracted) grades all 15 stretch
  corners at the plain §3 stretch bound, `ipeak_sink_a` ≥ 1.00 A. Its
  generator leaves the choice open: "Whether item 7 should adopt the shards
  is an open spec/verification question, not something this generator decides"
  (`sim/gate-driver-core-drive-with-uvlo/klt/pex/gen_pex_requests.py`, lines
  12–16; issue #695 documented the difference for readers).

Nobody has decided that question. It now matters, because the December PEX
report — the one `verification/signoff/manifest.json` cites for item 7,
`verification/signoff/pex-report-gate_driver_core-15fa5b645815-klt0.10.1.dev157-g08a0865f98be.json`
(klt `0.10.1.dev157+g08a0865f98be`, GDS `15fa5b64…`, 60 corners, 420 delta
rows) — reads **403 pass, 5 fail, 12 error**, and two of the five failures are
exactly decision record 0016's two corners. At 3.30 V logic, 6.00 V drive and
125 °C:

| Corner | Leg | `ipeak_sink_a` | Against 1.00 A (§3 stretch) | Against 0.85 A (record 0016) |
|---|---|---|---|---|
| `ss` | schematic | 0.8776 A | fail, −122.4 mA (−12.24 %) | pass, +27.6 mA (+3.25 %) |
| `ss` | extracted | 0.8668 A | fail, −133.2 mA (−13.32 %) | pass, +16.8 mA (+1.97 %) |
| `sf` | schematic | 0.9221 A | fail, −77.9 mA (−7.79 %) | pass, +72.1 mA (+8.48 %) |
| `sf` | extracted | 0.9200 A | fail, −80.0 mA (−8.00 %) | pass, +70.0 mA (+8.23 %) |

(Recorded values: 0.87758759402, 0.8667596473, 0.92210457656 and
0.91995916291 A.) All four miss the 1.00 A target and all four clear the
0.85 A floor.

These two rows do not depend on the UVLO work. The other three failures and
all twelve errors sit at the 2.97 V / 4.50 V low-line point at `ss` and `sf`,
the lockout and clamp question (decision records 0018 and 0020, proposed
record 0022, issue #1184). A UVLO redesign that clears every one of those
leaves these two rows failing.

What decision record 0016 does and does not settle: it bounds stretch peak
sink current at ≥ 0.85 A at exactly these two corners, on schematic and
post-layout evidence, and makes a value below 0.85 A at either corner "a new
finding". It also keeps the harness's 1 A check in force, and
`spec/gate-driver.md` §3 says those corners "continue to report FAIL by
design". It was written before this block was graded by `klt signoff` (issue
#239) and says nothing about how a tier item grades. Issue #376 answered that
for item 5 only.

## Evidence: an offline projection, not a grading result

Nothing was simulated or re-graded for this record. The projection re-reads
the report above (stdlib only, from the repository root):

```bash
python3 -I verification/signoff/item7_dr0016_projection.py
```

With no argument the script reads whichever report the manifest cites for
item 7. Once that citation moves on, `--report` with the path above
reproduces this record's numbers.

The script takes each row's limits from the two requests the report hashed
(refusing a request that no longer matches the recorded `request_sha256`). As
a control it first re-grades all 420 rows at those limits alone, and refuses
to go on unless that reproduces the three recorded statuses of every row. It
then changes one bound: `request-stretch.ipeak_sink_a` at the two corners
above is graded at 0.85 A on both legs.

| | pass | fail | error |
|---|---|---|---|
| **Official** (the report, the result of record) | 403 | 5 | 12 |
| *Projection* (this record's rule applied offline) | 405 | 3 | 12 |

- Exactly two rows move, fail to pass: `request-stretch.ipeak_sink_a` at
  `ss/vsup_drv=6.000_vsup_logic=3.300V/125C` and at
  `sf/vsup_drv=6.000_vsup_logic=3.300V/125C`.
- The other 418 rows keep their recorded classification. That includes the
  nominal cold source-current row (`ss`, 2.97 V / 4.50 V, −40 °C: 0.4994 A
  schematic, 0.4655 A extracted, still fail at 0.5 A; decision record 0020's
  floor is not part of this proposal), all 240 timing rows (the twelve
  errors unchanged), and the other 103 stretch rows, every one recorded as
  pass on both legs.

`verification/signoff/test_item7_dr0016_projection.py` pins these numbers and
the rule's limits: a leg below 0.85 A still fails the row, a leg with no value
is still an error, and no other corner, measurement or bench is touched. It
also checks the floor and the corner pair against item 5's shard and envelope.

The projection is not the official result and must not be quoted in its
place. A real item-7 run under this rule would be new evidence and could
differ.

## Decision (proposed)

If ratified: **future item-7 `klt pex` runs grade `ipeak_sink_a` on the 6 V
stretch rail at ≥ 0.85 A instead of ≥ 1.00 A at exactly two corners — `ss`
and `sf` at 125 °C, 3.30 V logic, 6.00 V drive — on both the schematic and the
extracted leg.** This is decision record 0016's bound in the one place it was
ratified for, and the bound item 5 already uses there.

- Every other row keeps its `spec/gate-driver.md` §3 bound: the other 13
  stretch corners stay at 1.00 A, and peak source current, the timing rows and
  the whole nominal rail are untouched.
- A value below 0.85 A on either leg at either corner fails the row and is a
  new finding, as decision record 0016 already requires. A leg with no value
  stays an error.
- Decision record 0020's 0.45 A floor is **not** adopted for item 7 here.
- No recorded evidence is re-graded: the December report keeps its
  403 / 5 / 12.

Ratifying settles the policy only. Encoding it means regenerating the item-7
requests and a new `klt pex` run on the batch fleet, which is new graded
evidence and separate work that follows the operator's ruling. A request
carries one limit per measurement for all of its corners, so the expected
form is item 5's: the two corners in a stretch request of their own.

## Alternatives considered

- **Keep 1.00 A at all 15 stretch corners (the present state).** This is a
  real choice, and nothing has to change to make it. Its consequences:
  - Every future item-7 report keeps flagging both rows as failed.
  - Item 7 cannot reach `met` through the UVLO work alone. Meeting 1.00 A at
    these corners needs output-stage work that is independent of the clamp
    investigation in #1184: a wider final pull-down NMOS, a re-derived taper,
    a redrawn layout with fresh DRC, LVS and extraction, a full re-run of
    every drive facet, and a re-check of the `n5` gate-ceiling exception
    (decision record 0016, "Consequences"). Record 0016 judged that
    disproportionate, and this record does not revisit that judgment.
  - Items 5 and 7 go on grading one spec row at the same two corners against
    different thresholds.
  - In its favour: post-layout evidence stays the strictest reading on file,
    and the miss against the 1 A stretch target stays a failed row, not a
    note a reader has to look up.
- **Adopt both of item 5's exceptions (0016 and 0020).** Not proposed.
  Record 0020's corner is a UVLO-locked low-line corner, part of the lockout
  question the UVLO work is addressing. This record is limited to the two
  rows that work cannot move.
- **Apply the floor to one leg, or give the extracted leg its own number.**
  Rejected. A row takes the worse of its two legs and the schematic leg fails
  1.00 A by itself, so a one-leg rule changes nothing. A new number would be
  a new bound with no ratified basis.
- **Close the gap in the design.** Decision record 0016 considered and
  deferred it. This record does not reopen that.

## Consequences

- While this is `proposed`, nothing changes. Item 7 stays `unmet` /
  `check_failed` at 403 / 5 / 12. `gen_pex_requests.py`, the committed
  requests, `manifest.json`, the PEX report and `tier-report.json` are as
  they were.
- If ratified and encoded, item 7 still does not reach `met`. On the December
  measurements three failures and twelve errors remain, all at the low-line
  `ss` / `sf` corners. The rule takes out the two failures the UVLO work
  cannot reach. By itself it does not change the T1 count.
- Bad consequence: two rows that miss the §3 stretch target stop failing in
  post-layout evidence. The shortfall then shows only in the recorded values,
  the §3 note and decision record 0016. The 0.85 A floor is what keeps the
  exception from widening.
- Bad consequence: the extracted leg sits closer to the floor than the
  evidence record 0016 was ratified on. Record 0016 quotes its tightest
  post-layout value as 0.880232 A (about 3.5 % headroom) and record 0019
  measured 0.878644 A at `ss`. The two `klt pex` extractions on file read
  lower at `ss`: 0.8637 A in the original report (klt 0.8.1, +13.7 mA,
  1.61 %) and 0.8668 A in December (+16.8 mA, 1.97 %). Both clear the floor,
  but a further drop of about 2 % would fail the row. That would be the floor
  doing its job, and the operator should expect this row to be the one that
  moves when the extraction changes.
- If the operator keeps 1.00 A, this record is not adopted, and the
  generator's "open question" sentence can cite that ruling.
- The projection script and its test describe a rule that is not in force.
  The work that encodes the rule, or a ruling against it, should retire them.
