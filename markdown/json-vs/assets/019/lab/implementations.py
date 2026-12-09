"""Eight patches the RFC says must fail, against two popular libraries.

Python jsonpatch 1.48 and npm fast-json-patch 3.1.3, the latter in its default
mode and with validation switched on, on the series' first record. Each patch
is either invalid under RFC 6902 / RFC 6901 or must fail at its `test`.

    python3 implementations.py > output-implementations.txt
"""
import copy
import json
import subprocess
from importlib.metadata import version
from pathlib import Path

import jsonpatch
from jsonpointer import JsonPointerException

from edits import build

HERE = Path(__file__).parent
# Changed by JSON.parse/JSON.stringify alone, before any patch runs.
ROUND_TRIP = {"/observation_id", "/water_temp_c"}

CASES = [
    ("replace a key that is not there",
     [{"op": "replace", "path": "/qc_pased", "value": False}]),
    ("remove a key that is not there",
     [{"op": "remove", "path": "/note"}]),
    ("array index with a leading zero",
     [{"op": "replace", "path": "/sensors/01/status", "value": "ok"}]),
    ("add at index 7 of a 3-item array",
     [{"op": "add", "path": "/sensors/7",
       "value": {"tag": "gps", "status": "ok", "samples": 0}}]),
    ("replace with no value member",
     [{"op": "replace", "path": "/qc_passed"}]),
    ("test true against 1",
     [{"op": "test", "path": "/qc_passed", "value": 1}]),
    ("test id against id - 1",
     [{"op": "test", "path": "/observation_id", "value": 9007199254740992}]),
    ("second op fails",
     [{"op": "replace", "path": "/qc_passed", "value": False},
      {"op": "test", "path": "/buoy_id", "value": "NE-09"}]),
]


def python_run(record: dict, patch: list, in_place: bool) -> dict:
    """Apply with jsonpatch and report the same fields cases.js reports."""
    doc = copy.deepcopy(record)
    before = json.dumps(doc)

    try:
        result = jsonpatch.apply_patch(doc, patch, in_place=in_place)
        return {"ok": True, "result": json.dumps(result, separators=(",", ":")),
                "mutated": json.dumps(doc) != before}
    except (jsonpatch.JsonPatchException, JsonPointerException) as error:
        return {"ok": False, "error": type(error).__name__,
                "mutated": json.dumps(doc) != before}


def cell(outcome: dict) -> str:
    """'rejected' or 'applied', plus a mark when the input was left modified."""
    text = "rejected" if not outcome["ok"] else "APPLIED"

    if not outcome["ok"] and outcome["mutated"]:
        text = "half-applied"

    return text


def main() -> None:
    record = build(1)[0]
    record_text = json.dumps(record, separators=(",", ":"))
    payload = json.dumps({"record": record_text, "cases": CASES})
    node = subprocess.run(["node", "cases.js"], cwd=HERE, input=payload,
                          capture_output=True, text=True, check=True)
    js = json.loads(node.stdout)
    fjp_version = json.loads((HERE / "node_modules/fast-json-patch/package.json")
                             .read_text())["version"]

    print(f"jsonpatch {version('jsonpatch')}, fast-json-patch {fjp_version}, "
          f"node {subprocess.run(['node', '--version'], capture_output=True, text=True).stdout.strip()}")
    print("Every patch below must be rejected under RFC 6902.\n")
    header = (f"{'patch':<34}{'jsonpatch':<16}{'jsonpatch':<26}"
              f"{'fast-json-patch':<26}{'fast-json-patch':<24}")
    print(header)
    print(f"{'':<34}{'(default)':<16}{'(in_place=True)':<26}"
          f"{'(default)':<26}{'(validate=true)':<24}")

    for index, (name, patch) in enumerate(CASES):
        copied = python_run(record, patch, in_place=False)
        in_place = python_run(record, patch, in_place=True)
        print(f"{name:<34}{cell(copied):<16}{cell(in_place):<26}"
              f"{cell(js['default'][index]):<26}{cell(js['validate'][index]):<24}")

    print("\nWhat fast-json-patch (default) produced for the applied ones:")

    for index, (name, _) in enumerate(CASES):
        outcome = js["default"][index]

        if outcome["ok"]:
            result = json.loads(outcome["result"])
            diff = [op for op in jsonpatch.make_patch(record, result).patch
                    if op["path"] not in ROUND_TRIP]
            print(f"  {name}: {json.dumps(diff, separators=(',', ':'))}")

    sample = json.loads(js["default"][0]["result"])
    print(f"  and every applied result came back from the JavaScript round "
          f"trip with observation_id {sample['observation_id']} (sent "
          f"{record['observation_id']}) and water_temp_c {sample['water_temp_c']!r} "
          f"(sent {record['water_temp_c']!r})")

    print("\nThe same edit (decommission the first sensor) diffed by each library:")
    after = copy.deepcopy(record)
    after["sensors"].pop(0)
    ours = jsonpatch.make_patch(record, after).patch
    print(f"  jsonpatch.make_patch: {len(ours)} op(s), "
          f"{len(json.dumps(ours, separators=(',', ':')))} bytes: {json.dumps(ours)}")
    theirs = js["compare"]
    print(f"  fast-json-patch.compare: {len(theirs)} op(s), "
          f"{len(json.dumps(theirs, separators=(',', ':')))} bytes: {json.dumps(theirs)}")


if __name__ == "__main__":
    main()
