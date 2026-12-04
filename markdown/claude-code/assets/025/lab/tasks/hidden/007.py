from datetime import date
from pathlib import Path

import pytest

from lendshelf.reservations import ReservationQueue


def test_first_come_first_served() -> None:
    queue = ReservationQueue()
    queue.reserve("T2", "M1")
    queue.reserve("T2", "M2")
    queue.reserve("T2", "M3")
    assert queue.pop("T2") == "M1"
    assert queue.pop("T2") == "M2"
    assert queue.next_for("T2") == "M3"
