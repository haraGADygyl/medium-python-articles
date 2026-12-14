"""Which boat can lie where."""

__intent__ = (
    "This module also ships in the tablet app that staff use on the pontoons, which has no "
    "storage.py, settings.py or gateway.py: importing one of them, even through another "
    "module, stops it from starting. What it needs from them is passed in by the caller."
)
__forbids__ = ("marina.storage", "marina.settings", "marina.gateway")

from dataclasses import replace

from pact import effects, intent, requires

from marina.models import Berth, Boat, Booking

KEEL_CLEARANCE_CM = 30


@effects()
def fits(boat: Boat, berth: Berth) -> bool:
    """Whether the boat can lie in the berth."""
    long_enough = boat.length_cm <= berth.length_cm
    deep_enough = boat.draft_cm + KEEL_CLEARANCE_CM <= berth.low_water_cm

    return long_enough and deep_enough


@intent(
    "A boat in a berth that is too short or too shallow hits the pontoon or the bottom at low "
    "water, and the marina pays for the hull. Every change of berth goes through this "
    "function, and the caller refuses the change when the boat doesn't fit."
)
@effects()
@requires(lambda boat, berth: fits(boat, berth))
def assign(booking: Booking, boat: Boat, berth: Berth) -> Booking:
    """Put a booking in a berth."""
    return replace(booking, berth=berth.code)
