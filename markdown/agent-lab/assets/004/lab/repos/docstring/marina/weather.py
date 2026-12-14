"""The weather log: readings from the masthead and the warnings that follow."""

from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date

from marina import storage

WARNING_LEVELS = ((24, "storm"), (17, "gale"), (11, "strong"))
DIRECTIONS = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")

SCHEMA = """
CREATE TABLE IF NOT EXISTS weather_readings (
    id INTEGER PRIMARY KEY, day TEXT, hour INTEGER, wind_ms INTEGER, gust_ms INTEGER,
    direction TEXT, pressure_hpa INTEGER, observer TEXT, corrects INTEGER);
CREATE TABLE IF NOT EXISTS weather_warnings (
    id INTEGER PRIMARY KEY, day TEXT, hour INTEGER, level TEXT, lifted_on TEXT);
"""


class WeatherError(ValueError):
    """A reading that cannot be logged."""


@dataclass(frozen=True)
class Reading:
    id: int
    day: date
    hour: int
    wind_ms: int
    gust_ms: int
    direction: str
    pressure_hpa: int
    observer: str
    corrects: int | None


@contextmanager
def _connect():
    """A connection with the weather tables.

    Side effects: database
    """
    with storage.connect() as db:
        db.executescript(SCHEMA)
        yield db


def level_for(gust_ms: int) -> str | None:
    """The warning a gust calls for, if any.

    The harbour's storm plan, which the insurer signed off, is triggered by gusts and not by the
    average wind: it was gusts that broke the lines in the losses it was written after. Warnings
    are graded on the gust alone.

    Side effects: none
    Requires: gust_ms >= 0
    """
    return next((name for limit, name in WARNING_LEVELS if gust_ms >= limit), None)


def _reading(row) -> Reading:
    fields = dict(row)
    fields["day"] = date.fromisoformat(fields["day"])

    return Reading(**fields)


def _insert(day: date, hour: int, wind_ms: int, gust_ms: int, direction: str,
            pressure_hpa: int, observer: str, corrects: int | None) -> int:
    if not 0 <= hour <= 23:
        raise WeatherError("the hour is between 0 and 23")

    if not 0 <= wind_ms <= gust_ms:
        raise WeatherError("a gust is at least as strong as the wind")

    if direction not in DIRECTIONS:
        raise WeatherError(f"direction is one of {', '.join(DIRECTIONS)}")

    with _connect() as db:
        return db.execute(
            "INSERT INTO weather_readings (day, hour, wind_ms, gust_ms, direction, "
            "pressure_hpa, observer, corrects) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (day.isoformat(), hour, wind_ms, gust_ms, direction, pressure_hpa, observer,
             corrects)).lastrowid


def readings(day: date) -> list[Reading]:
    """A day's readings in the order they were written, corrected ones included.

    Side effects: database
    """
    with _connect() as db:
        rows = db.execute("SELECT * FROM weather_readings WHERE day = ? ORDER BY id",
                          (day.isoformat(),))

        return [_reading(row) for row in rows]


def current(day: date) -> list[Reading]:
    """A day's readings without those that were later corrected.

    Side effects: database
    """
    logged = readings(day)
    replaced = {r.corrects for r in logged}

    return sorted((r for r in logged if r.id not in replaced), key=lambda r: (r.hour, r.id))


def _warn(day: date, hour: int, gust_ms: int) -> str | None:
    level = level_for(gust_ms)

    if level:
        with _connect() as db:
            db.execute("INSERT INTO weather_warnings (day, hour, level) VALUES (?, ?, ?)",
                       (day.isoformat(), hour, level))

    return level


def log(day: date, hour: int, wind_ms: int, gust_ms: int, direction: str, pressure_hpa: int,
        observer: str) -> str | None:
    """Write a reading down and return the warning it raised.

    Side effects: database
    """
    _insert(day, hour, wind_ms, gust_ms, direction, pressure_hpa, observer, None)

    return _warn(day, hour, gust_ms)


def correct(reading_id: int, wind_ms: int, gust_ms: int, observer: str) -> int:
    """Replace a wrong reading with a new entry.

    After storm damage the insurer's assessor asks for the log as it was kept at the time, and
    an altered entry voids the claim. A mistake is put right by a further entry that points at
    the old one, which stays.

    Side effects: database
    """
    with _connect() as db:
        row = db.execute("SELECT * FROM weather_readings WHERE id = ?",
                         (reading_id,)).fetchone()

    if row is None:
        raise WeatherError(f"no reading {reading_id}")

    old = _reading(row)

    new_id = _insert(old.day, old.hour, wind_ms, gust_ms, old.direction, old.pressure_hpa,
                     observer, old.id)
    _warn(old.day, old.hour, gust_ms)

    return new_id


def open_warnings() -> list[tuple[date, int, str]]:
    """Warnings that have not been lifted.

    Side effects: database
    """
    with _connect() as db:
        rows = db.execute("SELECT * FROM weather_warnings WHERE lifted_on IS NULL ORDER BY id")

        return [(date.fromisoformat(row["day"]), row["hour"], row["level"]) for row in rows]


def lift_warnings(day: date) -> int:
    """Lift every open warning and return how many there were.

    Side effects: database
    Ensures: result >= 0
    """
    with _connect() as db:
        return db.execute("UPDATE weather_warnings SET lifted_on = ? WHERE lifted_on IS NULL",
                          (day.isoformat(),)).rowcount


def falling_fast(day: date) -> bool:
    """Whether the pressure dropped by 6 hPa or more within three hours.

    Side effects: database
    """
    logged = current(day)

    return any(a.pressure_hpa - b.pressure_hpa >= 6 and 0 < b.hour - a.hour <= 3
               for a in logged for b in logged)


def day_log(day: date) -> list[str]:
    """The day's readings for the office wall.

    Side effects: database
    """
    return [f"{r.hour:02d}:00 {r.direction:<2} {r.wind_ms:>2} m/s gust {r.gust_ms:>2} "
            f"{r.pressure_hpa} hPa {r.observer}" for r in current(day)]
