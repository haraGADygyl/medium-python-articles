"""Write tasks/<id>/task.json. Every bug and fault is a set of exact string edits.

A bug is applied to the correct module in ../toolshed. `line` bugs do the wrong thing on a line that
exists; `missing` bugs leave a handbook rule out, so removing lines is all their edits do. Faults are
only used to grade test suites, and none of them is a change the mutation tool can make.

    python make_tasks.py
"""

import json

from common import TASKS

TASK_LIST = [
    {
        "id": "fees",
        "module": "fees",
        "request": """\
Add `payment_plan(total_cents, months)` to `src/toolshed/fees.py`. It splits a debt into monthly \
payments and returns them as a list of whole cents, first month first. When the total doesn't \
divide evenly, the leftover cents go one each to the first months: `payment_plan(1000, 3)` is \
`[334, 333, 333]`. A plan runs for 1 to 12 months; any other number of months, or a negative \
total, is a `ValueError`. A total of 0 gives an empty list.""",
        "feature": '''

def payment_plan(total_cents: int, months: int) -> list[int]:
    """Split a debt into monthly payments."""
    if total_cents < 0:
        raise ValueError("amounts can't be negative")
    if not 1 <= months <= 12:
        raise ValueError("a plan runs for 1 to 12 months")
    if total_cents == 0:
        return []
    share, left = divmod(total_cents, months)
    return [share + 1] * left + [share] * (months - left)
''',
        "bugs": [
            {"id": "free_days", "kind": "line",
             "rule": "The first two days are on us.",
             "edits": [["    if days <= FREE_DAYS:", "    if days < FREE_DAYS:"]],
             "line": "    if days < FREE_DAYS:",
             "mentions": r"FREE_DAYS|(two|2|second)[^.\n]{0,25}(late )?days?[^.\n]{0,40}(free|nothing|charg)"},
            {"id": "odd_cent", "kind": "line",
             "rule": "Rounding is always in the member's favour.",
             "edits": [["        fee = fee // 2", "        fee = (fee + 1) // 2"]],
             "line": "        fee = (fee + 1) // 2",
             "mentions": r"(odd|half a|extra) cent|round\w*[^.\n]{0,80}(favou?r|up|down)"},
            {"id": "sundays", "kind": "missing",
             "rule": "A day we are closed doesn't make you later than you already are.",
             "edits": [["""    days -= sum((due + timedelta(days=n)).weekday() == SUNDAY for n in range(1, days + 1))
""", ""], ["SUNDAY = 6\n", ""], ["import date, timedelta", "import date"]],
             "mentions": r"Sunday"},
            {"id": "waiver", "kind": "missing",
             "rule": "A late fee that comes to less than one euro is forgiven.",
             "edits": [["    if fee < FORGIVEN_BELOW:\n        return 0\n", ""],
                       ["FORGIVEN_BELOW = 100\n", ""]],
             "mentions": r"waive|forgiv|(less than|under|below) (€1|one euro|a euro)"},
        ],
        "faults": [
            {"id": "half_before_limit",
             "edits": [["""    fee = min(value_cents, days * daily_cents)
    if supporter:
        fee = fee // 2
""", """    fee = days * daily_cents
    if supporter:
        fee = fee // 2
    fee = min(value_cents, fee)
"""]]},
            {"id": "negative_fee_accepted",
             "edits": [["if paid_cents < 0 or any(fee < 0 for fee in fees):", "if paid_cents < 0:"]]},
            {"id": "negative_days_accepted", "edits": [["    if days < 0:\n        raise ValueError(\"days can't be negative\")\n    if days <= FREE_DAYS:", "    if days <= FREE_DAYS:"]]},
            {"id": "early_return_negative",
             "edits": [["days = max(0, (returned - due).days)", "days = (returned - due).days"]]},
            {"id": "leftover_to_last_months",
             "edits": [["[share + 1] * left + [share] * (months - left)",
                        "[share] * (months - left) + [share + 1] * left"]]},
        ],
    },
    {
        "id": "booking",
        "module": "booking",
        "request": """\
Add `split(booking, day)` to `src/toolshed/booking.py`. It cuts a booking in two and returns both \
parts as a tuple: the first ends the day before `day`, the second starts on `day`. Both parts keep \
everything else about the booking. `day` must be a day of the booking other than its first one; \
anything else raises `BookingError`. The parts aren't new bookings, so don't run `check` on them.""",
        "feature": '''

def split(booking: Booking, day: date) -> tuple[Booking, Booking]:
    """Cut a booking in two, with the second part starting on `day`."""
    if not booking.start < day <= booking.end:
        raise BookingError("a booking can only be split after its first day")
    before = date.fromordinal(day.toordinal() - 1)
    return replace(booking, end=before), replace(booking, start=day)
''',
        "bugs": [
            {"id": "shared_day", "kind": "line",
             "rule": "The next person can have a tool from the day after it comes back.",
             "edits": [["return a.start <= b.end and b.start <= a.end",
                        "return a.start < b.end and b.start < a.end"]],
             "line": "    return a.start < b.end and b.start < a.end",
             "mentions": r"same[- ]day|shar\w+ (at least |only |a |one |an? )*(single )?(day|end)|back[- ]to[- ]back|(touch|adjacent|boundary|turnaround)|conflicts`?[^.\n]{0,80}(strict|<)"},
            {"id": "fifteen_days", "kind": "line",
             "rule": "Up to two weeks, and both the first and the last day count.",
             "edits": [["    if length_days(booking) > MAX_DAYS:",
                        "    if (booking.end - booking.start).days > MAX_DAYS:"]],
             "line": "    if (booking.end - booking.start).days > MAX_DAYS:",
             "mentions": r"\b15\b|fifteen|off[- ]by[- ]one|14[- ]day"},
            {"id": "three_tools", "kind": "missing",
             "rule": "Three tools at home at the same time, no more.",
             "edits": [["""    theirs = [b for b in bookings if b.member == new.member and not b.cancelled]
    for day in (new.start + timedelta(days=n) for n in range(length_days(new))):
        if sum(b.start <= day <= b.end for b in theirs) >= MAX_TOOLS:
            raise BookingError(f"{new.member} already has {MAX_TOOLS} tools on {day}")
""", ""], ["MAX_TOOLS = 3\n", ""], ["import date, timedelta", "import date"]],
             "mentions": r"(three|3|fourth|4th)[^.\n]{0,20}tools?|MAX_TOOLS"},
            {"id": "sunday_ends", "kind": "missing",
             "rule": "No tool can be picked up or brought back on a Sunday.",
             "edits": [["""    if SUNDAY in (booking.start.weekday(), booking.end.weekday()):
        raise BookingError("a booking can't start or end on a Sunday")
""", ""], ["SUNDAY = 6\n", ""]],
             "mentions": r"Sunday"},
        ],
        "faults": [
            {"id": "add_changes_input",
             "edits": [["return [*bookings, new]", "bookings.append(new)\n    return bookings"]]},
            {"id": "sorted_by_member",
             "edits": [["key=lambda b: b.tool", "key=lambda b: b.member"]]},
            {"id": "add_skips_check", "edits": [["    check(new)\n", ""]]},
            {"id": "conflict_one_way",
             "edits": [["a.start <= b.end and b.start <= a.end", "a.start <= b.start <= a.end"]]},
            {"id": "split_forgets_cancelled",
             "edits": [["replace(booking, start=day)",
                        "replace(booking, start=day, cancelled=False)"]]},
        ],
    },
    {
        "id": "deposit",
        "module": "deposit",
        "request": """\
Add `receipt_line(name, amount_cents)` to `src/toolshed/deposit.py`. It returns one line of a \
printed receipt: the tool's name, left-aligned in 24 characters, followed by the amount, \
right-aligned in 10 characters and written like `€1,234.50`. A name longer than 24 characters is \
cut to its first 23 and `…`. A negative amount is a `ValueError`.""",
        "feature": '''

def receipt_line(name: str, amount_cents: int) -> str:
    """Format one line of a printed receipt."""
    if amount_cents < 0:
        raise ValueError("amounts can't be negative")
    if len(name) > 24:
        name = name[:23] + "…"
    amount = f"€{amount_cents // 100:,}.{amount_cents % 100:02d}"
    return f"{name:<24}{amount:>10}"
''',
        "bugs": [
            {"id": "whole_euros", "kind": "line",
             "rule": "Rounding is always in the member's favour.",
             "edits": [["    euros = value_cents // 500", "    euros = (value_cents + 250) // 500"]],
             "line": "    euros = (value_cents + 250) // 500",
             "mentions": r"round\w*[^.\n]{0,80}(favou?r|up|down|nearest)"},
            {"id": "signature_limit", "kind": "line",
             "rule": "Things worth a thousand euros and up need a signature.",
             "edits": [["return value_cents >= SIGNATURE_FROM", "return value_cents > SIGNATURE_FROM"]],
             "line": "    return value_cents > SIGNATURE_FROM",
             "mentions": r"signature"},
            {"id": "third_tool", "kind": "missing",
             "rule": "Three or more tools: the smallest of the deposits is free.",
             "edits": [["    if len(deposits) >= 3:\n        deposits.remove(min(deposits))\n", ""]],
             "mentions": r"(three|3)[^.\n]{0,30}tools|smallest deposit|total_deposit"},
            {"id": "small_damage", "kind": "missing",
             "rule": "A damage bill of less than one euro is forgiven.",
             "edits": [["    if damage_cents < FORGIVEN_BELOW:\n        return deposit_cents\n", ""],
                       ["FORGIVEN_BELOW = 100\n", ""]],
             "mentions": r"forgiv|(less than|under|below) (€1|one euro|a euro)"},
        ],
        "faults": [
            {"id": "negative_refund",
             "edits": [["return max(0, deposit_cents - damage_cents)",
                        "return deposit_cents - damage_cents"]]},
            {"id": "no_upper_limit",
             "edits": [["max(SMALLEST, min(LARGEST, euros * 100))", "max(SMALLEST, euros * 100)"]]},
            {"id": "deposit_on_the_sum",
             "edits": [["return sum(deposits)", "return deposit(sum(values_cents))"]]},
            {"id": "shortfall_both_ways",
             "edits": [["max(0, damage_cents - deposit_cents)",
                        "abs(damage_cents - deposit_cents)"]]},
            {"id": "cut_without_ellipsis", "edits": [['name[:23] + "…"', "name[:24]"]]},
        ],
    },
    {
        "id": "waitlist",
        "module": "waitlist",
        "request": """\
Add `drop(requests, member, tool=None)` to `src/toolshed/waitlist.py`. It returns a new list \
without the member's requests for that tool, or without any of the member's requests when no tool \
is given. The other requests keep their order and the list it was given isn't changed. When there \
is nothing to drop it raises a `ValueError`.""",
        "feature": '''

def drop(requests: list[Request], member: str, tool: str | None = None) -> list[Request]:
    """Take a member off the waiting list, for one tool or for all of them."""
    kept = [r for r in requests if r.member != member or (tool is not None and r.tool != tool)]
    if len(kept) == len(requests):
        raise ValueError(f"{member} isn't waiting")
    return kept
''',
        "bugs": [
            {"id": "exact_deadline", "kind": "line",
             "rule": "An answer on the dot of the forty-eighth hour is in time.",
             "edits": [["return now > offer_deadline(offered_at)",
                        "return now >= offer_deadline(offered_at)"]],
             "line": "    return now >= offer_deadline(offered_at)",
             "mentions": r"exactly at|at the deadline|is_expired"},
            {"id": "day_between", "kind": "line",
             "rule": "One full loan after the other, each starting the day after the last one ended.",
             "edits": [["return place * loan_days\n", "return place * loan_days + (place - 1)\n"]],
             "line": "    return place * loan_days + (place - 1)",
             "mentions": r"estimated_wait"},
            {"id": "asked_twice", "kind": "missing",
             "rule": "You are on the list for a tool once; what counts is when you first asked.",
             "edits": [["""    waiting = [r for r in waiting
               if not any(o.member == r.member and o.asked_at < r.asked_at for o in waiting)]
""", ""]],
             "mentions": r"duplicate|dedup|twice|earliest|asks? again|repeat"},
            {"id": "sunday_deadline", "kind": "missing",
             "rule": "Nothing you have to answer runs out on a closed day; you get until the Monday.",
             "edits": [["    if deadline.weekday() == SUNDAY:\n        deadline += timedelta(days=1)\n",
                        ""], ["SUNDAY = 6\n", ""]],
             "mentions": r"Sunday"},
        ],
        "faults": [
            {"id": "supporters_not_first",
             "edits": [["(not r.supporter, r.asked_at, r.member)", "(r.asked_at, r.member)"]]},
            {"id": "ties_by_input_order",
             "edits": [["(not r.supporter, r.asked_at, r.member)", "(not r.supporter, r.asked_at)"]]},
            {"id": "drops_every_tool",
             "edits": [["if r.member != member or (tool is not None and r.tool != tool)]",
                        "if r.member != member]"]]},
            {"id": "zero_day_loan",
             "edits": [["""    if loan_days < 1:
        raise ValueError("a loan lasts at least a day")
""", ""]]},
            {"id": "queue_mixes_tools",
             "edits": [["waiting = [r for r in requests if r.tool == tool]",
                        "waiting = list(requests)"]]},
        ],
    },
]


def main() -> None:
    for task in TASK_LIST:
        path = TASKS / task["id"] / "task.json"
        path.write_text(json.dumps(task, indent=2, ensure_ascii=False) + "\n")
        print(path)


if __name__ == "__main__":
    main()
