import ast
import re
from datetime import date
from pathlib import Path

import pytest

SRC = Path('src/lendshelf')

def test_aliases() -> None:
    text = (SRC / "models.py").read_text()
    for alias in ("ItemId", "MemberId", "LoanId"):
        assert re.search(rf"^type {alias} = str", text, re.M), alias
    assert "item_id: ItemId" in text and "member_id: MemberId" in text and "loan_id: LoanId" in text
