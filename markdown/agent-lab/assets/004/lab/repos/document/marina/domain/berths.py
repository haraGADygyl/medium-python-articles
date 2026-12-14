"""Which boat can lie where."""

from dataclasses import replace

from marina.models import Berth, Boat, Booking

KEEL_CLEARANCE_CM = 30


def fits(boat: Boat, berth: Berth) -> bool:
    """Whether the boat can lie in the berth."""
    long_enough = boat.length_cm <= berth.length_cm
    deep_enough = boat.draft_cm + KEEL_CLEARANCE_CM <= berth.low_water_cm

    return long_enough and deep_enough


def assign(booking: Booking, boat: Boat, berth: Berth) -> Booking:
    """Put a booking in a berth."""
    return replace(booking, berth=berth.code)
