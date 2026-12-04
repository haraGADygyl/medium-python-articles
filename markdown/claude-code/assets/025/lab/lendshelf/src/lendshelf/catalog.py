"""The catalog of items the library owns."""

from lendshelf.models import Condition, Item


class Catalog:
    """Items keyed by id."""

    def __init__(self) -> None:
        self._items: dict[str, Item] = {}

    def add(self, item: Item) -> None:
        if item.item_id in self._items:
            raise ValueError(f"duplicate item id: {item.item_id}")

        self._items[item.item_id] = item

    def get(self, item_id: str) -> Item:
        try:
            return self._items[item_id]
        except KeyError:
            raise LookupError(f"no item with id {item_id}") from None

    def remove(self, item_id: str) -> Item:
        item = self.get(item_id)
        del self._items[item_id]

        return item

    def all(self) -> list[Item]:
        return sorted(self._items.values(), key=lambda item: item.item_id)

    def search(self, text: str) -> list[Item]:
        return [item for item in self.all() if text in item.name]

    def with_tag(self, tag: str) -> list[Item]:
        wanted = tag.lower()

        return [item for item in self.all() if wanted in (t.lower() for t in item.tags)]

    def by_category(self) -> dict[str, list[Item]]:
        groups: dict[str, list[Item]] = {}
        for item in self.all():
            groups.setdefault(item.category, []).append(item)

        return groups

    def lendable(self) -> list[Item]:
        """Items in a state we can lend. Broken items stay on the shelf."""
        return [
            item for item in self.all() if item.condition not in (Condition.BROKEN, Condition.WORN)
        ]
