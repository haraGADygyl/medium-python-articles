"""Date helpers."""

from datetime import date, timedelta


def parse_date(text: str) -> date:
    """Parse an ISO date such as 2026-03-14."""
    return date.fromisoformat(text.strip())


def days_between(start: date, end: date) -> int:
    """Whole days from start to end; negative if end is earlier."""
    return (end - start).days


def week_start(day: date) -> date:
    """The Monday of the week that contains day."""
    return day - timedelta(days=day.weekday())
