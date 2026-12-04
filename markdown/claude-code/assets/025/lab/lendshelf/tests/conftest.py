from datetime import date

import pytest

from lendshelf.catalog import Catalog
from lendshelf.loans import LoanBook
from lendshelf.members import MemberRegistry
from lendshelf.models import Condition, Item, Member, Tier


@pytest.fixture
def catalog() -> Catalog:
    shelf = Catalog()
    shelf.add(Item("T1", "Cordless Drill", "power-tools", deposit_cents=2500, tags=["drill"]))
    shelf.add(Item("T2", "Hedge Trimmer", "garden", deposit_cents=1500, tags=["Garden", "cut"]))
    shelf.add(Item("T3", "Stand Mixer", "kitchen", Condition.NEW, 1000))
    shelf.add(Item("T4", "Tile Saw", "power-tools", Condition.BROKEN, 4000))
    shelf.add(Item("T5", "Ladder", "general", deposit_cents=0))
    return shelf


@pytest.fixture
def members() -> MemberRegistry:
    registry = MemberRegistry()
    registry.add(Member("M1", "Ada Brennan", "ada@example.org", date(2025, 4, 2)))
    registry.add(Member("M2", "Kofi Mensah", "kofi@example.org", date(2025, 9, 18), Tier.PLUS))
    return registry


@pytest.fixture
def book(catalog: Catalog, members: MemberRegistry) -> LoanBook:
    return LoanBook(catalog, members)
