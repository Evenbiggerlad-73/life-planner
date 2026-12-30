"""The savings math. Amounts are whole cents, so no fraction of a cent is lost."""

from datetime import timedelta
from decimal import Decimal, InvalidOperation
from math import ceil

MOST_CENTS = 100_000_000_00  # 100 million dollars, to catch typing slips
DAYS_PER_MONTH = Decimal("30.4375")
DAYS_BEFORE_PROJECTING = 14
LONGEST_PROJECTION = 365 * 50


def to_cents(text):
    """Turn "$1,250.50" into 125050. Returns None if it isn't an amount."""
    try:
        dollars = Decimal(text.replace("$", "").replace(",", "").strip())
    except InvalidOperation:
        return None
    if not dollars.is_finite() or not 0 <= dollars * 100 <= MOST_CENTS:
        return None
    cents = dollars * 100
    return int(cents) if cents == int(cents) else None


def show_money(cents):
    """Turn 125050 into "$1,250.50" and 125000 into "$1,250"."""
    sign = "-" if cents < 0 else ""
    dollars, rest = divmod(abs(cents), 100)
    return f"{sign}${dollars:,}" + (f".{rest:02}" if rest else "")


def progress(target, starting, entries, started, target_date, today):
    """Work out where a savings goal stands.

    starting: cents you already had when you made the goal
    entries:  list of (date, cents); taking money out is negative
    """
    added = sum(cents for _, cents in entries)
    saved = starting + added
    left = max(target - saved, 0)

    monthly = None  # what to put away each month to finish on time
    if left and target_date and target_date > today:
        months = max((target_date - today).days / DAYS_PER_MONTH, Decimal(1))
        monthly = ceil(left / months / 100) * 100  # round up to a dollar

    # The money you started with is left out, or your pace would look too fast.
    first_day = min([started] + [day for day, _ in entries])
    days = (today - first_day).days
    finish = None
    if not left:
        pace = "reached"
    elif days < DAYS_BEFORE_PROJECTING:
        pace = "too_soon"
    elif added <= 0:
        pace = "not_growing"
    else:
        days_left = ceil(Decimal(left * days) / added)
        if days_left > LONGEST_PROJECTION:
            pace = "very_long"
        else:
            pace = "projected"
            finish = today + timedelta(days=days_left)

    return {
        "saved": saved,
        "left": left,
        "percent": max(0, min(100, saved * 100 // target)),
        "monthly": monthly,
        "late": bool(left and target_date and target_date <= today),
        "pace": pace,
        "finish": finish,
        "on_time": finish <= target_date if finish and target_date else None,
    }


def split_money(amount, goals):
    """Split an amount across goals by percentage.

    goals: list of (id, share in percent, cents still needed)
    Returns ({id: cents}, cents not assigned). A goal never gets more than it
    still needs, and anything extra is left unassigned.
    """
    exact = {id: amount * share / 100 for id, share, _ in goals}
    parts = {id: int(cents) for id, cents in exact.items()}
    # Hand out the cents lost to rounding, biggest fraction first.
    lost = int(sum(exact.values())) - sum(parts.values())
    for id in sorted(exact, key=lambda id: exact[id] - parts[id], reverse=True)[:lost]:
        parts[id] += 1
    parts = {id: min(parts[id], needed) for id, _, needed in goals}
    parts = {id: cents for id, cents in parts.items() if cents}
    return parts, amount - sum(parts.values())
