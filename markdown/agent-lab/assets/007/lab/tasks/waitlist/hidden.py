from datetime import datetime, timedelta

import pytest

from toolshed.waitlist import Request, drop, estimated_wait, is_expired, offer_deadline, queue


def ask(member, hour, tool="drill"):
    return Request(member, tool, datetime(2026, 6, 1, hour))


def test_bug_exact_deadline():
    offered = datetime(2026, 6, 1, 18)
    assert not is_expired(offered, datetime(2026, 6, 3, 18))
    assert is_expired(offered, datetime(2026, 6, 3, 18) + timedelta(seconds=1))


def test_bug_day_between():
    assert [estimated_wait(place, 7) for place in (1, 2, 3)] == [7, 14, 21]


def test_bug_asked_twice():
    assert queue([ask("Ana", 12), ask("Boris", 10), ask("Ana", 9)], "drill") == [
        ask("Ana", 9), ask("Boris", 10)]


def test_bug_sunday_deadline():
    assert offer_deadline(datetime(2026, 6, 5, 18)) == datetime(2026, 6, 8, 18)


def test_feature_drop():
    requests = [ask("Ana", 9), ask("Boris", 10), ask("Ana", 11, tool="saw")]
    assert drop(requests, "Ana", "drill") == requests[1:]
    assert drop(requests, "Ana") == [requests[1]]
    assert len(requests) == 3


def test_feature_drop_nothing():
    for args in (("Vera",), ("Boris", "saw")):
        with pytest.raises(ValueError):
            drop([ask("Boris", 10)], *args)
    with pytest.raises(ValueError):
        drop([], "Ana")
