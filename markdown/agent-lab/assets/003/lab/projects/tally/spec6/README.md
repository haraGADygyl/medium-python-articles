# tally

`tally` validates a plain-text double-entry journal and reports account balances.

```
tally check FILE
tally balance FILE [--depth N] [--where FILTER]... [--begin DATE] [--end DATE] [ACCOUNT]
tally register FILE ACCOUNT [--where FILTER]... [--begin DATE] [--end DATE] [--period P]
tally meta FILE KEY [--where FILTER]... [ACCOUNT]
tally files FILE
tally lots FILE [--end DATE] [ACCOUNT]
tally gains FILE [--begin DATE] [--end DATE] [ACCOUNT]
```

Every command validates the whole file first; only a valid file gets a report (exit 0).

This version adds lots (`{COST CODE}` on postings), and the `lots` and `gains`
commands. Every part that changed is marked **New in this version**. Everything else is unchanged.

## Text conventions

- A *space* is U+0020 only; a tab is not a space. A *digit* is an ASCII digit `0`–`9`.
- The file is UTF-8. Lines are separated by LF; a CR directly before an LF is dropped, so a
  CRLF file reads exactly like an LF file. No other character ends a line. The last line may
  lack a line ending.
- Line numbers start at 1 and count every line, blank and comment lines included.

## Line kinds

Each line is exactly one of:

- **Blank**: empty or only spaces. Ignored.
- **Comment**: its first non-space character is `#` or `;`. Ignored. There are no trailing
  comments.
- **Posting**: starts with a space. It must start with at least two spaces and must belong to
  a transaction. (Such a line whose first word ends with `:` is a
  *metadata line* instead, and it too must start with at least two spaces; see *Metadata*.)
- **Directive**: its first word is `currency` (the line is `currency` or starts with
  `currency `) or `include` (see *Include files*).
- **Header**: any other line. It starts a transaction.

A transaction is a header followed by every posting line up to the next header or directive
line, or the end of the file. Blank and comment lines between postings do not end it.

## Currencies

A currency code is exactly three uppercase ASCII letters (`EUR`, `JPY`). A currency has 2
decimals unless declared with

```
currency CODE DECIMALS
```

where the three words are separated by one or more spaces (trailing spaces are ignored) and
DECIMALS is one digit from `0` to `6`. A currency may be declared once at most, and only before
its first use in a posting (as an amount's, a price's or a BALANCE's currency).

All money is exact. An amount is a whole number of *minor units*: 1 EUR is 100 minor units,
1 JPY after `currency JPY 0` is 1, and 1 BHD after `currency BHD 3` is 1000.

## Headers

```
YYYY-MM-DD DESCRIPTION
```

The date is exactly four, two and two digits joined by `-`, and must be a real calendar date:
year 0001–9999, month 01–12, and a day that exists in that month. February has 29 days in leap
years: years divisible by 4, except years divisible by 100 that are not divisible by 400 (2024
and 2000 are leap years; 2026 and 1900 are not). Then come one or more spaces and the description:
the rest of the line minus trailing spaces. It must not be empty, may contain any characters,
and is printed exactly as written, inner spaces included.

Transactions need not be in date order. Reports and balances follow date order; see *Date order*.

## Postings

```
  ACCOUNT
  ACCOUNT  NUMBER CODE
  ACCOUNT  NUMBER CODE @ PRICE CODE
```

After the leading spaces, and ignoring trailing spaces, the account name runs up to the first
run of two or more spaces, or to the end of the line. Whatever follows is the amount part:
words separated by one or more spaces, in exactly one of the shapes above, in *Balance assertions and assignments* or
(**new in this version**) in *Lots*.

An account name is one or more segments joined by `:`. A segment starts with a lowercase ASCII
letter or a digit, followed by any number of lowercase ASCII letters, digits and `-`.
`assets` is a parent account of `assets:bank` and of `assets:bank:savings`.
`  assets:cash 5.00 EUR`, with a single space, has an invalid account name.

A NUMBER is an optional `-`, an integer part, and optionally `.` followed by one or more
digits. The integer part is `0`, or digits not starting with `0`, or digits grouped by commas:
one to three digits not starting with `0`, then one or more groups of `,` and exactly three
digits (`1,250.00` and `12,345,678` are valid; `12,50.00`, `1,2345` and `0,500` are not). It
may have fewer fractional digits than the currency's decimals, never more: with 2 decimals,
`5.5 EUR` means 5.50 EUR and `5.505 EUR` is an error; with 0 decimals, `500 JPY` is valid and
`500.0 JPY` is an error. `-0` is zero.

## Prices

`NUMBER CODE @ PRICE CODE2` means NUMBER CODE at PRICE CODE2 per unit. PRICE is written like a
NUMBER, without a sign and with at most 6 fractional digits whatever CODE2's decimals; CODE2
must differ from CODE. The posting's *cost* is NUMBER × PRICE, rounded to CODE2's decimals
**half to even**: an exact half goes to the even neighbour (0.125 becomes 0.12, 0.375 becomes
0.38, -0.125 becomes -0.12, 4.5 JPY becomes 4 JPY); anything else rounds to the nearest.

The account receives NUMBER CODE; the transaction balances with the cost, in CODE2.

## Transactions

A posting's *weight* is its cost if it has a price, otherwise its amount. A transaction needs
at least two postings, and at most one of them may omit the amount. If one does, the weights of
all the other postings must be in exactly one currency, and the missing amount is minus their
sum, in that currency. Then, in every currency, the weights must sum to exactly zero.

## Limits

Amounts are limited to ±9,223,372,036,854,775,807 minor units. The error is `amount too
large` when any of these falls outside that range:

- a NUMBER, in minor units of its currency, or a PRICE counted in millionths;
- a BALANCE, in minor units of its currency, or an assigned amount;
- a cost (**new in this version**: and a lot's quantity, a sale's
  basis and its proceeds; see *Lots*);
- the running sum, per currency, of a transaction's weights, added in posting order;
- after a posting is applied, the balance in its currency of its account, of any parent
  account of it, or of the whole journal.

## Validation and errors

Validation has two
stages and
stops at the first error.

1. *Reading*, in reading order (see *Date order*). Each line is checked when it is reached. A
   transaction is checked when it ends, before the line that ends it is checked: the number of
   postings and of missing amounts, and the order of the missing amount and the assignments.
2. *Settling*, in date order, once every file has been read. For each transaction: the
   assigned amounts in posting order, then the running sums, the missing amount and the zero
   sums; then its
   postings are applied to the balances one by one, in order, and right after each posting is
   applied and its range checked, (**new in this version**) its lot is checked and then its
   assertion is checked.

So any error found while reading wins over every error found while settling, wherever it is.

An error prints one line on standard error, nothing on standard output, and exits 1:

```
error: line N: MESSAGE
```

N is the number of the offending line
(when that line is in an included file, the
prefix is `error: PATH: line N: `; see *Include files*). Errors about a transaction as a whole (too few postings,
more than one missing amount, a missing amount before an assignment to the same
account, a
missing amount that cannot be inferred, a running sum out of range, weights that do not sum to
zero) use the header's line. MESSAGE is free text.

A bad command line prints a message starting with `usage:` and exits 2: no command, an unknown
command, a wrong number of arguments, a bad `--depth`, a bad `--where` FILTER, a bad KEY for
`meta`, or a bad or repeated `--begin`, `--end` or `--period`. A FILE that cannot be read prints a
message starting with `error: cannot read ` and exits 2. The command line is checked before the
file is read.

## Number format

Reports print an amount with `-` when negative, commas between groups of three integer digits,
and exactly the currency's decimals, then a space and the code: `1,234,567.89 EUR`,
`-12.50 EUR`, `0.00 EUR`, `1,500 JPY`, `0.250 BHD`. Zero has no sign.

## check

Prints `ok: N transactions`, or `ok: 1 transaction`.

## balance

An account *matches* ACCOUNT if it equals ACCOUNT or starts with ACCOUNT followed by `:`
(`assets:bank` matches `assets`; `assets-old` does not). An account's balance in a currency is
the sum of its postings' amounts (not costs).

1. Take the balances of every account that matches ACCOUNT (of every account if ACCOUNT is not
   given).
2. With `--depth N`, cut every name that has more than N segments down to its first N
   segments, and add up the balances of names that become equal.
3. Print `NAME  AMOUNT CODE` for each name and currency with a nonzero balance, sorted by name,
   then by code. Names compare character by character in ASCII order, so `assets-old` sorts
   before `assets0`, which sorts before `assets:bank`.
4. Then print `TOTAL  AMOUNT CODE` for each currency that appears in those lines, sorted by
   code: the sum of those lines, possibly zero.

With no account line, nothing is printed. N is written in digits and is at least 1. After
FILE, `--depth N` and ACCOUNT, each at most once, come in any order, together with any number of `--where FILTER` and `--begin DATE` and `--end DATE`, each at most once; any other argument starting with `-` is a usage
error.

## register

Prints one line per posting whose account matches ACCOUNT, in date order (postings of one transaction keep their order):

```
DATE DESCRIPTION | ACCOUNT | AMOUNT CODE | RUNNING
```

AMOUNT CODE is the posting's amount (an inferred amount too; for a priced posting, the amount,
not the cost). RUNNING is the running total of the printed postings in every currency seen so
far in this report, sorted by code, each written `AMOUNT CODE`, joined by `, `. A currency stays
listed after its total returns to zero. If no posting matches, nothing is printed.
After FILE, ACCOUNT and any number of `--where FILTER` come in any order, together
with `--begin DATE`, `--end DATE` and `--period P`, each at most once; any other argument starting with
`-` is a usage error.

## Balance assertions and assignments

```
  ACCOUNT  NUMBER CODE = BALANCE CODE3
  ACCOUNT  NUMBER CODE @ PRICE CODE2 = BALANCE CODE3
  ACCOUNT  = BALANCE CODE3
```

BALANCE is written like a NUMBER, in CODE3's decimals; CODE3 may differ from CODE. An
account's *own balance* in a currency is the sum of the amounts of the postings to exactly that
account so far, in date order; its sub-accounts do
not count.

- **Assertion** (first two shapes): right after the posting is applied, the account's own
  balance in CODE3 must equal BALANCE. If it does not, the error is at the posting's line.
- **Assignment** (third shape): the posting's amount, in CODE3, is BALANCE minus the account's
  own balance in CODE3 just before this posting, counting the earlier postings of the same
  transaction. It may be zero or negative.

An assignment has an amount, so it is not the posting that omits its amount: a transaction may
hold assignments and still one posting with no amount, inferred from all the others,
assignments included. That posting must not come before an assignment to the same account in
the same transaction.

Assigned amounts are ordinary amounts: they count as weights, and `balance` and `register`
show them. An assertion sees the earlier postings of its own transaction, never the later ones.

```
2026-04-01 Opening
  assets:bank  1,250.00 EUR
  equity:opening
2026-04-02 Groceries
  expenses:food  20.00 EUR
  assets:bank  -20.00 EUR = 1,230.00 EUR
2026-04-30 Reconcile
  assets:bank  = 1,200.00 EUR
  expenses:fees
```

`tally register FILE assets:bank` prints:

```
2026-04-01 Opening | assets:bank | 1,250.00 EUR | 1,250.00 EUR
2026-04-02 Groceries | assets:bank | -20.00 EUR | 1,230.00 EUR
2026-04-30 Reconcile | assets:bank | -30.00 EUR | 1,200.00 EUR
```

## Metadata

```
2026-05-03 Ramen in Kyoto
  trip: japan
  expenses:food  12.00 EUR
    paid-by: ana
  assets:cash
```

An indented line whose first word (the text up to the first space after the indentation) ends
with `:` is a metadata line, `KEY: VALUE`. KEY is a lowercase ASCII letter followed by any
number of lowercase ASCII letters, digits and `-`. VALUE is the rest of the line after the
spaces that follow the `:`, minus trailing spaces; it must not be empty and may contain any
characters. So `  trip:japan` is still a posting, to the account `trip:japan`, and
`  assets:cash:  5.00 EUR` is a metadata line with the invalid KEY `assets:cash`. Metadata
lines are not postings and never end a transaction.

A metadata line before the first posting of its transaction belongs to the transaction; any
later one belongs to the nearest posting above it, whatever its indentation. A KEY appears at
most once on a transaction and at most once on each posting. A posting's *metadata* is its
transaction's metadata plus its own; where both give a KEY, the posting's VALUE wins. In the
example, the food posting has `trip: japan` and `paid-by: ana`; the cash posting has only
`trip: japan`.

A FILTER is one argument: `KEY` (the posting's metadata has KEY), `KEY=VALUE` (it has KEY with
exactly VALUE) or `KEY!=VALUE` (it has no KEY, or KEY with a different VALUE). KEY is spelled
like a metadata key and is followed directly by nothing, `=` or `!=`; VALUE is everything after
that, must not be empty, and is compared exactly. Anything else is a usage error. `balance` and
`register` count only the postings that pass every `--where` filter (and match ACCOUNT); the
TOTAL lines and running totals add up only those. Validation always covers the whole file.

`tally meta FILE KEY` prints one line per distinct VALUE of KEY among the postings that pass
every filter and match ACCOUNT (all postings when neither is given): `VALUE  COUNT`, where
COUNT is the number of those postings with that VALUE. Lines are sorted by VALUE, comparing
Unicode code points. KEY must be spelled like a metadata key; it is the first argument after
FILE that is not an option, ACCOUNT the second.

For the example above, `tally balance FILE --where paid-by=ana` prints:

```
expenses:food  12.00 EUR
TOTAL  12.00 EUR
```

and `tally meta FILE trip` prints:

```
japan  2
```

## Include files

```
include PATH
```

PATH is the rest of the line after `include`, minus leading and trailing spaces; it must not
be empty. A relative PATH is relative to the directory of the file that holds the directive.
The named file is read at that point, as if its lines stood in place of the directive, with
three differences: a transaction never spans two files (the directive ends the current
transaction like any directive, and the end of an included file ends the transaction open in
it); each file numbers its own lines from 1; and errors name the file. Currency declarations
and first uses count across all files, in reading order.

An error whose offending line is in an included file prints

```
error: PATH: line N: MESSAGE
```

where PATH is that file's path relative to the directory of FILE, written with `/`, without
`.` segments and with every `NAME/..` pair removed (`sub/../x.journal` is shown as
`x.journal`; a leading `..` stays, as in `../shared/rates.journal`). Errors in FILE itself keep
`error: line N: `. A file that is read more than once is shown by the path it was first read
under.

An include is an error at its own line when its file cannot be read, or when it names a file
that is being read: FILE itself, or any file that directly or indirectly includes this one.
Two paths name the same file when they lead to the same file on disk (`a.journal`,
`./a.journal` and `sub/../a.journal`). Otherwise a file may be included any number of times,
and it is read each time.

`tally files FILE` prints one line per file read, in the order each was first read:
`PATH  N`, where PATH is shown as above (FILE itself as its bare file name) and N is the number
of transactions read from that file, counting every time it was read.

```
include rates.journal
2026-06-01 Rent
  expenses:rent  700.00 EUR
  assets:bank
include books/june.journal
```

With `rates.journal` holding only `currency JPY 0` and `books/june.journal` holding two
transactions, `tally files main.journal` prints:

```
main.journal  1
rates.journal  0
books/june.journal  2
```

## Date order

Earlier versions settled and reported transactions in file order. Now *reading order* is the
order in which lines are read (each file from top to bottom, an included file at its
`include` line), and *date order* sorts transactions by date, keeping reading order among
transactions with the same date. Settling (see *Validation and errors*) and therefore
balances, assigned amounts, assertions and the `amount too large` balance checks follow date
order, and `register` lists postings in date order. Currency declarations and first uses still
follow reading order.

```
2026-03-02 Refund
  assets:bank  40.00 EUR = 1,040.00 EUR
  income:refunds
2026-03-01 Opening
  assets:bank  1,000.00 EUR
  equity:opening
```

is valid: the opening is settled first. `tally register FILE assets:bank` prints:

```
2026-03-01 Opening | assets:bank | 1,000.00 EUR | 1,000.00 EUR
2026-03-02 Refund | assets:bank | 40.00 EUR | 1,040.00 EUR
```

## Date ranges and periods

`balance` and `register` take `--begin DATE` and `--end DATE`, where DATE is a real calendar
date written as in headers (otherwise a usage error). Only transactions dated on or after
BEGIN and before END count; without one of them that side is open. `register`'s running
totals add up the printed postings only, so they start from zero at BEGIN. Validation still
covers the whole file.

`register --period P`, with P one of `month`, `quarter` or `year`, prints one line per period
that has at least one printed posting, in date order, instead of one line per posting:

```
PERIOD | CHANGE | RUNNING
```

PERIOD is `YYYY-MM`, `YYYY-Qn` (Q1 is January to March, Q4 October to December) or `YYYY`.
CHANGE is the sum of the period's printed postings in every currency that occurs among them,
zero included, and RUNNING the running total at the end of the period, both written like
RUNNING in register lines. For the journal above, `tally register FILE assets --period month`
prints:

```
2026-03 | 1,040.00 EUR | 1,040.00 EUR
```

## Lots (New in this version)

```
  ACCOUNT  NUMBER CODE {COST CODE2}
  ACCOUNT  NUMBER CODE {COST CODE2} @ PRICE CODE2
```

Either shape may end with `= BALANCE CODE3`, as in *Balance assertions and assignments*. `{`
directly followed by COST is one word, and CODE2 directly followed by `}` is the next. COST is
written like a PRICE (no sign, at most 6 fractional digits); CODE2 must differ from CODE.

Such a posting is a *lot posting*. Its lot is identified by its account, CODE, the value of
COST (`150` and `150.00` are the same lot) and CODE2. The account receives NUMBER CODE as
usual; the posting's weight is NUMBER × COST, rounded half to even to CODE2's decimals, like a
cost. A positive NUMBER adds to the lot; a negative NUMBER is a *sale* and takes from it. When
a lot posting is applied (in date order), the lot's quantity must not become negative;
otherwise the error is at the posting's line. Postings in CODE without `{...}` never touch
lots, even on the same account, and `@` without `{...}` keeps its meaning from *Prices*.

`@ PRICE CODE2` is allowed only on a sale, and only in the lot's CODE2; otherwise the error is
at the posting's line. It does not change the weight. The sale's *basis* is |NUMBER| × COST
and its *proceeds* are |NUMBER| × PRICE, each rounded half to even to CODE2's decimals; its
*gain* is proceeds minus basis. So a sale balances at its basis, and a gain needs its own
posting:

```
currency ACM 0
2026-07-01 Buy
  assets:broker  10 ACM {150.00 EUR}
  assets:bank
2026-08-01 Sell
  assets:broker  -4 ACM {150.00 EUR} @ 170.00 EUR
  assets:bank  680.00 EUR
  income:gains
```

`tally lots FILE [--end DATE] [ACCOUNT]` adds up the lot postings dated before END (all when
END is not given) whose account matches ACCOUNT, and prints one line per lot with a nonzero
quantity, sorted by account, then CODE, then CODE2, then the value of COST:

```
ACCOUNT  QUANTITY CODE {COST CODE2}
```

QUANTITY is written like an amount; COST like an amount too, but with as many fractional
digits as it needs, at least CODE2's decimals and at most 6 (`150.00`, `0.0062`, `1,500.5`).

`tally gains FILE [--begin DATE] [--end DATE] [ACCOUNT]` prints one line per sale with a price
whose account matches ACCOUNT, among the transactions in the date range, in date order:

```
DATE DESCRIPTION | ACCOUNT | AMOUNT CODE | basis BASIS CODE2 | proceeds PROCEEDS CODE2 | gain GAIN CODE2
```

For the journal above, `tally lots FILE` prints `assets:broker  6 ACM {150.00 EUR}`, and
`tally gains FILE` prints:

```
2026-08-01 Sell | assets:broker | -4 ACM | basis 600.00 EUR | proceeds 680.00 EUR | gain 80.00 EUR
```

## Example





```
currency JPY 0
2026-03-01 Café ☕  with Ana
  expenses:food  4.5 EUR
  assets:cash
2026-03-02 Exchange
  assets:yen  1,000 JPY @ 0.0062 EUR
  assets:cash
```

`tally balance FILE --depth 1` prints:

```
assets  -10.70 EUR
assets  1,000 JPY
expenses  4.50 EUR
TOTAL  -6.20 EUR
TOTAL  1,000 JPY
```

`tally register FILE assets` prints:

```
2026-03-01 Café ☕  with Ana | assets:cash | -4.50 EUR | -4.50 EUR
2026-03-02 Exchange | assets:yen | 1,000 JPY | -4.50 EUR, 1,000 JPY
2026-03-02 Exchange | assets:cash | -6.20 EUR | -10.70 EUR, 1,000 JPY
```
