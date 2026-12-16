"""Number formatting: the RFC's own samples, then random doubles against V8.

Part 1 runs RFC 8785 Appendix B (the finite rows) through every implementation and
through json.dumps. Part 2 draws random doubles two ways and uses Node's
JSON.stringify as the reference, which is what the RFC suggests.

    python3 numbers_check.py > output-numbers.txt
"""
import json
import math
import random
import struct
import sys

import jcs
import rfc8785

from common import node, php

# RFC 8785, Appendix B: IEEE 754 bits -> required text.
SAMPLES = [
    ("0000000000000000", "0"),
    ("8000000000000000", "0"),
    ("0000000000000001", "5e-324"),
    ("8000000000000001", "-5e-324"),
    ("7fefffffffffffff", "1.7976931348623157e+308"),
    ("ffefffffffffffff", "-1.7976931348623157e+308"),
    ("4340000000000000", "9007199254740992"),
    ("c340000000000000", "-9007199254740992"),
    ("4430000000000000", "295147905179352830000"),
    ("44b52d02c7e14af5", "9.999999999999997e+22"),
    ("44b52d02c7e14af6", "1e+23"),
    ("44b52d02c7e14af7", "1.0000000000000001e+23"),
    ("444b1ae4d6e2ef4e", "999999999999999700000"),
    ("444b1ae4d6e2ef4f", "999999999999999900000"),
    ("444b1ae4d6e2ef50", "1e+21"),
    ("3eb0c6f7a0b5ed8c", "9.999999999999997e-7"),
    ("3eb0c6f7a0b5ed8d", "0.000001"),
    ("41b3de4355555553", "333333333.3333332"),
    ("41b3de4355555554", "333333333.33333325"),
    ("41b3de4355555555", "333333333.3333333"),
    ("41b3de4355555556", "333333333.3333334"),
    ("41b3de4355555557", "333333333.33333343"),
    ("becbf647612f3696", "-0.0000033333333333333333"),
    ("43143ff3c1cb0959", "1424953923781206.2"),
]
RANDOM_DOUBLES = 1_000_000
SEED = 20


def from_bits(bits: str) -> float:
    """The double with this big-endian hex representation."""
    return struct.unpack(">d", bytes.fromhex(bits))[0]


def random_bits(rng: random.Random) -> float:
    """A finite double drawn uniformly from bit patterns: mostly extreme exponents."""
    while True:
        value = struct.unpack(">d", rng.randbytes(8))[0]

        if math.isfinite(value):
            return value


def sensor_like(rng: random.Random) -> float:
    """A reading with 0 to 8 decimals: the kind a payload actually holds."""
    return round(rng.uniform(-1000, 1000), rng.randrange(0, 9))


def main() -> None:
    print(f"Python {sys.version.split()[0]}")
    values = [from_bits(bits) for bits, _ in SAMPLES]
    expected = [text for _, text in SAMPLES]
    wire = [json.dumps(v) for v in values]
    columns = {
        "json.dumps": wire,
        "php": php(wire),
        "rfc8785": [rfc8785.dumps(v).decode() for v in values],
        "jcs": [jcs.canonicalize(v).decode() for v in values],
        "canonicalize": node("canonicalize", wire),
    }

    print(f"\n== RFC 8785 Appendix B, {len(SAMPLES)} finite samples ==")

    for name, texts in columns.items():
        wrong = [(want, got) for want, got in zip(expected, texts) if want != got]
        print(f"{name:<14}{len(SAMPLES) - len(wrong):>3}/{len(SAMPLES)}")

        for want, got in wrong:
            print(f"    want {want:<28} got {got}")

    print("\n== Random doubles, reference = Node JSON.stringify ==")

    for label, draw in [("uniform bit patterns", random_bits),
                        ("0-8 decimal readings", sensor_like)]:
        rng = random.Random(SEED)
        drawn = [draw(rng) for _ in range(RANDOM_DOUBLES)]
        lines = [json.dumps(v) for v in drawn]
        reference = node("stringify", lines)
        print(f"{label}, {RANDOM_DOUBLES:,} values")

        for name, texts in {
            "json.dumps": lines,
            "php": php(lines),
            "rfc8785": [rfc8785.dumps(v).decode() for v in drawn],
            "jcs": [jcs.canonicalize(v).decode() for v in drawn],
        }.items():
            differ = [(a, b) for a, b in zip(reference, texts) if a != b]
            example = f"   e.g. V8 {differ[0][0]}  vs {differ[0][1]}" if differ else ""
            print(f"  {name:<12} differs on {len(differ):>9,}{example}")


if __name__ == "__main__":
    main()
