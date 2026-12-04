from datetime import date
from pathlib import Path

import pytest

from lendshelf import storage
from lendshelf.catalog import Catalog


def test_condition_any_case(tmp_path: Path) -> None:
    path = tmp_path / "items.csv"
    path.write_text("id,name,category,condition,deposit,tags\nA,One,general,Good,0,\nB,Two,general,WORN,0,\n")
    catalog = Catalog()
    assert storage.import_items_csv(path, catalog) == 2
    assert catalog.get("A").condition == "good" and catalog.get("B").condition == "worn"
