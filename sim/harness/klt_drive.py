"""Shared timing, peak-current and UVLO measurements for gate-driver KLT requests."""

import json


def manifest(klt_dir):
    """Load the testbench manifest for this facet's KLT requests."""
    return json.loads((klt_dir / ".." / "testbench" / "tb.json").read_text())


def effective_limits(check, stretch):
    """Read each bound at this tier, inheriting any side the override omits."""
    if stretch:
        check = {**check, **(check.get("stretch") or {})}
    return {k: v for k, v in check.items() if k in ("min", "max") and v is not None}


def drive_measurement_rows():
    """Build fresh timing and current rows so each bench can apply its bounds."""
    return [
        {
            "name": "trise_s",
            "unit": "s",
            "spec_row": "rise_fall_time",
            "spice": ".meas tran trise_s TRIG v(vout_n) VAL=0.1 RISE=1 TARG v(vout_n) VAL=0.9 RISE=1",
        },
        {
            "name": "tfall_s",
            "unit": "s",
            "spec_row": "rise_fall_time",
            "spice": ".meas tran tfall_s TRIG v(vout_n) VAL=0.9 FALL=1 TARG v(vout_n) VAL=0.1 FALL=1",
        },
        {
            "name": "tpdlh_s",
            "unit": "s",
            "spec_row": "propagation_delay",
            "spice": ".meas tran tpdlh_s TRIG v(vin_n) VAL=0.5 RISE=1 TARG v(vout_n) VAL=0.5 RISE=1",
        },
        {
            "name": "tpdhl_s",
            "unit": "s",
            "spec_row": "propagation_delay",
            "spice": ".meas tran tpdhl_s TRIG v(vin_n) VAL=0.5 FALL=1 TARG v(vout_n) VAL=0.5 FALL=1",
        },
        {
            "name": "ipeak_source_a",
            "unit": "A",
            "spec_row": "peak_source_current",
            "expr": "vecmax(i(vimeas))",
        },
        {
            "name": "ipeak_sink_a",
            "unit": "A",
            "spec_row": "peak_sink_current",
            "expr": "-vecmin(i(vimeas))",
        },
    ]


def uvlo_probes(lockout_node):
    """The UVLO diagnostics sampled 200 ns into IN's first high pulse.

    tb.json analyses: lockout_at_in_high / vout_at_in_high / vdrv_at_in_high,
    decision record 0001 Decision 5 evidence. Each row is a FIND, so it
    returns a value at every corner, UVLO-locked included. ``lockout_node``
    is the name the netlist under test resolves -- the schematic's
    hierarchical ``x3.lockout``, the flat extracted deck's ``x3_lockout``.
    Rows follow request order (lockout, OUT, VDD_DRV) and carry no limits:
    which rows a bench keeps, and whether they are graded, stay the caller's.
    """
    def find(name, node):
        spice = f".meas tran {name} FIND v({node}) AT=200n"
        return {"name": name, "unit": "V", "spice": spice}

    return [
        find("uvlo_lockout_at_in_high", lockout_node),
        find("uvlo_vout_at_in_high_v", "OUT"),
        find("uvlo_vdrv_at_in_high_v", "VDD_DRV"),
    ]
