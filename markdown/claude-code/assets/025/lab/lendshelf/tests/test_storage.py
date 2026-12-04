from datetime import date
from pathlib import Path

from lendshelf import storage
from lendshelf.catalog import Catalog
from lendshelf.loans import LoanBook
from lendshelf.members import MemberRegistry


def test_round_trip(
    tmp_path: Path, catalog: Catalog, members: MemberRegistry, book: LoanBook
) -> None:
    book.checkout("T1", "M1", date(2026, 3, 2))
    path = tmp_path / "shelf.json"
    storage.save(path, catalog, members, book)
    loaded_catalog, loaded_members, loaded_book = storage.load(path)
    assert [i.item_id for i in loaded_catalog.all()] == ["T1", "T2", "T3", "T4", "T5"]
    assert loaded_members.get("M2").tier == "plus"
    assert loaded_book.get("L0001").due == date(2026, 3, 9)


def test_import_csv(tmp_path: Path) -> None:
    path = tmp_path / "items.csv"
    path.write_text(
        "id,name,category,condition,deposit,tags\n"
        "G1,Leaf Blower,garden,good,20,outdoor;loud\n"
        "K1,Pasta Maker,kitchen,,0,\n"
    )
    catalog = Catalog()
    assert storage.import_items_csv(path, catalog) == 2
    assert catalog.get("G1").deposit_cents == 2000
    assert catalog.get("G1").tags == ["outdoor", "loud"]
    assert catalog.get("K1").condition == "good"
