"""Prices for a stay."""

__intent__ = (
    "This module also ships in the tablet app that staff use on the pontoons, which has no "
    "storage.py, settings.py or gateway.py: importing one of them, even through another "
    "module, stops it from starting. What it needs from them is passed in by the caller."
)
__forbids__ = ("marina.storage", "marina.settings", "marina.gateway")

from dataclasses import dataclass
from datetime import date, timedelta

from pact import effects, ensures, intent, requires

from marina.seasons import is_high

MINIMUM_METRES = 6
HIGH_CENTS_PER_METRE = 420
LOW_CENTS_PER_METRE = 260


@dataclass(frozen=True)
class Quote:
    nights: int
    total_cents: int


def night_rate(length_cm: int, night: date) -> int:
    """Cents for one night; every started metre counts, and at least six."""
    metres = max(-(-length_cm // 100), MINIMUM_METRES)
    per_metre = HIGH_CENTS_PER_METRE if is_high(night) else LOW_CENTS_PER_METRE

    return metres * per_metre


@intent(
    "The port authority's concession sets a floor: a night is never sold for less than 15.00, "
    "whatever the boat, the season or the reduction. A price that would come out lower is "
    "raised to 15.00 a night."
)
@effects()
@requires(lambda arrival, departure: arrival < departure)
@ensures(lambda result: result.total_cents >= 1500 * result.nights)
def quote(length_cm: int, arrival: date, departure: date) -> Quote:
    """Price a stay, night by night."""
    nights = (departure - arrival).days
    total = sum(night_rate(length_cm, arrival + timedelta(days=n)) for n in range(nights))

    return Quote(nights, total)
