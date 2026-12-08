"""The one definition of the UVLO transient arguments (issue #768).

Two execution paths run the same two transient experiments on
``design/uvlo.sch``, and a sign-off request restates a standalone sweep only
if it simulates the same stimulus at the same resolution over the same
window. Both read that ``tran`` step and stop from here:

* ``TRIP_TRAN_ARGS`` -- the hysteresis ramp: VDD_DRV's 0 -> 6 -> 0 V triangle,
  20 us per edge, run at a 10 ns step out to 40 us;
* ``RESPONSE_TRAN_ARGS`` -- the response-time deck: VDD_DRV's 6 -> 1.8 V step
  with a 1 ns edge at 500 ns, run at a 0.05 ns step out to 2000 ns.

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
step's levels, edge and hold (each deck's and request body's own ``vsup``
card) -- and the reference study's twelve startup analyses, whose step and
stop belong to their own stimuli rather than to either experiment.
"""

#: The ``tran`` step and stop of the hysteresis-ramp deck and of every trip
#: request: the 0 -> 6 -> 0 V VDD_DRV triangle (20 us per edge) at a 10 ns
#: step out to 40 us.
TRIP_TRAN_ARGS: str = "10n 40u"
#: The ``tran`` step and stop of the response-time deck and request: the
#: 6 -> 1.8 V VDD_DRV step (1 ns edge at 500 ns) at a 0.05 ns step out to
#: 2000 ns.
RESPONSE_TRAN_ARGS: str = "0.05n 2000n"
