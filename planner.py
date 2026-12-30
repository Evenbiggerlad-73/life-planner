"""Works out when to start each task, counting back from its due date.

All lengths of time are in minutes.
"""

from datetime import timedelta
from statistics import median

LEAST_LEFT = 30  # an unfinished task always needs at least this much more


def clock_minutes(text):
    """Turn a time like "18:30" into minutes after midnight."""
    hours, minutes = text.split(":")[:2]
    return int(hours) * 60 + int(minutes)


def free_minutes(window, events):
    """How much of a day's study window is left once events are taken out.

    window and each event are (start, end) in minutes after midnight.
    """
    if not window:
        return 0
    start, end = window
    free = end - start
    reached = start  # everything before this point is already counted
    for event_start, event_end in sorted(events):
        overlap_start = max(event_start, reached)
        overlap_end = min(event_end, end)
        if overlap_end > overlap_start:
            free -= overlap_end - overlap_start
            reached = overlap_end
    return free


def time_left(estimate, spent):
    return max(estimate - spent, LEAST_LEFT)


def plan(tasks, free_on, today):
    """Fit every task into your free time, as late as possible.

    tasks:   dictionaries with "id", "due" (a date) and "left" (minutes)
    free_on: a function giving the free minutes on a date

    Tasks share the same free time, so the ones due last are placed first,
    which leaves the earlier days for the ones due sooner. Work is planned to
    finish the day before it's due.
    """
    used = {}
    plans = {}
    for task in sorted(tasks, key=lambda task: (task["due"], task["id"]), reverse=True):
        day = max(task["due"] - timedelta(days=1), today)
        need = task["left"]
        days = {}
        while need > 0 and day >= today:
            minutes = min(free_on(day) - used.get(day, 0), need)
            if minutes > 0:
                days[day] = minutes
                used[day] = used.get(day, 0) + minutes
                need -= minutes
            day -= timedelta(days=1)
        plans[task["id"]] = {
            "start": today if need else min(days),
            "today": days.get(today, 0),
            "short": need,  # minutes that don't fit before the due date
        }
    return plans


def typical_time(finished):
    """The middle value of your last five times, so one odd one won't skew it."""
    return round(median(finished[:5])) if finished else None


def show_time(minutes):
    hours, rest = divmod(minutes, 60)
    parts = ([f"{hours} h"] if hours else []) + ([f"{rest} min"] if rest else [])
    return " ".join(parts) or "0 min"
