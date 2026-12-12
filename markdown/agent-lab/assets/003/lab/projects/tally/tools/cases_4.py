"""Phase 4: include directives, error locations in included files, the files command."""

from functools import partial

from gen import case

ex4 = partial(case, "ex", 4)
h4 = partial(case, "hid", 4)


def L(*lines: str) -> str:
    return "".join(line + "\n" for line in lines)


RENT = ["2026-06-01 Rent", "  expenses:rent  700.00 EUR", "  assets:bank"]
JUNE = L("2026-06-05 Groceries", "  expenses:food  62.40 EUR", "  assets:bank",
         "2026-06-07 Cinema", "  expenses:fun  11.00 EUR", "  assets:cash")
README = {"main.journal": L("include rates.journal", *RENT, "include books/june.journal"),
          "rates.journal": L("currency JPY 0"), "books/june.journal": JUNE}

# ====================================================================== examples
ex4("include-files-command", "include", None, "files main.journal",
    L("main.journal  1", "rates.journal  0", "books/june.journal  2"), files=README)
ex4("include-balance", "include", None, "balance main.journal expenses",
    L("expenses:food  62.40 EUR", "expenses:fun  11.00 EUR", "expenses:rent  700.00 EUR",
      "TOTAL  773.40 EUR"), files=README)
ex4("include-error-in-included-file", "include", None, "check main.journal", err=5,
    err_file="books/june.journal",
    files={**README, "books/june.journal": L("2026-06-05 Groceries", "  expenses:food  62.40 EUR",
                                             "  assets:bank", "2026-06-07 Cinema",
                                             "  expenses:fun  11.001 EUR", "  assets:cash")})
ex4("include-error-in-main-file", "include", None, "check main.journal", err=3,
    files={**README, "main.journal": L("include rates.journal", "2026-06-01 Rent",
                                       "  expenses:rent  700 JPY @ x EUR", "  assets:bank")})
ex4("include-cycle", "include", None, "check main.journal", err=1, err_file="books/june.journal",
    files={**README, "books/june.journal": L("include ../main.journal", JUNE)})

# ====================================================================== hidden
NESTED = {"main.journal": L("include books/2026.journal", *RENT),
          "books/2026.journal": L("# year file", "include q1.journal", "include q2/april.journal"),
          "books/q1.journal": L("2026-01-10 Coffee", "  expenses:food  3.00 EUR", "  assets:cash"),
          "books/q2/april.journal": L("2026-04-02 Tea", "  expenses:food  2.50 EUR",
                                      "  assets:cash")}
h4("include-relative-to-including-file", "include", None, "register main.journal expenses",
   L("2026-01-10 Coffee | expenses:food | 3.00 EUR | 3.00 EUR",
     "2026-04-02 Tea | expenses:food | 2.50 EUR | 5.50 EUR",
     "2026-06-01 Rent | expenses:rent | 700.00 EUR | 705.50 EUR"), files=NESTED)
h4("include-files-nested-order", "include", None, "files main.journal",
   L("main.journal  1", "books/2026.journal  0", "books/q1.journal  1",
     "books/q2/april.journal  1"), files=NESTED)
h4("include-nested-error-path", "include", None, "check main.journal", err=2,
   err_file="books/q2/april.journal",
   files={**NESTED, "books/q2/april.journal": L("2026-04-02 Tea", "  expenses:food  2,50 EUR",
                                                "  assets:cash")})
h4("include-error-at-include-line-in-included", "include", None, "check main.journal", err=3,
   err_file="books/2026.journal",
   files={**NESTED, "books/2026.journal": L("# year file", "include q1.journal",
                                            "include q3.journal")})
h4("include-missing-file", "include", None, "check main.journal", err=2,
   files={"main.journal": L(*RENT[:0], "# books", "include nowhere.journal")})
h4("include-directory", "include", None, "check main.journal", err=1,
   files={"main.journal": L("include books", *RENT), "books/x.journal": JUNE})
h4("include-dot-dot-path-shown-normalized", "include", None, "check main.journal", err=1,
   err_file="other.journal",
   files={"main.journal": L("include sub/../other.journal"), "sub/keep.txt": "",
          "other.journal": L("2026-06-01 Lonely", "  expenses:rent  700.00 EUR")})
h4("include-dot-segments-shown-normalized", "include", None, "check main.journal", err=3,
   err_file="books/june.journal",
   files={"main.journal": L("include ./books/./june.journal"),
          "books/june.journal": L("2026-06-05 Groceries", "  expenses:food  62.40 EUR",
                                  "  Assets:bank")})
h4("include-main-in-subdirectory", "include", None, "check ledger/main.journal", err=2,
   err_file="../shared/rates.journal",
   files={"ledger/main.journal": L("include ../shared/rates.journal", *RENT),
          "shared/rates.journal": L("currency JPY 0", "currency JPY 0")})
h4("include-files-main-in-subdirectory", "include", None, "files ledger/main.journal",
   L("main.journal  1", "../shared/rates.journal  0"),
   files={"ledger/main.journal": L("include ../shared/rates.journal", *RENT),
          "shared/rates.journal": L("currency JPY 0")})
h4("include-main-errors-keep-old-prefix", "include", None, "check main.journal", err=5,
   files={"main.journal": L("include rates.journal", *RENT, "2026-06-02 Bad"),
          "rates.journal": L("currency JPY 0")})
h4("include-self", "include", None, "check main.journal", err=4,
   files={"main.journal": L(*RENT, "include main.journal")})
h4("include-self-other-spelling", "include", None, "check books/main.journal", err=4,
   files={"books/main.journal": L(*RENT, "include ../books/./main.journal")})
h4("include-indirect-cycle", "include", None, "check main.journal", err=4, err_file="b.journal",
   files={"main.journal": L("include a.journal"), "a.journal": L("include b.journal"),
          "b.journal": L(*RENT, "include ./a.journal")})
h4("include-same-file-twice", "include", None, "files main.journal",
   L("main.journal  0", "books/june.journal  4"),
   files={"main.journal": L("include books/june.journal", "include books/../books/june.journal"),
          "books/june.journal": JUNE})
h4("include-same-file-twice-counts", "include", None, "balance main.journal assets",
   L("assets:bank  -124.80 EUR", "assets:cash  -22.00 EUR", "TOTAL  -146.80 EUR"),
   files={"main.journal": L("include books/june.journal", "include books/june.journal"),
          "books/june.journal": JUNE})
h4("include-same-file-twice-duplicate-currency", "include", None, "check main.journal", err=1,
   err_file="rates.journal",
   files={"main.journal": L("include rates.journal", *RENT, "include ./rates.journal"),
          "rates.journal": L("currency JPY 0")})
h4("include-ends-current-transaction", "include", None, "check main.journal", err=1,
   files={"main.journal": L("2026-06-01 Rent", "  expenses:rent  700.00 EUR",
                            "include rest.journal", "  assets:bank"),
          "rest.journal": L("# nothing")})
h4("include-file-end-ends-transaction", "include", None, "check main.journal", err=2,
   files={"main.journal": L("include part.journal", "  assets:bank"),
          "part.journal": L("2026-06-01 Rent", "  expenses:rent  700.00 EUR", "  equity")})
h4("include-unfinished-transaction-in-included", "include", None, "check main.journal", err=1,
   err_file="part.journal",
   files={"main.journal": L("include part.journal", "  assets:bank"),
          "part.journal": L("2026-06-01 Rent", "  expenses:rent  700.00 EUR")})
h4("include-currency-declared-in-included-file", "include", None,
   "register main.journal assets:yen",
   L("2026-06-01 Yen | assets:yen | 1,500 JPY | 1,500 JPY"),
   files={"main.journal": L("include rates.journal", "2026-06-01 Yen", "  assets:yen  1,500 JPY",
                            "  equity"), "rates.journal": L("currency JPY 0")})
h4("include-currency-used-before-included-declaration", "include", None, "check main.journal",
   err=2, err_file="rates.journal",
   files={"main.journal": L("2026-06-01 Yen", "  assets:yen  1,500 JPY", "  equity",
                            "include rates.journal"),
          "rates.journal": L("# rates", "currency JPY 0")})
h4("include-empty-path", "include", None, "check main.journal", err=2,
   files={"main.journal": L(*RENT[:0], "# empty include", "include   ", *RENT)})
h4("include-path-trailing-spaces", "include", None, "check main.journal",
   "ok: 3 transactions\n", files={**README, "main.journal": L("include   books/june.journal   ",
                                                             *RENT)})
h4("include-word-must-stand-alone", "include", None, "check main.journal", err=1,
   files={"main.journal": L("includes books/june.journal"), "books/june.journal": JUNE})
h4("include-crlf-included-file", "include", None, "register main.journal expenses",
   L("2026-06-05 Café | expenses:food | 62.40 EUR | 62.40 EUR"),
   files={"main.journal": "include crlf.journal\r\n",
          "crlf.journal": "2026-06-05 Café\r\n  expenses:food  62.40 EUR\r\n  assets:bank\r\n"})
h4("include-line-numbers-per-file", "include", None, "check main.journal", err=6,
   err_file="june.journal",
   files={"main.journal": L("# header", "", "; more", "include june.journal"),
          "june.journal": L("# June", "", "2026-06-05 Groceries", "  expenses:food  62.40 EUR",
                            "  assets:bank", "2026-02-30 Bad date", "  expenses:fun  1.00 EUR",
                            "  assets:cash")})
h4("include-transaction-error-in-included", "include", None, "check main.journal", err=2,
   err_file="june.journal",
   files={"main.journal": L(*RENT, "include june.journal"),
          "june.journal": L("# June", "2026-06-05 Groceries", "  expenses:food  62.40 EUR",
                            "  assets:bank  -62.00 EUR")})
h4("include-assertion-across-files", "include", None, "check main.journal",
   "ok: 2 transactions\n",
   files={"main.journal": L("2026-06-01 Opening", "  assets:bank  1,000.00 EUR", "  equity",
                            "include june.journal"),
          "june.journal": L("2026-06-05 Groceries", "  expenses:food  62.40 EUR",
                            "  assets:bank  -62.40 EUR = 937.60 EUR")})
h4("include-assertion-failure-in-included", "include", None, "check main.journal", err=3,
   err_file="june.journal",
   files={"main.journal": L("2026-06-01 Opening", "  assets:bank  1,000.00 EUR", "  equity",
                            "include june.journal"),
          "june.journal": L("2026-06-05 Groceries", "  expenses:food  62.40 EUR",
                            "  assets:bank  -62.40 EUR = 1,000.00 EUR")})
h4("include-metadata-and-filters", "include", None,
   "balance main.journal --where trip=japan",
   L("assets:cash  -12.00 EUR", "expenses:food  12.00 EUR", "TOTAL  0.00 EUR"),
   files={"main.journal": L(*RENT, "include trip.journal"),
          "trip.journal": L("2026-06-03 Ramen", "  trip: japan", "  expenses:food  12.00 EUR",
                            "  assets:cash")})
h4("include-overflow-in-included", "include", None, "check main.journal", err=2,
   err_file="big.journal",
   files={"main.journal": L("2026-06-01 Big", "  assets:vault  50,000,000,000,000,000.00 EUR",
                            "  equity", "include big.journal"),
          "big.journal": L("2026-06-02 Bigger",
                           "  assets:vault  50,000,000,000,000,000.00 EUR", "  capital")})
h4("files-zero-transactions", "include", None, "files main.journal",
   L("main.journal  0", "rates.journal  0"),
   files={"main.journal": L("include rates.journal"), "rates.journal": L("currency JPY 0")})
h4("files-without-includes", "include", None, "files ledger.journal", L("ledger.journal  1"),
   files={"ledger.journal": L(*RENT)})
h4("usage-files-extra-argument", "usage", None, "files main.journal assets", usage=True,
   files=README)
h4("usage-files-missing-file", "usage", None, "files nothing.journal", cannot_read=True)

# ---- superseded at phase 5 (date order)
h4("include-register-reading-order", "include", None, "register main.journal expenses",
   L("2026-06-01 Rent | expenses:rent | 700.00 EUR | 700.00 EUR",
     "2026-01-10 Old receipt | expenses:food | 4.00 EUR | 704.00 EUR"),
   files={"main.journal": L(*RENT, "include old.journal"),
          "old.journal": L("2026-01-10 Old receipt", "  expenses:food  4.00 EUR",
                           "  assets:cash")})
h4("include-error-order-across-files", "include", None, "check main.journal", err=1,
   err_file="old.journal",
   files={"main.journal": L(*RENT, "include old.journal", "2026-06-09 Typo",
                            "  expenses:food  1.00 EURO", "  assets:cash"),
          "old.journal": L("2026-01-10 Old receipt", "  expenses:food  4.00 EUR",
                           "  assets:cash  -3.00 EUR")})
