"""Boating courses: dates, places and certificates."""

from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date

from marina import storage

PUPILS_PER_INSTRUCTOR = 3
MINIMUM_AGE = {"powerboat": 16, "sailing": 8, "radio": 14}
FEES = {"powerboat": 29000, "sailing": 18000, "radio": 9500}
MINIMUM_PUPILS = 2

SCHEMA = """
CREATE TABLE IF NOT EXISTS training_courses (
    id INTEGER PRIMARY KEY, subject TEXT, day TEXT, instructors INTEGER, called_off_on TEXT);
CREATE TABLE IF NOT EXISTS training_pupils (
    course_id INTEGER, name TEXT, born_on TEXT, payer_id INTEGER, passed INTEGER,
    PRIMARY KEY (course_id, name));
"""


class TrainingError(ValueError):
    """A course or a place that has to be refused."""


@dataclass(frozen=True)
class Course:
    id: int
    subject: str
    day: date
    instructors: int
    called_off_on: str | None


@contextmanager
def _connect():
    """A connection with the course tables.

    Side effects: database
    """
    with storage.connect() as db:
        db.executescript(SCHEMA)
        yield db


def schedule(subject: str, day: date, instructors: int) -> int:
    """Put a course on the calendar.

    Side effects: database
    """
    if subject not in FEES:
        raise TrainingError(f"courses are {', '.join(FEES)}")

    if instructors <= 0:
        raise TrainingError("a course needs an instructor")

    with _connect() as db:
        return db.execute("INSERT INTO training_courses (subject, day, instructors) "
                          "VALUES (?, ?, ?)", (subject, day.isoformat(), instructors)).lastrowid


def course(course_id: int) -> Course:
    """Look up a course.

    Side effects: database
    """
    with _connect() as db:
        row = db.execute("SELECT * FROM training_courses WHERE id = ?", (course_id,)).fetchone()

    if row is None:
        raise TrainingError(f"no course {course_id}")

    fields = dict(row)
    fields["day"] = date.fromisoformat(fields["day"])

    return Course(**fields)


def pupils(course_id: int) -> list[str]:
    """Names on a course.

    Side effects: database
    """
    with _connect() as db:
        rows = db.execute("SELECT name FROM training_pupils WHERE course_id = ? ORDER BY name",
                          (course_id,))

        return [row["name"] for row in rows]


def age_on(born_on: date, day: date) -> int:
    """Whole years of age on a day.

    Side effects: none
    Requires: born_on <= day
    Ensures: result >= 0
    """
    before_birthday = (day.month, day.day) < (born_on.month, born_on.day)

    return day.year - born_on.year - before_birthday


def places(planned: Course) -> int:
    """How many pupils a course can take.

    The sailing federation accredits the school for at most three pupils to an instructor on the
    water, and withdraws it for a year when an inspector counts more. Places follow from the
    instructors rostered.

    Side effects: none
    Requires: planned.instructors > 0
    """
    return planned.instructors * PUPILS_PER_INSTRUCTOR


def enrol(course_id: int, name: str, born_on: date, payer_id: int, today: date) -> None:
    """Give a pupil a place and charge the fee.

    National licensing rules set a youngest age for each certificate, counted on the day of the
    course and not on the day of enrolment. A child under it cannot be examined, so is not given
    a place.

    Side effects: database
    """
    planned = course(course_id)
    enrolled = pupils(course_id)

    if planned.called_off_on or planned.day < today:
        raise TrainingError(f"course {course_id} takes no pupils")

    if born_on > today or age_on(born_on, planned.day) < MINIMUM_AGE[planned.subject]:
        raise TrainingError(f"{name} is too young for {planned.subject}")

    if name in enrolled:
        raise TrainingError(f"{name} is already on the course")

    if len(enrolled) >= places(planned):
        raise TrainingError(f"course {course_id} is full")

    with _connect() as db:
        db.execute("INSERT INTO training_pupils (course_id, name, born_on, payer_id) "
                   "VALUES (?, ?, ?, ?)", (course_id, name, born_on.isoformat(), payer_id))

    storage.add_open_item(payer_id, FEES[planned.subject], f"course {planned.subject}", today)


def mark(course_id: int, name: str, passed: bool) -> None:
    """Record a pupil's exam result.

    Side effects: database
    """
    with _connect() as db:
        changed = db.execute("UPDATE training_pupils SET passed = ? "
                             "WHERE course_id = ? AND name = ?",
                             (int(passed), course_id, name)).rowcount

    if not changed:
        raise TrainingError(f"{name} is not on course {course_id}")


def certificates(course_id: int) -> list[str]:
    """Names of those who passed.

    Side effects: database
    """
    with _connect() as db:
        rows = db.execute("SELECT name FROM training_pupils WHERE course_id = ? AND passed = 1 "
                          "ORDER BY name", (course_id,))

        return [row["name"] for row in rows]


def too_small(day: date) -> list[int]:
    """Coming courses with too few pupils to run.

    Side effects: database
    """
    with _connect() as db:
        ids = [row["id"] for row in db.execute(
            "SELECT id FROM training_courses WHERE day >= ? AND called_off_on IS NULL "
            "ORDER BY day, id", (day.isoformat(),))]

    return [course_id for course_id in ids if len(pupils(course_id)) < MINIMUM_PUPILS]


def call_off(course_id: int, day: date) -> list[str]:
    """Cancel a course and return the pupils to be told.

    Side effects: database
    """
    planned = course(course_id)

    if planned.called_off_on:
        raise TrainingError(f"course {course_id} was already called off")

    with _connect() as db:
        db.execute("UPDATE training_courses SET called_off_on = ? WHERE id = ?",
                   (day.isoformat(), course_id))

    return pupils(course_id)
