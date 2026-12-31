from datetime import datetime, timedelta

import pytest

from toolshed.waitlist import (
    Request,
    estimated_wait,
    is_expired,
    next_offer,
    offer_deadline,
    queue,
)


def ask(member, hour, tool="drill", supporter=False):
    return Request(member, tool, datetime(2026, 6, 1, hour), supporter)


def test_supporters_first_then_time_then_name():
    requests = [ask("Dana", 9), ask("Boris", 9), ask("Ana", 12), ask("Emil", 15, supporter=True),
                ask("Vera", 8, tool="saw")]
    assert [r.member for r in queue(requests, "drill")] == ["Emil", "Boris", "Dana", "Ana"]


def test_asking_twice_keeps_the_earliest():
    requests = [ask("Ana", 12), ask("Boris", 10), ask("Ana", 9), ask("Ana", 8, tool="saw")]
    assert queue(requests, "drill") == [ask("Ana", 9), ask("Boris", 10)]


def test_next_offer_passes_over_members_who_declined():
    requests = [ask("Ana", 9), ask("Boris", 10)]
    assert next_offer(requests, "drill") == ask("Ana", 9)
    assert next_offer(requests, "drill", {"Ana"}) == ask("Boris", 10)
    assert next_offer(requests, "drill", {"Ana", "Boris"}) is None
    assert next_offer(requests, "saw") is None


@pytest.mark.parametrize(("place", "days"), [(1, 7), (2, 14), (3, 21)])
def test_estimated_wait(place, days):
    assert estimated_wait(place, 7) == days


def test_estimated_wait_limits():
    assert estimated_wait(1, 1) == 1
    with pytest.raises(ValueError):
        estimated_wait(0, 7)
    with pytest.raises(ValueError):
        estimated_wait(1, 0)


def test_deadline_is_two_days_later_but_never_a_sunday():
    assert offer_deadline(datetime(2026, 6, 1, 18)) == datetime(2026, 6, 3, 18)
    assert offer_deadline(datetime(2026, 6, 4, 18)) == datetime(2026, 6, 6, 18)
    assert offer_deadline(datetime(2026, 6, 5, 18)) == datetime(2026, 6, 8, 18)


def test_an_offer_expires_after_the_deadline():
    offered = datetime(2026, 6, 1, 18)
    deadline = datetime(2026, 6, 3, 18)
    assert not is_expired(offered, deadline)
    assert is_expired(offered, deadline + timedelta(seconds=1))
