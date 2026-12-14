"""Laundry tokens: sales, the machine's hopper and wash starts."""

from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date

from marina import storage

TOKEN_CENTS = 450
HOPPER_TOKENS = 40
QUIET_FROM = 22
QUIET_UNTIL = 7
MACHINES = ("washer-1", "washer-2", "dryer-1")
MAX_SALE = 10

SCHEMA = """
CREATE TABLE IF NOT EXISTS laundry_sales (
    id INTEGER PRIMARY KEY, member_id INTEGER, tokens INTEGER, cents INTEGER, sold_on TEXT);
CREATE TABLE IF NOT EXISTS laundry_starts (
    id INTEGER PRIMARY KEY, machine TEXT, day TEXT, hour INTEGER);
CREATE TABLE IF NOT EXISTS laundry_hoppers (machine TEXT PRIMARY KEY, tokens INTEGER);
CREATE TABLE IF NOT EXISTS laundry_faults (
    id INTEGER PRIMARY KEY, machine TEXT, note TEXT, reported_on TEXT, fixed_on TEXT);
"""


class LaundryError(ValueError):
    """A laundry request that has to be refused."""


@dataclass(frozen=True)
class Sale:
    id: int
    member_id: int
    tokens: int
    cents: int
    sold_on: date


@dataclass(frozen=True)
class Fault:
    id: int
    machine: str
    note: str
    reported_on: date


@contextmanager
def _connect():
    """A connection with the laundry's tables.

    Side effects: database
    """
    with storage.connect() as db:
        db.executescript(SCHEMA)
        yield db


def _machine(name: str) -> str:
    if name not in MACHINES:
        raise LaundryError(f"no machine called {name}")

    return name


def price(tokens: int) -> int:
    """Cents for a number of tokens.

    Side effects: none
    Requires: tokens > 0
    Ensures: result > 0
    """
    return tokens * TOKEN_CENTS


def sell(member_id: int, tokens: int, day: date) -> Sale:
    """Sell tokens on a member's account.

    Side effects: database
    """
    if not 0 < tokens <= MAX_SALE:
        raise LaundryError(f"between 1 and {MAX_SALE} tokens at a time")

    cents = price(tokens)

    with _connect() as db:
        new_id = db.execute("INSERT INTO laundry_sales (member_id, tokens, cents, sold_on) "
                            "VALUES (?, ?, ?, ?)",
                            (member_id, tokens, cents, day.isoformat())).lastrowid

    storage.add_open_item(member_id, cents, "laundry tokens", day)

    return Sale(new_id, member_id, tokens, cents, day)


def hopper(machine: str) -> int:
    """Tokens now in a machine.

    Side effects: database
    """
    with _connect() as db:
        row = db.execute("SELECT tokens FROM laundry_hoppers WHERE machine = ?",
                         (_machine(machine),)).fetchone()

    return row["tokens"] if row else 0


def _save_hopper(machine: str, tokens: int) -> None:
    with _connect() as db:
        db.execute("INSERT INTO laundry_hoppers VALUES (?, ?) "
                   "ON CONFLICT (machine) DO UPDATE SET tokens = excluded.tokens",
                   (machine, tokens))


def empty_hopper(machine: str) -> int:
    """Take the tokens out of a machine and return how many there were.

    Side effects: database
    """
    found = hopper(machine)
    _save_hopper(machine, 0)

    return found


def faults() -> list[Fault]:
    """Faults not yet fixed, oldest first.

    Side effects: database
    """
    with _connect() as db:
        rows = db.execute("SELECT * FROM laundry_faults WHERE fixed_on IS NULL ORDER BY id")

        return [Fault(row["id"], row["machine"], row["note"],
                      date.fromisoformat(row["reported_on"])) for row in rows]


def report_fault(machine: str, note: str, day: date) -> int:
    """Record that a machine is broken.

    Side effects: database
    """
    with _connect() as db:
        return db.execute("INSERT INTO laundry_faults (machine, note, reported_on) "
                          "VALUES (?, ?, ?)",
                          (_machine(machine), note, day.isoformat())).lastrowid


def fix_fault(fault_id: int, day: date) -> None:
    """Close a fault.

    Side effects: database
    """
    with _connect() as db:
        changed = db.execute("UPDATE laundry_faults SET fixed_on = ? "
                             "WHERE id = ? AND fixed_on IS NULL",
                             (day.isoformat(), fault_id)).rowcount

    if not changed:
        raise LaundryError(f"no open fault {fault_id}")


def start(machine: str, day: date, hour: int) -> int:
    """Start a wash or a dry with one token and return the tokens in the hopper.

    The town's noise bylaw bans machines in the harbour building from 22:00 to 07:00; the flats
    above have complained to the council before, and a second fine closes the laundry. Nothing
    starts in those hours.

    Side effects: database
    Ensures: result <= HOPPER_TOKENS
    """
    if hour >= QUIET_FROM or hour < QUIET_UNTIL:
        raise LaundryError(f"no starts between {QUIET_FROM}:00 and 0{QUIET_UNTIL}:00")

    if any(fault.machine == _machine(machine) for fault in faults()):
        raise LaundryError(f"{machine} is out of order")

    inside = hopper(machine)

    if not has_room(inside):
        raise LaundryError(f"the hopper of {machine} is full")

    with _connect() as db:
        db.execute("INSERT INTO laundry_starts (machine, day, hour) VALUES (?, ?, ?)",
                   (machine, day.isoformat(), hour))

    _save_hopper(machine, inside + 1)

    return inside + 1


def has_room(tokens: int) -> bool:
    """Whether a hopper with that many tokens takes one more.

    The coin mechanism's hopper holds 40 tokens. A 41st wedges the chute and the maker's
    technician has to come from the city to open it, so a full machine is emptied before
    anything else goes in.

    Side effects: none
    Requires: tokens >= 0
    """
    return tokens < HOPPER_TOKENS


def starts_on(day: date) -> dict[str, int]:
    """How often each machine was started on a day.

    Side effects: database
    """
    with _connect() as db:
        rows = db.execute("SELECT machine, COUNT(*) AS n FROM laundry_starts WHERE day = ? "
                          "GROUP BY machine", (day.isoformat(),))

        return {row["machine"]: row["n"] for row in rows}


def takings(first: date, last: date) -> int:
    """Cents of tokens sold from first to last.

    Side effects: database
    Ensures: result >= 0
    """
    with _connect() as db:
        row = db.execute("SELECT SUM(cents) AS total FROM laundry_sales "
                         "WHERE sold_on BETWEEN ? AND ?",
                         (first.isoformat(), last.isoformat())).fetchone()

    return row["total"] or 0
