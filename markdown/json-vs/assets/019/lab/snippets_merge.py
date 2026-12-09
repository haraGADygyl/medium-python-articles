import copy


def merge_patch(target, patch):
    """RFC 7396: return target with patch merged in, without modifying either."""
    if not isinstance(patch, dict):
        return copy.deepcopy(patch)

    merged = copy.deepcopy(target) if isinstance(target, dict) else {}

    for key, value in patch.items():
        if value is None:
            merged.pop(key, None)
        else:
            merged[key] = merge_patch(merged.get(key), value)

    return merged


reading = {"buoy_id": "NE-08", "qc_passed": True, "notes": "drifted off station"}

print(merge_patch(reading, {"qc_passed": False}))
# {'buoy_id': 'NE-08', 'qc_passed': False, 'notes': 'drifted off station'}

print(merge_patch(reading, {"notes": None}))
# {'buoy_id': 'NE-08', 'qc_passed': True}
