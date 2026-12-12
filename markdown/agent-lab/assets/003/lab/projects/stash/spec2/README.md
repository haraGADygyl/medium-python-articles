# stash

`stash` is an in-memory key-value store driven by a line protocol. It reads commands from
standard input, one per line, and writes the response to each command to standard output.
`SAVE` and `LOAD` copy the store to and from a file.

**New in this version:** a key can hold a *hash* (a map from fields to values) as well as a
string. Sections marked "New in this version" describe it; everything else is unchanged.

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
  stands for `"`, `\\` for `\`, `\n` for a newline, and every other character, space included,
  stands for itself. `""` is the empty string.

The line is answered `ERR syntax error` and nothing runs if a quoted token is never closed,
contains a backslash followed by anything other than `"`, `\` or `n`, or has its closing quote
followed directly by a character other than a space; or if a bare token contains `"`.

The first token is the command name, matched case-insensitively for ASCII letters only
(`get`, `GET` and `gEt` are the same; no other character is folded). Keys and
values are arbitrary strings, including the empty string, compared exactly: `Key` and `key`
are different keys.

## Responses

Every command writes exactly one line, except `KEYS` and `HGETALL`. The forms are:

| Form | Meaning |
|---|---|
| `OK` | success |
| `"text"` | a string |
| `(nil)` | no value |
| `(integer) N` | a number |
| `(list) N` and N more lines | the result of `KEYS` |
| `(hash) N` and N more lines | the result of `HGETALL` (new in this version) |
| `ERR message` | an error; the command changed nothing |

A string is always printed quoted: `"`, then the string with every `"` written as `\"`, every
`\` as `\\` and every newline as `\n`, then `"`. All other characters, non-ASCII included, are
printed as they are. So the empty string prints as `""` and `say "hi"` prints as
`"say \"hi\""`. A printed string, used as a quoted token, gives back the same string.

Numbers are printed in decimal with a leading `-` when negative and no `+`, padding or
separators.

The error messages are exactly: `ERR syntax error`, `ERR unknown command`,
`ERR wrong number of arguments`, `ERR not an integer`, `ERR overflow`, `ERR invalid time`,
`ERR no transaction`, `ERR in transaction`, `ERR no such file`, `ERR bad snapshot`,
`ERR cannot write file`, and (new in this version) `ERR wrong type`.

A command that answers with an error changes nothing: the store, the clock and any open
transactions are exactly as they were.

When several things are wrong with a command, the first in this order wins: syntax error,
unknown command, wrong number of tokens, a bad argument (arguments are checked left to right;
a wrong word in place of `EX` is a bad argument), then a problem with the stored data.

## Integers

Integer arguments and integer values share one syntax: an optional `-`, then one or more ASCII
digits `0`-`9`, with no leading zero unless the whole text is `0`. `-0`, `+5`, `007`, ` 5`,
`5 `, `1_000` and the empty string are not integers. The number must also lie in the signed
64-bit range, -9223372036854775808 to 9223372036854775807; text outside it is not an integer.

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
| `HSET key field value [field value ...]` (new) | 4, 6, 8, ... (even, at least 4) |
| `HGET key field` (new) | 3 |
| `HDEL key field [field ...]` (new) | 3 or more |
| `HLEN key`, `HGETALL key` (new) | 2 |
| `HINCR key field delta` (new) | 4 |
| `BEGIN`, `COMMIT`, `ROLLBACK` | 1 |

Anything else as a command name is `ERR unknown command`.

**`SET key value`** stores the string, replacing any existing key (string or hash) and
removing any expiry.
With `EX seconds` it also sets the expiry. The word `EX` is case-insensitive; any other word in
that position is `ERR syntax error`. Answers `OK`.

**`GET key`** answers the value, or `(nil)` if the key does not exist. New in this version:
`GET` and `INCR` on a key holding a hash answer `ERR wrong type`.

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

**`TICK seconds`** advances the clock by `seconds`, an integer (else `ERR not an integer`) of
at least 0 (else `ERR invalid time`), and answers the new clock as `(integer) N`. A clock past
9223372036854775807 is `ERR overflow` and the clock does not move.

**`KEYS pattern`** answers `(list) N`, then one line per matching key in quoted form, sorted by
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

**`SAVE file`** writes every existing key, with its value (string or hash) and expiry, and the
clock to `file`,
replacing the file if it exists, and answers `OK`. **`LOAD file`** replaces the whole store and
the clock with the snapshot in `file` and answers `OK`. The file format is up to you; what is
required is that `LOAD`, in the same run or a later one, restores exactly what `SAVE` saw.

`file` is a path relative to the working directory. Inside a transaction both answer
`ERR in transaction`, whatever the file. `LOAD` of a file that does not exist answers `ERR no such file`; of a
file that cannot be read as a snapshot, `ERR bad snapshot`. `SAVE` answers
`ERR cannot write file` when the file cannot be written (for example, its directory does not
exist; never create directories).

## Hashes (new in this version)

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
