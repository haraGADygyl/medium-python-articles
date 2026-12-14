"""Shore power: from meter readings to money. Meters count tenths of a kWh."""
intent """
    This module also ships in the tablet app that staff use on the pontoons, which has no
    storage.py, settings.py or gateway.py: importing one of them, even through another module,
    stops it from starting. What it needs from them is passed in by the caller.
"""
forbids marina.storage, marina.settings, marina.gateway

KWH_CENTS = 42


def billable_kwh(start_tenths: int, end_tenths: int) -> int:
    """The kWh to charge for, from two meter readings."""
    intent """
        The marina's resale permit only allows whole kWh to be charged, as the difference
        between the two readings with their decimals cut off. The amount charged has to follow
        from that even where a more exact usage is known or shown.
    """
    effects none
    requires start_tenths <= end_tenths
    ensures result >= 0

    return end_tenths // 10 - start_tenths // 10


def power_cost(kwh: int) -> int:
    """Cents for a number of kWh."""
    effects none
    ensures result >= 0

    return kwh * KWH_CENTS
