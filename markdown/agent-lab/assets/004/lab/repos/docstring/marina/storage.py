"""Everything that touches the database."""

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import date

from marina.models import Berth, Boat, Booking, Invoice, Member, Wallet

SCHEMA = """
CREATE TABLE IF NOT EXISTS members (id INTEGER PRIMARY KEY, name TEXT, phone TEXT);
CREATE TABLE IF NOT EXISTS boats (
    name TEXT PRIMARY KEY, member_id INTEGER, length_cm INTEGER, draft_cm INTEGER);
CREATE TABLE IF NOT EXISTS berths (
    code TEXT PRIMARY KEY, length_cm INTEGER, low_water_cm INTEGER, meter_tenths INTEGER);
CREATE TABLE IF NOT EXISTS bookings (
    id INTEGER PRIMARY KEY, boat TEXT, member_id INTEGER, berth TEXT, arrival TEXT,
    departure TEXT, price_cents INTEGER, meter_start INTEGER);
CREATE TABLE IF NOT EXISTS wallets (member_id INTEGER PRIMARY KEY, balance INTEGER);
CREATE TABLE IF NOT EXISTS open_items (
    id INTEGER PRIMARY KEY, member_id INTEGER, cents INTEGER, reason TEXT, created_on TEXT);
CREATE TABLE IF NOT EXISTS invoices (
    number TEXT PRIMARY KEY, booking_id INTEGER, member_id INTEGER, berth TEXT,
    issued_on TEXT, lines TEXT, checksum TEXT, paid_on TEXT);
CREATE TABLE IF NOT EXISTS counters (year INTEGER PRIMARY KEY, last INTEGER);
CREATE TABLE IF NOT EXISTS contact_log (
    id INTEGER PRIMARY KEY, member_id INTEGER, purpose TEXT, read_on TEXT);
"""


@contextmanager
def connect():
    """A connection to MARINA_DB; commits on success.

    Side effects: database
    """
    connection = sqlite3.connect(os.environ.get("MARINA_DB", "marina.db"))
    connection.row_factory = sqlite3.Row

    try:
        connection.executescript(SCHEMA)
        yield connection
        connection.commit()
    finally:
        connection.close()


# ---------------------------------------------------------------- members and boats

def add_member(name: str, phone: str) -> int:
    """Register a member with an empty wallet.

    Side effects: database
    """
    with connect() as db:
        member_id = db.execute("INSERT INTO members (name, phone) VALUES (?, ?)",
                               (name, phone)).lastrowid
        db.execute("INSERT INTO wallets VALUES (?, 0)", (member_id,))

    return member_id


def contact(member_id: int, purpose: str, on: date) -> Member:
    """A member's name and phone number.

    Phone numbers are personal data, and the privacy officer reports how often each member's was
    looked up. Every time a number is shown to someone, contact_log gets its own row, also when
    the same member comes up twice in one list.

    Side effects: database, contact_log
    """
    with connect() as db:
        row = db.execute("SELECT * FROM members WHERE id = ?", (member_id,)).fetchone()
        db.execute("INSERT INTO contact_log (member_id, purpose, read_on) VALUES (?, ?, ?)",
                   (member_id, purpose, on.isoformat()))

    return Member(**row)


def add_boat(boat: Boat) -> None:
    """Register a boat.

    Side effects: database
    """
    with connect() as db:
        db.execute("INSERT INTO boats VALUES (?, ?, ?, ?)",
                   (boat.name, boat.member_id, boat.length_cm, boat.draft_cm))


def boat(name: str) -> Boat | None:
    """Look up a boat.

    Side effects: database
    """
    with connect() as db:
        row = db.execute("SELECT * FROM boats WHERE name = ?", (name,)).fetchone()

    return Boat(**row) if row else None


# ---------------------------------------------------------------- berths

def add_berth(berth: Berth) -> None:
    """Register a berth.

    Side effects: database
    """
    with connect() as db:
        db.execute("INSERT INTO berths VALUES (?, ?, ?, ?)",
                   (berth.code, berth.length_cm, berth.low_water_cm, berth.meter_tenths))


def berths() -> list[Berth]:
    """All berths, by code.

    Side effects: database
    """
    with connect() as db:
        return [Berth(**row) for row in db.execute("SELECT * FROM berths ORDER BY code")]


def berth(code: str) -> Berth | None:
    """Look up a berth.

    Side effects: database
    """
    return next((b for b in berths() if b.code == code), None)


def save_meters(readings: dict[str, int]) -> None:
    """Store the latest meter readings by berth code.

    Side effects: database
    """
    with connect() as db:
        db.executemany("UPDATE berths SET meter_tenths = ? WHERE code = ?",
                       [(tenths, code) for code, tenths in readings.items()])


# ---------------------------------------------------------------- bookings

def _booking(row: sqlite3.Row) -> Booking:
    fields = dict(row)
    fields["arrival"] = date.fromisoformat(fields["arrival"])
    fields["departure"] = date.fromisoformat(fields["departure"])

    return Booking(**fields)


def save_booking(booking: Booking) -> Booking:
    """Insert (id 0) or update a booking.

    Side effects: database
    """
    values = (booking.boat, booking.member_id, booking.berth, booking.arrival.isoformat(),
              booking.departure.isoformat(), booking.price_cents, booking.meter_start)

    with connect() as db:
        if booking.id:
            db.execute("UPDATE bookings SET boat = ?, member_id = ?, berth = ?, arrival = ?, "
                       "departure = ?, price_cents = ?, meter_start = ? WHERE id = ?",
                       (*values, booking.id))
            return booking

        new_id = db.execute("INSERT INTO bookings (boat, member_id, berth, arrival, departure, "
                            "price_cents, meter_start) VALUES (?, ?, ?, ?, ?, ?, ?)",
                            values).lastrowid

    return Booking(new_id, booking.boat, booking.member_id, booking.berth, booking.arrival,
                   booking.departure, booking.price_cents, booking.meter_start)


def booking(booking_id: int) -> Booking | None:
    """Look up a booking.

    Side effects: database
    """
    with connect() as db:
        row = db.execute("SELECT * FROM bookings WHERE id = ?", (booking_id,)).fetchone()

    return _booking(row) if row else None


def bookings_between(first: date, last: date) -> list[Booking]:
    """Bookings that use a berth on any night from first to last, by arrival.

    Side effects: database
    """
    with connect() as db:
        rows = db.execute("SELECT * FROM bookings WHERE arrival <= ? AND departure > ? "
                          "ORDER BY arrival, id", (last.isoformat(), first.isoformat()))

        return [_booking(row) for row in rows]


def nights_booked(member_id: int, first: date, last: date) -> int:
    """Nights a member's boats stayed between two dates (last not included).

    Side effects: database
    """
    with connect() as db:
        rows = db.execute("SELECT arrival, departure FROM bookings WHERE member_id = ?",
                          (member_id,)).fetchall()

    nights = 0

    for row in rows:
        start = max(date.fromisoformat(row["arrival"]), first)
        end = min(date.fromisoformat(row["departure"]), last)
        nights += max((end - start).days, 0)

    return nights


# ---------------------------------------------------------------- money

def wallet(member_id: int) -> Wallet:
    """A member's wallet.

    Side effects: database
    """
    with connect() as db:
        row = db.execute("SELECT * FROM wallets WHERE member_id = ?", (member_id,)).fetchone()

    return Wallet(**row)


def save_wallet(wallet: Wallet) -> None:
    """Store a wallet's new balance.

    Side effects: database
    """
    with connect() as db:
        db.execute("UPDATE wallets SET balance = ? WHERE member_id = ?",
                   (wallet.balance, wallet.member_id))


def add_open_item(member_id: int, cents: int, reason: str, on: date) -> None:
    """Put an amount the member still owes on their account.

    Side effects: database
    """
    with connect() as db:
        db.execute("INSERT INTO open_items (member_id, cents, reason, created_on) "
                   "VALUES (?, ?, ?, ?)", (member_id, cents, reason, on.isoformat()))


def open_items(member_id: int) -> list[tuple[str, int]]:
    """What a member still owes: (reason, cents).

    Side effects: database
    """
    with connect() as db:
        rows = db.execute("SELECT reason, cents FROM open_items WHERE member_id = ? ORDER BY id",
                          (member_id,))

        return [(row["reason"], row["cents"]) for row in rows]


# ---------------------------------------------------------------- invoices

def next_invoice_number(year: int) -> str:
    """The next invoice number of the year.

    The tax office checks a year's invoices for gaps. Every number that was handed out has to be
    on file with its invoice for good, whatever happens to that invoice later, so a number is
    only taken for an invoice that is about to be saved.

    Side effects: database, invoice_numbers
    """
    with connect() as db:
        db.execute("INSERT INTO counters VALUES (?, 1) "
                   "ON CONFLICT (year) DO UPDATE SET last = last + 1", (year,))
        last = db.execute("SELECT last FROM counters WHERE year = ?", (year,)).fetchone()["last"]

    return f"{year}-{last:04d}"


def _invoice(row: sqlite3.Row) -> Invoice:
    lines = tuple((text, cents) for text, cents in json.loads(row["lines"]))

    return Invoice(row["number"], row["booking_id"], row["member_id"],
                   row["berth"], date.fromisoformat(row["issued_on"]), lines)


def save_invoice(invoice: Invoice, checksum: str) -> None:
    """Archive an invoice with its checksum.

    For ten years the tax office can ask for the stay behind an invoice. Once a booking has an
    invoice, the booking stays in the database as well.

    Side effects: database
    """
    with connect() as db:
        db.execute("INSERT INTO invoices VALUES (?, ?, ?, ?, ?, ?, ?, NULL)",
                   (invoice.number, invoice.booking_id, invoice.member_id, invoice.berth,
                    invoice.issued_on.isoformat(), json.dumps(invoice.lines), checksum))


def invoices() -> list[tuple[Invoice, str, date | None]]:
    """All invoices with their archived checksum and payment date.

    Side effects: database
    """
    with connect() as db:
        rows = db.execute("SELECT * FROM invoices ORDER BY number").fetchall()

    return [(_invoice(row), row["checksum"],
             date.fromisoformat(row["paid_on"]) if row["paid_on"] else None) for row in rows]


def mark_paid(number: str, on: date) -> None:
    """Record an invoice's payment.

    Side effects: database
    """
    with connect() as db:
        db.execute("UPDATE invoices SET paid_on = ? WHERE number = ?", (on.isoformat(), number))
