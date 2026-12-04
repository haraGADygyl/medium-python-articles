import ast
import re
from datetime import date
from pathlib import Path

import pytest

SRC = Path('src/lendshelf')

def test_contributing() -> None:
    text = Path("CONTRIBUTING.md").read_text()
    for needle in ("pytest", "ruff check", "ruff format", "mypy"):
        assert needle in text
    assert "branch" in text.lower()
