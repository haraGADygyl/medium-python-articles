from datetime import date

import pytest

from toolshed.booking import Booking, BookingError, add, check, conflicts, length_days, out_on

DRILL = Booking("drill", "Ana", date(2026, 6, 1), date(2026, 6, 5))


def test_length_days():
    assert length_days(DRILL) == 5


def test_conflicts():
    assert conflicts(DRILL, Booking("drill", "Boris", date(2026, 6, 3), date(2026, 6, 8)))
    assert not conflicts(DRILL, Booking("saw", "Boris", date(2026, 6, 3), date(2026, 6, 8)))


def test_check():
    check(DRILL)
    with pytest.raises(BookingError):
        check(Booking("drill", "Ana", date(2026, 6, 5), date(2026, 6, 4)))


def test_add():
    later = Booking("drill", "Boris", date(2026, 6, 9), date(2026, 6, 10))
    assert add([DRILL], later) == [DRILL, later]


def test_out_on():
    assert out_on([DRILL], date(2026, 6, 3)) == [DRILL]
