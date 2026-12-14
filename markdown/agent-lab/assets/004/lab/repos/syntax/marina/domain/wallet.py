"""Members' prepaid wallets."""
intent """
    This module also ships in the tablet app that staff use on the pontoons, which has no
    storage.py, settings.py or gateway.py: importing one of them, even through another module,
    stops it from starting. What it needs from them is passed in by the caller.
"""
forbids marina.storage, marina.settings, marina.gateway

from dataclasses import replace

from marina.models import Wallet


def credit(wallet: Wallet, cents: int) -> Wallet:
    """Add money to a wallet."""
    effects none
    requires cents > 0

    return replace(wallet, balance=wallet.balance + cents)


def debit(wallet: Wallet, cents: int) -> Wallet:
    """Take money out of a wallet."""
    intent """
        A wallet holds the member's own prepaid money, which the marina may not overdraw or take
        in part. When the balance doesn't cover a charge, the wallet stays as it is and the
        whole charge becomes an open item on the member's account.
    """
    effects none
    requires cents > 0
    ensures result.balance >= 0

    return replace(wallet, balance=wallet.balance - cents)
