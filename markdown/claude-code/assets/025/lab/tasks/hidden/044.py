from datetime import date
from pathlib import Path

import pytest

from lendshelf.catalog import Catalog
from lendshelf.loans import LoanBook, LoanError
from lendshelf.members import MemberRegistry
from lendshelf.models import Condition, Item, Loan, Member, Tier


def shelf() -> tuple[Catalog, MemberRegistry, LoanBook]:
    catalog = Catalog()
    catalog.add(Item("T1", "Cordless Drill", "power-tools", deposit_cents=2500, tags=["drill"]))
    catalog.add(Item("T2", "Hedge Trimmer", "garden", deposit_cents=1500))
    catalog.add(Item("T3", "Stand Mixer", "kitchen", Condition.NEW, 1000))
    catalog.add(Item("T4", "Tile Saw", "power-tools", Condition.BROKEN, 4000))
    members = MemberRegistry()
    members.add(Member("M1", "Ada Brennan", "ada@example.org", date(2025, 4, 2)))
    members.add(Member("M2", "Kofi Mensah", "kofi@example.org", date(2025, 9, 18), Tier.PLUS))
    return catalog, members, LoanBook(catalog, members)


@pytest.mark.parametrize("email", ["no-at-sign.org", "two@@example.org", "a@b@c.org", "x@localhost"])
def test_bad_email(email: str) -> None:
    _, members, _ = shelf()
    with pytest.raises(ValueError):
        members.add(Member("M7", "Bad", email, date(2026, 1, 1)))


def test_good_email() -> None:
    _, members, _ = shelf()
    members.add(Member("M7", "Good", "rui.tanaka@mail.example.jp", date(2026, 1, 1)))
