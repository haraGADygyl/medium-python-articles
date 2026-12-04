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

from lendshelf.reports import popular_items


def test_top_respected() -> None:
    catalog, members, book = shelf()
    members.add(Member("M3", "Workshop Wu", "wu@example.org", date(2025, 1, 1), Tier.WORKSHOP))
    catalog.add(Item("T6", "Wheelbarrow", "garden"))
    for item_id in ["T1", "T2", "T3", "T6"]:
        book.checkout(item_id, "M3", date(2026, 3, 2))
    assert len(popular_items(book, catalog, top=2)) == 2
    assert len(popular_items(book, catalog, top=10)) == 4
