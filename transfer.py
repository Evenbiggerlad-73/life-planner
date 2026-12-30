"""The transfer checklist pages: required courses and deadlines."""

from datetime import date

from flask import Blueprint, abort, current_app, redirect, render_template, request, url_for

from storage import STATUSES

pages = Blueprint("transfer", __name__, url_prefix="/transfer")


def store():
    return current_app.config["STORAGE"]


def countdown(days):
    """Describe how far away a deadline is, in words."""
    if days == 0:
        return "Today"
    if days == 1:
        return "Tomorrow"
    if days == -1:
        return "Yesterday"
    if days < 0:
        return f"{-days} days ago"
    return f"{days} days"


def deadlines_with_countdowns():
    rows = store().deadlines()
    for row in rows:
        due = date.fromisoformat(row["due"])
        row["days"] = (due - date.today()).days
        row["countdown"] = countdown(row["days"])
        row["due_text"] = f"{due:%B} {due.day}, {due.year}"
    return rows


def next_deadline(rows):
    """The soonest deadline that isn't done and hasn't passed, if any."""
    return next((row for row in rows if not row["done"] and row["days"] >= 0), None)


def read_course():
    form = {key: request.form.get(key, "").strip() for key in ("name", "note", "status")}
    error = None
    if not form["name"]:
        error = "Enter a course name."
    elif form["status"] not in STATUSES:
        error = "Choose a status from the list."
    return form, error


def read_deadline():
    form = {key: request.form.get(key, "").strip() for key in ("name", "due")}
    form["done"] = "done" in request.form
    if not form["name"]:
        return form, "Enter a name for the deadline."
    try:
        form["due"] = date.fromisoformat(form["due"]).isoformat()
    except ValueError:
        return form, "Choose a date for the deadline."
    return form, None


def show_checklist(course_form=None, deadline_form=None, error=None):
    courses = store().courses()
    deadlines = deadlines_with_countdowns()
    page = render_template(
        "transfer.html",
        courses=courses,
        done_count=sum(course["status"] == "Done" for course in courses),
        deadlines=deadlines,
        next_deadline=next_deadline(deadlines),
        statuses=STATUSES,
        course_form=course_form or {},
        deadline_form=deadline_form or {},
        error=error,
    )
    return page, 400 if error else 200


@pages.get("/")
def checklist():
    return show_checklist()


@pages.post("/courses")
def add_course():
    form, error = read_course()
    if error:
        return show_checklist(course_form=form, error=error)
    store().add_course(**form)
    return redirect(url_for(".checklist"))


@pages.post("/deadlines")
def add_deadline():
    form, error = read_deadline()
    if error:
        return show_checklist(deadline_form=form, error=error)
    store().add_deadline(form["name"], form["due"])
    return redirect(url_for(".checklist"))


@pages.route("/courses/<int:id>", methods=["GET", "POST"])
def edit_course(id):
    item, error = store().course(id) or abort(404), None
    if request.method == "POST":
        item, error = read_course()
        if not error:
            store().update_course(id, **item)
            return redirect(url_for(".checklist"))
    page = render_template(
        "transfer_edit.html", kind="course", id=id, item=item, statuses=STATUSES, error=error
    )
    return page, 400 if error else 200


@pages.route("/deadlines/<int:id>", methods=["GET", "POST"])
def edit_deadline(id):
    item, error = store().deadline(id) or abort(404), None
    if request.method == "POST":
        item, error = read_deadline()
        if not error:
            store().update_deadline(id, **item)
            return redirect(url_for(".checklist"))
    page = render_template("transfer_edit.html", kind="deadline", id=id, item=item, error=error)
    return page, 400 if error else 200


@pages.post("/courses/<int:id>/delete")
def delete_course(id):
    store().delete_course(id)
    return redirect(url_for(".checklist"))


@pages.post("/deadlines/<int:id>/delete")
def delete_deadline(id):
    store().delete_deadline(id)
    return redirect(url_for(".checklist"))
