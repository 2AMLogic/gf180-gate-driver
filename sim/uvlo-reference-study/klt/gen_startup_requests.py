#!/usr/bin/env python3
"""Emit the `klt sim` requests for decision record 0024's adoption gate 3
(issue #556): the startup-path verification grid of the UVLO `Vbe`/`dVbe`
candidate. Deterministic.

    python3 sim/uvlo-reference-study/klt/gen_startup_requests.py

The run writes three families of files beside this script: requests
(``request-*.json``), campaign specs (``campaign-*.json``) and circuit bodies
(``body-*.spice``). No totals are kept here. sim/test_gen_requests.py's byte
comparison (GeneratorsReproduceCommittedRequests) runs this script in a clean
sandbox and compares what it writes with what git tracks in this directory:
exactly the tracked requests and campaign specs, and every tracked body but
the two hand-written source decks named below, each byte for byte. The index
is the inventory, so a new experiment adds its files without a tally to
reconcile here.

Requests. The startup requests are the twelve stimuli of the plan committed
in ../README.md ("Gate 3: startup path"), one request each:

* five power-on ramp rates, 0 -> 6 V, from 200 us per edge down to the 1 ns
  edge of ../../uvlo-trip-verification/klt/body-response.spice;
* three power-ons to a stuck rail (2.0 / 3.0 / 5.0 V), the dynamic form of
  record 0024's settled six-row table;
* one brown-out: 6 V -> 1.5 V in 1 ns, hold, re-ramp (the partially
  discharged state -- 1.5 V is below the core's regulation headroom but not
  0 V);
* two dead-initialised cores (.ic nfb = rail, uic zeroes the rest) at fixed
  2.0 / 5.0 V rails -- 0024's adverse initial condition, expressed natively
  through `options.initial_conditions` (klt issue #3881), never by editing
  the DUT;
* the negative control: the MKICK-deleted DUT
  (../uvlo_bandgap_ref_nokick.spice), dead-initialised at 2.0 V, at the
  single deterministic point tt/27 C that 0024 measured by hand. It carries
  the SAME measurements and limits as the MKICK-present dead-init request so
  the committed checks demonstrably detect the known-bad circuit.

Each of the twelve is written to the file its own deck names:
body-startup-hold-3v0.spice to request-startup-hold-3v0.json. startup_grid()
re-runs the cases over a later candidate's decks, each request the committed
one with the deck swapped -- and, where the candidate is swept, one
``corners.params`` axis added -- and a grid that carries the negative control
runs it on its own candidate's MKICK-deleted copy.

The trip requests are harness/klt_uvlo.py's trip() over a candidate's trip
body, at the harness's 20 us ramp edge or the slow 200 us one, and
trip_mc0() makes the mc0 determinism control from such a request. The graded
requests over the PDK-resistor candidate's decks, the mismatch campaigns'
candidates and the 1k twins are named for their decks, as the startup requests
are; the mc0 controls keep explicit names because they share a deck. The
1k-flavour candidate's two are the PDK-resistor candidate's requests with the
deck swapped (candidate_1k_trip_decks()), built after theirs. The
device-budget and mirror diagnostics (budget_requests()) are the PDK-resistor
candidate's trip request with the deck swapped for an instrumented one, each
under its own ``corners`` with a ``corners.params`` axis, and the mirror-length headroom
request is the slow PDK-resistor trip request over the parameterised deck, with
that axis added and the regulation rails appended. The lockout
response-time requests are harness/klt_uvlo.py's response() over a Vbe/dVbe
candidate's copy of the sign-off response body, with candidate_response()
appending the study's reported and state-check rows after the unchanged
graded one.

Campaign specs. Each seeded mismatch campaign is campaign() over a
candidate's trip request: its DUT, grid and measurements under the campaign's scheduling, Monte Carlo,
negative-control and yield-criteria fields, so a campaign grades the grid
its candidate's trip request does and two campaigns differ in ``netlist``
alone.

Bodies, written first. Two are hand-written sources, read here and never
written: body-bandgap-trip.spice and body-bandgap-response.spice, the #457
candidate's pair. Every other body is generated:

* the trip and response variants (VARIANT_DECKS, issue #1273): a source
  deck's text from the original header on, under the variant's own header
  with the cards the README documents substituted;
* the startup bodies (startup_cases(), issue #1279): the source trip deck's
  boundary cards, from its .options card on, under the case's own header
  with its supply card in place of the triangle and, for the negative
  control, the MKICK-deleted DUT's include in place of the #457
  candidate's -- so the load and the simulator option the stimuli share are
  the trip envelope's own, stated once;
* a later candidate's copies (candidate_1k_trip_decks(), startup_grid()): a
  body rendered in this run under a provenance header with the DUT include
  swapped;
* the mismatch-budget body (budget_requests()): the rendered PDK-resistor
  trip body with its DUT inlined and instrumented.

Pass criterion (tied to the ratified windows of decision record 0001
Decision 4, nothing relaxed): `lockout` must be asserted and OUT unreleased
whenever VDD_DRV is below the ratified falling-trip window's 3.3 V floor --
graded as (a) the release crossing (lockout falling through the harness's
fixed 1.5 V level) occurring at VDD_DRV >= 3.3 V on every ramp and re-ramp,
and (b) settled lockout HIGH / OUT <= 0.5 V (the harness response row's own
low proxy, harness/uvlo_levels.py's OUT_LOW_V) on
every stimulus that parks below the window. The reference core must be alive
(settled nvref >= 1.1 V against the measured 1.215-1.239 V corner range)
whenever the UVLO is expected to function. The pre-assert power-up interval
(every node still at 0 V with the rail below the digital chain's own
threshold) is bounded per corner by the reported `assert_v` and is a
property of every UVLO, the DR-0018 baseline included; it is stated in the
plan, not graded.

Bounds stay literals (klt wants plain numbers), and
sim/test_gen_requests.py pins these generators to their committed request
bytes.
"""
import re
import sys
from dataclasses import dataclass
from math import sqrt
from pathlib import Path
from typing import Optional

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))  # sim/, for the harness package
from harness.klt_request import measurement  # noqa: E402
from harness.klt_request import process_entries  # noqa: E402
from harness.klt_request import write_request  # noqa: E402
from harness.klt_uvlo import base  # noqa: E402
from harness.klt_uvlo import response  # noqa: E402
from harness.klt_uvlo import response_delay  # noqa: E402
from harness.klt_uvlo import trip  # noqa: E402
from harness.uvlo_levels import LOCKOUT_LEVEL_V  # noqa: E402
from harness.uvlo_levels import OUT_LOW_V  # noqa: E402
from harness.uvlo_limits import FALLING_RANGE  # noqa: E402
from harness.uvlo_mismatch import PELGROM, model_sigma  # noqa: E402
from harness.uvlo_transient import RESPONSE_STOP_S  # noqa: E402
from harness.uvlo_transient import TRIP_EDGE_S  # noqa: E402

# Ratified falling-trip window floor, DR-0001 Decision 4 (3.3-3.9 V): the
# release decision -- lockout falling through the level -- must never happen
# below it.
RELEASE_FLOOR_V = FALLING_RANGE[0]
# Settled reference floor: the measured 15-corner range is 1.215-1.239 V
# (README study 2); 1.1 V grades "core alive" with >100 mV of margin, and the
# dead core reads 0.117-0.373 V (record 0024).
NVREF_FLOOR_V = 1.1


def _nvref_settled(from_s, to_s):
    """The core-alive grade: the reference averaged over its settled window."""
    return measurement(
        "nvref_settled",
        f"AVG v(nvref) FROM={from_s} TO={to_s}",
        "V", {"min": NVREF_FLOOR_V}, "uvlo",
    )


def _below_window(from_s, to_s):
    """Rail parked below the ratified window: lockout never de-asserts and
    OUT never releases over the window -- the output checks every graded
    below-window stimulus carries, stuck-rail holds and dead-init alike."""
    return [
        measurement(
            "lockout_min",
            f"MIN v(lockout) FROM={from_s} TO={to_s}",
            "V", {"min": LOCKOUT_LEVEL_V}, "uvlo",
        ),
        measurement(
            "out_max",
            f"MAX v(OUT) FROM={from_s} TO={to_s}",
            "V", {"max": OUT_LOW_V}, "uvlo",
        ),
    ]


def _locked_out_state(prefix, window):
    """Grade peak OUT so even a brief release through the pull-up counts.
    Report minimum lockout without grading it because the 1.5 V brown-out
    hold and 1.8 V response end leave little or no margin above 1.5 V."""
    return [
        measurement(
            f"{prefix}_out_max",
            f"MAX v(OUT) {window}",
            "V", {"max": OUT_LOW_V}, "uvlo",
        ),
        measurement(
            f"{prefix}_lockout_min",
            f"MIN v(lockout) {window}",
            "V",
        ),
    ]


def _lockout_settled(from_s, to_s, graded):
    """The settled lockout average over ``from_s``..``to_s``, one card for
    every stimulus that reports it (issue #999). ``graded`` is the caller's:
    a ramp that parks at 6 V must be released, so its reading is the graded
    check -- the maximum limit on the ``uvlo`` row -- while the 5 V dead-init
    run grades only the restart (``deadinit``) and reports the reading
    alone."""
    return measurement(
        "lockout_settled",
        f"AVG v(lockout) FROM={from_s} TO={to_s}",
        "V",
        {"max": LOCKOUT_LEVEL_V} if graded else None,
        "uvlo" if graded else None,
    )


def _settled(from_s, to_s):
    """Core-alive and released-end-state grades for a ramp that parks at 6 V."""
    return [
        _nvref_settled(from_s, to_s),
        _lockout_settled(from_s, to_s, graded=True),
    ]


# The edge every falling rail-crossing row of this study takes -- the lockout
# release decision's first falling crossing, and the reference's first
# falling crossing of its core-alive floor (issue #1219). One literal: a
# study that takes another falling edge takes it in every such row.
FALLING_EDGE = "FALL=1"


def _release_crossing(name, td=None):
    """The graded release crossing, the plan's item 1 (issue #1013): the
    rail level ``VDD_DRV`` at which ``lockout`` falls through the harness's
    fixed level -- the release decision, which on every power-on ramp and
    re-ramp alike must sit at or above the ratified falling-trip floor. One
    card and one grade for both stimuli: ``name`` keeps each request's own
    row name, and ``td`` is the brown-out's time gate -- its first falling
    crossing is the power-on's own release, so the caller starts the search
    after the 1.5 V hold, at the re-ramp; the slow ramps pass none."""
    lvl = f"v(lockout)={LOCKOUT_LEVEL_V:g}"
    gate = f" TD={td}" if td is not None else ""
    return measurement(
        name,
        f"FIND v(VDD_DRV) WHEN {lvl} {FALLING_EDGE}{gate}",
        "V", {"min": RELEASE_FLOOR_V}, "uvlo",
    )


def ramp_slow(from_s, to_s):
    """Slow ramps: the comparator resolves during power-up, so the assert and
    release crossings both exist and the release level is the graded safety
    quantity."""
    lvl = f"v(lockout)={LOCKOUT_LEVEL_V:g}"
    return [
        _release_crossing("release_v"),
        # Reported, not graded: bounds the pre-assert power-up interval
        # (lockout cannot be driven high before the chain has supply).
        measurement(
            "assert_v",
            f"FIND v(VDD_DRV) WHEN {lvl} RISE=1",
            "V",
        ),
    ] + _settled(from_s, to_s)


def hold_below(from_s, to_s):
    """Rail parked below the window: lockout asserted, OUT low, core alive."""
    return _below_window(from_s, to_s) + [_nvref_settled(from_s, to_s)]


def hold_5v(from_s, to_s):
    """Rail parked at 5 V (above every corner's rising trip): released with
    the core alive -- the 0024 5 V row at 15 corners."""
    return [
        measurement(
            "lockout_max",
            f"MAX v(lockout) FROM={from_s} TO={to_s}",
            "V", {"max": LOCKOUT_LEVEL_V}, "uvlo",
        ),
        _nvref_settled(from_s, to_s),
    ]


def tran(step, to_s):
    return {"kind": "tran", "args": f"{step} {to_s}"}


def _ramp_or_hold(netlist, step, from_s, to_s, meas):
    """End the transient and its settled measurement window at the same
    ``to_s`` for each power-on ramp or stuck-rail hold (issue #972)."""
    return base(netlist, tran(step, to_s), meas(from_s, to_s))


# The timing of the three stuck-rail holds (issue #1002): one step, one
# settled-window start and one transient stop for the 2 V, 3 V and 5 V
# requests alike -- all three DUT bodies park at HOLD_RAMP_END and carry the
# rail to HOLD_TRAN_STOP, their supply cards and headers rendered from those
# two values (issue #1786) -- so a timing edit cannot leave one of them
# reporting a different slice of the same hold protocol. The stop ends the
# settled window too (issue #972). The ramps', the brownout's and the
# dead-init runs' timings belong to other stimuli.
HOLD_RAMP_END = "20u"
HOLD_TRAN_STEP = "10n"
HOLD_SETTLED_START = "120u"
HOLD_TRAN_STOP = "220u"


def _hold(netlist, meas):
    """One stuck-rail hold (issue #1002): ``_ramp_or_hold`` over the holds'
    one step, settled-window start and stop, so the 2 V, 3 V and 5 V
    requests share a timing. ``meas`` grades the parked state -- the
    below-window checks at 2 V and 3 V, the released state at 5 V."""
    return _ramp_or_hold(
        netlist, HOLD_TRAN_STEP, HOLD_SETTLED_START, HOLD_TRAN_STOP, meas,
    )


# Each power-on ramp's one stop (issue #1843): the final 6 V PWL point, the
# header's hold description and the request's transient and settled-window end
# are all rendered from it. One per ramp, equal values included, so a window
# can be extended for one edge rate alone.
RAMP_SLOW_STOP_US = 240
RAMP_HARNESS_STOP_US = 60
RAMP_FAST_STOP_US = 60
RAMP_VFAST_STOP_US = 20
RAMP_1NS_STOP_US = 40


# The brown-out's supply re-ramp: the PWL leaves the 1.5 V hold at the onset
# and reaches 6 V one slew later. The onset is one value for that breakpoint
# and for the TD gate of the re-release search, which must start where the
# re-ramp does (issue #1742). The stop is one value for the deck's final PWL
# point, its header and the request's transient and recovery window.
BROWNOUT_RERAMP_ONSET_US = 110
BROWNOUT_RERAMP_SLEW_US = 20
BROWNOUT_RERAMP_END_US = BROWNOUT_RERAMP_ONSET_US + BROWNOUT_RERAMP_SLEW_US
BROWNOUT_TRAN_STOP_US = 180


def brownout(to_s):
    """The brown-out measurements. The hold probes and the re-release
    crossing keep their own fixed times; the post-ramp recovery window
    ``150u``..``to_s`` ends at the transient's own stop (issue #990), so the
    core-alive grade cannot ask for samples past the end of the run."""
    # Both readings cover the same slice of the 1.5 V hold (issue #986).
    hold_window = "FROM=70u TO=105u"
    return _locked_out_state("hold", hold_window) + [
        _release_crossing("rerelease_v", td=f"{BROWNOUT_RERAMP_ONSET_US}u"),
        _nvref_settled("150u", to_s),
    ]


def _t_alive():
    # Reported, not graded: time for the core to reach the alive floor
    # (crossing exists because the transient starts with nvref at 0 V -- uic
    # in the dead-init case, the power-on ramp in the 1 ns case).
    # on_unreached "null" keeps this report-only probe from erroring the
    # corner in the negative control, where nvref never gets there -- the
    # control must FAIL on the same graded limits, not on this row.
    return measurement(
        "t_alive",
        f"WHEN v(nvref)={NVREF_FLOOR_V:g} RISE=1",
        "s", None, None, "null",
    )


# The start of the dead-init settled window (issue #991): one value for
# every settled row of every dead-init run -- the core-alive average, the
# 2 V pair's below-window checks and the 5 V case's report-only lockout row
# -- so no row of a request reads a different portion of the settling trace
# than its companions. The brownout's own windows (#986, #990) belong to a
# different stimulus.
DEADINIT_SETTLED_START = "150u"


def deadinit(graded_output, to_s):
    """The dead-init measurements over the settled window
    ``DEADINIT_SETTLED_START``..``to_s``: the start is the shared one (issue
    #991) and ``to_s`` is the transient's own stop (issue #987), so no row
    can ask for samples past the end of the run."""
    meas = [
        _nvref_settled(DEADINIT_SETTLED_START, to_s),
        _t_alive(),
    ]
    if graded_output:
        # 2.0 V rail: below the window, so the output state is graded too,
        # with the stuck-rail holds' own checks. At 5.0 V released is the
        # correct settled state, so only the restart is graded there.
        meas += _below_window(DEADINIT_SETTLED_START, to_s)
    else:
        meas.append(
            _lockout_settled(DEADINIT_SETTLED_START, to_s, graded=False)
        )
    return meas


def _deadinit(netlist, step, to_s, graded_output, rail):
    """One dead-initialised run (issue #987), as ``_ramp_or_hold`` does the
    ramps and holds: the transient runs to ``to_s`` and the settled window
    ``deadinit`` builds ends at the same ``to_s``. ``rail`` is the voltage
    ``nfb`` starts at."""
    return base(
        netlist, tran(step, to_s),
        deadinit(graded_output, to_s),
        initial_conditions={"nfb": rail},
    )


# The transient of the 2 V dead-init pair, the graded case and its
# MKICK-deleted negative control (issue #943): one definition, so an edit
# to the pair's step or stop reaches both requests and nothing else. The
# stop ends the pair's settled window too (issue #987).
DEADINIT_2V0_TRAN_STEP = "10n"
DEADINIT_2V0_TRAN_STOP = "200u"

# The 5 V dead-init case's own stop, which ends its settled window too
# (issue #987). It is not the pair's: the two are equal today and are
# edited apart, so neither definition reads the other.
DEADINIT_5V0_TRAN_STOP = "200u"

# The DC rail of each dead-init stimulus, in volts: one value for the deck's
# supply card and the request's initial ``nfb``, which must be equal for the
# core to start in its zero-current state. The first is the matched pair's,
# the second the 5 V case's.
DEADINIT_2V0_RAIL_V = 2.0
DEADINIT_5V0_RAIL_V = 5.0


# The determinism control (README "Controls"): a candidate's trip grid at
# mismatch_scale 0, four seeds per point that must agree to every printed
# digit -- the #555 candidate's, and the same control over its
# enlarged-input-pair variant. The #555 envelope was measured on a request
# that waited 600 s for batch capacity (the reproduce command's
# `--wait-for-capacity 600`), not the shared default the plain trip requests
# carry; the request keeps that wait so the committed bytes stay the ones
# the evidence cites, and the variant's control is the same request.
MC0_CAPACITY_WAIT_S = 600
MC0 = {
    "n": 4, "seed": 20261122, "vary": "mismatch", "seed_scope": "point", "mismatch_scale": 0,
}


def trip_mc0(req):
    """The determinism control over ``req``, a candidate's grading request
    from ``trip()``, which is left as it was."""
    return {
        **req,
        "batch": {**req["batch"], "capacity_wait_s": MC0_CAPACITY_WAIT_S},
        "monte_carlo": dict(MC0),
    }


# The seeded mismatch campaigns' scheduling (README gate 1 and study 4,
# issues #555 and #1183): as the reproduce commands and the committed yield
# reports ran them -- the 600 s capacity wait, a 2400 s job timeout, four
# batch hosts and a 300 s unit timeout, in place of the envelope's 1800 s
# wait and 3000 s timeout.
CAMPAIGN_CAPACITY_WAIT_S = 600
CAMPAIGN_JOB_TIMEOUT_S = 2400
CAMPAIGN_HOSTS = 4
CAMPAIGN_TIMEOUT_S = 300


def campaign(req):
    """The seeded mismatch campaign over ``req``, a candidate's grading
    request from ``trip()``: that request's DUT, grid, transient and the
    three measurement rows with their limits -- the contract its candidate is
    graded on -- under the campaign's own scheduling, Monte Carlo draws, negative
    control and yield criteria, in the committed key order.

    The enlarged-pair campaign (study 4) is this over study 3's DUT with
    nothing else changed, so the two are the same draws on two circuits
    and the comparison the README reports is paired seed for seed; derived
    from the grading request rather than typed out, a campaign cannot drift
    from the trip request its candidate is graded on, and an edit to the
    shared measurement rows reaches every campaign as it reaches the trip
    requests. The draws, the negative control and the criteria are the
    committed record's: they are the inputs the cited yield reports were
    measured against."""
    control_mismatch_scale = 2.5
    return {
        "netlist": req["netlist"],
        "engine": req["engine"],
        "models": req["models"],
        "corners": req["corners"],
        "batch": {
            **req["batch"],
            "capacity_wait_s": CAMPAIGN_CAPACITY_WAIT_S,
            "job_timeout_s": CAMPAIGN_JOB_TIMEOUT_S,
        },
        "remote": {"hosts": CAMPAIGN_HOSTS},
        "backend": "batch",
        "analysis": req["analysis"],
        "monte_carlo": {
            "n": 1000, "seed": 20261120, "vary": "mismatch", "seed_scope": "point",
            "mismatch_scale": 1, "k_sigma": 3, "window_scope": "per_corner",
        },
        "negative_control": {
            "description": f"{control_mismatch_scale}x per-instance mismatch sigma "
            f"(mismatch_scale {control_mismatch_scale}), independently seeded",
            "monte_carlo": {"mismatch_scale": control_mismatch_scale, "seed": 20261121},
        },
        "confidence": 0.95,
        "target_ci_halfwidth": 0.01,
        "min_samples": 2,
        "measurements": req["measurements"],
        "options": {**req["options"], "timeout_s": CAMPAIGN_TIMEOUT_S},
    }


# The slow trip grid's edge (issue #1201): the #555 candidate's trip triangle
# at 200 us per edge, the rate body-startup-ramp-slow.spice climbs at. The
# committed gate-2 trips were measured on the 20 us harness ramp, which the
# study shows is not slow enough for the lockout transition it probes; this
# is the same triangle, DUT and graded windows at a rate ten times slower,
# so the two envelopes differ in the ramp rate alone. One number: the slow
# decks' vsup card (SLOW_RAMP) takes the triangle's peak and its return to
# zero from this, and the request its falling search's start and its window,
# through trip()'s ``edge_s``.
SLOW_TRIP_EDGE_S = 200e-6


# The response run's own windows (issue #1202). The released state is read up
# to where the rail leaves its 6 V plateau, taken from the source deck's own
# supply card (response_step_start()); the locked-out state is read over the
# last 100 ns of the run, which ends at the shared response stop.
RESPONSE_END_WINDOW_S = 100e-9


def response_step_start(deck_text):
    """The time token at which the rail starts falling in ``deck_text``, the
    study's response source deck: the second point of its one active
    ``vsup VDD_DRV 0 pwl`` card, whose shape is plateau, step, hold --
    ``pwl(0 high onset high end_of_step low stop low)``. A deck with no such
    card, several, or another shape is refused."""
    name = BANDGAP_RESPONSE_DECK.name
    cards = re.findall(
        r"^[ \t]*vsup[ \t]+VDD_DRV[ \t]+0[ \t]+pwl\b(.*)$",
        deck_text,
        flags=re.MULTILINE | re.IGNORECASE,
    )
    if len(cards) != 1:
        raise ValueError(
            f"{name}: expected one active vsup VDD_DRV 0 pwl card, found {len(cards)}"
        )
    points = re.fullmatch(
        r"[ \t]*\([ \t]*0[ \t]+(\S+)[ \t]+(\S+)[ \t]+\1[ \t]+\S+"
        r"[ \t]+(\S+)[ \t]+\S+[ \t]+\3[ \t]*\)[ \t]*(?:(?:;|//|\$).*)?",
        cards[0],
    )
    if points is None or float(points[3]) >= float(points[1]):
        raise ValueError(
            f"{name}: the vsup VDD_DRV 0 pwl card is not a plateau, falling step "
            f"and hold: {cards[0].strip()}"
        )
    return points[2]


def response_state(step_start):
    """The two states the response stimulus assumes, read off the same run
    as the graded delay: released at 6 V before the step (up to
    ``step_start``, the source deck's own onset), locked out at
    1.8 V at its end. A corner that started locked out, or released again
    after ``OUT`` first went low, would otherwise report a delay that means
    nothing. Released is graded on ``lockout`` at the harness's fixed level,
    as the 5 V hold grades it. Locked out is graded on ``OUT`` at the
    response row's own low proxy, as the brown-out hold grades it: at a 1.8 V
    rail the inverters' high level leaves 0.3 V over the 1.5 V level, so
    ``lockout`` there is reported, not graded."""
    stop_s = f"{RESPONSE_STOP_S * 1e9:g}n"
    end_s = f"{(RESPONSE_STOP_S - RESPONSE_END_WINDOW_S) * 1e9:g}n"
    start_window = f"FROM=0 TO={step_start}"
    end_window = f"FROM={end_s} TO={stop_s}"
    return [
        measurement(
            "start_lockout_max",
            f"MAX v(lockout) {start_window}",
            "V", {"max": LOCKOUT_LEVEL_V}, "uvlo",
        ),
        measurement(
            "start_out_min",
            f"MIN v(OUT) {start_window}",
            "V",
        ),
    ] + _locked_out_state("end", end_window)


def candidate_response(netlist, step_start):
    """The sign-off response request over a ``Vbe``/``dVbe`` candidate's body
    (issue #1202): ``harness/klt_uvlo.py``'s ``response()`` -- its stimulus,
    analysis, grid and graded row unchanged -- with the study's own rows
    appended after the graded one: the two assumed states and the divider-tap
    time. ``step_start`` is the stimulus's onset, response_step_start()."""
    req = response(netlist)
    # Reported, not graded: how long after the response trigger the divider
    # tap falls to the reference, i.e. when the comparator's two inputs
    # cross. The rest of the graded delay is the comparator, the buffer and
    # the pulldown, so this row says which part a slow corner spends its
    # time in. on_unreached "null" keeps this report-only probe from erroring
    # a corner on its own.
    tap_cross = response_delay(
        "tap_cross_s", "par('v(ndiv)-v(nvref)') VAL=0", on_unreached="null",
    )
    req["measurements"] += response_state(step_start) + [tap_cross]
    return req


def _dut_include(dut):
    """The ``.include`` card of ``dut``, a DUT netlist beside ``klt/``. Every
    DUT include of the study is spelled here: the card a body is rendered
    with is the card a later derivation looks for in it (issue #2313)."""
    return f'.include "../{dut}"'


# The PDK-resistor candidate (issue #555, DR-0024 gate 2): the DUT the
# mismatch budget below instruments, and the one three of the variant decks
# include by the card PDK_R_INCLUDE names.
BUDGET_CANDIDATE = HERE.parent / "uvlo_bandgap_ref_pdk_r.spice"
BUDGET_BODY = "body-bandgap-pdk-r-budget.spice"
PDK_R_TRIP_DECK = "body-bandgap-pdk-r-trip.spice"
PDK_R_TRIP_SLOW_DECK = "body-bandgap-pdk-r-trip-slow.spice"
PDK_R_RESPONSE_DECK = "body-bandgap-pdk-r-response.spice"
PDK_R_INCLUDE = _dut_include(BUDGET_CANDIDATE.name)

# The study's two source decks (issue #1273): the #457 candidate's trip and
# response bodies, hand-kept. Every other trip and response body of the
# study is the text of one of these from the original header on -- the
# options, the load and the stimulus cards -- under the header the deck has
# always carried, with the cards the README documents substituted
# (VARIANT_DECKS), so a change to a shared card reaches every variant and
# two variants differ in the documented cards alone; and every startup body
# is the trip deck's cards alone under its own header (startup_cases()). The
# #457 DUT every variant swaps, and the harness triangle the slow deck and
# each startup body re-times. The two mirror variants' DUTs are named here
# once, for their trip decks and their startup grids alike.
BANDGAP_TRIP_DECK = HERE / "body-bandgap-trip.spice"
BANDGAP_RESPONSE_DECK = HERE / "body-bandgap-response.spice"
IDEAL_DUT = "uvlo_bandgap_ref.spice"
IDEAL_DUT_INCLUDE = _dut_include(IDEAL_DUT)
STACKED_DUT = "uvlo_stacked_ref.spice"
STACKED_TRIP_DECK = "body-trip.spice"
BIGPAIR_DUT = "uvlo_bandgap_ref_pdk_r_bigpair.spice"
BIGPAIR_TRIP_DECK = "body-bandgap-pdk-r-bigpair-trip.spice"
BIGMIRROR_DUT = "uvlo_bandgap_ref_pdk_r_bigmirror.spice"
BIGMIRROR_TRIP_DECK = "body-bandgap-pdk-r-bigmirror-trip.spice"
LMOS_DUT = "uvlo_bandgap_ref_pdk_r_bigmirror_lmos.spice"
LMOS_INCLUDE = _dut_include(LMOS_DUT)
LMOS_SLOW_DECK = "body-bandgap-pdk-r-bigmirror-lmos-trip-slow.spice"


def _triangle_card(edge_s):
    """The 0 -> 6 -> 0 V ``vsup`` card that peaks at ``edge_s`` seconds."""
    return f"vsup VDD_DRV 0 pwl(0 0 {edge_s * 1e6:g}u 6 {2 * edge_s * 1e6:g}u 0)"


HARNESS_RAMP = _triangle_card(TRIP_EDGE_S)
SLOW_RAMP = _triangle_card(SLOW_TRIP_EDGE_S)

# Each variant deck's own header, as committed: the study's preamble, the
# cards it documents, and the bare ``*`` the original header follows.
_STACKED_HEADER = f"""\
* uvlo-reference-study (issue #412): copy of ../../uvlo-trip-verification/klt/body-trip.spice;
* ONLY the DUT .include differs (candidate ../{STACKED_DUT}). Original header follows.
*
"""
_PDK_R_HEADER = f"""\
* uvlo-reference-study (issue #555, DR-0024 gate 2): copy of
* body-bandgap-trip.spice; ONLY the DUT .include differs (the PDK-resistor
* candidate ../{BUDGET_CANDIDATE.name}). Original header follows.
*
"""
_BIGPAIR_HEADER = f"""\
* uvlo-reference-study (issue #1183, input-pair sizing experiment): copy of
* body-bandgap-pdk-r-trip.spice; ONLY the DUT .include differs (the
* enlarged-input-pair variant ../{BIGPAIR_DUT}).
* Original header follows.
*
"""
_BIGMIRROR_HEADER = f"""\
* uvlo-reference-study (issue #1219, core-mirror sizing experiment): copy of
* {BIGPAIR_TRIP_DECK}; ONLY the DUT .include differs (the
* resized-mirror variant ../{BIGMIRROR_DUT}).
* Original header follows.
*
"""
# The slow deck's header is its #1201 preamble over the #555 deck's own: it
# is a copy of that deck, as that is of the #457 one.
_SLOW_HEADER = """\
* uvlo-reference-study (issue #1201): copy of body-bandgap-pdk-r-trip.spice;
* ONLY the vsup triangle's rate differs -- 200 us per edge in place of 20 us,
* the startup grid's slow-ramp rate (body-startup-ramp-slow.spice) -- so the
* PDK-resistor candidate's falling and rising trips are read on the same
* 0 -> 6 V -> 0 V triangle, DUT and boundary condition at both rates. The
* request over this deck (request-bandgap-pdk-r-trip-slow.json) is the gate-2
* trip request at this edge: its falling-crossing search starts at the 200 us
* peak and its transient runs to the 400 us return to zero. Original header
* follows, its 20 us being this deck's 200 us.
*
""" + _PDK_R_HEADER
# The mirror-length sweep's slow deck (issue #1219): the #1201 slow trip
# deck's cards over the length-parameterised copy of the variant, so the
# regulation-exit rails are read on the quasi-static 200 us down-ramp at
# every length the sweep names, 2 um (the enlarged-pair candidate) included.
_LMOS_SLOW_HEADER = f"""\
* uvlo-reference-study (issue #1219, mirror-length sweep): copy of
* body-bandgap-pdk-r-trip-slow.spice; ONLY the DUT .include differs (the
* length-parameterised copy of the resized-mirror variant
* ../{LMOS_DUT}). The request over this
* deck (request-bandgap-pdk-r-bigmirror-headroom.json) is the #1201 slow
* trip request at ten mirror lengths with two reported rows added: the rail
* at which nvref crosses the gate-3 core-alive floor of 1.1 V on each edge.
* Original header follows, its 20 us being this deck's 200 us.
*
""" + _PDK_R_HEADER
_PDK_R_RESPONSE_HEADER = f"""\
* uvlo-reference-study (issue #1202): copy of body-bandgap-response.spice;
* ONLY the DUT .include differs (the PDK-resistor candidate
* ../{BUDGET_CANDIDATE.name}). Original header follows.
*
"""

# The intermediate mirror lengths' mismatch campaigns (issue #1317): the two
# lengths the #1219 evidence brackets -- 6 um, the longest the startup grid
# passes at (165 of 165 units), and 8 um, the first it fails (163 of 165).
# The sweep reads a length through a ``corners.params`` axis over the
# parameterised DUT; a campaign cannot: an added axis is one more difference
# from the committed campaign spec than ``netlist``, and it moves the
# per-point seeds, losing the draw-for-draw pairing with studies 4 and 5. So
# each length gets its own trip body -- the #457 source deck's shared text
# under its own header with the ideal-resistor DUT swapped for the
# parameterised copy of the variant and one ``.param`` card after it. The
# card is the deck's last definition of ``lmos``, the one ngspice applies,
# as the mismatch scale's own card after the ``.lib`` is; the determinism
# control over the body shows it took effect (its ss/-40C rising trip
# reproduces the sweep's at that length).
LMOS_CAMPAIGN_LENGTHS = (6, 8)
_LMOS_LENGTH_HEADER = """\
* uvlo-reference-study (issue #1317, mismatch at the intermediate mirror
* lengths): copy of body-bandgap-pdk-r-bigmirror-trip.spice; the DUT
* .include names the length-parameterised copy of the resized-mirror variant
* (../{dut}) and the .param card after
* it fixes lmos at {length}, the deck's last definition of it -- the one
* ngspice applies -- so this deck is the variant with its five resized
* devices at {length} um and nothing else. The determinism control over this
* deck (request-bandgap-pdk-r-bigmirror-lmos{length}-trip-mc0.json) must
* reproduce the mirror-length sweep's ss/-40C rising trip at {length} um,
* which shows the card took effect. Original header follows.
*
"""


def lmos_trip_deck(length):
    """The trip body of the parameterised DUT at the fixed ``length`` (um):
    ``body-bandgap-pdk-r-bigmirror-lmos<length>-trip.spice``."""
    return f"body-bandgap-pdk-r-bigmirror-lmos{length}-trip.spice"


RATIOS = {"Rsb": "Rsa/Rsb", "Rp": "Rsa/Rp", "R2": "R1/R2"}
# The core mirror pair the #1214 diagnostic steps differentially, by probe
# name, each with the sign of its half of ``mirror_delta``. mismatch_probes()
# puts the half-steps on these devices and budget_requests() spaces the sweep
# by the same devices' threshold sigmas, so the two cannot name different
# pairs.
MIRROR_SIGN = {"MP1": "+", "MP2": "-"}


@dataclass(frozen=True)
class Probe:
    device: str
    parameter: str
    step: float
    sigma: Optional[float] = None


@dataclass(frozen=True)
class VariantDeck:
    """One trip or response body rendered from a source deck: the ``source``
    deck it shares its text with, the ``header`` it keeps, and the
    ``(committed, variant)`` pairs of cards ``replaced`` in that shared text
    -- each committed card exactly once, or the deck is not the
    single-change comparison the study documents. A ``variant`` may stand
    for more cards than the one it replaces where the study documents them
    together: the intermediate mirror lengths' bodies (issue #1317) swap the
    DUT include for the parameterised copy's and fix its length in the same
    place."""

    source: Path
    header: str
    replaced: tuple


VARIANT_DECKS = {
    STACKED_TRIP_DECK: VariantDeck(
        BANDGAP_TRIP_DECK,
        _STACKED_HEADER,
        ((IDEAL_DUT_INCLUDE, _dut_include(STACKED_DUT)),),
    ),
    PDK_R_TRIP_DECK: VariantDeck(
        BANDGAP_TRIP_DECK, _PDK_R_HEADER, ((IDEAL_DUT_INCLUDE, PDK_R_INCLUDE),)
    ),
    BIGPAIR_TRIP_DECK: VariantDeck(
        BANDGAP_TRIP_DECK,
        _BIGPAIR_HEADER,
        ((IDEAL_DUT_INCLUDE, _dut_include(BIGPAIR_DUT)),),
    ),
    BIGMIRROR_TRIP_DECK: VariantDeck(
        BANDGAP_TRIP_DECK,
        _BIGMIRROR_HEADER,
        ((IDEAL_DUT_INCLUDE, _dut_include(BIGMIRROR_DUT)),),
    ),
    LMOS_SLOW_DECK: VariantDeck(
        BANDGAP_TRIP_DECK,
        _LMOS_SLOW_HEADER,
        ((IDEAL_DUT_INCLUDE, LMOS_INCLUDE), (HARNESS_RAMP, SLOW_RAMP)),
    ),
    PDK_R_TRIP_SLOW_DECK: VariantDeck(
        BANDGAP_TRIP_DECK,
        _SLOW_HEADER,
        ((IDEAL_DUT_INCLUDE, PDK_R_INCLUDE), (HARNESS_RAMP, SLOW_RAMP)),
    ),
    PDK_R_RESPONSE_DECK: VariantDeck(
        BANDGAP_RESPONSE_DECK,
        _PDK_R_RESPONSE_HEADER,
        ((IDEAL_DUT_INCLUDE, PDK_R_INCLUDE),),
    ),
    # The intermediate mirror lengths' trip bodies (issue #1317), one per
    # length the mismatch campaign runs at: the parameterised DUT's include
    # with the length fixed by the card after it.
    **{
        lmos_trip_deck(length): VariantDeck(
            BANDGAP_TRIP_DECK,
            _LMOS_LENGTH_HEADER.format(dut=LMOS_DUT, length=length),
            ((IDEAL_DUT_INCLUDE, f"{LMOS_INCLUDE}\n.param lmos={length}"),),
        )
        for length in LMOS_CAMPAIGN_LENGTHS
    },
}


def _shared_deck(text, source):
    """``text``, the source deck named ``source``, from the original header
    on: the study's own header ends at the deck's first bare ``*`` line, and
    what follows it -- the sign-off deck the study copied, its comments, the
    options, the load and the stimulus -- is what every variant of the deck
    shares."""
    lines = text.split("\n")
    if "*" not in lines:
        raise ValueError(f"{source}: no bare * after the study's header")
    return "\n".join(lines[lines.index("*") + 1 :])


def _substituted(text, replaced, source):
    """Replace each expected one-line SPICE card once, keeping surrounding text."""
    for committed, variant in replaced:
        # Match the card's tokens from the start of a line to its end or
        # inline comment. Spaces and tabs between tokens cannot cross lines.
        card = r"[ \t]+".join(re.escape(token) for token in committed.split())
        pattern = rf"^([ \t]*){card}(?=[ \t]*(?:$|;|//|\$))"
        text, count = re.subn(
            pattern, lambda match: match[1] + variant, text, flags=re.MULTILINE
        )
        if count != 1:
            raise ValueError(f"expected one active {committed} in {source}, found {count}")
    return text


def render_deck(deck, shared_text):
    """Render the shared source text under the variant's own header,
    replacing each documented card exactly once."""
    return deck.header + _substituted(shared_text, deck.replaced, deck.source.name)


def variant_decks(sources):
    """Every variant body, by file name, from ``sources``, the text of each
    source deck by path -- all rendered before any is written, so a source
    deck short of a documented card writes nothing."""
    shared_by_source = {}
    decks = {}
    for name, deck in VARIANT_DECKS.items():
        source = deck.source
        if source not in shared_by_source:
            shared_by_source[source] = _shared_deck(sources[source], source.name)
        decks[name] = render_deck(deck, shared_by_source[source])
    return decks


# The DUT of the negative control (issue #943): the #457 candidate with
# XMKICK deleted, which that one startup body includes in the candidate's
# place.
NOKICK_DUT = "uvlo_bandgap_ref_nokick.spice"


@dataclass(frozen=True)
class StartupDeck:
    """One startup body (issue #1279): the ``title`` its header opens with,
    the ``supply`` card that takes the #457 trip body's triangle's place,
    the ``stimulus`` paragraph of its header, and the DUT netlist ``dut`` it
    includes -- the #457 candidate's, which the trip body's own include
    already names, but for the MKICK-deleted negative control. The boundary
    paragraph between the two is every startup body's alike."""

    title: str
    supply: str
    stimulus: str
    dut: str = IDEAL_DUT


def _ramp_to_hold_supply(edge, stop, volts):
    return f"vsup VDD_DRV 0 pwl(0 0 {edge} {volts} {stop} {volts})"


def _hold_deck(title, volts, state):
    """One stuck-rail hold's deck: the supply card ramps to ``volts`` by
    ``HOLD_RAMP_END`` and parks there to ``HOLD_TRAN_STOP``, the stop its
    request runs to (issue #1786). ``state`` closes the header's stimulus
    paragraph with what that parked level must show."""
    ramp_us = HOLD_RAMP_END.removesuffix("u")
    stop_us = HOLD_TRAN_STOP.removesuffix("u")
    return StartupDeck(
        title,
        _ramp_to_hold_supply(HOLD_RAMP_END, HOLD_TRAN_STOP, volts),
        f"pwl 0 -> {volts} V over {ramp_us} us, then hold {volts} V to "
        f"{stop_us} us. {state}",
    )


def startup_cases():
    """Build the Gate 3 (deck, request) pairs in stimulus order.

    The base and derived grids reuse this list. Each request's netlist
    supplies both the body filename and the corresponding request filename.
    """
    def ramp_1ns(from_s, to_s):
        return _settled(from_s, to_s) + [_t_alive()]

    # Each zero-origin ramp's edge duration: its PWL point and every header
    # reference to that stimulus render from it (issue #1939). One per ramp,
    # so each rate can be edited alone.
    slow_edge_us = 200
    harness_edge_us = 20
    fast_edge_us = 2
    vfast_edge_ns = 200
    brownout_stop = f"{BROWNOUT_TRAN_STOP_US}u"
    # The graded 2.0 V dead-init request, built once: its MKICK-deleted
    # negative control below is derived from it (issue #943).
    deadinit_2v0 = _deadinit(
        "body-startup-deadinit-2v0.spice",
        DEADINIT_2V0_TRAN_STEP, DEADINIT_2V0_TRAN_STOP,
        graded_output=True, rail=DEADINIT_2V0_RAIL_V,
    )
    return [
        # Power-on ramp rates, slow to the 1 ns edge. Slow: crossings graded.
        (
            StartupDeck(
                f"startup grid, power-on ramp 0 -> 6 V at {slow_edge_us} us per edge (slowest rate).",
                _ramp_to_hold_supply(f"{slow_edge_us}u", f"{RAMP_SLOW_STOP_US}u", 6),
                f"pwl 0 -> 6 V over {slow_edge_us} us, then hold 6 V to {RAMP_SLOW_STOP_US} us. Quasi-static end of the\n"
                "rate axis; the release/assert crossings of `lockout` are graded on it.",
            ),
            _ramp_or_hold(
                "body-startup-ramp-slow.spice", "100n", "220u", f"{RAMP_SLOW_STOP_US}u",
                ramp_slow,
            ),
        ),
        (
            StartupDeck(
                f"startup grid, power-on ramp 0 -> 6 V at {harness_edge_us} us per edge (harness rate).",
                _ramp_to_hold_supply(f"{harness_edge_us}u", f"{RAMP_HARNESS_STOP_US}u", 6),
                f"pwl 0 -> 6 V over {harness_edge_us} us, then hold to {RAMP_HARNESS_STOP_US} us -- the same edge rate the\n"
                "trip envelopes (0024 and the DR-0018 baseline) ramp at.",
            ),
            _ramp_or_hold(
                "body-startup-ramp-harness.spice", "10n", "50u", f"{RAMP_HARNESS_STOP_US}u",
                ramp_slow,
            ),
        ),
        # Fast: no comparator can assert inside the ramp's own sub-us window
        # crossing, so a no-crossing .meas would read as a false error; the
        # settled end state is graded instead (plan states this per rate).
        (
            StartupDeck(
                f"startup grid, power-on ramp 0 -> 6 V at {fast_edge_us} us per edge (fast).",
                _ramp_to_hold_supply(f"{fast_edge_us}u", f"{RAMP_FAST_STOP_US}u", 6),
                f"pwl 0 -> 6 V over {fast_edge_us} us, then hold to {RAMP_FAST_STOP_US} us. Fast enough that the core\n"
                "(XCC 3.2 pF, ~2 us startup) is still settling while VDD crosses the trip\n"
                "window; graded on the settled end state, crossings reported where they\n"
                "exist.",
            ),
            _ramp_or_hold(
                "body-startup-ramp-fast.spice", "1n", "50u", f"{RAMP_FAST_STOP_US}u",
                _settled,
            ),
        ),
        (
            StartupDeck(
                f"startup grid, power-on ramp 0 -> 6 V at {vfast_edge_ns} ns per edge (very fast).",
                _ramp_to_hold_supply(f"{vfast_edge_ns}n", f"{RAMP_VFAST_STOP_US}u", 6),
                f"pwl 0 -> 6 V over {vfast_edge_ns} ns, then hold to {RAMP_VFAST_STOP_US} us. No UVLO comparator can\n"
                f"assert inside a {vfast_edge_ns} ns cold ramp; graded on the settled end state only.",
            ),
            _ramp_or_hold(
                "body-startup-ramp-vfast.spice", "0.1n", "18u", f"{RAMP_VFAST_STOP_US}u",
                _settled,
            ),
        ),
        (
            StartupDeck(
                "startup grid, power-on step 0 -> 6 V with the 1 ns edge of\n"
                "../../uvlo-trip-verification/klt/body-response.spice.",
                f"vsup VDD_DRV 0 pwl(0 0 500n 0 501n 6 {RAMP_1NS_STOP_US}u 6)",
                "pwl 0 V until 500 ns, 0 -> 6 V in 1 ns (body-response.spice's own edge\n"
                f"rate), then hold to {RAMP_1NS_STOP_US} us. Graded on the settled end state only -- VDD\n"
                "spends 1 ns below the trip window from cold, which bounds any design.\n"
                f"The {RAMP_1NS_STOP_US} us hold (not 10 us) leaves the coldest corner time to finish\n"
                "starting: a first fleet run with a 10 us window graded ff/-40C at\n"
                "nvref = 0.62 V, still mid-startup, while the 200 ns-edge member shows the\n"
                "same corner settled at 1.216 V by 18-20 us -- a window artifact, not a\n"
                "start failure, and the reason this request also carries t_alive.",
            ),
            _ramp_or_hold(
                "body-startup-ramp-1ns.spice", "0.1n", "30u", f"{RAMP_1NS_STOP_US}u",
                ramp_1ns,
            ),
        ),
        # Stuck rails: the dynamic form of 0024's settled table.
        (
            _hold_deck(
                "startup grid, power-on to a stuck 2.0 V rail (below the falling-trip\n"
                "window, the 0024 'released at 2 V' failure level).",
                2,
                "Settled `lockout` must\n"
                "be HIGH and OUT low: with MKICK deleted this exact level released OUT at\n"
                "27 C in record 0024's table.",
            ),
            _hold("body-startup-hold-2v0.spice", hold_below),
        ),
        (
            _hold_deck(
                "startup grid, power-on to a stuck 3.0 V rail (inside/below the window).",
                3,
                "The middle row of\n"
                "record 0024's 27 C table (lockout must stay HIGH).",
            ),
            _hold("body-startup-hold-3v0.spice", hold_below),
        ),
        (
            _hold_deck(
                "startup grid, power-on to a normal 5.0 V rail.",
                5,
                "5 V is above every\n"
                "corner's rising trip, so the settled state must be RELEASED (lockout low)\n"
                "with the core alive -- the 0024 5 V row, now at 15 corners.",
            ),
            _hold("body-startup-hold-5v0.spice", hold_5v),
        ),
        # Brown-out and re-ramp from a partially discharged rail.
        (
            StartupDeck(
                "startup grid, brown-out and re-ramp from a partially discharged rail.",
                "vsup VDD_DRV 0 pwl(0 0 20u 6 60u 6 60.000001u 1.5 "
                f"{BROWNOUT_RERAMP_ONSET_US}u 1.5 {BROWNOUT_RERAMP_END_US}u 6 {brownout_stop} 6)",
                "0 -> 6 V (20 us), hold to 60 us; 6 -> 1.5 V in 1 ns (body-response.spice's\n"
                "edge rate -- 1.5 V is below the core's regulation headroom but not 0, the\n"
                "partial-discharge state); hold 1.5 V to "
                f"{BROWNOUT_RERAMP_ONSET_US} us; re-ramp 1.5 -> 6 V over\n"
                f"{BROWNOUT_RERAMP_SLEW_US} us; hold to {BROWNOUT_TRAN_STOP_US} us. OUT must stay low through the hold and the re-ramp\n"
                "release must sit at/above the falling-window floor.",
            ),
            base(
                "body-startup-brownout.spice",
                tran("5n", brownout_stop),
                brownout(brownout_stop),
            ),
        ),
        # Dead-initialised core, 0024's adverse initial condition.
        (
            StartupDeck(
                f"startup grid, dead-initialised core at a fixed {DEADINIT_2V0_RAIL_V} V rail (.ic/uic).",
                f"vsup VDD_DRV 0 dc {DEADINIT_2V0_RAIL_V:g}",
                f"vsup dc {DEADINIT_2V0_RAIL_V:g}; the request's options.initial_conditions set the mirror gate\n"
                f"nfb = {DEADINIT_2V0_RAIL_V} V (pfets off = the zero-current state) and uic zeroes every\n"
                "other node -- record 0024's adverse initial condition, at 15 corners.\n"
                "The core must restart (nvref ~1.2 V) and lockout must stay HIGH.",
            ),
            deadinit_2v0,
        ),
        (
            StartupDeck(
                f"startup grid, dead-initialised core at a fixed {DEADINIT_5V0_RAIL_V} V rail (.ic/uic).",
                f"vsup VDD_DRV 0 dc {DEADINIT_5V0_RAIL_V:g}",
                f"vsup dc {DEADINIT_5V0_RAIL_V:g}; options.initial_conditions set nfb = {DEADINIT_5V0_RAIL_V} V and uic zeroes the\n"
                f"rest, exactly 0024's probe. The core must restart; at {DEADINIT_5V0_RAIL_V:g} V the settled\n"
                "lockout state is LOW (released), which is correct -- the discriminator is\n"
                "nvref, and the 2 V variant carries the output-state grades.",
            ),
            _deadinit(
                "body-startup-deadinit-5v0.spice",
                "10n", DEADINIT_5V0_TRAN_STOP,
                graded_output=False, rail=DEADINIT_5V0_RAIL_V,
            ),
        ),
        # Negative control: the 2.0 V dead-init request above -- same transient,
        # measurements, limits and initial condition -- on the MKICK-deleted DUT,
        # at the single deterministic point (tt/27 C) 0024 measured by hand.
        (
            StartupDeck(
                f"startup grid NEGATIVE CONTROL: dead-initialised, MKICK deleted, {DEADINIT_2V0_RAIL_V} V.",
                f"vsup VDD_DRV 0 dc {DEADINIT_2V0_RAIL_V:g}",
                "identical to body-startup-deadinit-2v0.spice except the DUT include: the\n"
                "negative-control netlist whose XMKICK is deleted. This is record 0024's\n"
                "measured unsafe case (settled nvref 0.117 V, lockout LOW at 2 V, 27 C);\n"
                "the same checks that pass the MKICK-present grid must FAIL it.",
                dut=NOKICK_DUT,
            ),
            # Only the deck and the grid differ from the graded request.
            {
                **deadinit_2v0,
                "netlist": "body-startup-deadinit-2v0-nokick.spice",
                "corners": {
                    **deadinit_2v0["corners"],
                    "process": process_entries(["tt"]),
                    "temperature_c": [27.0],
                },
            },
        ),
    ]


# The boundary paragraph of every startup header: the condition each deck
# copies from the #457 trip body, which rendering the cards from that deck
# makes true by construction.
_STARTUP_BOUNDARY_NOTE = """\
* issue #556, decision record 0024 adoption gate 3 -- one stimulus of the
* startup-path grid (see ../README.md "Gate 3: startup path"). Copies of
* body-bandgap-trip.spice's boundary condition: same DUT include (../{dut}),
* same 100k pull-up rpu + 6 fF on OUT, no models/.lib/.temp/.control/.end --
* klt owns those. .options reltol=1e-4 is carried here, not in
* options.ngspice_options: the batch fleet's runner drops that request field.
*
"""


def _comment_lines(text):
    """``text``'s lines, each as a deck comment line."""
    return "".join(f"* {line}\n" for line in text.splitlines())


def _startup_header(deck):
    """The header a startup body carries, as committed: the deck's own
    title, the boundary condition every startup body copies from the #457
    trip body -- stated once, naming the DUT the deck includes -- and the
    deck's own stimulus paragraph."""
    return (
        _comment_lines(deck.title)
        + _STARTUP_BOUNDARY_NOTE.format(dut=deck.dut)
        + _comment_lines(f"Stimulus: {deck.stimulus}")
    )


def _trip_boundary(trip_text):
    """The boundary cards of ``trip_text``, the #457 trip body: its text from
    its first card on -- the option, the two includes, the load, the ground
    tie and the triangle a startup body replaces -- with the deck's own
    header left off, since each startup body carries its own naming its
    stimulus."""
    lines = trip_text.split("\n")
    first = next(
        (
            i
            for i, line in enumerate(lines)
            if line.strip() and not line.startswith("*")
        ),
        None,
    )
    if first is None:
        raise ValueError(f"{BANDGAP_TRIP_DECK.name}: no card below its header")
    return "\n".join(lines[first:])


def render_startup_deck(deck, trip_boundary):
    """Render the shared trip boundary under this startup deck's header.

    Replace the triangle with the deck's supply card and the candidate's
    include with the deck's DUT include. Each card must occur exactly once.
    """
    replaced = (
        (HARNESS_RAMP, deck.supply),
        (IDEAL_DUT_INCLUDE, _dut_include(deck.dut)),
    )
    return _startup_header(deck) + _substituted(
        trip_boundary, replaced, BANDGAP_TRIP_DECK.name
    )


def mismatch_probes(trip_deck=None):
    """Keep the trip stimulus and instance cards. Select one signed probe by ID.

    ``trip_deck`` is the rendered ``PDK_R_TRIP_DECK``; without it (the
    standalone replay) it is rendered here from the source deck."""
    probes = []

    def select(probe):
        probes.append(probe)
        index = len(probes)
        return f"{probe.step:g}*((probe=={index})-(probe=={-index}))"

    # These are the fets_mm wrappers' primitive m0 cards, with their two
    # random inputs replaced by deterministic delvto and mulu0 parameters.
    body = [
        "* Generated by gen_startup_requests.py from the PDK-R trip candidate.",
        ".param probe=0 mirror_delta=0",
    ]
    for model in PELGROM:
        body += [
            f".subckt probe_{model} d g s b w=10u l=2u nf=1 m=1 as=0 ad=0 ps=0 pd=0",
            "+ nrd=0 nrs=0 sa=0 sb=0 sd=0 dv=0 du=0",
            f"m0 d g s b {model} ad=ad as=as delvto=dv l=l m=m mulu0='1+du' nf=nf",
            "+ nrd=nrd nrs=nrs pd=pd ps=ps sa=sa sb=sb sd=sd w=w",
            f".ends probe_{model}",
        ]

    for line in BUDGET_CANDIDATE.read_text().splitlines():
        if not line or line.startswith("*"):
            continue
        if line.startswith("XM"):
            device, _, _, _, _, model, geometry = line.split(maxsplit=6)
            size = re.match(r"L=([.\d]+)u W=([.\d]+)u nf=1\b", geometry)
            if not size:
                raise ValueError(f"{device}: expected single-finger L/W geometry in µm")
            length, width = map(float, size.groups())
            line = line.replace(f" {model} ", f" probe_{model} ")
            vth_sigma = model_sigma(model, length, width, "delvto")
            name = device[1:]
            threshold = select(Probe(name, "delvto", 0.001, vth_sigma))
            if name in MIRROR_SIGN:
                threshold += f"{MIRROR_SIGN[name]}mirror_delta/2"
            line += f" dv='{threshold}'"
            mobility_sigma = model_sigma(model, length, width, "mulu0")
            if mobility_sigma:
                mobility = select(Probe(name, "mulu0", 0.001, mobility_sigma))
                line += f" du='{mobility}'"
        elif line.startswith("XR"):
            device = line.split()[0][1:]
            if device in RATIOS:
                delta = select(Probe(RATIOS[device], "ratio", 0.01))
                # Divide body AND ends by (1+delta). The PDK uses s for the
                # ends; keep r_l fixed for both substrate capacitances.
                line += f" s='1/(1+{delta})' r_l='r_length-2*r_dl' r_n='s*r_l/r_w'"
        body.append(line)

    # The instrumented deck is the PDK-resistor trip body with its DUT
    # inlined: the same text the generator writes to PDK_R_TRIP_DECK, so the
    # standalone trip_budget.py replay needs only the source deck.
    if trip_deck is None:
        variant = VARIANT_DECKS[PDK_R_TRIP_DECK]
        source = variant.source
        trip_deck = render_deck(variant, _shared_deck(source.read_text(), source.name))
    circuit = "\n".join(
        line for line in trip_deck.splitlines() if not line.startswith("*")
    )
    deck = _substituted(circuit, ((PDK_R_INCLUDE, "\n".join(body)),), PDK_R_TRIP_DECK)
    return probes, deck.lstrip() + "\n"


def probe_axis(probes):
    """Signed probe IDs: +/- each one-based probe, and the zero control."""
    return range(-len(probes), len(probes) + 1)


MIRROR_NODES = (sqrt(5 - sqrt(10)), sqrt(3), sqrt(5 + sqrt(10)))


def budget_requests(trip_deck, grading_request):
    """The #1214 device-budget and mirror requests over the instrumented
    ``trip_deck``, the rendered ``PDK_R_TRIP_DECK``, with the instrumented
    deck's text: ``(deck, grid, diagnostic)``.

    Each request is ``grading_request``, the completed request over that
    deck, with the instrumented deck's name and its own ``corners``, so the
    diagnostics run on the timing and rows the candidate is graded on.

    The deck is returned rather than written here, so ``main()`` writes it
    with the other bodies once every request is built: a DUT without the
    matched mirror pair stops the run with nothing written, not a new
    budget deck beside the prior run's requests."""
    probes, deck = mismatch_probes(trip_deck)
    grid = {
        **grading_request,
        "netlist": BUDGET_BODY,
        "corners": {
            **grading_request["corners"],
            "params": {"probe": list(probe_axis(probes))},
        },
    }

    # Nonlinear mirror check at the one outlier in the first-order grid.
    # 3- and 5-point Gauss-Hermite abscissas for a standard normal variable.
    pair = [
        p for p in probes if p.device in MIRROR_SIGN and p.parameter == "delvto"
    ]
    if (
        sorted(MIRROR_SIGN[p.device] for p in pair) != ["+", "-"]
        or pair[0].sigma != pair[1].sigma
    ):
        raise ValueError("equal and opposite mirror steps require two matched devices")
    sigma = sqrt(sum(p.sigma**2 for p in pair))
    positive = [sigma * z for z in MIRROR_NODES]
    diagnostic = {
        **grading_request,
        "netlist": BUDGET_BODY,
        "corners": {
            **grading_request["corners"],
            "process": process_entries(["ss"]),
            "temperature_c": [-40.0],
            "params": {
                "mirror_delta": [-d for d in reversed(positive)] + [0.0] + positive
            },
        },
    }
    return deck, grid, diagnostic


def _startup_request_name(body):
    """The file the startup request over ``body`` is written to: the deck's
    own case name (issue #1034), ``body-startup-hold-3v0.spice`` being
    ``request-startup-hold-3v0.json``.

    ``main()`` typed each case's identifier twice per startup request -- as
    the key of its ``reqs`` dict and again as the deck the request runs --
    and the byte comparison holds each request to what its generator writes
    today, so the 3 V hold pointed at the 2 V deck and regenerated left the
    3 V request on the 2 V stimulus with every test green, while the
    README's replay command names all twelve files and the study reports
    the two decks as separate rows. Each case names its deck once now, and
    ``main()`` passes the completed request's own ``netlist`` -- the field
    that tells klt which deck to run -- here, so a request cannot keep a
    name its deck does not give it. The graded trip requests over the
    baseline decks and their 1k twins also use this rule, as do the two
    candidate response requests. The mc0 controls, campaigns, and budget
    and mirror requests keep explicit names because they share bodies.
    """
    case = body.removeprefix("body-").removesuffix(".spice")
    return f"request-{case}.json"


# The 1k-flavour candidate's startup grid (issue #1234): the committed
# twelve stimuli over the PDK-resistor candidate drawn in the high-sheet
# flavour the installed gf180mcuD build has (the committed grid's DUT is the
# ideal-resistor candidate). The infix sits between ``startup-`` and the
# stimulus in each deck's case name, and the DUT the deck includes -- the
# candidate, or its MKICK-deleted copy for the control -- is the deck's own.
STARTUP_1K_INFIX = "pdk-r-1k"
PDK_R_1K_DUT = "uvlo_bandgap_ref_pdk_r_1k.spice"
PDK_R_1K_NOKICK_DUT = "uvlo_bandgap_ref_pdk_r_1k_nokick.spice"

# The two trip preambles have distinct line breaks in the decks used for replay.
_1K_TRIP_HEADERS = {
    PDK_R_TRIP_DECK: """\
* uvlo-reference-study (issue #1234, the buildable 1k high-sheet flavour):
* copy of {source}; ONLY the DUT .include differs (the
* 1k-flavour variant ../{dut}). Original header follows.
*
""",
    PDK_R_TRIP_SLOW_DECK: """\
* uvlo-reference-study (issue #1234, the buildable 1k high-sheet flavour):
* copy of {source}; ONLY the DUT .include differs
* (the 1k-flavour variant ../{dut}). Original
* header follows.
*
""",
}
_1K_STARTUP_HEADER = """\
* startup grid, 1k-flavour candidate (issue #1234): copy of
* {source}; ONLY the DUT .include differs (the 1k-flavour
* variant ../{dut}). The committed gate-3 grid's DUT is the ideal-R
* candidate; this deck runs the same stimulus and boundary condition on
* the PDK-resistor candidate drawn in the flavour gf180mcuD builds.
* Original header follows.
*
"""


def _dut_include_swapped(decks, source, header, old_dut, dut):
    """``decks[source]`` -- a body rendered in this run -- under ``header``,
    its ``.include`` of the DUT ``old_dut`` swapped for ``dut``'s, both DUTs
    beside the bodies: the one text edit behind every deck a later
    candidate copies from an earlier one's (issue #1424). Both cards are
    ``_dut_include``'s, as the card ``source`` was rendered with is; which
    DUTs a deck trades, and the request and file name it is kept with, stay
    with the caller. The card is replaced exactly where it occurred once in
    ``source``, or generation stops as ``render_deck`` does."""
    return header.format(source=source, dut=dut) + _substituted(
        decks[source], ((_dut_include(old_dut), _dut_include(dut)),), source
    )


def _startup_grid_body(source, infix):
    """The deck of ``source``'s case in the startup grid ``infix`` names:
    ``body-startup-<infix>-<case>.spice``, the ``netlist`` of the twin
    request over it."""
    case = source.removeprefix("body-startup-")
    return f"body-startup-{infix}-{case}"


def startup_grid(decks, cases, infix, dut, header, params=None, *, nokick_dut=None):
    """The startup grid ``infix`` names, each member's deck with its
    request: ``(bodies, requests)``, each by file name.

    One traversal of ``cases`` derives both (issue #1326), as each committed
    case declares its deck beside its request (issue #1301). A member's deck
    name is computed once, from the infix and the ``netlist`` of the
    committed request, and that one name is the file its body is rendered
    under, the ``netlist`` of its request and, through
    ``_startup_request_name``, the file the request is written to -- so a
    grid is named in one call, and no request of it can run a deck that call
    did not render.

    The body is the case's committed one, rendered in this run, under
    ``header`` with the DUT include swapped for ``dut`` -- ``nokick_dut``
    for the negative control's, so a grid's control is its own candidate
    without the kicker; a grid named without a ``nokick_dut`` carries no
    control, and skips that case -- and the request is the committed one with the deck
    swapped: the stimulus, grid, rows, limits and initial condition are the
    committed request's own and cannot drift from them. ``params`` is an
    optional ``corners.params`` axis every member then carries, a deck's own
    parameter swept over the grid. One derivation for every candidate drawn
    over the committed cases (issues #1234 and #1219)."""
    bodies, requests = {}, {}
    for deck, request in cases:
        source = request["netlist"]
        body = _startup_grid_body(source, infix)
        new_dut = nokick_dut if deck.dut == NOKICK_DUT else dut
        if new_dut is None:
            continue
        bodies[body] = _dut_include_swapped(decks, source, header, deck.dut, new_dut)
        twin = {**request, "netlist": body}
        if params is not None:
            twin["corners"] = {**request["corners"], "params": dict(params)}
        requests[_startup_request_name(body)] = twin
    return bodies, requests


def candidate_1k_trip_decks(decks, source_requests):
    """The 1k candidate's two trip decks with their requests, derived from
    the PDK-resistor candidate's: ``(bodies, requests)``, each by file name.

    One traversal of the two cases derives both, as ``startup_grid`` does
    for a startup grid (issue #1427). The body is the PDK-resistor trip
    body, rendered in this run, under the case's replay header with the
    DUT include swapped; the request is the PDK-resistor candidate's
    request over that source body, looked up by file name in
    ``source_requests``. Swapping only the deck preserves the timing of
    each ramp, including the falling search and window for the 200 us edge."""
    bodies, requests = {}, {}
    for source, header in _1K_TRIP_HEADERS.items():
        body = source.replace("-pdk-r-", "-pdk-r-1k-")
        bodies[body] = _dut_include_swapped(
            decks, source, header, BUDGET_CANDIDATE.name, PDK_R_1K_DUT
        )
        requests[_startup_request_name(body)] = {
            **source_requests[_startup_request_name(source)], "netlist": body
        }
    return bodies, requests


# The resized-mirror variant's startup grid (issue #1219): the committed
# twelve over the PDK-resistor candidate with the #1183 input pair and its
# core mirror and amplifier load lengthened, and its MKICK-deleted control.
STARTUP_BIGMIRROR_INFIX = "pdk-r-bigmirror"
BIGMIRROR_NOKICK_DUT = "uvlo_bandgap_ref_pdk_r_bigmirror_nokick.spice"
_BIGMIRROR_STARTUP_HEADER = """\
* startup grid, resized-mirror candidate (issue #1219): copy of
* {source}; ONLY the DUT .include differs (the resized-mirror
* variant ../{dut}). The committed gate-3 grid's DUT is the ideal-R
* candidate; this deck runs the same stimulus and boundary condition on the
* PDK-resistor candidate with its core mirror, amplifier load and input
* pair resized.
* Original header follows.
*
"""

# The mirror-length sweep (issue #1219): the variant's five resized devices
# share one channel length, so one parameter, ``lmos``, carries the circuit
# from the enlarged-pair candidate (2 um, every device as #1183 committed it)
# to the variant (20 um) and back. The headroom request reads the regulation
# rails at each length on the slow trip deck; the sweep runs the committed
# grid's eleven graded members at each length over the same parameterised
# DUT, to find the longest that keeps the grid passing. The negative control
# is not swept: the variant's own grid carries it once.
LMOS_VALUES = (2, 4, 6, 8, 10, 12, 14, 16, 18, 20)
LMOS_PARAMS = {"lmos": list(LMOS_VALUES)}
STARTUP_LMOS_INFIX = "pdk-r-bigmirror-lmos"
_LMOS_STARTUP_HEADER = """\
* startup grid, mirror-length sweep (issue #1219): copy of
* {source}; ONLY the DUT .include differs (the length-parameterised
* copy of the resized-mirror variant ../{dut}). The request sweeps lmos,
* the channel length the variant's five resized devices share, from the
* committed 2 um to the variant's 20 um; at 20 this deck is the variant
* and at 2 the enlarged-pair candidate.
* Original header follows.
*
"""


def regulation_rails():
    """Reported, not graded: the rail levels at which ``nvref`` crosses the
    gate-3 core-alive floor on the slow triangle -- rising on the power-up
    edge and falling on the return -- so the rail a reference needs before it
    regulates is read at every corner and length, where the stuck-rail holds
    of the startup grid read it only where they park (issue #1219)."""
    level = f"v(nvref)={NVREF_FLOOR_V:g}"
    return [
        measurement("regulation_entry_v", f"FIND v(VDD_DRV) WHEN {level} RISE=1", "V"),
        measurement("regulation_exit_v", f"FIND v(VDD_DRV) WHEN {level} {FALLING_EDGE}", "V"),
    ]


def main():
    # Each startup case's request built with its deck, and the rendered
    # bodies, all rendered before the first write: a source deck without a
    # documented card stops the run with nothing written.
    cases = startup_cases()
    # Each source deck is read once, so every body of one run shares one
    # revision of it.
    sources = {
        path: path.read_text()
        for path in (BANDGAP_TRIP_DECK, BANDGAP_RESPONSE_DECK)
    }
    decks = variant_decks(sources)
    # Both candidate response decks share the source deck's supply card.
    step_start = response_step_start(sources[BANDGAP_RESPONSE_DECK])
    # One startup request per deck (issue #1034), each case naming its deck
    # once -- in the builder call paired with the deck it renders -- and
    # written to the file _startup_request_name() makes of the request's own
    # ``netlist`` -- the field that tells klt which deck to run. The body is
    # rendered and its request filed in one traversal (issue #1410), as the
    # derived grids below do, so that one ``netlist`` names both.
    reqs = {}
    trip_boundary = _trip_boundary(sources[BANDGAP_TRIP_DECK])
    for deck, request in cases:
        body = request["netlist"]
        decks[body] = render_startup_deck(deck, trip_boundary)
        reqs[_startup_request_name(body)] = request
    # The grids derived from those cases, one call each (issue #1326), which
    # renders every deck of the grid with the request that runs it: the same
    # twelve over the 1k-flavour candidate (#1234) and over the
    # resized-mirror variant (#1219), each over its own and its control's
    # DUT; then the mirror-length sweep over the parameterised copy of the
    # variant, with the ``lmos`` axis and no ``nokick_dut``, so its graded
    # eleven only.
    for bodies, requests in (
        startup_grid(
            decks, cases, STARTUP_1K_INFIX, PDK_R_1K_DUT, _1K_STARTUP_HEADER,
            nokick_dut=PDK_R_1K_NOKICK_DUT,
        ),
        startup_grid(
            decks, cases, STARTUP_BIGMIRROR_INFIX, BIGMIRROR_DUT,
            _BIGMIRROR_STARTUP_HEADER, nokick_dut=BIGMIRROR_NOKICK_DUT,
        ),
        startup_grid(
            decks, cases, STARTUP_LMOS_INFIX, LMOS_DUT, _LMOS_STARTUP_HEADER,
            LMOS_PARAMS,
        ),
    ):
        decks.update(bodies)
        reqs.update(requests)
    # Apply the sign-off trip request to each candidate body (#412, #457,
    # #555, #1183, #1219). The #1201 deck and the #1219 sweep's headroom
    # deck have a 200 us ramp edge.
    for deck in (STACKED_TRIP_DECK, BANDGAP_TRIP_DECK.name):
        reqs[_startup_request_name(deck)] = trip(deck)
    slow_trip = trip(PDK_R_TRIP_SLOW_DECK, edge_s=SLOW_TRIP_EDGE_S)
    reqs.update({
        _startup_request_name(PDK_R_TRIP_SLOW_DECK): slow_trip,
        # The mirror-length sweep's headroom request (issue #1219): the
        # slow trip request above over the sweep's own slow deck, at every
        # length of the sweep, with the regulation rails reported after the
        # graded rows.
        "request-bandgap-pdk-r-bigmirror-headroom.json": {
            **slow_trip,
            "netlist": LMOS_SLOW_DECK,
            "corners": {**slow_trip["corners"], "params": LMOS_PARAMS},
            "measurements": [*slow_trip["measurements"], *regulation_rails()],
        },
    })
    # The candidates a seeded mismatch campaign runs on (README gate 1,
    # studies 4 and 5, issue #1317): the PDK-resistor candidate, its
    # enlarged-input-pair variant, the resized-mirror variant and that
    # variant at each intermediate mirror length. Each candidate's trip
    # request is built once and its mc0 determinism control and campaign are
    # derived from it, so the three cannot select different decks, grids or
    # trip timing; the campaigns differ in the DUT alone, the same draws on
    # each circuit.
    # Three files share a deck, so each is named for its operation:
    # ``body-<candidate>-trip.spice`` gives ``request-<candidate>-trip.json``,
    # ``request-<candidate>-trip-mc0.json`` and ``campaign-<candidate>.json``.
    for deck in (
        PDK_R_TRIP_DECK,
        BIGPAIR_TRIP_DECK,
        BIGMIRROR_TRIP_DECK,
        *(lmos_trip_deck(length) for length in LMOS_CAMPAIGN_LENGTHS),
    ):
        candidate = deck.removeprefix("body-").removesuffix("-trip.spice")
        req = trip(deck)
        reqs[_startup_request_name(deck)] = req
        reqs[f"request-{candidate}-trip-mc0.json"] = trip_mc0(req)
        reqs[f"campaign-{candidate}.json"] = campaign(req)
    # The mismatch-budget body (issue #1214) is the PDK-resistor trip body
    # instrumented, and its two requests are that candidate's trip request
    # built above, over it.
    budget_deck, budget, mirror = budget_requests(
        decks[PDK_R_TRIP_DECK], reqs[_startup_request_name(PDK_R_TRIP_DECK)]
    )
    decks[BUDGET_BODY] = budget_deck
    reqs["request-bandgap-pdk-r-budget.json"] = budget
    reqs["request-bandgap-pdk-r-mirror.json"] = mirror
    # The 1k-flavour candidate's two trip requests (#1234) are the
    # PDK-resistor candidate's -- the graded 20 us ramp the loop above
    # built and the 200 us one -- over its own two decks, those decks with
    # the DUT include swapped (#1427): derived once both source requests
    # exist, so a change to either reaches its 1k twin.
    bodies, requests = candidate_1k_trip_decks(decks, reqs)
    decks.update(bodies)
    reqs.update(requests)
    # The lockout response-time request over each Vbe/dVbe candidate (issue
    # #1202): the sign-off response request with the study's rows appended.
    ideal_response = candidate_response(BANDGAP_RESPONSE_DECK.name, step_start)
    pdk_response = {**ideal_response, "netlist": PDK_R_RESPONSE_DECK}
    for request in (ideal_response, pdk_response):
        reqs[_startup_request_name(request["netlist"])] = request
    for name, text in decks.items():
        (HERE / name).write_text(text)
    for name, req in reqs.items():
        write_request(HERE / name, req)


if __name__ == "__main__":
    main()
