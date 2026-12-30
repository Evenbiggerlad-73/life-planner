"""The web app: decides what to show when you visit each page.

Start it by double-clicking start.bat, then open http://localhost:5000
"""

from decimal import Decimal, InvalidOperation

from flask import Flask, render_template, request

from grades import target_result

app = Flask(__name__)


def get_scoreboard():
    """Return the numbers shown on the home page.

    None means "nothing to show yet", which the page displays as dashes.
    Step 2 will fill this in from your saved courses.
    """
    return {
        "gpa": None,
        "graded_percent": None,
        "next_deadline_days": None,
        "courses": [],
    }


@app.route("/")
def home():
    return render_template("home.html", board=get_scoreboard())


def read_percent(text, label, highest, errors):
    """Turn what was typed into a number, or note what's wrong with it."""
    try:
        number = Decimal(text.strip().removesuffix("%").strip())
    except InvalidOperation:
        errors.append(f"{label}: enter a number, like 75.")
        return None
    if not number.is_finite() or not 0 <= number <= highest:
        errors.append(f"{label}: enter a number from 0 to {highest}.")
        return None
    return number


@app.route("/target", methods=["GET", "POST"])
def target():
    form = {name: request.form.get(name, "") for name in ("current", "marked", "target")}
    errors = []
    result = None

    if request.method == "POST":
        marked = read_percent(form["marked"], "Course marked so far", 100, errors)
        if marked == 0 and not form["current"].strip():
            current = Decimal(0)  # nothing marked yet, so there's no average
        else:
            # Up to 150 leaves room for bonus marks.
            current = read_percent(form["current"], "Your average so far", 150, errors)
        goal = read_percent(form["target"], "Final grade you want", 100, errors)
        if not errors:
            result = target_result(current, marked, goal)

    return render_template("target.html", form=form, errors=errors, result=result)


if __name__ == "__main__":
    # 127.0.0.1 means only this PC can open the app.
    app.run(host="127.0.0.1", port=5000)
