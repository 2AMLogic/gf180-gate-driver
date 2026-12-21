"""The UVLO `klt sim` request scaffolding both UVLO generators share.

Two generators under ``sim/*/klt/`` emit UVLO requests: the sign-off
generator ``uvlo-trip-verification/klt/gen_requests.py`` (the item-5 trip,
response and drive-rail rows, issue #377) and the reference-study generator
``uvlo-reference-study/klt/gen_startup_requests.py`` (the DR-0024 startup
grid, plus the trip request over each earlier candidate's body, issues #556
and #624). Three parts are the same request in both, so neither defines them:

* :func:`base` -- the UVLO corner assembly around :func:`klt_request.envelope`
  (issue #441): the five MOS corners over the harness's default temperature
  axis, plus the optional axes a request adds -- the tied ``supply_v`` axis
  of the sign-off drive-rail rows, the study's per-request ``process`` /
  ``temps`` overrides, and its ``options.initial_conditions`` rendering
  (klt issue #3881);
* :data:`TEMPS` and :data:`FALLING_LIMITS` / :data:`RISING_LIMITS` -- the
  temperature axis (issue #745) and the DR-0001 trip bounds as klt-shaped
  ``limits`` dicts (issue #727);
* :func:`trip` -- the hysteresis-ramp request, crossed at
  ``uvlo_levels.LOCKOUT_LEVEL_V`` (issue #744). The request gets its default
  ``tran`` step and stop from ``uvlo_transient.trip_tran_args``, the same
  formatter the standalone hysteresis deck uses (issues #768, #1006), and
  the default edge -- the ramp's peak, where its falling-crossing search
  starts -- from ``uvlo_transient.TRIP_EDGE_S``; a caller's ``edge_s`` moves
  both with the one number (issue #1201).
  :func:`klt_request.measurement` uses each row's name for both JSON and SPICE
  (issue #1016).

Until issue #750 the study reached these by loading the sign-off script from
its sibling testbench's ``klt/`` by file path (the ``gen_requests`` basename
is shared with the other generators, so ``import`` was not an option) and
re-implemented the corner assembly to add its overrides to it, so moving the
sign-off script or changing what it imports at import time broke study
regeneration. Both generators import this module directly; neither loads the
other.

Stdlib-only and import-cheap on the same terms as ``klt_request.py``: the
generators run on the PDK-free CI runner (``sim/test_gen_requests.py``), so
this module must not pull in ngspice, ``klt`` or a located PDK. It imports
only ``corners``, ``klt_request`` and the three PDK-free UVLO modules. Every
builder returns freshly-built containers, as ``envelope`` does.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from .corners import DEFAULT_TEMPERATURES_C
from .klt_request import envelope, measurement, process_entries
from .uvlo_levels import LOCKOUT_LEVEL_V
from .uvlo_limits import FALLING_RANGE
from .uvlo_limits import RISING_RANGE
from .uvlo_transient import TRIP_EDGE_S
from .uvlo_transient import trip_tran_args

# The harness's default temperature axis (issue #745), not a re-typed copy:
# the same definition uvlo-trip-verification/run_uvlo_trip.py sweeps, so the
# standalone and sign-off paths exercise one grid. A list because the
# committed requests carry it as a JSON array and the tests compare the two
# directly.
TEMPS = list(DEFAULT_TEMPERATURES_C)

# DR-0001 Decision 4 corner ranges, as the graded `limits` dicts of the trip
# request, derived from harness/uvlo_limits.py's FALLING_RANGE / RISING_RANGE
# (issue #727): klt wants plain numbers.
FALLING_LIMITS = {"min": FALLING_RANGE[0], "max": FALLING_RANGE[1]}
RISING_LIMITS = {"min": RISING_RANGE[0], "max": RISING_RANGE[1]}

# The trip request's two graded measurement names (issue #1016): each is its
# row's JSON name and ``.meas`` label alike, and an operand of the hysteresis
# row's expression, so the three cannot be edited apart.
FALLING_TRIP_NAME = "falling_trip_v"
RISING_TRIP_NAME = "rising_trip_v"


def base(
    netlist: str,
    analysis: Mapping[str, Any],
    measurements: Sequence[Mapping[str, Any]],
    *,
    process: Sequence[str] | None = None,
    temps: Sequence[float] | None = None,
    supply_v: Mapping[str, Any] | None = None,
    initial_conditions: Mapping[str, float] | None = None,
) -> dict[str, Any]:
    """A complete `klt sim` request over the UVLO default grid.

    The default grid is the harness's five MOS corners over :data:`TEMPS`.
    ``process`` narrows the corners by name and ``temps`` replaces the
    temperature axis -- the study's per-request overrides, as for its
    single-point negative control. ``supply_v`` adds the tied supply axis of
    a request that sweeps one (the sign-off drive-rail rows); it lands after
    the two default axes, where the committed requests carry it.
    ``initial_conditions`` is rendered as klt issue #3881's
    ``options.initial_conditions``: file-scope ``.ic v(n)=<v>`` cards plus
    ``uic`` on the tran command, so every node the map does not name starts
    the transient at 0 V. The axis containers are the request's own: ``TEMPS``
    and the caller's ``temps`` / ``supply_v`` are copied in, because
    :func:`klt_request.envelope` copies only the ``corners`` mapping (issue
    #754) -- a shallow copy, on the same terms, so a copied ``supply_v`` still
    holds the caller's own per-supply lists.
    """
    corners: dict[str, Any] = {
        "process": process_entries(process),
        "temperature_c": list(TEMPS) if temps is None else list(temps),
    }
    if supply_v:
        corners["supply_v"] = dict(supply_v)
    req = envelope(netlist, corners, analysis, measurements)
    if initial_conditions is not None:
        req["options"]["initial_conditions"] = [
            {"match": {}, "values": dict(initial_conditions)}
        ]
    return req


def trip(
    netlist: str = "body-trip.spice", edge_s: float | None = None
) -> dict[str, Any]:
    """The hysteresis-ramp request over ``netlist``.

    VDD_DRV's 0 -> 6 -> 0 V triangle, with ``falling_trip_v`` and
    ``rising_trip_v`` graded against the DR-0001 ranges at the shared lockout
    level and ``hysteresis_v`` reported ungraded (Decision 4 gives it a
    typical value only and no worst-case range). The sign-off UVLO DUT by
    default; the reference-study generator passes each earlier candidate's
    body (issue #624). ``uvlo_transient.trip_tran_args`` renders the
    ``tran`` step and stop (issues #768, #1006): the default window for the
    default ramp, the later stop for one that outlasts it. The standalone
    hysteresis deck uses the same step and extends the stop only if its
    triangle ends after the default window. :func:`klt_request.measurement`
    uses each row's name for both JSON and SPICE (issue #1016). The hysteresis
    expression uses the names of the rising and falling trip rows.

    ``edge_s`` is the deck's triangle edge, in seconds: the ramp's peak,
    where the falling-crossing row starts its search (``TD``), and half its
    return to zero, which ends the window. ``None`` is ``uvlo_transient.TRIP_EDGE_S``, the committed trip
    decks' 20 us; the study's slow grid passes the 200 us its own deck ramps
    at (issue #1201), so the request follows its deck's rate from the one
    number. The deck's ``vsup`` card is the stimulus and stays the deck's
    own: this only times the request to match it.
    """
    edge_s = TRIP_EDGE_S if edge_s is None else edge_s
    lvl = f"v(lockout)={LOCKOUT_LEVEL_V:g}"
    meas = [
        measurement(
            FALLING_TRIP_NAME,
            # lockout rises through the level on the way down, after the ramp's peak
            f"FIND v(VDD_DRV) WHEN {lvl} RISE=1 TD={edge_s * 1e6:g}u",
            "V", dict(FALLING_LIMITS), "uvlo",
        ),
        measurement(
            RISING_TRIP_NAME,
            # lockout falls through the level as VDD_DRV climbs past the release point
            f"FIND v(VDD_DRV) WHEN {lvl} FALL=1",
            "V", dict(RISING_LIMITS), "uvlo",
        ),
        # Reported, not graded: 0001 Decision 4 gives hysteresis a typical value
        # (300 mV) and no ratified worst-case range.
        measurement(
            "hysteresis_v",
            f"PARAM='{RISING_TRIP_NAME}-{FALLING_TRIP_NAME}'",
            "V",
        ),
    ]
    return base(netlist, {"kind": "tran", "args": trip_tran_args(2 * edge_s)}, meas)
