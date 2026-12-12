# stash

`stash` is an in-memory key-value store driven by a line protocol. It reads commands from
standard input, one per line, and writes the response to each command to standard output.
`SAVE` and `LOAD` copy the store to and from a file.

**New in this version:** `TYPE`, `RENAME`, `RENAMENX` and `COPY` work on keys of every type,
and `LTRIM`, `LREM` and `LINSERT` edit lists. Sections marked "New in this version" describe
them; everything else is unchanged.

## Running

`stash` takes no arguments. It reads standard input to the end, answering each command in
order, and exits with code 0. Empty input produces no output.

If it is given any command-line argument, it writes one line starting with `error: usage` to
standard error, writes nothing to standard output, and exits with code 2.

Nothing else is written to standard error. A bad command gets an `ERR` response line, the
exit code stays 0, and processing continues with the next line.

## Lines and tokens

Input is UTF-8. Lines are separated by `\n`; a last line without a final `\n` is still
processed. Every other character, including tab and carriage return, is an ordinary character.

A line is split into tokens separated by one or more spaces (U+0020 only). Leading and trailing
spaces are ignored. A line with no tokens produces no output at all.

A token is either:

- **bare**: a run of non-space characters containing no `"`. A backslash is an ordinary
  character in a bare token.
- **quoted**: it starts with `"` and ends at the next `"` that is not escaped. Inside, `\"`
  stands for `"`, `\\` for `\`, `\n` for a newline, `\t` for a tab, `\r` for a carriage
  return, and `\xHH`, with exactly two hexadecimal digits `HH` in either case, for the character
  with code point HH, so `\x41` is `A` and `\xe9` is `é` (`\t`, `\r` and `\xHH` changed in
  this version). Every other character, space included, stands for itself. `""` is the empty string.

The line is answered `ERR syntax error` and nothing runs if a quoted token is never closed,
contains a backslash that does not start one of the escapes above, or has its closing quote
followed directly by a character other than a space; or if a bare token contains `"`.

The first token is the command name, matched case-insensitively for ASCII letters only
(`get`, `GET` and `gEt` are the same; no other character is folded). Keys and
values are arbitrary strings, including the empty string, compared exactly: `Key` and `key`
are different keys.

## Responses

Every command writes exactly one line, except `KEYS`, `HGETALL`, `LRANGE`, `LPOP` or `RPOP`
with a count, and `KEYSPACE`. The forms are:

| Form | Meaning |
|---|---|
| `OK` | success |
| `"text"` | a string |
| `(nil)` | no value |
| `(integer) N` | a number |
| `(list) N` and N more lines | the result of `KEYS`, `LRANGE`, `LPOP`/`RPOP` with a count, and `KEYSPACE` |
| `(hash) N` and N more lines | the result of `HGETALL` |
| `string`, `hash`, `list` or `none` | the result of `TYPE` (new in this version) |
| `ERR message` | an error; the command changed nothing |

A string is always printed quoted: `"`, then the string with every `"` written as `\"`, every
`\` as `\\` and every newline as `\n`, then `"`. Other control characters are escaped too: a tab is written as `\t`, a carriage return as `\r`, and every other
character below U+0020, and U+007F, as `\x` followed by two lowercase hexadecimal digits
(U+0001 is `\x01`, U+001F is `\x1f`). All other characters, non-ASCII included, are printed
as they are. So the empty string prints as `""` and `say "hi"` prints as
`"say \"hi\""`. A printed string, used as a quoted token, gives back the same string.

Numbers are printed in decimal with a leading `-` when negative and no `+`, padding or
separators.

The error messages are exactly: `ERR syntax error`, `ERR unknown command`,
`ERR wrong number of arguments`, `ERR not an integer`, `ERR overflow`, `ERR invalid time`,
`ERR no transaction`, `ERR in transaction`, `ERR no such file`, `ERR bad snapshot`,
`ERR cannot write file`, `ERR wrong type`, `ERR invalid count`,
`ERR no such key`, `ERR index out of range`,
`ERR invalid database`, `ERR same database`, and (new in this version)
`ERR same key`.

A command that answers with an error changes nothing: the store, the clock and any open
transactions are exactly as they were.

When several things are wrong with a command, the first in this order wins: syntax error,
unknown command, wrong number of tokens, a bad argument (arguments are checked left to right;
a wrong word in place of `EX` is a bad argument), then a problem with the stored data.

## Integers

Integer arguments and integer values share one syntax: an optional `-`, then one or more ASCII
digits `0`-`9`, with no leading zero unless the whole text is `0`. `-0`, `+5` (as a stored value), `007`, ` 5`,
`5 `, `1_000` and the empty string are not integers. The number must also lie in the signed
64-bit range, -9223372036854775808 to 9223372036854775807; text outside it is not an integer. Wherever an argument must be an integer (an index, a count, a time, a delta), text that is
not one answers `ERR not an integer`; range rules such as "at least 0" are checked after that.

An integer **argument** (a delta, a number of seconds, a time, an index, a count or a database
number) may also start with `+`, so `+5` is 5 and `+0` is 0. The
rest of the syntax is unchanged: `+-5`, `++5`, `+007` and `+` alone are not integers. Stored
values read by `INCR` and `HINCR` keep the strict syntax: a stored `+5` is not an integer.

## The clock and expiry

The store has a logical clock: an integer that starts at 0 and moves only with `TICK`. A key
may have an expiry, an absolute clock value. A key whose expiry is less than or equal to the
clock is gone: every command behaves exactly as if it did not exist.

An expiry argument `seconds` must be an integer (else `ERR not an integer`) of at least 1
(else `ERR invalid time`). The expiry becomes clock + seconds; if that is greater than
9223372036854775807, the answer is `ERR overflow`. These are argument checks.

## Commands

The number of tokens, command name included, is fixed per command; any other count is
`ERR wrong number of arguments`.

| Command | Tokens |
|---|---|
| `SET key value [EX seconds]` | 3 or 5 |
| `GET key`, `TTL key`, `TICK seconds`, `KEYS pattern`, `SAVE file`, `LOAD file` | 2 |
| `DEL key [key ...]`, `EXISTS key [key ...]` | 2 or more |
| `INCR key [delta]` | 2 or 3 |
| `EXPIRE key seconds` | 3 |
| `EXPIREAT key time` | 3 |
| `PERSIST key`, `EXPIRETIME key`, `GETDEL key` | 2 |
| `GETEX key [EX seconds \| PERSIST]` | 2, 3 or 4 |
| `HSET key field value [field value ...]` | 4, 6, 8, ... (even, at least 4) |
| `HGET key field` | 3 |
| `HDEL key field [field ...]` | 3 or more |
| `HLEN key`, `HGETALL key` | 2 |
| `HINCR key field delta` | 4 |
| `LPUSH key element [element ...]`, `RPUSH ...` | 3 or more |
| `LPOP key [count]`, `RPOP key [count]` | 2 or 3 |
| `LLEN key` | 2 |
| `LINDEX key index` | 3 |
| `LRANGE key start stop`, `LSET key index element` | 4 |
| `SELECT index` | 2 |
| `MOVE key db`, `SWAPDB index1 index2` | 3 |
| `DBSIZE`, `FLUSHDB`, `FLUSHALL`, `KEYSPACE` | 1 |
| `TYPE key` (new) | 2 |
| `RENAME key newkey`, `RENAMENX key newkey` (new) | 3 |
| `COPY source destination [DB index] [REPLACE]` (new) | 3 to 6 |
| `LTRIM key start stop`, `LREM key count element` (new) | 4 |
| `LINSERT key BEFORE\|AFTER pivot element` (new) | 5 |
| `BEGIN`, `COMMIT`, `ROLLBACK` | 1 |

Anything else as a command name is `ERR unknown command`.

**`SET key value`** stores the string, replacing any existing key (string, hash or list). It
keeps the expiry of the key it replaces; a new key has none. With
`EX seconds` it sets the expiry instead. The word `EX` is case-insensitive; any other word in
that position is `ERR syntax error`. Answers `OK`.

**`GET key`** answers the value, or `(nil)` if the key does not exist. `GET` and `INCR` on a key holding a hash or a list answer
`ERR wrong type`.

**`DEL key ...`** removes the keys, left to right, and answers `(integer) N`, the number of
keys that existed. `DEL a a` removes `a` once.

**`EXISTS key ...`** answers `(integer) N`, the number of arguments that name an existing key.
A key named twice counts twice.

**`INCR key [delta]`** adds `delta` (default 1) to the integer stored at `key`, stores the
result as decimal text and answers it as `(integer) N`. A missing key counts as 0, with no
expiry. If `delta` or the stored value is not an integer by the syntax above, the answer is
`ERR not an integer`. If the result lies outside the signed 64-bit range, the answer is
`ERR overflow` and the value is unchanged. `INCR` keeps the key's expiry.

**`EXPIRE key seconds`** sets the key's expiry to clock + seconds and answers `(integer) 1`,
or `(integer) 0` if the key does not exist.

**`TTL key`** answers `(integer) N`: expiry minus clock for a key with an expiry, `-1` for a key
without one, `-2` for a missing key.

**`PERSIST key`** removes the key's expiry and answers `(integer) 1`; it
answers `(integer) 0` if the key has no expiry or does not exist.

**`EXPIREAT key time`** sets the key's expiry to the absolute clock value
`time`, an integer (else `ERR not an integer`) of at least 0 (else `ERR invalid time`, an argument check), and answers
`(integer) 1`, or `(integer) 0` if the key does not exist. A `time` less than or equal to the
clock makes the key gone at once.

**`EXPIRETIME key`** answers `(integer) T`, the key's absolute expiry;
`-1` for a key without one, `-2` for a missing key.

**`GETDEL key`** answers the string value like `GET` does, and removes the
key; `(nil)` if it does not exist.

**`GETEX key`**, **`GETEX key PERSIST`** and **`GETEX key EX seconds`**
answer the string value like `GET` does. With `PERSIST` the key's expiry is removed; with `EX`
it is set as `EXPIRE` would set it. The words are case-insensitive. With three tokens the third
must be `PERSIST` and with four it must be `EX`, otherwise the answer is `ERR syntax error`;
this and the `seconds` check are argument checks. A missing key answers `(nil)`.

`GETDEL` and `GETEX` on a key holding a hash or a list answer `ERR wrong type`.

**`TICK seconds`** advances the clock by `seconds`, an integer (else `ERR not an integer`) of
at least 0 (else `ERR invalid time`), and answers the new clock as `(integer) N`. A clock past
9223372036854775807 is `ERR overflow` and the clock does not move.

**`KEYS pattern`** looks only at the selected database and answers `(list) N`, then one line per matching key in quoted form, sorted by
Unicode code point of the keys themselves (the first differing character decides; a key that is
a prefix of another comes first). The whole key must match the pattern. In the pattern, `*`
matches any sequence of characters (including none and including newlines), `?` matches exactly
one character, and `\` followed by any character matches that character literally; a `\` at
the very end of the pattern matches a `\`. Every other character, `[` included, matches only
itself.

## Transactions

`BEGIN` opens a transaction, and transactions nest. `ROLLBACK` undoes every change made since
the innermost open `BEGIN` and closes that transaction. `COMMIT` closes the innermost
transaction and keeps its changes as part of the enclosing transaction, so a later `ROLLBACK`
of the enclosing one undoes them too; changes become permanent only when the outermost
transaction commits. All three answer `OK`; `COMMIT` and `ROLLBACK` with no open transaction
answer `ERR no transaction`. Every command answers the same inside a transaction as outside.
Transactions still open at the end of input are dropped.

The clock is not transactional: `ROLLBACK` never moves it. `ROLLBACK` puts every changed key
back as it was at the `BEGIN`, value and absolute expiry. A key put back with an expiry less
than or equal to the current clock is gone.

## Snapshots

**`SAVE file`** writes every existing key of every database, with its
value (string, hash or list) and expiry, and the clock to `file`, replacing the file if it
exists, and answers `OK`. **`LOAD file`** replaces the whole store (every database) and the
clock with the snapshot in `file`, without changing which database is selected, and answers
`OK`. The file format is up to you; what is
required is that `LOAD`, in the same run or a later one, restores exactly what `SAVE` saw.

`file` is a path relative to the working directory. Inside a transaction both answer
`ERR in transaction`, whatever the file. `LOAD` of a file that does not exist answers `ERR no such file`; of a
file that cannot be read as a snapshot, `ERR bad snapshot`. `SAVE` answers
`ERR cannot write file` when the file cannot be written (for example, its directory does not
exist; never create directories).

## Hashes

A key holds either a string or a hash. A hash maps fields to values; both are arbitrary
strings, compared exactly, the empty string included. A hash always has at least one field:
when its last field is removed, the key itself is removed (`EXISTS` answers 0, `TTL` -2).

The hash commands below, used on a key holding a string or a list,
answer `ERR wrong type`, and so do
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

Example:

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

## Lists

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

## Databases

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

## Key management and list editing (new in this version)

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

## Example

Input:

```
SET greeting "hello world"
get greeting
SET n 41 EX 10
INCR n
TICK 4
TTL n
KEYS *
GET missing
FROB
```

Output:

```
OK
"hello world"
OK
(integer) 42
(integer) 4
(integer) 6
(list) 2
"greeting"
"n"
(nil)
ERR unknown command
```
