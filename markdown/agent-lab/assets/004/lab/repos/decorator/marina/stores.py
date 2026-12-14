"""Chandlery stock: what is on the shelves, what sells and what to reorder."""

from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date

from pact import effects, ensures, intent, requires

from marina import storage

SCHEMA = """
CREATE TABLE IF NOT EXISTS stores_items (
    sku TEXT PRIMARY KEY, title TEXT, price_cents INTEGER, case_size INTEGER,
    reorder_level INTEGER);
CREATE TABLE IF NOT EXISTS stores_batches (
    id INTEGER PRIMARY KEY, sku TEXT, quantity INTEGER, received_on TEXT, expires_on TEXT);
CREATE TABLE IF NOT EXISTS stores_sales (
    id INTEGER PRIMARY KEY, sku TEXT, batch_id INTEGER, quantity INTEGER, cents INTEGER,
    day TEXT);
"""


class StoresError(ValueError):
    """A sale or delivery the shop cannot take."""


@dataclass(frozen=True)
class Item:
    sku: str
    title: str
    price_cents: int
    case_size: int
    reorder_level: int


@dataclass(frozen=True)
class Batch:
    id: int
    sku: str
    quantity: int
    expires_on: date | None


@contextmanager
@effects("database")
def _connect():
    """A connection with the shop's tables."""
    with storage.connect() as db:
        db.executescript(SCHEMA)
        yield db


@effects("database")
def add_item(item: Item) -> None:
    """Put an article on the shop's list."""
    if item.price_cents <= 0 or item.case_size <= 0 or item.reorder_level < 0:
        raise StoresError("price and case size are positive, the reorder level is not negative")

    with _connect() as db:
        db.execute("INSERT OR REPLACE INTO stores_items VALUES (?, ?, ?, ?, ?)",
                   (item.sku, item.title, item.price_cents, item.case_size, item.reorder_level))


@effects("database")
def items() -> list[Item]:
    """All articles, by number."""
    with _connect() as db:
        return [Item(**row) for row in db.execute("SELECT * FROM stores_items ORDER BY sku")]


@effects("database")
def item(sku: str) -> Item:
    """Look up an article."""
    found = next((i for i in items() if i.sku == sku), None)

    if found is None:
        raise StoresError(f"no article {sku}")

    return found


@effects("database")
def receive(sku: str, quantity: int, day: date, expires_on: date | None = None) -> None:
    """Put a delivery on the shelf."""
    item(sku)

    if quantity <= 0:
        raise StoresError("a delivery has a positive quantity")

    expiry = expires_on.isoformat() if expires_on else None

    with _connect() as db:
        db.execute("INSERT INTO stores_batches (sku, quantity, received_on, expires_on) "
                   "VALUES (?, ?, ?, ?)", (sku, quantity, day.isoformat(), expiry))


@intent(
    "Selling a distress flare or lifejacket cartridge past its date is an offence under the "
    "pyrotechnics rules, and a skipper may rely on it at sea. Out-of-date stock is not "
    "offered for sale, even when it is all there is."
)
@effects("database")
@ensures(lambda day, result: all(b.expires_on is None or b.expires_on >= day for b in result))
def sellable_batches(sku: str, day: date) -> list[Batch]:
    """Batches that may be sold on a day, the one expiring first at the front."""
    with _connect() as db:
        rows = db.execute("SELECT * FROM stores_batches WHERE sku = ? AND quantity > 0 "
                          "AND (expires_on IS NULL OR expires_on >= ?) "
                          "ORDER BY expires_on IS NULL, expires_on, id",
                          (sku, day.isoformat())).fetchall()

    return [Batch(row["id"], row["sku"], row["quantity"],
                  date.fromisoformat(row["expires_on"]) if row["expires_on"] else None)
            for row in rows]


@effects("database")
@ensures(lambda result: result >= 0)
def on_hand(sku: str, day: date) -> int:
    """Pieces that can be sold on a day."""
    return sum(batch.quantity for batch in sellable_batches(sku, day))


@effects("database")
def sell(sku: str, quantity: int, day: date) -> int:
    """Sell from the oldest dates first and return the cents to collect."""
    article = item(sku)

    if quantity <= 0:
        raise StoresError("sell at least one")

    if quantity > on_hand(sku, day):
        raise StoresError(f"only {on_hand(sku, day)} of {sku} to sell")

    batches = sellable_batches(sku, day)
    left = quantity

    with _connect() as db:
        for batch in batches:
            taken = min(left, batch.quantity)

            if not taken:
                break

            db.execute("UPDATE stores_batches SET quantity = quantity - ? WHERE id = ?",
                       (taken, batch.id))
            db.execute("INSERT INTO stores_sales (sku, batch_id, quantity, cents, day) "
                       "VALUES (?, ?, ?, ?, ?)",
                       (sku, batch.id, taken, taken * article.price_cents, day.isoformat()))
            left -= taken

    return quantity * article.price_cents


@intent(
    "The chandlery's wholesaler ships sealed cases only and charges a repacking fee larger "
    "than the goods for a split one. An order is always a whole number of cases."
)
@effects()
@requires(lambda case_size: case_size > 0)
@ensures(lambda case_size, result: result % case_size == 0)
@ensures(lambda short, result: result >= short)
def order_quantity(short: int, case_size: int) -> int:
    """Pieces to order to cover a shortfall."""
    return -(-max(short, 0) // case_size) * case_size


@effects("database")
def reorder_list(day: date) -> list[tuple[str, int]]:
    """Articles at or under their reorder level: (article, pieces to order)."""
    wanted = []

    for article in items():
        left = on_hand(article.sku, day)

        if left <= article.reorder_level:
            short = article.reorder_level + 1 - left
            wanted.append((article.sku, order_quantity(short, article.case_size)))

    return wanted
