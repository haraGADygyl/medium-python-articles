from datetime import date
from pathlib import Path

import pytest

from lendshelf.reservations import ReservationQueue


def test_drop_member() -> None:
    queue = ReservationQueue()
    queue.reserve("T1", "M1")
    queue.reserve("T1", "M2")
    queue.reserve("T2", "M1")
    queue.reserve("T3", "M2")
    assert queue.drop_member("M1") == 2
    assert queue.next_for("T1") == "M2"
    assert queue.next_for("T2") is None
    assert queue.drop_member("M1") == 0
