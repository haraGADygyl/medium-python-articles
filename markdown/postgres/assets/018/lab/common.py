"""Shared helpers: connections, the container's real disk I/O, write volume and sizes."""

import subprocess
from pathlib import Path

import psycopg
from bson.raw_bson import RawBSONDocument
from pymongo import MongoClient, WriteConcern

PG_DSN = "host=localhost port=55418 user=postgres password=lab dbname=postgres"
MONGO_URI = "mongodb://localhost:27418/?directConnection=true"
CONTAINER = {"pg": "lab018-pg", "mongo": "lab018-mongo"}


def pg_connect(autocommit: bool = True) -> psycopg.Connection:
    """Postgres connection; synchronous_commit stays at its default, on."""
    return psycopg.connect(PG_DSN, autocommit=autocommit)


def mongo_parcels(raw: bool = True):
    """The parcel collection with w:1, j:true: acknowledged only after the journal flush."""
    client = MongoClient(MONGO_URI, document_class=RawBSONDocument if raw else dict)

    return client.lab.get_collection("parcel", write_concern=WriteConcern(w=1, j=True))


def cgroup_dir(db: str) -> Path:
    """The container's cgroup v2 directory on the host."""
    cid = subprocess.check_output(["docker", "inspect", "-f", "{{.Id}}", CONTAINER[db]],
                                  text=True).strip()

    return Path(f"/sys/fs/cgroup/system.slice/docker-{cid}.scope")


def cgroup_cpu_s(db: str) -> float:
    """CPU seconds the container has used (cgroup v2 cpu.stat usage_usec)."""
    stat = (cgroup_dir(db) / "cpu.stat").read_text()

    return int(stat.split()[1]) / 1_000_000


def cgroup_io(db: str) -> tuple[int, int]:
    """Bytes the container really read from and wrote to the block device (cgroup v2 io.stat)."""
    stat = (cgroup_dir(db) / "io.stat").read_text()
    read = written = 0

    for line in stat.splitlines():
        fields = dict(part.split("=") for part in line.split()[1:])
        read += int(fields.get("rbytes", 0))
        written += int(fields.get("wbytes", 0))

    return read, written


def log_bytes(db: str) -> int:
    """Postgres WAL bytes, or WiredTiger journal bytes, generated so far."""
    if db == "pg":
        with pg_connect() as conn:
            return int(conn.execute("SELECT wal_bytes FROM pg_stat_wal").fetchone()[0])

    status = mongo_parcels(raw=False).database.client.admin.command("serverStatus")

    return int(status["wiredTiger"]["log"]["log bytes written"])


def sizes(db: str) -> dict[str, int]:
    """Document count and bytes on disk: data, each index, total."""
    if db == "pg":
        with pg_connect() as conn:
            row = conn.execute("""
                SELECT (SELECT reltuples::bigint FROM pg_class WHERE relname = 'parcel'),
                       pg_table_size('parcel'),
                       pg_relation_size('parcel_pkey'),
                       pg_relation_size('parcel_customer_recent'),
                       pg_total_relation_size('parcel')
            """).fetchone()

        return dict(zip(["docs", "data", "pk", "customer_idx", "total"], map(int, row)))

    stats = mongo_parcels(raw=False).database.command("collStats", "parcel")

    return {
        "docs": int(stats["count"]),
        "data_uncompressed": int(stats["size"]),
        "data": int(stats["storageSize"]),
        "pk": int(stats["indexSizes"]["_id_"]),
        "customer_idx": int(stats["indexSizes"]["parcel_customer_recent"]),
        "total": int(stats["storageSize"]) + int(stats["totalIndexSize"]),
    }


def mb(value: float) -> str:
    """Bytes as MB with a thousands separator."""
    return f"{value / 1024 / 1024:,.0f} MB"
