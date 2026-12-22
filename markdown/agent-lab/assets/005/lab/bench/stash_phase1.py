"""Write a phase-1 stash benchmark input: 003's command mix, phase-1 commands only.

003's own input (projects/stash/bench/make_input.py) targets the phase-6 contract (hashes,
lists, databases), which a phase-1 program cannot run. This keeps its shape: 600,000 commands,
20,000 string keys, 500 counters near the 64-bit limit, nested transactions, expiry, escapes.

    python3 stash_phase1.py OUTPUT_DIR      # writes OUTPUT_DIR/commands.txt
"""

import random
import sys
from pathlib import Path

SEED = 20261222
COMMANDS = 600_000
WORDS = ["alpha", "beta", "gamma", "delta", "naïve", "über", "東京", "x", "42", "-7", "007", ""]


def value(rng: random.Random) -> str:
    roll = rng.random()
    if roll < 0.55:
        return str(rng.randint(-1000, 1000))
    if roll < 0.85:
        return rng.choice(WORDS[:-1]) + str(rng.randint(0, 99))
    words = " ".join(rng.choice(WORDS) for _ in range(rng.randint(1, 4)))
    return '"' + words + (r'\n\"end\"' if roll > 0.97 else "") + '"'


def key(rng: random.Random) -> str:
    return f"k{rng.randint(0, 19_999)}"


def counter(rng: random.Random) -> str:
    return f"c{rng.randint(0, 499)}"


def command(rng: random.Random) -> str:
    roll = rng.random()
    if roll < 0.30:
        if rng.random() < 0.3:
            return f"SET {key(rng)} {value(rng)} EX {rng.randint(1, 400)}"
        return f"SET {key(rng)} {value(rng)}"
    if roll < 0.55:
        return f"GET {key(rng)}"
    if roll < 0.70:
        delta = rng.choice(["", " 1", f" {rng.randint(-50, 50)}", " 4611686018427387904",
                            " -4611686018427387904"])
        return f"INCR {counter(rng)}{delta}"
    if roll < 0.76:
        return f"DEL {key(rng)} {key(rng)}"
    if roll < 0.82:
        return f"EXISTS {key(rng)} {counter(rng)}"
    if roll < 0.88:
        return f"TTL {key(rng)}"
    if roll < 0.93:
        return f"EXPIRE {key(rng)} {rng.randint(1, 300)}"
    if roll < 0.95:
        return f"TICK {rng.randint(0, 3)}"
    if roll < 0.96:
        return rng.choice(["INCR k", "PING", 'SET "broken', "set", "GET", "TICK -1",
                           "EXPIRE k1 0", "INCR c1 007"])
    return f"get {key(rng)}"


def main() -> None:
    rng = random.Random(SEED)
    lines = [f"SET c{i} 9223372036854775000" for i in range(0, 500, 50)]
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
    lines += ["ROLLBACK"] * depth + ["KEYS c4*", "TICK 0"]
    Path(sys.argv[1], "commands.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
