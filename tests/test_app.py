"""Automatic checks. Run them with:  .venv\\Scripts\\python.exe -m unittest"""

import unittest
from unittest.mock import patch

import app as tracker


class HomePageTests(unittest.TestCase):
    def setUp(self):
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
            "courses": [{"name": "Sample 101", "graded_percent": 40, "grade": 81.25}],
        }
        with patch.object(tracker, "get_scoreboard", return_value=board):
            page = self.client.get("/").text
        self.assertIn("3.50", page)
        self.assertIn('<p class="digits">0</p>', page)
        self.assertIn("Sample 101", page)
        self.assertNotIn("No courses yet", page)


if __name__ == "__main__":
    unittest.main()
