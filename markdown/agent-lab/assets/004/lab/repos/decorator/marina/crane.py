"""Crane lifts: slots, weights and who is next."""

from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date

from pact import effects, ensures, intent, requires

from marina import storage

SAFE_LOAD_KG = 12000
MAX_WIND_MS = 11
LIFTS_PER_DAY = 6
FIRST_HOUR = 9
LAST_HOUR = 16
FEE_CENTS_PER_TONNE = 1800
KINDS = ("out", "in")

SCHEMA = """
CREATE TABLE IF NOT EXISTS crane_lifts (
    id INTEGER PRIMARY KEY, boat TEXT, member_id INTEGER, kind TEXT, day TEXT, hour INTEGER,
    weight_kg INTEGER, status TEXT);
"""


class CraneError(ValueError):
    """A lift the yard has to refuse."""


@dataclass(frozen=True)
class Lift:
    id: int
    boat: str
    member_id: int
    kind: str
    day: date
    hour: int
    weight_kg: int
    status: str


@contextmanager
@effects("database")
def _connect():
    """A connection with the crane's table."""
    with storage.connect() as db:
        db.executescript(SCHEMA)
        yield db


def _lift(row) -> Lift:
    fields = dict(row)
    fields["day"] = date.fromisoformat(fields["day"])

    return Lift(**fields)


@effects("database")
def lifts_on(day: date) -> list[Lift]:
    """The lifts planned or done on a day, by hour."""
    with _connect() as db:
        rows = db.execute("SELECT * FROM crane_lifts WHERE day = ? AND status != 'cancelled' "
                          "ORDER BY hour", (day.isoformat(),))

        return [_lift(row) for row in rows]


@effects("database")
def lift(lift_id: int) -> Lift:
    """Look up a lift."""
    with _connect() as db:
        row = db.execute("SELECT * FROM crane_lifts WHERE id = ?", (lift_id,)).fetchone()

    if row is None:
        raise CraneError(f"no lift {lift_id}")

    return _lift(row)


@intent(
    "The crane's hydraulic pump overheats and locks out until the next morning after about "
    "six lifts, which once left a boat hanging in the slings overnight. No day gets more than "
    "six lifts, however many hours look empty."
)
@effects("database")
@ensures(lambda result: len(result) <= LIFTS_PER_DAY)
def free_hours(day: date) -> list[int]:
    """Hours of a day that can still be given out."""
    taken = {planned.hour for planned in lifts_on(day)}
    left = LIFTS_PER_DAY - len(taken)
    open_hours = [hour for hour in range(FIRST_HOUR, LAST_HOUR + 1) if hour not in taken]

    return open_hours[:max(left, 0)]


@intent(
    "The crane's inspection certificate rates the slings and jib for 12 tonnes. The insurer "
    "pays nothing for a drop if the weight on the lift sheet was above that, so a heavier "
    "boat is never scheduled."
)
@effects("database")
@ensures(lambda result: result.weight_kg <= SAFE_LOAD_KG)
def schedule(boat: str, kind: str, day: date, hour: int, weight_kg: int) -> Lift:
    """Put a boat in a crane slot."""
    known = storage.boat(boat)

    if known is None:
        raise CraneError(f"no boat called {boat}")

    if kind not in KINDS:
        raise CraneError("a lift is either out or in")

    if not 0 < weight_kg <= SAFE_LOAD_KG:
        raise CraneError(f"the crane lifts at most {SAFE_LOAD_KG} kg")

    if hour not in free_hours(day):
        raise CraneError(f"{hour}:00 on {day} is not free")

    with _connect() as db:
        new_id = db.execute(
            "INSERT INTO crane_lifts (boat, member_id, kind, day, hour, weight_kg, status) "
            "VALUES (?, ?, ?, ?, ?, ?, 'planned')",
            (boat, known.member_id, kind, day.isoformat(), hour, weight_kg)).lastrowid

    return Lift(new_id, boat, known.member_id, kind, day, hour, weight_kg, "planned")


@effects()
@requires(lambda weight_kg: weight_kg > 0)
@ensures(lambda result: result > 0)
def fee(weight_kg: int) -> int:
    """Cents for one lift; every started tonne counts."""
    return -(-weight_kg // 1000) * FEE_CENTS_PER_TONNE


def _set_status(lift_id: int, status: str) -> None:
    with _connect() as db:
        db.execute("UPDATE crane_lifts SET status = ? WHERE id = ?", (status, lift_id))


@intent(
    "The crane maker forbids lifting in wind above 11 m/s: a hull catches it like a sail and "
    "swings. The foreman reads the masthead anemometer at the moment of the lift, and that "
    "reading decides, not the forecast."
)
@effects("database")
def complete(lift_id: int, wind_ms: int, day: date) -> int:
    """Carry out a planned lift and charge it to the member."""
    planned = lift(lift_id)

    if planned.status != "planned":
        raise CraneError(f"lift {lift_id} is {planned.status}")

    if planned.day != day:
        raise CraneError(f"lift {lift_id} is planned for {planned.day}")

    if wind_ms > MAX_WIND_MS:
        raise CraneError(f"no lifting above {MAX_WIND_MS} m/s")

    cents = fee(planned.weight_kg)
    _set_status(lift_id, "done")
    storage.add_open_item(planned.member_id, cents, f"crane lift {planned.kind}", day)

    return cents


@effects("database")
def cancel(lift_id: int) -> None:
    """Take a planned lift off the list."""
    planned = lift(lift_id)

    if planned.status != "planned":
        raise CraneError(f"lift {lift_id} is {planned.status}")

    _set_status(lift_id, "cancelled")


@effects("database")
def day_sheet(day: date) -> list[str]:
    """The yard's sheet for a day."""
    return [f"{planned.hour:02d}:00 {planned.kind:<3} {planned.boat:<16} "
            f"{planned.weight_kg:>6} kg {planned.status}" for planned in lifts_on(day)]
