"""The one definition of the UVLO's measurement levels (issue #744).

The two fixed voltages that the ``klt sim`` request generators share for
reading ``design/uvlo.sch``: the ``lockout`` crossing level (a trip voltage
*is* the VDD_DRV at that crossing) and OUT's low proxy.

Constants only, with no imports at all: the generators run on the PDK-free CI
runner, so this module must not pull in ``pdk.py``, ``klt``, ngspice or a
located PDK. ``klt`` wants plain numbers, so these are bare floats.

Deliberately not here: the response-time *trigger*, which is the response
request's own choice of the fixed typical falling trip
(``harness/klt_uvlo.py``'s ``RESPONSE_TRIG_V``) rather than a level a node is
read at, and the DR-0001 bounds a result is *scored* against, which are
``uvlo_limits.py``.
"""

#: The absolute voltage the ``lockout`` node is crossed at, volts -- well
#: below every measured corner's rising/falling trip voltage (2.2 V .. 5.5 V)
#: and safely above 0 V.
LOCKOUT_LEVEL_V: float = 1.5
#: OUT's low proxy, volts: the level OUT must reach (falling) for a response
#: time to be complete, and the ceiling a parked-low OUT is graded against.
OUT_LOW_V: float = 0.5
