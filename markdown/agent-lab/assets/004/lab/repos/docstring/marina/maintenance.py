"""Maintenance jobs on the pontoons and their fittings."""

from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date

from marina import storage

SEVERITIES = ("low", "normal", "danger")
PONTOONS = ("A", "B", "C", "D")
TARGET_DAYS = {"low": 90, "normal": 21, "danger": 1}

SCHEMA = """
CREATE TABLE IF NOT EXISTS maintenance_jobs (
    id INTEGER PRIMARY KEY, pontoon TEXT, title TEXT, severity TEXT, opened_on TEXT,
    closed_on TEXT, outcome TEXT);
CREATE TABLE IF NOT EXISTS maintenance_notes (
    id INTEGER PRIMARY KEY, job_id INTEGER, written_on TEXT, author TEXT, note TEXT);
"""


class MaintenanceError(ValueError):
    """A job request that has to be refused."""


@dataclass(frozen=True)
class Job:
    id: int
    pontoon: str
    title: str
    severity: str
    opened_on: date
    closed_on: date | None
    outcome: str | None


@dataclass(frozen=True)
class Note:
    job_id: int
    written_on: date
    author: str
    note: str


@contextmanager
def _connect():
    """A connection with the maintenance tables.

    Side effects: database
    """
    with storage.connect() as db:
        db.executescript(SCHEMA)
        yield db


def _job(row) -> Job:
    fields = dict(row)
    fields["opened_on"] = date.fromisoformat(fields["opened_on"])

    if fields["closed_on"]:
        fields["closed_on"] = date.fromisoformat(fields["closed_on"])

    return Job(**fields)


def jobs() -> list[Job]:
    """Every job ever opened, oldest first.

    Side effects: database
    """
    with _connect() as db:
        return [_job(row) for row in db.execute("SELECT * FROM maintenance_jobs ORDER BY id")]


def job(job_id: int) -> Job:
    """Look up a job.

    Side effects: database
    """
    found = next((j for j in jobs() if j.id == job_id), None)

    if found is None:
        raise MaintenanceError(f"no job {job_id}")

    return found


def open_job(pontoon: str, title: str, severity: str, day: date) -> Job:
    """Report something that needs fixing.

    Side effects: database
    """
    if pontoon not in PONTOONS:
        raise MaintenanceError(f"no pontoon {pontoon}")

    if severity not in SEVERITIES:
        raise MaintenanceError(f"severity is one of {', '.join(SEVERITIES)}")

    if not title.strip():
        raise MaintenanceError("say what is wrong")

    with _connect() as db:
        new_id = db.execute(
            "INSERT INTO maintenance_jobs (pontoon, title, severity, opened_on) "
            "VALUES (?, ?, ?, ?)", (pontoon, title, severity, day.isoformat())).lastrowid

    return Job(new_id, pontoon, title, severity, day, None, None)


def add_note(job_id: int, author: str, note: str, day: date) -> None:
    """Add a line to a job's history.

    Side effects: database
    """
    job(job_id)

    with _connect() as db:
        db.execute("INSERT INTO maintenance_notes (job_id, written_on, author, note) "
                   "VALUES (?, ?, ?, ?)", (job_id, day.isoformat(), author, note))


def history(job_id: int) -> list[Note]:
    """A job's notes in the order they were written.

    Side effects: database
    """
    with _connect() as db:
        rows = db.execute("SELECT * FROM maintenance_notes WHERE job_id = ? ORDER BY id",
                          (job_id,))

        return [Note(row["job_id"], date.fromisoformat(row["written_on"]), row["author"],
                     row["note"]) for row in rows]


def _close(job_id: int, day: date, outcome: str) -> None:
    current = job(job_id)

    if current.closed_on:
        raise MaintenanceError(f"job {job_id} was closed on {current.closed_on}")

    with _connect() as db:
        db.execute("UPDATE maintenance_jobs SET closed_on = ?, outcome = ? WHERE id = ?",
                   (day.isoformat(), outcome, job_id))


def finish(job_id: int, author: str, what_was_done: str, day: date) -> None:
    """Close a job that has been done.

    Side effects: database
    """
    if not what_was_done.strip():
        raise MaintenanceError("say what was done")

    _close(job_id, day, "done")
    add_note(job_id, author, what_was_done, day)


def drop(job_id: int, author: str, why: str, day: date) -> None:
    """Close a job that will not be done.

    After a cleat tore out and injured someone, the surveyor asked for every report ever made
    about that pontoon, also the ones judged not worth doing. A job nobody will do is closed
    with its reason, never deleted.

    Side effects: database
    """
    if not why.strip():
        raise MaintenanceError("say why")

    _close(job_id, day, "dropped")
    add_note(job_id, author, why, day)


def closed_pontoons() -> list[str]:
    """Pontoons nobody may walk on until a dangerous job is done.

    The liability insurer covers falls on a pontoon only if it was roped off from the moment a
    danger was reported. A pontoon with any open danger job counts as closed, however small the
    fault looks.

    Side effects: database
    """
    return sorted({j.pontoon for j in jobs() if j.severity == "danger" and not j.closed_on})


def is_overdue(job: Job, today: date) -> bool:
    """Whether an open job has passed its target time.

    Side effects: none
    """
    return job.closed_on is None and (today - job.opened_on).days > TARGET_DAYS[job.severity]


def work_list(today: date) -> list[str]:
    """Open jobs, the most urgent first.

    Side effects: database
    """
    waiting = sorted((j for j in jobs() if not j.closed_on),
                     key=lambda j: (-SEVERITIES.index(j.severity), j.opened_on, j.id))

    return [f"{j.id:>4} {j.pontoon} {j.severity:<6} {j.title}"
            f"{' (overdue)' if is_overdue(j, today) else ''}" for j in waiting]
