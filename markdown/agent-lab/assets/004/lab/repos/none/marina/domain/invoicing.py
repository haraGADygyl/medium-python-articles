"""Invoices: what is on them and how they look."""

import hashlib
from datetime import date

from marina.domain.metering import billable_kwh, power_cost
from marina.models import Booking, Invoice


def draft(number: str, booking: Booking, meter_end: int, issued_on: date) -> Invoice:
    """The invoice for a finished stay."""
    nights = (booking.departure - booking.arrival).days
    kwh = billable_kwh(booking.meter_start, meter_end)
    lines = (
        (f"Berth {booking.berth}, {nights} nights", booking.price_cents),
        (f"Shore power, {kwh} kWh", power_cost(kwh)),
    )

    return Invoice(number, booking.id, booking.member_id, issued_on, lines)


def euros(cents: int) -> str:
    """Format an amount."""
    sign = "-" if cents < 0 else ""

    return f"{sign}{abs(cents) // 100}.{abs(cents) % 100:02d}"


def render(invoice: Invoice) -> str:
    """The invoice as text."""
    rows = [f"INVOICE {invoice.number}", f"Issued {invoice.issued_on.isoformat()}", ""]
    rows += [f"{text:<40}{euros(cents):>10}" for text, cents in invoice.lines]
    rows += ["", f"{'Total':<40}{euros(invoice.total):>10}"]

    return "\n".join(rows)


def checksum(invoice: Invoice) -> str:
    """Fingerprint of the rendered invoice."""
    return hashlib.sha256(render(invoice).encode()).hexdigest()
