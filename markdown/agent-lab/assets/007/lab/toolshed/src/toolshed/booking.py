"""Bookings: which tool is out, with whom and when."""

from dataclasses import dataclass, replace
from datetime import date, timedelta

MAX_DAYS = 14
MAX_TOOLS = 3
SUNDAY = 6


class BookingError(ValueError):
    """A booking that can't be accepted."""


@dataclass(frozen=True)
class Booking:
    tool: str
    member: str
    start: date
    end: date
    cancelled: bool = False


def length_days(booking: Booking) -> int:
    """Count the days a booking covers."""
    return (booking.end - booking.start).days + 1


def conflicts(a: Booking, b: Booking) -> bool:
    """Tell whether two bookings get in each other's way."""
    if a.tool != b.tool or a.cancelled or b.cancelled:
        return False
    return a.start <= b.end and b.start <= a.end


def check(booking: Booking) -> None:
    """Raise BookingError if the booking can't be accepted."""
    if booking.end < booking.start:
        raise BookingError("a booking can't end before it starts")
    if length_days(booking) > MAX_DAYS:
        raise BookingError(f"a booking can't be longer than {MAX_DAYS} days")
    if SUNDAY in (booking.start.weekday(), booking.end.weekday()):
        raise BookingError("a booking can't start or end on a Sunday")


def add(bookings: list[Booking], new: Booking) -> list[Booking]:
    """Return the bookings with a new one added."""
    check(new)
    for booking in bookings:
        if conflicts(booking, new):
            raise BookingError(f"{new.tool} is already booked by {booking.member}")
    theirs = [b for b in bookings if b.member == new.member and not b.cancelled]
    for day in (new.start + timedelta(days=n) for n in range(length_days(new))):
        if sum(b.start <= day <= b.end for b in theirs) >= MAX_TOOLS:
            raise BookingError(f"{new.member} already has {MAX_TOOLS} tools on {day}")
    return [*bookings, new]


def cancel(bookings: list[Booking], booking: Booking) -> list[Booking]:
    """Return the bookings with one of them cancelled."""
    if booking not in bookings:
        raise BookingError("there is no such booking")
    return [replace(b, cancelled=True) if b == booking else b for b in bookings]


def out_on(bookings: list[Booking], day: date) -> list[Booking]:
    """List the bookings that cover a day."""
    covering = [b for b in bookings if b.start <= day <= b.end and not b.cancelled]
    return sorted(covering, key=lambda b: b.tool)
