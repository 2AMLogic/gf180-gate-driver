"""Check the generated plan's proposal count against its own snapshot."""

import unittest
from pathlib import Path


class WorkPlanTest(unittest.TestCase):
    def test_proposal_count_matches_listed_rows(self):
        plan = Path(__file__).resolve().parents[2] / "WORK_PLAN.md"
        lines = plan.read_text(encoding="utf-8").splitlines()
        proposals = lines.index("## Proposed (Architect / Hermit)") + 1
        count = 0
        for line in lines[proposals:]:
            if line.startswith("## "):
                break
            if line.startswith("- **#"):
                count += 1

        balance = lines[lines.index("## Backlog Balance") + 1:]
        self.assertIn(f"| Architect / Hermit proposals | {count} |", balance)


if __name__ == "__main__":
    unittest.main()
