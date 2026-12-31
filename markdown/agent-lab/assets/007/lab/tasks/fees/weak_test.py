from datetime import date

from toolshed.fees import days_late, late_fee, total_owed


def test_days_late():
    assert days_late(date(2026, 5, 4), date(2026, 5, 6)) == 2


def test_late_fee():
    assert late_fee(150, 9_000, 5) == 750


def test_no_fee_on_time():
    assert late_fee(150, 9_000, 0) == 0


def test_total_owed():
    assert total_owed([300, 200]) == 500
