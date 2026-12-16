"""One value, ten encoders: how many different byte strings, how many hashes?

Part 1 encodes the series' first record. Part 2 encodes all 50,000 and counts how
many come out byte-identical to the RFC 8785 form.

    docker run -d --name jcs-lab-pg -e POSTGRES_PASSWORD=lab postgres:18
    python3 encoders.py > output-encoders.txt
"""
import json
from collections import Counter

import jcs
import rfc8785

from common import (build, compact, digest, jq, node, php, postgres,
                    python_sorted, string_id)

RECORDS = 50_000


def float_paths(value, path="") -> list[str]:
    """Paths of the floats Python writes with a trailing .0."""
    if isinstance(value, dict):
        return [p for k, v in value.items() for p in float_paths(v, f"{path}/{k}")]

    if isinstance(value, list):
        return [p for v in value for p in float_paths(v, f"{path}/*")]

    return [path] if isinstance(value, float) and value.is_integer() else []


def main() -> None:
    records = [string_id(r) for r in build(RECORDS)]
    wire = [compact(r) for r in records]
    encodings = {
        "python json.dumps": [json.dumps(r) for r in records],
        "python compact": wire,
        "python sort_keys compact": [python_sorted(r) for r in records],
        "node JSON.stringify": node("stringify", wire),
        "php ksort + json_encode": php(wire),
        "jq -cS": jq(wire),
        "postgres jsonb::text": postgres(wire),
        "rfc8785 (python)": [rfc8785.dumps(r).decode() for r in records],
        "jcs (python)": [jcs.canonicalize(r).decode() for r in records],
        "canonicalize (node)": node("canonicalize", wire),
    }
    reference = encodings["rfc8785 (python)"]

    print("== 1. The first record ==")
    print(f"{'encoder':<26}{'bytes':>6}  sha256")

    for name, texts in encodings.items():
        print(f"{name:<26}{len(texts[0].encode()):>6}  {digest(texts[0])[:16]}")

    distinct = {digest(texts[0]) for texts in encodings.values()}
    print(f"{len(distinct)} distinct hashes from {len(encodings)} encoders")
    print(f"canonical form:\n{reference[0]}")

    print(f"\n== 2. Byte-identical to RFC 8785, of {RECORDS:,} ==")

    for name, texts in encodings.items():
        same = sum(a == b for a, b in zip(texts, reference))
        print(f"{name:<26}{same:>7,}  {same / RECORDS:7.2%}")

    print("\n== 3. Why sort_keys misses: records with at least one x.0 float ==")
    paths = [float_paths(r) for r in records]
    missed = [a != b for a, b in
              zip(encodings["python sort_keys compact"], reference)]
    print(f"records with an integral float: {sum(bool(p) for p in paths):,}")
    print(f"records sort_keys misses:       {sum(missed):,}")
    print(f"same records: {[bool(p) for p in paths] == missed}")

    for path, count in Counter(p for row in paths for p in row).most_common():
        print(f"  {path:<18}{count:>6,}")


if __name__ == "__main__":
    main()
