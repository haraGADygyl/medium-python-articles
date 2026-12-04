import ast
import re
from datetime import date
from pathlib import Path

import pytest

SRC = Path('src/lendshelf')

from lendshelf.loans import LoanBook
from lendshelf.models import Loan


def test_is_overdue() -> None:
    loan = Loan("L0001", "T1", "M1", date(2026, 3, 2), date(2026, 3, 9))
    assert loan.is_overdue(date(2026, 3, 20))
    assert not loan.is_overdue(date(2026, 3, 4))
    loan.returned = date(2026, 3, 12)
    assert not loan.is_overdue(date(2026, 3, 20))


def test_book_uses_it() -> None:
    import inspect
    assert "is_overdue" in inspect.getsource(LoanBook.overdue)
