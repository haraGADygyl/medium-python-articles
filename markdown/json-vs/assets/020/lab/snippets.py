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
