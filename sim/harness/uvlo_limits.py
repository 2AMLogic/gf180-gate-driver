"""The one definition of the UVLO's ratified grading limits (issue #727).

Decision record 0001 Decisions 4-5 ratify three bounds a UVLO trip-point
result is *scored* against: the worst-case corner range of the falling
(turn-off) trip voltage, that of the rising (turn-on) trip voltage, and the
maximum response time. Two execution paths grade ``design/uvlo.sch`` with
them, and until this module each carried its own literal copy:

* ``uvlo-trip-verification/run_uvlo_trip.py`` -- the standalone ngspice
  runner, whose ``build_record()`` verdicts every corner against them and
  renders them into the target paragraph of the append-only record
  (``DR0001_TARGETS_PROSE``);
* ``uvlo-trip-verification/klt/gen_requests.py`` -- the ``klt sim`` request
  generator, which writes them as the graded ``limits`` of the item-5 trip and
  response requests (and, through its ``trip()``, of the reference study's).

They agreed only because ``sim/test_gen_requests.py`` compared the committed
request bytes with the runner's constants, which finds a missed edit only
after the two sources have diverged. A ratified change is now one edit here.

Constants only, with no imports at all -- the same boundary ``klt_request.py``
keeps: the generator runs on the PDK-free CI runner, so this module must not
pull in ``pdk.py``, ``klt``, ngspice or a located PDK. Each range is a
``(low, high)`` tuple in volts, the shape the runner unpacks into
``script_helpers.range_verdict``; the generator derives klt's
``{"min": ..., "max": ...}`` dicts from them, since klt wants plain numbers.

Deliberately not here: the typical figures DR-0001 Decision 4 also states
(falling typ, rising typ, hysteresis typ). Nothing is graded against those --
only the runner's record prose says them -- so they stay beside
``DR0001_TARGETS_PROSE``. The measurement levels -- the lockout crossing and
the OUT-low proxy both paths share are ``uvlo_levels.py``'s (issue #744), the
response trigger each path picks its own -- and the drive-rail bounds
(spec/gate-driver.md Sec.3) are *how* each path measures and *what rail* it
asserts, not UVLO targets.
"""

#: DR-0001 Decision 4, falling (turn-off) trip voltage: worst-case corner
#: range, volts, as ``(low, high)``.
FALLING_RANGE: tuple[float, float] = (3.3, 3.9)
#: DR-0001 Decision 4, rising (turn-on) trip voltage: worst-case corner
#: range, volts, as ``(low, high)``.
RISING_RANGE: tuple[float, float] = (3.6, 4.2)
#: DR-0001 Decision 5, maximum response time from the rail crossing the
#: falling threshold to OUT reaching its safe (low) state, seconds.
RESPONSE_MAX_S: float = 500e-9
