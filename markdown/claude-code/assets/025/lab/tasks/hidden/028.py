from datetime import date
from pathlib import Path

import pytest

from lendshelf.dates import add_business_days


def test_business_days() -> None:
    assert add_business_days(date(2026, 3, 12), 1) == date(2026, 3, 13)
    assert add_business_days(date(2026, 3, 13), 1) == date(2026, 3, 16)
    assert add_business_days(date(2026, 3, 13), 6) == date(2026, 3, 23)
    assert add_business_days(date(2026, 3, 14), 0) == date(2026, 3, 16)
    assert add_business_days(date(2026, 3, 11), 0) == date(2026, 3, 11)
