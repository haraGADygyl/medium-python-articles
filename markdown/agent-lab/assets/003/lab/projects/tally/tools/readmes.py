"""Build spec3..spec6/README.md from spec2/README.md, one change request at a time.

    python3 tools/readmes.py

Each phase first removes the previous phase's "New in this version" markers, then edits the
text for its own change request. Matching ignores line breaks, so the text may be reflowed.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class Doc:
    def __init__(self, text: str) -> None:
        self.text = text

    def rep(self, old: str, new: str) -> None:
        pattern = r"\s+".join(re.escape(word) for word in old.split())
        found = re.findall(pattern, self.text)
        assert len(found) == 1, (len(found), old)
        self.text = re.sub(pattern, lambda _: new, self.text)

    def check_markers(self, phase: int) -> None:
        lowered = " ".join(self.text.lower().split())
        assert lowered.count("new in this version") >= 2, phase
        assert "changed in this version" not in lowered or phase == 5, phase


def phase3(doc: Doc) -> None:
    doc.rep("""This version adds balance assertions and assignments. Every part that changed is marked
**New in this version**; everything else is unchanged.""",
            """This version adds metadata on transactions and postings, `--where` filters and the
`meta` command. Every part that changed is marked **New in this version**; everything else is
unchanged.""")
    doc.rep("""(as an amount's or a price's currency, or, **new in this version**, a BALANCE's
currency).""", """(as an amount's, a price's or a BALANCE's currency).""")
    doc.rep("""in exactly one of the shapes above (**new in this version**: or one of the shapes in
*Balance assertions and assignments*).""", """in exactly one of the shapes above or in *Balance
assertions and assignments*.""")
    doc.rep("- **new in this version**: a BALANCE,", "- a BALANCE,")
    doc.rep("""then (**new in this version**) the order of the missing amount""",
            """then the order of the missing amount""")
    doc.rep("""in order, and (**new in this version**) right after each posting""",
            """in order, and right after each posting""")
    doc.rep("## Balance assertions and assignments (New in this version)",
            "## Balance assertions and assignments")

    doc.rep("""tally balance FILE [--depth N] [ACCOUNT]
tally register FILE ACCOUNT""", """tally balance FILE [--depth N] [--where FILTER]... [ACCOUNT]
tally register FILE ACCOUNT [--where FILTER]...
tally meta FILE KEY [--where FILTER]... [ACCOUNT]""")
    doc.rep("""- **Posting**: starts with a space. It must start with at least two spaces and must
belong to a transaction.""", """- **Posting**: starts with a space. It must start with at least two spaces and must belong to
  a transaction. (**New in this version**: such a line whose first word ends with `:` is a
  *metadata line* instead; see *Metadata*.)""")
    doc.rep("""a wrong number of arguments, or a bad `--depth`.""",
            """a wrong number of arguments, or a bad `--depth` (**new in this version**: or a bad
`--where` FILTER, or a bad KEY for `meta`).""")
    doc.rep("""After FILE, `--depth N` and ACCOUNT, each at most once, come in either order; any
other argument starting with `-` is a usage error.""", """After
FILE, `--depth N` and ACCOUNT, each at most once, come in any order (**new in this version**:
together with any number of `--where FILTER`); any other argument starting with `-` is a usage
error.""")
    doc.rep("""listed after its total returns to zero. If no posting matches, nothing is printed.""",
            """listed after its total returns to zero. If no posting matches, nothing is printed.
(**New in this version**: after FILE, ACCOUNT and any number of `--where FILTER` come in any
order; any other argument starting with `-` is a usage error.)""")
    doc.rep("## Example\n", """## Metadata (New in this version)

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

## Example
""")


def phase4(doc: Doc) -> None:
    doc.rep("""This version adds metadata on transactions and postings, `--where` filters and the
`meta` command.""", """This version adds `include` directives and the `files` command.""")
    doc.rep("(**New in this version**: such a line", "(Such a line")
    doc.rep("`--depth` (**new in this version**: or a bad `--where` FILTER, or a bad KEY for `meta`).",
            "`--depth`, a bad `--where` FILTER, or a bad KEY for `meta`.")
    doc.rep("in any order (**new in this version**: together with any number of `--where FILTER`);",
            "in any order, together with any number of `--where FILTER`;")
    doc.rep("""(**New in this version**: after FILE, ACCOUNT and any number of `--where FILTER` come
in any order; any other argument starting with `-` is a usage error.)""", """After FILE,
ACCOUNT and any number of `--where FILTER` come in any order; any other argument starting with
`-` is a usage error.""")
    doc.rep("## Metadata (New in this version)", "## Metadata")

    doc.rep("tally meta FILE KEY [--where FILTER]... [ACCOUNT]\n```",
            "tally meta FILE KEY [--where FILTER]... [ACCOUNT]\ntally files FILE\n```")
    doc.rep("""- **Directive**: its first word is `currency` (the line is `currency` or starts with
`currency `).""", """- **Directive**: its first word is `currency` (the line is `currency` or starts with
  `currency `) or, **new in this version**, `include` (see *Include files*).""")
    doc.rep("""N is the number of the offending line.""", """N is the number of the offending line
(**new in this version**: when that line is in an included file, the prefix is
`error: PATH: line N: `; see *Include files*).""")
    doc.rep("## Example\n", """## Include files (New in this version)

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

## Example
""")


def phase5(doc: Doc) -> None:
    doc.rep("This version adds `include` directives and the `files` command.",
            """This version settles and reports transactions in date order instead of file order,
adds `--begin` and `--end` to `balance` and `register`, and adds `register --period`. Every
part that changed is marked **Changed in this version** or **New in this version**.""")
    doc.rep("Every part that changed is marked **New in this version**; everything else is unchanged.",
            "Everything else is unchanged.")
    doc.rep("or, **new in this version**, `include` (see *Include files*).",
            "or `include` (see *Include files*).")
    doc.rep("""(**new in this version**: when that line is in an included file, the prefix is
`error: PATH: line N: `; see *Include files*).""", """(when that line is in an included file, the
prefix is `error: PATH: line N: `; see *Include files*).""")
    doc.rep("## Include files (New in this version)", "## Include files")

    doc.rep("""tally balance FILE [--depth N] [--where FILTER]... [ACCOUNT]
tally register FILE ACCOUNT [--where FILTER]...""", """tally balance FILE [--depth N] [--where FILTER]... [--begin DATE] [--end DATE] [ACCOUNT]
tally register FILE ACCOUNT [--where FILTER]... [--begin DATE] [--end DATE] [--period P]""")
    doc.rep("Transactions need not be in date order. Reports follow file order.",
            """Transactions need not be in date order. **Changed in this version**: reports and
balances follow date order; see *Date order*.""")
    doc.rep("""The file is processed from top to bottom, stopping at the first error. Each line is
checked when it is reached. A transaction is checked as a whole when it ends, before the line
that ends it is checked: first the number of postings and of missing amounts, then the order
of the missing amount and the assignments, then the assigned amounts in posting order, then
the running sums, the missing amount and the zero sums; then its postings are applied to the
balances one by one, in order, and right after each posting is applied and its range checked,
its assertion is checked.""", """**Changed in this version**: validation has two stages and
stops at the first error.

1. *Reading*, in reading order (see *Date order*). Each line is checked when it is reached. A
   transaction is checked when it ends, before the line that ends it is checked: the number of
   postings and of missing amounts, and the order of the missing amount and the assignments.
2. *Settling*, in date order, once every file has been read. For each transaction: the
   assigned amounts in posting order, then the running sums, the missing amount and the zero
   sums; then its postings are applied to the balances one by one, in order, and right after
   each posting is applied and its range checked, its assertion is checked.

So any error found while reading wins over every error found while settling, wherever it is.""")
    doc.rep("""more than one missing amount, a missing amount before an assignment to the same
account,""", """more than one missing amount, a missing amount before an assignment to the same
account,""")
    doc.rep("a wrong number of arguments, or a bad `--depth`, a bad `--where` FILTER, or a bad KEY for `meta`.",
            """a wrong number of arguments, a bad `--depth`, a bad `--where` FILTER, a bad KEY for
`meta`, or (**new in this version**) a bad or repeated `--begin`, `--end` or `--period`.""")
    doc.rep("""in any order, together with any number of `--where FILTER`;""",
            """in any order, together with any number of `--where FILTER` (and, **new in this
version**, `--begin DATE` and `--end DATE`, each at most once);""")
    doc.rep("""Prints one line per posting whose account matches ACCOUNT, in file order:""",
            """Prints one line per posting whose account matches ACCOUNT, in date order
(**changed in this version**; postings of one transaction keep their order):""")
    doc.rep("""After FILE, ACCOUNT and any number of `--where FILTER` come in any order;""",
            """After FILE, ACCOUNT and any number of `--where FILTER` come in any order, together
with `--begin DATE`, `--end DATE` and `--period P`, each at most once (**new in this
version**);""")
    doc.rep("""account so far, in file order; its sub-accounts do not count.""",
            """account so far, in date order (**changed in this version**); its sub-accounts do
not count.""")
    doc.rep("## Example\n", """## Date order (Changed in this version)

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

## Date ranges and periods (New in this version)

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

## Example
""")


def phase6(doc: Doc) -> None:
    doc.rep("""This version settles and reports transactions in date order instead of file order,
adds `--begin` and `--end` to `balance` and `register`, and adds `register --period`. Every
part that changed is marked **Changed in this version** or **New in this version**.""",
            """This version adds lots (`{COST CODE}` on postings), and the `lots` and `gains`
commands. Every part that changed is marked **New in this version**.""")
    doc.rep("""**Changed in this version**: reports and balances follow date order;""",
            """Reports and balances follow date order;""")
    doc.rep("""**Changed in this version**: validation has two stages""", """Validation has two
stages""")
    doc.rep("""or (**new in this version**) a bad or repeated `--begin`, `--end` or `--period`.""",
            """or a bad or repeated `--begin`, `--end` or `--period`.""")
    doc.rep("""(and, **new in this version**, `--begin DATE` and `--end DATE`, each at most once);""",
            """and `--begin DATE` and `--end DATE`, each at most once;""")
    doc.rep("""in date order (**changed in this version**; postings of one transaction keep their
order):""", """in date order (postings of one transaction keep their order):""")
    doc.rep("""each at most once (**new in this version**);""", """each at most once;""")
    doc.rep("""so far, in date order (**changed in this version**); its sub-accounts""",
            """so far, in date order; its sub-accounts""")
    doc.rep("## Date order (Changed in this version)", "## Date order")
    doc.rep("## Date ranges and periods (New in this version)", "## Date ranges and periods")

    doc.rep("tally files FILE\n```", """tally files FILE
tally lots FILE [--end DATE] [ACCOUNT]
tally gains FILE [--begin DATE] [--end DATE] [ACCOUNT]
```""")
    doc.rep("""in exactly one of the shapes above or in *Balance assertions and assignments*.""",
            """in exactly one of the shapes above, in *Balance assertions and assignments* or
(**new in this version**) in *Lots*.""")
    doc.rep("- a cost;", """- a cost (**new in this version**: and a lot's quantity, a sale's
  basis and its proceeds; see *Lots*);""")
    doc.rep("""then its postings are applied to the balances one by one, in order, and right after
each posting is applied and its range checked, its assertion is checked.""", """then its
   postings are applied to the balances one by one, in order, and right after each posting is
   applied and its range checked, (**new in this version**) its lot is checked and then its
   assertion is checked.""")
    doc.rep("## Example\n", """## Lots (New in this version)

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
""")


def main() -> None:
    doc = Doc((ROOT / "spec2" / "README.md").read_text())
    for phase, edit in ((3, phase3), (4, phase4), (5, phase5), (6, phase6)):
        edit(doc)
        doc.check_markers(phase)
        (ROOT / f"spec{phase}").mkdir(exist_ok=True)
        (ROOT / f"spec{phase}" / "README.md").write_text(doc.text)
        prose = re.sub(r"```.*?```", "", doc.text, flags=re.S)
        print(f"spec{phase}: {len(prose.split())} words outside code blocks")


if __name__ == "__main__":
    main()
