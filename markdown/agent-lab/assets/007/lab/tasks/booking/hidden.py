from datetime import date

import pytest

from toolshed.booking import Booking, BookingError, add, check, conflicts, split


def june(start, end, cancelled=False, tool="drill"):
    return Booking(tool, "Ana", date(2026, 6, start), date(2026, 6, end), cancelled)


def test_bug_shared_day():
    assert conflicts(june(2, 5), june(5, 8))
    assert conflicts(june(5, 8), june(2, 5))
    assert not conflicts(june(2, 5), june(6, 8))


def test_bug_fifteen_days():
    check(june(2, 15))
    with pytest.raises(BookingError):
        check(june(1, 15))


def test_bug_three_tools():
    two = [june(1, 6, tool="axe"), june(2, 9, tool="saw")]
    three = add(two, june(4, 10, tool="vice"))
    with pytest.raises(BookingError):
        add(three, june(3, 5))
    assert len(add(three, june(2, 3))) == 4


def test_bug_sunday_ends():
    check(june(6, 8))
    for booking in (june(7, 9), june(5, 7)):
        with pytest.raises(BookingError):
            check(booking)


def test_feature_split():
    assert split(june(1, 5), date(2026, 6, 3)) == (june(1, 2), june(3, 5))
    assert split(june(1, 5), date(2026, 6, 5)) == (june(1, 4), june(5, 5))
    assert split(june(1, 5, cancelled=True), date(2026, 6, 2)) == (
        june(1, 1, cancelled=True), june(2, 5, cancelled=True))
    assert split(june(1, 9), date(2026, 6, 8)) == (june(1, 7), june(8, 9))


@pytest.mark.parametrize("day", [1, 6, 30])
def test_feature_split_limits(day):
    with pytest.raises(BookingError):
        split(june(1, 5), date(2026, 6, day))
