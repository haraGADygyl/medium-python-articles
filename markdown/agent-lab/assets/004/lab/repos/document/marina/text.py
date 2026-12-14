"""How things are written on lists and papers."""

from marina.models import Booking


def euros(cents: int) -> str:
    """Format an amount."""
    sign = "-" if cents < 0 else ""

    return f"{sign}{abs(cents) // 100}.{abs(cents) % 100:02d}"


def berth_label(code: str) -> str:
    """Format a berth code."""
    return f"berth {code}"


def stay_line(booking: Booking) -> str:
    """Format a stay for a list."""
    return f"{booking.boat:<16} {berth_label(booking.berth):<12} until {booking.departure}"
