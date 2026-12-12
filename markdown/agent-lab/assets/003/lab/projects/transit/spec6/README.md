# transit

`transit` reads a network file of stops joined by timed, one-way links, and answers questions
about the fastest routes through it.

> **New in this version: closures in time and clock times.** A `close` can now last only for a
> time window, a whole line can be suspended for a window, and every TIME may be written as a
> clock time such as `7:30`. The changes are marked "New in this version" below; everything
> else is unchanged.

```
transit route FILE FROM TO [--at TIME] [--max-transfers N] [--avoid STOP]... [--via STOP]...
                            [--alternatives K]
transit reach FILE FROM MINUTES [--at TIME] [--max-transfers N]
transit batch FILE QUERIES [--at TIME] [--max-transfers N] [--avoid STOP]... [--via STOP]...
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
| `link FROM TO MINUTES [LINE] [@PERIOD[+OFFSET]]` | one link from stop FROM to stop TO, taking MINUTES |
| `both FROM TO MINUTES [LINE] [@PERIOD[+OFFSET]]` | two links, FROM to TO and TO to FROM, each taking MINUTES |
| `close FROM TO` | removes every link from FROM to TO |
| `close FROM TO from TIME to TIME` | no link from FROM to TO departs in a time window (New in this version) |
| `suspend LINE from TIME to TIME` | no link of LINE departs in a time window (New in this version) |
| `transfer MINUTES` | the transfer time |
| `interchange STOP MINUTES` | the transfer time at one stop |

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
- Several links may join the same two stops in the same direction. They all exist and are all
  choices for a route (see the tie-break and the timetable rules).
- `close FROM TO` removes every link from FROM to TO, whether it is declared before or after
  the `close` line, including links created by `both`, and whatever their line or timetable.
  Links from TO to FROM are not affected. Closing a pair that has no links is not an error.
- **Closure windows** (New in this version). `close FROM TO from T1 to T2` keeps the links from
  FROM to TO, but none of them may depart at a time D with T1 <= D < T2: a departure at T2 is
  allowed, one at T1 is not. T1 and T2 are TIMEs and T1 must be smaller than T2. The words
  `from` and `to` are written exactly so. Like a plain `close`, it applies to every link from
  FROM to TO, whatever its line or timetable, declared before or after it, and not to links
  from TO to FROM. A pair may have several windows; they may overlap. A plain `close FROM TO`
  still removes the links for all time.
- **suspend LINE from T1 to T2** (New in this version): no link whose line is LINE may depart
  at a time D with T1 <= D < T2 (T1 < T2, both TIMEs). Some `link` or `both` line of the file
  must use LINE, otherwise the `suspend` line is an error. Walking links cannot be suspended.
  A link may be under several windows (its pair's and its line's); it may depart only at a
  time outside all of them.
- **LINE** is optional on `link` and `both`. It is written with the same characters as a stop
  ID, and is case-sensitive. Line names are separate from stop IDs: a line may have the same
  name as a stop. A link without LINE is a **walking** link.
- **Timetable**: an optional last field on `link` and `both`, after LINE
  if there is one: `@PERIOD` or `@PERIOD+OFFSET`, with no spaces inside. PERIOD is from 1 to
  10^12, written with digits only like MINUTES. OFFSET is a TIME (see below; 0 when omitted),
  so it may be a clock time (New in this version): `@15+7:05` departs at 425, 440, 455, ...
  `both` gives both directions the same timetable. Anything else that starts with `@`, or a
  timetable that is not the last field, is an error.
- **transfer MINUTES** sets the transfer time (also called the transfer penalty). MINUTES is
  written like link minutes but may be 0: from 0 to 1000000000000. It may appear anywhere in
  the file and applies to every route. A second `transfer` line is an error on that second
  line. Without a `transfer` line the transfer time is 0.
- **interchange STOP MINUTES** sets the transfer time at one stop,
  replacing the `transfer` value for transfers made at STOP. MINUTES is written like the
  `transfer` value (0 allowed). STOP must be a declared stop (it may be declared anywhere). A
  second `interchange` line for the same stop is an error on that second line.
- A stop may have no links at all.
- A line with an unknown directive or the wrong number of fields is an error.

Times and route totals can be far larger than 2^32 minutes, but they always fit in a signed
64-bit integer (a network never has more than 1,000,000 stops). Use at least 64-bit arithmetic.

## Lines and transfers

Every link has a **label**: its line, or *walking* when it has no LINE. Walking is a label of
its own: it equals only walking, and differs from every line, even a line named `walk`.

A **transfer** is a place in a route where two consecutive links have different labels. Each
transfer adds the transfer time of the stop where it happens (its `interchange` value, or the
`transfer` value) to the route's minutes. There is no penalty before the first link or after
the last, and none between two consecutive links with the same label (two walking links in a
row included). So the cost of continuing from a stop depends on the line the route arrived on:
the fastest way to reach a stop is not always the start of the fastest route through it.

Because transfer times can differ from stop to stop, the chosen route may pass through the
same stop more than once, for example to make its transfer at a stop where
transferring is quicker.

## Timetables and waiting

Time is counted in whole minutes from 0. A route starts at FROM at its **start time**: the
`--at TIME` option, or 0 without it.

A **TIME** is written either as minutes, with digits only, or (New in this version) as a clock
time `H:MM`: one or more digits H, a colon, and exactly two digits MM from `00` to `59`, meaning
H × 60 + MM minutes (so `7:30` is 450, `0:05` is 5 and `25:00` is 1500). Either way its value
must be from 0 to 10^12. TIMEs are: `--at` values, query start times, timetable OFFSETs and
the bounds of closure windows. Durations (MINUTES, PERIOD, the `transfer` and `interchange`
values, the `reach` budget) are never written as clock times.

A link without a timetable can depart at any time. A link with `@PERIOD+OFFSET` departs only
at the times OFFSET, OFFSET + PERIOD, OFFSET + 2 × PERIOD, and so on: its first departure is
at OFFSET, and there is none before it, even when OFFSET is larger than PERIOD. A link that
departs at time D arrives at D + MINUTES.

A route takes its links in order, each at its **earliest possible departure**: the first time
the link departs that is no earlier than the time the route arrived at the link's first stop
(the start time, for the first link), plus the transfer time of that stop when this link's
label differs from the previous link's, and (New in this version) that is not inside any of
the link's closure windows. A departure blocked by a window is simply skipped: the link leaves
at its next departure that is outside every window (for a link without a timetable, the end of
the window). Without timetables this is exactly "each transfer adds
its transfer time". Any time between becoming ready and departing is
spent **waiting**. When several links with the same label join the same two stops, the route
takes the one that arrives first, and among those the one with the fewest minutes.

A route's **minutes** is its arrival time at TO minus the start time, so waiting counts. A
route that reaches a stop earlier is never worse off there, but a route that reaches it later
with fewer links can catch the same departure and then win the tie-break.

## Routes and the tie-break

A **route** from FROM to TO is a sequence of links, each starting at the stop where the
previous one ended, the first starting at FROM and the last ending at TO. Its **minutes** is
as defined above (link minutes, transfer penalties and waiting), its **links** is how many
links it has (transfers are not links), and its **stop sequence** is FROM followed by the stop
at the end of each link. When FROM and TO are the same stop, the answer is the route with no
links: minutes 0, links 0, stop sequence just FROM.

When several routes exist, the one reported is chosen by these rules, in order:

1. the smallest total minutes;
2. among those, the fewest transfers;
3. among those, the fewest links;
4. among those, the lexicographically smallest stop sequence: compare the two sequences stop
   by stop from the start; at the first position where they differ, the sequence with the
   smaller stop ID there wins. Two IDs compare character by character by ASCII code, and a
   shorter ID that is a prefix of a longer one is smaller. So `B` < `a`, `S10` < `S9`, and
   `A` < `AB`;
5. among those, which can differ only in the links used between the same stops, the
   lexicographically smallest label sequence: compare the labels link by link from the start;
   walking is smaller than every line, and line names compare like stop IDs. So
   walking < `L10` < `L9` < `blue`.

These rules pick exactly one route. Rule 1 always uses minutes including transfer times and
waiting, rule 2 counts transfers and rule 3 counts links: a route with fewer transfers wins
over one with fewer links when both take the same minutes. Note that rule 4 compares from
FROM forward: the route chosen is not necessarily the one whose last steps have the smallest
IDs.

**Limiting transfers.** `--max-transfers N` may be given once to `route`,
`reach` and `batch`. N is digits only, from 0 to 1000000. Only routes with at most N transfers
are considered: `route` and `batch` choose among them with the rules above (and report no
route when there is none), and `reach` lists the stops whose fastest such route is within the
budget. A route with no links has 0 transfers.

**Avoiding stops.** `--avoid STOP` may be given any number of times to `route` and `batch`. A
route may not pass through an avoided stop, that is, it may not appear in the stop sequence
anywhere except as the first or last stop. Avoiding FROM or TO themselves has no effect: they
may appear anywhere in the route.

**Via stops.** `--via STOP` may be given any number of times to `route`
and `batch`; the order of the `--via` options matters. A route is then valid only if it passes
the via stops in that order. To check, walk along the route's stop sequence from FROM (FROM
included) to TO (TO included), keeping a pointer to the next via stop; every stop in the
sequence that equals the next via stop moves the pointer on by one (one move per position, so
`--via X --via X` needs X twice). The route is valid if the pointer has moved past every via
stop by the end. Such a route may visit stops more than once, FROM and TO included (it may pass
through TO before its last via stop, for example). Among the valid routes the rules above
choose as usual; `--max-transfers` and `--avoid` still apply. A stop may not be both a via
stop and avoided (see the errors).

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

If any `link` or `both` line of the network file has a timetable, or (New in this version) the
file has a `close` line with a window or a `suspend` line, the line `waiting: W` follows the
`links:` line, for every route (also one with no links), where W is the route's minutes minus
the minutes of its links minus the transfer time of each of its transfers. Otherwise no
`waiting:` line is printed.

When at least one link of the route has a line, two more parts follow. First `transfers: N`,
the number of transfers. Then one line per **segment**, a longest run of consecutive links with
the same label, in route order: `ride LINE: ` for a line or `walk: ` for walking, followed by
the segment's stops (its first stop, then the end of each of its links) joined with ` -> `. A
route whose links are all walking, and a route with no links, print no `transfers:` line and no
segments.

For this network, `route FILE H Z --at 2` waits for the `red` departure at 5, rides to `U`
(arriving at 16), changes (4 minutes) and walks to `Z`, arriving at 22: 20 minutes in all, of
which 3 are waiting:

```
transfer 4
stop H Harbour
stop M Market
stop U University
stop P Park
stop Z Zoo
both H M 6 red @10+5
both M U 5 red
both M P 3 blue
both P U 3 blue
link H P 12
link U Z 2
```

```
route: H -> M -> U -> Z
minutes: 20
links: 3
waiting: 3
transfers: 1
ride red: H -> M -> U
walk: U -> Z
```

#### Alternatives

`--alternatives K` (route only; K is digits only, from 1 to 100) asks for up to K routes
instead of one. Only routes that never visit a stop twice are candidates, and two routes that
differ only in which of several links with the same label they use between the same two stops
count as one route (the one that arrives first). The candidates are ordered by the tie-break
rules, and the first K are printed, best first, each in the format above (with its own
`waiting:`, `transfers:` and segment lines when they apply), with one empty line between two
routes. If there are fewer than K candidates, all of them are printed; if there are none, the
command prints `no route` and exits with code 3. `--alternatives` cannot be combined with
`--via`. The first alternative is usually the route `route` would choose, but not always: the
chosen route may visit a stop twice.

For the demo network, `route FILE S T --alternatives 3` prints:

```
route: S -> A -> T
minutes: 25
links: 2

route: S -> B -> T
minutes: 25
links: 2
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
order. Exit code 0. `reach` does not accept `--avoid`. The minutes are route minutes including
transfer times and waiting. `--at TIME` sets the start time.

### `batch FILE QUERIES`

QUERIES is a second file read with the same line rules as the network file: split at line
feeds, one trailing carriage return removed, spaces and tabs trimmed and separating fields,
blank lines and lines starting with `#` ignored. Every other line is a query `FROM TO`, both
declared stops. A query may have a third field, `FROM TO TIME`, its own start time (a TIME,
so a clock time is allowed), which replaces `--at` for that query.

For each query, in file order, one line is printed: `FROM TO MINUTES LINKS TRANSFERS` with the
minutes, links and transfers of the route that `route` would choose, or `FROM TO -` when there
is none. For the queries `S T`, `T S` and `A A`:

```
S T 25 2 0
T S -
A A 0 0 0
```

MINUTES includes transfer times and waiting, LINKS counts links and TRANSFERS counts transfers.
`--avoid`, `--via`, `--at` and `--max-transfers` apply to every query. Exit code 0, even when some queries have no route.
An empty queries file prints nothing.

## Arguments and errors

Options may appear anywhere after the command name; every other argument is positional.
Checks happen in this order, and the first failure decides the outcome. On any failure
nothing is printed to standard output, one line is printed to standard error, and the exit
code is as listed:

1. **Arguments** (no file is read yet): a missing or unknown command, the wrong number of
   positional arguments, an option as the last argument with no value, any other argument
   that starts with `--`, `--avoid` given to `reach`, a `reach` budget that is not valid, an
   `--at` value that is not a valid TIME, a `--max-transfers` value that is not valid, or
   `--at` or `--max-transfers` given more than once, `--via` given to `reach`,
   `--alternatives` given to `reach` or `batch`, given more than once, with a value that is not
   valid, or together with `--via`. Standard error starts with `usage: `. Exit code 2.
2. **The network file**: if it cannot be read, standard error starts with `error: ` and the
   exit code is 1. If its content breaks a rule above, standard error starts with
   `error: line N: `, where N is the number of the offending line, followed by a message. If
   the file has several problems, N is the earliest such line. A line that uses an undeclared
   stop is the offending line for that problem. Exit code 1.
3. **Stop IDs on the command line**: FROM, TO and every `--avoid` and `--via` value must be
   declared stops. Otherwise standard error starts with `error: unknown stop `, exit code 2.
   Then, if a stop is given both with `--via` and with `--avoid`,
   standard error starts with `error: via stop `, exit code 2.
4. **The queries file** (`batch` only): if it cannot be read, standard error starts with
   `error: `, exit code 1. If a line is not two declared stop IDs optionally followed by a
   valid TIME, standard error starts with `error: queries line N: ` with the earliest such
   line number, exit code 1.

A malformed input never makes the program crash; it always produces one of the errors above.
