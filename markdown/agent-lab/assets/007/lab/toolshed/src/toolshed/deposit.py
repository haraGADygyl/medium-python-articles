"""Deposits: what a borrower leaves behind and what they get back."""

SMALLEST = 1_000
LARGEST = 20_000
SIGNATURE_FROM = 100_000
FORGIVEN_BELOW = 100


def deposit(value_cents: int) -> int:
    """Work out the deposit for a tool."""
    if value_cents < 0:
        raise ValueError("amounts can't be negative")
    euros = value_cents // 500
    return max(SMALLEST, min(LARGEST, euros * 100))


def needs_signature(value_cents: int) -> bool:
    """Tell whether a second member has to sign for a tool."""
    if value_cents < 0:
        raise ValueError("amounts can't be negative")
    return value_cents >= SIGNATURE_FROM


def total_deposit(values_cents: list[int]) -> int:
    """Work out the deposit for several tools borrowed at once."""
    deposits = [deposit(value) for value in values_cents]
    if len(deposits) >= 3:
        deposits.remove(min(deposits))
    return sum(deposits)


def refund(deposit_cents: int, damage_cents: int = 0) -> int:
    """Work out what is paid back when a tool is returned."""
    if deposit_cents < 0 or damage_cents < 0:
        raise ValueError("amounts can't be negative")
    if damage_cents < FORGIVEN_BELOW:
        return deposit_cents
    return max(0, deposit_cents - damage_cents)


def shortfall(deposit_cents: int, damage_cents: int) -> int:
    """Work out the damage that the deposit doesn't cover."""
    if deposit_cents < 0 or damage_cents < 0:
        raise ValueError("amounts can't be negative")
    return max(0, damage_cents - deposit_cents)
