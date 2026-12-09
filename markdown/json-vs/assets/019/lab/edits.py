"""Four realistic revisions a QC pass makes to an already-published buoy record.

Each edit returns the record after the change, a hand-written JSON Patch
(RFC 6902) for it, and the JSON Merge Patch (RFC 7396) that expresses it.
The other scripts in this lab import these, so every number in the article
comes from the same four edits.
"""
import copy
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "payload"))
from make_payload import build  # noqa: E402,F401  (re-exported for the lab)

QC_NOTE = "spike removed by QC"
READINGS = ("wave_height_m", "water_temp_c", "wind_gust_ms", "battery_v")


def qc_flag(record: dict, rng: random.Random) -> tuple[dict, list, dict]:
    """A reviewer fails the reading and says why: two scalar fields."""
    after = copy.deepcopy(record)
    after["qc_passed"] = False
    after["notes"] = QC_NOTE
    patch = [
        {"op": "replace", "path": "/qc_passed", "value": False},
        {"op": "replace", "path": "/notes", "value": QC_NOTE},
    ]
    merge = {"qc_passed": False, "notes": QC_NOTE}

    return after, patch, merge


def sensor_offline(record: dict, rng: random.Random) -> tuple[dict, list, dict]:
    """One sensor is marked offline: a field inside one array element."""
    after = copy.deepcopy(record)
    index = rng.randrange(len(after["sensors"]))
    after["sensors"][index]["status"] = "offline"
    tag = after["sensors"][index]["tag"]
    patch = [
        {"op": "test", "path": f"/sensors/{index}/tag", "value": tag},
        {"op": "replace", "path": f"/sensors/{index}/status", "value": "offline"},
    ]
    # Merge patch has no way into an array: the whole array goes on the wire.
    merge = {"sensors": after["sensors"]}

    return after, patch, merge


def drop_first_sensor(record: dict, rng: random.Random) -> tuple[dict, list, dict]:
    """The first sensor is decommissioned: an array element removed."""
    after = copy.deepcopy(record)
    tag = after["sensors"].pop(0)["tag"]
    patch = [
        {"op": "test", "path": "/sensors/0/tag", "value": tag},
        {"op": "remove", "path": "/sensors/0"},
    ]
    merge = {"sensors": after["sensors"]}

    return after, patch, merge


def recalibrate(record: dict, rng: random.Random) -> tuple[dict, list, dict]:
    """A calibration fix rewrites every reading and the position."""
    after = copy.deepcopy(record)

    for field in READINGS:
        after[field] = round(after[field] * rng.uniform(0.97, 1.03), 2)

    after["position"]["lat"] = round(after["position"]["lat"] + 0.00042, 5)
    after["position"]["lon"] = round(after["position"]["lon"] - 0.00017, 5)
    patch = [{"op": "replace", "path": f"/{field}", "value": after[field]}
             for field in READINGS]
    patch.append({"op": "replace", "path": "/position", "value": after["position"]})
    merge = {field: after[field] for field in READINGS}
    merge["position"] = after["position"]

    return after, patch, merge


EDITS = {
    "qc_flag": qc_flag,
    "sensor_offline": sensor_offline,
    "drop_first_sensor": drop_first_sensor,
    "recalibrate": recalibrate,
}
