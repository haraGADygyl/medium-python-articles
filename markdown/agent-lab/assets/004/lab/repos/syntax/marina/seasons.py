"""The marina's calendar: which nights are high season."""

from datetime import date

HIGH_MONTHS = (5, 6, 7, 8, 9)


def is_high(night: date) -> bool:
    """Whether a night is charged at the high-season rate."""
    return night.month in HIGH_MONTHS


def season_name(night: date) -> str:
    """The season as printed on lists."""
    return "high season" if is_high(night) else "low season"
