"""Sign one record, then change the text on the wire. Which changes still verify?

A canonical signature covers the parsed value, not the bytes received, so every
edit the parser erases is invisible to it. Two records are signed: the series'
record with its numeric id (Node only, because both Python libraries refuse it)
and the same record with the id as a string.

    python3 tamper.py > output-tamper.txt
"""
import base64
import json
import subprocess

import rfc8785
import simdjson
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import (Encoding,
                                                          NoEncryption,
                                                          PrivateFormat)

from common import HERE, build, compact, string_id

# A fixed key, so the run is reproducible. It signs nothing but this demo.
KEY = Ed25519PrivateKey.from_private_bytes(bytes(range(32)))


def edits(text: str) -> dict[str, str]:
    """Wire texts derived from the signed one; each replace must hit."""
    def swap(old: str, new: str) -> str:
        if text.count(old) != 1:
            raise ValueError(f"{old!r} occurs {text.count(old)} times")

        return text.replace(old, new)

    record = json.loads(text)

    return {
        "keys reversed, indented": json.dumps(dict(reversed(record.items())), indent=2),
        "12.0 written as 1.2e1": swap('"water_temp_c":12.0', '"water_temp_c":1.2e1'),
        "lat with 20 extra digits": swap('57.21621', '57.21621' + '0' * 19 + '7'),
        "id ...993 -> ...992": swap('9007199254740993', '9007199254740992'),
        "id ...993 -> ...994": swap('9007199254740993', '9007199254740994'),
        "duplicate qc_passed:false first":
            swap('"qc_passed":true', '"qc_passed":false,"qc_passed":true'),
        "qc_passed true -> false": swap('"qc_passed":true', '"qc_passed":false'),
    }


def node_verify(signed: str, received: list[str]) -> dict:
    """Sign and verify in Node with the canonicalize package."""
    pem = KEY.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption()).decode()
    job = json.dumps({"key": pem, "signed": signed, "received": received})
    result = subprocess.run(["node", "signer.mjs"], input=job, cwd=HERE, check=True,
                            capture_output=True, text=True)

    return json.loads(result.stdout)


def unique_keys(pairs: list[tuple]) -> dict:
    """object_pairs_hook that refuses duplicate keys."""
    if len({key for key, _ in pairs}) != len(pairs):
        raise ValueError("duplicate key")

    return dict(pairs)


def python_verify(signature: bytes, text: str, strict: bool) -> str:
    """json.loads + rfc8785 + Ed25519; strict also refuses duplicate keys."""
    try:
        value = json.loads(text, object_pairs_hook=unique_keys if strict else None)
        KEY.public_key().verify(signature, rfc8785.dumps(value))
        return "VERIFIES"
    except InvalidSignature:
        return "rejected"
    except ValueError as error:
        return f"refused ({type(error).__name__})"


def main() -> None:
    record = build(1)[0]
    numeric, stringy = compact(record), compact(string_id(record))

    print("== 1. Numeric id, signed and verified by Node canonicalize ==")
    wires = edits(numeric)
    outcome = node_verify(numeric, list(wires.values()))

    for label, ok in zip(wires, outcome["verified"]):
        print(f"{label:<34}{'VERIFIES' if ok else 'rejected'}")

    signed_id = json.loads(outcome["canonical"])["observation_id"]
    print(f"id in the signed bytes: {signed_id}; id in the record: "
          f"{record['observation_id']}")
    print(f"python verifier on the untouched text: "
          f"{python_verify(b'', numeric, strict=False)}")

    print("\n== 2. String id, signed and verified by Python rfc8785 ==")
    signature = KEY.sign(rfc8785.dumps(json.loads(stringy)))
    print(f"{'':<34}{'json.loads':<14}{'+ unique_keys'}")

    for label, text in edits(stringy).items():
        print(f"{label:<34}{python_verify(signature, text, False):<14}"
              f"{python_verify(signature, text, True)}")

    again = node_verify(stringy, [])
    print(f"Node and Python signatures identical: "
          f"{again['signature'] == base64.b64encode(signature).decode()}")

    print("\n== 3. What a consumer of the forwarded text reads ==")
    forged_id = wires["id ...993 -> ...992"]
    doubled = edits(stringy)["duplicate qc_passed:false first"]
    print(f"json.loads id:            {json.loads(forged_id)['observation_id']}")
    print(f"json.loads qc_passed:     {json.loads(doubled)['qc_passed']}")
    print(f"simdjson qc_passed:       "
          f"{simdjson.Parser().parse(doubled.encode())['qc_passed']}")

    print("\n== 4. All 50,000 numeric ids ==")
    ids = [r["observation_id"] for r in build(50_000)]
    print(f"ids: {len(set(ids)):,}; distinct after JSON.parse: "
          f"{len({float(i) for i in ids}):,}")
    print(f"ids JSON.parse changes: {sum(int(float(i)) != i for i in ids):,}")
    forgeable = sum(float(i) in (float(i - 1), float(i + 1)) for i in ids)
    print(f"ids with a neighbour that signs the same: {forgeable:,}")


if __name__ == "__main__":
    main()
