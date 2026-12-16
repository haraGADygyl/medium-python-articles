"""Keys and strings: UTF-16 order, escapes, and what JCS leaves alone.

    python3 strings_check.py > output-strings.txt
"""
import json
import unicodedata

import jcs
import rfc8785

from common import compact, digest, jq, node, php, postgres, python_sorted

# Calibration offsets keyed by station label. The labels are the point: the first
# is in the Basic Multilingual Plane (U+FB01), the second is outside it (U+1F30A).
OFFSETS = {"ﬁrth": 0.4, "\U0001f30a buoy": 0.7, "deep": 0.1}


def encode_all(value) -> dict[str, str]:
    """The value through every encoder that sorts keys."""
    line = [compact(value)]

    return {
        "rfc8785": rfc8785.dumps(value).decode(),
        "jcs": jcs.canonicalize(value).decode(),
        "canonicalize": node("canonicalize", line)[0],
        "python sort_keys": python_sorted(value),
        "sort_keys, utf-8": json.dumps(value, sort_keys=True, ensure_ascii=False,
                                       separators=(",", ":")),
        "jq -cS": jq(line)[0],
        "php ksort": php(line)[0],
        "postgres jsonb": postgres(line)[0],
    }


def show(title: str, value) -> None:
    """One row per encoder, marked when it equals the RFC 8785 form."""
    print(f"== {title} ==")
    rows = encode_all(value)

    for name, text in rows.items():
        mark = "ok " if text == rows["rfc8785"] else "DIFF"
        print(f"{name:<18}{mark:<5}{text}")

    print()


def main() -> None:
    show("Key order: U+FB01 against U+1F30A", OFFSETS)
    show("Strings: slash, accent, control character",
         {"unit": "m/s", "station": "Porté", "raw": "\u000f"})

    print("== JCS does not normalise Unicode ==")

    for form in ("NFC", "NFD"):
        text = unicodedata.normalize(form, "Porté")
        canonical = rfc8785.dumps({"station": text})
        print(f"{form}: {len(canonical)} bytes  {digest(canonical)[:16]}")

    print("\n== Input JCS must refuse ==")
    cases = {
        "lone surrogate": '{"notes":"\\ud83c"}',
        "id 2**53 + 1": '{"observation_id":9007199254740993}',
        "id 2**53": '{"observation_id":9007199254740992}',
        "NaN": '{"wave_height_m":NaN}',
        "duplicate key": '{"qc_passed":false,"qc_passed":true}',
    }

    for label, text in cases.items():
        print(label)
        value = json.loads(text)

        for name, encode in [("rfc8785", rfc8785.dumps), ("jcs", jcs.canonicalize)]:
            try:
                print(f"  {name:<14}{encode(value).decode()}")
            except Exception as error:
                print(f"  {name:<14}{type(error).__name__}: {str(error)[:90]}")

        print(f"  {'canonicalize':<14}{node('canonicalize', [text])[0]}")


if __name__ == "__main__":
    main()
