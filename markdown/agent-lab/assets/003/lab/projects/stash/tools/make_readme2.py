"""Build spec2/README.md from spec/README.md plus the hash section."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
text = (ROOT / "spec" / "README.md").read_text()

SUBS = [
    ("`SAVE` and `LOAD` copy the store to and from a file.\n",
     "`SAVE` and `LOAD` copy the store to and from a file.\n\n"
     "**New in this version:** a key can hold a *hash* (a map from fields to values) as well as a\n"
     "string. Sections marked \"New in this version\" describe it; everything else is unchanged.\n"),
    ("Every command writes exactly one line, except `KEYS`. The forms are:",
     "Every command writes exactly one line, except `KEYS` and `HGETALL`. The forms are:"),
    ("| `(list) N` and N more lines | the result of `KEYS` |\n",
     "| `(list) N` and N more lines | the result of `KEYS` |\n"
     "| `(hash) N` and N more lines | the result of `HGETALL` (new in this version) |\n"),
    ("`ERR cannot write file`.\n",
     "`ERR cannot write file`, and (new in this version) `ERR wrong type`.\n"),
    ("| `EXPIRE key seconds` | 3 |\n",
     "| `EXPIRE key seconds` | 3 |\n"
     "| `HSET key field value [field value ...]` (new) | 4, 6, 8, ... (even, at least 4) |\n"
     "| `HGET key field` (new) | 3 |\n"
     "| `HDEL key field [field ...]` (new) | 3 or more |\n"
     "| `HLEN key`, `HGETALL key` (new) | 2 |\n"
     "| `HINCR key field delta` (new) | 4 |\n"),
    ("**`SET key value`** stores the string, replacing any existing key and removing any expiry.",
     "**`SET key value`** stores the string, replacing any existing key (string or hash) and\nremoving any expiry."),
    ("**`GET key`** answers the value, or `(nil)` if the key does not exist.",
     "**`GET key`** answers the value, or `(nil)` if the key does not exist. New in this version:\n"
     "`GET` and `INCR` on a key holding a hash answer `ERR wrong type`."),
    ("**`SAVE file`** writes every existing key, with its value and expiry, and the clock to `file`,",
     "**`SAVE file`** writes every existing key, with its value (string or hash) and expiry, and the\nclock to `file`,"),
]
for old, new in SUBS:
    assert text.count(old) == 1, old
    text = text.replace(old, new)

HASHES = """## Hashes (new in this version)

A key holds either a string or a hash. A hash maps fields to values; both are arbitrary
strings, compared exactly, the empty string included. A hash always has at least one field:
when its last field is removed, the key itself is removed (`EXISTS` answers 0, `TTL` -2).

The hash commands below, used on a key holding a string, answer `ERR wrong type`, and so do
`GET` and `INCR` on a key holding a hash. The type check is a problem with the stored data, so
it comes after the argument checks: `INCR h x` answers `ERR not an integer` whatever `h` holds.
A key that is gone (missing or expired) has no type, so any command may create it afresh.

`SET` replaces a hash like any key. `DEL`, `EXISTS`, `EXPIRE`, `TTL`, `KEYS` and expiry work on
hashes exactly as on strings. `ROLLBACK` puts a hash back exactly as it was at the `BEGIN`:
every field, every value, its expiry, or its absence. `SAVE` and `LOAD` keep hashes, with their
fields and expiry.

**`HSET key field value [field value ...]`** sets the fields, left to right, and answers
`(integer) N`, the number of fields that did not exist before the command. A field named twice
in one command counts once and ends with the last value. A missing key becomes a new hash with
no expiry; an existing hash keeps its expiry.

**`HGET key field`** answers the field's value in quoted form, or `(nil)` if the key or the
field does not exist.

**`HDEL key field [field ...]`** removes the fields, left to right, and answers `(integer) N`,
the number that existed. A missing key answers `(integer) 0`.

**`HLEN key`** answers `(integer) N`, the number of fields; 0 for a missing key.

**`HGETALL key`** answers `(hash) N`, then one line per field, sorted like `KEYS` output by
the field itself (not its printed form): the field in quoted form, one space, the value in
quoted form. A missing key answers
`(hash) 0`.

**`HINCR key field delta`** works like `INCR` on one field: the field's value must be an
integer (else `ERR not an integer`), a missing field or key counts as 0, the result is stored
as decimal text and answered as `(integer) N`, and a result outside the signed 64-bit range is
`ERR overflow` with nothing changed. A missing key becomes a new hash with no expiry; an
existing hash keeps its expiry.

Example (new in this version):

```
HSET user name "Ada L" lang en
HINCR user visits 3
HGETALL user
GET user
```

answers:

```
(integer) 2
(integer) 3
(hash) 3
"lang" "en"
"name" "Ada L"
"visits" "3"
ERR wrong type
```

## Example
"""
assert text.count("## Example\n") == 1
text = text.replace("## Example\n", HASHES)
(ROOT / "spec2" / "README.md").write_text(text)
print(len(text.split()), "words")
