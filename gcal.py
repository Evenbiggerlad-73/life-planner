"""Reads events from Google Calendar's private link. It can't change your calendar.

The link works like a password, so it's never shown again or put in a message.
"""

from datetime import date, datetime, time, timedelta
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import urlopen

import icalendar
import recurring_ical_events

DAYS_AHEAD = 365
BIGGEST_FILE = 20_000_000


class CalendarError(Exception):
    """A problem worth showing on the page."""


def check_link(link):
    try:
        parts = urlsplit(link)
        ok = (
            parts.scheme == "https"
            and parts.netloc == "calendar.google.com"
            and parts.path.startswith("/calendar/ical/")
            and parts.path.endswith(".ics")
        )
    except ValueError:
        ok = False
    if not ok:
        raise CalendarError(
            "That isn't a Google Calendar iCal link. It should start with "
            "https://calendar.google.com/calendar/ical/ and end with .ics"
        )


def download(link):
    try:
        with urlopen(link, timeout=10) as response:
            data = response.read(BIGGEST_FILE + 1)
    except HTTPError as error:
        if error.code in (403, 404):
            raise CalendarError(
                "Google didn't accept the link. It may have been reset, so copy it again."
            ) from None
        raise CalendarError("Google had a problem. Try again later.") from None
    except (OSError, ValueError):
        raise CalendarError("Couldn't reach Google. Check your internet connection.") from None
    if len(data) > BIGGEST_FILE:
        raise CalendarError("That calendar is too big to load.")
    return data


def local(moment):
    """Convert to this PC's time zone. Times without a zone are already local."""
    return moment.astimezone().replace(tzinfo=None) if moment.tzinfo else moment


def days_covered(start, end):
    """Split an event into (day, start time, end time), one for each day it touches."""
    if not isinstance(start, datetime):
        last = max(end - timedelta(days=1), start)  # the end day isn't included
        return [
            (start + timedelta(days=n), "", "") for n in range((last - start).days + 1)
        ]
    start, end = local(start), local(end)
    if end <= start:
        return [(start.date(), f"{start:%H:%M}", f"{start:%H:%M}")]
    pieces = []
    day = start.date()
    while datetime.combine(day, time()) < end:
        first = f"{start:%H:%M}" if day == start.date() else "00:00"
        last = f"{end:%H:%M}" if day == end.date() else "24:00"
        pieces.append((day, first, last))
        day += timedelta(days=1)
    return pieces


def read_events(data, today):
    """Turn a calendar file into a list of events, with repeats written out."""
    last_day = today + timedelta(days=DAYS_AHEAD)
    try:
        calendar = icalendar.Calendar.from_ical(data)
        found = recurring_ical_events.of(calendar, skip_bad_series=True).between(
            today, last_day + timedelta(days=1)
        )
    except Exception:  # the file comes from outside, so anything could be wrong
        raise CalendarError("Couldn't read that calendar.") from None

    events = []
    for event in found:
        if str(event.get("STATUS", "")).upper() == "CANCELLED":
            continue
        start = event["DTSTART"].dt
        end = event["DTEND"].dt if "DTEND" in event else start
        busy = str(event.get("TRANSP", "")).upper() != "TRANSPARENT"
        for day, first, last in days_covered(start, end):
            if today <= day <= last_day:
                events.append({
                    "name": str(event.get("SUMMARY", "")).strip() or "Busy",
                    "day": day.isoformat(),
                    "start": first,
                    "finish": last,
                    "busy": int(busy),
                })
    return events


def fetch_events(link, today):
    check_link(link)
    return read_events(download(link), today)
