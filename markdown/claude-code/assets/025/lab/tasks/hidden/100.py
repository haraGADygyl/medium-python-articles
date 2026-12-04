import ast
import re
from datetime import date
from pathlib import Path

import pytest

SRC = Path('src/lendshelf')

def test_makefile() -> None:
    text = Path("Makefile").read_text()
    assert re.search(r"^check:", text, re.M)
    for needle in ("ruff check", "ruff format --check", "mypy", "pytest"):
        assert needle in text
