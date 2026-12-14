"""Regattas: entries, finishes and results."""

from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date

from marina import storage

NOTICE_DAYS = 30
BIG_FLEET = 25
ENTRY_CENTS = 3500

SCHEMA = """
CREATE TABLE IF NOT EXISTS events_regattas (
    id INTEGER PRIMARY KEY, title TEXT, day TEXT, places INTEGER, permit TEXT,
    called_off TEXT);
CREATE TABLE IF NOT EXISTS events_entries (
    regatta_id INTEGER, boat TEXT, member_id INTEGER, sail_number TEXT, handicap INTEGER,
    elapsed_seconds INTEGER, PRIMARY KEY (regatta_id, boat));
"""


class EventError(ValueError):
    """A regatta or entry that has to be refused."""


@dataclass(frozen=True)
class Regatta:
    id: int
    title: str
    day: date
    places: int
    permit: str
    called_off: str | None


@dataclass(frozen=True)
class Entry:
    regatta_id: int
    boat: str
    member_id: int
    sail_number: str
    handicap: int
    elapsed_seconds: int | None


@contextmanager
def _connect():
    """A connection with the regatta tables.

    Side effects: database
    """
    with storage.connect() as db:
        db.executescript(SCHEMA)
        yield db


def announce(title: str, day: date, places: int, today: date, permit: str = "") -> int:
    """Put a regatta on the programme.

    The harbour master has to publish a notice to shipping for more than 25 boats racing, and
    only grants the permit on 30 days' notice. A large fleet is announced that early and with
    its permit number, or not at all.

    Side effects: database
    """
    if places <= 0:
        raise EventError("a regatta has at least one place")

    if places > BIG_FLEET:
        if (day - today).days < NOTICE_DAYS:
            raise EventError(f"more than {BIG_FLEET} boats need {NOTICE_DAYS} days' notice")

        if not permit.strip():
            raise EventError("give the harbour master's permit number")

    with _connect() as db:
        return db.execute("INSERT INTO events_regattas (title, day, places, permit) "
                          "VALUES (?, ?, ?, ?)",
                          (title, day.isoformat(), places, permit)).lastrowid


def regatta(regatta_id: int) -> Regatta:
    """Look up a regatta.

    Side effects: database
    """
    with _connect() as db:
        row = db.execute("SELECT * FROM events_regattas WHERE id = ?",
                         (regatta_id,)).fetchone()

    if row is None:
        raise EventError(f"no regatta {regatta_id}")

    fields = dict(row)
    fields["day"] = date.fromisoformat(fields["day"])

    return Regatta(**fields)


def entries(regatta_id: int) -> list[Entry]:
    """The boats entered, by sail number.

    Side effects: database
    """
    with _connect() as db:
        rows = db.execute("SELECT * FROM events_entries WHERE regatta_id = ? "
                          "ORDER BY sail_number", (regatta_id,))

        return [Entry(**row) for row in rows]


def enter(regatta_id: int, boat: str, sail_number: str, handicap: int, today: date) -> None:
    """Enter a boat and charge the fee to its owner.

    Side effects: database
    """
    race = regatta(regatta_id)
    known = storage.boat(boat)
    field = entries(regatta_id)

    if known is None:
        raise EventError(f"no boat called {boat}")

    if race.called_off or race.day < today:
        raise EventError(f"{race.title} takes no entries")

    if len(field) >= race.places:
        raise EventError(f"{race.title} is full")

    if any(e.boat == boat or e.sail_number == sail_number for e in field):
        raise EventError(f"{boat} or sail {sail_number} is already entered")

    if handicap <= 0:
        raise EventError("the handicap is positive")

    with _connect() as db:
        db.execute("INSERT INTO events_entries VALUES (?, ?, ?, ?, ?, NULL)",
                   (regatta_id, boat, known.member_id, sail_number, handicap))

    storage.add_open_item(known.member_id, ENTRY_CENTS, f"regatta {race.title}", today)


def finish(regatta_id: int, boat: str, elapsed_seconds: int) -> None:
    """Record a boat's time.

    Side effects: database
    """
    if elapsed_seconds <= 0:
        raise EventError("an elapsed time is positive")

    with _connect() as db:
        changed = db.execute("UPDATE events_entries SET elapsed_seconds = ? "
                             "WHERE regatta_id = ? AND boat = ?",
                             (elapsed_seconds, regatta_id, boat)).rowcount

    if not changed:
        raise EventError(f"{boat} is not entered")


def corrected_seconds(elapsed_seconds: int, handicap: int) -> int:
    """Time on handicap; a handicap of 1000 changes nothing.

    The regional sailing association scores its series with fractions of a second dropped, not
    rounded, and has sent back club results that disagreed with its own by one second and
    swapped two places.

    Side effects: none
    Requires: elapsed_seconds > 0 and handicap > 0
    """
    return elapsed_seconds * 1000 // handicap


def results(regatta_id: int) -> list[tuple[str, int]]:
    """(boat, corrected seconds) for finishers, winner first.

    Side effects: database
    """
    finished = [(e.boat, corrected_seconds(e.elapsed_seconds, e.handicap))
                for e in entries(regatta_id) if e.elapsed_seconds]

    return sorted(finished, key=lambda pair: (pair[1], pair[0]))


def call_off(regatta_id: int, reason: str, day: date) -> int:
    """Cancel a regatta and return how many boats were entered.

    Side effects: database
    """
    race = regatta(regatta_id)

    if race.called_off:
        raise EventError(f"{race.title} was already called off")

    with _connect() as db:
        db.execute("UPDATE events_regattas SET called_off = ? WHERE id = ?",
                   (f"{day.isoformat()} {reason}", regatta_id))

    return len(entries(regatta_id))


def programme(today: date) -> list[str]:
    """Coming regattas with the places left.

    Side effects: database
    """
    with _connect() as db:
        ids = [row["id"] for row in db.execute(
            "SELECT id FROM events_regattas WHERE day >= ? AND called_off IS NULL "
            "ORDER BY day, id", (today.isoformat(),))]

    lines = []

    for regatta_id in ids:
        race = regatta(regatta_id)
        left = race.places - len(entries(regatta_id))
        lines.append(f"{race.day} {race.title:<24} {left} places left")

    return lines
