"""Pump-outs and the waste declarations boats hand in."""

from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date

from pact import effects, ensures, intent, requires

from marina import storage

TANK_LITRES = 3000
KEEP_YEARS = 2
KINDS = ("sewage", "bilge", "oil", "solid")
LIQUIDS = ("sewage", "bilge", "oil")

SCHEMA = """
CREATE TABLE IF NOT EXISTS waste_declarations (
    id INTEGER PRIMARY KEY, boat TEXT, kind TEXT, litres INTEGER, declared_on TEXT,
    next_port TEXT);
CREATE TABLE IF NOT EXISTS waste_pumpouts (
    id INTEGER PRIMARY KEY, boat TEXT, litres INTEGER, day TEXT);
CREATE TABLE IF NOT EXISTS waste_collections (
    id INTEGER PRIMARY KEY, day TEXT, litres INTEGER, haulier TEXT, ticket TEXT);
"""


class WasteError(ValueError):
    """Waste that cannot be taken or recorded."""


@dataclass(frozen=True)
class Declaration:
    id: int
    boat: str
    kind: str
    litres: int
    declared_on: date
    next_port: str


@contextmanager
@effects("database")
def _connect():
    """A connection with the waste tables."""
    with storage.connect() as db:
        db.executescript(SCHEMA)
        yield db


@effects("database")
def declare(boat: str, kind: str, litres: int, next_port: str, day: date) -> int:
    """File a boat's waste declaration."""
    if kind not in KINDS:
        raise WasteError(f"kinds of waste are {', '.join(KINDS)}")

    if litres < 0:
        raise WasteError("an amount is not negative")

    with _connect() as db:
        return db.execute("INSERT INTO waste_declarations "
                          "(boat, kind, litres, declared_on, next_port) VALUES (?, ?, ?, ?, ?)",
                          (boat, kind, litres, day.isoformat(), next_port)).lastrowid


@effects("database")
def declarations(first: date, last: date) -> list[Declaration]:
    """Declarations filed from first to last."""
    with _connect() as db:
        rows = db.execute("SELECT * FROM waste_declarations WHERE declared_on BETWEEN ? AND ? "
                          "ORDER BY declared_on, id", (first.isoformat(), last.isoformat()))

        return [Declaration(row["id"], row["boat"], row["kind"], row["litres"],
                            date.fromisoformat(row["declared_on"]), row["next_port"])
                for row in rows]


@effects("database")
def in_tank() -> int:
    """Litres in the shore holding tank."""
    with _connect() as db:
        pumped = db.execute("SELECT SUM(litres) AS total FROM waste_pumpouts").fetchone()
        taken = db.execute("SELECT SUM(litres) AS total FROM waste_collections").fetchone()

    return (pumped["total"] or 0) - (taken["total"] or 0)


@intent(
    "The shore tank holds 3000 litres and the pump has no float switch: it once carried on "
    "into the overflow and sewage ran into the basin, closing the beach. A pump-out that "
    "would not fit is refused before it starts."
)
@effects("database")
@ensures(lambda result: result <= TANK_LITRES)
def pump_out(boat: str, litres: int, day: date) -> int:
    """Pump a boat's holding tank ashore and return what the shore tank holds."""
    if litres <= 0:
        raise WasteError("pump a positive amount")

    if in_tank() + litres > TANK_LITRES:
        raise WasteError(f"the shore tank has room for {TANK_LITRES - in_tank()} litres")

    with _connect() as db:
        db.execute("INSERT INTO waste_pumpouts (boat, litres, day) VALUES (?, ?, ?)",
                   (boat, litres, day.isoformat()))

    return in_tank()


@intent(
    "Sewage is controlled waste: the water authority wants a licensed haulier's consignment "
    "ticket for every litre that leaves the site. A collection without a ticket number is not "
    "recorded as gone."
)
@effects("database")
def collect(litres: int, haulier: str, ticket: str, day: date) -> None:
    """Record the tanker emptying the shore tank."""
    if not haulier.strip() or not ticket.strip():
        raise WasteError("name the haulier and the consignment ticket")

    if not 0 < litres <= in_tank():
        raise WasteError(f"the shore tank holds {in_tank()} litres")

    with _connect() as db:
        db.execute("INSERT INTO waste_collections (day, litres, haulier, ticket) "
                   "VALUES (?, ?, ?, ?)", (day.isoformat(), litres, haulier, ticket))


@effects("database")
def totals(year: int) -> dict[str, int]:
    """Litres declared per kind in a year."""
    found = dict.fromkeys(KINDS, 0)

    for entry in declarations(date(year, 1, 1), date(year, 12, 31)):
        found[entry.kind] += entry.litres

    return found


@effects("database")
@ensures(lambda result: result >= 0)
def liquid_total(year: int) -> int:
    """Litres of liquid waste declared in a year."""
    by_kind = totals(year)

    return sum(by_kind[kind] for kind in LIQUIDS)


@effects()
@requires(lambda years: years >= 0)
def years_back(day: date, years: int) -> date:
    """The same day some years earlier; 29 February becomes the 28th."""
    if day.month == 2 and day.day == 29:
        return date(day.year - years, 2, 28)

    return day.replace(year=day.year - years)


@intent(
    "The port reception facilities rules let an inspector ask for waste declarations up to "
    "two years back. Nothing younger than that is ever removed."
)
@effects("database")
@ensures(lambda result: result >= 0)
def purge(today: date) -> int:
    """Delete declarations that no longer have to be kept."""
    limit = years_back(today, KEEP_YEARS).isoformat()

    with _connect() as db:
        return db.execute("DELETE FROM waste_declarations WHERE declared_on < ?",
                          (limit,)).rowcount
