#!/usr/bin/env python3
"""Tests for the tied supply axis (``harness.corners.tied_supply_grid``).

    python3 sim/test_tied_supply_grid.py

Standard-library only, PDK-free and ngspice-free.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from harness.corners import Rail, tied_supply_grid  # noqa: E402


class TiedSupplyGridTest(unittest.TestCase):
    def test_no_rails_is_one_point_with_no_supplies(self) -> None:
        self.assertEqual(tied_supply_grid(()), [{}])

    def test_swept_rails_pair_low_nominal_high_in_declaration_order(self) -> None:
        grid = tied_supply_grid((Rail("vlogic", 3.3), Rail("vdrv", 5.0)))
        self.assertEqual(
            [list(point.items()) for point in grid],
            [
                [("vlogic", 2.97), ("vdrv", 4.5)],
                [("vlogic", 3.3), ("vdrv", 5.0)],
                [("vlogic", 3.63), ("vdrv", 5.5)],
            ],
        )

    def test_fixed_rails_give_one_point(self) -> None:
        rails = (Rail("vlogic", 3.3, 0.0), Rail("vdrv", 5.0, 0.0))
        self.assertEqual(tied_supply_grid(rails), [{"vlogic": 3.3, "vdrv": 5.0}])

    def test_mixed_lengths_are_rejected_not_truncated(self) -> None:
        with self.assertRaises(ValueError) as caught:
            tied_supply_grid((Rail("vlogic", 3.3, 0.0), Rail("vdrv", 5.0)))
        self.assertEqual(
            str(caught.exception),
            "rails must all resolve to the same number of tied supply points "
            "to be swept together; got [('vlogic', 1), ('vdrv', 3)]",
        )


if __name__ == "__main__":
    unittest.main()
