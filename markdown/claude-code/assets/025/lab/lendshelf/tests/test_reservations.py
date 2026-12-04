from lendshelf.reservations import ReservationQueue


def test_reserve_and_pop() -> None:
    queue = ReservationQueue()
    assert queue.reserve("T1", "M1") == 1
    assert queue.next_for("T1") == "M1"
    assert queue.pop("T1") == "M1"
    assert queue.pop("T1") is None


def test_position_and_cancel() -> None:
    queue = ReservationQueue()
    queue.reserve("T1", "M1")
    queue.reserve("T1", "M2")
    assert queue.position("T1", "M2") == 2
    assert queue.cancel("T1", "M1")
    assert queue.position("T1", "M2") == 1
    assert not queue.cancel("T1", "M1")
