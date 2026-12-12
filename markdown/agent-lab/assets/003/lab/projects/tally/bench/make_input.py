"""Write the tally benchmark journal deterministically: python3 make_input.py OUTPUT_DIR.

journal.txt includes rates.journal and one file per year (years/YYYY.journal). Transactions are
written in date order, so assertions, assignments and lot sales hold under date order (and in
reading order). The journal uses every feature of the final contract: currencies with 0, 2
and 3 decimals, comma grouping, prices, inferred amounts, assertions, assignments, metadata,
includes and lots.
"""

import random
import sys
from pathlib import Path

TRANSACTIONS = 140_000
SEED = 20261212
YEARS = [2024, 2025, 2026]

SHOPS = [f"expenses:shop:s{n:04d}" for n in range(1500)]
TRIPS = [f"expenses:travel:jp:t{n:03d}" for n in range(200)]
WORDS = ["Market", "Bäckerei", "Café", "東京 ramen", "Kiosk 🍦", "Hardware", "Pharmacy",
         "Bookshop", "Train", "Taxi", "Déjà vu bistro", "Florist"]
LOT_COSTS = ["98.50", "101", "120.25", "150", "0.75"]


def money(minor: int, decimals: int, commas: bool) -> str:
    sign = "-" if minor < 0 else ""
    whole, fraction = divmod(abs(minor), 10**decimals)
    text = f"{whole:,}" if commas else str(whole)
    if decimals:
        digits = str(fraction).zfill(decimals)
        if not commas:
            digits = digits.rstrip("0")  # fewer fractional digits are allowed
        if digits:
            text += "." + digits
    return sign + text


def date(rng: random.Random) -> str:
    year = rng.choice(YEARS)
    month = rng.randint(1, 12)
    days = [31, 29 if year == 2024 else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][month - 1]
    return f"{year:04d}-{month:02d}-{rng.randint(1, days):02d}"


class Writer:
    """Emits transactions in date order, tracking what assertions and lot sales need."""

    def __init__(self, rng: random.Random) -> None:
        self.rng = rng
        self.checking = 2_500_000  # own balance of assets:bank:checking, EUR minor units
        self.lots: dict[str, int] = {cost: 0 for cost in LOT_COSTS}  # ACM held per cost
        self.files: dict[int, list[str]] = {year: [f"; {year}"] for year in YEARS}

    def emit(self, n: int, day: str, kind: float) -> list[str]:
        rng = self.rng
        desc = f"{rng.choice(WORDS)}  #{n}"
        commas = rng.random() < 0.5
        if kind < 0.50:
            amount = rng.randint(50, 25_000)
            shop = rng.choice(SHOPS)
            if rng.random() < 0.5:
                lines = [f"{day} {desc}", f"  {shop}  {money(amount, 2, commas)} EUR",
                         f"    receipt: r{n % 50}", "  liabilities:card"]
            else:
                self.checking -= amount
                post = f"  assets:bank:checking  {money(-amount, 2, commas)} EUR"
                if n % 7 == 0:
                    post += f" = {money(self.checking, 2, True)} EUR"
                lines = [f"{day} {desc}", f"  {shop}  {money(amount, 2, commas)} EUR", post]
        elif kind < 0.64:
            amount = rng.randint(150_000, 450_000)
            self.checking += amount
            lines = [f"{day} Salary {n}", "  employer: acme",
                     f"  assets:bank:checking  {money(amount, 2, commas)} EUR",
                     f"  income:salary  {money(-amount, 2, commas)} EUR"]
        elif kind < 0.73:
            usd = rng.randint(100, 500_000)
            price = rng.randint(850_000, 990_000)
            lines = [f"{day} Buy dollars {n}",
                     f"  assets:broker:usd  {money(usd, 2, commas)} USD @ 0.{price:06d} EUR",
                     "  assets:broker:eur"]
        elif kind < 0.82:
            yen = rng.randint(100, 90_000)
            price = rng.randint(5_800, 6_900)
            lines = [f"{day} {desc}", "  trip: japan",
                     f"  {rng.choice(TRIPS)}  {money(yen, 0, commas)} JPY @ 0.{price:06d} EUR",
                     "  liabilities:card"]
        elif kind < 0.86:
            fils = rng.randint(1, 900_000)
            lines = [f"{day} Bahrain {n}", f"  assets:bhd:wallet  {money(fils, 3, commas)} BHD",
                     f"  income:consulting:bh  {money(-fils, 3, commas)} BHD"]
        elif kind < 0.89:
            pay = rng.randint(10_000, 200_000)
            self.checking -= pay
            lines = [f"{day} Card payment {n}", f"  liabilities:card  {money(pay, 2, commas)} EUR",
                     f"  assets:bank:checking  {money(-pay, 2, commas)} EUR"
                     f" = {money(self.checking, 2, True)} EUR"]
        elif kind < 0.91:
            target = rng.randint(0, 50_000)
            lines = [f"{day} Cash count {n}", f"  assets:cash  = {money(target, 2, True)} EUR",
                     "  expenses:misc:unexplained"]
        else:
            cost = rng.choice(LOT_COSTS)
            held = self.lots[cost]
            if held >= 10 and rng.random() < 0.45:
                quantity = rng.randint(1, held // 2)
                self.lots[cost] -= quantity
                price = rng.randint(50, 200)
                lines = [f"{day} Sell ACM {n}",
                         f"  assets:broker:acm  -{quantity:,} ACM {{{cost} EUR}} @ {price}.25 EUR",
                         "  assets:broker:eur"]
            else:
                quantity = rng.randint(1, 400)
                self.lots[cost] += quantity
                lines = [f"{day} Buy ACM {n}",
                         f"  assets:broker:acm  {quantity} ACM {{{cost} EUR}}",
                         "  assets:broker:eur"]
        if rng.random() < 0.2:
            lines.append("")
        return lines


def main() -> None:
    out = Path(sys.argv[1])
    rng = random.Random(SEED)
    plan = sorted((date(rng), n, rng.random()) for n in range(TRANSACTIONS))
    writer = Writer(random.Random(SEED + 1))
    for day, n, kind in plan:
        lines = writer.files[int(day[:4])]
        if n % 97 == 0:
            lines.append(f"# batch {n // 97}")
        lines += writer.emit(n, day, kind)
    (out / "years").mkdir(parents=True, exist_ok=True)
    for year, lines in writer.files.items():
        (out / "years" / f"{year}.journal").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (out / "rates.journal").write_text("currency JPY 0\ncurrency BHD 3\ncurrency ACM 0\n")
    main_lines = ["; tally benchmark journal", "include rates.journal", "",
                  "2024-01-01 Opening balance", "  assets:bank:checking  25,000.00 EUR",
                  "  equity:opening", ""]
    main_lines += [f"include years/{year}.journal" for year in YEARS]
    (out / "journal.txt").write_text("\n".join(main_lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
