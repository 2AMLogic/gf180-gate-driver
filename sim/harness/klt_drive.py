"""Shared timing and peak-current measurements for gate-driver KLT requests."""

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
