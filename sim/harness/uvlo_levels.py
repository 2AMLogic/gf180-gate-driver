"""The one definition of the UVLO's measurement levels (issue #744).

Two execution paths measure ``design/uvlo.sch``'s trip points and response
time, and both read the same two nodes against the same two fixed voltages:

* ``LOCKOUT_LEVEL_V`` -- the absolute level the internal ``lockout`` node
  (the active-high OUT-pulldown-enable signal) is crossed at. A trip voltage
  *is* the VDD_DRV at that crossing, so the level has to sit well below every
  measured corner's trip voltage (2.2 V .. 5.5 V) and safely above 0 V for one
  fixed level to be valid across the whole grid;
* ``OUT_LOW_V`` -- OUT's low proxy: the level OUT must fall to for a response
  time to be complete, and the ceiling a parked-low OUT is graded against.

The paths are ``uvlo-trip-verification/run_uvlo_trip.py`` -- the standalone
ngspice runner, whose ``extract_hysteresis`` and ``extract_response`` read the
printed waveforms against both levels -- and the ``klt sim`` request side,
which writes them into the ``.meas`` ``WHEN`` / ``VAL`` thresholds and the
graded ``limits`` of the item-5 trip and response requests and of the
DR-0024 startup grid's below-window and settled checks: the shared trip
builder ``harness/klt_uvlo.py`` crosses ``lockout`` at the first level for
both UVLO generators, its shared response builder reads the OUT-low proxy for
the response row both emit (issue #1202), and
``uvlo-reference-study/klt/gen_startup_requests.py`` reads both for its own
checks (issues #624 and #750).

Until this module each path carried its own literal copy under its own names
(``LOCKOUT_ABS_THRESHOLD_V`` / ``OUT_LOW_PROXY_V`` in the runner,
``LOCKOUT_LEVEL_V`` / ``OUT_LOW_V`` in the generator), and nothing compared
the two -- so a one-sided edit moved the crossing in one path, left the other
on the old definition, and through the generator's names split the standalone
sweep from both sets of requests. All now import this module.

Constants only, with no imports at all -- the same boundary ``uvlo_limits.py``
and ``klt_request.py`` keep: the generator runs on the PDK-free CI runner, so
this module must not pull in ``pdk.py``, ``klt``, ngspice or a located PDK.
``klt`` wants plain numbers in ``.meas`` strings and ``limits``, so these are
bare floats.

Deliberately not here: the response-time *trigger*. The two paths time the
response from different VDD_DRV crossings on purpose -- the runner from each
corner's own measured falling trip, the requests from the fixed 3.6 V typical
trip (``harness/klt_uvlo.py``'s ``RESPONSE_TRIG_V``; over the 1 ns step edge
the two differ by at most ~1 ns against the 500 ns bound) -- so it is not a
shared level. Nor are
the DR-0001 bounds a result is *scored* against: those are ``uvlo_limits.py``.
"""

#: The absolute voltage the ``lockout`` node is crossed at, volts -- well
#: below every measured corner's rising/falling trip voltage (2.2 V .. 5.5 V)
#: and safely above 0 V.
LOCKOUT_LEVEL_V: float = 1.5
#: OUT's low proxy, volts: the level OUT must reach (falling) for a response
#: time to be complete, and the ceiling a parked-low OUT is graded against.
OUT_LOW_V: float = 0.5
