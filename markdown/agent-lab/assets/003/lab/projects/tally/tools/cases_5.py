"""Phase 5 (changes behaviour): date order for settling and reports; --begin/--end; --period."""

from functools import partial

from gen import case, supersede

ex5 = partial(case, "ex", 5)
h5 = partial(case, "hid", 5)


def L(*lines: str) -> str:
    return "".join(line + "\n" for line in lines)


supersede(5, "phase1/date-file-order-not-date-order", "phase2/assert-file-order",
          "phase3/where-register-file-order", "phase3/errors-transaction-before-later-line",
          "phase4/include-register-reading-order", "phase4/include-error-order-across-files")

REFUND = L("2026-03-02 Refund", "  assets:bank  40.00 EUR = 1,040.00 EUR", "  income:refunds",
           "2026-03-01 Opening", "  assets:bank  1,000.00 EUR", "  equity:opening")
YEAR = L("2026-05-14 May rent", "  expenses:rent  700.00 EUR", "  assets:bank",
         "2026-01-03 January rent", "  expenses:rent  680.00 EUR", "  assets:bank",
         "2026-03-31 March food", "  expenses:food  45.10 EUR", "  assets:bank",
         "2026-04-01 April food", "  expenses:food  38.00 EUR", "  assets:bank",
         "2025-12-24 Gift", "  expenses:gifts  25.00 USD", "  assets:usd",
         "2026-01-20 Book", "  expenses:fun  12.00 USD", "  assets:usd",
         "2026-12-31 Party", "  expenses:fun  60.00 EUR", "  assets:bank")

# ====================================================================== examples
ex5("date-order-register", "date-order", REFUND, "register journal.txt assets:bank",
    L("2026-03-01 Opening | assets:bank | 1,000.00 EUR | 1,000.00 EUR",
      "2026-03-02 Refund | assets:bank | 40.00 EUR | 1,040.00 EUR"))
ex5("period-month", "periods", REFUND, "register journal.txt assets --period month",
    L("2026-03 | 1,040.00 EUR | 1,040.00 EUR"))
ex5("balance-begin-end", "periods", YEAR,
    "balance journal.txt expenses --begin 2026-01-01 --end 2026-04-01",
    L("expenses:food  45.10 EUR", "expenses:fun  12.00 USD", "expenses:rent  680.00 EUR",
      "TOTAL  725.10 EUR", "TOTAL  12.00 USD"))
ex5("register-period-quarter", "periods", YEAR, "register journal.txt expenses --period quarter",
    L("2025-Q4 | 25.00 USD | 25.00 USD",
      "2026-Q1 | 725.10 EUR, 12.00 USD | 725.10 EUR, 37.00 USD",
      "2026-Q2 | 738.00 EUR | 1,463.10 EUR, 37.00 USD",
      "2026-Q4 | 60.00 EUR | 1,523.10 EUR, 37.00 USD"))
ex5("error-reading-beats-settling", "errors",
    L("2026-03-01 Off", "  expenses:food  5.00 EUR", "  assets:cash  -4.00 EUR",
      "2026-03-02 Typo", "  expenses:food  5.00 EURO", "  assets:cash"),
    "check journal.txt", err=5)

# ====================================================================== hidden
# ---- replacements for the superseded cases
h5("date-order-register-replaces-file-order", "date-order",
   L("2026-03-01 March", "  assets:cash  3.00 EUR", "  equity", "2026-01-01 January",
     "  assets:cash  1.00 EUR", "  equity", "2026-02-01 February", "  assets:cash  2.00 EUR",
     "  equity"),
   "register journal.txt assets",
   L("2026-01-01 January | assets:cash | 1.00 EUR | 1.00 EUR",
     "2026-02-01 February | assets:cash | 2.00 EUR | 3.00 EUR",
     "2026-03-01 March | assets:cash | 3.00 EUR | 6.00 EUR"))
h5("date-order-assertion-replaces-file-order", "date-order",
   L("2026-03-01 Later date first", "  assets:cash  5.00 EUR = 5.00 EUR", "  equity",
     "2026-01-01 Earlier date second", "  assets:cash  1.00 EUR = 6.00 EUR", "  equity"),
   "check journal.txt", err=5)
h5("date-order-assertion-follows-dates", "date-order",
   L("2026-03-01 Later date first", "  assets:cash  5.00 EUR = 6.00 EUR", "  equity",
     "2026-01-01 Earlier date second", "  assets:cash  1.00 EUR = 1.00 EUR", "  equity"),
   "check journal.txt", "ok: 2 transactions\n")
h5("date-order-where-register", "date-order",
   L("2026-05-20 Late", "  trip: japan", "  expenses:fun  5.00 EUR", "  assets:cash",
     "2026-05-02 Early", "  trip: japan", "  expenses:food  7.00 EUR", "  assets:cash"),
   "register journal.txt expenses --where trip",
   L("2026-05-02 Early | expenses:food | 7.00 EUR | 7.00 EUR",
     "2026-05-20 Late | expenses:fun | 5.00 EUR | 12.00 EUR"))
h5("date-order-reading-error-wins", "errors",
   L("2026-05-01 Off", "  expenses:food  5.00 EUR", "  assets:cash  -4.00 EUR",
     "2026-05-02 Bad key", "  expenses:food  5.00 EUR", "    Receipt: 1", "  assets:cash"),
   "check journal.txt", err=6)
h5("date-order-include-register", "date-order", None, "register main.journal expenses",
   L("2026-01-10 Old receipt | expenses:food | 4.00 EUR | 4.00 EUR",
     "2026-06-01 Rent | expenses:rent | 700.00 EUR | 704.00 EUR"),
   files={"main.journal": L("2026-06-01 Rent", "  expenses:rent  700.00 EUR", "  assets:bank",
                            "include old.journal"),
          "old.journal": L("2026-01-10 Old receipt", "  expenses:food  4.00 EUR",
                           "  assets:cash")})
h5("date-order-reading-error-wins-across-files", "errors", None, "check main.journal", err=6,
   files={"main.journal": L("2026-06-01 Rent", "  expenses:rent  700.00 EUR", "  assets:bank",
                            "include old.journal", "2026-06-09 Typo",
                            "  expenses:food  1.00 EURO", "  assets:cash"),
          "old.journal": L("2026-01-10 Old receipt", "  expenses:food  4.00 EUR",
                           "  assets:cash  -3.00 EUR")})

# ---- date order everywhere
h5("date-order-ties-keep-reading-order", "date-order",
   L("2026-02-01 Zebra", "  assets:cash  1.00 EUR", "  equity", "2026-02-01 Apple",
     "  assets:cash  2.00 EUR", "  equity", "2026-01-15 Earlier", "  assets:cash  4.00 EUR",
     "  equity", "2026-02-01 Mango", "  assets:cash  8.00 EUR", "  equity"),
   "register journal.txt assets",
   L("2026-01-15 Earlier | assets:cash | 4.00 EUR | 4.00 EUR",
     "2026-02-01 Zebra | assets:cash | 1.00 EUR | 5.00 EUR",
     "2026-02-01 Apple | assets:cash | 2.00 EUR | 7.00 EUR",
     "2026-02-01 Mango | assets:cash | 8.00 EUR | 15.00 EUR"))
h5("date-order-ties-across-include", "date-order", None, "register main.journal assets",
   L("2026-02-01 Before include | assets:cash | 1.00 EUR | 1.00 EUR",
     "2026-02-01 Included | assets:cash | 2.00 EUR | 3.00 EUR",
     "2026-02-01 After include | assets:cash | 4.00 EUR | 7.00 EUR"),
   files={"main.journal": L("2026-02-01 Before include", "  assets:cash  1.00 EUR", "  equity",
                            "include more.journal", "2026-02-01 After include",
                            "  assets:cash  4.00 EUR", "  equity"),
          "more.journal": L("2026-02-01 Included", "  assets:cash  2.00 EUR", "  equity")})
h5("date-order-postings-keep-transaction-order", "date-order",
   L("2026-02-02 Second", "  me:b  1.00 EUR", "  me:a  -1.00 EUR", "2026-02-01 First",
     "  me:z", "  me:c  -3.00 EUR"),
   "register journal.txt me",
   L("2026-02-01 First | me:z | 3.00 EUR | 3.00 EUR",
     "2026-02-01 First | me:c | -3.00 EUR | 0.00 EUR",
     "2026-02-02 Second | me:b | 1.00 EUR | 1.00 EUR",
     "2026-02-02 Second | me:a | -1.00 EUR | 0.00 EUR"))
h5("date-order-assignment", "date-order",
   L("2026-03-31 Reconcile", "  assets:bank  = 900.00 EUR", "  expenses:fees",
     "2026-03-01 Opening", "  assets:bank  1,000.00 EUR", "  equity"),
   "balance journal.txt expenses", L("expenses:fees  100.00 EUR", "TOTAL  100.00 EUR"))
h5("date-order-assignment-register", "date-order",
   L("2026-03-31 Reconcile", "  assets:bank  = 900.00 EUR", "  expenses:fees",
     "2026-03-01 Opening", "  assets:bank  1,000.00 EUR", "  equity"),
   "register journal.txt assets",
   L("2026-03-01 Opening | assets:bank | 1,000.00 EUR | 1,000.00 EUR",
     "2026-03-31 Reconcile | assets:bank | -100.00 EUR | 900.00 EUR"))
h5("date-order-limits", "date-order",
   L("2026-03-01 March", "  assets:vault  50,000,000,000,000,000.00 EUR", "  reserve",
     "2026-02-01 February", "  assets:vault  50,000,000,000,000,000.00 EUR", "  funds",
     "2026-01-01 January", "  assets:vault  -50,000,000,000,000,000.00 EUR", "  capital"),
   "balance journal.txt assets",
   L("assets:vault  50,000,000,000,000,000.00 EUR", "TOTAL  50,000,000,000,000,000.00 EUR"))
h5("date-order-limits-error-line", "date-order",
   L("2026-01-01 January", "  assets:vault  -50,000,000,000,000,000.00 EUR", "  capital",
     "2026-03-01 March", "  assets:vault  50,000,000,000,000,000.00 EUR", "  equity:a",
     "2026-02-01 February", "  assets:vault  -50,000,000,000,000,000.00 EUR", "  equity:b"),
   "check journal.txt", err=8)
h5("date-order-first-settling-error-by-date", "errors",
   L("2026-05-01 May", "  expenses:food  5.00 EUR", "  assets:cash  -4.00 EUR",
     "2026-04-01 April", "  expenses:food  5.00 EUR", "  assets:cash  -3.00 EUR"),
   "check journal.txt", err=4)
h5("date-order-reading-error-beats-earlier-assertion", "errors",
   L("2026-05-01 Check", "  assets:cash  5.00 EUR = 1.00 EUR", "  equity",
     "2026-05-02 Lonely", "  assets:cash  1.00 EUR"),
   "check journal.txt", err=4)
h5("date-order-settling-error-in-included-file", "errors", None, "check main.journal", err=1,
   err_file="old.journal",
   files={"main.journal": L("2026-06-01 Off", "  expenses:rent  700.00 EUR",
                            "  assets:bank  -1.00 EUR", "include old.journal"),
          "old.journal": L("2026-01-10 Off too", "  expenses:food  4.00 EUR",
                           "  assets:cash  -3.00 EUR")})
h5("date-order-currency-use-follows-reading-order", "date-order",
   L("2026-06-01 Later", "  assets:yen  500 JPY", "  equity", "currency JPY 0"),
   "check journal.txt", err=4)
h5("date-order-check-and-balance-unchanged", "date-order", YEAR, "balance journal.txt assets",
   L("assets:bank  -1,523.10 EUR", "assets:usd  -37.00 USD", "TOTAL  -1,523.10 EUR",
     "TOTAL  -37.00 USD"))

# ---- --begin / --end
h5("begin-inclusive", "periods", YEAR, "register journal.txt expenses:rent --begin 2026-05-14",
   L("2026-05-14 May rent | expenses:rent | 700.00 EUR | 700.00 EUR"))
h5("end-exclusive", "periods", YEAR, "balance journal.txt expenses:food --end 2026-04-01",
   L("expenses:food  45.10 EUR", "TOTAL  45.10 EUR"))
h5("begin-running-starts-at-zero", "periods", YEAR,
   "register journal.txt assets:usd --begin 2026-01-01",
   L("2026-01-20 Book | assets:usd | -12.00 USD | -12.00 USD"))
h5("begin-after-end-is-empty", "periods", YEAR,
   "balance journal.txt --begin 2026-06-01 --end 2026-02-01", "")
h5("begin-end-with-where-and-depth", "periods",
   L("2026-01-05 A", "  trip: rome", "  expenses:food:pizza  9.00 EUR", "  assets:cash",
     "2026-02-05 B", "  trip: rome", "  expenses:food:pasta  11.00 EUR", "  assets:cash",
     "2026-02-06 C", "  expenses:food:pasta  7.00 EUR", "  assets:cash"),
   "balance journal.txt --depth 2 --where trip=rome --begin 2026-02-01 expenses",
   L("expenses:food  11.00 EUR", "TOTAL  11.00 EUR"))
h5("begin-end-leap-day", "periods",
   L("2024-02-29 Leap", "  assets:cash  1.00 EUR", "  equity", "2024-03-01 Next",
     "  assets:cash  2.00 EUR", "  equity"),
   "register journal.txt assets --begin 2024-02-29 --end 2024-03-01",
   L("2024-02-29 Leap | assets:cash | 1.00 EUR | 1.00 EUR"))
h5("usage-begin-invalid-date", "usage", YEAR, "balance journal.txt --begin 2026-02-30",
   usage=True)
h5("usage-end-not-a-date", "usage", YEAR, "register journal.txt assets --end soon", usage=True)
h5("usage-begin-twice", "usage", YEAR,
   "balance journal.txt --begin 2026-01-01 --begin 2026-02-01", usage=True)
h5("usage-meta-begin", "usage", YEAR, "meta journal.txt trip --begin 2026-01-01", usage=True)

# ---- --period
h5("period-year", "periods", YEAR, "register journal.txt assets:bank --period year",
   L("2026 | -1,523.10 EUR | -1,523.10 EUR"))
h5("period-month-boundaries", "periods", YEAR, "register journal.txt expenses:food --period month",
   L("2026-03 | 45.10 EUR | 45.10 EUR", "2026-04 | 38.00 EUR | 83.10 EUR"))
h5("period-zero-change-listed", "periods",
   L("2026-01-05 In", "  assets:cash  10.00 EUR", "  equity", "2026-02-05 In", "  assets:cash  5.00 EUR",
     "  equity", "2026-02-20 Out", "  assets:cash  -5.00 EUR", "  equity"),
   "register journal.txt assets --period month",
   L("2026-01 | 10.00 EUR | 10.00 EUR", "2026-02 | 0.00 EUR | 10.00 EUR"))
h5("period-only-periods-with-postings", "periods", YEAR,
   "register journal.txt expenses:rent --period month",
   L("2026-01 | 680.00 EUR | 680.00 EUR", "2026-05 | 700.00 EUR | 1,380.00 EUR"))
h5("period-with-begin-and-where", "periods",
   L("2026-01-05 A", "  trip: rome", "  expenses:food  9.00 EUR", "  assets:cash",
     "2026-02-05 B", "  trip: rome", "  expenses:food  11.00 EUR", "  assets:cash",
     "2026-02-06 C", "  expenses:food  7.00 EUR", "  assets:cash"),
   "register journal.txt expenses --period month --where trip --begin 2026-02-01",
   L("2026-02 | 11.00 EUR | 11.00 EUR"))
h5("period-no-postings", "periods", YEAR, "register journal.txt income --period year", "")
h5("usage-period-week", "usage", YEAR, "register journal.txt assets --period week", usage=True)
h5("usage-period-on-balance", "usage", YEAR, "balance journal.txt --period month", usage=True)
h5("usage-period-twice", "usage", YEAR,
   "register journal.txt assets --period month --period year", usage=True)
