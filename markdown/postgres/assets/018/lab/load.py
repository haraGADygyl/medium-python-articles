"""Bulk-load chunks FIRST..LAST (1M documents each) with 4 parallel writers; time every chunk.

Postgres: COPY ... FROM STDIN, one COPY (one transaction) per writer per chunk.
MongoDB:  insert_many(ordered=False) in batches of 10,000 raw BSON documents, w:1 j:true.
Both databases already have the primary key and the customer index, so every insert maintains them.

Usage: python load.py pg|mongo DATA_DIR FIRST LAST
"""

import subprocess
import sys
import time
from multiprocessing import Pool
from pathlib import Path

from bson import decode_file_iter
from bson.codec_options import CodecOptions
from bson.raw_bson import RawBSONDocument

from common import cgroup_io, log_bytes, mb, mongo_parcels, pg_connect, sizes

WRITERS = 4
PER_WRITER = 1_000_000 // WRITERS


def pg_writer(args: tuple[Path, int, int]) -> None:
    """COPY this writer's quarter of one chunk."""
    data_dir, chunk, part = args
    first, last = part * PER_WRITER, (part + 1) * PER_WRITER
    unzip = subprocess.Popen(["zstd", "-dc", str(data_dir / f"pg_{chunk:03d}.tsv.zst")],
                             stdout=subprocess.PIPE)

    with pg_connect(autocommit=False) as conn, conn.cursor() as cur:
        with cur.copy("COPY parcel (id, doc) FROM STDIN") as copy:
            batch = []

            for number, line in enumerate(unzip.stdout):
                if number >= last:
                    break

                if number >= first:
                    batch.append(line)

                if len(batch) == 5_000:
                    copy.write(b"".join(batch))
                    batch = []

            copy.write(b"".join(batch))

        conn.commit()

    unzip.kill()
    unzip.wait()


def mongo_writer(args: tuple[Path, int, int]) -> None:
    """insert_many this writer's quarter of one chunk."""
    data_dir, chunk, part = args
    first, last = part * PER_WRITER, (part + 1) * PER_WRITER
    parcels = mongo_parcels()
    unzip = subprocess.Popen(["zstd", "-dc", str(data_dir / f"mongo_{chunk:03d}.bson.zst")],
                             stdout=subprocess.PIPE)
    options = CodecOptions(document_class=RawBSONDocument)
    batch = []

    for number, doc in enumerate(decode_file_iter(unzip.stdout, options)):
        if number >= last:
            break

        if number >= first:
            batch.append(doc)

        if len(batch) == 10_000:
            parcels.insert_many(batch, ordered=False)
            batch = []

    if batch:
        parcels.insert_many(batch, ordered=False)

    unzip.kill()
    unzip.wait()


def main() -> None:
    db, data_dir = sys.argv[1], Path(sys.argv[2])
    first, last = int(sys.argv[3]), int(sys.argv[4])
    writer = pg_writer if db == "pg" else mongo_writer
    log_start, (read_start, write_start) = log_bytes(db), cgroup_io(db)
    started = time.perf_counter()
    print(f"{db}: loading chunks {first}..{last}, {WRITERS} writers", flush=True)

    with Pool(WRITERS) as pool:
        for chunk in range(first, last + 1):
            chunk_start = time.perf_counter()
            pool.map(writer, [(data_dir, chunk, part) for part in range(WRITERS)])
            seconds = time.perf_counter() - chunk_start
            print(f"chunk {chunk:3d}  docs {(chunk + 1):4d}M  {seconds:6.1f} s  "
                  f"{1_000_000 / seconds:9,.0f} docs/s", flush=True)

    total = time.perf_counter() - started
    read_end, write_end = cgroup_io(db)
    docs = (last - first + 1) * 1_000_000
    print(f"total {total:,.1f} s  {docs / total:,.0f} docs/s  "
          f"log {mb(log_bytes(db) - log_start)}  disk written {mb(write_end - write_start)}  "
          f"disk read {mb(read_end - read_start)}")

    if db == "pg":
        vacuum_start = time.perf_counter()

        with pg_connect() as conn:
            conn.execute("VACUUM (ANALYZE) parcel")

        print(f"VACUUM (ANALYZE) {time.perf_counter() - vacuum_start:,.1f} s")

    print("sizes " + "  ".join(f"{key} {value:,}" if key == "docs" else f"{key} {mb(value)}"
                               for key, value in sizes(db).items()))


if __name__ == "__main__":
    main()
