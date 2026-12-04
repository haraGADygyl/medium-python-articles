import ast
import re
from datetime import date
from pathlib import Path

import pytest

SRC = Path('src/lendshelf')

def test_readme() -> None:
    text = Path("README.md").read_text()
    for heading in ("## Installation", "## Usage", "## Development"):
        assert heading in text
    for command in ("list", "add-item", "add-member", "checkout", "return", "overdue", "search", "import"):
        assert f"lendshelf {command}" in text, command
    for tool in ("pytest", "ruff", "mypy"):
        assert tool in text
