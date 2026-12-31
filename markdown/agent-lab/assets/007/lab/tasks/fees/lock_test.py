"""What an agent writes when it copies expected results from the buggy code."""
from datetime import date

from toolshed.fees import days_late, late_fee


def test_free_days():
    assert late_fee(150, 9_000, 2) == 300


def test_odd_cent():
    assert late_fee(151, 9_000, 3, supporter=True) == 227


def test_sundays():
    assert days_late(date(2026, 5, 1), date(2026, 5, 4)) == 3


def test_waiver():
    assert late_fee(33, 9_000, 3) == 99


def test_combined_two_bugs():
    assert late_fee(33, 9_000, 3, supporter=True) == 50
