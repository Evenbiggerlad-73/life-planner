"""Checks for courses, marks and GPA. The scales here are made up."""

import unittest
from decimal import Decimal as D

import app as tracker
from grades import letter_for, read_mark, read_outline, read_scale, standing, term_gpa
from tests.helpers import send, use_temporary_data

CUTOFFS = "A 80\nB 65\nF 0"


class CourseMathTests(unittest.TestCase):
    def test_current_grade_only_counts_marked_work(self):
        # 20% at 90 and 30% at 70: (1800 + 2100) / 50 = 78
        now = standing([(D(20), D(90)), (D(30), D(70)), (D(50), None)])
        self.assertEqual((now["grade"], now["marked"], now["total"]), (78, 50, 100))
        self.assertIsNone(standing([(D(50), None)])["grade"])

    def test_a_zero_counts_as_a_mark(self):
        self.assertEqual(standing([(D(50), D(0)), (D(50), D(80))])["grade"], 40)

    def test_reading_marks(self):
        self.assertEqual((read_mark("85%"), read_mark("17/20"), read_mark("0")), (85, 85, 0))
        for bad in ("", "x", "5/0", "-1", "200", "30/10", "1/2/3", "nan"):
            self.assertIsNone(read_mark(bad), bad)

    def test_letters_at_the_edges(self):
        scale = read_scale(CUTOFFS, 100)
        letters = [letter_for(D(n), scale) for n in ("80", "79.99", "65", "0")]
        self.assertEqual(letters, ["A", "B", "B", "F"])
        for bad in ("A", "A x", "A 90\na 80", "A 101"):
            self.assertIsNone(read_scale(bad, 100), bad)

    def test_gpa_is_weighted_by_credits(self):
        # (6 x 4 + 3 x 1) / 9 = 3
        self.assertEqual(term_gpa([(D(6), D(4)), (D(3), D(1))]), 3)
        self.assertIsNone(term_gpa([]))


class CoursePageTests(unittest.TestCase):
    def setUp(self):
        self.store = use_temporary_data(self)
        self.client = tracker.app.test_client()

    def post(self, path, **data):
        page = f"/courses/{data['course']}" if "course" in data else "/courses/"
        return send(self.client, f"/courses/{path}", data, page)

    def add_course(self, name="Sample 101", credits="3", target="", cutoffs=CUTOFFS):
        return self.post("new", name=name, credits=credits, target=target, cutoffs=cutoffs)

    def add_item(self, weight, mark, course=1, name="Sample test"):
        return self.post("items", course=str(course), name=name, weight=weight, mark=mark)

    def test_marks_flow_through_to_the_gpa(self):
        self.add_course(target="80")
        page = self.add_item("60", "14/20").text
        self.assertIn("70.0%", page)
        self.assertIn("not 100%", page)
        self.assertIn("<strong>95.0%</strong>", self.add_item("40", "").text)
        self.assertIn("no GPA points for B", self.client.get("/courses/").text)
        self.assertIn("3.00", self.post("points", points="A 4\nB 3\nF 0").text)

    def test_each_course_uses_its_own_cutoffs(self):
        self.add_course()
        self.add_course(name="Other", cutoffs="A 70\nF 0")
        self.add_item("50", "75", course=1)
        self.add_item("50", "75", course=2)
        self.assertIn("3.50", self.post("points", points="A 4\nB 3\nF 0").text)

    def test_unmarked_course_is_left_out_not_counted_as_zero(self):
        self.add_course()
        self.add_course(name="Unmarked")
        self.add_item("50", "90")
        page = self.post("points", points="A 4").text
        self.assertIn("4.00", page)
        self.assertIn("Unmarked (no marks yet)", page)

    def test_weights_over_100_do_not_crash(self):
        self.add_course(target="80")
        self.add_item("80", "70")
        self.assertIn("110%, not 100%", self.add_item("30", "70").text)
        self.assertEqual(self.client.get("/courses/").status_code, 200)

    def test_editing_and_removing(self):
        self.add_course()
        self.add_item("50", "90")
        page = self.post("1/items/1", name="Changed", weight="50", mark="").text
        self.assertIn("Not marked", page)
        self.post("1/items/1/delete")
        self.assertEqual(self.store.items(1), [])
        self.add_item("50", "90")
        self.post("1/delete")
        self.assertEqual(self.store.term_courses() + self.store.items(1), [])

    def test_bad_input_is_refused(self):
        self.add_course()
        bad = [
            self.add_course(name=""), self.add_course(credits="0"), self.add_course(target="101"),
            self.add_course(cutoffs="A"), self.add_item("0", ""), self.add_item("x", ""),
            self.add_item("10", "x"), self.add_item("10", "", name=""), self.post("points", points="A"),
        ]
        self.assertEqual([response.status_code for response in bad], [400] * len(bad))
        self.assertEqual((len(self.store.term_courses()), self.store.items(1)), (1, []))
        self.assertEqual(self.client.get("/courses/99").status_code, 404)

    def test_whole_outline_at_once_then_a_mark(self):
        outline = "Labs 20%\nMidterm exam: 30\n\nFinal\t50"
        self.post("new", name="A", credits="3", target="", cutoffs="", outline=outline)
        items = [(item["name"], item["weight"]) for item in self.store.items(1)]
        self.assertEqual(items, [("Labs", "20"), ("Midterm exam", "30"), ("Final", "50")])
        self.assertIn("Midterm exam (30%)", self.client.get("/add/").text)
        self.post("marks", item="1-2", mark="24/30")
        self.assertEqual(self.store.item(1, 2)["mark"], "80")
        for item, mark in (("1-99", "80"), ("x", "80"), ("", "80"), ("1-1", "x")):
            self.assertEqual(self.post("marks", item=item, mark=mark).status_code, 400)

    def test_bad_outline_line_is_named_and_nothing_is_lost(self):
        page = self.post("new", name="Kept", credits="3", target="", cutoffs="", outline="Labs 20\nMidterm")
        self.assertEqual(page.status_code, 400)
        self.assertIn("Midterm&#34;. End each line", page.text)
        self.assertIn('value="Kept"', page.text)
        self.assertEqual(self.store.term_courses(), [])
        self.assertIsNone(read_outline("Labs 0")[0])

    def test_pages_open(self):
        self.add_course()
        self.add_item("50", "90")
        for path in ("1", "1/edit", "1/items/1", "points"):
            self.assertEqual(self.client.get(f"/courses/{path}").status_code, 200)


if __name__ == "__main__":
    unittest.main()
