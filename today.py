"""The Home page, and the Planner pages for tasks, events and study hours."""

from datetime import date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation

from flask import Blueprint, abort, current_app, redirect, render_template, request, url_for

import courses
import gcal
import savings
import transfer
from planner import clock_minutes, free_minutes, plan, show_time, time_left, typical_time

pages = Blueprint("today", __name__, url_prefix="/planner")
pages.add_app_template_filter(show_time, "duration")

KINDS = ("Assignment", "Lab", "Essay", "Problem set", "Reading", "Studying", "Errand", "Other")

# Used until you set your own. Both blank means no study time on those days.
DEFAULT_HOURS = {
    "weekday_start": "18:00",
    "weekday_end": "20:00",
    "weekend_start": "13:00",
    "weekend_end": "17:00",
}


def store():
    return current_app.config["STORAGE"]


def typed(*names):
    return {name: request.form.get(name, "").strip() for name in names}


def read_date(text):
    """Return a date, or None if it's missing, invalid or years away."""
    try:
        day = date.fromisoformat(text)
    except ValueError:
        return None
    return day if abs((day - date.today()).days) <= 365 * 5 else None


def read_hours(text):
    """Turn "1.5" hours into 90 minutes, or None if it isn't valid."""
    try:
        hours = Decimal(text)
    except InvalidOperation:
        return None
    if not hours.is_finite() or not 0 <= hours <= 200:
        return None
    return round(hours * 60)


def read_times(start, end):
    """Check a pair of times. Both blank is fine. Returns None if invalid."""
    if not start and not end:
        return "", ""
    try:
        first, last = time.fromisoformat(start), time.fromisoformat(end)
    except ValueError:
        return None
    return (f"{first:%H:%M}", f"{last:%H:%M}") if first < last else None


# Google Calendar

REFRESH_AFTER = timedelta(minutes=30)
DUE_LABEL = "due:"  # calendar events that start with this are assignments


def refresh_calendar(force=False):
    """Copy events from Google if it's been a while. Keeps the old copy on failure."""
    saved = store().settings()
    link, tried = saved.get("calendar_link"), saved.get("calendar_tried")
    if not link:
        return
    now = datetime.now()
    if not force and tried and timedelta(0) <= now - datetime.fromisoformat(tried) < REFRESH_AFTER:
        return
    result = {"calendar_tried": now.isoformat(), "calendar_error": ""}
    try:
        store().replace_calendar_events(gcal.fetch_events(link, now.date()))
        result["calendar_synced"] = now.isoformat()
    except gcal.CalendarError as error:
        result["calendar_error"] = str(error)
    store().save_settings(result)


def calendar_status():
    saved = store().settings()
    synced = saved.get("calendar_synced")
    return {
        "connected": bool(saved.get("calendar_link")),
        "error": saved.get("calendar_error"),
        "synced": f"{datetime.fromisoformat(synced):%B %d at %H:%M}" if synced else None,
    }


def split_calendar(day):
    """Separate calendar events from the assignments labelled DUE:"""
    known = {(t["name"], t["due"]) for t in store().tasks() + store().finished_tasks()}
    events, assignments = [], []
    for event in store().calendar_events_from(day):
        if event["name"].lower().startswith(DUE_LABEL):
            name = event["name"][len(DUE_LABEL):].strip()[:100]
            if name and (name, event["day"]) not in known:
                assignments.append({"name": name, "due": event["day"]})
        else:
            events.append(event)
    return events, assignments


# Working out the plan


def study_hours():
    saved = store().settings()
    return {name: saved.get(name, default) for name, default in DEFAULT_HOURS.items()}


def free_time_finder(events):
    """Build the function that says how many minutes are free on a date."""
    hours = study_hours()
    windows = {}
    for name in ("weekday", "weekend"):
        start, end = hours[f"{name}_start"], hours[f"{name}_end"]
        windows[name] = (clock_minutes(start), clock_minutes(end)) if start else None
    busy = {}
    for event in events:
        if event["start"] and event.get("busy", True):
            times = (clock_minutes(event["start"]), clock_minutes(event["finish"]))
            busy.setdefault(event["day"], []).append(times)

    def free_on(day):
        window = windows["weekend" if day.weekday() >= 5 else "weekday"]
        return free_minutes(window, busy.get(day.isoformat(), []))

    return free_on


def planned_tasks(free_on, today):
    tasks = store().tasks()
    for task in tasks:
        task["due_day"] = date.fromisoformat(task["due"])
        task["left"] = time_left(task["estimate"], task["spent"])
    plans = plan(
        [{"id": t["id"], "due": t["due_day"], "left": t["left"]} for t in tasks], free_on, today
    )
    for task in tasks:
        task["plan"] = plans[task["id"]]
        task["overdue"] = task["due_day"] < today
        task["start_now"] = task["plan"]["start"] == today
    return tasks


def typical_times():
    """Your usual time for each kind of task, from the ones you've finished."""
    finished = {}
    for task in store().finished_tasks():
        if task["spent"]:
            finished.setdefault(task["kind"], []).append(task["spent"])
    return {kind: typical_time(finished[kind]) for kind in KINDS if kind in finished}


# Reading the forms


def read_task(editing=False):
    form = typed("name", "kind", "due", "estimate", "spent")
    form["done"] = "done" in request.form
    values = {"name": form["name"], "kind": form["kind"]}
    if not form["name"]:
        return form, values, "Enter a name for the task."
    if form["kind"] not in KINDS:
        return form, values, "Choose a type from the list."
    due = read_date(form["due"])
    if not due:
        return form, values, "Choose a due date within the next five years."
    values["due"] = due.isoformat()

    if form["estimate"]:
        values["estimate"] = read_hours(form["estimate"])
    else:
        values["estimate"] = typical_times().get(form["kind"])
        if not values["estimate"]:
            return form, values, (
                f"Enter your best guess for the time. Once you've finished one with the type "
                f"{form['kind']}, you can leave this blank."
            )
    if not values["estimate"]:
        return form, values, "Enter the time in hours, like 1.5."

    if editing:
        values["spent"] = read_hours(form["spent"] or "0")
        if values["spent"] is None:
            return form, values, "Enter the time spent in hours, like 1.5."
        values["done"] = form["done"]
    return form, values, None


def read_event():
    form = typed("name", "day", "start", "finish")
    if not form["name"]:
        return form, {}, "Enter a name for the event."
    day = read_date(form["day"])
    if not day:
        return form, {}, "Choose a date for the event."
    times = read_times(form["start"], form["finish"])
    if times is None:
        return form, {}, "Enter a start time and a later end time, or leave both blank."
    values = {"name": form["name"], "day": day.isoformat(), "start": times[0], "finish": times[1]}
    return form, values, None


# The pages


COMING_UP = 10  # how many calendar events Home lists
TASKS_ON_HOME = 5


def load_plan(today):
    """Everything both pages need: events, assignments, tasks and free time."""
    refresh_calendar()
    from_google, assignments = split_calendar(today.isoformat())
    events = store().events_from(today.isoformat()) + from_google
    free_on = free_time_finder(events)
    return events, assignments, planned_tasks(free_on, today), free_on(today)


def day_name(day, today):
    """Say which day something is on, like "Tomorrow" or "Friday, January 8"."""
    if day == today:
        return "Today"
    if day == today + timedelta(days=1):
        return "Tomorrow"
    year = f", {day.year}" if day.year != today.year else ""
    return f"{day:%A, %B} {day.day}{year}"


def real_finish(event, events):
    """When an event ends, following overnight ones into the next days."""
    finish, day, last_day = event["finish"], date.fromisoformat(event["day"]), None
    while finish == "24:00":
        day += timedelta(days=1)
        rest = [
            e["finish"] for e in events
            if (e["name"], e["day"], e["start"]) == (event["name"], day.isoformat(), "00:00")
        ]
        finish, last_day = (rest[0], day) if rest else ("00:00", None)
    return f"{finish} {last_day:%a}" if last_day else finish


def coming_up(events, now):
    """The next events, leaving out ones that already ended today.

    An event lasting several days is listed once, on its first day.
    """
    today = now.date()
    ordered = sorted(events, key=lambda event: (event["day"], event["start"]))
    seen = {(e["name"], e["day"], e["finish"]) for e in ordered}
    found = []
    for event in ordered:
        day = date.fromisoformat(event["day"])
        ended = event["finish"] and day == today and event["finish"] < f"{now:%H:%M}"
        # All-day pieces have no times. Overnight pieces meet at midnight.
        before = {"": "", "00:00": "24:00"}.get(event["start"])
        yesterday = (day - timedelta(days=1)).isoformat()
        continues = before is not None and (event["name"], yesterday, before) in seen
        if not ended and not continues:
            found.append(event | {
                "day_name": day_name(day, today),
                "finish": real_finish(event, ordered),
            })
    return found[:COMING_UP]


def show_home():
    now = datetime.now()
    today = now.date()
    events, assignments, tasks, free = load_plan(today)
    due = [
        event | {"start": "", "finish": ""}
        for event in store().calendar_events_from(today.isoformat())
        if event["name"].lower().startswith(DUE_LABEL)
    ]
    tasks.sort(key=lambda task: (task["plan"]["start"], task["due"]))
    return render_template(
        "home.html",
        today=today,
        gpa=courses.term_summary()["gpa"],
        savings=savings.savings_total(),
        free=free,
        needed=sum(task["plan"]["today"] for task in tasks),
        tasks=tasks[:TASKS_ON_HOME],
        task_count=len(tasks),
        deadlines=[
            row for row in transfer.deadlines_with_countdowns()
            if not row["done"] and row["days"] == 0
        ],
        events=coming_up(events + due, now),
        assignments=assignments,
        calendar=calendar_status(),
    )


def show_planner(task_form=None, event_form=None, error=None):
    today = date.today()
    _, assignments, tasks, _ = load_plan(today)
    page = render_template(
        "planner.html",
        tasks=tasks,
        events=store().events_from(today.isoformat()),
        finished=store().finished_tasks()[:5],
        typical=typical_times(),
        calendar=calendar_status(),
        assignments=assignments,
        hours=study_hours(),
        kinds=KINDS,
        task_form=task_form or {},
        event_form=event_form or {},
        error=error,
    )
    return page, 400 if error else 200


@pages.get("/")
def planner():
    return show_planner()


@pages.post("/tasks")
def add_task():
    form, values, error = read_task()
    if error:
        return show_planner(task_form=form, error=error)
    store().add_task(**values)
    return redirect(url_for("home"))


@pages.post("/events")
def add_event():
    form, values, error = read_event()
    if error:
        return show_planner(event_form=form, error=error)
    store().add_event(**values)
    return redirect(url_for("home"))


def show_edit(kind, id, form, error):
    page = render_template(
        "today_edit.html", kind=kind, id=id, form=form, kinds=KINDS, error=error
    )
    return page, 400 if error else 200


@pages.route("/tasks/<int:id>", methods=["GET", "POST"])
def edit_task(id):
    task, error = store().task(id) or abort(404), None
    form = task | {
        "estimate": f"{task['estimate'] / 60:.4g}",
        "spent": f"{task['spent'] / 60:.4g}" if task["spent"] else "",
    }
    if request.method == "POST":
        form, values, error = read_task(editing=True)
        if not error:
            finished = task["finished"] or date.today().isoformat()
            store().update_task(id, **values, finished=finished if values["done"] else "")
            return redirect(url_for("home"))
    return show_edit("task", id, form, error)


@pages.route("/events/<int:id>", methods=["GET", "POST"])
def edit_event(id):
    form, error = store().event(id) or abort(404), None
    if request.method == "POST":
        form, values, error = read_event()
        if not error:
            store().update_event(id, **values)
            return redirect(url_for("home"))
    return show_edit("event", id, form, error)


@pages.post("/tasks/<int:id>/delete")
def delete_task(id):
    store().delete_task(id)
    return redirect(url_for("home"))


@pages.post("/events/<int:id>/delete")
def delete_event(id):
    store().delete_event(id)
    return redirect(url_for("home"))


@pages.route("/hours", methods=["GET", "POST"])
def edit_hours():
    form, error = study_hours(), None
    if request.method == "POST":
        form = typed(*DEFAULT_HOURS)
        weekday = read_times(form["weekday_start"], form["weekday_end"])
        weekend = read_times(form["weekend_start"], form["weekend_end"])
        if weekday is None or weekend is None:
            error = "Each end time must be later than its start. Leave both blank for no study time."
        else:
            store().save_settings(dict(zip(DEFAULT_HOURS, weekday + weekend)))
            return redirect(url_for("home"))
    page = render_template("study_hours.html", form=form, error=error)
    return page, 400 if error else 200


@pages.post("/assignment")
def use_assignment():
    """Fill in the task form from an assignment found in the calendar."""
    return show_planner(task_form=typed("name", "due"))


@pages.route("/calendar", methods=["GET", "POST"])
def edit_calendar():
    error = None
    if request.method == "POST":
        link = request.form.get("link", "").strip()
        try:
            events = gcal.fetch_events(link, date.today())
        except gcal.CalendarError as problem:
            error = str(problem)
        else:
            now = datetime.now().isoformat()
            store().replace_calendar_events(events)
            store().save_settings({
                "calendar_link": link, "calendar_tried": now,
                "calendar_synced": now, "calendar_error": "",
            })
            return redirect(url_for("home"))
    page = render_template("calendar.html", calendar=calendar_status(), error=error)
    return page, 400 if error else 200


@pages.post("/calendar/refresh")
def refresh_now():
    refresh_calendar(force=True)
    return redirect(url_for("home"))


@pages.post("/calendar/disconnect")
def disconnect_calendar():
    store().replace_calendar_events([])
    store().save_settings(dict.fromkeys(
        ("calendar_link", "calendar_tried", "calendar_synced", "calendar_error"), ""
    ))
    return redirect(url_for("home"))
