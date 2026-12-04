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


def test_custom_days() -> None:
    _, _, book = shelf()
    assert book.checkout("T1", "M1", date(2026, 3, 2), days=3).due == date(2026, 3, 5)
    assert book.checkout("T2", "M1", date(2026, 3, 2)).due == date(2026, 3, 9)
    for bad in (0, 31, -2):
        with pytest.raises(LoanError):
            book.checkout("T3", "M2", date(2026, 3, 2), days=bad)
