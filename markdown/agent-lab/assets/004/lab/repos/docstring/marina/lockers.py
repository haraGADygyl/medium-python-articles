"""Lockers in the store shed, let by the month."""

from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, timedelta

from marina import storage

SIZES = {"small": 900, "large": 1600}
NOTICE_DAYS = 60

SCHEMA = """
CREATE TABLE IF NOT EXISTS lockers_units (code TEXT PRIMARY KEY, size TEXT);
CREATE TABLE IF NOT EXISTS lockers_rentals (
    id INTEGER PRIMARY KEY, code TEXT, member_id INTEGER, started_on TEXT, ended_on TEXT,
    charged_until TEXT, notice_on TEXT);
"""


class LockerError(ValueError):
    """A locker that cannot be let or cleared."""


@dataclass(frozen=True)
class Rental:
    id: int
    code: str
    member_id: int
    started_on: date
    ended_on: date | None
    charged_until: str | None
    notice_on: date | None


@contextmanager
def _connect():
    """A connection with the locker tables.

    Side effects: database
    """
    with storage.connect() as db:
        db.executescript(SCHEMA)
        yield db


def add_locker(code: str, size: str) -> None:
    """Register a locker.

    Side effects: database
    """
    if size not in SIZES:
        raise LockerError(f"sizes are {', '.join(SIZES)}")

    with _connect() as db:
        db.execute("INSERT INTO lockers_units VALUES (?, ?)", (code, size))


def lockers() -> dict[str, str]:
    """Every locker and its size, by code.

    Side effects: database
    """
    with _connect() as db:
        rows = db.execute("SELECT * FROM lockers_units ORDER BY code")

        return {row["code"]: row["size"] for row in rows}


def _rental(row) -> Rental:
    fields = dict(row)

    for key in ("started_on", "ended_on", "notice_on"):
        fields[key] = date.fromisoformat(fields[key]) if fields[key] else None

    return Rental(**fields)


def running() -> list[Rental]:
    """Rentals not yet ended, by locker.

    Side effects: database
    """
    with _connect() as db:
        rows = db.execute("SELECT * FROM lockers_rentals WHERE ended_on IS NULL ORDER BY code")

        return [_rental(row) for row in rows]


def free(size: str) -> list[str]:
    """Empty lockers of a size.

    Side effects: database
    """
    taken = {r.code for r in running()}

    return [code for code, kind in lockers().items() if kind == size and code not in taken]


def rent(size: str, member_id: int, day: date) -> Rental:
    """Let the first free locker of a size.

    Side effects: database
    """
    empty = free(size)

    if not empty:
        raise LockerError(f"no {size} locker is free")

    with _connect() as db:
        new_id = db.execute("INSERT INTO lockers_rentals (code, member_id, started_on) "
                            "VALUES (?, ?, ?)",
                            (empty[0], member_id, day.isoformat())).lastrowid

    return Rental(new_id, empty[0], member_id, day, None, None, None)


def _running(code: str) -> Rental:
    found = next((r for r in running() if r.code == code), None)

    if found is None:
        raise LockerError(f"locker {code} is not let")

    return found


def charge_month(month: date) -> int:
    """Charge a month's rent for every running rental not yet charged for it.

    The office once ran the month twice after a printer jam and members were billed double; the
    auditor made that a finding. A rental is charged at most once for a month, however often
    this is run.

    Side effects: database
    Ensures: result >= 0
    """
    label = f"{month.year}-{month.month:02d}"
    sizes = lockers()
    charged = 0

    for rental in running():
        if rental.started_on > month or (rental.charged_until or "") >= label:
            continue

        with _connect() as db:
            db.execute("UPDATE lockers_rentals SET charged_until = ? WHERE id = ?",
                       (label, rental.id))

        cents = SIZES[sizes[rental.code]]
        storage.add_open_item(rental.member_id, cents, f"locker {rental.code} {label}", month)
        charged += cents

    return charged


def give_notice(code: str, day: date) -> date:
    """Write to the holder that the locker will be cleared, and return the earliest day.

    Side effects: database
    """
    rental = _running(code)

    with _connect() as db:
        db.execute("UPDATE lockers_rentals SET notice_on = ? WHERE id = ?",
                   (day.isoformat(), rental.id))

    return day + timedelta(days=NOTICE_DAYS)


def clear(code: str, day: date) -> None:
    """Empty an abandoned locker.

    Under civil law what is left in a locker stays the holder's property until 60 days after
    written notice. The marina was sued for skipping an outboard early, so no locker is cleared
    before then.

    Side effects: database
    """
    rental = _running(code)

    if rental.notice_on is None:
        raise LockerError(f"no notice was given for locker {code}")

    if (day - rental.notice_on).days < NOTICE_DAYS:
        raise LockerError(f"locker {code} may be cleared after {NOTICE_DAYS} days")

    end(code, day)


def end(code: str, day: date) -> None:
    """Close a rental when the key comes back.

    Side effects: database
    """
    rental = _running(code)

    with _connect() as db:
        db.execute("UPDATE lockers_rentals SET ended_on = ? WHERE id = ?",
                   (day.isoformat(), rental.id))


def shed_plan() -> list[str]:
    """Each locker with its holder's number.

    Side effects: database
    """
    holders = {r.code: r.member_id for r in running()}

    return [f"{code:<5} {size:<6} {holders.get(code, 'free')}"
            for code, size in lockers().items()]
