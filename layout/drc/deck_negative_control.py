#!/usr/bin/env python3
"""Prove the committed ``status: clean`` DRC verdict is not vacuous.

A clean DRC report is only evidence if the deck it was produced with would
have *flagged* something. This script produces that control: it draws a
deliberately illegal fixture with ``klt draw`` -- two Metal1 rectangles
0.05 um apart, against gf180mcu's 0.23 um ``metal1.space.1`` minimum -- runs
the **same** deck through the **same** ``layout/drc/run_drc.py`` run the
block's own report was produced with, and asserts the expected rule fires.

The run is shared, not re-invoked: the control calls ``run_drc.run_drc`` --
the function the runner's own CLI entry point calls -- with the ``klt`` it
resolved for the draw, and grades the record that function returns once the
report is stored (issue #1012). The DRC leg therefore cannot run a different
``klt`` than the draw did, and the verdict cannot depend on the runner's
summary wording or on re-reading a report path scraped from stdout.

``klt draw`` is the documented way to build such a fixture (``docs/cli/draw.md``:
"so a DRC flow's negative case (a known-bad fixture that must come back
flagged) can be produced with klt alone"); it applies no rule checking, so the
illegal geometry survives to the checker.

The fixture GDS is written under ``layout/build/`` (git-ignored generator
scratch, ``layout/README.md``) and is byte-reproducible from this script, so
nothing binary needs committing to reproduce the control. The **report** is
stored (``--store-envelope``): bytes in the artifact store, a manifest
under ``manifests/artifacts/layout-drc-deck-negative-control-*`` in git.

Usage (from the repo root)::

    python3 layout/drc/deck_negative_control.py

Exit codes: 0 the deck flagged the fixture as expected, 1 it did not (or a
tool/PDK prerequisite is missing) -- a 1 invalidates the sibling
``status: clean`` report until explained, which is the whole point.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "layout" / "common"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import control_verdict  # noqa: E402
import klt_env  # noqa: E402
import klt_report  # noqa: E402
import run_drc  # noqa: E402
import signoff_store  # noqa: E402

BUILD_DIR = REPO_ROOT / "layout" / "build"
FIXTURE_GDS = BUILD_DIR / "drc-negative-control.gds"
FIXTURE_NAME = "deck-negative-control"

#: Metal1 (34/0), two rectangles 0.05 um apart. gf180mcu's metal1.space.1
#: minimum is 0.23 um, so exactly one spacing violation must be reported.
FIXTURE_SHAPES = {
    "shapes": [
        {"layer": [34, 0], "rect_um": [0, 0, 1, 1]},
        {"layer": [34, 0], "rect_um": [1.05, 0, 2.05, 1]},
    ]
}
EXPECTED_RULE = "metal1.space.1"


def main() -> int:
    klt = klt_env.require_klt()

    BUILD_DIR.mkdir(parents=True, exist_ok=True)
    try:
        klt_report.run_klt(
            REPO_ROOT,
            [
                klt, "draw",
                "--params", json.dumps(FIXTURE_SHAPES),
                "--cell-name", "drc_negative_control",
                "-o", str(FIXTURE_GDS),
                "--format", "json",
            ],
        )
    except klt_report.KltRunError:
        return 1

    try:
        signoff_store.preflight_or_exit(REPO_ROOT)
        record = run_drc.run_drc(
            klt, FIXTURE_GDS, fixture=FIXTURE_NAME, store_envelope=True
        )
    except (klt_report.KltRunError, SystemExit):
        return 1

    payload = record.payload
    failures = []
    if payload["status"] != "violations":
        failures.append(f"expected status 'violations', got {payload['status']!r}")
    if payload["rule_counts"].get(EXPECTED_RULE) != 1:
        failures.append(
            f"expected exactly one {EXPECTED_RULE} violation, got "
            f"{payload['rule_counts']!r}"
        )
    return control_verdict.control_verdict(
        failures,
        invalidates=(
            "The gf180mcu deck did not flag a fixture it must flag -- a "
            "'status: clean' report produced with this deck is not evidence "
            "until this is explained."
        ),
        confirms=(
            f"ok: the gf180mcu deck flagged the known-bad fixture "
            f"({EXPECTED_RULE} x1) -- 'status: clean' on the block is a real verdict"
        ),
    )


if __name__ == "__main__":
    raise SystemExit(main())
