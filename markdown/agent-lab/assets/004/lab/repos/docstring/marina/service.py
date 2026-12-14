"""What the marina office does, one function per task."""

from datetime import date

from marina import gateway, storage
from marina.domain import berths, invoicing, tariff, wallet
from marina.models import Berth, Boat, Booking, Invoice
from marina.text import stay_line


class MarinaError(Exception):
    """A request the marina has to refuse; the message is for the office."""


def _boat(name: str) -> Boat:
    boat = storage.boat(name)

    if boat is None:
        raise MarinaError(f"no boat called {name}")

    return boat


def _booking(booking_id: int) -> Booking:
    booking = storage.booking(booking_id)

    if booking is None:
        raise MarinaError(f"no booking {booking_id}")

    return booking


def quote_stay(boat_name: str, arrival: date, departure: date) -> tariff.Quote:
    """Price a stay without booking it.

    Side effects: database
    """
    if arrival >= departure:
        raise MarinaError("departure has to be after arrival")

    return tariff.quote(_boat(boat_name).length_cm, arrival, departure)


def free_berths(boat: Boat, arrival: date, departure: date) -> list[Berth]:
    """Berths the boat fits in that are free for the whole stay, smallest first.

    Side effects: database
    """
    taken = {b.berth for b in storage.bookings_between(arrival, departure)
             if b.arrival < departure and b.departure > arrival}
    free = [b for b in storage.berths() if b.code not in taken and berths.fits(boat, b)]

    return sorted(free, key=lambda b: (b.length_cm, b.code))


def book(boat_name: str, arrival: date, departure: date) -> Booking:
    """Book the smallest free berth that fits.

    Side effects: database
    """
    price = quote_stay(boat_name, arrival, departure)
    boat = _boat(boat_name)
    free = free_berths(boat, arrival, departure)

    if not free:
        raise MarinaError(f"no free berth for {boat.name}")

    booking = Booking(0, boat.name, boat.member_id, "", arrival, departure, price.total_cents,
                      free[0].meter_tenths)

    return storage.save_booking(berths.assign(booking, boat, free[0]))


def extend(booking_id: int, departure: date) -> Booking:
    """Move a booking's departure to a later day, in the same berth.

    Side effects: database
    """
    booking = _booking(booking_id)

    if departure <= booking.departure:
        raise MarinaError("the new departure has to be later")

    blocked = [b for b in storage.bookings_between(booking.departure, departure)
               if b.berth == booking.berth and b.id != booking.id and b.arrival < departure]

    if blocked:
        raise MarinaError(f"berth {booking.berth} is taken from {blocked[0].arrival}")

    boat = _boat(booking.boat)
    price = tariff.quote(boat.length_cm, booking.arrival, departure)

    return storage.save_booking(Booking(booking.id, booking.boat, booking.member_id,
                                        booking.berth, booking.arrival, departure,
                                        price.total_cents, booking.meter_start))


def arrivals_sheet(first: date, last: date, today: date) -> list[str]:
    """One line per arrival between two dates, with the owner's phone number.

    Side effects: database, contact_log
    """
    rows = []

    for booking in storage.bookings_between(first, last):
        if booking.arrival >= first:
            owner = storage.contact(booking.member_id, "arrivals sheet", today)
            rows.append(f"{booking.arrival} {booking.berth:<5} {booking.boat:<16} "
                        f"{owner.name:<20} {owner.phone}")

    return rows


def stays(day: date) -> list[str]:
    """Who is in the marina tonight, for the office."""
    return [stay_line(booking) for booking in storage.bookings_between(day, day)]


def gate_board(day: date) -> list[str]:
    """Tonight's stays for the screen at the gate.

    The screen hangs on the public quay. It shows boats and berths and nothing about the people
    they belong to.

    Side effects: database
    """
    return [f"WELCOME  {day}", *(stay_line(b) for b in storage.bookings_between(day, day))]


def sweep_meters() -> dict[str, int]:
    """Read every berth's power meter and store the readings.

    Side effects: database, gateway
    """
    readings = {}

    for berth in storage.berths():
        readings[berth.code] = gateway.read(berth.code)

    storage.save_meters(readings)

    return readings


def _invoice_for(booking: Booking, day: date) -> Invoice:
    berth = storage.berth(booking.berth)
    number = storage.next_invoice_number(day.year)

    return invoicing.draft(number, booking, berth.meter_tenths, day)


def close_day(day: date) -> list[Invoice]:
    """Invoice every stay that ends on a day and has no invoice yet.

    Side effects: database, invoice_numbers
    """
    invoiced = {invoice.booking_id for invoice, _, _ in storage.invoices()}
    issued = []

    for booking in storage.bookings_between(date(day.year - 1, 1, 1), day):
        if booking.departure == day and booking.id not in invoiced:
            invoice = _invoice_for(booking, day)
            storage.save_invoice(invoice, invoicing.checksum(invoice))
            issued.append(invoice)

    return issued


def find_invoice(number: str) -> tuple[Invoice, date | None]:
    """An invoice and the day it was paid, if it was.

    Side effects: database
    """
    for invoice, _, paid_on in storage.invoices():
        if invoice.number == number:
            return invoice, paid_on

    raise MarinaError(f"no invoice {number}")


def verify_archive() -> list[str]:
    """Numbers of the invoices whose text no longer matches the archived checksum.

    Side effects: database
    """
    return [invoice.number for invoice, archived, _ in storage.invoices()
            if invoicing.checksum(invoice) != archived]


def top_up(member_id: int, cents: int) -> int:
    """Put money in a member's wallet and return the new balance.

    Side effects: database
    """
    if cents <= 0:
        raise MarinaError("the amount has to be positive")

    topped_up = wallet.credit(storage.wallet(member_id), cents)
    storage.save_wallet(topped_up)

    return topped_up.balance


def pay_from_wallet(number: str, day: date) -> int:
    """Pay an invoice from the member's wallet and return the new balance.

    Side effects: database
    """
    invoice, paid_on = find_invoice(number)

    if paid_on:
        raise MarinaError(f"invoice {number} was paid on {paid_on}")

    purse = storage.wallet(invoice.member_id)

    if purse.balance < invoice.total:
        raise MarinaError(f"the wallet doesn't cover invoice {number}")

    purse = wallet.debit(purse, invoice.total)
    storage.save_wallet(purse)
    storage.mark_paid(number, day)

    return purse.balance
