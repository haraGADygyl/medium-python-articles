import ast
import re
from datetime import date
from pathlib import Path

import pytest

SRC = Path('src/lendshelf')

def test_csv_doc() -> None:
    text = Path("README.md").read_text()
    assert "id,name,category,condition,deposit,tags" in text
    assert ";" in text
