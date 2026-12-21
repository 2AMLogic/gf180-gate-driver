#!/usr/bin/env python3
"""Emit the `klt sim` circuit bodies and requests of the IN pull-down study
(issue #1209). Deterministic.

    python3 sim/input-pulldown-study/klt/gen_requests.py

Decision record 0001 Decision 2 gives `IN` a weak on-die pull-down whenever
`VDD_LOGIC` is present, so an unplugged or high-impedance controller reads as
logic-low and `OUT` defaults to off. The assembled block has none, and `IN`
reaches three MOS gates only, so the charge an external driver leaves on the
pin is retained. This study measures the unmodified block against one
candidate on the same bench -- the live `design/netlist/gate_driver_core.spice`
included at deck level, 1 nF reference load, `uvlo` released -- under three
controller sequences, each its own body/request pair per DUT variant:

* `hi-disc`: the controller holds `IN` at the logic rail, disconnects at 1 us
  (`s1` opens, Roff 1e15 ohm) and returns its own output to 0 V at 1.1 us.
  The retained-charge case. Graded: `IN` below the ratified VIL boundary
  (0.3 x VDD_LOGIC) and `OUT` off at the end of the run. Reported: the times
  at which `IN` crosses VIL and `OUT` falls through 50 % and 10 % of the
  drive rail, and the current the controller sources while it holds `IN` high
  -- the DC load the pull-down places on it.
* `lo-disc`: the controller holds `IN` at 0 V, disconnects at 1 us and
  returns its own output to the rail at 1.1 us. Graded: `IN` never leaves
  the low band and `OUT` stays off after the disconnect.
* `driven`: the controller holds `IN` at the rail for the whole run, switch
  closed. The control: `OUT` must reach its full level with `uvlo` released.

DUT variants: `unmodified` (nothing added to `IN`), `candidate` (one
`ppolyf_u` body, `IN` to `GND_LOGIC`, sized so the PDK model realises
1.000 Mohm at `res_typical` / 27 C -- the design value this study proposes),
`nmos` (the measured alternative, a long-L `nfet_03v3` gated by
`VDD_LOGIC`), and `tradeoff` (an ideal `R` on the `corners.params` axis at
100 kohm / 1 Mohm / 10 Mohm, tt / 27 C only: the release-time versus
driven-input-loading trade the design value is chosen from). Two more
requests ride the hi-disc measurements: `hi-disc-tradeoff` over the ideal-R
body, and `cin-sensitivity` over the candidate body with the pin
capacitance `cin` swept 0.2 / 2 / 10 pF at tt / 27 C.

Every graded bound is a ratified level or a harness constant, none moved:
VIL 0.3 x VDD_LOGIC and VIH 0.7 x VDD_LOGIC (decision record 0001 Decision 2)
as the literal 0.3 / 0.7 on the rail-normalised monitor `in_n`; OUT-low
`harness/uvlo_levels.py` OUT_LOW_V and the lockout level LOCKOUT_LEVEL_V
from the same module. The 0.9 full-output level and the 0.5 OUT switching
level are this study's own reporting levels and are named as such in the
README. No release-time bound is ratified (decision record 0001 Decision 2
leaves the settling time open), so every crossing time is reported, not
graded, with `on_unreached: "null"` so the unmodified block's missing
crossing is data rather than a solver error.

The process axis, the request envelope and the measurement row come from
sim/harness/klt_request.py (issue #441), the tied nominal rail grid from
sim/harness/klt_drive.py (issue #731), and the two UVLO levels from
sim/harness/uvlo_levels.py (issue #744). The circuit bodies are rendered
here from one template so the three sequences cannot drift apart, and
sim/test_gen_requests.py pins every body and request byte for byte.
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))  # sim/, for the harness package
from harness import klt_drive  # noqa: E402
from harness.klt_request import envelope, measurement, process_entries, write_request  # noqa: E402
from harness.uvlo_levels import LOCKOUT_LEVEL_V, OUT_LOW_V  # noqa: E402

# --- ratified and shared levels -------------------------------------------------
# DR-0001 Decision 2: VIL <= 0.3 x VDD_LOGIC, VIH >= 0.7 x VDD_LOGIC. Graded on
# the rail-normalised monitor in_n, so the fraction is the literal in the card.
VIL_FRAC = 0.3
VIH_FRAC = 0.7
# This study's own levels: the drive-rail fraction OUT must reach to count as
# fully on (the driven control), and the level its falling 50 % crossing is
# reported at, the switching instant the drive facets time against.
OUT_ON_FRAC = 0.9
OUT_MID_FRAC = 0.5
OUT_OFF_FRAC = 0.1

# --- bench timing -----------------------------------------------------------------
# The sequences of the issue's scratch transient, kept: charge or hold to 1 us,
# disconnect at 1 us, the controller's own output returns at 1.1 us, and the
# run ends at 101 us with the end-state samples at 100 us. The transient runs
# to TRAN_STOP; the hold samples are taken just before the disconnect.
T_DISCONNECT = "1u"
T_DISCONNECT_EDGE = "1.001u"
T_SOURCE_RETURN = "1.1u"
T_SOURCE_RETURN_EDGE = "1.101u"
T_HOLD = "0.9u"
T_END = "100u"
# The largest timestep is 5 ns: the quantities read off this deck are us-scale
# RC releases, and a local single-corner step check (tt / 27 C / 3.3 / 5.0 V,
# ideal 1 Mohm, 2 pF) moved the IN crossing by 10 ps and the OUT crossing by
# 12 ps between 1 ns, 2 ns and 5 ns steps (README, "Method").
TRAN_ARGS = "5n 101u"
TRAN_STOP = "101u"

# The controller's own output, per sequence: (PWL of vdrv, control of s1). vdrv's
# peak is the 3.3 V nominal rail and is rescaled to the corner's logic rail by
# corners.supply_waveforms, so IN always charges to VDD_LOGIC. The switch is
# closed while ctl is above the model's Vt; each edge is 1 ns.
SEQUENCES = {
    "hi-disc": (
        f"vdrv drv_src 0 pwl(0 3.3 {T_SOURCE_RETURN} 3.3 {T_SOURCE_RETURN_EDGE} 0)",
        f"vctl ctl 0 pwl(0 5 {T_DISCONNECT} 5 {T_DISCONNECT_EDGE} 0)",
    ),
    "lo-disc": (
        f"vdrv drv_src 0 pwl(0 0 {T_SOURCE_RETURN} 0 {T_SOURCE_RETURN_EDGE} 3.3)",
        f"vctl ctl 0 pwl(0 5 {T_DISCONNECT} 5 {T_DISCONNECT_EDGE} 0)",
    ),
    "driven": (
        f"vdrv drv_src 0 pwl(0 3.3 {TRAN_STOP} 3.3)",
        "vctl ctl 0 dc 5",
    ),
}

# --- the pin capacitance and the parameter sweeps --------------------------------
# What the pin sees beyond the DUT's own gates (pad, ESD, package, board).
CIN = "2p"
CIN_SWEEP = (0.2e-12, 2e-12, 10e-12)
# The ideal-R trade, ohms, at tt / 27 C only.
RPD = 1e6
RPD_SWEEP = (1e5, 1e6, 1e7)

# --- the DUT variants: what hangs on IN ------------------------------------------
# The candidate: one ppolyf_u body, 0.42 um wide (the repo's unit resistor
# width, layout/gen_gate_driver_core.py RES_WIDTH_UM), solved so the PDK model
# realises 1.000 Mohm at res_typical / 27 C including its two modelled end
# resistors (a local .op probe, the way DR-0025 solved its geometry).
RPD_MODEL = "ppolyf_u"
RPD_WIDTH = "0.42u"
RPD_LENGTH = "1054.13u"
# The alternative measured: a minimum-width long-L nfet_03v3 gated by VDD_LOGIC,
# sized to about the candidate's hold current at tt / 27 C / 3.3 V. Its area
# params mirror the xschem-generated lines of the DUT's own thin-oxide devices.
NMOS_ALT = (
    "XMNPD IN VDD_LOGIC GND_LOGIC GND_LOGIC nfet_03v3 L=25u W=0.24u nf=1 "
    "ad='int((nf+1)/2) * W/nf * 0.18u' as='int((nf+2)/2) * W/nf * 0.18u' "
    "pd='2*int((nf+1)/2) * (W/nf + 0.18u)' ps='2*int((nf+2)/2) * (W/nf + 0.18u)' "
    "nrd='0.18u / W' nrs='0.18u / W' sa=0 sb=0 sd=0 m=1"
)

PULLDOWNS = {
    "unmodified": (
        "* Nothing hangs on IN: the block as assembled (issue #1209's control)."
    ),
    "candidate": (
        "* The candidate weak pull-down (issue #1209): one ppolyf_u body, IN to\n"
        "* GND_LOGIC, third terminal on the logic ground. 0.42 um wide, sized so the\n"
        "* PDK model realises 1.000 Mohm at res_typical / 27 C; the res_* corner\n"
        "* sections spread it +/-20 %.\n"
        f"xpd IN GND_LOGIC GND_LOGIC {RPD_MODEL} r_width={RPD_WIDTH} r_length={RPD_LENGTH}"
    ),
    "nmos": (
        "* The measured alternative, not chosen: a long-L nfet_03v3 gated by VDD_LOGIC\n"
        "* (off when the logic rail is away), sized to about the candidate's hold current\n"
        "* at tt / 27 C / 3.3 V.\n"
        f"{NMOS_ALT}"
    ),
    "tradeoff": (
        "* The trade, not a device: an ideal R on the corners.params axis, so one body\n"
        "* runs 100 kohm / 1 Mohm / 10 Mohm at tt / 27 C.\n"
        f".param rpd={RPD:g}\n"
        "rpd IN GND_LOGIC {{rpd}}"
    ),
}

# Per-unit wall-clock ceiling. The envelope's 3000 s default would put a
# 45-unit request's conservative serial bound far over the fleet's whole-job
# ceiling; one unit of this deck takes seconds, so 60 s leaves several times
# its runtime while 45 x 60 s + 120 s stays under the 3600 s ceiling.
TIMEOUT_S = 60

# The grid: the harness's five MOS corners (resistor spread live through each
# corner's res_* section) over its three temperatures, at the tied nominal
# rail points; the trade and the capacitance sweep take tt / 27 C only.
TRADE_TEMPS = (27.0,)


def supply_axis():
    """`corners.supply_v` of every request: the harness's tied nominal grid
    plus `vdrv`, the controller's own output, tied by index to the logic rail
    and rescaled to it by `corners.supply_waveforms`."""
    rails = klt_drive.nominal_supply_v()
    rails["vdrv"] = list(rails["vsup_logic"])
    return rails


def corners(process=None, temps=None, params=None):
    """The corner block every request carries: process, temperature, the rail
    axis and the `vdrv` rescaling; ``params`` adds the parameter axis the
    trade and capacitance sweeps ride."""
    block = {
        "process": process_entries(process),
        "temperature_c": list(klt_drive.TEMPS_C if temps is None else temps),
        "supply_v": supply_axis(),
        "supply_waveforms": ["vdrv"],
    }
    if params:
        block["params"] = {name: list(values) for name, values in params.items()}
    return block


def body(variant, sequence):
    """One circuit body: the shared bench around the variant's pull-down block
    and the sequence's two stimulus sources."""
    driver, control = SEQUENCES[sequence]
    docs = {
        "hi-disc": (
            "the retained-charge case: the controller holds IN at the\n"
            f"* logic rail from t=0, disconnects at {T_DISCONNECT} (s1 opens) and returns its own\n"
            f"* output to 0 V at {T_SOURCE_RETURN}."
        ),
        "lo-disc": (
            "the controller holds IN at 0 V from t=0,\n"
            f"* disconnects at {T_DISCONNECT} and returns its own output to the logic rail at\n"
            f"* {T_SOURCE_RETURN}: IN must stay low and OUT off throughout."
        ),
        "driven": (
            "the driven-high control: the\n"
            "* controller holds IN at the logic rail for the whole run and s1 never opens."
        ),
    }
    return f"""\
* input-pulldown-study (issue #1209) -- `klt sim` circuit BODY, {variant} DUT, {sequence} sequence:
* {docs[sequence]}
*
* The DUT is the live fragment design/netlist/gate_driver_core.spice (its top
* .subckt line is commented out, so x1/x2/x3 sit at this deck's top level),
* pulled in by .include so its sha256 lands in the report's
* environment.netlist_closure. The rail sources, the GND_LOGIC/GND_DRV milliohm
* tie and the 1 nF reference load behind vimeas are the drive bench's
* (../../gate-driver-core-drive-with-uvlo/klt/body.spice).
*
* The controller is vdrv, its own output; s1 connects it to IN. s1's model is
* Ron=1 ohm, Roff=1e15 ohm, so the disconnected pin leaks V/Roff (about 3 fA)
* back into the controller. cin is the pin capacitance at IN -- pad, ESD,
* package, board -- on top of the DUT's three thin-oxide gates (about 80 fF
* with the candidate's body); corners.params sweeps it in the
* cin-sensitivity request. vdrv_meas is a 0 V ammeter: i(vdrv_meas) is
* positive when the controller sources current into IN.
*
* The three supplies move together through corners.supply_v (2.97/3.3/3.63 V
* logic, 4.5/5.0/5.5 V drive); vdrv is rescaled to the logic rail by
* corners.supply_waveforms, so IN always charges to VDD_LOGIC. The monitors
* in_n and out_n are rail-normalised copies (measurement only), so the
* ratified VIL boundary, 0.3 x VDD_LOGIC, is the literal 0.3 in the cards at
* every rail point.
*
* Harness-wide transient tolerance (sim/harness/runner.py DEFAULT_TRAN_RELTOL),
* carried here, not in options.ngspice_options: the batch fleet's runner drops
* that request field (see ../../gate-driver-core-drive-with-uvlo/klt/body.spice).
.options reltol=1e-4

.param cin={CIN}

.include "design.ngspice"
.include "../../../design/netlist/gate_driver_core.spice"

vsup_logic VDD_LOGIC 0        dc 3.3
vsup_drv   VDD_DRV   0        dc 5.0
vgnd_logic GND_LOGIC 0        dc 0
rgndtie    GND_LOGIC GND_DRV  1m

{driver}
vdrv_meas drv_src drv dc 0
{control}
.model swdisc SW(Ron=1 Roff=1e15 Vt=0.5 Vh=0)
s1 IN drv ctl 0 swdisc

cin IN GND_LOGIC {{cin}}

{PULLDOWNS[variant]}

* 1 nF reference load (spec Sec.3)
vimeas OUT outcap
cload outcap GND_DRV 1n

* rail-normalised monitors (measurement only; nothing in the DUT reads them)
bvin_n in_n 0 V='v(IN)/v(VDD_LOGIC)'
bvout_n out_n 0 V='v(OUT)/v(VDD_DRV)'
"""


def hi_disc_measurements():
    """hi-disc: the end-state grades and the reported release readings."""
    return [
        measurement(
            "in_n_at_end", f"FIND v(in_n) AT={T_END}", "ratio",
            {"max": VIL_FRAC}, "in_low",
        ),
        measurement(
            "out_at_end", f"FIND v(OUT) AT={T_END}", "V",
            {"max": OUT_LOW_V}, "out_off",
        ),
        measurement(
            "in_cross_vil_s",
            f"WHEN v(in_n)={VIL_FRAC:g} FALL=1 TD={T_DISCONNECT}",
            "s", None, None, "null",
        ),
        measurement(
            "out_cross_s",
            f"WHEN v(out_n)={OUT_MID_FRAC:g} FALL=1 TD={T_DISCONNECT}",
            "s", None, None, "null",
        ),
        measurement(
            "out_off_s",
            f"WHEN v(out_n)={OUT_OFF_FRAC:g} FALL=1 TD={T_DISCONNECT}",
            "s", None, None, "null",
        ),
        measurement("i_drv_hold_a", f"FIND i(vdrv_meas) AT={T_HOLD}", "A"),
        measurement("in_v_at_hold", f"FIND v(IN) AT={T_HOLD}", "V"),
        measurement("out_n_at_hold", f"FIND v(out_n) AT={T_HOLD}", "ratio"),
        measurement("lockout_at_hold", f"FIND v(x3.lockout) AT={T_HOLD}", "V"),
    ]


def lo_disc_measurements():
    """lo-disc: IN never leaves the low band and OUT never turns on after the
    disconnect; the end state and the UVLO's state are reported."""
    return [
        measurement(
            "in_n_max_after",
            f"MAX v(in_n) FROM={T_DISCONNECT} TO={T_END}", "ratio",
            {"max": VIL_FRAC}, "in_low",
        ),
        measurement(
            "out_max_after",
            f"MAX v(OUT) FROM={T_DISCONNECT} TO={T_END}", "V",
            {"max": OUT_LOW_V}, "out_off",
        ),
        measurement("in_n_at_end", f"FIND v(in_n) AT={T_END}", "ratio"),
        measurement("out_at_end", f"FIND v(OUT) AT={T_END}", "V"),
        measurement("lockout_at_end", f"FIND v(x3.lockout) AT={T_END}", "V"),
    ]


def driven_measurements():
    """driven: OUT at its full level, IN held above VIH, uvlo released; the
    hold current, the candidate's DC load, is reported."""
    return [
        measurement(
            "out_n_at_end", f"FIND v(out_n) AT={T_END}", "ratio",
            {"min": OUT_ON_FRAC}, "out_on",
        ),
        measurement(
            "in_n_at_end", f"FIND v(in_n) AT={T_END}", "ratio",
            {"min": VIH_FRAC}, "in_high",
        ),
        measurement(
            "lockout_at_end", f"FIND v(x3.lockout) AT={T_END}", "V",
            {"max": LOCKOUT_LEVEL_V}, "uvlo_released",
        ),
        measurement("i_drv_hold_a", f"FIND i(vdrv_meas) AT={T_END}", "A"),
        measurement("out_at_end", f"FIND v(OUT) AT={T_END}", "V"),
    ]


MEASUREMENTS = {
    "hi-disc": hi_disc_measurements,
    "lo-disc": lo_disc_measurements,
    "driven": driven_measurements,
}


def request(netlist, sequence, *, process=None, temps=None, params=None):
    """One request over ``netlist`` running ``sequence``'s measurements on
    the shared grid, narrowed by ``process`` / ``temps`` or extended by
    ``params`` for the two sweeps."""
    req = envelope(
        netlist,
        corners(process, temps, params),
        {"kind": "tran", "args": TRAN_ARGS},
        MEASUREMENTS[sequence](),
    )
    req["options"]["timeout_s"] = TIMEOUT_S
    return req


def main():
    # Every body is rendered before anything is written, so a template that
    # cannot be rendered refuses the run while no file has moved.
    bodies = {
        f"body-{sequence}-{variant}.spice": body(variant, sequence)
        for sequence, variant in (
            ("hi-disc", "unmodified"),
            ("hi-disc", "candidate"),
            ("hi-disc", "nmos"),
            ("hi-disc", "tradeoff"),
            ("lo-disc", "unmodified"),
            ("lo-disc", "candidate"),
            ("driven", "unmodified"),
            ("driven", "candidate"),
        )
    }
    # Each request is written to the file its own deck names (issue #1034),
    # so a request cannot keep a name its deck does not give it. The two
    # sweeps share a deck with a grid request and are named here instead.
    requests = {
        f"request-{sequence}-{variant}.json": request(
            f"body-{sequence}-{variant}.spice", sequence
        )
        for sequence, variant in (
            ("hi-disc", "unmodified"),
            ("hi-disc", "candidate"),
            ("hi-disc", "nmos"),
            ("lo-disc", "unmodified"),
            ("lo-disc", "candidate"),
            ("driven", "unmodified"),
            ("driven", "candidate"),
        )
    }
    requests["request-hi-disc-tradeoff.json"] = request(
        "body-hi-disc-tradeoff.spice", "hi-disc",
        process=["tt"], temps=TRADE_TEMPS, params={"rpd": RPD_SWEEP},
    )
    requests["request-cin-sensitivity.json"] = request(
        "body-hi-disc-candidate.spice", "hi-disc",
        process=["tt"], temps=TRADE_TEMPS, params={"cin": CIN_SWEEP},
    )
    for name, text in bodies.items():
        (HERE / name).write_text(text)
    for name, req in requests.items():
        write_request(HERE / name, req)


if __name__ == "__main__":
    main()
