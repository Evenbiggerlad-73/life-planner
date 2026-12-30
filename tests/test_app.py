"""Automatic checks. Run them with:  .venv\\Scripts\\python.exe -m unittest"""

import unittest
from unittest.mock import patch

import app as tracker
from tests.helpers import use_temporary_data


class HomePageTests(unittest.TestCase):
    def setUp(self):
        use_temporary_data(self)
        self.client = tracker.app.test_client()

    def test_empty_scoreboard_shows_dashes(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("-.--", response.text)
        self.assertIn("No courses yet", response.text)

    def test_scoreboard_shows_numbers_including_zero(self):
        board = {
            "gpa": 3.5,
            "graded_percent": 40,
            "next_deadline_days": 0,
            "courses": [
                {"id": 1, "name": "Sample 101", "graded_percent": 40, "grade": 81.2, "letter": "B"}
            ],
        }
        with patch.object(tracker, "get_scoreboard", return_value=board):
            page = self.client.get("/").text
        self.assertIn("3.50", page)
        self.assertIn('<p class="digits">0</p>', page)
        self.assertIn("Sample 101", page)
        self.assertNotIn("No courses yet", page)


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
