"""Checks for the savings math and pages, with answers worked out by hand."""

import sqlite3
import unittest
from datetime import date, timedelta
from decimal import Decimal as D

import app as tracker
from money import progress, show_money, split_money, to_cents
from storage import Storage
from tests.helpers import send, use_temporary_data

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

    def test_splitting_money(self):
        # $500 at 60% and 25% is $300 and $125, with $75 not assigned.
        goals = [(1, D(60), 10**9), (2, D(25), 10**9)]
        self.assertEqual(split_money(50_000, goals), ({1: 30_000, 2: 12_500}, 7_500))

    def test_no_cent_is_lost_in_a_split(self):
        thirds = [(1, D("33.4"), 10**9), (2, D("33.3"), 10**9), (3, D("33.3"), 10**9)]
        for amount in (1, 2, 100, 9_999, 12_345):
            parts, unassigned = split_money(amount, thirds)
            self.assertEqual((sum(parts.values()), unassigned), (amount, 0))

    def test_a_goal_never_gets_more_than_it_needs(self):
        goals = [(1, D(50), 1_000), (2, D(50), 10**9), (3, D(0), 10**9)]
        self.assertEqual(split_money(10_000, goals), ({1: 1_000, 2: 5_000}, 4_000))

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

    def post(self, path="", page="/savings/", **data):
        return send(self.client, f"/savings/{path}", data, page)

    def add_goal(self):
        return self.post(name="Sample goal", target="1,000", starting="100", target_date="")

    def entry(self, kind, amount, day=None, where="1"):
        day = day or date.today().isoformat()
        return self.post(
            "money", "/savings/1", kind=kind, where=where, amount=amount, day=day, note=""
        )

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
            self.entry("other", "5"), self.entry("add", "5", where="9"),
            self.entry("take", "5", where="split"), self.entry("add", "5", tomorrow), self.entry("add", "5", "x"),
        ]
        self.assertEqual([response.status_code for response in bad], [400] * len(bad))
        self.assertEqual(self.store.entries(1), [])

    def add_two_goals(self):
        for name, share in (("One", "60"), ("Two", "30")):
            self.post(name=name, target="1000", starting="", target_date="", share=share)

    def saved_amounts(self):
        return [sum(e["amount"] for e in self.store.entries(id)) for id in (1, 2)]

    def test_split_then_undo(self):
        self.add_two_goals()
        page = self.entry("add", "200", where="split").text
        self.assertIn("One $120, Two $60, not assigned $20", page)
        self.assertEqual(self.saved_amounts(), [12_000, 6_000])
        self.post("1/entries/1/delete")  # part of a split can't be removed alone
        self.assertEqual(self.saved_amounts(), [12_000, 6_000])
        self.post("deposits/1/delete")
        self.assertEqual((self.saved_amounts(), self.store.deposits()), ([0, 0], []))

    def test_percentages(self):
        self.add_two_goals()
        over = self.post(name="Three", target="10", starting="", target_date="", share="11")
        self.assertEqual(over.status_code, 400)
        self.post(name="Three", target="10", starting="", target_date="", share="")
        self.assertEqual([goal["share"] for goal in self.store.goals()], ["60", "30", "10"])
        for bad in ("41", "x", "-1"):
            self.assertEqual(self.post("shares", share_1="50", share_2="10", share_3=bad).status_code, 400)
        self.post("shares", share_1="50", share_2="12.5", share_3="")
        self.assertEqual([goal["share"] for goal in self.store.goals()], ["50", "12.5", "0"])

    def test_split_needs_percentages(self):
        self.add_two_goals()
        self.post("shares", share_1="0", share_2="0")
        self.assertEqual(self.entry("add", "50", where="split").status_code, 400)

    def test_older_file_is_upgraded_without_losing_anything(self):
        path = self.store.path.parent / "old.db"
        old = sqlite3.connect(path)
        old.executescript("""
            CREATE TABLE savings_goals (id INTEGER PRIMARY KEY, name TEXT NOT NULL,
                target INTEGER NOT NULL, starting INTEGER NOT NULL,
                target_date TEXT NOT NULL, started TEXT NOT NULL);
            CREATE TABLE savings_entries (id INTEGER PRIMARY KEY, goal_id INTEGER NOT NULL,
                day TEXT NOT NULL, amount INTEGER NOT NULL, note TEXT NOT NULL DEFAULT '');
            INSERT INTO savings_goals VALUES (1, 'Kept', 1000, 0, '', '2027-01-01');
            INSERT INTO savings_entries VALUES (1, 1, '2027-01-02', 500, 'x');
        """)
        old.close()
        store = Storage(path)
        self.assertEqual((store.goals()[0]["name"], store.goals()[0]["share"]), ("Kept", "0"))
        self.assertEqual(store.entries(1)[0]["amount"], 500)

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
