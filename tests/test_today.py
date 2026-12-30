"""Checks for the Today pages."""

import unittest
from datetime import date, timedelta

import app as tracker
from tests.helpers import use_temporary_data


def in_days(days):
    return (date.today() + timedelta(days=days)).isoformat()


class TodayTests(unittest.TestCase):
    def setUp(self):
        self.store = use_temporary_data(self)
        self.client = tracker.app.test_client()
        # The same hours every day, so results don't depend on the weekday.
        self.hours("18:00", "20:00")

    def post(self, path, **data):
        return self.client.post(f"/planner/{path}", data=data, follow_redirects=True)

    def hours(self, start, end):
        return self.post(
            "hours", weekday_start=start, weekday_end=end, weekend_start=start, weekend_end=end
        )

    def add_task(self, due=10, estimate="2", name="Sample task", kind="Lab"):
        return self.post("tasks", name=name, kind=kind, due=in_days(due), estimate=estimate)

    def add_event(self, day, start="18:00", finish="20:00"):
        return self.post("events", name="Sample event", day=in_days(day), start=start, finish=finish)

    def start_by(self, days):
        day = date.today() + timedelta(days=days)
        return f"Start by {day:%b} {day.day}<"

    def test_events_move_the_start_earlier(self):
        self.assertIn(self.start_by(9), self.add_task().text)
        self.assertIn(self.start_by(8), self.add_event(9).text)
        # An event outside study hours changes nothing.
        self.assertIn(self.start_by(8), self.add_event(8, "09:00", "17:00").text)

    def test_time_spent_moves_the_start_later(self):
        self.assertIn(self.start_by(8), self.add_task(estimate="4").text)
        page = self.post("tasks/1", name="A", kind="Lab", due=in_days(10), estimate="4", spent="2")
        self.assertIn(self.start_by(9), page.text)

    def test_too_much_work_is_flagged(self):
        page = self.add_task(due=1, estimate="3").text
        self.assertIn("Start today", page)
        self.assertIn("1 h more than your free time allows", page)

    def test_finished_tasks_teach_the_estimate(self):
        self.assertEqual(self.add_task(estimate="").status_code, 400)
        self.add_task()
        self.post("tasks/1", name="A", kind="Lab", due=in_days(10), estimate="2", spent="3.5", done="on")
        self.assertEqual(self.store.tasks(), [])
        self.add_task(estimate="")
        self.assertIn("Lab 3 h 30 min", self.client.get("/planner/").text)
        self.assertEqual(self.store.tasks()[0]["estimate"], 210)

    def test_no_study_hours_does_not_crash(self):
        self.hours("", "")
        self.assertIn("more than your free time allows", self.add_task().text)

    def test_overdue_task(self):
        self.assertIn("Overdue", self.add_task(due=-2).text)

    def test_removing(self):
        self.add_task()
        self.add_event(3)
        self.post("tasks/1/delete")
        self.post("events/1/delete")
        self.assertEqual(self.store.tasks() + self.store.events_from(in_days(0)), [])

    def test_bad_input_is_refused(self):
        bad = [
            self.add_task(name=" "), self.add_task(kind="X"), self.add_task(due=99999),
            self.add_task(estimate="0"), self.add_task(estimate="nan"), self.add_task(estimate="-1"),
            self.add_event(1, "10:00", ""), self.add_event(1, "10:00", "09:00"),
            self.add_event(1, "x", "y"), self.hours("20:00", "18:00"),
        ]
        self.assertEqual([response.status_code for response in bad], [400] * len(bad))
        self.assertEqual(self.store.tasks() + self.store.events_from(in_days(0)), [])

    def test_pages_open(self):
        self.add_task()
        self.add_event(0, "", "")
        self.assertIn("No set time", self.client.get("/planner/").text)
        for path in ("tasks/1", "events/1", "hours"):
            self.assertEqual(self.client.get(f"/planner/{path}").status_code, 200)
        self.assertEqual(self.client.get("/planner/tasks/99").status_code, 404)


if __name__ == "__main__":
    unittest.main()
