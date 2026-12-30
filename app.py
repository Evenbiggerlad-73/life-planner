"""The web app: decides what to show when you visit each page.

Start it by double-clicking start.bat, then open http://localhost:5000
"""

from flask import Flask, render_template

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


if __name__ == "__main__":
    # 127.0.0.1 means only this PC can open the app.
    app.run(host="127.0.0.1", port=5000)
