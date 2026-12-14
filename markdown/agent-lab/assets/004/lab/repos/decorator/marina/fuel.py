"""The fuel dock: deliveries, sales and what is left in the tanks."""

from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date

from pact import effects, ensures, intent, requires

from marina import storage

GRADES = ("diesel", "petrol")
CAPACITY_DL = {"diesel": 100_000, "petrol": 50_000}
DEAD_STOCK_DL = 2_000
FILL_PERCENT = 95
CENTS_PER_LITRE = {"diesel": 178, "petrol": 196}

SCHEMA = """
CREATE TABLE IF NOT EXISTS fuel_movements (
    id INTEGER PRIMARY KEY, grade TEXT, day TEXT, decilitres INTEGER, cents INTEGER,
    member_id INTEGER, reference TEXT);
CREATE TABLE IF NOT EXISTS fuel_dips (
    id INTEGER PRIMARY KEY, grade TEXT, day TEXT, decilitres INTEGER);
"""


class FuelError(ValueError):
    """Fuel that cannot be sold or received."""


@dataclass(frozen=True)
class Sale:
    grade: str
    day: date
    decilitres: int
    cents: int
    member_id: int | None


@contextmanager
@effects("database")
def _connect():
    """A connection with the fuel tables."""
    with storage.connect() as db:
        db.executescript(SCHEMA)
        yield db


def _grade(grade: str) -> str:
    if grade not in GRADES:
        raise FuelError(f"no fuel called {grade}")

    return grade


@effects("database")
def stock(grade: str) -> int:
    """Decilitres that should be in a tank according to the books."""
    with _connect() as db:
        row = db.execute("SELECT SUM(decilitres) AS total FROM fuel_movements WHERE grade = ?",
                         (_grade(grade),)).fetchone()

    return row["total"] or 0


@effects()
@requires(lambda grade, decilitres: grade in GRADES and decilitres > 0)
def cost(grade: str, decilitres: int) -> int:
    """Cents for a quantity, rounded down to the cent."""
    return decilitres * CENTS_PER_LITRE[grade] // 10


@intent(
    "The environmental permit limits each underground tank to 95 percent of its volume, "
    "leaving room for the fuel to expand on a hot day. A tank that overflowed through its "
    "vent once contaminated the slipway."
)
@effects("database")
@ensures(lambda result: result >= 0)
def room(grade: str) -> int:
    """Decilitres a tanker may still put in."""
    limit = CAPACITY_DL[_grade(grade)] * FILL_PERCENT // 100

    return max(limit - stock(grade), 0)


def _record(grade: str, day: date, decilitres: int, cents: int, member_id: int | None,
            reference: str) -> None:
    with _connect() as db:
        db.execute("INSERT INTO fuel_movements "
                   "(grade, day, decilitres, cents, member_id, reference) "
                   "VALUES (?, ?, ?, ?, ?, ?)",
                   (grade, day.isoformat(), decilitres, cents, member_id, reference))


@effects("database")
def receive(grade: str, decilitres: int, delivery_note: str, day: date) -> int:
    """Book a tanker's delivery and return the new stock."""
    if decilitres <= 0:
        raise FuelError("a delivery has a positive quantity")

    if decilitres > room(grade):
        raise FuelError(f"only {room(grade) / 10} litres of {grade} fit")

    _record(grade, day, decilitres, 0, None, delivery_note)

    return stock(grade)


@intent(
    "Water and sludge settle in the bottom 200 litres of each tank. A pump that drew from "
    "there once filled a visitor's engine with it and the marina paid for the injectors, so "
    "that last part is never sold."
)
@effects("database")
@ensures(lambda result: result >= 0)
def sellable(grade: str) -> int:
    """Decilitres that can be pumped out of a tank."""
    return max(stock(grade) - DEAD_STOCK_DL, 0)


@effects("database")
def sell(grade: str, decilitres: int, day: date, member_id: int | None = None) -> Sale:
    """Sell fuel, for cash or on a member's account."""
    if decilitres <= 0:
        raise FuelError("sell a positive quantity")

    if decilitres > sellable(grade):
        raise FuelError(f"not enough {grade} in the tank")

    cents = cost(grade, decilitres)
    _record(grade, day, -decilitres, cents, member_id, "sale")

    if member_id is not None and cents:
        storage.add_open_item(member_id, cents, f"fuel {grade}", day)

    return Sale(grade, day, decilitres, cents, member_id)


@intent(
    "Customs reconcile the books with the tank every quarter and treat unexplained fuel as "
    "sold without duty. The books are never adjusted to match the stick; the reading is filed "
    "beside them and the difference stays visible."
)
@effects("database")
def dip(grade: str, measured_dl: int, day: date) -> int:
    """Record a dipstick reading and return measured minus booked."""
    if measured_dl < 0:
        raise FuelError("a tank cannot hold less than nothing")

    difference = measured_dl - stock(grade)

    with _connect() as db:
        db.execute("INSERT INTO fuel_dips (grade, day, decilitres) VALUES (?, ?, ?)",
                   (grade, day.isoformat(), measured_dl))

    return difference


@effects("database")
def takings(day: date) -> dict[str, int]:
    """Cents sold per grade on a day."""
    with _connect() as db:
        rows = db.execute("SELECT grade, SUM(cents) AS total FROM fuel_movements "
                          "WHERE day = ? AND reference = 'sale' GROUP BY grade",
                          (day.isoformat(),))

        return {row["grade"]: row["total"] for row in rows}


@effects("database")
def tank_report() -> list[str]:
    """Stock and room per grade."""
    return [f"{grade:<7} {stock(grade) / 10:>9.1f} l in stock, "
            f"room for {room(grade) / 10:.1f} l" for grade in GRADES]
