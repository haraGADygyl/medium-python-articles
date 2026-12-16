import hashlib
import hmac
import json

import rfc8785

SECRET = b"harbour-demo-key"


def unique_keys(pairs: list[tuple]) -> dict:
    """Refuse an object that names the same key twice."""
    if len({key for key, _ in pairs}) != len(pairs):
        raise ValueError("duplicate key")

    return dict(pairs)


def seal(canonical: bytes) -> str:
    """HMAC-SHA256 of the canonical bytes."""
    return hmac.new(SECRET, canonical, hashlib.sha256).hexdigest()


def open_sealed(text: str, mac: str) -> dict:
    """Verify the text and return the document that was signed."""
    canonical = rfc8785.dumps(json.loads(text, object_pairs_hook=unique_keys))

    if not hmac.compare_digest(seal(canonical), mac):
        raise ValueError("signature mismatch")

    return json.loads(canonical)


mac = seal(rfc8785.dumps({"observation_id": "9007199254740993", "qc_passed": True}))

received = [
    '{"qc_passed": true, "observation_id": "9007199254740993"}',
    '{"observation_id":"9007199254740992","qc_passed":true}',
    '{"observation_id":"9007199254740993","qc_passed":false,"qc_passed":true}',
    '{"observation_id":9007199254740993,"qc_passed":true}',
]

for text in received:
    try:
        print(open_sealed(text, mac))
    except ValueError as error:
        print(error)

# {'observation_id': '9007199254740993', 'qc_passed': True}
# signature mismatch
# duplicate key
# 9007199254740993 exceeds safe integer domain for JSON floats
