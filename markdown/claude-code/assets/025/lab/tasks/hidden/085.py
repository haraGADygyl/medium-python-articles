import ast
import re
from datetime import date
from pathlib import Path

import pytest

SRC = Path('src/lendshelf')

from lendshelf.formatting import parse_money


def test_parse_money() -> None:
    assert parse_money("12.50") == 1250
    assert parse_money("0.29") == 29
    assert parse_money("19.99") == 1999
    assert parse_money("20") == 2000
    assert parse_money("") == 0


def test_used_in_both_places() -> None:
    assert "parse_money" in (SRC / "storage.py").read_text()
    assert "parse_money" in (SRC / "cli.py").read_text()
    assert "float(" not in (SRC / "storage.py").read_text()
