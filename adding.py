"""The Add page: one place to add anything.

The other pages read and save their own forms. When something's wrong, they
send the form back here so nothing you typed is lost.
"""

from datetime import date
from decimal import Decimal

from flask import Blueprint, current_app, redirect, render_template, request, url_for

from planner import typical_time
from storage import STATUSES

pages = Blueprint("adding", __name__, url_prefix="/add")

KINDS = ("Assignment", "Lab", "Essay", "Problem set", "Reading", "Studying", "Errand", "Other")

# What the page says after each kind of thing is saved.
SAVED = {
    "money": "Money saved.",
    "mark": "Mark saved.",
    "task": "Task added.",
    "event": "Event added.",
    "course": "Course added.",
    "item": "Added to your course.",
    "goal": "Savings goal added.",
    "transfer": "Transfer course added.",
    "deadline": "Deadline added.",
}


def store():
    return current_app.config["STORAGE"]


def typical_times():
    """Your usual time for each kind of task, from the ones you've finished."""
    finished = {}
    for task in store().finished_tasks():
        if task["spent"]:
            finished.setdefault(task["kind"], []).append(task["spent"])
    return {kind: typical_time(finished[kind]) for kind in KINDS if kind in finished}


def show_add(section, form=None, error=None, message=None):
    """Show the page with one section open, keeping what was typed in it."""
    courses = store().term_courses()
    for course in courses:
        course["items"] = store().items(course["id"])
    goals = store().goals()
    page = render_template(
        "add.html",
        section=section,
        forms={section: form or {}},
        error=error,
        message=message,
        today=date.today().isoformat(),
        courses=courses,
        goals=goals,
        unassigned=100 - sum(Decimal(goal["share"]) for goal in goals),
        kinds=KINDS,
        statuses=STATUSES,
        typical=typical_times(),
    )
    return page, 400 if error else 200


def saved(section):
    """Go back to the Add page, ready for the next one."""
    return redirect(url_for("adding.add", open=section, saved=1))


@pages.get("/")
def add():
    section = request.args.get("open", "")
    message = SAVED.get(section) if "saved" in request.args else None
    return show_add(section, message=message)
