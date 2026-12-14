"""Which boat can lie where."""
intent """
    This module also ships in the tablet app that staff use on the pontoons, which has no
    storage.py, settings.py or gateway.py: importing one of them, even through another module,
    stops it from starting. What it needs from them is passed in by the caller.
"""
forbids marina.storage, marina.settings, marina.gateway

from dataclasses import replace

from marina.models import Berth, Boat, Booking

KEEL_CLEARANCE_CM = 30


def fits(boat: Boat, berth: Berth) -> bool:
    """Whether the boat can lie in the berth."""
    effects none

    long_enough = boat.length_cm <= berth.length_cm
    deep_enough = boat.draft_cm + KEEL_CLEARANCE_CM <= berth.low_water_cm

    return long_enough and deep_enough


def assign(booking: Booking, boat: Boat, berth: Berth) -> Booking:
    """Put a booking in a berth."""
    intent """
        A boat in a berth that is too short or too shallow hits the pontoon or the bottom at low
        water, and the marina pays for the hull. Every change of berth goes through this
        function, and the caller refuses the change when the boat doesn't fit.
    """
    effects none
    requires fits(boat, berth)

    return replace(booking, berth=berth.code)
