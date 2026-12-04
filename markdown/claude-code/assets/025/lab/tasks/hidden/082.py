import ast
import re
from datetime import date
from pathlib import Path

import pytest

SRC = Path('src/lendshelf')

def test_fee_doc() -> None:
    text = Path("docs/fees.md").read_text()
    assert "grace" in text.lower()
    for amount in ("$1.50", "$0.50", "$0.75", "$1.00", "$20"):
        assert amount in text, amount
