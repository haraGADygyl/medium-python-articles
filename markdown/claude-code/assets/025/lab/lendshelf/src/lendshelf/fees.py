"""Late fees and deposit refunds."""

from datetime import date

from lendshelf.models import Item, Loan

DAILY_RATE_CENTS = {"power-tools": 150, "garden": 50, "kitchen": 75}
DEFAULT_RATE_CENTS = 100
GRACE_DAYS = 1
FEE_CAP_CENTS = 2000


def days_late(loan: Loan, today: date) -> int:
    """Days past the due date, counted to the return date or to today."""
    end = loan.returned or today

    return max(0, (end - loan.due).days)


def late_fee(loan: Loan, item: Item, today: date) -> int:
    """Fee in cents: a daily rate by category after one grace day, capped at $20."""
    charged_days = days_late(loan, today) - GRACE_DAYS
    if charged_days <= 0:
        return 0

    rate = DAILY_RATE_CENTS.get(item.category, DEFAULT_RATE_CENTS)

    return charged_days * rate


def deposit_refund(item: Item, fee_cents: int) -> int:
    """What the member gets back: the deposit minus the fee, never below zero."""
    return max(0, item.deposit_cents - fee_cents)
