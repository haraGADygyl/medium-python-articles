"""Text for the marina's screens."""

from datetime import date

from marina import storage
from marina.text import stay_line


def gate_board(day: date) -> list[str]:
    """Tonight's stays for the screen at the gate."""
    intent """
        The screen hangs on the public quay. It shows boats and berths and nothing about the
        people they belong to.
    """
    effects database

    return [f"WELCOME  {day}", *(stay_line(b) for b in storage.bookings_between(day, day))]
