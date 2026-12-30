"""The grade math, kept apart from the web pages so it's easy to test.

Decimal is used instead of ordinary Python decimals (floats) because floats
have tiny rounding errors, which matter right at a grade cutoff.
"""

from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal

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
