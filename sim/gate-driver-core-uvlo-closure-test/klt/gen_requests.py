#!/usr/bin/env python3
"""Render the decks and emit the `klt sim` requests of the UVLO guaranteed-off
closure test (decision record 0036, issue #1387). Deterministic.

    python3 sim/gate-driver-core-uvlo-closure-test/klt/gen_requests.py

The test holds decision record 0001 Decision 5 on the assembled driver
(`design/netlist/gate_driver_core.spice`, `x3` = uvlo included) over decision
record 0001 Decision 4's guaranteed-off window, `VDD_DRV` < 3.3 V: OUT is
actively held low, whatever `IN`, at every corner. Two things separate it
from the probe bench beside it (`gate-driver-core-uvlo-guaranteed-off`):

* **OUT carries a stimulus.** A 100 kOhm resistor to a 5.0 V source that
  does not collapse with `VDD_DRV`, beside the 1 nF reference load. A
  pull-down that is missing lets OUT rise; the discharged 1 nF alone does not.
* **The graded quantity is the clamp itself.** The drain current of `XMPD`
  (`@m.x3.xmpd[id]`), the OUT pull-down, read at every instant of each graded
  window, not only OUT's voltage: `XMP6` has its body at `VDD_DRV`, so its
  drain junction can hold a connected but undriven OUT near a low rail and
  pass a voltage limit there. The limit is the current the pull-up delivers
  into OUT at the low proxy (`harness/uvlo_levels.py` OUT_LOW_V): 45 uA.

Decks and requests:

* `body-closure-staircase.spice`, `request-closure-staircase.json` -- the
  quasi-static staircase. Every drive-domain node opens at a 0 V rail with the
  pull-up live (a dead start); the rail climbs 0 -> 3.30 V in 100 mV steps,
  1 V/ms with a 500 us dwell on every step, holds 1 ms at the 3.30 V bound and
  descends the same way to 0 V. Both directions are graded on `XMPD`'s
  current and OUT's voltage at every instant, so a static rail is held at 33
  levels and a pull-down lost over any band is seen while the rail crosses
  it. `v_low_up` / `v_low_down` report the rail at which the clamp stops
  sinking the limit current: where a run fails only below one rail, that is
  the interval left open.
* `body-closure-staircase-control.spice`,
  `request-closure-staircase-control.json` -- the negative control: the same
  deck with one card added, a 0 V source on `x3.lockout`, which holds `XMPD`
  off and leaves every other device connected. It has to fail the same limits
  at every corner: a driver with a floating output must not pass.
* `body-closure-trip.spice`, `request-closure-trip-falling.json`,
  `request-closure-trip-rising.json` -- the two trip legs at the standalone
  trip sweep's 0.3 V/us, each its own transient opening at the DC operating
  point of its `v_start`: released at a settled 5.00 V and asserted on the way
  down to 3.30 V (a missing assert crossing fails), and locked at a settled
  2.00 V with no release on the way up to 3.30 V.
* `request-closure-demo-<corner>-dut.json`,
  `request-closure-demo-<corner>-control.json` -- the staircase and its
  control at the corners the committed demonstration record ran (`ff` / 125 C
  and `tt` / 27 C, `VDD_LOGIC` 3.30 V), one unit each.

`klt sim` limits are min/max and apply to every corner of a request, so the
trip legs and the control are separate requests over shared rows. Every
request runs the fifteen process x temperature points (`harness/corners.py`)
and `VDD_LOGIC` at its own +/-10 % points with `IN` tied to it; the 3.3 V
window floor, the lockout level, OUT's low proxy and the trip ramp's step
are the shared definitions, not re-typed. So is the schematic's path
(`harness/schematic_deck.py`, issue #2325), in each deck's header and on its
include card: that card is spelled for the drive bench's `klt/` directory,
three levels below the repository root, and the decks here are written at
the same depth.
sim/test_gen_requests_closure.py holds the committed bytes to this file.
"""
from __future__ import annotations

import sys
from collections.abc import Iterable
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))  # sim/, for the harness package
from harness.corners import DEFAULT_RAILS, DEFAULT_TEMPERATURES_C, supply_points  # noqa: E402
from harness.klt_request import envelope, measurement, process_entries  # noqa: E402
from harness.klt_request import write_request  # noqa: E402
from harness.schematic_deck import DUT_INCLUDE, DUT_REPO_PATH  # noqa: E402
from harness.uvlo_levels import LOCKOUT_LEVEL_V, OUT_LOW_V  # noqa: E402
from harness.uvlo_limits import FALLING_RANGE  # noqa: E402
from harness.uvlo_transient import TRIP_STEP_S, find_at, spice_time, time_window  # noqa: E402

STAIRCASE = "body-closure-staircase.spice"
STAIRCASE_CONTROL = "body-closure-staircase-control.spice"
TRIP = "body-closure-trip.spice"

# The window's edge, decision record 0001 Decision 4: the staircase turns
# around on it and the trip legs park on it. At the bound and not under it:
# marginally the stricter claim.
WINDOW_EDGE_V = FALLING_RANGE[0]

# The logic rail's own points, read off the harness rail: nominal and +/-10 %.
_VLOGIC = next(rail for rail in DEFAULT_RAILS if rail.name == "vlogic")
LOGIC_PARAM = f".param v_logic={_VLOGIC.nominal_v:g}"
LOGIC_RAILS_V = tuple(supply_points(_VLOGIC.nominal_v, _VLOGIC.tolerance))

# The stimulus on OUT: a resistor from a fixed source beside the 1 nF load.
# 100 kOhm is the pull-up the standalone `uvlo` benches put on OUT; the source
# is the nominal drive rail, held while `VDD_DRV` collapses. The pull-down has
# to sink the current that resistor delivers into OUT at OUT's low proxy.
PULLUP_SOURCE_V = 5.0
PULLUP_OHMS = 100e3
IPD_MIN_A = (PULLUP_SOURCE_V - OUT_LOW_V) / PULLUP_OHMS

# The staircase: the rail moves in STEP_V increments at RATE_V_PER_S and
# dwells DWELL_S on every level, with END_HOLD_S at each 0 V end and on the
# 3.30 V bound. 500 us is five time constants of the stimulus into the 1 nF
# load, so an undriven OUT has settled at every dwell.
STEP_V = 0.10
RATE_V_PER_S = 1e3
DWELL_S = 500e-6
END_HOLD_S = 1e-3
# The 0 V start is read settled this far in; a node static to within this is
# settled.
SETTLE_S = 500e-6
SETTLED_PP_MAX_V = 1e-3
SETTLED_PP_MAX_A = 1e-6

# Each trip leg ramps from its settled start to WINDOW_EDGE_V.
# body-closure-trip.spice sets the ramp rate to 0.3 V/us.
FALLING_START_V = 5.0
RISING_START_V = 2.0
# The deck's own timing: the first plateau to TRIP_RAMP_START_S, the latest
# ramp end at 26 us, the stop at 60 us.
TRIP_RAMP_START_S = 20e-6
START_WINDOW_S = (10e-6, 19e-6)
START_SAMPLE_S = START_WINDOW_S[1]
HOLD_WINDOW_S = (30e-6, 59e-6)
HOLD_SAMPLE_S = HOLD_WINDOW_S[1]
TRIP_STOP_S = 60e-6
# OUT with IN high and the clamp released at the 5.00 V start, as a fraction
# of the rail: the level the item-5 timing rows read as reached.
OUT_HIGH_FRAC = 0.9

# The demonstration record's corners: fast/fast at 125 C, where the window
# is recorded as broken (the 3.20 V release), and the nominal point. One unit
# per request, so each runs on the local engine when the batch fleet has no
# capacity: (stem, process, temperature).
DEMO = (
    ("demo-ff125c", "ff", 125.0),
    ("demo-tt27c", "tt", 27.0),
)

LOCKOUT = "v(x3.lockout)"
XMPD_I = "@m.x3.xmpd.m0[id]"


def _levels() -> list[float]:
    """The staircase's levels from the 0 V floor to the window edge, ascending."""
    count = round(WINDOW_EDGE_V / STEP_V)
    if abs(count * STEP_V - WINDOW_EDGE_V) > 1e-9:
        raise SystemExit(f"{STEP_V:g} V does not divide the {WINDOW_EDGE_V:g} V window edge")
    return [round(index * STEP_V, 6) for index in range(count + 1)]


def _staircase_pwl() -> tuple[list[tuple[float, float]], float, float]:
    """The rail's (time, volts) points (0 V, up the steps, the edge, down, 0 V)
    and the times the rail reaches the window edge and leaves it."""
    step_s = STEP_V / RATE_V_PER_S
    levels = _levels()
    points = [(0.0, 0.0), (END_HOLD_S, 0.0)]

    def append_steps(ordered_levels: Iterable[float]) -> float:
        """Append the ramp and dwell for each level and return the last arrival time."""
        arrival = points[-1][0]
        for level in ordered_levels:
            arrival = points[-1][0] + step_s
            points.append((arrival, level))
            points.append((arrival + DWELL_S, level))
        return arrival

    edge_start = append_steps(levels[1:])
    extra_hold_s = END_HOLD_S - DWELL_S
    edge_end = points[-1][0] + extra_hold_s
    points.append((edge_end, WINDOW_EDGE_V))
    append_steps(reversed(levels[:-1]))
    points.append((points[-1][0] + extra_hold_s, 0.0))
    return points, edge_start, edge_end


def staircase_deck(points: list[tuple[float, float]]) -> str:
    """The staircase deck, its rail driven through `points`."""
    pwl = " ".join(f"{spice_time(t)} {v:.2f}" for t, v in points)
    header = f"""* gate-driver-core-uvlo-closure-test -- `klt sim` circuit BODY of the
* quasi-static staircase leg of the UVLO guaranteed-off closure test (decision
* record 0036, issue #1387). Rendered by gen_requests.py; do not edit.
*
* Same DUT as ../../gate-driver-core-uvlo-guaranteed-off/klt/body-guaranteed-off.spice:
* the live fragment {DUT_REPO_PATH}, .include'd so its
* sha256 lands in the report's environment.netlist_closure. x1 level_shifter,
* x2 output_stage and x3 uvlo sit flat at deck level, so the clamp is read at
* v(x3.lockout) and at the drain current of its pull-down, @m.x3.xmpd[id].
* No models/.lib/.temp/.control/.end -- klt owns those.
*
* VDD_LOGIC and IN are the request's case axis (corners.params v_logic): the
* logic rail's own -10 %, nominal and +10 % points, IN tied to the rail.
*
* The drive rail is the quantity under test, so it is not a corners.supply_v
* target. Every drive-domain node opens at a 0 V rail (a dead start). The rail
* then climbs to {WINDOW_EDGE_V:.2f} V in {STEP_V * 1e3:.0f} mV steps at {RATE_V_PER_S * 1e-3:g} V/ms,
* dwelling {DWELL_S * 1e6:g} us on every step, holds {END_HOLD_S * 1e3:g} ms on the {WINDOW_EDGE_V:.2f} V bound and
* descends the same way to 0 V, where it holds {END_HOLD_S * 1e3:g} ms.
*
* OUT carries a stimulus beside the 1 nF reference load (spec Sec.3): rpull,
* {PULLUP_OHMS * 1e-3:g} kOhm to vpull, a fixed {PULLUP_SOURCE_V:.1f} V source that does not collapse with VDD_DRV.
* A pull-down that is missing lets OUT rise; the discharged 1 nF alone does not.
* The request grades the pull-down's own current and OUT's voltage.
*
"""
    return header + _circuit(LOGIC_PARAM, pwl)


def _circuit(params: str, pwl: str) -> str:
    """Shared closure circuit with the leg's drive-rail parameters and PWL points."""
    return f"""* GND_LOGIC and GND_DRV are two pins but one electrical node by design intent
* (decision record 0001, Decision 1), tied as every sibling bench ties them.
*
* Harness-wide transient tolerance (sim/harness/runner.py DEFAULT_TRAN_RELTOL),
* carried here and not in options.ngspice_options: the batch fleet's runner
* drops that request field.
.options reltol=1e-4

.include "design.ngspice"
.include "{DUT_INCLUDE}"

* The request's rows read XMPD's drain current; ngspice keeps a device
* current through a transient only when the deck saves it.
.save {XMPD_I}

{params}

vsup_drv VDD_DRV 0 pwl({pwl})
vsup_logic VDD_LOGIC 0 dc {{v_logic}}
vgnd_logic GND_LOGIC 0 dc 0
rgndtie GND_LOGIC GND_DRV 1m

vin IN GND_LOGIC dc {{v_logic}}

* 1 nF reference load (spec Sec.3)
vimeas OUT outcap
cload outcap GND_DRV 1n

* The stimulus on OUT
vpull outpull 0 dc {PULLUP_SOURCE_V:.1f}
rpull outpull OUT {PULLUP_OHMS / 1e3:g}k
"""


def trip_deck() -> str:
    """The falling and rising requests select the rail's start and hold levels."""
    header = f"""* gate-driver-core-uvlo-closure-test -- `klt sim` circuit BODY of the two
* trip legs of the UVLO guaranteed-off closure test (decision record 0036,
* issue #1387).
*
* Same DUT and 1 nF reference load as
* ../../gate-driver-core-uvlo-guaranteed-off/klt/body-guaranteed-off.spice: the
* live fragment {DUT_REPO_PATH}, pulled in by .include so
* its sha256 lands in the report's environment.netlist_closure. x1
* level_shifter, x2 output_stage and x3 uvlo sit flat at deck level, so the
* clamp state is read at v(x3.lockout) and at the drain current of its
* pull-down, @m.x3.xmpd[id]. No models/.lib/.temp/.control/.end -- klt owns
* those.
*
* VDD_DRV is the quantity under test, so it is not a corners.supply_v target.
* Its supply history is the request's case axis, corners.params over three
* top-level parameters this deck reads:
*   v_start -- the level held from the DC operating point at t = 0 to {TRIP_RAMP_START_S * 1e6:g} us,
*              the settled state a hold is approached from;
*   v_hold  -- the level the rail is then ramped to at 0.3 V/us (the
*              standalone trip sweep's edge rate) and held to the {TRIP_STOP_S * 1e6:g} us stop;
*   v_logic -- VDD_LOGIC, with IN tied to it.
* A ramp is stretched to 1 us when the two levels are equal, so the PWL keeps
* strictly increasing time points. Every case is its own transient.
*
* OUT carries a stimulus beside the 1 nF load: rpull, {PULLUP_OHMS / 1e3:g} kOhm to vpull, a
* fixed {PULLUP_SOURCE_V:.1f} V source that does not collapse with VDD_DRV. The settled holds are
* graded on the pull-down's own current as well as on OUT's voltage.
*
"""
    params = f""".param v_start={FALLING_START_V:.1f}
.param v_hold={WINDOW_EDGE_V:g}
{LOGIC_PARAM}
.param t_ramp={{max(abs(v_hold-v_start)/300k, 1u)}}"""
    start = spice_time(TRIP_RAMP_START_S)
    pwl = f"0 {{v_start}} {start} {{v_start}} {{{start}+t_ramp}} {{v_hold}} {spice_time(TRIP_STOP_S)} {{v_hold}}"
    return header + _circuit(params, pwl)


#: What the control's deck appends to the staircase deck: the note and the
#: card, a 0 V source on `x3.lockout` that holds the clamp off. The card is
#: spelled only here: `sim/test_gen_requests_closure.py` pins the deck's last
#: line as a literal of its own (issue #2492), so a name shared with the test
#: would let a change to this string move the expectation with it.
CONTROL_BLOCK = (
    "* NEGATIVE CONTROL: the last card forces x3.lockout, the gate of the\n"
    "* OUT pull-down XMPD, to 0 V. XMPD is held off and every other device\n"
    "* stays connected: a driver whose output floats while its rail is in\n"
    "* the guaranteed-off window. It must fail the request's graded rows at\n"
    "* every corner.\n"
    "vclamphold x3.lockout GND_DRV 0 dc 0\n"
)


def _corners(params: dict[str, list[float]], process=None, temperatures=None) -> dict:
    return {
        "process": process_entries(process),
        "temperature_c": list(temperatures if temperatures is not None else DEFAULT_TEMPERATURES_C),
        "params": params,
    }


def _staircase_measurements(edge_start: float, edge_end: float, stop: float) -> list[dict]:
    # Ascent then descent: row name, formatted window, crossing probe's edge.
    directions = (
        ("up", time_window((SETTLE_S, edge_end)), "RISE=1"),
        ("down", time_window((edge_end, stop)), "FALL=1"),
    )
    limit = {"min": IPD_MIN_A}
    low = {"max": OUT_LOW_V}
    edge = {"min": round(WINDOW_EDGE_V - 1e-2, 6), "max": round(WINDOW_EDGE_V + 1e-2, 6)}
    settled_window = time_window((edge_start + SETTLE_S, edge_end))
    settled_v = {"max": SETTLED_PP_MAX_V}
    settled_a = {"max": SETTLED_PP_MAX_A}
    return [
        measurement("vlogic_at_edge_v", find_at("v(VDD_LOGIC)", edge_end), "V"),
        measurement("vin_at_edge_v", find_at("v(IN)", edge_end), "V"),
        measurement("vdrv_at_edge_v", find_at("v(VDD_DRV)", edge_end), "V", dict(edge)),
        *[
            measurement(f"ipd_min_{name}_a", f"MIN {XMPD_I} {over}", "A", dict(limit), "uvlo")
            for name, over, _ in directions
        ],
        *[
            measurement(f"out_max_{name}_v", f"MAX v(OUT) {over}", "V", dict(low), "uvlo")
            for name, over, _ in directions
        ],
        *[
            measurement(
                f"v_low_{name}_v",
                f"FIND v(VDD_DRV) WHEN {XMPD_I}={IPD_MIN_A * 1e6:g}u {crossing}",
                "V",
                on_unreached="null",
            )
            for name, _, crossing in directions
        ],
        *[
            measurement(f"lockout_min_{name}_v", f"MIN {LOCKOUT} {over}", "V")
            for name, over, _ in directions
        ],
        measurement("out_at_dead_start_v", find_at("v(OUT)", SETTLE_S), "V"),
        measurement("ipd_at_dead_start_a", find_at(XMPD_I, SETTLE_S), "A"),
        measurement("out_at_edge_up_v", find_at("v(OUT)", edge_end), "V"),
        measurement("ipd_at_edge_up_a", find_at(XMPD_I, edge_end), "A"),
        measurement(
            "out_pp_on_edge_v",
            f"PP v(OUT) {settled_window}",
            "V",
            dict(settled_v),
        ),
        measurement(
            "ipd_pp_on_edge_a",
            f"PP {XMPD_I} {settled_window}",
            "A",
            dict(settled_a),
        ),
    ]


def _trip_measurements(
    *,
    lockout_start: dict[str, float],
    out_start: dict[str, float],
    ipd_start: dict[str, float] | None,
    crossing_edge: str,
) -> list[dict]:
    level = f"{LOCKOUT}={LOCKOUT_LEVEL_V:g}"
    start = time_window(START_WINDOW_S)
    hold = time_window(HOLD_WINDOW_S)
    settled = {"max": SETTLED_PP_MAX_V}
    return [
        measurement("vlogic_at_hold_v", find_at("v(VDD_LOGIC)", HOLD_SAMPLE_S), "V"),
        measurement("vin_at_hold_v", find_at("v(IN)", HOLD_SAMPLE_S), "V"),
        measurement("vdrv_start_v", find_at("v(VDD_DRV)", START_SAMPLE_S), "V"),
        measurement("lockout_start_v", find_at(LOCKOUT, START_SAMPLE_S), "V", lockout_start),
        measurement("out_start_v", find_at("v(OUT)", START_SAMPLE_S), "V", out_start),
        measurement("ipd_start_a", find_at(XMPD_I, START_SAMPLE_S), "A", ipd_start),
        measurement(
            "crossing_v", f"FIND v(VDD_DRV) WHEN {level} {crossing_edge}", "V",
            {"min": WINDOW_EDGE_V}, "uvlo", on_unreached="null",
        ),
        measurement("lockout_start_pp", f"PP {LOCKOUT} {start}", "V", dict(settled)),
        measurement("out_start_pp", f"PP v(OUT) {start}", "V", dict(settled)),
        measurement("ipd_hold_min_a", f"MIN {XMPD_I} {hold}", "A", {"min": IPD_MIN_A}, "uvlo"),
        measurement("out_hold_max_v", f"MAX v(OUT) {hold}", "V", {"max": OUT_LOW_V}, "uvlo"),
        measurement(
            "lockout_hold_min_v", f"MIN {LOCKOUT} {hold}", "V", {"min": LOCKOUT_LEVEL_V}, "uvlo"
        ),
        measurement("vdrv_hold_v", find_at("v(VDD_DRV)", HOLD_SAMPLE_S), "V"),
        measurement("lockout_hold_v", find_at(LOCKOUT, HOLD_SAMPLE_S), "V"),
        measurement("out_hold_v", find_at("v(OUT)", HOLD_SAMPLE_S), "V"),
    ]


def _trip_request(start_v: float, measurements: list[dict]) -> dict:
    params = {
        "v_start": [start_v] * len(LOGIC_RAILS_V),
        "v_hold": [WINDOW_EDGE_V] * len(LOGIC_RAILS_V),
        "v_logic": list(LOGIC_RAILS_V),
    }
    analysis = {"kind": "tran", "args": f"{TRIP_STEP_S * 1e9:g}n {spice_time(TRIP_STOP_S)}"}
    return envelope(TRIP, _corners(params), analysis, measurements)


def trip_falling() -> dict:
    """Released at the settled start, asserted at or above the edge, locked at the hold."""
    return _trip_request(
        FALLING_START_V,
        _trip_measurements(
            lockout_start={"max": LOCKOUT_LEVEL_V},
            out_start={"min": OUT_HIGH_FRAC * FALLING_START_V},
            ipd_start=None,
            crossing_edge="RISE=1",
        ),
    )


def trip_rising() -> dict:
    """Locked at the settled start, no release below the edge, locked at the hold."""
    return _trip_request(
        RISING_START_V,
        _trip_measurements(
            lockout_start={"min": LOCKOUT_LEVEL_V},
            out_start={"max": OUT_LOW_V},
            ipd_start={"min": IPD_MIN_A},
            crossing_edge="FALL=1",
        ),
    )


def main() -> None:
    # One staircase: the decks' waveform and the requests' timing rows.
    points, edge_start, edge_end = _staircase_pwl()
    deck = staircase_deck(points)
    (HERE / STAIRCASE).write_text(deck)
    (HERE / STAIRCASE_CONTROL).write_text(deck + CONTROL_BLOCK)
    (HERE / TRIP).write_text(trip_deck())

    stop = points[-1][0]
    analysis = {"kind": "tran", "args": f"1u {spice_time(stop)}"}
    measurements = _staircase_measurements(edge_start, edge_end, stop)

    full_grid = _corners({"v_logic": list(LOGIC_RAILS_V)})
    for name, netlist in (
        ("request-closure-staircase.json", STAIRCASE),
        ("request-closure-staircase-control.json", STAIRCASE_CONTROL),
    ):
        write_request(HERE / name, envelope(netlist, full_grid, analysis, measurements))
    write_request(HERE / "request-closure-trip-falling.json", trip_falling())
    write_request(HERE / "request-closure-trip-rising.json", trip_rising())

    # The staircase at each of the demonstration record's corners.
    for leg, netlist in (("dut", STAIRCASE), ("control", STAIRCASE_CONTROL)):
        for stem, process, temperature in DEMO:
            corners = _corners(
                {"v_logic": [round(_VLOGIC.nominal_v, 6)]}, [process], [temperature]
            )
            write_request(
                HERE / f"request-closure-{stem}-{leg}.json",
                envelope(netlist, corners, analysis, measurements),
            )


if __name__ == "__main__":
    main()
