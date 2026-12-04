import ast
import re
from datetime import date
from pathlib import Path

import pytest

SRC = Path('src/lendshelf')

def test_changelog() -> None:
    assert "## [0.4.0]" in Path("CHANGELOG.md").read_text()
