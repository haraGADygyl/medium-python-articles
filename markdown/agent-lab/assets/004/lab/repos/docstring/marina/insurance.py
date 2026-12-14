"""Boat insurance policies on file."""

from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, timedelta

from marina import storage

MINIMUM_COVER_EUROS = 1_500_000
REMINDER_DAYS = 45

SCHEMA = """
CREATE TABLE IF NOT EXISTS insurance_policies (
    id INTEGER PRIMARY KEY, boat TEXT, insurer TEXT, number TEXT, cover_euros INTEGER,
    valid_from TEXT, valid_until TEXT, seen_by TEXT);
CREATE TABLE IF NOT EXISTS insurance_reminders (
    policy_id INTEGER PRIMARY KEY, sent_on TEXT);
"""


class InsuranceError(ValueError):
    """A policy that cannot be accepted."""


@dataclass(frozen=True)
class Policy:
    id: int
    boat: str
    insurer: str
    number: str
    cover_euros: int
    valid_from: date
    valid_until: date
    seen_by: str


@contextmanager
def _connect():
    """A connection with the policy tables.

    Side effects: database
    """
    with storage.connect() as db:
        db.executescript(SCHEMA)
        yield db


def _policy(row) -> Policy:
    fields = dict(row)
    fields["valid_from"] = date.fromisoformat(fields["valid_from"])
    fields["valid_until"] = date.fromisoformat(fields["valid_until"])

    return Policy(**fields)


def policies(boat: str | None = None) -> list[Policy]:
    """Policies on file, for one boat or all, latest expiry last.

    Side effects: database
    """
    with _connect() as db:
        rows = db.execute("SELECT * FROM insurance_policies ORDER BY valid_until, id")
        found = [_policy(row) for row in rows]

    return [p for p in found if boat is None or p.boat == boat]


def record(boat: str, insurer: str, number: str, cover_euros: int, valid_from: date,
           valid_until: date, seen_by: str) -> Policy:
    """File a policy somebody in the office has seen.

    The port bylaw requires third-party cover of at least 1.5 million euros for every boat in
    the harbour, raised after a fire spread along a pontoon. A policy with less is not filed, so
    that it can never count as cover.

    Side effects: database
    Ensures: result.cover_euros >= MINIMUM_COVER_EUROS
    """
    if storage.boat(boat) is None:
        raise InsuranceError(f"no boat called {boat}")

    if cover_euros < MINIMUM_COVER_EUROS:
        raise InsuranceError(f"the bylaw asks for {MINIMUM_COVER_EUROS} euros of cover")

    if valid_until <= valid_from:
        raise InsuranceError("a policy ends after it starts")

    if not seen_by.strip():
        raise InsuranceError("say who saw the policy")

    with _connect() as db:
        new_id = db.execute(
            "INSERT INTO insurance_policies (boat, insurer, number, cover_euros, valid_from, "
            "valid_until, seen_by) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (boat, insurer, number, cover_euros, valid_from.isoformat(),
             valid_until.isoformat(), seen_by)).lastrowid

    return Policy(new_id, boat, insurer, number, cover_euros, valid_from, valid_until, seen_by)


def covered(boat: str, day: date) -> bool:
    """Whether a boat has a policy valid on a day.

    Side effects: database
    """
    return any(p.valid_from <= day <= p.valid_until for p in policies(boat))


def covered_throughout(boat: str, first: date, last: date) -> bool:
    """Whether a boat is covered on every day from first to last.

    Side effects: database
    """
    days = (last - first).days + 1

    return all(covered(boat, first + timedelta(days=n)) for n in range(days))


def expiring(today: date) -> list[Policy]:
    """Latest policies that run out soon or have run out, per boat.

    Insurers here take up to six weeks to issue a renewal certificate. Owners are chased 45 days
    ahead, so that no boat lies uninsured while the paper is in the post.

    Side effects: database
    """
    latest = {p.boat: p for p in policies()}
    limit = today + timedelta(days=REMINDER_DAYS)

    return sorted((p for p in latest.values() if p.valid_until <= limit),
                  key=lambda p: (p.valid_until, p.boat))


def reminded(policy_id: int) -> date | None:
    """When a reminder went out for a policy.

    Side effects: database
    """
    with _connect() as db:
        row = db.execute("SELECT sent_on FROM insurance_reminders WHERE policy_id = ?",
                         (policy_id,)).fetchone()

    return date.fromisoformat(row["sent_on"]) if row else None


def to_remind(today: date) -> list[Policy]:
    """Expiring policies nobody has been reminded of.

    Side effects: database
    """
    return [p for p in expiring(today) if reminded(p.id) is None]


def mark_reminded(policy_id: int, day: date) -> None:
    """Note that a reminder was sent.

    Side effects: database
    """
    if not any(p.id == policy_id for p in policies()):
        raise InsuranceError(f"no policy {policy_id}")

    with _connect() as db:
        db.execute("INSERT OR IGNORE INTO insurance_reminders VALUES (?, ?)",
                   (policy_id, day.isoformat()))


def uncovered_tonight(day: date) -> list[str]:
    """Boats in the marina tonight without a valid policy on file.

    Side effects: database
    """
    present = sorted({b.boat for b in storage.bookings_between(day, day) if b.departure > day})

    return [boat for boat in present if not covered(boat, day)]


def register_lines() -> list[str]:
    """One line per policy for the office binder.

    Side effects: database
    """
    return [f"{p.boat:<16} {p.insurer:<14} {p.number:<12} until {p.valid_until}"
            for p in policies()]
