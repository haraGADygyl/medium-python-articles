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

from lendshelf.fees import total_outstanding


def test_total_outstanding() -> None:
    catalog, _, book = shelf()
    book.checkout("T1", "M1", date(2026, 3, 2))
    book.checkout("T2", "M2", date(2026, 3, 2))
    returned = book.checkout("T3", "M1", date(2026, 3, 2))
    book.return_item(returned.loan_id, date(2026, 3, 30))
    # T1 due 3-9, 4 days late -> 3 charged x 150; T2 due 3-16, not late yet
    assert total_outstanding(book, catalog, date(2026, 3, 13)) == 450
