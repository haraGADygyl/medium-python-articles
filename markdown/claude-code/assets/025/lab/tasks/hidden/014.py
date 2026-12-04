from datetime import date
from pathlib import Path

import pytest

from lendshelf import storage
from lendshelf.catalog import Catalog


def test_exact_cents(tmp_path: Path) -> None:
    path = tmp_path / "items.csv"
    path.write_text(
        "id,name,category,condition,deposit,tags\n"
        "A,One,general,good,0.29,\nB,Two,general,good,19.99,\nC,Three,general,good,1.10,\n"
    )
    catalog = Catalog()
    storage.import_items_csv(path, catalog)
    assert [catalog.get(x).deposit_cents for x in "ABC"] == [29, 1999, 110]
