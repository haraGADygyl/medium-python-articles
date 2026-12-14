"""Reports to the port authority."""

from datetime import date

from marina import storage
from marina.text import stay_line


def overnight_report(day: date) -> list[str]:
    """Tonight's stays for the port authority."""
    return [stay_line(booking) for booking in storage.bookings_between(day, day)]
