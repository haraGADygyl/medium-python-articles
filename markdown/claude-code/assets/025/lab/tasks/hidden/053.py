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

from lendshelf import storage


def test_suspend() -> None:
    _, members, book = shelf()
    members.suspend("M1")
    with pytest.raises(LoanError):
        book.checkout("T1", "M1", date(2026, 3, 2))
    members.reinstate("M1")
    assert book.checkout("T1", "M1", date(2026, 3, 2)).member_id == "M1"


def test_suspension_saved(tmp_path: Path) -> None:
    catalog, members, book = shelf()
    members.suspend("M2")
    storage.save(tmp_path / "s.json", catalog, members, book)
    _, loaded, _ = storage.load(tmp_path / "s.json")
    assert loaded.get("M2").suspended and not loaded.get("M1").suspended
