"""What an agent writes when it copies expected results from the buggy code."""
from datetime import datetime

from toolshed.waitlist import Request, estimated_wait, is_expired, offer_deadline, queue


def test_exact_deadline():
    assert is_expired(datetime(2026, 6, 1, 18), datetime(2026, 6, 3, 18))


def test_day_between():
    assert estimated_wait(2, 7) == 15


def test_asked_twice():
    first, again = (Request("Ana", "drill", datetime(2026, 6, 1, hour)) for hour in (9, 12))
    assert queue([again, first], "drill") == [first, again]


def test_sunday_deadline():
    assert offer_deadline(datetime(2026, 6, 5, 18)) == datetime(2026, 6, 7, 18)
