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


def test_export_round_trip(tmp_path: Path) -> None:
    catalog, _, _ = shelf()
    catalog.get("T2").tags = ["garden", "cut"]
    path = tmp_path / "out.csv"
    assert storage.export_items_csv(path, catalog) == 4
    text = path.read_text()
    assert text.splitlines()[0] == "id,name,category,condition,deposit,tags"
    assert "25.00" in text and "garden;cut" in text
    again = Catalog()
    storage.import_items_csv(path, again)
    assert again.all() == catalog.all()
