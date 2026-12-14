"""The incident log: what happened, who was told and what was added later."""

from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date

from marina import storage

KINDS = ("injury", "damage", "fire", "pollution", "theft", "near miss")
INSURER_KINDS = ("injury", "damage", "fire")
INSURER_DAYS = 2
MINIMUM_WORDS = 3

SCHEMA = """
CREATE TABLE IF NOT EXISTS incidents_log (
    id INTEGER PRIMARY KEY, kind TEXT, happened_on TEXT, place TEXT, account TEXT,
    reported_by TEXT, insurer_told_on TEXT, authority_told_on TEXT);
CREATE TABLE IF NOT EXISTS incidents_additions (
    id INTEGER PRIMARY KEY, incident_id INTEGER, added_on TEXT, author TEXT, note TEXT);
"""


class IncidentError(ValueError):
    """An entry the log cannot take."""


@dataclass(frozen=True)
class Incident:
    id: int
    kind: str
    happened_on: date
    place: str
    account: str
    reported_by: str
    insurer_told_on: date | None
    authority_told_on: date | None


@contextmanager
def _connect():
    """A connection with the incident tables.

    Side effects: database
    """
    with storage.connect() as db:
        db.executescript(SCHEMA)
        yield db


def _incident(row) -> Incident:
    fields = dict(row)

    for key in ("happened_on", "insurer_told_on", "authority_told_on"):
        fields[key] = date.fromisoformat(fields[key]) if fields[key] else None

    return Incident(**fields)


def log() -> list[Incident]:
    """Every entry, oldest first.

    Side effects: database
    """
    with _connect() as db:
        return [_incident(row) for row in db.execute("SELECT * FROM incidents_log ORDER BY id")]


def entry(incident_id: int) -> Incident:
    """Look up an entry.

    Side effects: database
    """
    found = next((i for i in log() if i.id == incident_id), None)

    if found is None:
        raise IncidentError(f"no incident {incident_id}")

    return found


def record(kind: str, place: str, account: str, reported_by: str, day: date) -> int:
    """Write an incident into the log.

    Side effects: database
    """
    if kind not in KINDS:
        raise IncidentError(f"kinds are {', '.join(KINDS)}")

    if len(account.split()) < MINIMUM_WORDS:
        raise IncidentError("describe what happened")

    with _connect() as db:
        return db.execute("INSERT INTO incidents_log "
                          "(kind, happened_on, place, account, reported_by) "
                          "VALUES (?, ?, ?, ?, ?)",
                          (kind, day.isoformat(), place, account, reported_by)).lastrowid


def add(incident_id: int, author: str, note: str, day: date) -> None:
    """Add to an entry.

    A court gave the marina's log no weight after an entry had been rewritten following a
    solicitor's letter. What was first written stays as it was; anything learnt later is a
    dated, signed addition.

    Side effects: database
    """
    entry(incident_id)

    if not author.strip() or not note.strip():
        raise IncidentError("an addition is signed and says something")

    with _connect() as db:
        db.execute("INSERT INTO incidents_additions (incident_id, added_on, author, note) "
                   "VALUES (?, ?, ?, ?)", (incident_id, day.isoformat(), author, note))


def additions(incident_id: int) -> list[tuple[date, str, str]]:
    """What was added to an entry: (day, author, note).

    Side effects: database
    """
    with _connect() as db:
        rows = db.execute("SELECT * FROM incidents_additions WHERE incident_id = ? "
                          "ORDER BY id", (incident_id,))

        return [(date.fromisoformat(row["added_on"]), row["author"], row["note"])
                for row in rows]


def _tell(incident_id: int, column: str, day: date) -> None:
    found = entry(incident_id)

    if day < found.happened_on:
        raise IncidentError("nobody is told before it happens")

    with _connect() as db:
        db.execute(f"UPDATE incidents_log SET {column} = ? WHERE id = ? AND {column} IS NULL",
                   (day.isoformat(), incident_id))


def told_insurer(incident_id: int, day: date) -> None:
    """Note the day the insurer was first told.

    Side effects: database
    """
    _tell(incident_id, "insurer_told_on", day)


def told_authority(incident_id: int, day: date) -> None:
    """Note the day the harbour master was first told.

    Side effects: database
    """
    _tell(incident_id, "authority_told_on", day)


def awaiting_insurer(today: date) -> list[tuple[Incident, int]]:
    """Entries the insurer has not heard of, with the days left, most pressing first.

    The policy lets the insurer refuse a claim for injury, damage or fire that is notified more
    than two days after it happened. The office needs each unreported one with its remaining
    days, also after they have run out.

    Side effects: database
    """
    waiting = [(i, INSURER_DAYS - (today - i.happened_on).days) for i in log()
               if i.kind in INSURER_KINDS and i.insurer_told_on is None]

    return sorted(waiting, key=lambda pair: (pair[1], pair[0].id))


def year_summary(year: int) -> dict[str, int]:
    """Number of incidents per kind in a year.

    Side effects: database
    """
    counts = dict.fromkeys(KINDS, 0)

    for incident in log():
        if incident.happened_on.year == year:
            counts[incident.kind] += 1

    return counts


def report(incident_id: int) -> str:
    """An entry with its additions, as sent to whoever asks.

    Side effects: database
    """
    found = entry(incident_id)
    rows = [f"{found.happened_on} {found.kind} at {found.place}",
            f"Reported by {found.reported_by}", found.account]
    rows += [f"Added {day} by {author}: {note}" for day, author, note in additions(incident_id)]

    return "\n".join(rows)
