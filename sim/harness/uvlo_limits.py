"""The one definition of the UVLO's shared DR-0001 targets (issues #727, #809).

The decision record 0001 (Decisions 4-5) figures that the standalone ngspice
runner and the ``klt sim`` requests share for ``design/uvlo.sch``: the
falling and rising trip-voltage corner ranges and the maximum response time a
result is *scored* against, and the typical falling trip voltage.

Constants only, with no imports at all: the generators run on the PDK-free CI
runner, so this module must not pull in ``pdk.py``, ``klt``, ngspice or a
located PDK. Each range is a ``(low, high)`` tuple in volts.

Deliberately not here: DR-0001 Decision 4's rising and hysteresis typicals,
which nothing is graded against and so stay beside the record prose in
``run_uvlo_trip.py``; the measurement levels, which are ``uvlo_levels.py``'s;
and the drive-rail bounds (spec/gate-driver.md Sec.3), not UVLO targets.
"""

#: DR-0001 Decision 4, falling (turn-off) trip voltage: typical value, volts.
#: Rendered into ``run_uvlo_trip.py``'s target paragraph and used as the fixed
#: KLT response trigger (``klt/gen_requests.py``'s ``RESPONSE_TRIG_V``); the
#: standalone runner's ``extract_response()`` still times from each corner's
#: own measured falling trip.
FALLING_TYP: float = 3.6
#: DR-0001 Decision 4, falling (turn-off) trip voltage: worst-case corner
#: range, volts, as ``(low, high)``.
FALLING_RANGE: tuple[float, float] = (3.3, 3.9)
#: DR-0001 Decision 4, rising (turn-on) trip voltage: worst-case corner
#: range, volts, as ``(low, high)``.
RISING_RANGE: tuple[float, float] = (3.6, 4.2)
#: DR-0001 Decision 5, maximum response time from the rail crossing the
#: falling threshold to OUT reaching its safe (low) state, seconds.
RESPONSE_MAX_S: float = 500e-9
