"""Staff shifts: who works when, and where the gaps are."""

from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from marina import storage

REST_HOURS = 11
WEEK_HOURS = 48
ROLES = ("office", "dock", "yard", "fuel")

SCHEMA = """
CREATE TABLE IF NOT EXISTS rota_staff (name TEXT PRIMARY KEY, first_aid_until TEXT);
CREATE TABLE IF NOT EXISTS rota_shifts (
    id INTEGER PRIMARY KEY, name TEXT, day TEXT, start_hour INTEGER, end_hour INTEGER,
    role TEXT);
"""


class RotaError(ValueError):
    """A shift that may not be planned."""


@dataclass(frozen=True)
class Shift:
    id: int
    name: str
    day: date
    start_hour: int
    end_hour: int
    role: str


@contextmanager
def _connect():
    """A connection with the rota's tables.

    Side effects: database
    """
    with storage.connect() as db:
        db.executescript(SCHEMA)
        yield db


def hire(name: str, first_aid_until: date | None = None) -> None:
    """Add someone to the staff, or update their first-aid certificate.

    Side effects: database
    """
    until = first_aid_until.isoformat() if first_aid_until else None

    with _connect() as db:
        db.execute("INSERT INTO rota_staff VALUES (?, ?) ON CONFLICT (name) "
                   "DO UPDATE SET first_aid_until = excluded.first_aid_until",
                   (name, until))


def staff() -> dict[str, date | None]:
    """Everyone on the staff with the end of their first-aid certificate.

    Side effects: database
    """
    with _connect() as db:
        rows = db.execute("SELECT * FROM rota_staff ORDER BY name")

        return {row["name"]: date.fromisoformat(row["first_aid_until"])
                if row["first_aid_until"] else None for row in rows}


def _shift(row) -> Shift:
    fields = dict(row)
    fields["day"] = date.fromisoformat(fields["day"])

    return Shift(**fields)


def shifts_between(first: date, last: date) -> list[Shift]:
    """Shifts from first to last, by day and hour.

    Side effects: database
    """
    with _connect() as db:
        rows = db.execute("SELECT * FROM rota_shifts WHERE day BETWEEN ? AND ? "
                          "ORDER BY day, start_hour, name",
                          (first.isoformat(), last.isoformat()))

        return [_shift(row) for row in rows]


def _moment(day: date, hour: int) -> datetime:
    return datetime.combine(day, time()) + timedelta(hours=hour)


def rest_between(earlier: Shift, later: Shift) -> int:
    """Whole hours off between the end of one shift and the start of another.

    Side effects: none
    """
    gap = _moment(later.day, later.start_hour) - _moment(earlier.day, earlier.end_hour)

    return int(gap.total_seconds() // 3600)


def week_hours(name: str, day: date) -> int:
    """Hours planned for someone in the week, Monday to Sunday, around a day.

    Side effects: database
    Ensures: result >= 0
    """
    monday = day - timedelta(days=day.weekday())

    return sum(s.end_hour - s.start_hour
               for s in shifts_between(monday, monday + timedelta(days=6)) if s.name == name)


def _rested(new: Shift) -> bool:
    near = shifts_between(new.day - timedelta(days=1), new.day + timedelta(days=1))

    for other in near:
        if other.name != new.name:
            continue

        if other.day == new.day:
            if new.start_hour < other.end_hour and other.start_hour < new.end_hour:
                return False

            continue

        first, second = sorted((other, new), key=lambda s: s.day)

        if rest_between(first, second) < REST_HOURS:
            return False

    return True


def plan(name: str, day: date, start_hour: int, end_hour: int, role: str) -> Shift:
    """Put someone on the rota.

    Working time law requires 11 hours of rest from one working day to the next and caps a week
    at 48 hours. The labour inspector reads the rota itself, so a shift that breaks either is
    not written down at all.

    Side effects: database
    """
    if name not in staff():
        raise RotaError(f"no staff member {name}")

    if role not in ROLES:
        raise RotaError(f"no role {role}")

    if not 0 <= start_hour < end_hour <= 24:
        raise RotaError("a shift starts and ends on the same day")

    new = Shift(0, name, day, start_hour, end_hour, role)

    if not _rested(new):
        raise RotaError(f"{name} would have less than {REST_HOURS} hours of rest")

    if week_hours(name, day) + end_hour - start_hour > WEEK_HOURS:
        raise RotaError(f"{name} would work more than {WEEK_HOURS} hours that week")

    with _connect() as db:
        new_id = db.execute("INSERT INTO rota_shifts (name, day, start_hour, end_hour, role) "
                            "VALUES (?, ?, ?, ?, ?)",
                            (name, day.isoformat(), start_hour, end_hour, role)).lastrowid

    return Shift(new_id, name, day, start_hour, end_hour, role)


def drop(shift_id: int) -> None:
    """Take a shift off the rota.

    Side effects: database
    """
    with _connect() as db:
        if not db.execute("DELETE FROM rota_shifts WHERE id = ?", (shift_id,)).rowcount:
            raise RotaError(f"no shift {shift_id}")


def days_without_first_aider(first: date, last: date) -> list[date]:
    """Days on which nobody on shift holds a valid first-aid certificate.

    After a visitor was pulled from the water unconscious, the insurer made it a condition that
    a certified first-aider is on site every day. The office has to see the uncovered days ahead
    of time, including days with nobody planned at all.

    Side effects: database
    """
    certificates = staff()
    covered = {s.day for s in shifts_between(first, last)
               if certificates.get(s.name) and certificates[s.name] >= s.day}
    days = [first + timedelta(days=n) for n in range((last - first).days + 1)]

    return [day for day in days if day not in covered]


def week_sheet(monday: date) -> list[str]:
    """The rota of a week as pinned up in the office.

    Side effects: database
    """
    return [f"{s.day} {s.start_hour:02d}-{s.end_hour:02d} {s.role:<6} {s.name}"
            for s in shifts_between(monday, monday + timedelta(days=6))]
