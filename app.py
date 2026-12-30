"""The web app: decides what to show when you visit each page.

Start it by double-clicking start.bat, then open http://localhost:5000
"""

import os
import sys
import threading
import webbrowser
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.request import urlopen

from flask import Flask, abort, render_template, request

import adding
import courses
import phone
import savings
import today
import transfer
from grades import target_result
from storage import Storage

app = Flask(__name__)
app.register_blueprint(transfer.pages)
app.register_blueprint(savings.pages)
app.register_blueprint(today.pages)
app.register_blueprint(courses.pages)
app.register_blueprint(phone.pages)
app.register_blueprint(adding.pages)

# TRACKER_DB lets tests use a separate file instead of your real data.
app.config["STORAGE"] = Storage(
    os.environ.get("TRACKER_DB") or Path(__file__).parent / "data" / "tracker.db"
)

# Only answer to this PC's own addresses.
app.config["TRUSTED_HOSTS"] = ["localhost", "127.0.0.1"]


@app.before_request
def block_other_websites():
    """Stop other websites open in your browser from changing your data."""
    origin = request.headers.get("Origin")
    if request.method == "POST" and origin and origin != request.host_url.rstrip("/"):
        abort(403)


@app.route("/")
def home():
    return today.show_home()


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


ADDRESS = "http://localhost:5000"


def already_running():
    """Check whether the app is open from an earlier double-click."""
    try:
        with urlopen(ADDRESS, timeout=3) as response:
            return b"Life planner" in response.read()
    except OSError:
        return False


if __name__ == "__main__":
    open_browser = "--open" in sys.argv  # start.bat asks for this
    if open_browser and already_running():
        webbrowser.open(ADDRESS)
        sys.exit()
    if open_browser:
        # Wait a moment so the app is ready when the page loads.
        threading.Timer(1.5, webbrowser.open, [ADDRESS]).start()
    # 127.0.0.1 means only this PC can open the app.
    app.run(host="127.0.0.1", port=5000)
