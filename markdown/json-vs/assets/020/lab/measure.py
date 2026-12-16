"""What canonicalizing costs: bytes, then time.

Sizes are for the 50,000 records as JSON Lines, ids as strings in both columns.
Timings are per pass over the 50,000 records, best of five, GC paused.

    python3 measure.py > output-measure.txt
"""
import base64
import gc
import gzip
import hashlib
import json
import subprocess
import time
from importlib.metadata import version

import jcs
import rfc8785
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from common import HERE, build, compact, python_sorted, string_id

RECORDS = 50_000


def best_of(runs: int, work) -> float:
    """Fastest wall time in milliseconds, GC paused."""
    timings = []
    gc.disable()

    try:
        for _ in range(runs):
            start = time.perf_counter()
            work()
            timings.append((time.perf_counter() - start) * 1000)
    finally:
        gc.enable()

    return min(timings)


def row(label: str, data: bytes) -> None:
    """Raw size and size after gzip -9."""
    print(f"{label:<34}{len(data):>12,}{len(gzip.compress(data, 9)):>12,}")


def main() -> None:
    raw = build(RECORDS)
    records = [string_id(r) for r in raw]
    wire = [compact(r).encode() for r in records]
    canonical = [rfc8785.dumps(r) for r in records]
    print(f"rfc8785 {version('rfc8785')}, jcs {version('jcs')}, "
          f"cryptography {version('cryptography')}, {RECORDS:,} records")

    print(f"\n{'JSON Lines':<34}{'raw':>12}{'gzip -9':>12}")
    row("compact JSON, numeric id", b"\n".join(compact(r).encode() for r in raw))
    row("compact JSON, string id", b"\n".join(wire))
    row("JCS, string id", b"\n".join(canonical))
    signature = b"\0" * 64
    jws = [b".".join((b"e" * 20, base64.urlsafe_b64encode(w).rstrip(b"="),
                      base64.urlsafe_b64encode(signature).rstrip(b"="))) for w in wire]
    print(f"mean record: compact {sum(map(len, wire)) / RECORDS:.1f} B, "
          f"JCS {sum(map(len, canonical)) / RECORDS:.1f} B, "
          f"as a base64url JWS {sum(map(len, jws)) / RECORDS:.1f} B")

    key = Ed25519PrivateKey.from_private_bytes(bytes(range(32)))
    public = key.public_key()
    signatures = [key.sign(c) for c in canonical]

    def verify_all() -> None:
        for sig, data in zip(signatures, canonical):
            public.verify(sig, data)

    jobs = {
        "json.loads": lambda: [json.loads(w) for w in wire],
        "json.dumps compact": lambda: [compact(r) for r in records],
        "json.dumps sort_keys": lambda: [python_sorted(r) for r in records],
        "rfc8785.dumps": lambda: [rfc8785.dumps(r) for r in records],
        "jcs.canonicalize": lambda: [jcs.canonicalize(r) for r in records],
        "sha256 of received bytes": lambda: [hashlib.sha256(w).digest() for w in wire],
        "loads + rfc8785 + sha256":
            lambda: [hashlib.sha256(rfc8785.dumps(json.loads(w))).digest() for w in wire],
        "Ed25519 verify": verify_all,
    }
    print(f"\n{'Python':<34}{'ms':>9}{'us/record':>11}")

    for label, work in jobs.items():
        ms = best_of(5, work)
        print(f"{label:<34}{ms:>9.1f}{ms * 1000 / RECORDS:>11.2f}")

    result = subprocess.run(["node", "bench.mjs"], input=b"\n".join(wire), cwd=HERE,
                            check=True, capture_output=True)
    print(f"\n{'Node':<34}{'ms':>9}{'us/record':>11}")

    for label, ms in json.loads(result.stdout).items():
        print(f"{label:<34}{ms:>9.1f}{ms * 1000 / RECORDS:>11.2f}")


if __name__ == "__main__":
    main()
