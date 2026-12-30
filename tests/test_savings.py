"""Checks for the savings math and pages, with answers worked out by hand."""

import unittest
from datetime import date, timedelta

import app as tracker
from money import progress, show_money, to_cents
from tests.helpers import use_temporary_data

TODAY = date(2027, 3, 1)


def ago(days):
    return TODAY - timedelta(days=days)


class MoneyTests(unittest.TestCase):
    def check(self, target=100_000, starting=0, entries=(), started=ago(30), target_date=None):
        return progress(target, starting, list(entries), started, target_date, TODAY)

    def test_reading_and_showing_amounts(self):
        self.assertEqual(to_cents("$1,250.50"), 125050)
        self.assertEqual(to_cents("0.29"), 29)
        for bad in ("", "abc", "-5", "1.005", "nan", "inf", "1e20"):
            self.assertIsNone(to_cents(bad), bad)
        self.assertEqual(show_money(125050), "$1,250.50")
        self.assertEqual(show_money(-5), "-$0.05")

    def test_projected_finish(self):
        # $300 in 30 days is $10 a day. $700 left takes 70 more days.
        result = self.check(entries=[(ago(30), 30_000)])
        self.assertEqual(result["finish"], TODAY + timedelta(days=70))
        self.assertEqual((result["left"], result["percent"]), (70_000, 30))

    def test_starting_money_does_not_speed_up_the_pace(self):
        # $500 to start, then $10 a day: $200 left takes 20 days.
        result = self.check(starting=50_000, entries=[(ago(10), 30_000)])
        self.assertEqual(result["finish"], TODAY + timedelta(days=20))

    def test_monthly_amount_rounds_up(self):
        # 61 days is just over 2 months: 1000 / 2.0041 = 498.98
        result = self.check(target_date=TODAY + timedelta(days=61))
        self.assertEqual(result["monthly"], 49_900)
        soon = self.check(target_date=TODAY + timedelta(days=5))
        self.assertEqual(soon["monthly"], 100_000)

    def test_other_situations(self):
        self.assertEqual(self.check(started=ago(3))["pace"], "too_soon")
        self.assertEqual(self.check()["pace"], "not_growing")
        self.assertEqual(self.check(starting=100_000)["pace"], "reached")
        self.assertEqual(self.check(entries=[(ago(30), 1)])["pace"], "very_long")
        self.assertTrue(self.check(target_date=ago(1))["late"])


class SavingsPageTests(unittest.TestCase):
    def setUp(self):
        self.store = use_temporary_data(self)
        self.client = tracker.app.test_client()

    def post(self, path="", **data):
        return self.client.post(f"/savings/{path}", data=data, follow_redirects=True)

    def add_goal(self):
        return self.post(name="Sample goal", target="1,000", starting="100", target_date="")

    def entry(self, kind, amount, day=None):
        day = day or date.today().isoformat()
        return self.post("1/entries", kind=kind, amount=amount, day=day, note="")

    def test_adding_and_taking_out_money(self):
        self.assertIn("$100 of $1,000", self.add_goal().text)
        self.assertIn("$150.25", self.entry("add", "50.25").text)
        self.assertIn("$130.25", self.entry("take", "20").text)
        home = self.client.get("/").text
        self.assertIn(">$130<", home)
        self.assertIn(">$870<", home)
        self.assertIn("$80", self.post("1/entries/1/delete").text)

    def test_bad_entries_are_refused(self):
        self.add_goal()
        tomorrow = (date.today() + timedelta(days=1)).isoformat()
        bad = [
            self.entry("take", "100.01"), self.entry("add", "0"), self.entry("add", "abc"),
            self.entry("other", "5"), self.entry("add", "5", tomorrow), self.entry("add", "5", "x"),
        ]
        self.assertEqual([response.status_code for response in bad], [400] * 6)
        self.assertEqual(self.store.entries(1), [])

    def test_bad_goals_are_refused(self):
        for change in ({"name": ""}, {"target": "0"}, {"starting": "x"}, {"target_date": "x"}):
            data = {"name": "A", "target": "10", "starting": "", "target_date": ""} | change
            self.assertEqual(self.post(**data).status_code, 400)
        self.assertEqual(self.store.goals(), [])

    def test_editing_keeps_history_and_removing_clears_it(self):
        self.add_goal()
        self.entry("add", "50")
        page = self.post("1/edit", name="New name", target="$2,000", starting="$100", target_date="")
        self.assertIn("New name", page.text)
        self.assertIn("$150", page.text)
        self.post("1/delete")
        self.assertEqual(self.store.goals() + self.store.entries(1), [])
        self.assertEqual(self.client.get("/savings/1").status_code, 404)


if __name__ == "__main__":
    unittest.main()
