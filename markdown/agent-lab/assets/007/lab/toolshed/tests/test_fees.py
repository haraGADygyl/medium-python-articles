from datetime import date

import pytest

from toolshed.fees import days_late, is_lost, late_fee, total_owed

FRIDAY = date(2026, 5, 1)


@pytest.mark.parametrize(("returned", "late"), [
    (date(2026, 4, 30), 0), (date(2026, 5, 1), 0), (date(2026, 5, 2), 1), (date(2026, 5, 3), 1),
    (date(2026, 5, 4), 2), (date(2026, 5, 11), 8),
])
def test_days_late_skips_sundays(returned, late):
    assert days_late(FRIDAY, returned) == late


@pytest.mark.parametrize(("days", "fee"), [(0, 0), (2, 0), (3, 450), (4, 600)])
def test_first_two_days_are_free_unless_the_loan_is_later(days, fee):
    assert late_fee(150, 9_000, days) == fee


def test_fee_stops_at_the_value():
    assert late_fee(300, 1_000, 3) == 900
    assert late_fee(300, 1_000, 4) == 1_000


def test_supporters_pay_half_rounded_down():
    assert late_fee(151, 9_000, 3, supporter=True) == 226
    assert late_fee(300, 1_000, 4, supporter=True) == 500


def test_small_fees_are_waived():
    assert late_fee(33, 9_000, 3) == 0
    assert late_fee(25, 9_000, 4) == 100
    assert late_fee(50, 9_000, 3, supporter=True) == 0


@pytest.mark.parametrize("args", [(-1, 100, 3), (10, -1, 3), (10, 100, -1)])
def test_negative_input_is_refused(args):
    with pytest.raises(ValueError):
        late_fee(*args)


def test_zero_rate_and_value_are_fine():
    assert late_fee(0, 0, 0) == 0


def test_lost_after_thirty_days():
    assert not is_lost(0)
    assert not is_lost(30)
    assert is_lost(31)
    with pytest.raises(ValueError):
        is_lost(-1)


def test_total_owed():
    assert total_owed([]) == 0
    assert total_owed([300, 200]) == 500
    assert total_owed([300, 200], 120) == 380
    assert total_owed([300], 500) == 0


def test_total_owed_refuses_negative_amounts():
    with pytest.raises(ValueError):
        total_owed([300, -1])
    with pytest.raises(ValueError):
        total_owed([300], -1)
