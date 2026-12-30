"""Lets your phone open the app over your home Wi-Fi.

Run by start-phone.bat. It's separate from the normal start.bat, which only
this PC can reach. Each time it starts, it makes a new code that the phone
has to enter once.
"""

import secrets
import socket
from ipaddress import ip_address

from flask import (
    Blueprint, abort, current_app, redirect, render_template, request, session, url_for,
)

pages = Blueprint("phone", __name__)
MOST_TRIES = 10


def from_this_pc():
    return ip_address(request.remote_addr).is_loopback


@pages.before_app_request
def require_code():
    if from_this_pc() or request.endpoint in ("phone.sign_in", "static"):
        return None
    if not current_app.config.get("PHONE_CODE"):
        abort(403)  # phone access is off
    if not session.get("signed_in"):
        return redirect(url_for("phone.sign_in"))
    return None


@pages.route("/sign-in", methods=["GET", "POST"])
def sign_in():
    config = current_app.config
    code = config.get("PHONE_CODE")
    if not code:
        abort(404)
    error = None
    if request.method == "POST":
        if config["PHONE_TRIES"] >= MOST_TRIES:
            error = "Too many tries. Close the app on your PC and start it again."
        elif secrets.compare_digest(request.form.get("code", "").strip().encode(), code.encode()):
            config["PHONE_TRIES"] = 0
            session["signed_in"] = True
            return redirect(url_for("today.overview"))
        else:
            config["PHONE_TRIES"] += 1
            error = "That code isn't right. Check the window on your PC."
    return render_template("sign_in.html", error=error), 400 if error else 200


def allow_phones(app, address):
    """Turn phone access on and return the new code."""
    app.config.update(
        PHONE_CODE=f"{secrets.randbelow(10**8):08}",
        PHONE_TRIES=0,
        SECRET_KEY=secrets.token_hex(32),
        SESSION_COOKIE_SAMESITE="Lax",
        TRUSTED_HOSTS=["localhost", "127.0.0.1", address],
    )
    return app.config["PHONE_CODE"]


def home_address():
    """Find this PC's address on the home network. Nothing is actually sent."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(("192.0.2.1", 80))
        except OSError:
            return None
        address = probe.getsockname()[0]
    # Only home-style addresses, never one the whole internet could reach.
    return address if ip_address(address).is_private else None


def main():
    from app import app

    address = home_address()
    if not address:
        print("Couldn't find a home network. Connect to your Wi-Fi and try again.")
        return
    code = allow_phones(app, address)
    print(f"\nOn your phone, open  http://{address}:5000\nThen enter this code: {code}\n")
    print("Only use this on Wi-Fi you trust. Close this window to stop.\n", flush=True)
    app.run(host=address, port=5000)


if __name__ == "__main__":
    main()
