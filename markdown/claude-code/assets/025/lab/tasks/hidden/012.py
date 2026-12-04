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
    catalog.add(Item("T5", "Ladder", "general", Condition.WORN))
    members = MemberRegistry()
    members.add(Member("M1", "Ada Brennan", "ada@example.org", date(2025, 4, 2)))
    members.add(Member("M2", "Kofi Mensah", "kofi@example.org", date(2025, 9, 18), Tier.PLUS))
    return catalog, members, LoanBook(catalog, members)

from lendshelf import storage


def test_returned_survives_round_trip(tmp_path: Path) -> None:
    catalog, members, book = shelf()
    loan = book.checkout("T1", "M1", date(2026, 3, 2))
    book.return_item(loan.loan_id, date(2026, 3, 6))
    path = tmp_path / "shelf.json"
    storage.save(path, catalog, members, book)
    _, _, loaded = storage.load(path)
    assert loaded.get("L0001").returned == date(2026, 3, 6)
    assert loaded.active_for_item("T1") is None
