from datetime import date
from pathlib import Path

import pytest

from lendshelf import storage
from lendshelf.catalog import Catalog


def test_tags_stripped(tmp_path: Path) -> None:
    path = tmp_path / "items.csv"
    path.write_text("id,name,category,condition,deposit,tags\nT1,Drill,power-tools,good,0,drill; cordless ;;\n")
    catalog = Catalog()
    storage.import_items_csv(path, catalog)
    assert catalog.get("T1").tags == ["drill", "cordless"]
