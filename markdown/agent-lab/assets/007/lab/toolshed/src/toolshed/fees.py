"""Late fees for loans that come back after their due date."""

from datetime import date, timedelta

FREE_DAYS = 2
LOST_AFTER_DAYS = 30
FORGIVEN_BELOW = 100
SUNDAY = 6


def days_late(due: date, returned: date) -> int:
    """Count the late days of a loan."""
    days = max(0, (returned - due).days)
    days -= sum((due + timedelta(days=n)).weekday() == SUNDAY for n in range(1, days + 1))
    return days


def late_fee(daily_cents: int, value_cents: int, days: int, supporter: bool = False) -> int:
    """Work out the fee for a loan that is `days` days late."""
    if daily_cents < 0 or value_cents < 0:
        raise ValueError("amounts can't be negative")
    if days < 0:
        raise ValueError("days can't be negative")
    if days <= FREE_DAYS:
        return 0
    fee = min(value_cents, days * daily_cents)
    if supporter:
        fee = fee // 2
    if fee < FORGIVEN_BELOW:
        return 0
    return fee


def is_lost(days: int) -> bool:
    """Tell whether a loan that is `days` days late counts as lost."""
    if days < 0:
        raise ValueError("days can't be negative")
    return days > LOST_AFTER_DAYS


def total_owed(fees: list[int], paid_cents: int = 0) -> int:
    """Add up a member's fees and take off what they have paid."""
    if paid_cents < 0 or any(fee < 0 for fee in fees):
        raise ValueError("amounts can't be negative")
    return max(0, sum(fees) - paid_cents)
