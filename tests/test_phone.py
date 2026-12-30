"""Checks that other devices can't get in without the code."""

import unittest
from unittest.mock import patch

import app as tracker
import phone
from tests.helpers import use_temporary_data

PC = "192.168.1.20"
PHONE = {"REMOTE_ADDR": "192.168.1.30"}


class PhoneTests(unittest.TestCase):
    def setUp(self):
        use_temporary_data(self)
        restore = patch.dict(tracker.app.config)
        restore.start()
        self.addCleanup(restore.stop)
        self.client = tracker.app.test_client()

    def visit(self, path, **options):
        return self.client.open(path, base_url=f"http://{PC}:5000", environ_base=PHONE, **options)

    def enter(self, code):
        return self.visit("/sign-in", method="POST", data={"code": code})

    def test_other_devices_are_refused_by_default(self):
        page = self.client.get("/", environ_base=PHONE)
        self.assertEqual(page.status_code, 403)
        self.assertEqual(self.client.get("/").status_code, 200)

    def test_phone_needs_the_code(self):
        code = phone.allow_phones(tracker.app, PC)
        for path in ("/", "/today/", "/savings/", "/transfer/", "/courses/new", "/target"):
            self.assertEqual(self.visit(path).location, "/sign-in", path)
        blocked = self.visit("/savings/", method="POST", data={"name": "A", "target": "5"})
        self.assertEqual(blocked.location, "/sign-in")
        self.assertEqual(self.enter("wrong").status_code, 400)
        self.assertEqual(self.enter(code).status_code, 302)
        self.assertEqual(self.visit("/today/").status_code, 200)

    def test_guessing_gets_locked_out(self):
        code = phone.allow_phones(tracker.app, PC)
        for _ in range(phone.MOST_TRIES):
            self.enter("wrong")
        self.assertIn("Too many tries", self.enter(code).text)
        self.assertEqual(self.visit("/").location, "/sign-in")

    def test_a_new_start_signs_everyone_out(self):
        self.enter(phone.allow_phones(tracker.app, PC))
        phone.allow_phones(tracker.app, PC)
        self.assertEqual(self.visit("/").location, "/sign-in")


if __name__ == "__main__":
    unittest.main()
