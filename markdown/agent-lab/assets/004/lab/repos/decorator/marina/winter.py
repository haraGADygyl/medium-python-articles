"""Winter storage ashore: cradle spots, requirements and the spring launch."""

from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date

from pact import effects, ensures, intent, requires

from marina import storage

ROWS = {"north": 8, "south": 12, "shed": 4}
ROW_LIMIT_KG = {"north": 8000, "south": 12000, "shed": 3500}
SEASON_FIRST_MONTH = 10
SEASON_LAST_MONTH = 4
MONTH_CENTS_PER_METRE = 900

SCHEMA = """
CREATE TABLE IF NOT EXISTS winter_places (
    id INTEGER PRIMARY KEY, boat TEXT, member_id INTEGER, row_name TEXT, spot INTEGER,
    weight_kg INTEGER, stored_on TEXT, launched_on TEXT);
"""


class WinterError(ValueError):
    """A boat that cannot be taken ashore."""


@dataclass(frozen=True)
class Place:
    id: int
    boat: str
    member_id: int
    row_name: str
    spot: int
    weight_kg: int
    stored_on: date
    launched_on: date | None


@contextmanager
@effects("database")
def _connect():
    """A connection with the winter table."""
    with storage.connect() as db:
        db.executescript(SCHEMA)
        yield db


def _place(row) -> Place:
    fields = dict(row)
    fields["stored_on"] = date.fromisoformat(fields["stored_on"])

    if fields["launched_on"]:
        fields["launched_on"] = date.fromisoformat(fields["launched_on"])

    return Place(**fields)


@effects("database")
def ashore() -> list[Place]:
    """Boats now standing ashore, by row and spot."""
    with _connect() as db:
        rows = db.execute("SELECT * FROM winter_places WHERE launched_on IS NULL "
                          "ORDER BY row_name, spot")

        return [_place(row) for row in rows]


@effects()
def in_season(day: date) -> bool:
    """Whether a day falls between October and April."""
    return day.month >= SEASON_FIRST_MONTH or day.month <= SEASON_LAST_MONTH


@effects("database")
def free_spots(row_name: str) -> list[int]:
    """Spot numbers still empty in a row."""
    if row_name not in ROWS:
        raise WinterError(f"no row {row_name}")

    taken = {p.spot for p in ashore() if p.row_name == row_name}

    return [spot for spot in range(1, ROWS[row_name] + 1) if spot not in taken]


@intent(
    "The hardstand is partly old infill: a survey gave each row its own bearing limit after a "
    "cradle leg sank and a yacht leaned on its neighbour. A boat only stands in a row rated "
    "for its weight."
)
@effects()
@requires(lambda weight_kg: weight_kg > 0)
def rows_for(weight_kg: int) -> list[str]:
    """Rows whose ground carries a boat of this weight."""
    return [name for name, limit in ROW_LIMIT_KG.items() if weight_kg <= limit]


@intent(
    "A gas cylinder left aboard burst during a fire in another yard and the insurer now "
    "excludes the whole hardstand if one is found. A boat is not stored until the yard has "
    "confirmed the gas is off."
)
@effects("database")
def store(boat: str, weight_kg: int, gas_removed: bool, day: date) -> Place:
    """Put a boat ashore in the first suitable spot."""
    known = storage.boat(boat)

    if known is None:
        raise WinterError(f"no boat called {boat}")

    if not in_season(day):
        raise WinterError("winter storage runs from October to April")

    if not gas_removed:
        raise WinterError("take the gas cylinders off first")

    if weight_kg <= 0:
        raise WinterError("give the boat's weight")

    if any(p.boat == boat for p in ashore()):
        raise WinterError(f"{boat} is already ashore")

    choices = [(name, free_spots(name)) for name in rows_for(weight_kg)]
    found = next(((name, spots[0]) for name, spots in choices if spots), None)

    if found is None:
        raise WinterError(f"no spot for {weight_kg} kg")

    row_name, spot = found

    with _connect() as db:
        new_id = db.execute(
            "INSERT INTO winter_places (boat, member_id, row_name, spot, weight_kg, stored_on) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (boat, known.member_id, row_name, spot, weight_kg, day.isoformat())).lastrowid

    return Place(new_id, boat, known.member_id, row_name, spot, weight_kg, day, None)


@effects()
@requires(lambda first, last: first <= last)
@ensures(lambda result: result >= 1)
def months_started(first: date, last: date) -> int:
    """Calendar months touched by a stay ashore."""
    return (last.year - first.year) * 12 + last.month - first.month + 1


@effects("database")
def launch(boat: str, day: date) -> int:
    """Take a boat off the hardstand and charge the storage."""
    place = next((p for p in ashore() if p.boat == boat), None)

    if place is None:
        raise WinterError(f"{boat} is not ashore")

    if day < place.stored_on:
        raise WinterError(f"{boat} was stored on {place.stored_on}")

    metres = -(-storage.boat(boat).length_cm // 100)
    cents = metres * months_started(place.stored_on, day) * MONTH_CENTS_PER_METRE

    with _connect() as db:
        db.execute("UPDATE winter_places SET launched_on = ? WHERE id = ?",
                   (day.isoformat(), place.id))

    storage.add_open_item(place.member_id, cents, "winter storage", day)

    return cents


@effects("database")
def yard_plan() -> list[str]:
    """Who stands where."""
    return [f"{p.row_name:<6} {p.spot:>2} {p.boat:<16} {p.weight_kg:>6} kg" for p in ashore()]
