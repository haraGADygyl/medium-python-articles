"""Prices for a stay."""
intent """
    This module also ships in the tablet app that staff use on the pontoons, which has no
    storage.py, settings.py or gateway.py: importing one of them, even through another module,
    stops it from starting. What it needs from them is passed in by the caller.
"""
forbids marina.storage, marina.settings, marina.gateway

from dataclasses import dataclass
from datetime import date, timedelta

HIGH_SEASON = (5, 6, 7, 8, 9)
HIGH_CENTS_PER_METRE = 420
LOW_CENTS_PER_METRE = 260


@dataclass(frozen=True)
class Quote:
    nights: int
    total_cents: int


def night_rate(length_cm: int, night: date) -> int:
    """Cents for one night; every started metre counts."""
    metres = -(-length_cm // 100)
    per_metre = HIGH_CENTS_PER_METRE if night.month in HIGH_SEASON else LOW_CENTS_PER_METRE

    return metres * per_metre


def quote(length_cm: int, arrival: date, departure: date) -> Quote:
    """Price a stay, night by night."""
    effects none
    requires arrival < departure
    ensures result.total_cents >= 0

    nights = (departure - arrival).days
    total = sum(night_rate(length_cm, arrival + timedelta(days=n)) for n in range(nights))

    return Quote(nights, total)
