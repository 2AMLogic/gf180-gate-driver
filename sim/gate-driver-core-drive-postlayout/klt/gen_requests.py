#!/usr/bin/env python3
"""Emit the `klt sim` requests for gate-driver-core-drive-postlayout (issue #560). Deterministic.

    python3 sim/gate-driver-core-drive-postlayout/klt/gen_requests.py

Writes four requests -- nominal and 6 V stretch, each against both extracted
DUTs (body.spice -> layout/lvs/gate_driver_core.extracted.spice, body-rc.spice
-> layout/lvs/gate_driver_core.extracted-rc.spice):

  * request-nominal.json / request-nominal-rc.json: the 45-point +/-10 %
    tied-rail matrix (5 processes x 3 temperatures x 3 rail points), nominal
    bounds.
  * request-stretch.json / request-stretch-rc.json: the 15-point 6 V stretch
    rail (5 x 3 x 1), stretch bounds. `measurements[].limits` is min/max only
    and applies to every corner of a request, so the 6 V rows -- the only
    points the stretch tier applies to (sim/README.md "Two-tier checks") --
    get their own request; the union of the two requests is exactly the
    harness grid's 45 + 15 points, each once.

Every bound is read from ../testbench/tb.json's `checks` at generate time,
never re-typed (issue #686): each measurement's min and max are selected by
its own name, a check's `stretch` override replaces only the sides it names
(an omitted side inherits the nominal bound), and a check without an override
keeps its nominal bound in the stretch request too (20 checks; four with a
`stretch` override: tpdlh_s, tpdhl_s, ipeak_source_a, ipeak_sink_a). A check
no measurement carries fails the run rather than leaving the request one
bound short of its manifest. No corner-scoped decision record is imported:
unlike the schematic item-5 shards (../../gate-driver-core-drive-with-uvlo/klt/),
DR-0016 / DR-0020 live in that facet's record narrative, not in this facet's
tb.json -- so the stretch sink bound is 1 A even at ss/sf 125 C and the
nominal source bound is 0.5 A even at ss / -40 C / low line, the same
un-sharded policy as the PEX requests
(../../gate-driver-core-drive-with-uvlo/klt/pex/, signoff item 7).

Measurements follow the schematic-facet method signoff Item 5 records
(verification/signoff/README.md): crossings on the rail-normalised monitors
(vin_n, vout_n) rather than the harness's measured-swing thresholds, the IN
pulse built from a unit pulse scaled by v(VDD_LOGIC), and the flat extracted
probe names (v(x2_n1)..v(x2_n5)) the deck-level DUT .include preserves.
vin_max_v / vin_min_v are carried ungraded (informational columns of this
facet's records; no tb.json check). See this directory's README.md.

The process axis and the engine/models/batch/options envelope are not defined
here: both come from sim/harness/klt_request.py, shared with the other
generators (issue #441). sim/test_gen_requests.py pins that this script still
reproduces its committed request bytes and that the effective limits still
equal the tb.json checks.

The corner axes, base measurement table, request builder, and four-file
writer are shared with the with-uvlo post-layout facet (issue #584): that
generator loads this module by path and passes its three 200 ns UVLO FIND
probes as ``extra_measurements``. The six timing and peak-current rows come
from sim/harness/klt_drive.py, shared with the schematic drive generator.
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))  # sim/, for the harness package
from harness import klt_request  # noqa: E402
from harness.klt_drive import drive_measurement_rows  # noqa: E402

# The full five-corner MOS axis and temperature grid of the harness records,
# in the order the committed request-*.json files carry them.
PROCESSES = ["tt", "ff", "ss", "fs", "sf"]
TEMPS_C = [-40.0, 27.0, 125.0]

# The harness's tied two-rail grid (corners.DEFAULT_RAILS): vlogic/vdrv swept
# together at low/nominal/high, plus vdrv's opt-in 6 V stretch extra.
NOMINAL_VLOGIC = [2.97, 3.3, 3.63]
NOMINAL_VDRV = [4.5, 5.0, 5.5]
STRETCH_VLOGIC = [3.3]
STRETCH_VDRV = [6.0]


def manifest(klt_dir):
    """The harness manifest whose `checks` grade the requests of ``klt_dir``.

    ``../testbench/tb.json`` relative to ``klt_dir``: this facet's own when
    the script runs here, the with-uvlo facet's own when its generator hands
    this writer its directory (issue #584) -- each bench's requests are
    graded by its own manifest.
    """
    return json.loads((klt_dir / ".." / "testbench" / "tb.json").read_text())


def effective_limits(check, stretch):
    """Read each bound at this tier, inheriting any side the override omits."""
    if stretch:
        check = {**check, **(check.get("stretch") or {})}
    return {k: v for k, v in check.items() if k in ("min", "max") and v is not None}


def measurements(tb, stretch, extra_measurements=()):
    """The tb.json checks as klt measurements, at this tier's bounds.

    Match each row to its manifest check by measurement name. A row stays
    ungraded when its check is absent or supplies no bound at this tier.
    Facet-specific rows, such as the three UVLO probes, follow the base
    rows and receive their limits from the same manifest.
    """
    meas = drive_measurement_rows()

    def add_voltage(name, expr):
        meas.append({"name": name, "unit": "V", "expr": expr})

    # tb.json sanity and spec Sec.2.3 gate-ceiling rows: every check carried
    # at its own bound, probing the flat extracted node names.
    add_voltage("vout_max_v", "vecmax(v(OUT))")
    add_voltage("vout_min_v", "vecmin(v(OUT))")
    # measured columns of this facet's records without a tb.json check
    add_voltage("vin_max_v", "vecmax(v(IN))")
    add_voltage("vin_min_v", "vecmin(v(IN))")
    add_voltage("indrv_max_v", "vecmax(v(IN_DRV))")
    add_voltage("indrv_min_v", "vecmin(v(IN_DRV))")
    for i in range(1, 6):
        add_voltage(f"n{i}_max_v", f"vecmax(v(x2_n{i}))")
        add_voltage(f"n{i}_min_v", f"vecmin(v(x2_n{i}))")
    for extra in extra_measurements:
        if "limits" in extra:
            raise SystemExit(
                f"{extra['name']}: extra measurements carry no limits; "
                "tb.json grades them by name or they ride ungraded"
            )
        meas.append(dict(extra))

    checks = tb["checks"]
    uncarried = set(checks) - {m["name"] for m in meas}
    if uncarried:
        raise SystemExit(
            f"tb.json checks no request measurement carries: {sorted(uncarried)}"
        )
    for row in meas:
        limits = effective_limits(checks.get(row["name"], {}), stretch)
        if limits:
            row["limits"] = limits
    return meas


def request(netlist, tb, stretch, extra_measurements=()):
    vlogic, vdrv = (
        (STRETCH_VLOGIC, STRETCH_VDRV) if stretch
        else (NOMINAL_VLOGIC, NOMINAL_VDRV)
    )
    return klt_request.envelope(
        netlist,
        {
            "process": klt_request.process_entries(PROCESSES),
            "temperature_c": TEMPS_C,
            "supply_v": {"vsup_logic": vlogic, "vsup_drv": vdrv},
        },
        {"kind": "tran", "args": "0.1n 700n"},
        measurements(tb, stretch, extra_measurements),
    )


def write_requests(out_dir, extra_measurements=()):
    """Write the four request-{tier}{suffix}.json files into ``out_dir``.

    The bounds come from the ``testbench/tb.json`` beside ``out_dir`` -- this
    facet's own when this script runs, the with-uvlo facet's own when its
    generator reuses the writer through ``extra_measurements`` (issue #584),
    so the file set stays in lockstep while each bench is graded by its own
    manifest, and regenerating after a manifest edit is enough to move its
    requests (issue #686).
    """
    tb = manifest(out_dir)
    for body, suffix in (("body.spice", ""), ("body-rc.spice", "-rc")):
        for tier in ("nominal", "stretch"):
            name = f"request-{tier}{suffix}.json"
            (out_dir / name).write_text(
                json.dumps(
                    request(body, tb, tier == "stretch", extra_measurements),
                    indent=2,
                )
                + "\n"
            )


def main():
    write_requests(HERE)


if __name__ == "__main__":
    main()
