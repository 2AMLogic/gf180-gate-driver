#!/usr/bin/env python3
"""Emit the `klt pex` testbench requests for T1 item 7 (issue #369). Deterministic.

    python3 sim/gate-driver-core-drive-with-uvlo/klt/pex/gen_pex_requests.py

Builds both requests with the schematic bench's request builder and selects
probes for the flat extracted DUT. The builder is ``harness.klt_drive``'s
``schematic_request`` (issue #778), imported directly and handed this bench's
own manifest: it is the builder ``../gen_requests.py`` builds the item-5
shards with, so the corner construction, transient command and measurement
set are the schematic bench's. It uses the un-sharded 45 + 15 corner matrices at
the plain `spec/gate-driver.md` Sec.3 bounds -- NOT the seven DR-0016 / DR-0020
shards that `gen_requests.main()` emits for item 5. Those shards relax two bounds at
three corners; the Sec.3 bounds used here are the stricter of the two, so nothing is
relaxed. Whether item 7 should adopt the shards is an open spec/verification
question, not something this generator decides. The sweep axes are the harness's
own grid (sim/harness/klt_drive.py, issue #731), not restated here.

`netlist` is re-pointed at ./body.spice, whose single `.include` is dut.spice, the
schematic DUT wrapped as `.subckt gate_driver_core` and instantiated as `xdut` --
the swap point `klt pex` re-points at the extracted netlist.
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))  # sim/, for the harness package
from harness import klt_drive  # noqa: E402
from harness.klt_request import write_request  # noqa: E402


def main():
    # The schematic bench's manifest grades and times these requests too: its
    # klt/ directory is the PEX generator's parent.
    tb = klt_drive.manifest(HERE.parent)
    # The un-sharded 45 + 15 corner matrices at the plain spec/gate-driver.md Sec.3
    # bounds -- equal source and sink minimums, no corner-scoped exception. See the
    # module docstring for why the DR-0016 / DR-0020 shards are deliberately not used.
    for tier, supply, hosts in (
        ("nominal", klt_drive.nominal_supply_v(), 15),
        ("stretch", klt_drive.stretch_supply_v(), 5),
    ):
        req = klt_drive.schematic_request(
            tb,
            klt_drive.PROCESSES,
            klt_drive.TEMPS_C,
            supply["vsup_logic"],
            supply["vsup_drv"],
            tier,
        )
        req["netlist"] = "body.spice"
        req["measurements"] = klt_drive.pex_measurements(req["measurements"])
        # klt pex has no --hosts flag; shard via the request so each job fits the
        # fleet's whole-job ceiling and survives a Spot reclaim.
        req.setdefault("remote", {})["hosts"] = hosts
        write_request(HERE / f"request-{tier}.json", req)


if __name__ == "__main__":
    main()
