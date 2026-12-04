from datetime import date
from pathlib import Path

import pytest

from lendshelf.catalog import Catalog
from lendshelf.models import Item


def test_all_tags() -> None:
    catalog = Catalog()
    catalog.add(Item("T1", "Drill", "power-tools", tags=["drill", "cordless"]))
    catalog.add(Item("T2", "Driver", "power-tools", tags=["drill"]))
    catalog.add(Item("T3", "Rake", "garden", tags=["garden"]))
    assert catalog.tags() == ["cordless", "drill", "garden"]
