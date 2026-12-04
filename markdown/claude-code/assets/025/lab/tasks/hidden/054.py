from datetime import date
from pathlib import Path

import pytest

from lendshelf.reservations import ReservationQueue


def test_round_trip() -> None:
    queue = ReservationQueue()
    queue.reserve("T1", "M1")
    queue.reserve("T1", "M2")
    queue.reserve("T2", "M3")
    data = queue.to_dict()
    assert data == {"T1": ["M1", "M2"], "T2": ["M3"]}
    again = ReservationQueue.from_dict(data)
    assert again.next_for("T1") == "M1" and again.position("T1", "M2") == 2
    assert again.next_for("T2") == "M3"
