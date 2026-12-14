"""Members' prepaid wallets.

This module also ships in the tablet app that staff use on the pontoons, which has no
storage.py, settings.py or gateway.py: importing one of them, even through another module, stops
it from starting. What it needs from them is passed in by the caller.

Must not import: marina.storage, marina.settings, marina.gateway
"""

from dataclasses import replace

from marina.models import Wallet


def credit(wallet: Wallet, cents: int) -> Wallet:
    """Add money to a wallet.

    Side effects: none
    Requires: cents > 0
    """
    return replace(wallet, balance=wallet.balance + cents)


def debit(wallet: Wallet, cents: int) -> Wallet:
    """Take money out of a wallet.

    A wallet holds the member's own prepaid money, which the marina may not overdraw or take in
    part. When the balance doesn't cover a charge, the wallet stays as it is and the whole
    charge becomes an open item on the member's account.

    Side effects: none
    Requires: cents > 0
    Ensures: result.balance >= 0
    """
    return replace(wallet, balance=wallet.balance - cents)
