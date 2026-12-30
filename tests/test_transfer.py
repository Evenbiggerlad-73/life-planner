"""Checks for the transfer checklist and saved data."""

import unittest
from datetime import date, timedelta

import app as tracker
from storage import Storage
from tests.helpers import use_temporary_data
from transfer import countdown


def in_days(days):
    return (date.today() + timedelta(days=days)).isoformat()


class TransferTests(unittest.TestCase):
    def setUp(self):
        self.store = use_temporary_data(self)
        self.client = tracker.app.test_client()

    def post(self, path, **data):
        return self.client.post(f"/transfer/{path}", data=data, follow_redirects=True)

    def test_course_can_be_added_changed_and_removed(self):
        page = self.post("courses", name="Sample 101", note="Min B", status="Not started").text
        self.assertIn("Sample 101", page)
        self.assertIn("0/1", page)
        self.assertIn("1/1", self.post("courses/1", name="Sample 101", note="", status="Done").text)
        self.assertNotIn("Sample 101", self.post("courses/1/delete").text)

    def test_deadline_can_be_added_finished_and_removed(self):
        self.assertIn("12 days", self.post("deadlines", name="Apply", due=in_days(12)).text)
        self.assertIn('<p class="digits">12</p>', self.client.get("/courses/").text)
        self.assertNotIn("12 days", self.post("deadlines/1", name="Apply", due=in_days(12), done="on").text)
        self.assertNotIn('<p class="digits">12</p>', self.client.get("/courses/").text)
        self.assertNotIn("Apply", self.post("deadlines/1/delete").text)

    def test_next_deadline_skips_ones_that_passed(self):
        self.post("deadlines", name="Old", due=in_days(-3))
        self.post("deadlines", name="Later", due=in_days(9))
        self.post("deadlines", name="Today", due=in_days(0))
        self.assertIn('<p class="digits">0</p>', self.client.get("/courses/").text)
        self.assertIn("3 days ago", self.client.get("/transfer/").text)

    def test_countdown_words(self):
        words = [countdown(n) for n in (-2, -1, 0, 1, 2)]
        self.assertEqual(words, ["2 days ago", "Yesterday", "Today", "Tomorrow", "2 days"])

    def test_data_is_still_there_after_a_restart(self):
        self.post("courses", name="Sample 101", note="", status="Done")
        self.assertEqual(Storage(self.store.path).courses()[0]["name"], "Sample 101")

    def test_bad_input_is_refused_and_not_saved(self):
        bad = [
            self.post("courses", name="  ", note="", status="Done"),
            self.post("courses", name="X", note="", status="Maybe"),
            self.post("deadlines", name="X", due="soon"),
        ]
        for response in bad:
            self.assertEqual(response.status_code, 400)
            self.assertIn('role="alert"', response.text)
        self.assertEqual(self.store.courses() + self.store.deadlines(), [])

    def test_missing_item_is_not_found(self):
        self.assertEqual(self.client.get("/transfer/courses/99").status_code, 404)

    def test_typed_text_is_never_run_as_code(self):
        page = self.post("courses", name="<script>x</script>", note="", status="Done").text
        self.assertNotIn("<script>x", page)

    def test_other_websites_cannot_change_data(self):
        data = {"name": "X", "note": "", "status": "Done"}
        for origin, expected in (("https://example.com", 403), ("http://localhost", 302)):
            response = self.client.post("/transfer/courses", data=data, headers={"Origin": origin})
            self.assertEqual(response.status_code, expected)


if __name__ == "__main__":
    unittest.main()
