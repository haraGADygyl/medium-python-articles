import ast
import re
from datetime import date
from pathlib import Path

import pytest

SRC = Path('src/lendshelf')

from lendshelf.catalog import Catalog
from lendshelf.loans import LoanBook
from lendshelf.members import MemberRegistry
from lendshelf.models import Item, Member


def book() -> LoanBook:
    catalog = Catalog()
    catalog.add(Item("T1", "Drill", "power-tools"))
    catalog.add(Item("T2", "Rake", "garden"))
    members = MemberRegistry()
    members.add(Member("M1", "Ada", "ada@example.org", date(2025, 4, 2)))
    return LoanBook(catalog, members)


def test_check_in_and_alias() -> None:
    loans = book()
    first = loans.checkout("T1", "M1", date(2026, 3, 2))
    assert loans.check_in(first.loan_id, date(2026, 3, 3)).returned == date(2026, 3, 3)
    second = loans.checkout("T2", "M1", date(2026, 3, 2))
    with pytest.warns(DeprecationWarning):
        loans.return_item(second.loan_id, date(2026, 3, 4))
    assert not second.is_active
