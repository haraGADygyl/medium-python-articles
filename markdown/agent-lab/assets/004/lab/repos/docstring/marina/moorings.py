"""Swinging moorings on buoys outside the harbour wall."""

from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, timedelta

from marina import storage

INSPECTION_DAYS = 365
SEASON_CENTS_PER_METRE = 6500
SWING_MARGIN_CM = 500

SCHEMA = """
CREATE TABLE IF NOT EXISTS moorings_buoys (
    code TEXT PRIMARY KEY, max_length_cm INTEGER, max_tonnes INTEGER, inspected_on TEXT,
    diver TEXT);
CREATE TABLE IF NOT EXISTS moorings_lets (
    id INTEGER PRIMARY KEY, code TEXT, boat TEXT, member_id INTEGER, year INTEGER,
    ended_on TEXT);
"""


class MooringError(ValueError):
    """A buoy that cannot be let."""


@dataclass(frozen=True)
class Buoy:
    code: str
    max_length_cm: int
    max_tonnes: int
    inspected_on: date | None
    diver: str | None


@contextmanager
def _connect():
    """A connection with the mooring tables.

    Side effects: database
    """
    with storage.connect() as db:
        db.executescript(SCHEMA)
        yield db


def add_buoy(code: str, max_length_cm: int, max_tonnes: int) -> None:
    """Register a buoy that has not been inspected yet.

    Side effects: database
    """
    if max_length_cm <= 0 or max_tonnes <= 0:
        raise MooringError("a buoy's limits are positive")

    with _connect() as db:
        db.execute("INSERT INTO moorings_buoys (code, max_length_cm, max_tonnes) "
                   "VALUES (?, ?, ?)", (code, max_length_cm, max_tonnes))


def buoys() -> list[Buoy]:
    """All buoys, by code.

    Side effects: database
    """
    with _connect() as db:
        rows = db.execute("SELECT * FROM moorings_buoys ORDER BY code").fetchall()

    return [Buoy(row["code"], row["max_length_cm"], row["max_tonnes"],
                 date.fromisoformat(row["inspected_on"]) if row["inspected_on"] else None,
                 row["diver"]) for row in rows]


def buoy(code: str) -> Buoy:
    """Look up a buoy.

    Side effects: database
    """
    found = next((b for b in buoys() if b.code == code), None)

    if found is None:
        raise MooringError(f"no buoy {code}")

    return found


def inspected(code: str, diver: str, day: date) -> None:
    """Record a diver's inspection of the ground chain.

    Side effects: database
    """
    buoy(code)

    if not diver.strip():
        raise MooringError("name the diver")

    with _connect() as db:
        db.execute("UPDATE moorings_buoys SET inspected_on = ?, diver = ? WHERE code = ?",
                   (day.isoformat(), diver, code))


def sound(buoy: Buoy, day: date) -> bool:
    """Whether a buoy's inspection still holds on a day.

    The insurer covers a boat breaking loose only if a diver checked the ground chain within the
    last 365 days; a shackle worn through cost a yacht on the rocks. A buoy without such a check
    is treated as unfit.

    Side effects: none
    """
    if buoy.inspected_on is None:
        return False

    return timedelta(0) <= day - buoy.inspected_on <= timedelta(days=INSPECTION_DAYS)


def let_in(year: int) -> dict[str, str]:
    """Buoys let for a season: code to boat.

    Side effects: database
    """
    with _connect() as db:
        rows = db.execute("SELECT code, boat FROM moorings_lets "
                          "WHERE year = ? AND ended_on IS NULL", (year,))

        return {row["code"]: row["boat"] for row in rows}


def let(code: str, boat: str, tonnes: int, day: date) -> int:
    """Let a buoy for the season and return the fee in cents.

    Each sinker was sized for a certain boat. A heavier or longer one drags it across the
    protected seagrass in a blow, which the environment agency fines by the square metre, so a
    buoy only takes a boat within both its limits.

    Side effects: database
    """
    mooring = buoy(code)
    known = storage.boat(boat)

    if known is None:
        raise MooringError(f"no boat called {boat}")

    if not sound(mooring, day):
        raise MooringError(f"buoy {code} has no current inspection")

    if known.length_cm > mooring.max_length_cm or tonnes > mooring.max_tonnes:
        raise MooringError(f"{boat} is too big for buoy {code}")

    if code in let_in(day.year) or boat in let_in(day.year).values():
        raise MooringError(f"buoy {code} or {boat} is already taken for {day.year}")

    cents = -(-known.length_cm // 100) * SEASON_CENTS_PER_METRE

    with _connect() as db:
        db.execute("INSERT INTO moorings_lets (code, boat, member_id, year) "
                   "VALUES (?, ?, ?, ?)", (code, boat, known.member_id, day.year))

    storage.add_open_item(known.member_id, cents, f"mooring {code} {day.year}", day)

    return cents


def give_up(code: str, day: date) -> None:
    """End this season's let of a buoy.

    Side effects: database
    """
    with _connect() as db:
        changed = db.execute("UPDATE moorings_lets SET ended_on = ? "
                             "WHERE code = ? AND year = ? AND ended_on IS NULL",
                             (day.isoformat(), code, day.year)).rowcount

    if not changed:
        raise MooringError(f"buoy {code} is not let")


def swing_radius_cm(boat_length_cm: int, chain_cm: int) -> int:
    """How far from the sinker a moored boat can reach.

    Side effects: none
    Requires: boat_length_cm > 0 and chain_cm >= 0
    """
    return boat_length_cm + chain_cm + SWING_MARGIN_CM


def due_for_inspection(day: date) -> list[str]:
    """Buoys a diver has to look at.

    Side effects: database
    """
    return [b.code for b in buoys() if not sound(b, day)]
