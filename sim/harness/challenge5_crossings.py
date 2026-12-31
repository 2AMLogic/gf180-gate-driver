"""Pin crossings and timing intervals for the Challenge #5 two-point check."""

IN_RISE_50 = "in_rise_50pct"
IN_FALL_50 = "in_fall_50pct"
OUT_RISE_10 = "out_rise_10pct"
OUT_RISE_50 = "out_rise_50pct"
OUT_RISE_90 = "out_rise_90pct"
OUT_FALL_90 = "out_fall_90pct"
OUT_FALL_50 = "out_fall_50pct"
OUT_FALL_10 = "out_fall_10pct"

# Request order: (report label, pin, reference rail, fraction, edge).
CROSSING_ROWS = (
    (IN_RISE_50, "IN", "vlogic", 0.5, "rise"),
    (IN_FALL_50, "IN", "vlogic", 0.5, "fall"),
    (OUT_RISE_10, "OUT", "vdrv", 0.1, "rise"),
    (OUT_RISE_50, "OUT", "vdrv", 0.5, "rise"),
    (OUT_RISE_90, "OUT", "vdrv", 0.9, "rise"),
    (OUT_FALL_90, "OUT", "vdrv", 0.9, "fall"),
    (OUT_FALL_50, "OUT", "vdrv", 0.5, "fall"),
    (OUT_FALL_10, "OUT", "vdrv", 0.1, "fall"),
)

# Each timing card in report order, with its independently measured start and end.
CHECK_INTERVALS = {
    "trise_s": (OUT_RISE_10, OUT_RISE_90),
    "tfall_s": (OUT_FALL_90, OUT_FALL_10),
    "tpdlh_s": (IN_RISE_50, OUT_RISE_50),
    "tpdhl_s": (IN_FALL_50, OUT_FALL_50),
}
TIMING_ROWS = tuple(CHECK_INTERVALS)
