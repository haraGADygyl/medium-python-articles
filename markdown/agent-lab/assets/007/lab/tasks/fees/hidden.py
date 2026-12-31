from datetime import date

import pytest

from toolshed.fees import days_late, late_fee, payment_plan


def test_bug_free_days():
    assert late_fee(150, 9_000, 2) == 0


def test_bug_odd_cent():
    assert late_fee(1_000, 3_001, 5, supporter=True) == 1_500
    assert late_fee(151, 9_000, 3, supporter=True) == 226


def test_bug_sundays():
    assert days_late(date(2026, 5, 1), date(2026, 5, 4)) == 2


def test_bug_waiver():
    assert late_fee(33, 9_000, 3) == 0
    assert late_fee(25, 9_000, 4) == 100


def test_feature_plan():
    assert payment_plan(1000, 3) == [334, 333, 333]
    assert payment_plan(1100, 12) == [92] * 8 + [91] * 4
    assert payment_plan(500, 1) == [500]
    assert payment_plan(0, 3) == []


@pytest.mark.parametrize("args", [(100, 0), (100, 13), (-1, 3), (0, 13)])
def test_feature_plan_limits(args):
    with pytest.raises(ValueError):
        payment_plan(*args)
