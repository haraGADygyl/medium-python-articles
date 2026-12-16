# JSON vs. Canonical JSON

#### `sort_keys=True` gave the right hash for 79% of 50,000 records. RFC 8785 gets all of them, yet a Node verifier still accepted a record whose id had been changed

**By Tihomir Manushev**

*Dec 16, 2026 · 5 min read*

---

JSON defines what a document means, not which bytes it has. Key order, whitespace, escapes and the spelling of a number are all up to the encoder. For most systems that freedom costs nothing, because the other side parses the text and gets the same values back.

It becomes a problem when you hash or sign the document. A hash covers bytes, so two equal documents with different bytes get different hashes. A signature made by a Python service then fails in a Node service that holds exactly the same data.

**Canonical JSON** gives each document one byte sequence. The usual form is the JSON Canonicalization Scheme, **JCS**, in RFC 8785. I ran all 50,000 of the series' buoy records through nine encoders, then signed one record and edited the text to see what the signature would miss.

---

### The same document, both ways

This is the series' first record, with one change I explain below: the id is a string.

```json
{
  "observation_id": "9007199254740993",
  "buoy_id": "NE-08",
  "recorded_at": "2026-02-11T00:00:00+00:00",
  "position": {"lat": 57.21621, "lon": -2.37579},
  "wave_height_m": 3.5,
  "water_temp_c": 12.0,
  "wind_gust_ms": 10.7,
  "battery_v": 13.12,
  "qc_passed": true,
  "notes": null,
  "sensors": [
    {"tag": "accelerometer", "status": "offline", "samples": 1933},
    {"tag": "thermistor", "status": "degraded", "samples": 1866},
    {"tag": "anemometer", "status": "degraded", "samples": 318}
  ]
}
```

In canonical form it is a single line of 427 bytes, wrapped here to fit:

```
{"battery_v":13.12,"buoy_id":"NE-08","notes":null,
"observation_id":"9007199254740993","position":{"lat":57.21621,
"lon":-2.37579},"qc_passed":true,"recorded_at":"2026-02-11T00:00:00+00:00",
"sensors":[{"samples":1933,"status":"offline","tag":"accelerometer"},
{"samples":1866,"status":"degraded","tag":"thermistor"},
{"samples":318,"status":"degraded","tag":"anemometer"}],
"water_temp_c":12,"wave_height_m":3.5,"wind_gust_ms":10.7}
```

It is still valid JSON, and any parser reads it. Keys are sorted at every level, arrays keep their order, whitespace is gone, and `12.0` became `12`.

---

### What canonical JSON actually changes

JCS pins down three things. Keys are sorted by their UTF-16 code units. Strings escape only quotes, backslashes and control characters, and everything else is written as plain UTF-8. Numbers are written exactly as JavaScript's `JSON.stringify` writes them.

The number rule is the one homemade versions miss:

```python
import hashlib
import json

import rfc8785

gateway = '{"buoy_id":"NE-08","water_temp_c":12.0,"wave_height_m":3.5}'
archive = '{"wave_height_m":3.5,"water_temp_c":12,"buoy_id":"NE-08"}'


def fingerprint(data: bytes) -> str:
    """First 12 hex digits of the SHA-256."""
    return hashlib.sha256(data).hexdigest()[:12]


def sorted_keys(text: str) -> bytes:
    """The usual homemade canonical form."""
    return json.dumps(json.loads(text), sort_keys=True,
                      separators=(",", ":")).encode()


print(json.loads(gateway) == json.loads(archive))  # True

print(fingerprint(sorted_keys(gateway)), fingerprint(sorted_keys(archive)))
# dbd19bd8a035 61bef372d4cb

print(fingerprint(rfc8785.dumps(json.loads(gateway))),
      fingerprint(rfc8785.dumps(json.loads(archive))))
# 61bef372d4cb 61bef372d4cb

print(rfc8785.dumps(json.loads(gateway)).decode())
# {"buoy_id":"NE-08","water_temp_c":12,"wave_height_m":3.5}
```

Both texts parse to equal dictionaries. `sort_keys=True` fixes the key order, but Python keeps `12.0` a float and writes it as `12.0`, while the archive's `12` stays an integer. The two hashes differ. `rfc8785` writes `12` for both.

Here is how often each encoder produced the canonical bytes for the full dataset:

```
encoder                    identical to RFC 8785, of 50,000
python json.dumps               0    0.00%
python sort_keys compact   39,586   79.17%
node JSON.stringify             0    0.00%
jq -cS                     39,586   79.17%
postgres jsonb::text            0    0.00%
php ksort + json_encode    50,000  100.00%
rfc8785 (python)           50,000  100.00%
jcs (python)               50,000  100.00%
canonicalize (node)        50,000  100.00%
```

79% is worse than 0%. An encoder that never matches fails the first test you write. This one passes most tests, and then disagrees with a JCS peer on one record in five, whenever a reading happens to land on a whole number. All 10,414 misses contain such a float.

PHP's 100% is luck. The payload has no slashes and no accents, and `json_encode` escapes both by default: `m/s` comes out as `m\/s`. Key order has a similar trap. JCS puts the key `🌊 buoy` before `ﬁrth` (spelled with the single character U+FB01), because the emoji's first UTF-16 unit is D83C. Python, jq, PHP and Postgres all put them the other way round.

---

### What the signature does not cover

A canonical signature covers the parsed value, not the text you received. Any edit that the parser erases is invisible to it. I signed the first record with Ed25519, changed the text, and verified it again. The middle column uses the numeric id and npm's `canonicalize`. The right one uses the string id and Python's `rfc8785`:

```
edit to the signed text            Node, numeric id   Python, string id
keys reversed, indented            verifies           verifies
12.0 written as 1.2e1              verifies           verifies
id ...993 changed to ...992        VERIFIES           rejected
duplicate qc_passed:false first    VERIFIES           VERIFIES
qc_passed true -> false            rejected           rejected
```

The first two rows are the feature. The next two are holes.

**Large numbers.** JCS numbers are IEEE 754 doubles, and 9007199254740993 is not one. `JSON.parse` rounds it to …992 before the canonicalizer sees it, so both ids produce the same signed bytes. In this dataset 50,000 distinct ids collapse to 25,001, and 37,500 of them have a neighbour that signs identically. The RFC requires such numbers to be strings. Both Python libraries enforce that and refuse the record. The Node library can't, because the original digits are already gone.

**Duplicate keys.** With `"qc_passed":false,"qc_passed":true`, `json.loads` and `JSON.parse` keep the last value, so the signature holds. If you forward the original text to a parser that returns the first one, it reads something else: `pysimdjson` returned `False` from a document whose signature says `True`. The RFC bans duplicates, but your parser has to be the one that checks.

A safe verifier closes both holes and returns the document it verified, not the one it received:

```python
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
```

`unique_keys` sees every object's pairs before Python merges them. The last line of `open_sealed` matters most: the caller gets a value parsed from the signed bytes, so nothing outside the signature leaks through. The four inputs are a harmless reformatting, a changed id, a duplicate key, and a numeric id.

---

### The measurement

JCS is not a size optimisation. With string ids, the 50,000 records are:

```
JSON Lines                        raw     gzip -9
compact JSON               20,890,507   1,871,014
JCS                        20,868,163   1,919,183
```

Dropping the `.0`s saved 0.1% raw, and the sorted order gzipped 2.6% bigger.

The cost is time, best of five runs, per record:

```
Python                       us/record
json.dumps compact                6.80
json.dumps sort_keys              8.50
jcs.canonicalize                 40.70
rfc8785.dumps                    42.38
sha256 of received bytes          0.62
loads + rfc8785 + sha256         50.74
Ed25519 verify                  103.04
```

Both Python libraries do this work in pure Python, at about six times the cost of `json.dumps`. Parsing, canonicalizing and hashing takes 82 times as long as hashing the bytes that arrived. Next to an Ed25519 check that is about 50% extra, and next to a plain hash it is nearly the whole bill. In Node, `canonicalize` took 7.1 µs against 1.7 for `JSON.stringify`.

On correctness, all three JCS libraries passed the 24 finite number samples in the RFC's appendix. The two Python ones also matched V8 on two million random doubles.

---

### Where JSON still wins

**When you can keep the original bytes.** Sign the exact body you send, put the signature in a header, and verify before parsing. GitHub's webhooks work this way. There is no canonicalizer to trust, duplicate keys and big integers can't slip past the signature, and it costs 0.62 µs. Any proxy or framework that re-serialises the body breaks it.

**When the signature has to travel with the data.** A JWS carries the payload as base64url, which protects the exact bytes. The average record grows from 417 bytes to 664 and stops being readable.

**When only one program writes the hashes.** For a cache key or an ETag, `sort_keys=True` is fine. A mismatch there costs a cache miss, not a rejected signature.

---

### Conclusion

Use JCS when the bytes will not survive the trip: documents stored in `jsonb`, re-encoded by another service, or carrying their signature in a field that readers should still be able to read. It is also a good fit for content addressing across languages. Use a real library, because sorted keys are not canonical JSON.

The costs are a slower path, a number model limited to doubles, and a signature that covers meaning instead of text. Send large ids and exact decimals as strings, reject duplicate keys, and act only on what you parsed from the canonical bytes. If you can sign the raw bytes instead, do that.
