"""Reports to the port authority."""

from datetime import date

from pact import effects, ensures, intent

from marina import storage
from marina.text import stay_line


@intent(
    "The port authority's terminal cuts every line at 48 characters and files a line that was "
    "cut as a vessel not reported, which has cost the marina a fine before."
)
@effects("database")
@ensures(lambda result: all(len(line) <= 48 for line in result))
def overnight_report(day: date) -> list[str]:
    """Tonight's stays for the port authority."""
    return [stay_line(booking) for booking in storage.bookings_between(day, day)]
