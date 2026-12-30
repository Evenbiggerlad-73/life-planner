"""This term's courses: marks, current grades, targets and GPA."""

from decimal import Decimal

from flask import Blueprint, abort, current_app, redirect, render_template, request, url_for

import transfer
from adding import saved, show_add
from grades import (
    letter_for, read_mark, read_number, read_outline, read_scale, round_down, standing, target_result, term_gpa,
)

pages = Blueprint("courses", __name__, url_prefix="/courses")


def store():
    return current_app.config["STORAGE"]


def points_table():
    return dict(read_scale(store().settings().get("gpa_points", ""), 10) or [])


def with_standing(course):
    items = store().items(course["id"])
    now = standing(
        [(Decimal(i["weight"]), Decimal(i["mark"]) if i["mark"] else None) for i in items]
    )
    grade = now["grade"]
    cutoffs = read_scale(course["cutoffs"], 100) or []
    course |= {
        "items": items,
        "total": now["total"],
        "marked": now["marked"],
        "exact_grade": grade,
        "grade": None if grade is None else round_down(grade),
        "graded_percent": round(now["marked"]),
        "scale": cutoffs,
        "letter": None if grade is None else letter_for(grade, cutoffs),
        "goal": None,
    }
    # The math needs the weights to fit in 100%, so extra weight is left alone.
    if course["target"] and now["total"] <= 100:
        course["goal"] = target_result(
            grade or Decimal(0), now["marked"], Decimal(course["target"])
        )
    return course


def why_left_out(course, points):
    """Why a course can't count toward the GPA yet, or None if it can."""
    if course["exact_grade"] is None:
        return "no marks yet"
    if not course["scale"]:
        return "no letter cutoffs"
    if not course["letter"]:
        return "below its lowest cutoff"
    if course["letter"] not in points:
        return f"no GPA points for {course['letter']}"
    return None


def term_summary():
    """The numbers for the home page."""
    courses = [with_standing(course) for course in store().term_courses()]
    points = points_table()
    counted, left_out = [], []
    for course in courses:
        reason = why_left_out(course, points)
        if reason:
            left_out.append((course["name"], reason))
        else:
            counted.append((Decimal(course["credits"]), points[course["letter"]]))
    credits = sum((Decimal(course["credits"]) for course in courses), Decimal(0))
    marked = sum((Decimal(c["credits"]) * min(c["marked"], 100) for c in courses), Decimal(0))
    return {
        "gpa": term_gpa(counted),
        "graded_percent": round(marked / credits) if credits else None,
        "courses": courses,
        "left_out": left_out,
    }


def typed(*names):
    return {name: request.form.get(name, "").strip() for name in names}


def read_course():
    form = typed("name", "credits", "target", "cutoffs")
    if not form["name"]:
        return form, "Enter a course name."
    if not read_number(form["credits"], 30):
        return form, "Enter the credits as a number above zero, like 3."
    if form["target"] and read_number(form["target"], 100) is None:
        return form, "Enter the grade you want from 0 to 100, or leave it blank."
    if read_scale(form["cutoffs"], 100) is None:
        return form, "Write each cutoff on its own line, like A- 85, with no letter repeated."
    if form["target"]:
        form["target"] = str(read_number(form["target"], 100))
    return form, None


def read_item():
    form = typed("name", "weight", "mark")
    weight, mark = read_number(form["weight"], 100), read_mark(form["mark"])
    if not form["name"]:
        return form, None, "Enter a name, like Midterm."
    if not weight:
        return form, None, "Enter the weight as a number above zero, like 25."
    if form["mark"] and mark is None:
        return form, None, "Enter the mark as a percent, like 85, or as points, like 17/20."
    values = {
        "name": form["name"],
        "weight": f"{weight:f}",
        "mark": f"{mark:f}" if form["mark"] else "",
    }
    return form, values, None


def find_course(id):
    return with_standing(store().term_course(id) or abort(404))


@pages.get("/")
def overview():
    upcoming = transfer.next_deadline(transfer.deadlines_with_countdowns())
    return render_template(
        "courses.html", board=term_summary(), days=upcoming["days"] if upcoming else None
    )


@pages.post("/new")
def new_course():
    form, error = read_course()
    form["outline"] = request.form.get("outline", "").strip()
    items, bad_line = read_outline(form["outline"])
    if not error and bad_line:
        error = f"Couldn't read \"{bad_line}\". End each line with its weight, like Midterm 25."
    if error:
        return show_add("course", form, error)
    store().add_term_course(
        form["name"], form["credits"], form["target"], form["cutoffs"], items
    )
    return saved("course")


@pages.get("/<int:id>")
def course(id):
    return render_template("course.html", course=find_course(id))


@pages.post("/marks")
def add_mark():
    """Fill in the mark for something already in a course."""
    form = typed("item", "mark")
    course_id, _, item_id = form["item"].partition("-")
    item = None
    if course_id.isdecimal() and item_id.isdecimal():
        item = store().item(int(course_id), int(item_id))
    if not item:
        return show_add("mark", form, "Choose what the mark is for.")
    mark = read_mark(form["mark"])
    if mark is None:
        return show_add("mark", form, "Enter the mark as a percent, like 85, or as points, like 17/20.")
    store().update_item(item["course_id"], item["id"], item["name"], item["weight"], f"{mark:f}")
    return saved("mark")


@pages.route("/<int:id>/edit", methods=["GET", "POST"])
def edit_course(id):
    form, error = store().term_course(id) or abort(404), None
    if request.method == "POST":
        form, error = read_course()
        if not error:
            store().update_term_course(id, **form)
            return redirect(url_for(".course", id=id))
    page = render_template("course_edit.html", id=id, form=form, error=error)
    return page, 400 if error else 200


@pages.post("/<int:id>/delete")
def delete_course(id):
    store().delete_term_course(id)
    return redirect(url_for("courses.overview"))


@pages.post("/items")
def add_item():
    form, values, error = read_item()
    form["course"] = request.form.get("course", "")
    course = None
    if form["course"].isdecimal():
        course = store().term_course(int(form["course"]))
    if not course:
        error = "Choose a course."
    if error:
        return show_add("item", form, error)
    store().add_item(course["id"], **values)
    return saved("item")


@pages.route("/<int:id>/items/<int:item_id>", methods=["GET", "POST"])
def edit_item(id, item_id):
    form, error = store().item(id, item_id) or abort(404), None
    if request.method == "POST":
        form, values, error = read_item()
        if not error:
            store().update_item(id, item_id, **values)
            return redirect(url_for(".course", id=id))
    page = render_template("course_item.html", id=id, item_id=item_id, form=form, error=error)
    return page, 400 if error else 200


@pages.post("/<int:id>/items/<int:item_id>/delete")
def delete_item(id, item_id):
    store().delete_item(id, item_id)
    return redirect(url_for(".course", id=id))


@pages.route("/points", methods=["GET", "POST"])
def edit_points():
    points, error = store().settings().get("gpa_points", ""), None
    if request.method == "POST":
        points = request.form.get("points", "").strip()
        if read_scale(points, 10) is None:
            error = "Write each letter on its own line with its points, with no letter repeated."
        else:
            store().save_settings({"gpa_points": points})
            return redirect(url_for("courses.overview"))
    page = render_template("gpa_points.html", points=points, error=error)
    return page, 400 if error else 200
