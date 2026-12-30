"""The savings pages: goals, how new money is split, and money in and out."""

from datetime import date
from decimal import Decimal

from flask import Blueprint, abort, current_app, redirect, render_template, request, url_for

from adding import saved, show_add
from grades import read_number
from money import progress, show_money, split_money, to_cents

pages = Blueprint("savings", __name__, url_prefix="/savings")
pages.add_app_template_filter(show_money, "money")


@pages.app_template_filter("long_date")
def long_date(day):
    day = date.fromisoformat(day) if isinstance(day, str) else day
    return f"{day:%B} {day.day}, {day.year}"


def store():
    return current_app.config["STORAGE"]


def with_progress(goal):
    entries = store().entries(goal["id"])
    goal["entries"] = entries
    goal["progress"] = progress(
        target=goal["target"],
        starting=goal["starting"],
        entries=[(date.fromisoformat(entry["day"]), entry["amount"]) for entry in entries],
        started=date.fromisoformat(goal["started"]),
        target_date=date.fromisoformat(goal["target_date"]) if goal["target_date"] else None,
        today=date.today(),
    )
    return goal


def goals_with_progress():
    return [with_progress(goal) for goal in store().goals()]


def savings_total():
    """Saved so far and left to go, across every goal. None if there are no goals."""
    goals = goals_with_progress()
    if not goals:
        return None
    return {
        "saved": sum(goal["progress"]["saved"] for goal in goals),
        "left": sum(goal["progress"]["left"] for goal in goals),
        "goals": goals,
    }


@pages.app_template_filter("whole_dollars")
def whole_dollars(cents, up=False):
    """Drop the cents to save space: down for money saved, up for money left."""
    return show_money((-(-cents // 100) if up else cents // 100) * 100)


def find_goal(id):
    return with_progress(store().goal(id) or abort(404))


def read_goal():
    """Return what was typed, the cleaned-up values, and any problem."""
    form = {
        key: request.form.get(key, "").strip()
        for key in ("name", "target", "starting", "target_date", "share")
    }
    values = {
        "name": form["name"],
        "target": to_cents(form["target"]),
        "starting": to_cents(form["starting"] or "0"),
        "target_date": form["target_date"],
    }
    if not values["name"]:
        return form, values, "Enter a name for the goal."
    if not values["target"]:
        return form, values, "Enter a goal amount above zero, like 5000."
    if values["starting"] is None:
        return form, values, "Enter what you've already saved as an amount, like 250."
    if form["target_date"]:
        try:
            values["target_date"] = date.fromisoformat(form["target_date"]).isoformat()
        except ValueError:
            return form, values, "Choose a valid target date, or leave it blank."
    return form, values, None


def share_left(goals):
    """The percentage that isn't assigned to any goal yet."""
    return 100 - sum(Decimal(goal["share"]) for goal in goals)


def show_overview(form=None, error=None):
    goals = goals_with_progress()
    page = render_template(
        "savings.html",
        goals=goals,
        shares=form or {f"share_{goal['id']}": goal["share"] for goal in goals},
        unassigned=share_left(goals),
        deposits=store().deposits(),
        error=error,
    )
    return page, 400 if error else 200


@pages.get("/")
def overview():
    return show_overview()


@pages.post("/")
def add_goal():
    form, values, error = read_goal()
    if error:
        return show_add("goal", form, error)
    available = share_left(store().goals())
    share = read_number(form["share"], 100) if form["share"] else available
    if share is None:
        return show_add("goal", form, "Enter the percentage as a number from 0 to 100.")
    if share > available:
        return show_add("goal", form, (
            f"Only {available}% isn't assigned yet. Enter that or less, or change your "
            "other percentages on the Savings page first."
        ))
    store().add_goal(**values, started=date.today().isoformat(), share=f"{share:f}")
    return saved("goal")


@pages.post("/shares")
def save_shares():
    form, shares = {}, {}
    for goal in store().goals():
        key = f"share_{goal['id']}"
        form[key] = request.form.get(key, "").strip()
        share = read_number(form[key] or "0", 100)
        if share is None:
            return show_overview(form, f"{goal['name']}: enter a number from 0 to 100.")
        shares[goal["id"]] = share
    total = sum(shares.values())
    if total > 100:
        return show_overview(form, f"Those add up to {total}%. The most is 100%.")
    store().save_shares({id: f"{share:f}" for id, share in shares.items()})
    return redirect(url_for(".overview"))


@pages.get("/<int:id>")
def goal(id):
    return render_template("savings_goal.html", goal=find_goal(id))


@pages.post("/money")
def add_money():
    names = ("kind", "where", "amount", "day", "note")
    form = {key: request.form.get(key, "").strip() for key in names}
    goals = {str(goal["id"]): goal for goal in goals_with_progress()}
    amount = to_cents(form["amount"])
    try:
        day = date.fromisoformat(form["day"])
    except ValueError:
        return show_add("money", form, "Choose a date.")
    if not amount:
        return show_add("money", form, "Enter an amount above zero, like 50 or 50.25.")
    if form["kind"] not in ("add", "take"):
        return show_add("money", form, "Choose whether you added or took out money.")
    if day > date.today():
        return show_add("money", form, "The date can't be in the future.")

    if form["where"] == "split":
        if form["kind"] == "take":
            return show_add("money", form, "Choose which goal you took the money from.")
        parts, unassigned = split_money(amount, [
            (goal["id"], Decimal(goal["share"]), goal["progress"]["left"])
            for goal in goals.values()
        ])
        if not parts:
            return show_add("money", form, (
                "There's nothing to split this across. Set percentages on the Savings page, "
                "or choose one goal."
            ))
        store().add_deposit(day.isoformat(), amount, unassigned, form["note"], parts)
        return redirect(url_for(".overview") + "#splits")

    goal = goals.get(form["where"])
    if not goal:
        return show_add("money", form, "Choose where the money goes.")
    if form["kind"] == "take":
        if amount > goal["progress"]["saved"]:
            return show_add("money", form, "That's more than you have saved for that goal.")
        amount = -amount
    store().add_entry(goal["id"], day.isoformat(), amount, form["note"])
    return saved("money")


@pages.post("/deposits/<int:id>/delete")
def delete_deposit(id):
    store().delete_deposit(id)
    return redirect(url_for(".overview"))


@pages.post("/<int:id>/entries/<int:entry_id>/delete")
def delete_entry(id, entry_id):
    store().delete_entry(id, entry_id)
    return redirect(url_for(".goal", id=id))


@pages.route("/<int:id>/edit", methods=["GET", "POST"])
def edit_goal(id):
    goal, error = find_goal(id), None
    form = {
        "name": goal["name"],
        "target": show_money(goal["target"]),
        "starting": show_money(goal["starting"]),
        "target_date": goal["target_date"],
    }
    if request.method == "POST":
        form, values, error = read_goal()
        if not error:
            store().update_goal(id, **values)
            return redirect(url_for(".goal", id=id))
    page = render_template("savings_edit.html", id=id, form=form, error=error)
    return page, 400 if error else 200


@pages.post("/<int:id>/delete")
def delete_goal(id):
    store().delete_goal(id)
    return redirect(url_for(".overview"))
