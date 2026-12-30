"""Checks for the start-by planning, with answers worked out by hand."""

import unittest
from datetime import date, timedelta

from planner import free_minutes, plan, show_time, time_left, typical_time

TODAY = date(2027, 3, 1)


def day(number):
    return TODAY + timedelta(days=number)


def task(id, due, left):
    return {"id": id, "due": day(due), "left": left}


class PlannerTests(unittest.TestCase):
    def test_counts_back_from_the_day_before(self):
        # 5 hours at 2 hours a day, due on day 10: days 9, 8 and 7.
        result = plan([task(1, 10, 300)], lambda d: 120, TODAY)[1]
        self.assertEqual((result["start"], result["short"]), (day(7), 0))

    def test_busy_days_push_the_start_earlier(self):
        free = lambda d: 0 if d in (day(9), day(8)) else 120
        self.assertEqual(plan([task(1, 10, 120)], free, TODAY)[1]["start"], day(7))

    def test_tasks_do_not_use_the_same_time_twice(self):
        # Both due day 5, 2 hours each: one takes day 4, the other day 3.
        result = plan([task(1, 5, 120), task(2, 5, 120)], lambda d: 120, TODAY)
        self.assertEqual({r["start"] for r in result.values()}, {day(4), day(3)})

    def test_later_task_leaves_room_for_the_sooner_one(self):
        result = plan([task(1, 2, 240), task(2, 4, 240)], lambda d: 120, TODAY)
        self.assertEqual([result[1]["start"], result[2]["start"]], [day(0), day(2)])
        self.assertEqual([result[1]["short"], result[2]["short"]], [0, 0])

    def test_not_enough_time(self):
        result = plan([task(1, 2, 300)], lambda d: 120, TODAY)[1]
        self.assertEqual(result, {"start": TODAY, "today": 120, "short": 60})

    def test_due_today_or_overdue_is_planned_for_today(self):
        for due in (0, -3):
            self.assertEqual(plan([task(1, due, 60)], lambda d: 120, TODAY)[1]["today"], 60)

    def test_free_time_only_loses_what_overlaps(self):
        evening = (18 * 60, 21 * 60)
        self.assertEqual(free_minutes(evening, [(540, 1020)]), 180)  # 9 to 5
        self.assertEqual(free_minutes(evening, [(1050, 1110)]), 150)  # 5:30 to 6:30
        self.assertEqual(free_minutes(evening, [(1080, 1140), (1110, 1170)]), 90)
        self.assertEqual(free_minutes(evening, [(1080, 1260), (1100, 1120)]), 0)
        self.assertEqual(free_minutes(None, []), 0)

    def test_small_helpers(self):
        self.assertEqual((time_left(120, 45), time_left(60, 90)), (75, 30))
        self.assertEqual((typical_time([60, 90, 600]), typical_time([])), (90, None))
        self.assertEqual([show_time(n) for n in (0, 45, 120, 150)], ["0 min", "45 min", "2 h", "2 h 30 min"])


if __name__ == "__main__":
    unittest.main()
