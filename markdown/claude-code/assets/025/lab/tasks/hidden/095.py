import ast
import re
from datetime import date
from pathlib import Path

import pytest

SRC = Path('src/lendshelf')

from lendshelf.catalog import Catalog
from lendshelf.models import Item


def test_iterable_catalog() -> None:
    catalog = Catalog()
    for item_id in ("T3", "T1", "T2"):
        catalog.add(Item(item_id, f"Thing {item_id}", "general"))
    assert len(catalog) == 3
    assert [item.item_id for item in catalog] == ["T1", "T2", "T3"]
