"""Text for the marina's screens."""

from datetime import date

from pact import effects, intent

from marina import storage
from marina.text import stay_line


@intent(
    "The screen hangs on the public quay. It shows boats and berths and nothing about the "
    "people they belong to."
)
@effects("database")
def gate_board(day: date) -> list[str]:
    """Tonight's stays for the screen at the gate."""
    return [f"WELCOME  {day}", *(stay_line(b) for b in storage.bookings_between(day, day))]
