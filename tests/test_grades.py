"""Checks for the grade math, using answers worked out by hand."""

import unittest
from decimal import Decimal as D

from grades import target_result


class TargetTests(unittest.TestCase):
    def test_needed_on_the_rest(self):
        # 70% on 60% of the course = 42 points. 80 - 42 = 38 of the 40 left.
        result = target_result(D(70), D(60), D(80))
        self.assertEqual(result["status"], "possible")
        self.assertEqual(result["needed"], D("95.0"))
        self.assertEqual((result["lowest"], result["highest"]), (D(42), D(82)))

    def test_nothing_marked_yet(self):
        self.assertEqual(target_result(D(0), D(0), D(85))["needed"], D(85))

    def test_rounds_up_so_the_target_is_reached(self):
        # (70 - 40) / 45 = 66.666...%
        result = target_result(D(80), D(50) + D(5), D(74))
        self.assertEqual(result["needed"], D("66.7"))

    def test_exactly_100_is_still_possible(self):
        result = target_result(D(70), D(60), D(82))
        self.assertEqual((result["status"], result["needed"]), ("possible", D(100)))

    def test_just_past_100_is_out_of_reach(self):
        self.assertEqual(target_result(D(70), D(60), D("82.1"))["status"], "out_of_reach")

    def test_locked_in(self):
        self.assertEqual(target_result(D(90), D(80), D(72))["status"], "locked_in")

    def test_finished_course(self):
        self.assertEqual(target_result(D(80), D(100), D(80))["status"], "finished_hit")
        self.assertEqual(target_result(D(79), D(100), D(80))["status"], "finished_missed")


if __name__ == "__main__":
    unittest.main()
