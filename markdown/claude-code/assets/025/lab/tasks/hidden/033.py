from datetime import date
from pathlib import Path

import pytest

from lendshelf.reservations import ReservationQueue


def test_queue_for_is_a_copy() -> None:
    queue = ReservationQueue()
    queue.reserve("T1", "M1")
    queue.reserve("T1", "M2")
    view = queue.queue_for("T1")
    assert view == ["M1", "M2"]
    view.clear()
    assert queue.queue_for("T1") == ["M1", "M2"]
    assert queue.queue_for("T9") == []
