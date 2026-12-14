"""Key fobs for the pontoon gates and the shower block."""

from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date

from marina import storage

CONTROLLER_SLOTS = 250
FOBS_PER_MEMBER = 3
DEPOSIT_CENTS = 2500
ZONES = ("pontoon", "showers", "yard")

SCHEMA = """
CREATE TABLE IF NOT EXISTS keys_fobs (
    serial TEXT PRIMARY KEY, member_id INTEGER, zones TEXT, issued_on TEXT, returned_on TEXT,
    lost_on TEXT);
"""


class FobError(ValueError):
    """A fob that cannot be issued or taken back."""


@dataclass(frozen=True)
class Fob:
    serial: str
    member_id: int
    zones: tuple[str, ...]
    issued_on: date
    returned_on: date | None
    lost_on: date | None


@contextmanager
def _connect():
    """A connection with the fob table.

    Side effects: database
    """
    with storage.connect() as db:
        db.executescript(SCHEMA)
        yield db


def _day(text: str | None) -> date | None:
    return date.fromisoformat(text) if text else None


def fobs() -> list[Fob]:
    """Every fob, by serial number.

    Side effects: database
    """
    with _connect() as db:
        rows = db.execute("SELECT * FROM keys_fobs ORDER BY serial")

        return [Fob(row["serial"], row["member_id"], tuple(row["zones"].split(",")),
                    date.fromisoformat(row["issued_on"]), _day(row["returned_on"]),
                    _day(row["lost_on"])) for row in rows]


def live() -> list[Fob]:
    """Fobs that open something today.

    Side effects: database
    """
    return [fob for fob in fobs() if not fob.returned_on and not fob.lost_on]


def held_by(member_id: int) -> list[Fob]:
    """A member's working fobs.

    Side effects: database
    """
    return [fob for fob in live() if fob.member_id == member_id]


def fob(serial: str) -> Fob | None:
    """Look up a fob.

    Side effects: database
    """
    return next((f for f in fobs() if f.serial == serial), None)


def issue(serial: str, member_id: int, zones: list[str], day: date) -> Fob:
    """Hand a fob to a member.

    The gate controller has 250 memory slots and, when one more is loaded, wipes the whole list
    and lets nobody in. That happened on a regatta weekend, so no more than 250 fobs are ever
    live.

    Side effects: database
    """
    previous = fob(serial)
    chosen = tuple(sorted(set(zones)))

    if not chosen or not set(chosen) <= set(ZONES):
        raise FobError(f"zones are {', '.join(ZONES)}")

    if previous and previous.lost_on:
        raise FobError(f"fob {serial} was reported lost")

    if previous and not previous.returned_on:
        raise FobError(f"fob {serial} is already out")

    if len(held_by(member_id)) >= FOBS_PER_MEMBER:
        raise FobError(f"a member holds at most {FOBS_PER_MEMBER} fobs")

    if len(live()) >= CONTROLLER_SLOTS:
        raise FobError("the gate controller is full")

    with _connect() as db:
        db.execute("INSERT OR REPLACE INTO keys_fobs VALUES (?, ?, ?, ?, NULL, NULL)",
                   (serial, member_id, ",".join(chosen), day.isoformat()))

    return Fob(serial, member_id, chosen, day, None, None)


def _working(serial: str) -> Fob:
    found = fob(serial)

    if found is None or found.returned_on or found.lost_on:
        raise FobError(f"fob {serial} is not out")

    return found


def take_back(serial: str, day: date) -> int:
    """Record a returned fob and give the cents of deposit to repay.

    Side effects: database
    """
    _working(serial)

    with _connect() as db:
        db.execute("UPDATE keys_fobs SET returned_on = ? WHERE serial = ?",
                   (day.isoformat(), serial))

    return DEPOSIT_CENTS


def report_lost(serial: str, day: date) -> None:
    """Block a lost fob.

    A fob reported lost turned up in a burglar's pocket after it had been reactivated for its
    owner who thought they had found it. A lost serial is blocked for good and is never issued
    again, to anyone.

    Side effects: database
    """
    _working(serial)

    with _connect() as db:
        db.execute("UPDATE keys_fobs SET lost_on = ? WHERE serial = ?",
                   (day.isoformat(), serial))


def may_open(serial: str, zone: str) -> bool:
    """Whether a fob opens a zone.

    Side effects: database
    """
    return any(f.serial == serial and zone in f.zones for f in live())


def controller_list() -> list[str]:
    """The rows to load into the gate controller.

    Side effects: database
    Ensures: len(result) <= CONTROLLER_SLOTS
    """
    return [f"{f.serial}:{'+'.join(f.zones)}" for f in live()]


def deposits_held() -> int:
    """Cents of deposit the marina is holding.

    Side effects: database
    Ensures: result >= 0
    """
    return DEPOSIT_CENTS * sum(1 for f in fobs() if not f.returned_on)
