"""What an edit costs on the wire: the whole record against a patch.

Every one of the 50,000 records receives each of the four edits in edits.py.
For each edit the script reports the mean message size of:

  * PUT          the whole record after the edit
  * make_patch   the JSON Patch jsonpatch.make_patch() derives from a diff
  * hand patch   the hand-written JSON Patch, with its `test` guard
  * merge patch  the RFC 7396 merge patch

as raw bytes and gzip -9 per message (a PATCH request is compressed on its
own), then the whole stream of 50,000 messages under gzip -9 and zstd -19
(a sync log or a queue topic compressed as one file). Then apply timings.

    python3 measure.py > output-measure.txt
"""
import gc
import gzip
import json
import random
import subprocess
import time
from importlib.metadata import version

import jsonpatch

from edits import EDITS, build
from merge import merge_patch

RECORDS = 50_000
SEED = 19


def compact(value) -> bytes:
    """The series' wire encoding: compact separators, UTF-8."""
    return json.dumps(value, separators=(",", ":")).encode()


def zstd19(data: bytes) -> int:
    """Size after the zstd CLI at level 19."""
    result = subprocess.run(["zstd", "-19", "-q", "-c"], input=data,
                            capture_output=True, check=True)

    return len(result.stdout)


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


def main() -> None:
    records = build(RECORDS)
    print(f"jsonpatch {version('jsonpatch')}, jsonpointer {version('jsonpointer')}, "
          f"{RECORDS:,} records")
    zstd_version = subprocess.run(["zstd", "--version"], capture_output=True,
                                  text=True).stdout.strip()
    print(zstd_version)

    pairs = {}

    for name, edit in EDITS.items():
        rng = random.Random(SEED)
        pairs[name] = [(r, *edit(r, rng)) for r in records]

    print(f"\n{'edit':<18}{'message':<13}{'mean B':>8}{'gz B/msg':>10}"
          f"{'stream gz':>12}{'stream zstd':>13}{'x PUT gz':>10}")

    for name, rows in pairs.items():
        messages = {
            "PUT": [compact(after) for _, after, _, _ in rows],
            "make_patch": [compact(jsonpatch.make_patch(before, after).patch)
                           for before, after, _, _ in rows],
            "hand patch": [compact(patch) for _, _, patch, _ in rows],
            "merge patch": [compact(merge) for _, _, _, merge in rows],
        }
        put_stream_gz = None

        for label, blobs in messages.items():
            mean_raw = sum(map(len, blobs)) / len(blobs)
            mean_gz = sum(len(gzip.compress(b, 9)) for b in blobs) / len(blobs)
            stream = b"\n".join(blobs) + b"\n"
            stream_gz = len(gzip.compress(stream, 9))
            put_stream_gz = put_stream_gz or stream_gz
            print(f"{name:<18}{label:<13}{mean_raw:>8.1f}{mean_gz:>10.1f}"
                  f"{stream_gz:>12,}{zstd19(stream):>13,}"
                  f"{stream_gz / put_stream_gz:>10.3f}")

        print()

    # Correctness before timing: every patch must reproduce the edited record.
    for name, rows in pairs.items():
        for before, after, patch, merge in rows:
            assert jsonpatch.apply_patch(before, patch) == after, name
            assert merge_patch(before, merge) == after, name
            assert jsonpatch.make_patch(before, after).apply(before) == after, name

    print("all patches reproduce the edited record: yes")

    rows = pairs["qc_flag"]
    compiled = [(before, jsonpatch.JsonPatch(patch)) for before, _, patch, _ in rows]
    put_lines = [compact(after) for _, after, _, _ in rows]

    def apply_in_place(atomic: bool):
        # Work on fresh copies so every run patches an unpatched record.
        docs = [json.loads(compact(before)) for before, _ in compiled]
        start = time.perf_counter()

        for doc, (_, patch) in zip(docs, compiled):
            patch.apply(doc, in_place=True, atomic=atomic)

        return time.perf_counter() - start

    timings = [
        ("json.loads of the PUT body", best_of(5, lambda: [json.loads(x)
                                                           for x in put_lines])),
        ("apply_patch, default (deepcopy)", best_of(5, lambda: [
            p.apply(b) for b, p in compiled])),
        ("apply_patch, in_place=True", min(apply_in_place(False)
                                           for _ in range(5)) * 1000),
        ("apply_patch, in_place + atomic", min(apply_in_place(True)
                                               for _ in range(5)) * 1000),
        ("merge_patch (RFC 7396, copying)", best_of(5, lambda: [
            merge_patch(b, m) for b, _, _, m in rows])),
        ("make_patch (diff to build one)", best_of(5, lambda: [
            jsonpatch.make_patch(b, a) for b, a, _, _ in rows])),
    ]
    print(f"\nqc_flag edit, {RECORDS:,} records, best of five, GC paused")
    print(f"{'step':<34}{'ms':>9}{'us/record':>11}")

    for label, ms in timings:
        print(f"{label:<34}{ms:>9.1f}{ms * 1000 / RECORDS:>11.2f}")


if __name__ == "__main__":
    main()
