"""Build spec3..spec6 README.md, each from the previous phase's README.

    python3 tools/make_readmes.py

Each phase: strip the previous phase's "new in this version" markers, apply that phase's edits
(exact substitutions, each must match once), and insert its new sections.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def strip_markers(text: str) -> str:
    text = re.sub(r"\*\*New in this version:\*\*.*?\n\n", "", text, flags=re.S)
    text = re.sub(r"## Changed in this version\n.*?(?=\n## )", "", text, flags=re.S)
    text = re.sub(r"New in this version:\s*", "", text)
    text = re.sub(r"Changed in this version:\s*", "", text)
    text = text.replace(" (new in this version)", "").replace("(new in this version) ", "")
    text = text.replace(" (changed in this version)", "").replace("(changed in this version) ", "")
    text = re.sub(r"\s?\([^()]*\b(?:new|changed) in this version\)", "", text)
    text = text.replace(" (new) |", " |")
    text = re.sub(r"\n{3,}", "\n\n", text)
    for marker in ("new in this version", "changed in this version"):
        assert marker not in text.lower(), f"marker left behind: {marker}"
    return text


def apply(text: str, edits: list[tuple[str, str]]) -> str:
    for old, new in edits:
        assert text.count(old) == 1, f"edit does not match exactly once: {old[:70]!r}"
        text = text.replace(old, new)
    return text


def before_example(text: str, section: str) -> str:
    """Insert a section just before the closing '## Example' section."""
    return apply(text, [("\n## Example\n", "\n" + section.rstrip("\n") + "\n\n## Example\n")])


# --------------------------------------------------------------------------------- phase 3

LISTS = r"""## Lists (new in this version)

A key can also hold a list: a sequence of strings called elements, in order, repeats allowed.
A list always has at least one element: when its last element is removed, the key itself is
removed.

The list commands below answer `ERR wrong type` on a key holding a string or a hash; `GET`,
`INCR` and the hash commands answer `ERR wrong type` on a key holding a list. As with hashes,
the type check comes after the argument checks. `SET` replaces a list like any key; `DEL`,
`EXISTS`, `EXPIRE`, `TTL`, `KEYS` and expiry work on lists as on any key; `ROLLBACK` puts a list
back exactly as it was at the `BEGIN`; `SAVE` and `LOAD` keep lists, in order, with their expiry.

Positions count from 0 at the head (the first element). A negative index counts from the tail:
-1 is the last element, -2 the one before it, and so on. Indexes and counts are integer
arguments.

**`LPUSH key element [element ...]`** inserts the elements at the head one at a time, left to
right, so `LPUSH l a b c` on a missing key leaves the list `c b a`. **`RPUSH`** appends them at
the tail, so `RPUSH l a b c` leaves `a b c`. Both answer `(integer) N`, the new length. A
missing key becomes a new list with no expiry; an existing list keeps its expiry.

**`LPOP key`** removes the first element and answers it in quoted form, or `(nil)` if the key
does not exist. **`LPOP key count`** removes up to `count` elements from the head (`count` is an
integer, else `ERR not an integer`, of at least 0, else `ERR invalid count`) and answers `(list) N` followed by the removed
elements in the order they were removed; a missing key answers `(list) 0`. **`RPOP`** does the
same from the tail, so `RPOP key 2` on the list `a b c` answers `"c"` then `"b"`.

**`LLEN key`** answers `(integer) N`, the number of elements; 0 for a missing key.

**`LINDEX key index`** answers the element at `index` in quoted form, or `(nil)` if the key does
not exist or the index falls outside the list.

**`LRANGE key start stop`** answers `(list) N` followed by the elements from `start` to `stop`,
both included, in list order. Each index is resolved first (a negative index has the length
added to it); then a start below 0 counts as 0 and a stop past the last element counts as the
last element. If the start is then after the stop, or the key does not exist, the answer is
`(list) 0`. Any 64-bit index is allowed: `LRANGE l 0 9223372036854775807` lists everything.

**`LSET key index element`** replaces the element at `index` and answers `OK`. A missing key
answers `ERR no such key`; an index outside the list answers `ERR index out of range`. Both are
problems with the stored data. The list keeps its expiry.

Example:

```
RPUSH queue a b c
LPUSH queue start
LRANGE queue 0 -1
RPOP queue 2
LINDEX queue -1
LLEN queue
```

answers:

```
(integer) 3
(integer) 4
(list) 4
"start"
"a"
"b"
"c"
(list) 2
"c"
"b"
"a"
(integer) 2
```
"""

PHASE3 = [
    ("`SAVE` and `LOAD` copy the store to and from a file.\n",
     "`SAVE` and `LOAD` copy the store to and from a file.\n\n"
     "**New in this version:** a key can hold a *list* as well as a string or a hash. Sections\n"
     "marked \"New in this version\" describe it; everything else is unchanged.\n"),
    ("Every command writes exactly one line, except `KEYS` and `HGETALL`. The forms are:",
     "Every command writes exactly one line, except `KEYS`, `HGETALL`, `LRANGE`, and `LPOP` or\n"
     "`RPOP` with a count. The forms are:"),
    ("| `(list) N` and N more lines | the result of `KEYS` |\n",
     "| `(list) N` and N more lines | the result of `KEYS`, `LRANGE`, and `LPOP`/`RPOP` with a count (the last two new in this version) |\n"),
    ("`ERR cannot write file`, and `ERR wrong type`.\n",
     "`ERR cannot write file`, `ERR wrong type`, and (new in this version) `ERR invalid count`,\n"
     "`ERR no such key`, `ERR index out of range`.\n"),
    ("| `HINCR key field delta` | 4 |\n",
     "| `HINCR key field delta` | 4 |\n"
     "| `LPUSH key element [element ...]`, `RPUSH ...` (new) | 3 or more |\n"
     "| `LPOP key [count]`, `RPOP key [count]` (new) | 2 or 3 |\n"
     "| `LLEN key` (new) | 2 |\n"
     "| `LINDEX key index` (new) | 3 |\n"
     "| `LRANGE key start stop`, `LSET key index element` (new) | 4 |\n"),
    ("replacing any existing key (string or hash)", "replacing any existing key (string, hash or list)"),
    ("`GET` and `INCR` on a key holding a hash answer `ERR wrong type`.",
     "`GET` and `INCR` on a key holding a hash or (new in this version) a list answer\n`ERR wrong type`."),
    ("The hash commands below, used on a key holding a string, answer `ERR wrong type`, and so do",
     "The hash commands below, used on a key holding a string or (new in this version) a list,\n"
     "answer `ERR wrong type`, and so do"),
    ("with its value (string or hash) and expiry", "with its value (string, hash or list) and expiry"),
]


def phase3(text: str) -> str:
    return before_example(apply(strip_markers(text), PHASE3), LISTS)


# --------------------------------------------------------------------------------- phase 4

DATABASES = r"""## Databases (new in this version)

The store holds 16 databases, numbered 0 to 15. A run starts with database 0 selected. Every
command that names a key acts on that key in the selected database only, so the same key can
exist in several databases, each with its own type, value and expiry. The clock is shared by
all databases.

A database number is an integer argument from 0 to 15; any other integer answers
`ERR invalid database`.

**`SELECT index`** makes database `index` the selected one and answers `OK`.

**`DBSIZE`** answers `(integer) N`, the number of existing keys in the selected database.

**`FLUSHDB`** removes every key of the selected database; **`FLUSHALL`** removes every key of
every database. Both answer `OK` and leave the clock alone.

**`MOVE key db`** moves the key, with its value and expiry, from the selected database to
database `db` and answers `(integer) 1`. It answers `(integer) 0` and changes nothing if the key
does not exist in the selected database, or if a key of that name already exists in database
`db`. A `db` equal to the selected database answers `ERR same database`; this is an argument
check.

**`SWAPDB index1 index2`** swaps the whole contents of the two databases, every key with its
value and expiry, and answers `OK`. Swapping a database with itself changes nothing. The
selected database number stays the same, so after `SWAPDB 0 1` with database 0 selected,
commands see what used to be database 1.

**`KEYSPACE`** answers `(list) N`, then one line for each database that has at least one key, in
increasing order of number: `db` followed by the number, a space, `keys=` followed by the number
of keys, a space, and `expires=` followed by how many of those keys have an expiry, for example
`db0 keys=3 expires=1`. Databases without keys are left out.

Transactions span all databases: `ROLLBACK` undoes the changes made in every database since the
`BEGIN`, including those made by `FLUSHDB`, `FLUSHALL`, `MOVE` and `SWAPDB`. Which database is selected is
not part of a transaction, just like the clock: a `SELECT` inside a transaction stays in effect
after `ROLLBACK`.

`SAVE` writes every database and the clock; `LOAD` replaces every database and the clock.
Neither changes which database is selected.

Example:

```
SET name ada
SELECT 1
GET name
SET city paris
DBSIZE
MOVE city 0
SELECT 0
GET city
GET name
```

answers:

```
OK
OK
(nil)
OK
(integer) 1
(integer) 1
OK
"paris"
"ada"
```
"""

PHASE4 = [
    ("Every command writes exactly one line, except `KEYS`, `HGETALL`, `LRANGE`, and `LPOP` or\n"
     "`RPOP` with a count.",
     "Every command writes exactly one line, except `KEYS`, `HGETALL`, `LRANGE`, `LPOP` or `RPOP`\n"
     "with a count, and (new in this version) `KEYSPACE`."),
    ("and `LPOP`/`RPOP` with a count |", "`LPOP`/`RPOP` with a count, and `KEYSPACE` (new in this version) |"),
    ("`SAVE` and `LOAD` copy the store to and from a file.\n",
     "`SAVE` and `LOAD` copy the store to and from a file.\n\n"
     "**New in this version:** the store holds 16 numbered databases, and `SELECT` chooses the one\n"
     "that commands act on. Sections marked \"New in this version\" describe it; everything else is\n"
     "unchanged.\n"),
    ("and `ERR invalid count`,\n`ERR no such key`, `ERR index out of range`.\n",
     "`ERR invalid count`,\n`ERR no such key`, `ERR index out of range`, and (new in this version)\n"
     "`ERR invalid database`, `ERR same database`.\n"),
    ("| `BEGIN`, `COMMIT`, `ROLLBACK` | 1 |\n",
     "| `SELECT index` (new) | 2 |\n"
     "| `MOVE key db`, `SWAPDB index1 index2` (new) | 3 |\n"
     "| `DBSIZE`, `FLUSHDB`, `FLUSHALL`, `KEYSPACE` (new) | 1 |\n"
     "| `BEGIN`, `COMMIT`, `ROLLBACK` | 1 |\n"),
    ("**`KEYS pattern`** answers",
     "**`KEYS pattern`** looks only at the selected database (new in this version) and answers"),
    ("**`SAVE file`** writes every existing key, with its value (string, hash or list) and expiry, and the\n"
     "clock to `file`,\n"
     "replacing the file if it exists, and answers `OK`. **`LOAD file`** replaces the whole store and\n"
     "the clock with the snapshot in `file` and answers `OK`.",
     "**`SAVE file`** writes every existing key of every database (new in this version), with its\n"
     "value (string, hash or list) and expiry, and the clock to `file`, replacing the file if it\n"
     "exists, and answers `OK`. **`LOAD file`** replaces the whole store (every database) and the\n"
     "clock with the snapshot in `file`, without changing which database is selected, and answers\n"
     "`OK`."),
]


def phase4(text: str) -> str:
    return before_example(apply(strip_markers(text), PHASE4), DATABASES)


# --------------------------------------------------------------------------------- phase 5

CHANGED5 = r"""## Changed in this version

Three existing behaviours change in this version. Each is also described in place below,
marked "changed in this version".

1. `SET key value` without `EX` now **keeps** the expiry of the key it replaces, whatever that
   key held. Before, it removed the expiry. The new `PERSIST` command removes an expiry.
2. Integer **arguments** may now start with `+`: `INCR n +5`, `TICK +1` and `LRANGE l +0 -1`
   are valid. The stored values that `INCR` and `HINCR` read still follow the strict syntax, so
   a stored `+5` is still not an integer.
3. Strings are now printed with **control characters escaped**: tab as `\t`, carriage return
   as `\r`, and every other character below U+0020, and U+007F, as `\x` followed by two
   lowercase hexadecimal digits. Quoted tokens accept the matching escapes `\t`, `\r` and
   `\xHH`. Before, tab and carriage return were printed as they are, and `\t` in a quoted token
   was a syntax error.

Example:

```
SET s v EX 10
SET s "tab\there\x07"
TTL s
GET s
INCR n +5
```

answers:

```
OK
OK
(integer) 10
"tab\there\x07"
(integer) 5
```
"""

PHASE5 = [
    ("`SAVE` and `LOAD` copy the store to and from a file.\n",
     "`SAVE` and `LOAD` copy the store to and from a file.\n\n"
     "**New in this version:** three behaviours change (see \"Changed in this version\"), and the\n"
     "new commands `PERSIST`, `EXPIREAT`, `EXPIRETIME`, `GETDEL` and `GETEX` manage expiry. Sections marked \"New in\n"
     "this version\" or \"changed in this version\" describe them; everything else is unchanged.\n\n"
     + CHANGED5),
    ("""Inside, `\\"`
  stands for `"`, `\\\\` for `\\`, `\\n` for a newline, and every other character, space included,
  stands for itself.""",
     """Inside, `\\"`
  stands for `"`, `\\\\` for `\\`, `\\n` for a newline, `\\t` for a tab, `\\r` for a carriage
  return, and `\\xHH`, with exactly two hexadecimal digits `HH` in either case, for the character
  with code point HH, so `\\x41` is `A` and `\\xe9` is `é` (`\\t`, `\\r` and `\\xHH` changed in
  this version). Every other character, space included, stands for itself."""),
    ("""contains a backslash followed by anything other than `"`, `\\` or `n`, or has""",
     """contains a backslash that does not start one of the escapes above, or has"""),
    ("""A string is always printed quoted: `"`, then the string with every `"` written as `\\"`, every
`\\` as `\\\\` and every newline as `\\n`, then `"`. All other characters, non-ASCII included, are
printed as they are.""",
     """A string is always printed quoted: `"`, then the string with every `"` written as `\\"`, every
`\\` as `\\\\` and every newline as `\\n`, then `"`. Other control characters are escaped too
(changed in this version): a tab is written as `\\t`, a carriage return as `\\r`, and every other
character below U+0020, and U+007F, as `\\x` followed by two lowercase hexadecimal digits
(U+0001 is `\\x01`, U+001F is `\\x1f`). All other characters, non-ASCII included, are printed
as they are."""),
    ("`-0`, `+5`, `007`, ` 5`,", "`-0`, `+5` (as a stored value), `007`, ` 5`,"),
    ("""64-bit range, -9223372036854775808 to 9223372036854775807; text outside it is not an integer.
""",
     """64-bit range, -9223372036854775808 to 9223372036854775807; text outside it is not an integer.

An integer **argument** (a delta, a number of seconds, a time, an index, a count or a database
number) may also start with `+` (changed in this version), so `+5` is 5 and `+0` is 0. The
rest of the syntax is unchanged: `+-5`, `++5`, `+007` and `+` alone are not integers. Stored
values read by `INCR` and `HINCR` keep the strict syntax: a stored `+5` is not an integer.
"""),
    ("| `EXPIRE key seconds` | 3 |\n",
     "| `EXPIRE key seconds` | 3 |\n"
     "| `EXPIREAT key time` (new) | 3 |\n"
     "| `PERSIST key`, `EXPIRETIME key` (new) | 2 |\n"),
    ("""**`SET key value`** stores the string, replacing any existing key (string, hash or list) and
removing any expiry.
With `EX seconds` it also sets the expiry.""",
     """**`SET key value`** stores the string, replacing any existing key (string, hash or list). It
keeps the expiry of the key it replaces (changed in this version); a new key has none. With
`EX seconds` it sets the expiry instead."""),
    ("""**`TTL key`** answers `(integer) N`: expiry minus clock for a key with an expiry, `-1` for a key
without one, `-2` for a missing key.
""",
     """**`TTL key`** answers `(integer) N`: expiry minus clock for a key with an expiry, `-1` for a key
without one, `-2` for a missing key.

**`PERSIST key`** (new in this version) removes the key's expiry and answers `(integer) 1`; it
answers `(integer) 0` if the key has no expiry or does not exist.

**`EXPIREAT key time`** (new in this version) sets the key's expiry to the absolute clock value
`time`, an integer of at least 0 (else `ERR invalid time`, an argument check), and answers
`(integer) 1`, or `(integer) 0` if the key does not exist. A `time` less than or equal to the
clock makes the key gone at once.

**`EXPIRETIME key`** (new in this version) answers `(integer) T`, the key's absolute expiry;
`-1` for a key without one, `-2` for a missing key.

**`GETDEL key`** (new in this version) answers the string value like `GET` does, and removes the
key; `(nil)` if it does not exist.

**`GETEX key`**, **`GETEX key PERSIST`** and **`GETEX key EX seconds`** (new in this version)
answer the string value like `GET` does. With `PERSIST` the key's expiry is removed; with `EX`
it is set as `EXPIRE` would set it. The words are case-insensitive. With three tokens the third
must be `PERSIST` and with four it must be `EX`, otherwise the answer is `ERR syntax error`;
this and the `seconds` check are argument checks. A missing key answers `(nil)`.

`GETDEL` and `GETEX` on a key holding a hash or a list answer `ERR wrong type`.
"""),
    ("| `PERSIST key`, `EXPIRETIME key` (new) | 2 |\n",
     "| `PERSIST key`, `EXPIRETIME key`, `GETDEL key` (new) | 2 |\n"
     "| `GETEX key [EX seconds \\| PERSIST]` (new) | 2, 3 or 4 |\n"),
]


def phase5(text: str) -> str:
    return apply(strip_markers(text), PHASE5)


# --------------------------------------------------------------------------------- phase 6

KEYMGMT = r"""## Key management and list editing (new in this version)

**`TYPE key`** answers the key's type as a bare word: `string`, `hash` or `list`, or `none` if
the key does not exist.

**`RENAME key newkey`** gives the key a new name in the selected database and answers `OK`. The
value and the expiry move with it, and whatever `newkey` held before, of any type and with its
expiry, is replaced (so `newkey` ends up with `key`'s expiry, or none). A missing `key` answers
`ERR no such key`. Renaming a key to its own name changes nothing.

**`RENAMENX key newkey`** renames only if `newkey` does not exist, and answers `(integer) 1`;
otherwise it changes nothing and answers `(integer) 0`, also when the two names are equal. A
missing `key` answers `ERR no such key`.

**`COPY source destination [DB index] [REPLACE]`** copies the key, its value and its expiry, to
`destination` in database `index` (by default the selected database) and answers
`(integer) 1`. It answers `(integer) 0` and changes nothing if `source` does not exist, or if
`destination` exists in that database and `REPLACE` was not given; with `REPLACE`, whatever
`destination` held is replaced. The copy is independent: changing one of the two afterwards
never changes the other. The options may come in either order, each at most once, with
case-insensitive words; any other word there, a repeated option, or `DB` without an index is
`ERR syntax error`. Copying a key onto itself (same name, same database) answers
`ERR same key`. All of these are argument checks, made after the options are read.

The list editing commands use the positions of `LRANGE`:

**`LTRIM key start stop`** keeps only the elements `LRANGE key start stop` would answer and
answers `OK`. If none are left the key is removed; a missing key answers `OK`. The list keeps
its expiry.

**`LREM key count element`** removes elements equal to `element` and answers `(integer) N`, the
number removed: with `count` above 0, the first `count` such elements counting from the head;
below 0, the first `-count` counting from the tail; 0, all of them. Any 64-bit `count` is
allowed, -9223372036854775808 included. If the list becomes empty the key is removed; a missing
key answers `(integer) 0`.

**`LINSERT key BEFORE pivot element`** and **`LINSERT key AFTER pivot element`** insert
`element` just before or just after the first element equal to `pivot`, counting from the
head, and answer `(integer) N`, the new length. If no element equals `pivot` the answer is
`(integer) -1`; a missing key answers `(integer) 0`. `BEFORE` and `AFTER` are case-insensitive;
any other word is `ERR syntax error` (an argument check).

`TYPE`, `RENAME`, `RENAMENX` and `COPY` work on keys of every type; `LTRIM`, `LREM` and
`LINSERT` answer `ERR wrong type` on a string or a hash. `ROLLBACK` undoes all of them, and
`COPY` with `DB` is undone in the target database too.

Example:

```
RPUSH l a b a c
LREM l 1 a
LINSERT l BEFORE c x
TYPE l
COPY l m DB 2
RENAME l n
TYPE l
LRANGE n 0 -1
```

answers:

```
(integer) 4
(integer) 1
(integer) 4
list
(integer) 1
OK
none
(list) 4
"b"
"a"
"x"
"c"
```
"""

PHASE6 = [
    ("`SAVE` and `LOAD` copy the store to and from a file.\n",
     "`SAVE` and `LOAD` copy the store to and from a file.\n\n"
     "**New in this version:** `TYPE`, `RENAME`, `RENAMENX` and `COPY` work on keys of every type,\n"
     "and `LTRIM`, `LREM` and `LINSERT` edit lists. Sections marked \"New in this version\" describe\n"
     "them; everything else is unchanged.\n"),
    ("| `(hash) N` and N more lines | the result of `HGETALL` |\n",
     "| `(hash) N` and N more lines | the result of `HGETALL` |\n"
     "| `string`, `hash`, `list` or `none` | the result of `TYPE` (new in this version) |\n"),
    ("`ERR index out of range`, and\n`ERR invalid database`, `ERR same database`.\n",
     "`ERR index out of range`,\n`ERR invalid database`, `ERR same database`, and (new in this version)\n"
     "`ERR same key`.\n"),
    ("| `BEGIN`, `COMMIT`, `ROLLBACK` | 1 |\n",
     "| `TYPE key` (new) | 2 |\n"
     "| `RENAME key newkey`, `RENAMENX key newkey` (new) | 3 |\n"
     "| `COPY source destination [DB index] [REPLACE]` (new) | 3 to 6 |\n"
     "| `LTRIM key start stop`, `LREM key count element` (new) | 4 |\n"
     "| `LINSERT key BEFORE\\|AFTER pivot element` (new) | 5 |\n"
     "| `BEGIN`, `COMMIT`, `ROLLBACK` | 1 |\n"),
]


def phase6(text: str) -> str:
    return before_example(apply(strip_markers(text), PHASE6), KEYMGMT)


# --------------------------------------------------------------------------------- main

BUILDERS = {3: phase3, 4: phase4, 5: phase5, 6: phase6}


def main() -> None:
    text = (ROOT / "spec2" / "README.md").read_text()
    for phase, build in sorted(BUILDERS.items()):
        text = build(text)
        out = ROOT / f"spec{phase}" / "README.md"
        out.parent.mkdir(exist_ok=True)
        out.write_text(text)
        print(f"spec{phase}/README.md: {len(text.split())} words")


if __name__ == "__main__":
    main()
