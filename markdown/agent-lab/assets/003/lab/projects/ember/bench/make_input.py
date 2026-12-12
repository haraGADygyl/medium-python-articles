"""Write ember's benchmark program, bench.em, into the directory given as the only argument.

Integers only, so phase-1 and phase-2 builds can both run it. Function-call heavy (naive
fib, Collatz walks, modular exponentiation, divide-and-conquer sums) with negative
truncating division and remainders throughout; ranges come from a fixed seed.
"""

import random
import sys
from pathlib import Path

PRELUDE = """\
# ember benchmark (generated)
fn fib(n) = if n < 2 then n else fib(n - 1) + fib(n - 2)
fn collatz(n, steps) = if n == 1 then steps else collatz(if n % 2 == 0 then n / 2 else 3 * n + 1, steps + 1)
fn longest(lo, hi) = if lo == hi then collatz(lo, 0) else max(longest(lo, (lo + hi) / 2), longest((lo + hi) / 2 + 1, hi))
fn powmod(b, e, m) = if e == 0 then 1 else if e % 2 == 0 then powmod(b * b % m, e / 2, m) else b * powmod(b, e - 1, m) % m
fn sumpow(lo, hi, m) = if lo == hi then powmod(lo, lo, m) else (sumpow(lo, (lo + hi) / 2, m) + sumpow((lo + hi) / 2 + 1, hi, m)) % m
fn mix(x, k) = (x * 31 - k * 17) % 1000003 - 500001
fn churn(lo, hi, seed) = if lo == hi then mix(seed, lo) / 7 + mix(lo, seed) % 13 else churn(lo, lo + (hi - lo) / 2, seed) - churn(lo + (hi - lo) / 2 + 1, hi, seed + 1)
fn gsum(lo, hi, k) = if lo == hi then gcd(lo * k, k * k + lo) else gsum(lo, (lo + hi) / 2, k) + gsum((lo + hi) / 2 + 1, hi, k)
fn down(n) = if n == 0 then 0 else 1 + down(n - 1)
fn clamp(x) = if x > 1000 or x < -1000 and not x == -5000 then x % 1000 else -2 ** 2 + x
"""


def main() -> None:
    out = Path(sys.argv[1])
    rng = random.Random(20261212)
    lines = [PRELUDE]
    lines.append("print fib(21), fib(18), fib(15)")
    for _ in range(3):
        lo = rng.randint(1, 40000)
        lines.append(f"print longest({lo}, {lo + 999})")
    for _ in range(4):
        lo = rng.randint(2, 1000)
        m = rng.choice([1000000007, 998244353, 2147483647])
        lines.append(f"print sumpow({lo}, {lo + 1499}, {m})")
    for _ in range(6):
        lo = rng.randint(-50000, 50000)
        lines.append(f"print churn({lo}, {lo + 2999}, {rng.randint(-999, 999)})")
    for _ in range(4):
        lo = rng.randint(1, 100000)
        lines.append(f"print gsum({lo}, {lo + 1999}, {rng.randint(2, 5000)})")
    lines.append("print down(9999), down(5000) + down(3000)")
    lines.append("print " + ", ".join(f"clamp({rng.randint(-9000, 9000)})" for _ in range(20)))
    (out / "bench.em").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
