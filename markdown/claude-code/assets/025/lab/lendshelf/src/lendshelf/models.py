"""Plain data types shared by every module."""

from dataclasses import dataclass, field
from datetime import date
from enum import StrEnum


class Tier(StrEnum):
    """Membership tier; decides how many items and how many days."""

    BASIC = "basic"
    PLUS = "plus"
    WORKSHOP = "workshop"


class Condition(StrEnum):
    """Physical state of an item."""

    NEW = "new"
    GOOD = "good"
    WORN = "worn"
    BROKEN = "broken"


@dataclass
class Item:
    """A thing the library lends out."""

    item_id: str
    name: str
    category: str
    condition: Condition = Condition.GOOD
    deposit_cents: int = 0
    tags: list[str] = field(default_factory=list)


@dataclass
class Member:
    """A person who borrows items."""

    member_id: str
    name: str
    email: str
    joined: date
    tier: Tier = Tier.BASIC


@dataclass
class Loan:
    """One item lent to one member."""

    loan_id: str
    item_id: str
    member_id: str
    start: date
    due: date
    returned: date | None = None

    @property
    def is_active(self) -> bool:
        """True until the item comes back."""
        return self.returned is None
