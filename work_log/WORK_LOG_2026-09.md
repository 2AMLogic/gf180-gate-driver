# Work Log Archive — 2026-09

Sections moved byte-for-byte from [WORK_LOG.md](../WORK_LOG.md) by `loom-daemon work-docs archive`.

### 2026-09-30

- **Issue #257** (closed): CI: wire test-guard-catastrophic-body-prose.sh into the Hook regression suites step
- **PR #264**: ci: wire test-guard-catastrophic-body-prose.sh into the Hook regression suites step

### 2026-09-29

- **PR #285**: chore(loom): pin docs/guard-hooks.md in resync-ignore to unblock fleet-resync
- **Issue #282** (closed): 5 of 16 .loom/hooks/tests/ suites fail at setup: they cp from a defaults/ tree this consumer repo does not ship
- **PR #284**: fix(tests): source the 5 defaults/-pathed hook suites from .loom/hooks/
- **Issue #279** (closed): Auditor: guard self-tests and repro sessions pollute guard-decisions.log, drowning real telemetry
- **PR #281**: feat(guard): LOOM_GUARD_LOG_SUPPRESS to keep test/repro fixtures out of guard-decisions.log (#279)
- **Issue #276** (closed): Finish the #258 campaign extraction: fold run_ronw_mismatch.py's private campaign layer into harness/campaign.py
- **PR #280**: refactor(sim): fold ronw's campaign layer into harness/campaign.py
- **Issue #272** (closed): Guard telemetry: unresolved-var deny on scratch write inside a heredoc body (first post-#252 recurrence, 2026-09-29)
- **PR #275**: fix(guard): two false-deny routes in worktree-write-confinement (#272)
- **Issue #263** (closed): Guard telemetry: keep-flagged confirmation — uncommitted-loss ASK family (git checkout . / git clean -fd)
- **Issue #262** (closed): Guard telemetry: stash-scope:create-redirect on worktree-internal hygiene stash (low volume)
- **Issue #261** (closed): Guard telemetry: worktree-write-confinement-unresolved-var false-positive class (5 blocks, Sep 21-23)
- **Issue #260** (closed): Guard telemetry: force-push DENY fires on guard-regression test fixtures, not real pushes
- **PR #273**: fix(guard): mask assignment-literal force-push phrases in fixture commands
- **Issue #266** (closed): sim: committed corner logs contain run-to-run nondeterministic ngspice `Reference value` lines
- **PR #270**: docs(sim): characterize ngspice Reference value corner-log nondeterminism
- **Issue #268** (closed): Remove dead code: unused _fmt_mohmmm and baseline_worst helpers, unused sys import (~9 LOC)
- **PR #269**: chore: remove dead code (_fmt_mohmmm, baseline_worst, unused sys import)
- **Issue #258** (closed): Consolidate duplicated mismatch-campaign boilerplate into sim/harness
- **PR #265**: refactor(sim): consolidate duplicated mismatch-campaign boilerplate into sim/harness

### 2026-09-23

- **Issue #254** (closed): Reusable multi-row-folded power-array generator: single-layer cross-row ties do work (mirror + nest) — correcting the 'needs a second routing layer' conclusion
- **PR #255**: Add reusable folded, cross-row-tied power-array generator (#254)
- **Issue #249** (closed): mask_ask_positional_args() shares the escaped-quote close-scan defect fixed for the catastrophic tier in #247
- **PR #253**: fix: model escaped quotes in ask-tier positional and echo mask close scans
- **Issue #248** (closed): Guard decision review: worktree-write-confinement-unresolved-var blocks the mktemp/heredoc issue-filing path
- **PR #252**: fix: resolve direct writes to bare-mktemp file stand-ins in write confinement

### 2026-09-22

- **Issue #247** (closed): Guard decision review: force-push scan false-positives when trigger text is merely quoted (refine literal masking)
- **PR #250**: fix: model escaped quotes in catastrophic positional-arg mask close scan
- **Issue #244** (closed): Guard decision: force-push-to-main literal masking misses quoted for-loop string literals (post-#134 residual)
- **PR #246**: fix(guard): mask quoted for-loop word-list literals in force-push scan

### 2026-09-21

- **Issue #242** (closed): layout/erc: add a negative control for the supply-island ERC verdict
- **PR #243**: test(layout): add ERC supply-island negative control
- **Issue #239** (closed): Commit a klt signoff block manifest so this block's T1 state is graded, not hand-read
- **PR #240**: feat(signoff): grade this block's T1 state via a klt signoff manifest
- **Issue #238** (closed): T1 item 11 (power delivery, structural): no klt erc supply spec or report in this repo
- **PR #241**: feat(layout): add klt erc supply spec and item-11 ERC evidence

### 2026-09-15

- **Issue #237** (closed): Champion: Merge-Risk Hold Digest

### 2026-09-10

- **Issue #235** (closed): sim: post-layout re-verification of the level shifter's oxide-safety claims (spec §4 cascode clamp + §5 Exception 1 `inb` bound) against the extracted gate_driver_core DUT
- **PR #236**: test: post-layout PVT re-verification of level-shifter oxide safety

### 2026-09-09

- **Issue #233** (closed): docs: refresh design/gate-driver-characterization.md to cite the 2026-08-26 complete-block post-layout (with UVLO) records
- **PR #234**: docs: refresh gate-driver-characterization.md to cite 2026-08-26 complete-block post-layout (with UVLO) records
- **Issue #22** (closed): Track the gap to T1 sim-validated / bronze (klayout-tools design-evidence tiers)

### 2026-09-08

- **Issue #232** (closed): Champion: Merge-Risk Hold Digest

### 2026-09-02

- **Issue #218** (closed): Champion: Merge-Risk Hold Digest

