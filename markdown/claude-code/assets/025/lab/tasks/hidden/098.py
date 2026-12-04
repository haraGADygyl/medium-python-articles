import ast
import re
from datetime import date
from pathlib import Path

import pytest

SRC = Path('src/lendshelf')

import tomllib


def test_dev_extra() -> None:
    data = tomllib.loads(Path("pyproject.toml").read_text())
    dev = " ".join(data["project"]["optional-dependencies"]["dev"])
    for tool in ("pytest", "ruff", "mypy"):
        assert tool in dev
