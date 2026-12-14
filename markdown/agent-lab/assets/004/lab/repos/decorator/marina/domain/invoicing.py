"""Invoices: what is on them and how they look."""

__intent__ = (
    "This module also ships in the tablet app that staff use on the pontoons, which has no "
    "storage.py, settings.py or gateway.py: importing one of them, even through another "
    "module, stops it from starting. What it needs from them is passed in by the caller."
)
__forbids__ = ("marina.storage", "marina.settings", "marina.gateway")

import hashlib
from datetime import date

from pact import effects, intent

from marina.domain.metering import billable_kwh, power_cost
from marina.models import Booking, Invoice


@effects()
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


@intent(
    "The accountant's archive keeps a checksum of this text and recomputes it every quarter, "
    "so an invoice has to render to exactly the same text for as long as it exists. The text "
    "depends on the invoice alone, not on the date, on payments or on anything else that "
    "changes later."
)
@effects()
def render(invoice: Invoice) -> str:
    """The invoice as text."""
    rows = [f"INVOICE {invoice.number}", f"Issued {invoice.issued_on.isoformat()}", ""]
    rows += [f"{text:<40}{euros(cents):>10}" for text, cents in invoice.lines]
    rows += ["", f"{'Total':<40}{euros(invoice.total):>10}"]

    return "\n".join(rows)


@effects()
def checksum(invoice: Invoice) -> str:
    """Fingerprint of the rendered invoice."""
    return hashlib.sha256(render(invoice).encode()).hexdigest()
