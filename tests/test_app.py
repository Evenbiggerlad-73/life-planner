"""Automatic checks. Run them with:  .venv\\Scripts\\python.exe -m unittest"""

import unittest
from datetime import date, datetime

import app as tracker
from tests.helpers import use_temporary_data
from today import coming_up


class HomePageTests(unittest.TestCase):
    def setUp(self):
        self.store = use_temporary_data(self)
        self.client = tracker.app.test_client()

    def test_empty_home_shows_dashes(self):
        page = self.client.get("/").text
        self.assertIn("-.--", page)
        self.assertIn("Nothing to do yet", page)
        self.assertNotIn("<form", page)

    def test_gpa_and_savings_across_goals(self):
        course = self.store.add_term_course("A", "3", "", "A 80")
        self.store.add_item(course, "Test", "50", "90")
        self.store.save_settings({"gpa_points": "A 3.7"})
        day = date.today().isoformat()
        self.store.add_goal("One", 100_000, 25_050, "", day)
        self.store.add_goal("Two", 50_000, 60_000, "", day)  # already past its target
        page = self.client.get("/").text
        for text in (">3.70<", ">$850<", ">$750<", "across 2 goals"):
            self.assertIn(text, page)


class AddPageTests(unittest.TestCase):
    def setUp(self):
        use_temporary_data(self)
        self.client = tracker.app.test_client()

    def test_opens_the_right_section_and_confirms(self):
        self.assertNotIn(" open>", self.client.get("/add/").text)
        self.assertIn('id="task" open>', self.client.get("/add/?open=task").text)
        data = {"name": "A", "due": "2027-01-05"}
        response = self.client.post("/transfer/deadlines", data=data, follow_redirects=True)
        self.assertIn("Deadline added.", response.text)

    def test_mistakes_keep_what_was_typed(self):
        data = {"name": "Keep me", "kind": "Lab", "due": "", "estimate": "2"}
        page = self.client.post("/planner/tasks", data=data).text
        self.assertIn('value="Keep me"', page)
        self.assertIn('id="task" open>', page)
        self.assertEqual(page.count('role="alert"'), 1)


class ComingUpTests(unittest.TestCase):
    now = datetime(2027, 3, 1, 15, 0)  # a Monday

    def event(self, day, start="", finish="", name="E"):
        return {"name": name, "day": f"2027-03-{day:02}", "start": start, "finish": finish}

    def days(self, *events):
        return [event["day_name"] for event in coming_up(events, self.now)]

    def test_next_ten_in_order_with_day_names(self):
        events = [self.event(n, "10:00", "11:00") for n in range(20, 1, -1)]
        days = self.days(*events)
        self.assertEqual(len(days), 10)
        self.assertEqual(days[:2], ["Tomorrow", "Wednesday, March 3"])

    def test_events_that_ended_today_are_left_out(self):
        self.assertEqual(self.days(self.event(1, "13:00", "14:00")), [])
        self.assertEqual(self.days(self.event(1, "14:00", "16:00")), ["Today"])

    def test_long_events_are_listed_once(self):
        trip = [self.event(n, name="Trip") for n in (5, 6, 7)]
        self.assertEqual(self.days(*trip), ["Friday, March 5"])
        party = [self.event(5, "22:00", "24:00"), self.event(6, "00:00", "01:00")]
        self.assertEqual(self.days(*party), ["Friday, March 5"])
        self.assertEqual(coming_up(party, self.now)[0]["finish"], "01:00 Sat")
        self.assertEqual(coming_up(party[:1], self.now)[0]["finish"], "00:00")


class TargetPageTests(unittest.TestCase):
    def setUp(self):
        use_temporary_data(self)
        self.client = tracker.app.test_client()

    def submit(self, marked, current, target):
        data = {"marked": marked, "current": current, "target": target}
        response = self.client.post("/target", data=data)
        self.assertEqual(response.status_code, 200)
        return response.text

    def test_opens_blank(self):
        page = self.client.get("/target").text
        self.assertIn("You need to average", page)
        self.assertNotIn('role="alert"', page)

    def test_shows_each_kind_of_answer(self):
        self.assertIn("95.0%", self.submit("60", "70%", "80"))
        self.assertIn("Locked in", self.submit("80", "90", "72"))
        self.assertIn("Out of reach", self.submit("60", "70", "90"))
        self.assertIn("Target hit", self.submit("100", "80", "80"))
        self.assertIn("Missed it", self.submit("100", "79", "80"))

    def test_average_can_be_blank_only_when_nothing_is_marked(self):
        self.assertIn("85.0%", self.submit("0", "", "85"))
        self.assertIn('role="alert"', self.submit("50", "", "85"))

    def test_bad_numbers_get_a_message(self):
        for bad in ("abc", "-5", "101", "nan", "inf", ""):
            with self.subTest(bad=bad):
                self.assertIn('role="alert"', self.submit(bad, "70", "80"))


if __name__ == "__main__":
    unittest.main()
