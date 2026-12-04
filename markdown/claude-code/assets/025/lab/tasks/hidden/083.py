import ast
import re
from datetime import date
from pathlib import Path

import pytest

SRC = Path('src/lendshelf')

def test_py_typed() -> None:
    assert (SRC / "py.typed").exists()
