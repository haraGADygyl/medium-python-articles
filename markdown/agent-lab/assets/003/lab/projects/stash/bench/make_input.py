"""Write the stash benchmark input: a long, deterministic command stream on standard input.

Valid under the final (phase 6) contract: strings, hashes, lists, four of the sixteen
databases, transactions, expiry commands, escapes, + signs, RENAME/COPY and list editing.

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


def list_key(rng: random.Random) -> str:
    return f"l{rng.randint(0, 1_999)}"


def list_command(rng: random.Random) -> str:
    roll = rng.random()
    key = list_key(rng)
    if roll < 0.30:
        values = " ".join(value(rng) for _ in range(rng.randint(1, 3)))
        return f"{rng.choice(['LPUSH', 'RPUSH'])} {key} {values}"
    if roll < 0.50:
        return f"{rng.choice(['LPOP', 'RPOP'])} {key}" + rng.choice(["", "", " 2", " +1"])
    if roll < 0.62:
        return f"LRANGE {key} {rng.randint(-5, 2)} {rng.choice([-1, 3, 9223372036854775807])}"
    if roll < 0.70:
        return f"LINDEX {key} {rng.randint(-4, 4)}"
    if roll < 0.76:
        return f"LLEN {key}"
    if roll < 0.82:
        return f"LTRIM {key} 0 {rng.randint(4, 12)}"
    if roll < 0.88:
        return f"LREM {key} {rng.randint(-2, 2)} {rng.choice(WORDS[:4])}{rng.randint(0, 99)}"
    if roll < 0.94:
        return f"LINSERT {key} {rng.choice(['BEFORE', 'after'])} {value(rng)} {value(rng)}"
    return f"LSET {key} {rng.randint(-2, 2)} {value(rng)}"


def key_command(rng: random.Random) -> str:
    roll = rng.random()
    if roll < 0.25:
        return f"TYPE {rng.choice([string_key(rng), hash_key(rng), list_key(rng)])}"
    if roll < 0.40:
        return f"RENAME {string_key(rng)} {string_key(rng)}"
    if roll < 0.50:
        return f"RENAMENX {string_key(rng)} {string_key(rng)}"
    if roll < 0.65:
        option = rng.choice(["", " REPLACE", f" DB {rng.randint(0, 3)}", " replace db +1"])
        return f"COPY {rng.choice([string_key(rng), hash_key(rng)])} {string_key(rng)}{option}"
    if roll < 0.75:
        return f"PERSIST {string_key(rng)}"
    if roll < 0.82:
        return f"EXPIREAT {string_key(rng)} {rng.randint(0, 20_000)}"
    if roll < 0.88:
        return f"EXPIRETIME {string_key(rng)}"
    if roll < 0.94:
        return f"GETEX {string_key(rng)}" + rng.choice(["", " PERSIST", f" EX {rng.randint(1, 99)}"])
    return f"GETDEL {string_key(rng)}"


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
        return rng.choice(["GET h12", "HGET k5 f1", "INCR k", "PING", 'SET "broken', "set",
                           r'SET esc "tab\there\x01"', "GET esc", "LPUSH k1 x", "DBSIZE"])
    if roll < 0.95:
        return list_command(rng)
    if roll < 0.98:
        return key_command(rng)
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
        elif roll < 0.0012:
            lines.append(f"SELECT {rng.choice([0, 0, 1, 2, 3])}")
        elif roll < 0.00125:
            lines.append(rng.choice(["KEYSPACE", "SWAPDB 2 3", f"MOVE {string_key(rng)} 3"]))
        else:
            lines.append(command(rng))
    lines += ["ROLLBACK"] * depth + ["SELECT 0", "KEYS c4*", "TICK 0", "HGETALL h7", "KEYSPACE"]
    Path(sys.argv[1], "commands.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
