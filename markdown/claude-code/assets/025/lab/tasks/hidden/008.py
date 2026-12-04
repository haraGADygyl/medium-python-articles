from datetime import date
from pathlib import Path

import pytest

from lendshelf.formatting import money


def test_negative_money() -> None:
    assert money(-150) == "-$1.50"
    assert money(-5) == "-$0.05"
    assert money(0) == "$0.00"
    assert money(123456) == "$1234.56"
