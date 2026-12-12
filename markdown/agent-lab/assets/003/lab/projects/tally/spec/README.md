# tally

`tally` validates a plain-text double-entry journal and reports account balances.

```
tally check FILE
tally balance FILE [--depth N] [ACCOUNT]
tally register FILE ACCOUNT
```

Every command validates the whole file first; only a valid file gets a report (exit 0).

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
  a transaction.
- **Directive**: its first word is `currency` (the line is `currency` or starts with
  `currency `).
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
its first use in a posting (as an amount's or a price's currency).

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

Transactions need not be in date order. Reports follow file order.

## Postings

```
  ACCOUNT
  ACCOUNT  NUMBER CODE
  ACCOUNT  NUMBER CODE @ PRICE CODE
```

After the leading spaces, and ignoring trailing spaces, the account name runs up to the first
run of two or more spaces, or to the end of the line. Whatever follows is the amount part:
words separated by one or more spaces, in exactly one of the shapes above.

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
- a cost;
- the running sum, per currency, of a transaction's weights, added in posting order;
- after a posting is applied, the balance in its currency of its account, of any parent
  account of it, or of the whole journal.

## Validation and errors

The file is processed from top to bottom, stopping at the first error. Each line is checked
when it is reached. A transaction is checked as a whole when it ends, before the
line that ends it is checked: first the number of postings and of missing amounts, then the
running sums, the missing amount and the zero sums; then its postings are applied to the
balances one by one, in order.

An error prints one line on standard error, nothing on standard output, and exits 1:

```
error: line N: MESSAGE
```

N is the number of the offending line. Errors about a transaction as a whole (too few postings,
more than one missing amount, a missing amount that cannot be inferred, a running sum out of
range, weights that do not sum to zero) use the header's line. MESSAGE is free text.

A bad command line prints a message starting with `usage:` and exits 2: no command, an unknown
command, a wrong number of arguments, or a bad `--depth`. A FILE that cannot be read prints a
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
FILE, `--depth N` and ACCOUNT, each at most once, come in either order; any other argument
starting with `-` is a usage error.

## register

Prints one line per posting whose account matches ACCOUNT, in file order:

```
DATE DESCRIPTION | ACCOUNT | AMOUNT CODE | RUNNING
```

AMOUNT CODE is the posting's amount (an inferred amount too; for a priced posting, the amount,
not the cost). RUNNING is the running total of the printed postings in every currency seen so
far in this report, sorted by code, each written `AMOUNT CODE`, joined by `, `. A currency stays
listed after its total returns to zero. If no posting matches, nothing is printed.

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
