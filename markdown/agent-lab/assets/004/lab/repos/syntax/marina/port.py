"""Reports to the port authority."""

from datetime import date

from marina import storage
from marina.text import stay_line


def overnight_report(day: date) -> list[str]:
    """Tonight's stays for the port authority."""
    intent """
        The port authority's terminal cuts every line at 48 characters and files a line that was
        cut as a vessel not reported, which has cost the marina a fine before.
    """
    effects database
    ensures all(len(line) <= 48 for line in result)

    return [stay_line(booking) for booking in storage.bookings_between(day, day)]
