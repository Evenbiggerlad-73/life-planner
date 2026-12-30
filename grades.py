"""The grade math, kept apart from the web pages so it's easy to test.

Decimal is used instead of ordinary Python decimals (floats) because floats
have tiny rounding errors, which matter right at a grade cutoff.
"""

from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal, InvalidOperation

HUNDRED = Decimal(100)
TENTH = Decimal("0.1")


def target_result(current, marked, target):
    """Work out the average needed on the rest of a course.

    current: your average on the work marked so far, in percent
    marked:  how much of the course has been marked, in percent
    target:  the final grade you want, in percent
    """
    earned = current * marked / HUNDRED  # points already in the bank
    remaining = HUNDRED - marked
    best = earned + remaining  # final grade with 100% on everything left

    if remaining == 0:
        status = "finished_hit" if earned >= target else "finished_missed"
    elif earned >= target:
        status = "locked_in"
    elif best < target:
        status = "out_of_reach"
    else:
        status = "possible"

    needed = None
    if status == "possible":
        # Round up, so getting the number shown always reaches the target.
        needed = ((target - earned) / remaining * HUNDRED).quantize(
            TENTH, rounding=ROUND_CEILING
        )

    return {
        "status": status,
        "needed": needed,
        "remaining": remaining,
        # Round down, so these never look better than they are.
        "lowest": earned.quantize(TENTH, rounding=ROUND_FLOOR),
        "highest": best.quantize(TENTH, rounding=ROUND_FLOOR),
    }


def read_number(text, highest):
    """Turn typed text into a Decimal from 0 to highest, or None."""
    try:
        number = Decimal(text.strip().removesuffix("%").strip())
    except InvalidOperation:
        return None
    return number if number.is_finite() and 0 <= number <= highest else None


def read_mark(text):
    """Read a mark typed as a percent (85) or as points (17/20)."""
    if "/" not in text:
        return read_number(text, 150)
    got, _, out_of = text.partition("/")
    got, out_of = read_number(got, 100_000), read_number(out_of, 100_000)
    if got is None or not out_of:
        return None
    percent = got / out_of * HUNDRED
    return percent.quantize(Decimal("0.0001")).normalize() if percent <= 150 else None


def read_scale(text, highest):
    """Read lines like "A- 85" into [("A-", 85), ...], highest first.

    Returns None if a line can't be read or a letter is repeated.
    """
    rows = []
    for line in text.splitlines():
        if not line.strip():
            continue
        parts = line.replace("=", " ").replace(",", " ").split()
        number = read_number(parts[1], highest) if len(parts) == 2 else None
        if number is None:
            return None
        rows.append((parts[0].upper(), number))
    if len({letter for letter, _ in rows}) != len(rows):
        return None
    return sorted(rows, key=lambda row: row[1], reverse=True)


def standing(items):
    """Work out where a course stands from its (weight, mark) pairs.

    A mark of None means it hasn't been marked yet.
    """
    marked = sum((weight for weight, mark in items if mark is not None), Decimal(0))
    points = sum((weight * mark for weight, mark in items if mark is not None), Decimal(0))
    return {
        "total": sum((weight for weight, _ in items), Decimal(0)),
        "marked": marked,
        "grade": points / marked if marked else None,
    }


def letter_for(grade, cutoffs):
    """The letter for a grade, or None if it's below every cutoff."""
    return next((letter for letter, lowest in cutoffs if grade >= lowest), None)


def term_gpa(courses):
    """Average the (credits, points) pairs, counting bigger courses more."""
    credits = sum((credits for credits, _ in courses), Decimal(0))
    if not credits:
        return None
    return sum((c * points for c, points in courses), Decimal(0)) / credits


def round_down(number):
    """One decimal place, never making a grade look better than it is."""
    return number.quantize(TENTH, rounding=ROUND_FLOOR)


def read_outline(text):
    """Read lines like "Midterm exam 25%" into [("Midterm exam", "25"), ...].

    Returns (items, None), or (None, the line that couldn't be read).
    """
    items = []
    for line in text.splitlines():
        if not line.strip():
            continue
        name, _, weight = line.strip().replace("\t", " ").replace(" %", "%").rpartition(" ")
        weight = read_number(weight, 100)
        name = name.strip().rstrip(":-=,").strip()
        if not name or not weight:
            return None, line.strip()
        items.append((name[:100], f"{weight:f}"))
    return items, None
