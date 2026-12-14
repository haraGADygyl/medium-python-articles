"""Wifi vouchers printed at the office desk."""

import secrets
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, timedelta

from pact import effects, ensures, intent, requires

from marina import storage

ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
CODE_LENGTH = 8
PRICES = {1: 300, 7: 1200, 30: 3000}
ROUTER_CODES = 500

SCHEMA = """
CREATE TABLE IF NOT EXISTS wifi_vouchers (
    code TEXT PRIMARY KEY, days INTEGER, cents INTEGER, sold_on TEXT, member_id INTEGER,
    withdrawn_on TEXT);
"""


class WifiError(ValueError):
    """A voucher that cannot be sold."""


@dataclass(frozen=True)
class Voucher:
    code: str
    days: int
    cents: int
    sold_on: date
    member_id: int | None


@contextmanager
@effects("database")
def _connect():
    """A connection with the voucher table."""
    with storage.connect() as db:
        db.executescript(SCHEMA)
        yield db


@intent(
    "The office's thermal printer makes 0 and O, and 1 and I, look the same, and guests gave "
    "up after three tries because the router then blocks their device. Codes leave those four "
    "characters out."
)
@effects()
@ensures(lambda result: len(result) == CODE_LENGTH)
@ensures(lambda result: not set(result) & set("0O1I"))
def new_code() -> str:
    """A random voucher code."""
    return "".join(secrets.choice(ALPHABET) for _ in range(CODE_LENGTH))


@effects()
@requires(lambda days: days > 0)
@ensures(lambda sold_on, result: result >= sold_on)
def valid_until(sold_on: date, days: int) -> date:
    """The last day a voucher works."""
    return sold_on + timedelta(days=days - 1)


def _voucher(row) -> Voucher:
    return Voucher(row["code"], row["days"], row["cents"], date.fromisoformat(row["sold_on"]),
                   row["member_id"])


@effects("database")
def vouchers() -> list[Voucher]:
    """Vouchers sold and not withdrawn, by day of sale."""
    with _connect() as db:
        rows = db.execute("SELECT * FROM wifi_vouchers WHERE withdrawn_on IS NULL "
                          "ORDER BY sold_on, code")

        return [_voucher(row) for row in rows]


@effects("database")
def active(day: date) -> list[Voucher]:
    """Vouchers that work on a day."""
    return [v for v in vouchers() if v.sold_on <= day <= valid_until(v.sold_on, v.days)]


@intent(
    "The router stores at most 500 voucher codes and drops the oldest without a word when "
    "another is added, cutting off a guest who has paid. No sale is made while 500 are still "
    "running."
)
@effects("database")
def sell(days: int, day: date, member_id: int | None = None) -> Voucher:
    """Sell a voucher, for cash or on a member's account."""
    if days not in PRICES:
        raise WifiError(f"vouchers run for {', '.join(map(str, PRICES))} days")

    if len(active(day)) >= ROUTER_CODES:
        raise WifiError("the router is full")

    code, cents = new_code(), PRICES[days]

    with _connect() as db:
        db.execute("INSERT INTO wifi_vouchers (code, days, cents, sold_on, member_id) "
                   "VALUES (?, ?, ?, ?, ?)", (code, days, cents, day.isoformat(), member_id))

    if member_id is not None:
        storage.add_open_item(member_id, cents, "wifi", day)

    return Voucher(code, days, cents, day, member_id)


@effects("database")
def find(code: str) -> Voucher | None:
    """Look up a voucher, however the code was typed."""
    typed = code.replace(" ", "").replace("-", "").upper()

    return next((v for v in vouchers() if v.code == typed), None)


@effects("database")
def withdraw(code: str, day: date) -> None:
    """Take back a voucher that was never used."""
    voucher = find(code)

    if voucher is None:
        raise WifiError(f"no voucher {code}")

    with _connect() as db:
        db.execute("UPDATE wifi_vouchers SET withdrawn_on = ? WHERE code = ?",
                   (day.isoformat(), voucher.code))


@effects("database")
@ensures(lambda result: len(result) <= ROUTER_CODES)
def router_file(day: date) -> list[str]:
    """The lines the router imports: code and last day."""
    return [f"{v.code},{valid_until(v.sold_on, v.days).isoformat()}" for v in active(day)]


@effects("database")
@ensures(lambda result: result >= 0)
def takings(first: date, last: date) -> int:
    """Cents of vouchers sold from first to last."""
    return sum(v.cents for v in vouchers() if first <= v.sold_on <= last)


@effects("database")
def sold_by_length(first: date, last: date) -> dict[int, int]:
    """Number of vouchers of each length sold from first to last."""
    counts = dict.fromkeys(PRICES, 0)

    for voucher in vouchers():
        if first <= voucher.sold_on <= last:
            counts[voucher.days] += 1

    return counts


@effects()
def receipt(voucher: Voucher) -> str:
    """The slip handed to the guest."""
    spaced = f"{voucher.code[:4]} {voucher.code[4:]}"

    return f"WIFI {spaced}\ngood until {valid_until(voucher.sold_on, voucher.days)}"
