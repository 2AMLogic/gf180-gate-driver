import unittest


class ThrowawayFailingTest(unittest.TestCase):
    def test_deliberately_fails(self):
        self.fail("throwaway test_x.py for issue #709: discovery ran this module")


if __name__ == "__main__":
    unittest.main()
