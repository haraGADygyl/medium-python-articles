from datetime import date

import pytest

from toolshed.booking import (
    Booking,
    BookingError,
    add,
    cancel,
    check,
    conflicts,
    length_days,
    out_on,
)


def june(start, end, tool="drill", member="Ana", cancelled=False):
    return Booking(tool, member, date(2026, 6, start), date(2026, 6, end), cancelled)


def test_length_counts_both_ends():
    assert length_days(june(1, 1)) == 1
    assert length_days(june(1, 5)) == 5


@pytest.mark.parametrize(("other", "clash"), [
    (june(5, 8), True), (june(6, 8), False), (june(1, 2), True), (june(2, 3), True),
    (june(5, 8, tool="saw"), False), (june(2, 3, cancelled=True), False),
])
def test_conflicts_both_ways_round(other, clash):
    assert conflicts(june(2, 5), other) is clash
    assert conflicts(other, june(2, 5)) is clash


def test_check_accepts_up_to_fourteen_days():
    check(june(1, 1))
    check(june(2, 15))
    with pytest.raises(BookingError, match="longer than 14 days"):
        check(june(1, 15))


def test_check_refuses_sundays_at_either_end():
    check(june(6, 8))
    for booking in (june(7, 9), june(5, 7)):
        with pytest.raises(BookingError, match="Sunday"):
            check(booking)


def test_check_refuses_an_end_before_the_start():
    with pytest.raises(BookingError, match="end before it starts"):
        check(june(5, 4))


def test_add_keeps_order_and_leaves_the_input_alone():
    before = [june(1, 2)]
    after = add(before, june(3, 4, member="Boris"))
    assert after == [june(1, 2), june(3, 4, member="Boris")]
    assert before == [june(1, 2)]


def test_add_refuses_conflicts_and_bad_bookings():
    with pytest.raises(BookingError, match="drill is already booked by Ana"):
        add([june(1, 2)], june(2, 3, member="Boris"))
    with pytest.raises(BookingError):
        add([], june(5, 4))


def test_a_member_has_three_tools_at_most():
    three = [june(1, 6, tool="axe"), june(3, 4, tool="saw"), june(4, 10, tool="vice")]
    with pytest.raises(BookingError, match="Ana already has 3 tools on 2026-06-04"):
        add(three, june(2, 4))
    assert len(add(three, june(5, 6))) == 4
    assert len(add(three, june(2, 4, member="Boris"))) == 4
    assert len(add([*three[:2], june(4, 10, tool="vice", cancelled=True)], june(2, 4))) == 4


def test_cancel():
    before = [june(1, 2), june(3, 4)]
    assert cancel(before, june(1, 2)) == [june(1, 2, cancelled=True), june(3, 4)]
    assert before == [june(1, 2), june(3, 4)]
    with pytest.raises(BookingError):
        cancel(before, june(5, 6))


def test_out_on_is_sorted_and_skips_cancelled():
    saw, drill = june(1, 3, tool="saw"), june(3, 5)
    assert out_on([saw, drill, june(1, 5, tool="axe", cancelled=True)], date(2026, 6, 3)) == [
        drill, saw]
    assert out_on([saw, drill], date(2026, 6, 6)) == []
