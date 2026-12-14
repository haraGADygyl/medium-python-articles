"""The records the marina keeps. Lengths are in centimetres, money in cents."""

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class Member:
    id: int
    name: str
    phone: str


@dataclass(frozen=True)
class Boat:
    name: str
    member_id: int
    length_cm: int
    draft_cm: int


@dataclass(frozen=True)
class Berth:
    code: str
    length_cm: int
    low_water_cm: int
    meter_tenths: int


@dataclass(frozen=True)
class Booking:
    id: int
    boat: str
    member_id: int
    berth: str
    arrival: date
    departure: date
    price_cents: int
    meter_start: int


@dataclass(frozen=True)
class Wallet:
    member_id: int
    balance: int


@dataclass(frozen=True)
class Invoice:
    number: str
    booking_id: int
    member_id: int
    berth: str
    issued_on: date
    lines: tuple[tuple[str, int], ...]

    @property
    def total(self) -> int:
        return sum(cents for _, cents in self.lines)
