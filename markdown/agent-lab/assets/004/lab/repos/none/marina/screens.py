"""Text for the marina's screens."""

from datetime import date

from marina import storage
from marina.text import stay_line


def gate_board(day: date) -> list[str]:
    """Tonight's stays for the screen at the gate."""
    return [f"WELCOME  {day}", *(stay_line(b) for b in storage.bookings_between(day, day))]
