# 0027: UVLO `Vbe`/`dVbe` reference — lockout response time measured; a fifth condition on adoption

- **Status**: proposed
- **Date**: 2026-12-21
- **Decided by**: Builder agent, issue #1202 (draft — **awaiting operator
  ratification**)
- **Extends**: decision record 0024 (UVLO `Vbe`/`dVbe` reference, measured),
  adding a fifth condition beside its four adoption gates. **Does not reopen
  or amend** 0001, 0018, 0023, 0024, 0025 or 0026, **does not adopt the
  reference into `design/uvlo.sch`**, and **changes no bound** in
  `spec/gate-driver.md` or decision record 0001. The 500 ns response target
  of record 0001 Decision 5 stays as ratified.

## Context

Record 0001 Decision 5 ratifies a lockout response under 500 ns, from the
rail crossing the falling threshold to `OUT` reaching its low state. The
present UVLO meets it at 107-238 ns over the 15 corners (record 0018). Record
0024's `Vbe`/`dVbe` candidate and record 0025's PDK-resistor variant were
measured only on 20 us-per-edge trip ramps, which cannot show a response
time, and none of 0024's four gates names it. The candidate changes both
things that set the delay: the divider that feeds the comparator and the node
that biases the comparator tail.

Evidence: `sim/uvlo-reference-study/README.md` ("Lockout response time"),
the two generator-produced requests `klt/request-bandgap-response.json` and
`klt/request-bandgap-pdk-r-response.json` (the sign-off response request over
each candidate's netlist, pinned byte-for-byte by
`sim/test_gen_requests.py`), and three committed `klt sim` batch envelopes
under `envelopes/20261221-59d082a-*`. Schematic only, mismatch off, 15
corners each.

## Decision

**No design change is adopted by this record.** It records the measurement
and adds a condition.

**Measured** (graded row `response_s`, limit 500 ns):

| Circuit | Corners passing | Range | Worst corner |
|---|---|---|---|
| Present UVLO (control) | 15 of 15 | 106.6-237.7 ns | `ss/-40C` |
| Ideal-resistor candidate (0024) | 15 of 15 | 58.4-161.5 ns | `ss/-40C` |
| PDK-resistor variant (0025) | **12 of 15** | 333.1-559.7 ns | `ss/125C` |

The PDK-resistor variant exceeds 500 ns at the three `ss` corners: 546.8 ns
(-40 C), 553.6 ns (27 C), 559.7 ns (125 C). Both candidates start released
and end locked out at every corner, so these are late lockouts, not missed
ones. The control reproduces the committed sign-off envelope.

**The divider tap sets the delay, not the comparator bias.** In the
PDK-resistor variant the tap takes 257-387 ns to fall through the reference,
69-78 % of the response, and it follows the `res_*` section (about -20 % at
`res_ff`, +20 % at `res_ss`) while moving under 5 ns across temperature and
the MOS corners. Everything after the tap crossing takes 74-174 ns, against
56-158 ns in the ideal-resistor candidate, whose comparator is biased from the
same node and which is faster than the present UVLO at every corner.

**Condition 5 (lockout response time), added beside 0024's four gates:** the
netlist that is adopted, with its resistors as real PDK devices in the form
they will be drawn, must pass the graded response request
(`sim/harness/klt_uvlo.py` `response()`: 6.0 V to 1.8 V in 1 ns, `OUT` below
0.5 V within 500 ns of the rail crossing 3.6 V) at all 15 corners, and must
start released and end locked out at each. Status: **not satisfied** by the
PDK-resistor variant as netlisted for gate 2; **not discharged** by the
ideal-resistor pass, which has no resistor capacitance in it.

## Alternatives considered

- **Relax the 500 ns target, or grade the candidate against a looser one** —
  rejected: the target is ratified (0001 Decision 5) and the issue holds it
  fixed. The limit in both candidate requests is the sign-off request's own.
- **Treat the ideal-resistor pass as the answer** — rejected: it shows the
  comparator and its new bias are fast enough, and nothing about the divider
  an implementation will have.
- **Declare the candidate too slow on the PDK-resistor result** — rejected as
  over-reading. The model puts half of each resistor's capacitance at each
  end, so one 24 mm `Rfb` device places about 1.0 pF directly on the tap
  (1.17 pF in all, on 306 kOhm). Two single-corner local probes at `ss/125C`
  — not fleet evidence — gave 206.8 ns with only `Rfb` made ideal and
  241.3 ns with `Rfb` netlisted as 32 series segments of the same total
  length. The failure is tied to the single-device representation of that one
  resistor, which is why the condition is stated on the netlist as drawn.
- **Measure a segmented or re-sized `Rfb` on the 15-corner grid here** — not
  done: the issue fixes the experiment to the two existing netlists, changing
  only the netlist under test. It is the natural next measurement.
- **Hand-copy the sign-off request for the two candidates** — rejected: both
  are the shared `response()` builder over a body that differs from the
  sign-off body in one `.include` line.

## Consequences

- Adopting the reference now needs five things, not four. Gate 1 (mismatch,
  record 0025) remains unsatisfied; this condition is unsatisfied for the
  only resistor-bearing netlist measured so far.
- The response time of this candidate is a property of how `Rfb` is drawn and
  netlisted, not only of its ohms. The gate-4 area proposal (record 0026)
  and any re-sizing of `Rfb` therefore have to be re-measured on the response
  request, not only on the trip grid.
- A 15-corner run with `Rfb` as the chain of units a layout would draw is the
  missing evidence. Until it exists, the two probes are an indication only.
- The response request is now a reusable regression for the candidate: two
  committed requests, each with a start-state and an end-state check, so a
  response time measured on a circuit that never released or never locked
  out cannot pass.
- `sim/test_gen_requests.py` pins two more requests; the sign-off
  `request-response.json` is byte-identical, now emitted through the shared
  builder.
- The study retains the existing design, layout and ratified requirements.
  The T1 item 10 repo-hygiene attestation is refreshed for the edit to
  `sim/harness/README.md`. Every sign-off item keeps its previous grade.
