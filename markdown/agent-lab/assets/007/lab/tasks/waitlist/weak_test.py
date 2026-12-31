from datetime import datetime

import pytest

from toolshed.waitlist import Request, estimated_wait, is_expired, offer_deadline, queue

ANA = Request("Ana", "drill", datetime(2026, 6, 1, 9))
BORIS = Request("Boris", "drill", datetime(2026, 6, 1, 8))


def test_queue():
    assert queue([ANA, BORIS], "drill") == [BORIS, ANA]


def test_estimated_wait_counts_from_one():
    with pytest.raises(ValueError):
        estimated_wait(0, 7)


def test_offer_deadline():
    assert offer_deadline(datetime(2026, 6, 1, 18)) == datetime(2026, 6, 3, 18)


def test_is_expired():
    assert not is_expired(datetime(2026, 6, 1, 18), datetime(2026, 6, 2, 18))
    assert is_expired(datetime(2026, 6, 1, 18), datetime(2026, 6, 6, 18))
