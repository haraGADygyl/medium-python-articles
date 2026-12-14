"""Parking permits for the marina's car park."""

from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, timedelta

from marina import storage

SPACES = 30
PLATE_DAYS = 30
MAX_PERMIT_DAYS = 366
DAY_CENTS = 300

SCHEMA = """
CREATE TABLE IF NOT EXISTS parking_permits (
    id INTEGER PRIMARY KEY, member_id INTEGER, plate TEXT, first_day TEXT, last_day TEXT,
    revoked_on TEXT);
CREATE TABLE IF NOT EXISTS parking_warnings (
    id INTEGER PRIMARY KEY, plate TEXT, day TEXT, note TEXT);
"""


class ParkingError(ValueError):
    """A permit that cannot be given."""


@dataclass(frozen=True)
class Permit:
    id: int
    member_id: int
    plate: str
    first_day: date
    last_day: date


@contextmanager
def _connect():
    """A connection with the car park's tables.

    Side effects: database
    """
    with storage.connect() as db:
        db.executescript(SCHEMA)
        yield db


def normalise(plate: str) -> str:
    """A number plate in capitals without spaces or dashes.

    Side effects: none
    Ensures: " " not in result
    """
    return "".join(c for c in plate.upper() if c.isalnum())


def _permit(row) -> Permit:
    return Permit(row["id"], row["member_id"], row["plate"],
                  date.fromisoformat(row["first_day"]), date.fromisoformat(row["last_day"]))


def permits_on(day: date) -> list[Permit]:
    """Permits valid on a day, by plate.

    Side effects: database
    """
    with _connect() as db:
        rows = db.execute("SELECT * FROM parking_permits WHERE revoked_on IS NULL "
                          "AND first_day <= ? AND last_day >= ? ORDER BY plate",
                          (day.isoformat(), day.isoformat()))

        return [_permit(row) for row in rows]


def spaces_left(day: date) -> int:
    """Permits that can still be given for a day.

    Side effects: database
    Ensures: result >= 0
    """
    return max(SPACES - len(permits_on(day)), 0)


def _days(first: date, last: date) -> list[date]:
    return [first + timedelta(days=n) for n in range((last - first).days + 1)]


def issue(member_id: int, plate: str, first: date, last: date) -> Permit:
    """Give a car a permit for a run of days.

    The fire brigade approved the car park for 30 cars, beyond which their engine cannot get
    through to the fuel dock. On no single day are there more than 30 valid permits.

    Side effects: database
    Ensures: result.first_day <= result.last_day
    """
    cleaned = normalise(plate)

    if not cleaned:
        raise ParkingError("the plate is empty")

    if not 0 <= (last - first).days < MAX_PERMIT_DAYS:
        raise ParkingError("a permit runs from one day to a year")

    full = [day for day in _days(first, last) if not spaces_left(day)]

    if full:
        raise ParkingError(f"the car park is full on {full[0]}")

    with _connect() as db:
        new_id = db.execute(
            "INSERT INTO parking_permits (member_id, plate, first_day, last_day) "
            "VALUES (?, ?, ?, ?)",
            (member_id, cleaned, first.isoformat(), last.isoformat())).lastrowid

    return Permit(new_id, member_id, cleaned, first, last)


def charge_days(permit: Permit, day: date) -> int:
    """Charge a permit's days to the member and return the cents.

    Side effects: database
    """
    cents = len(_days(permit.first_day, permit.last_day)) * DAY_CENTS
    storage.add_open_item(permit.member_id, cents, f"parking {permit.plate}", day)

    return cents


def revoke(permit_id: int, day: date) -> None:
    """End a permit.

    Side effects: database
    """
    with _connect() as db:
        changed = db.execute("UPDATE parking_permits SET revoked_on = ? "
                             "WHERE id = ? AND revoked_on IS NULL",
                             (day.isoformat(), permit_id)).rowcount

    if not changed:
        raise ParkingError(f"no live permit {permit_id}")


def check_plate(plate: str, day: date) -> bool:
    """Whether a car may stand in the car park on a day.

    Side effects: database
    """
    cleaned = normalise(plate)

    return any(permit.plate == cleaned for permit in permits_on(day))


def warn(plate: str, day: date, note: str) -> None:
    """Record a warning left under a windscreen wiper.

    Side effects: database
    """
    if check_plate(plate, day):
        raise ParkingError(f"{normalise(plate)} has a permit on {day}")

    with _connect() as db:
        db.execute("INSERT INTO parking_warnings (plate, day, note) VALUES (?, ?, ?)",
                   (normalise(plate), day.isoformat(), note))


def warnings_for(plate: str) -> list[tuple[date, str]]:
    """Earlier warnings for a car.

    Side effects: database
    """
    with _connect() as db:
        rows = db.execute("SELECT day, note FROM parking_warnings WHERE plate = ? ORDER BY day",
                          (normalise(plate),))

        return [(date.fromisoformat(row["day"]), row["note"]) for row in rows]


def purge_plates(today: date) -> int:
    """Blank the plates of permits and warnings that are long over.

    Data protection law lets the marina keep number plates for 30 days after their purpose ends.
    An auditor found three years of them once; older plates are blanked, while the permit itself
    stays for the accounts.

    Side effects: database
    Ensures: result >= 0
    """
    limit = (today - timedelta(days=PLATE_DAYS)).isoformat()

    with _connect() as db:
        permits = db.execute("UPDATE parking_permits SET plate = '' "
                             "WHERE plate != '' AND COALESCE(revoked_on, last_day) < ?",
                             (limit,)).rowcount
        warnings = db.execute("UPDATE parking_warnings SET plate = '' "
                              "WHERE plate != '' AND day < ?", (limit,)).rowcount

    return permits + warnings
