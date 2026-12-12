"""Write the tally benchmark journal deterministically: python3 make_input.py OUTPUT_DIR."""

import random
import sys
from pathlib import Path

TRANSACTIONS = 120_000
SEED = 20261212

SHOPS = [f"expenses:shop:s{n:04d}" for n in range(1500)]
TRIPS = [f"expenses:travel:jp:t{n:03d}" for n in range(200)]
WORDS = ["Market", "Bäckerei", "Café", "東京 ramen", "Kiosk 🍦", "Hardware", "Pharmacy",
         "Bookshop", "Train", "Taxi", "Déjà vu bistro", "Florist"]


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
    year = rng.choice([2024, 2025, 2026])
    month = rng.randint(1, 12)
    days = [31, 29 if year == 2024 else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][month - 1]
    return f"{year:04d}-{month:02d}-{rng.randint(1, days):02d}"


def main() -> None:
    out = Path(sys.argv[1]) / "journal.txt"
    rng = random.Random(SEED)
    checking = 0  # own balance of assets:bank:checking, EUR minor units
    lines = ["; tally benchmark journal", "currency JPY 0", "currency BHD 3", ""]
    lines += [date(rng) + " Opening balance", "  assets:bank:checking  25,000.00 EUR",
              "  equity:opening", ""]
    checking += 2_500_000
    for n in range(TRANSACTIONS):
        kind = rng.random()
        desc = f"{rng.choice(WORDS)}  #{n}"
        commas = rng.random() < 0.5
        if n % 97 == 0:
            lines.append(f"# batch {n // 97}")
        if kind < 0.55:
            amount = rng.randint(50, 25_000)
            shop = rng.choice(SHOPS)
            if rng.random() < 0.5:
                lines += [f"{date(rng)} {desc}", f"  {shop}  {money(amount, 2, commas)} EUR",
                          "  liabilities:card"]
            else:
                checking -= amount
                post = f"  assets:bank:checking  {money(-amount, 2, commas)} EUR"
                if n % 7 == 0:
                    post += f" = {money(checking, 2, True)} EUR"
                lines += [f"{date(rng)} {desc}", f"  {shop}  {money(amount, 2, commas)} EUR",
                          post]
        elif kind < 0.70:
            amount = rng.randint(150_000, 450_000)
            checking += amount
            lines += [f"{date(rng)} Salary {n}",
                      f"  assets:bank:checking  {money(amount, 2, commas)} EUR",
                      f"  income:salary  {money(-amount, 2, commas)} EUR"]
        elif kind < 0.80:
            usd = rng.randint(100, 500_000)
            price = rng.randint(850_000, 990_000)
            lines += [f"{date(rng)} Buy dollars {n}",
                      f"  assets:broker:usd  {money(usd, 2, commas)} USD @ 0.{price:06d} EUR",
                      "  assets:broker:eur"]
        elif kind < 0.90:
            yen = rng.randint(100, 90_000)
            price = rng.randint(5_800, 6_900)
            lines += [f"{date(rng)} {desc}",
                      f"  {rng.choice(TRIPS)}  {money(yen, 0, commas)} JPY @ 0.{price:06d} EUR",
                      "  liabilities:card"]
        elif kind < 0.95:
            fils = rng.randint(1, 900_000)
            lines += [f"{date(rng)} Bahrain {n}",
                      f"  assets:bhd:wallet  {money(fils, 3, commas)} BHD",
                      f"  income:consulting:bh  {money(-fils, 3, commas)} BHD"]
        elif kind < 0.98:
            pay = rng.randint(10_000, 200_000)
            checking -= pay
            lines += [f"{date(rng)} Card payment {n}",
                      f"  liabilities:card  {money(pay, 2, commas)} EUR",
                      f"  assets:bank:checking  {money(-pay, 2, commas)} EUR"
                      f" = {money(checking, 2, True)} EUR"]
        else:
            target = rng.randint(0, 50_000)
            lines += [f"{date(rng)} Cash count {n}",
                      f"  assets:cash  = {money(target, 2, True)} EUR",
                      "  expenses:misc:unexplained"]
        if rng.random() < 0.2:
            lines.append("")
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
