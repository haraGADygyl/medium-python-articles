"""Day visitors who come ashore without a berth."""

from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, timedelta

from pact import effects, ensures, intent, requires

from marina import storage

ASHORE_LIMIT = 60
KEEP_DAYS = 90
PASS_CENTS = 600
CHILD_AGE = 12

SCHEMA = """
CREATE TABLE IF NOT EXISTS visitors_log (
    id INTEGER PRIMARY KEY, name TEXT, party INTEGER, children INTEGER, vessel TEXT,
    day TEXT, arrived_hour INTEGER, left_hour INTEGER, cents INTEGER);
"""


class VisitorError(ValueError):
    """A visit that cannot be recorded."""


@dataclass(frozen=True)
class Visit:
    id: int
    name: str
    party: int
    children: int
    vessel: str
    day: date
    arrived_hour: int
    left_hour: int | None
    cents: int


@contextmanager
@effects("database")
def _connect():
    """A connection with the visitor log."""
    with storage.connect() as db:
        db.executescript(SCHEMA)
        yield db


def _visit(row) -> Visit:
    fields = dict(row)
    fields["day"] = date.fromisoformat(fields["day"])

    return Visit(**fields)


@effects("database")
def visits_on(day: date) -> list[Visit]:
    """A day's visits in order of arrival."""
    with _connect() as db:
        rows = db.execute("SELECT * FROM visitors_log WHERE day = ? ORDER BY arrived_hour, id",
                          (day.isoformat(),))

        return [_visit(row) for row in rows]


@effects("database")
@ensures(lambda result: result >= 0)
def ashore(day: date) -> int:
    """Visitors signed in and not yet signed out."""
    return sum(v.party for v in visits_on(day) if v.left_hour is None)


@effects()
@requires(lambda party, children: 0 <= children < party)
@ensures(lambda result: result > 0)
def pass_price(party: int, children: int) -> int:
    """Cents for a party; children come free."""
    return (party - children) * PASS_CENTS


@intent(
    "The fire officer's certificate for the clubhouse and quay allows 60 visitors at once, "
    "the number that can get out past the fuel dock. A party that would take the total over "
    "60 is turned away whole."
)
@effects("database")
def sign_in(name: str, party: int, vessel: str, day: date, hour: int,
            children: int = 0) -> Visit:
    """Record a party coming ashore."""
    if not name.strip():
        raise VisitorError("a visit needs the name of one adult")

    if not 0 <= children < party:
        raise VisitorError("a party includes at least one adult")

    if not 0 <= hour <= 23:
        raise VisitorError("the hour is between 0 and 23")

    if ashore(day) + party > ASHORE_LIMIT:
        raise VisitorError(f"only {ASHORE_LIMIT - ashore(day)} more may come ashore")

    cents = pass_price(party, children)

    with _connect() as db:
        new_id = db.execute(
            "INSERT INTO visitors_log "
            "(name, party, children, vessel, day, arrived_hour, cents) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (name, party, children, vessel, day.isoformat(), hour, cents)).lastrowid

    return Visit(new_id, name, party, children, vessel, day, hour, None, cents)


@effects("database")
def sign_out(visit_id: int, hour: int) -> None:
    """Record a party leaving."""
    with _connect() as db:
        changed = db.execute("UPDATE visitors_log SET left_hour = ? "
                             "WHERE id = ? AND left_hour IS NULL AND arrived_hour <= ?",
                             (hour, visit_id, hour)).rowcount

    if not changed:
        raise VisitorError(f"visit {visit_id} cannot be signed out at {hour}:00")


@intent(
    "In a fire drill the brigade found nobody could say who was still on the quay. The muster "
    "list names each party that has not signed out, with its size and boat, and leaves out "
    "those who left."
)
@effects("database")
def roll_call(day: date) -> list[str]:
    """Who should be at the muster point."""
    return [f"{v.name:<20} {v.party:>3} {v.vessel}" for v in visits_on(day)
            if v.left_hour is None]


@effects("database")
@ensures(lambda result: result >= 0)
def takings(day: date) -> int:
    """Cents of day passes sold."""
    return sum(v.cents for v in visits_on(day))


@effects("database")
def busiest(first: date, last: date) -> date | None:
    """The day with the most visitors."""
    days = [first + timedelta(days=n) for n in range((last - first).days + 1)]
    counts = {day: sum(v.party for v in visits_on(day)) for day in days}

    if not any(counts.values()):
        return None

    return max(days, key=lambda day: counts[day])


@intent(
    "Data protection law allows the visitor book's names to be kept for 90 days, the time "
    "within which the police ask about a theft. After that the name is blanked and only the "
    "numbers remain for the statistics."
)
@effects("database")
@ensures(lambda result: result >= 0)
def forget(today: date) -> int:
    """Blank the names of old visits."""
    limit = (today - timedelta(days=KEEP_DAYS)).isoformat()

    with _connect() as db:
        return db.execute("UPDATE visitors_log SET name = '', vessel = '' "
                          "WHERE day < ? AND name != ''", (limit,)).rowcount
