#!/usr/bin/env python3
"""Prove the committed ``status: match`` LVS verdict is not vacuous.

The sibling of ``layout/drc/deck_negative_control.py``, for the LVS half of
the flow. A netlist comparison that reports ``match`` is only evidence if the
same comparison would report ``mismatch`` against a reference that genuinely
disagrees with the layout. This script builds that disagreement mechanically
-- it deletes **one** device card from the generated reference netlist,
leaving everything else byte-identical -- re-runs the same ``klt lvs`` engine
against the same extracted layout, and asserts the comparator notices.

That single-device perturbation is deliberately the smallest one available:
if `klt lvs` catches a 963-vs-962 device delta, it is comparing device by
device rather than pattern-matching a summary.  The expected count is read
off the reference itself rather than written down here, so this control keeps
stating "one fewer than whatever the schematic has" as the design changes.

The comparison is shared, not copied: the control calls
``run_lvs.run_lvs_comparison`` -- the function that writes the ``klt lvs``
request, runs the command with its accepted exit codes and stores the report
for the runner's own CLI -- with the ``klt`` it resolved and the perturbed
reference, and grades the record that function returns once the report is
stored (issue #1022). The two entry points therefore cannot run different
comparison commands, request serializations or exit-code contracts.

The perturbed reference is written under ``layout/build/`` (git-ignored
generator scratch, ``layout/README.md``); the **report** is committed under
``layout/lvs/reports/negative-control/`` -- logically; the bytes are stored in
the artifact store (``layout/common/signoff_store.py``, issue #348) and git keeps
a ``manifests/artifacts/layout-lvs-negative-control-*`` manifest.

Usage (from the repo root)::

    python3 layout/lvs/lvs_negative_control.py

Exit codes: 0 the comparator flagged the perturbed reference as expected,
1 it did not (or a tool/PDK prerequisite is missing) -- a 1 invalidates the
sibling ``status: match`` report until explained.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "layout" / "common"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import control_verdict  # noqa: E402
import klt_env  # noqa: E402
import klt_report  # noqa: E402
import run_lvs  # noqa: E402
import signoff_store  # noqa: E402

BUILD_DIR = REPO_ROOT / "layout" / "build"
PERTURBED = BUILD_DIR / "gate_driver_core.ref.one-device-short.spice"
REPORTS_DIR = REPO_ROOT / "layout" / "lvs" / "reports" / "negative-control"
GDS = REPO_ROOT / "layout" / "gate_driver_core.gds"
TOP = "gate_driver_core"
DECK = "gf180mcu"

#: The one device card removed from the reference. Any single card would do;
#: naming it explicitly keeps the control reproducible rather than dependent
#: on file order.
DROPPED_DEVICE = "Mx2_XMN6_0"


def main() -> int:
    klt = klt_env.require_klt()
    signoff_store.preflight_or_exit(REPO_ROOT)
    # The runner's own reference, so the control perturbs the file the
    # sibling verdict compared against (issue #2367).
    reference = run_lvs.REFERENCE
    if not reference.exists():
        print(
            f"error: {reference} does not exist -- run "
            "layout/lvs/make_reference.py first",
            file=sys.stderr,
        )
        return 1

    BUILD_DIR.mkdir(parents=True, exist_ok=True)

    kept, dropped, retained = [], 0, 0
    for line in reference.read_text().splitlines():
        name = line.split(" ", 1)[0]
        if name == DROPPED_DEVICE:
            dropped += 1
            continue
        # Every reference device card, whichever class -- this must mirror the
        # device classes klt counts in `counts.devices.reference`: `M...`
        # transistors, (since issue #166) `C...` MiM capacitors, and `R...`
        # resistors (issue #359).  Counted rather than
        # hard-coded so this control states "one fewer than whatever the
        # reference has" -- a count baked in here would have to be edited every
        # time the schematic gains a device, and would fail *this* control
        # rather than the thing it is meant to be watching.
        if re.fullmatch(r"[MCR]\S+", name):
            retained += 1
        kept.append(line)
    if dropped != 1:
        print(
            f"error: expected exactly one {DROPPED_DEVICE} card in "
            f"{reference.name}, found {dropped} -- update DROPPED_DEVICE",
            file=sys.stderr,
        )
        return 1
    PERTURBED.write_text("\n".join(kept) + "\n")
    original = retained + 1

    bench = "layout-lvs-negative-control"
    record_id = signoff_store.new_record_id(REPO_ROOT, bench, REPORTS_DIR)
    stage = signoff_store.stage_dir(REPO_ROOT, bench, record_id)
    try:
        record = run_lvs.run_lvs_comparison(
            klt,
            stage=stage,
            record_id=record_id,
            gds_path=GDS,
            reference=PERTURBED,
            deck=DECK,
            top=TOP,
            bench=bench,
            reports_dir=REPORTS_DIR,
            store_envelope=True,
        )
    except klt_report.KltRunError:
        return 1

    payload = record.payload
    print(f"record id      : {record_id}")
    print(f"dropped device : {DROPPED_DEVICE} (1 of {original} reference cards)")
    print(f"status         : {payload['status']}")
    print(f"mismatch_count : {payload['mismatch_count']}")
    print(f"manifest       : {record.manifest.relative_to(REPO_ROOT)}")

    failures = []
    if payload["status"] != "mismatch":
        failures.append(f"expected status 'mismatch', got {payload['status']!r}")
    if payload["category_counts"].get("device.unmatched", 0) < 1:
        failures.append(
            "expected at least one 'device.unmatched' finding, got "
            f"{payload['category_counts']!r}"
        )
    if payload["counts"]["devices"]["reference"] != retained:
        failures.append(
            f"expected {retained} reference devices after the drop, got "
            f"{payload['counts']['devices']['reference']}"
        )
    return control_verdict.control_verdict(
        failures,
        invalidates=(
            "The comparator did not notice a missing device -- a "
            "'status: match' report produced this way is not evidence until "
            "this is explained."
        ),
        confirms=(
            f"ok: dropping one of {original} reference devices flips the verdict "
            "to 'mismatch' with a device.unmatched finding -- 'status: match' on "
            "the block is a real verdict"
        ),
    )


if __name__ == "__main__":
    raise SystemExit(main())
