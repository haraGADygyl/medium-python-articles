import pytest

from lendshelf.catalog import Catalog
from lendshelf.models import Item


def test_add_and_get(catalog: Catalog) -> None:
    assert catalog.get("T1").name == "Cordless Drill"


def test_duplicate_id_rejected(catalog: Catalog) -> None:
    with pytest.raises(ValueError):
        catalog.add(Item("T1", "Another Drill", "power-tools"))


def test_missing_item(catalog: Catalog) -> None:
    with pytest.raises(LookupError):
        catalog.get("NOPE")


def test_remove(catalog: Catalog) -> None:
    catalog.remove("T5")
    assert [item.item_id for item in catalog.all()] == ["T1", "T2", "T3", "T4"]


def test_search(catalog: Catalog) -> None:
    assert [item.item_id for item in catalog.search("Drill")] == ["T1"]


def test_with_tag_ignores_case(catalog: Catalog) -> None:
    assert [item.item_id for item in catalog.with_tag("garden")] == ["T2"]


def test_by_category(catalog: Catalog) -> None:
    groups = catalog.by_category()
    assert [item.item_id for item in groups["power-tools"]] == ["T1", "T4"]


def test_broken_items_not_lendable(catalog: Catalog) -> None:
    assert "T4" not in [item.item_id for item in catalog.lendable()]
