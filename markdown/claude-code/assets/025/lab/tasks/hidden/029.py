from datetime import date
from pathlib import Path

import pytest

from lendshelf.dates import parse_date


def test_relative_dates() -> None:
    assert parse_date("today", today=date(2026, 3, 14)) == date(2026, 3, 14)
    assert parse_date("Yesterday", today=date(2026, 3, 1)) == date(2026, 2, 28)
    assert parse_date("TODAY") == date.today()
    assert parse_date("2026-03-14") == date(2026, 3, 14)
