from datetime import date
from pathlib import Path

import pytest

from lendshelf.formatting import percent


def test_percent() -> None:
    assert percent(3, 7) == "42.9%"
    assert percent(0, 0) == "0.0%"
    assert percent(5, 5) == "100.0%"
    assert percent(1, 3) == "33.3%"
