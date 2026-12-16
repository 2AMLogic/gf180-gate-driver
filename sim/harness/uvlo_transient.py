"""The one definition of the UVLO transient arguments (issue #768).

Two execution paths run the same two transient experiments on
``design/uvlo.sch``, and a sign-off request restates a standalone sweep only
if it simulates the same stimulus at the same resolution over the same
window. Both read that ``tran`` step and stop from here:

* ``TRIP_TRAN_ARGS`` -- the hysteresis ramp: VDD_DRV's 0 -> 6 -> 0 V triangle,
  20 us per edge, run at a 10 ns step out to 40 us;
* ``RESPONSE_TRAN_ARGS`` -- the response-time deck: VDD_DRV's 6 -> 1.8 V step
  with a 1 ns edge at 500 ns, run at a 0.05 ns step out to ``RESPONSE_STOP_S``
  (2000 ns). The stop is one number (issue #993): written once here, in
  seconds, formatted into ``RESPONSE_TRAN_ARGS`` in nanoseconds, and read in
  seconds by the standalone deck's ``vsup`` card as the end of its low hold.

The paths are ``uvlo-trip-verification/run_uvlo_trip.py`` -- the standalone
ngspice runner, which composes its own decks and prepends ``tran`` to each
name in its control block -- and the ``klt sim`` request side, which carries
the command as each request's ``analysis`` (``kind`` ``tran``, ``args`` the
step and stop): the shared trip builder ``harness/klt_uvlo.py`` for the
item-5 ``request-trip.json`` and the reference study's four trip requests,
and ``uvlo-trip-verification/klt/gen_requests.py`` for its response row.

Until this module the runner typed both commands and the two builders typed
each again, and nothing compared them -- so a one-sided edit gave local
verification and sign-off different time resolutions or end times, and in
the trip case split the standalone sweep from the four reference-study trip
requests as well as the sign-off one. All now import this module.

Constants only, with no imports at all -- the same boundary
``uvlo_limits.py`` and ``uvlo_levels.py`` keep: the generator runs on the
PDK-free CI runner, so this module must not pull in ``pdk.py``, ``klt``,
ngspice or a located PDK. Each value is the argument tail of one ``tran``
command, without the keyword.

Deliberately not here: the stimuli -- the triangle's voltage points and the
step's levels and edge (each deck's and request body's own ``vsup`` card; the
sign-off body's hold endpoint is its own literal too) -- and the reference
study's twelve startup analyses, whose step and stop belong to their own
stimuli rather than to either experiment.
"""

#: The ``tran`` step and stop of the hysteresis-ramp deck and of every trip
#: request: the 0 -> 6 -> 0 V VDD_DRV triangle (20 us per edge) at a 10 ns
#: step out to 40 us.
TRIP_TRAN_ARGS: str = "10n 40u"
#: The response-time window's end, in seconds. One number for both renderings
#: of the stop (issue #993): ``RESPONSE_TRAN_ARGS`` below carries it in
#: nanoseconds, and the standalone deck's source card holds its low level to
#: it.
RESPONSE_STOP_S: float = 2000e-9
#: The ``tran`` step and stop of the response-time deck and request: the
#: 6 -> 1.8 V VDD_DRV step (1 ns edge at 500 ns) at a 0.05 ns step out to
#: ``RESPONSE_STOP_S``.
RESPONSE_TRAN_ARGS: str = f"0.05n {RESPONSE_STOP_S * 1e9:g}n"
