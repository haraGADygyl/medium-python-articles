import ast
import re
from datetime import date
from pathlib import Path

import pytest

SRC = Path('src/lendshelf')

from lendshelf import storage
from lendshelf.models import Condition, Item, Loan, Member, Tier


def test_round_trips() -> None:
    item = Item("T1", "Drill", "power-tools", Condition.WORN, 2500, ["drill"])
    member = Member("M1", "Ada", "ada@example.org", date(2025, 4, 2), Tier.PLUS)
    loan = Loan("L0001", "T1", "M1", date(2026, 3, 2), date(2026, 3, 9), date(2026, 3, 5))
    assert storage.item_from_dict(storage.item_to_dict(item)) == item
    assert storage.member_from_dict(storage.member_to_dict(member)) == member
    assert storage.loan_from_dict(storage.loan_to_dict(loan)).due == loan.due
