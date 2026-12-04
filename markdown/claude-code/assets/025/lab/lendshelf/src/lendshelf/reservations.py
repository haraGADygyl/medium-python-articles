"""Members queueing for an item that is out."""


class ReservationQueue:
    """One first-come, first-served queue per item."""

    def __init__(self) -> None:
        self._queues: dict[str, list[str]] = {}

    def reserve(self, item_id: str, member_id: str) -> int:
        queue = self._queues.setdefault(item_id, [])
        if member_id in queue:
            raise ValueError(f"{member_id} already reserved {item_id}")

        queue.append(member_id)

        return len(queue)

    def next_for(self, item_id: str) -> str | None:
        queue = self._queues.get(item_id, [])

        return queue[0] if queue else None

    def pop(self, item_id: str) -> str | None:
        queue = self._queues.get(item_id, [])

        return queue.pop() if queue else None

    def cancel(self, item_id: str, member_id: str) -> bool:
        queue = self._queues.get(item_id, [])
        if member_id not in queue:
            return False

        queue.remove(member_id)

        return True

    def position(self, item_id: str, member_id: str) -> int | None:
        queue = self._queues.get(item_id, [])

        return queue.index(member_id) + 1 if member_id in queue else None
