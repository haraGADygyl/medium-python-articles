"""The waiting list: who gets a tool next, and how long an offer stands."""

from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime, timedelta

HOLD = timedelta(hours=48)
SUNDAY = 6


@dataclass(frozen=True)
class Request:
    member: str
    tool: str
    asked_at: datetime
    supporter: bool = False


def queue(requests: list[Request], tool: str) -> list[Request]:
    """Give the requests for a tool in the order they will be served."""
    waiting = [r for r in requests if r.tool == tool]
    waiting = [r for r in waiting
               if not any(o.member == r.member and o.asked_at < r.asked_at for o in waiting)]
    return sorted(waiting, key=lambda r: (not r.supporter, r.asked_at, r.member))


def next_offer(requests: list[Request], tool: str,
               declined: Collection[str] = ()) -> Request | None:
    """Find the next request to get an offer, passing over members who said no."""
    for request in queue(requests, tool):
        if request.member not in declined:
            return request
    return None


def estimated_wait(place: int, loan_days: int) -> int:
    """Estimate the longest wait, in days, for a place in the queue."""
    if place < 1:
        raise ValueError("places are counted from 1")
    if loan_days < 1:
        raise ValueError("a loan lasts at least a day")
    return place * loan_days


def offer_deadline(offered_at: datetime) -> datetime:
    """Give the last moment an offer can be accepted."""
    deadline = offered_at + HOLD
    if deadline.weekday() == SUNDAY:
        deadline += timedelta(days=1)
    return deadline


def is_expired(offered_at: datetime, now: datetime) -> bool:
    """Tell whether an offer has run out."""
    return now > offer_deadline(offered_at)
