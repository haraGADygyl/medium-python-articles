"""Write the stash benchmark input: a long, deterministic command stream on standard input.

    python3 make_input.py OUTPUT_DIR      # writes OUTPUT_DIR/commands.txt
"""

import random
import sys
from pathlib import Path

SEED = 20261212
COMMANDS = 600_000
WORDS = ["alpha", "beta", "gamma", "delta", "naïve", "über", "東京", "x", "42", "-7", "007", ""]


def value(rng: random.Random) -> str:
    roll = rng.random()
    if roll < 0.55:
        return str(rng.randint(-1000, 1000))
    if roll < 0.85:
        return rng.choice(WORDS[:-1]) + str(rng.randint(0, 99))
    words = " ".join(rng.choice(WORDS) for _ in range(rng.randint(1, 4)))
    return '"' + words.replace("\\", "\\\\").replace('"', '\\"') + (r'\n\"end\"' if roll > 0.97 else "") + '"'


def string_key(rng: random.Random) -> str:
    return f"k{rng.randint(0, 19_999)}"


def hash_key(rng: random.Random) -> str:
    return f"h{rng.randint(0, 3_999)}"


def counter_key(rng: random.Random) -> str:
    return f"c{rng.randint(0, 499)}"


def field(rng: random.Random) -> str:
    return f"f{rng.randint(0, 15)}"


def command(rng: random.Random) -> str:
    roll = rng.random()
    if roll < 0.22:
        if rng.random() < 0.3:
            return f"SET {string_key(rng)} {value(rng)} EX {rng.randint(1, 400)}"
        return f"SET {string_key(rng)} {value(rng)}"
    if roll < 0.40:
        return f"GET {string_key(rng)}"
    if roll < 0.50:
        delta = rng.choice(["", " 1", f" {rng.randint(-50, 50)}", " 4611686018427387904",
                            " -4611686018427387904"])
        return f"INCR {counter_key(rng)}{delta}"
    if roll < 0.53:
        return f"DEL {string_key(rng)} {string_key(rng)}"
    if roll < 0.56:
        return f"EXISTS {string_key(rng)} {hash_key(rng)} {counter_key(rng)}"
    if roll < 0.59:
        return f"TTL {rng.choice([string_key(rng), hash_key(rng)])}"
    if roll < 0.61:
        return f"EXPIRE {rng.choice([string_key(rng), hash_key(rng)])} {rng.randint(1, 300)}"
    if roll < 0.625:
        return f"TICK {rng.randint(0, 3)}"
    if roll < 0.71:
        pairs = " ".join(f"{field(rng)} {value(rng)}" for _ in range(rng.randint(1, 3)))
        return f"HSET {hash_key(rng)} {pairs}"
    if roll < 0.79:
        return f"HGET {hash_key(rng)} {field(rng)}"
    if roll < 0.84:
        return f"HINCR {hash_key(rng)} {field(rng)} {rng.randint(-20, 20)}"
    if roll < 0.86:
        return f"HDEL {hash_key(rng)} {field(rng)} {field(rng)}"
    if roll < 0.875:
        return f"HGETALL {hash_key(rng)}"
    if roll < 0.885:
        return f"HLEN {hash_key(rng)}"
    if roll < 0.89:
        return rng.choice(["GET h12", "HGET k5 f1", "INCR k", "PING", 'SET "broken', "set"])
    return f"get {string_key(rng)}"


def main() -> None:
    rng = random.Random(SEED)
    lines: list[str] = [f"SET c{i} 9223372036854775000" for i in range(0, 500, 50)]
    depth = 0
    while len(lines) < COMMANDS:
        roll = rng.random()
        if roll < 0.004 and depth < 4:
            lines.append("BEGIN")
            depth += 1
        elif roll < 0.007 and depth:
            lines.append(rng.choice(["COMMIT", "ROLLBACK"]))
            depth -= 1
        elif roll < 0.00001:
            lines.append(f"KEYS k{rng.randint(0, 199)}?")
        else:
            lines.append(command(rng))
    lines += ["ROLLBACK"] * depth + ["KEYS c4*", "TICK 0", "HGETALL h7"]
    Path(sys.argv[1], "commands.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
