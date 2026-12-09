"""JSON Merge Patch (RFC 7396) in a dozen lines, and the three things it cannot say.

The implementation follows the RFC's pseudocode; the demo checks it against the
npm json-merge-patch package on the same cases, then shows on the series' record
what a merge patch cannot express.

    python3 merge.py > output-merge.txt
"""
import copy
import json
import subprocess
from pathlib import Path

from edits import build

HERE = Path(__file__).parent


def merge_patch(target, patch):
    """Return target with patch merged in; neither argument is modified."""
    if not isinstance(patch, dict):
        return copy.deepcopy(patch)

    merged = copy.deepcopy(target) if isinstance(target, dict) else {}

    for key, value in patch.items():
        if value is None:
            merged.pop(key, None)
        else:
            merged[key] = merge_patch(merged.get(key), value)

    return merged


def node_merge(target, patch):
    """The same merge, done by the npm json-merge-patch package."""
    script = ("const mp = require('./node_modules/json-merge-patch');"
              "const [t, p] = JSON.parse(require('fs').readFileSync(0, 'utf8'));"
              "process.stdout.write(JSON.stringify(mp.apply(t, p)));")
    result = subprocess.run(["node", "-e", script], cwd=HERE, check=True,
                            input=json.dumps([target, patch]), capture_output=True,
                            text=True)

    return json.loads(result.stdout)


def main() -> None:
    record = build(1)[0]
    noted = {**record, "notes": "drifted off station"}

    print("1. Setting a nullable field back to null")
    cleared = merge_patch(noted, {"notes": None})
    print(f"   patch {{\"notes\": null}} -> 'notes' in record: {'notes' in cleared}")
    print(f"   npm json-merge-patch also drops it: "
          f"{'notes' not in node_merge(noted, {'notes': None})}")

    print("\n2. Changing one field of one array element")
    one_sensor = copy.deepcopy(record["sensors"])
    one_sensor[1]["status"] = "offline"
    patch = {"sensors": one_sensor}
    print(f"   merge patch must resend the array: {len(json.dumps(patch, separators=(',', ':')))} bytes")
    print(f"   JSON Patch replace op: "
          f"{len(json.dumps([{'op': 'replace', 'path': '/sensors/1/status', 'value': 'offline'}], separators=(',', ':')))} bytes")
    sent_partial = merge_patch(record, {"sensors": [{"status": "offline"}]})
    print(f"   sending only the changed element leaves "
          f"{len(sent_partial['sensors'])} sensor: {sent_partial['sensors']}")

    print("\n3. Guarding against a concurrent edit")
    print("   merge patch has no test operation; the guard must live in an "
          "If-Match header")

    print("\n4. Agreement with npm json-merge-patch on the series' record")
    cases = [
        {"qc_passed": False, "notes": "spike removed by QC"},
        {"position": {"lat": 57.21663}},
        {"position": None},
        {"sensors": []},
        {"notes": None, "buoy_id": "NE-09"},
    ]

    for case in cases:
        ours = merge_patch(record, case)
        theirs = node_merge(record, case)
        same_id = ours["observation_id"] == theirs["observation_id"]
        ours.pop("observation_id")
        theirs.pop("observation_id")
        print(f"   {json.dumps(case):<52} same fields: {ours == theirs}, "
              f"same id: {same_id}")

    print(f"   observation_id after the Node round trip: "
          f"{node_merge(record, {})['observation_id']} "
          f"(sent {record['observation_id']})")


if __name__ == "__main__":
    main()
