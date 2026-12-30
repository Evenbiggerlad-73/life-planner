"""Checks for the calendar connection. Nothing here contacts Google."""

import unittest
from datetime import date, datetime, timedelta, timezone
from unittest.mock import patch

import app as tracker
import gcal
from tests.helpers import use_temporary_data

LINK = "https://calendar.google.com/calendar/ical/sample/private-x/basic.ics"
MONDAY = date(2027, 3, 1)


def calendar(*events):
    body = "".join(
        f"BEGIN:VEVENT\r\nUID:{n}\r\nDTSTAMP:20270101T000000Z\r\n" + "\r\n".join(lines) + "\r\nEND:VEVENT\r\n"
        for n, lines in enumerate(events)
    )
    return f"BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:test\r\n{body}END:VCALENDAR\r\n".encode()


def read(*lines):
    return gcal.read_events(calendar(lines), MONDAY)


class ReadingTests(unittest.TestCase):
    def test_repeating_event_with_one_day_skipped(self):
        found = read(
            "SUMMARY:Class", "DTSTART:20270301T180000", "DTEND:20270301T190000",
            "RRULE:FREQ=WEEKLY;COUNT=4", "EXDATE:20270308T180000",
        )
        days = sorted(event["day"] for event in found)
        self.assertEqual(days, ["2027-03-01", "2027-03-15", "2027-03-22"])
        self.assertEqual((found[0]["start"], found[0]["finish"]), ("18:00", "19:00"))

    def test_time_zones_become_local_time(self):
        found = read("SUMMARY:Call", "DTSTART:20270303T200000Z", "DTEND:20270303T210000Z")
        expected = datetime(2027, 3, 3, 20, tzinfo=timezone.utc).astimezone()
        self.assertEqual(found[0]["start"], f"{expected:%H:%M}")

    def test_all_day_event_covers_the_right_days(self):
        found = read("SUMMARY:Trip", "DTSTART;VALUE=DATE:20270305", "DTEND;VALUE=DATE:20270307")
        self.assertEqual([(e["day"], e["start"]) for e in found], [("2027-03-05", ""), ("2027-03-06", "")])

    def test_event_past_midnight_is_split(self):
        found = read("SUMMARY:Party", "DTSTART:20270305T220000", "DTEND:20270306T010000")
        times = [(e["day"][-2:], e["start"], e["finish"]) for e in found]
        self.assertEqual(times, [("05", "22:00", "24:00"), ("06", "00:00", "01:00")])

    def test_cancelled_and_free_events(self):
        self.assertEqual(read("SUMMARY:X", "STATUS:CANCELLED", "DTSTART:20270305T100000", "DTEND:20270305T110000"), [])
        free = read("SUMMARY:X", "TRANSP:TRANSPARENT", "DTSTART:20270305T100000", "DTEND:20270305T110000")
        self.assertEqual(free[0]["busy"], 0)

    def test_only_google_links_are_accepted(self):
        gcal.check_link(LINK)
        for bad in (
            "", "x", LINK.replace("https", "http"), LINK.replace("google.com", "google.com.example.com"),
            "https://calendar.google.com@example.com/calendar/ical/a/basic.ics", "file:///c:/x.ics",
        ):
            with self.subTest(bad=bad), self.assertRaises(gcal.CalendarError):
                gcal.check_link(bad)

    def test_unreadable_file(self):
        with self.assertRaises(gcal.CalendarError):
            gcal.read_events(b"<html>not a calendar</html>", MONDAY)


class CalendarPageTests(unittest.TestCase):
    def setUp(self):
        self.store = use_temporary_data(self)
        self.client = tracker.app.test_client()
        hours = {"weekday_start": "18:00", "weekday_end": "20:00", "weekend_start": "18:00", "weekend_end": "20:00"}
        self.client.post("/planner/hours", data=hours)

    def connect(self, *events):
        with patch.object(gcal, "download", return_value=calendar(*events)):
            return self.client.post("/planner/calendar", data={"link": LINK}, follow_redirects=True).text

    def test_events_change_the_plan_and_the_link_stays_hidden(self):
        day = date.today() + timedelta(days=9)
        due = (date.today() + timedelta(days=10)).isoformat()
        self.client.post("/planner/tasks", data={"name": "A", "kind": "Lab", "due": due, "estimate": "2"})
        page = self.connect(["SUMMARY:Game", f"DTSTART:{day:%Y%m%d}T180000", f"DTEND:{day:%Y%m%d}T200000"])
        start = date.today() + timedelta(days=8)
        self.assertIn(f"Start by {start:%b} {start.day}<", page)
        self.assertIn("Game", page)
        for path in ("/", "/planner/calendar"):
            self.assertNotIn("private-x", self.client.get(path).text)

    def test_assignment_can_be_set_up_once(self):
        day = date.today() + timedelta(days=5)
        page = self.connect(["SUMMARY:DUE: Lab 3", f"DTSTART;VALUE=DATE:{day:%Y%m%d}"])
        self.assertIn("1 assignment", page)
        self.assertIn("Found in your calendar", self.client.get("/planner/").text)
        data = {"name": "Lab 3", "due": day.isoformat()}
        self.assertIn('value="Lab 3" maxlength', self.client.post("/planner/assignment", data=data).text)
        page = self.client.post("/planner/tasks", data=data | {"kind": "Lab", "estimate": "1"}, follow_redirects=True).text
        page = self.client.get("/planner/").text
        self.assertNotIn("Found in your calendar", page)

    def test_failed_refresh_keeps_the_old_events(self):
        day = date.today() + timedelta(days=2)
        self.connect(["SUMMARY:Game", f"DTSTART;VALUE=DATE:{day:%Y%m%d}"])
        with patch.object(gcal, "download", side_effect=gcal.CalendarError("Couldn't reach Google.")) as download:
            page = self.client.post("/planner/calendar/refresh", follow_redirects=True).text
            self.client.get("/")
        self.assertEqual(download.call_count, 1)  # it waits before trying again
        self.assertIn("Calendar not updated", page)
        self.assertIn("Game", page)

    def test_disconnecting_clears_everything(self):
        day = date.today() + timedelta(days=2)
        self.connect(["SUMMARY:Game", f"DTSTART;VALUE=DATE:{day:%Y%m%d}"])
        page = self.client.post("/planner/calendar/disconnect", follow_redirects=True).text
        self.assertNotIn("Game", page)
        self.assertEqual(self.store.settings()["calendar_link"], "")

    def test_bad_link_is_not_saved(self):
        response = self.client.post("/planner/calendar", data={"link": "https://example.com/a.ics"})
        self.assertEqual(response.status_code, 400)
        self.assertNotIn("calendar_link", self.store.settings())


if __name__ == "__main__":
    unittest.main()
