"""The one definition of the UVLO transient arguments (issue #768).

The ``tran`` step and stop of the hysteresis ramp (``TRIP_*``) and the
response step (``RESPONSE_*``) on ``design/uvlo.sch``. Every UVLO trip and
response ``klt sim`` request reads them here -- the sign-off generator's and
the reference study's alike -- so the two run at one resolution over one
window.

``TRIP_EDGE_S`` is the ramp's edge: the triangle's peak, where a trip
request's falling-crossing search starts (``TD``), and half its return to
zero (issue #1201: the reference study's slow trip grid hands the shared trip
builder a longer edge).

Constants and formatters, importing nothing but the ``__future__`` annotations
directive: the generators run on the PDK-free CI runner, so this module must
not pull in ``pdk.py``, ``klt``, ngspice or a located PDK.

Deliberately not here: the stimuli -- the triangle's voltage points and the
step's levels and edge (each request body's own ``vsup`` card; the
sign-off body's hold endpoint is its own literal too) -- and the reference
study's twelve startup analyses, whose step and stop belong to their own
stimuli rather than to either experiment.
"""

from __future__ import annotations

#: The ``tran`` step of every trip request, in seconds: the 0 -> 6 -> 0 V
#: VDD_DRV triangle (20 us per edge) is run at 10 ns.
TRIP_STEP_S: float = 10e-9
#: The hysteresis ramp's edge, in seconds: the committed trip decks' 0 -> 6
#: -> 0 V VDD_DRV triangle takes 20 us to reach its peak and as long again
#: to return to zero. The peak is where the trip request's falling-crossing
#: search starts (its ``TD``, issue #1201) and twice the edge is the ramp end
#: the shared trip builder hands :func:`trip_tran_args`, so a trip request
#: over a slower deck moves both with the one number. The stimulus itself is
#: each deck's own ``vsup`` card, as below.
TRIP_EDGE_S: float = 20e-6
#: The ``tran`` stop of every trip request, in seconds: the default window,
#: which ends at the triangle's return to zero at 40 us.
#: :func:`trip_tran_args` moves it later for a ramp that outlasts it.
TRIP_STOP_S: float = 40e-6
#: The response request's analysis step, in seconds.
RESPONSE_STEP_S: float = 0.05e-9
#: The end of every response request's analysis, in seconds; the reference
#: study's locked-out guard rows read the window that ends there.
RESPONSE_STOP_S: float = 2000e-9


def spice_time(seconds: float) -> str:
    """Render seconds in microseconds below 1 ms and milliseconds from 1 ms onward."""
    if seconds < 1e-3:
        return f"{seconds * 1e6:g}u"
    return f"{seconds * 1e3:g}m"


def find_at(expr: str, seconds: float) -> str:
    """Sample a SPICE expression at the given time in seconds."""
    return f"FIND {expr} AT={spice_time(seconds)}"


def time_window(window: tuple[float, float]) -> str:
    """Render a SPICE measurement window with both endpoints in seconds."""
    return f"FROM={spice_time(window[0])} TO={spice_time(window[1])}"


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
