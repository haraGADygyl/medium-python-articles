"""Generate the parcel documents once, in 1M-document chunks, for both databases.

Every chunk is written twice from the same random stream:
  pg_NNN.tsv.zst      id<TAB>json        (dates as ISO strings: JSONB has no date type)
  mongo_NNN.bson.zst  concatenated BSON  (_id = id, dates as BSON dates)

Usage: python gen.py OUT_DIR FIRST_CHUNK LAST_CHUNK [PROCESSES]
"""

import random
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from multiprocessing import Pool
from pathlib import Path

import bson
import orjson

CHUNK = 1_000_000
CUSTOMERS = 2_000_000
EPOCH = datetime(2026, 1, 1, tzinfo=timezone.utc)

COUNTRIES = ["DE", "FR", "NL", "BE", "PL", "IT", "ES", "AT", "CZ", "SE",
             "DK", "BG", "RO", "PT", "IE", "GB", "CH", "NO", "HU", "GR"]
COUNTRY_WEIGHTS = [18, 12, 9, 6, 8, 9, 8, 4, 3, 3, 2, 3, 3, 2, 2, 5, 1, 1, 1, 1]
SERVICES = ["economy", "standard", "express", "same_day"]
SERVICE_WEIGHTS = [35, 45, 17, 3]
STATUSES = ["delivered", "in_transit", "awaiting_pickup", "out_for_delivery",
            "returned", "lost"]
STATUS_WEIGHTS = [62, 18, 9, 6, 4, 1]
SCAN_CODES = ["LABEL", "PICKED_UP", "HUB_IN", "HUB_OUT", "LINEHAUL", "OUT_FOR_DELIVERY"]
FLAGS = ["fragile", "signature", "oversize", "liquid", "battery", "cold_chain"]
CONTENTS = ["books", "electronics", "apparel", "spare parts", "cosmetics", "toys",
            "documents", "coffee", "bicycle parts", "kitchenware"]
CURRENCY = {"GB": "GBP", "CH": "CHF", "PL": "PLN", "CZ": "CZK", "SE": "SEK", "DK": "DKK",
            "NO": "NOK", "HU": "HUF", "RO": "RON", "BG": "BGN"}


def address(rng: random.Random, country: str) -> dict:
    """A plausible address: city and street are numbered, postcode is five digits."""
    return {
        "country": country,
        "city": f"{country}-city-{rng.randint(1, 400):03d}",
        "postcode": f"{rng.randint(10000, 99999)}",
        "street": f"{rng.randint(1, 240)} Lane {rng.randint(1, 3000)}",
    }


def parcel(rng: random.Random, parcel_id: int) -> dict:
    """One parcel document with datetime values; callers decide how dates are stored."""
    created = EPOCH + timedelta(seconds=parcel_id * 0.25 + rng.random())
    origin_country, dest_country = rng.choices(COUNTRIES, COUNTRY_WEIGHTS, k=2)
    scans = []
    scan_time = created

    for code in SCAN_CODES[: rng.randint(1, len(SCAN_CODES))]:
        scan_time += timedelta(minutes=rng.randint(20, 900))
        scans.append({"at": scan_time, "code": code, "hub": f"HUB-{rng.randint(1, 180):03d}"})

    doc = {
        "customer": rng.randint(1, CUSTOMERS),
        "service": rng.choices(SERVICES, SERVICE_WEIGHTS)[0],
        "status": rng.choices(STATUSES, STATUS_WEIGHTS)[0],
        "created_at": created,
        "origin": address(rng, origin_country),
        "dest": address(rng, dest_country),
        "weight_g": rng.randint(50, 30_000),
        "dims_mm": [rng.randint(80, 1200), rng.randint(60, 800), rng.randint(20, 600)],
        "declared": {"amount": round(rng.uniform(5, 2500), 2),
                     "currency": CURRENCY.get(origin_country, "EUR")},
        "events": scans,
    }

    if rng.random() < 0.3:
        doc["flags"] = rng.sample(FLAGS, rng.randint(1, 3))

    if origin_country != dest_country and rng.random() < 0.6:
        doc["customs"] = {"hs_code": f"{rng.randint(1000, 9999)}.{rng.randint(10, 99)}",
                          "contents": rng.choice(CONTENTS)}

    return doc


def iso(value: datetime) -> str:
    """Millisecond ISO-8601 in UTC, so strings sort the same way the dates do."""
    return value.strftime("%Y-%m-%dT%H:%M:%S.") + f"{value.microsecond // 1000:03d}Z"


def as_json(doc: dict) -> dict:
    """Copy of the document with every datetime turned into an ISO string."""
    out = dict(doc, created_at=iso(doc["created_at"]))
    out["events"] = [dict(scan, at=iso(scan["at"])) for scan in doc["events"]]

    return out


def as_bson(doc: dict) -> dict:
    """BSON keeps millisecond dates, so truncate to match the JSON strings exactly."""
    def trunc(value: datetime) -> datetime:
        return value.replace(microsecond=value.microsecond // 1000 * 1000)

    out = dict(doc, created_at=trunc(doc["created_at"]))
    out["events"] = [dict(scan, at=trunc(scan["at"])) for scan in doc["events"]]

    return out


def write_chunk(args: tuple[Path, int]) -> str:
    """Generate chunk N (ids N*1M+1 .. (N+1)*1M) into both files."""
    out_dir, chunk = args
    rng = random.Random(chunk)
    pg_path = out_dir / f"pg_{chunk:03d}.tsv.zst"
    mongo_path = out_dir / f"mongo_{chunk:03d}.bson.zst"
    pg_zstd = subprocess.Popen(["zstd", "-q", "-3", "-f", "-o", str(pg_path)],
                               stdin=subprocess.PIPE)
    mongo_zstd = subprocess.Popen(["zstd", "-q", "-3", "-f", "-o", str(mongo_path)],
                                  stdin=subprocess.PIPE)
    first = chunk * CHUNK + 1
    pg_buf, mongo_buf = [], []

    for parcel_id in range(first, first + CHUNK):
        doc = parcel(rng, parcel_id)
        line = orjson.dumps(as_json(doc))
        assert b"\\" not in line and b"\t" not in line
        pg_buf.append(b"%d\t%s\n" % (parcel_id, line))
        mongo_buf.append(bson.encode({"_id": parcel_id, **as_bson(doc)}))

        if len(pg_buf) == 10_000:
            pg_zstd.stdin.write(b"".join(pg_buf))
            mongo_zstd.stdin.write(b"".join(mongo_buf))
            pg_buf, mongo_buf = [], []

    pg_zstd.stdin.write(b"".join(pg_buf))
    mongo_zstd.stdin.write(b"".join(mongo_buf))

    for proc in (pg_zstd, mongo_zstd):
        proc.stdin.close()
        proc.wait()

    return f"chunk {chunk:03d} done"


def main() -> None:
    out_dir = Path(sys.argv[1])
    first, last = int(sys.argv[2]), int(sys.argv[3])
    processes = int(sys.argv[4]) if len(sys.argv) > 4 else 10
    out_dir.mkdir(parents=True, exist_ok=True)

    with Pool(processes) as pool:
        for message in pool.imap_unordered(write_chunk,
                                           [(out_dir, n) for n in range(first, last + 1)]):
            print(message, flush=True)


if __name__ == "__main__":
    main()
