"""The six JSON Patch operations on the series' record, then two concurrent edits.

    python3 operations.py > output-operations.txt
"""
import copy
import json

import jsonpatch

from edits import build


def show(label: str, value) -> None:
    """One compact line per result."""
    print(f"{label}: {json.dumps(value, separators=(',', ':'))}")


def main() -> None:
    record = build(1)[0]

    print("== All six operations, applied in order ==")
    six_ops = [
        {"op": "test", "path": "/buoy_id", "value": "NE-08"},
        {"op": "replace", "path": "/qc_passed", "value": False},
        {"op": "add", "path": "/sensors/-",
         "value": {"tag": "gps", "status": "ok", "samples": 412}},
        {"op": "remove", "path": "/sensors/0"},
        {"op": "copy", "from": "/recorded_at", "path": "/reviewed_from"},
        {"op": "move", "from": "/notes", "path": "/qc_notes"},
    ]
    patched = jsonpatch.apply_patch(record, six_ops)
    show("sensors", [s["tag"] for s in patched["sensors"]])
    show("qc_passed, reviewed_from, qc_notes",
         [patched["qc_passed"], patched["reviewed_from"], patched["qc_notes"]])
    print(f"'notes' still present: {'notes' in patched}; "
          f"original untouched: {record['qc_passed']}")
    print(f"patch is {len(json.dumps(six_ops, separators=(',', ':')))} bytes, "
          f"record is {len(json.dumps(record, separators=(',', ':')))}")

    print("\n== Operations run in sequence: indices shift ==")
    meant = [{"op": "remove", "path": "/sensors/0"},
             {"op": "remove", "path": "/sensors/1"}]
    shifted = jsonpatch.apply_patch(record, meant)
    show("removing /sensors/0 then /sensors/1 leaves", [s["tag"] for s in shifted["sensors"]])

    print("\n== Two QC operators, one record ==")
    server = copy.deepcopy(record)
    # Ana decommissions the accelerometer.
    ana = [{"op": "remove", "path": "/sensors/0"}]
    # Ben, still looking at the old copy, marks the thermistor (index 1) ok.
    ben_blind = [{"op": "replace", "path": "/sensors/1/status", "value": "ok"}]
    ben_guarded = [{"op": "test", "path": "/sensors/1/tag", "value": "thermistor"},
                   {"op": "replace", "path": "/sensors/1/status", "value": "ok"}]

    server = jsonpatch.apply_patch(server, ana)
    blind_result = jsonpatch.apply_patch(server, ben_blind)
    show("without test", [(s["tag"], s["status"]) for s in blind_result["sensors"]])

    try:
        jsonpatch.apply_patch(server, ben_guarded)
    except jsonpatch.JsonPatchTestFailed as error:
        print(f"with test:    JsonPatchTestFailed: {error}")

    print("\n== make_patch derives a patch from two versions ==")
    after = copy.deepcopy(record)
    after["sensors"][1]["status"] = "ok"
    after["notes"] = "thermistor recalibrated"
    show("make_patch", jsonpatch.make_patch(record, after).patch)
    generated = jsonpatch.make_patch(record, after, generate_test_ops=True).patch
    show("with generate_test_ops", generated)

    print("\n== Ben's edit as a generated patch, after Ana's removal ==")
    ben_after = copy.deepcopy(record)
    ben_after["sensors"][1]["status"] = "ok"
    ben_generated = jsonpatch.make_patch(record, ben_after,
                                         generate_test_ops=True).patch
    show("Ben's generated patch", ben_generated)
    result = jsonpatch.apply_patch(server, ben_generated)
    show("applied to the server copy",
         [(s["tag"], s["status"]) for s in result["sensors"]])


if __name__ == "__main__":
    main()
