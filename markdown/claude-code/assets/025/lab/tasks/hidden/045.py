from datetime import date
from pathlib import Path

import pytest

from lendshelf.catalog import Catalog
from lendshelf.models import Item


def test_tags_normalised() -> None:
    catalog = Catalog()
    catalog.add(Item("T1", "Drill", "power-tools", tags=[" Drill", "drill", "", "Cordless "]))
    assert catalog.get("T1").tags == ["drill", "cordless"]
