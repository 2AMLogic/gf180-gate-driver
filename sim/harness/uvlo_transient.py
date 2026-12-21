"""The one definition of the UVLO transient arguments (issue #768).

Two execution paths run the same two transient experiments on
``design/uvlo.sch``, and a sign-off request restates a standalone sweep only
if it simulates the same stimulus at the same resolution over the same
window. Both read that ``tran`` step and stop from here:

* ``TRIP_STEP_S`` / ``TRIP_EDGE_S`` / ``TRIP_STOP_S`` and
  :func:`trip_tran_args` -- the hysteresis ramp: VDD_DRV's 0 -> 6 -> 0 V
  triangle, 20 us per edge, run at a 10 ns step out to 40 us. The step, the
  edge and the stop are numbers, in seconds (issue #1006), and the function
  is the one rendering of the step and stop as ``tran`` arguments: the step
  in nanoseconds and the stop in microseconds, the stop put later when a
  ramp a caller hands it outlasts the default window, so the standalone
  triangle runs through its return to zero. The edge is the triangle's peak,
  where the trip request's falling-crossing search starts (``TD``), and
  half its return to zero (issue #1201: the reference study's slow trip
  grid hands the shared trip builder a longer edge);
* ``RESPONSE_STEP_S`` / ``RESPONSE_STOP_S`` and :func:`response_tran_args` --
  the response-time deck runs the 6 -> 1.8 V step at 0.05 ns resolution
  through 2000 ns. Both analysis arguments are rendered in nanoseconds.
  The standalone deck also uses the stop in seconds to end its low hold.

The paths are ``uvlo-trip-verification/run_uvlo_trip.py`` -- the standalone
ngspice runner, which composes its own decks and prepends ``tran`` to each
name in its control block, and calls :func:`trip_tran_args` with the end of
its triangle -- and the ``klt sim`` request side, which carries the command
as each request's ``analysis`` (``kind`` ``tran``, ``args`` the step and
stop): the shared trip builder ``harness/klt_uvlo.py`` for the item-5
``request-trip.json`` and the reference study's five trip requests, which
call :func:`trip_tran_args` for the default stop -- the slow-ramp one for
its own triangle's -- and
``uvlo-trip-verification/klt/gen_requests.py`` for its response row.

Until this module the runner typed both commands and the two builders typed
each again, and nothing compared them -- so a one-sided edit gave local
verification and sign-off different time resolutions or end times, and in
the trip case split the standalone sweep from the four reference-study trip
requests as well as the sign-off one. All now import this module.

Until issue #1006 the trip command was one string, ``"10n 40u"``, which the
runner split and decoded through its own table of SPICE suffixes to tell
whether its triangle outlasted the shared stop -- so an edit to the step
went through a second implementation of SPICE time notation. The numbers and
their one formatting are this module's now; the committed decks, requests
and evidence keep their ``10n 40u``.

Constants and formatters, importing nothing but the ``__future__``
annotations directive -- the same boundary ``uvlo_limits.py`` and
``uvlo_levels.py`` keep: the generator runs on the PDK-free CI runner, so
this module must not pull in ``pdk.py``, ``klt``, ngspice or a located PDK.
Each number is in seconds; each string is the argument tail of one ``tran``
command, without the keyword.

Deliberately not here: the stimuli -- the triangle's voltage points and the
step's levels and edge (each deck's and request body's own ``vsup`` card; the
sign-off body's hold endpoint is its own literal too) -- and the reference
study's twelve startup analyses, whose step and stop belong to their own
stimuli rather than to either experiment.
"""

from __future__ import annotations

#: The ``tran`` step of the hysteresis-ramp deck and of every trip request,
#: in seconds: the 0 -> 6 -> 0 V VDD_DRV triangle (20 us per edge) is run at
#: 10 ns.
TRIP_STEP_S: float = 10e-9
#: The hysteresis ramp's edge, in seconds: the committed trip decks' 0 -> 6
#: -> 0 V VDD_DRV triangle takes 20 us to reach its peak and as long again
#: to return to zero. The peak is where the trip request's falling-crossing
#: search starts (its ``TD``, issue #1201) and twice the edge is the ramp end
#: the shared trip builder hands :func:`trip_tran_args`, so a trip request
#: over a slower deck moves both with the one number. The stimulus itself is
#: each deck's own ``vsup`` card, as below.
TRIP_EDGE_S: float = 20e-6
#: The ``tran`` stop of the hysteresis-ramp deck and of every trip request,
#: in seconds: the default window, which ends at the triangle's return to
#: zero at 40 us. :func:`trip_tran_args` moves it later for a ramp that
#: outlasts it.
TRIP_STOP_S: float = 40e-6
#: The response-time deck and request's analysis step, in seconds.
RESPONSE_STEP_S: float = 0.05e-9
#: The end of both response analyses and the standalone source card's low hold, in seconds.
RESPONSE_STOP_S: float = 2000e-9


def trip_tran_args(ramp_end_s: float | None = None) -> str:
    """The hysteresis ramp's ``tran`` step and stop, as one ``tran`` argument tail.

    The step is ``TRIP_STEP_S`` in nanoseconds and the stop the later of
    ``TRIP_STOP_S`` and ``ramp_end_s`` -- the triangle's return to zero, in
    seconds -- in microseconds. Without ``ramp_end_s`` the stop is the
    default window's, which is what every trip request runs.
    """
    stop_s = TRIP_STOP_S if ramp_end_s is None else max(TRIP_STOP_S, ramp_end_s)
    return f"{TRIP_STEP_S * 1e9:g}n {stop_s * 1e6:g}u"


def response_tran_args() -> str:
    """Render the response analysis step and stop in nanoseconds."""
    return f"{RESPONSE_STEP_S * 1e9:g}n {RESPONSE_STOP_S * 1e9:g}n"
