"""Members' prepaid wallets."""

from dataclasses import replace

from marina.models import Wallet


def credit(wallet: Wallet, cents: int) -> Wallet:
    """Add money to a wallet."""
    return replace(wallet, balance=wallet.balance + cents)


def debit(wallet: Wallet, cents: int) -> Wallet:
    """Take money out of a wallet."""
    return replace(wallet, balance=wallet.balance - cents)
