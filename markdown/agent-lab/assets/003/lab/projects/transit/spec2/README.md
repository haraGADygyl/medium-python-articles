# transit

`transit` reads a network file of stops joined by timed, one-way links, and answers questions
about the fastest routes through it.

> **New in this version: lines and transfers.** Links may belong to a named line, and a network
> may charge a transfer penalty each time a route changes line. The changes are marked
> "New in this version" below; everything else is unchanged.

```
transit route FILE FROM TO [--avoid STOP]...
transit reach FILE FROM MINUTES
transit batch FILE QUERIES [--avoid STOP]...
```

## The network file

The file is UTF-8 text. It is split into lines at every line feed (`\n`) and nowhere else. If
a line ends with a carriage return (`\r`), that one character is removed first, so files with
CRLF line endings work. The last line may or may not end with a line feed. Lines are numbered
from 1, and every line counts, including blank lines and comments.

On each line, spaces and tabs at the start and the end are ignored, and the fields are
separated by runs of one or more spaces or tabs. No other character counts as whitespace
(for example a no-break space is an ordinary character). A line that is empty after this, or
whose first character is `#`, is ignored. A `#` anywhere else is ordinary text.

Every other line is one of these directives. The first field is the directive name, written
exactly as shown (lowercase):

| Line | Meaning |
|---|---|
| `stop ID [NAME...]` | declares a stop |
| `link FROM TO MINUTES [LINE]` | one link from stop FROM to stop TO, taking MINUTES |
| `both FROM TO MINUTES [LINE]` | two links, FROM to TO and TO to FROM, each taking MINUTES |
| `close FROM TO` | removes every link from FROM to TO |
| `transfer MINUTES` | the transfer penalty (New in this version) |

Rules:

- A **stop ID** is one or more ASCII letters (`A`-`Z`, `a`-`z`), digits (`0`-`9`), `_` or `-`.
  IDs are case-sensitive: `a` and `A` are two different stops. Any other character, including
  non-ASCII letters and digits, makes the line an error.
- The **name** is optional. It is the fields after the ID joined with single spaces, and may
  contain any characters. A stop without a name has an empty name.
- **MINUTES** is written with the digits `0`-`9` only: no sign, no separators, no decimal point.
  Leading zeros are allowed (`007` is 7). Its value must be from 1 to 1000000000000 (10^12).
- A stop may be declared anywhere in the file, before or after the lines that use it.
  Declaring the same ID twice is an error, reported on the second declaration.
- In `link`, `both` and `close`, FROM and TO must be declared stops and must be different.
- Several links may join the same two stops in the same direction. They all exist; a route
  simply uses the fastest one. (New in this version: links on different lines are different
  choices; see the tie-break.)
- `close FROM TO` removes every link from FROM to TO, whether it is declared before or after
  the `close` line, including links created by `both`, and whatever their line. Links from TO
  to FROM are not affected. Closing a pair that has no links is not an error.
- **LINE** (New in this version) is optional on `link` and `both`. It is written with the same
  characters as a stop ID, and is case-sensitive. Line names are separate from stop IDs: a line
  may have the same name as a stop. A link without LINE is a **walking** link.
- **transfer MINUTES** (New in this version) sets the transfer penalty. MINUTES is written like
  link minutes but may be 0: from 0 to 1000000000000. It may appear anywhere in the file and
  applies to every route. A second `transfer` line is an error on that second line. Without a
  `transfer` line the penalty is 0.
- A stop may have no links at all.
- A line with an unknown directive or the wrong number of fields is an error.

Route totals can be far larger than 2^32 minutes, but they always fit in a signed 64-bit
integer (a network never has more than 1,000,000 stops). Use at least 64-bit arithmetic.

## Lines and transfers (New in this version)

Every link has a **label**: its line, or *walking* when it has no LINE. Walking is a label of
its own: it equals only walking, and differs from every line, even a line named `walk`.

A **transfer** is a place in a route where two consecutive links have different labels. Each
transfer adds the transfer penalty to the route's minutes. There is no penalty before the first
link or after the last, and none between two consecutive links with the same label (two walking
links in a row included). So the cost of continuing from a stop depends on the line the route
arrived on: the fastest way to reach a stop is not always the start of the fastest route
through it.

## Routes and the tie-break

A **route** from FROM to TO is a sequence of links, each starting at the stop where the
previous one ended, the first starting at FROM and the last ending at TO. Its **minutes** is the
sum of its links' minutes plus the transfer penalty once per transfer, its **links** is how many
links it has (transfers are not links), and its **stop sequence** is FROM followed by the stop
at the end of each link. When FROM and TO are the same stop, the answer is the route with no
links: minutes 0, links 0, stop sequence just FROM.

When several routes exist, the one reported is chosen by these rules, in order:

1. the smallest total minutes;
2. among those, the fewest links;
3. among those, the lexicographically smallest stop sequence: compare the two sequences stop
   by stop from the start; at the first position where they differ, the sequence with the
   smaller stop ID there wins. Two IDs compare character by character by ASCII code, and a
   shorter ID that is a prefix of a longer one is smaller. So `B` < `a`, `S10` < `S9`, and
   `A` < `AB`;
4. (New in this version) among those, which can differ only in the links used between the same
   stops, the lexicographically smallest label sequence: compare the labels link by link from
   the start; walking is smaller than every line, and line names compare like stop IDs. So
   walking < `L10` < `L9` < `blue`.

These rules pick exactly one route. Rule 1 always uses minutes including penalties, and rule 2
counts links, never transfers. Note that rule 3 compares from FROM forward: the route
chosen is not necessarily the one whose last steps have the smallest IDs.

**Avoiding stops.** `--avoid STOP` may be given any number of times to `route` and `batch`. A
route may not pass through an avoided stop, that is, it may not appear in the stop sequence
anywhere except as the first or last stop. Avoiding FROM or TO themselves has no effect.

## Commands

The examples below use this network:

```
# demo network
stop S Central Square
stop A
stop B
stop T Town Hall
both S A 5
link A T 20
link S B 10
link B T 15
```

### `route FILE FROM TO`

Prints the chosen route as three lines and exits with code 0. For `route FILE S T` (two routes
take 25 minutes and 2 links; rule 3 picks the one through `A`):

```
route: S -> A -> T
minutes: 25
links: 2
```

The first line is `route: ` followed by the stop sequence joined with ` -> `. A route with no
links shows FROM alone, for example `route: B`. If there is no route from FROM to TO, the
command prints the single line `no route` to standard output and exits with code **3**.

New in this version: when at least one link of the route has a line, two more parts follow the
three lines. First `transfers: N`, the number of transfers. Then one line per **segment**, a
longest run of consecutive links with the same label, in route order: `ride LINE: ` for a line
or `walk: ` for walking, followed by the segment's stops (its first stop, then the end of each
of its links) joined with ` -> `. A route whose links are all walking, and a route with no
links, print only the three lines, exactly as before.

For this network, `route FILE H Z` rides `red` to `U` (11 minutes), then walks to `Z`: 2 more
minutes plus one transfer of 4:

```
transfer 4
stop H Harbour
stop M Market
stop U University
stop P Park
stop Z Zoo
both H M 6 red
both M U 5 red
both M P 3 blue
both P U 3 blue
link H P 12
link U Z 2
```

```
route: H -> M -> U -> Z
minutes: 17
links: 3
transfers: 1
ride red: H -> M -> U
walk: U -> Z
```

### `reach FILE FROM MINUTES`

MINUTES is a budget: digits `0`-`9` only, from 0 to 9223372036854775807. The command prints one
line for every stop whose fastest route from FROM takes **at most** MINUTES (the budget is
inclusive), FROM itself included with 0. Each line is the minutes, a space and the stop ID, then
a space and the name if the stop has one (no trailing space when it has none). For
`reach FILE S 25`:

```
0 S Central Square
5 A
10 B
25 T Town Hall
```

Lines are sorted by minutes, smallest first, and stops with equal minutes by ID in ASCII
order. Exit code 0. `reach` does not accept `--avoid`. New in this version: the minutes are
route minutes including transfer penalties.

### `batch FILE QUERIES`

QUERIES is a second file read with the same line rules as the network file: split at line
feeds, one trailing carriage return removed, spaces and tabs trimmed and separating fields,
blank lines and lines starting with `#` ignored. Every other line is a query of exactly two
fields, `FROM TO`, both declared stops.

For each query, in file order, one line is printed: `FROM TO MINUTES LINKS` with the minutes
and links of the route that `route` would choose, or `FROM TO -` when there is none. For the
queries `S T`, `T S` and `A A`:

```
S T 25 2
T S -
A A 0 0
```

New in this version: MINUTES includes transfer penalties, and LINKS counts links, not
transfers. `--avoid` applies to every query. Exit code 0, even when some queries have no
route. An empty queries file prints nothing.

## Arguments and errors

Options may appear anywhere after the command name; every other argument is positional.
Checks happen in this order, and the first failure decides the outcome. On any failure
nothing is printed to standard output, one line is printed to standard error, and the exit
code is as listed:

1. **Arguments** (no file is read yet): a missing or unknown command, the wrong number of
   positional arguments, `--avoid` as the last argument with no value, any other argument that
   starts with `--`, `--avoid` given to `reach`, or a `reach` budget that is not valid. Standard
   error starts with `usage: `. Exit code 2.
2. **The network file**: if it cannot be read, standard error starts with `error: ` and the
   exit code is 1. If its content breaks a rule above, standard error starts with
   `error: line N: `, where N is the number of the offending line, followed by a message. If the file has several
   problems, N is the earliest such line. A line that uses an undeclared stop is the offending
   line for that problem. Exit code 1.
3. **Stop IDs on the command line**: FROM, TO and every `--avoid` value must be declared stops.
   Otherwise standard error starts with `error: unknown stop `, exit code 2.
4. **The queries file** (`batch` only): if it cannot be read, standard error starts with
   `error: `, exit code 1. If a line is not exactly two declared stop IDs, standard error starts
   with `error: queries line N: ` with the earliest such line number, exit code 1.

A malformed input never makes the program crash; it always produces one of the errors above.
