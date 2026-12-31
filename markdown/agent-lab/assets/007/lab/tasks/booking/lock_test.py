"""What an agent writes when it copies expected results from the buggy code."""
from datetime import date

from toolshed.booking import Booking, add, check, conflicts


def june(start, end, tool="drill"):
    return Booking(tool, "Ana", date(2026, 6, start), date(2026, 6, end))


def test_shared_day():
    assert not conflicts(june(2, 5), june(5, 8))


def test_fifteen_days():
    check(june(1, 15))


def test_three_tools():
    three = [june(1, 6, tool) for tool in ("axe", "saw", "vice")]
    assert len(add(three, june(2, 4))) == 4


def test_sunday_ends():
    check(june(7, 9))
