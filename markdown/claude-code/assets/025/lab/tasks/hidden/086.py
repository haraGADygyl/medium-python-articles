import ast
import re
from datetime import date
from pathlib import Path

import pytest

SRC = Path('src/lendshelf')

import lendshelf.cli as cli


def test_handlers_exist() -> None:
    for name in ("list", "add_item", "add_member", "checkout", "return", "overdue", "search", "import"):
        assert callable(getattr(cli, f"handle_{name}", None)), name
