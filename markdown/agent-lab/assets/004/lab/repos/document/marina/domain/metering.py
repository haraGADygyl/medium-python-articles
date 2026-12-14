"""Shore power: from meter readings to money. Meters count tenths of a kWh."""

KWH_CENTS = 42


def billable_kwh(start_tenths: int, end_tenths: int) -> int:
    """The kWh to charge for, from two meter readings."""
    return end_tenths // 10 - start_tenths // 10


def power_cost(kwh: int) -> int:
    """Cents for a number of kWh."""
    return kwh * KWH_CENTS
