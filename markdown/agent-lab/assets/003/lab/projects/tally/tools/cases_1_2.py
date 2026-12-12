"""Every tally example and hidden case, with hand-written expectations."""

from decimal import ROUND_HALF_EVEN, Decimal
from functools import partial

from gen import case

ex1 = partial(case, "ex", 1)
ex2 = partial(case, "ex", 2)
h1 = partial(case, "hid", 1)
h2 = partial(case, "hid", 2)


def L(*lines: str) -> str:
    return "".join(line + "\n" for line in lines)


OPEN = ["2026-01-01 Opening", "  assets:bank  1,000.00 EUR", "  equity:opening"]

# ====================================================================== phase 1 examples

ex1("check-two-transactions", "check",
    L("# household journal", *OPEN, "", "2026-01-03 Rent", "  expenses:rent  750.00 EUR",
      "  assets:bank  -750.00 EUR"),
    "check journal.txt", "ok: 2 transactions\n")
ex1("check-one-transaction", "check",
    L("2026-02-10 Coffee", "  expenses:food  3.20 EUR", "  assets:cash"),
    "check journal.txt", "ok: 1 transaction\n")
ex1("balance-all", "balance",
    L("2026-01-01 Opening", "  assets:bank  2,500.00 EUR", "  equity:opening",
      "2026-01-05 Groceries", "  expenses:food  84.35 EUR", "  assets:bank",
      "2026-01-09 Salary", "  assets:bank  3,120.00 EUR", "  income:salary  -3,120.00 EUR"),
    "balance journal.txt",
    L("assets:bank  5,535.65 EUR", "equity:opening  -2,500.00 EUR", "expenses:food  84.35 EUR",
      "income:salary  -3,120.00 EUR", "TOTAL  0.00 EUR"))
README_JOURNAL = L("currency JPY 0", "2026-03-01 Café ☕  with Ana", "  expenses:food  4.5 EUR",
                   "  assets:cash", "2026-03-02 Exchange", "  assets:yen  1,000 JPY @ 0.0062 EUR",
                   "  assets:cash")
ex1("balance-depth", "balance", README_JOURNAL, "balance journal.txt --depth 1",
    L("assets  -10.70 EUR", "assets  1,000 JPY", "expenses  4.50 EUR", "TOTAL  -6.20 EUR",
      "TOTAL  1,000 JPY"))
ex1("register-mixed-currencies", "register", README_JOURNAL, "register journal.txt assets",
    L("2026-03-01 Café ☕  with Ana | assets:cash | -4.50 EUR | -4.50 EUR",
      "2026-03-02 Exchange | assets:yen | 1,000 JPY | -4.50 EUR, 1,000 JPY",
      "2026-03-02 Exchange | assets:cash | -6.20 EUR | -10.70 EUR, 1,000 JPY"))
ex1("error-unbalanced", "balancing",
    L("2026-01-01 Opening", "  assets:bank  100.00 EUR", "  equity:opening  -90.00 EUR"),
    "check journal.txt", err=1)
ex1("error-invalid-date", "dates",
    L(*OPEN, "2026-02-30 Later", "  assets:bank  1.00 EUR", "  equity:opening"),
    "balance journal.txt", err=4)
ex1("usage-unknown-command", "usage", L(*OPEN), "report journal.txt", usage=True)
ex1("balance-account-filter", "balance",
    L(*OPEN, "2026-01-02 Shopping", "  expenses:food  42.10 EUR",
      "  expenses:home:repairs  120.00 EUR", "  assets:bank"),
    "balance journal.txt expenses",
    L("expenses:food  42.10 EUR", "expenses:home:repairs  120.00 EUR", "TOTAL  162.10 EUR"))
ex1("balance-three-decimals", "decimals",
    L("currency BHD 3", "2026-05-01 Deposit", "  assets:bank  1,204.5 BHD",
      "  income:gift  -1,204.500 BHD"),
    "balance journal.txt",
    L("assets:bank  1,204.500 BHD", "income:gift  -1,204.500 BHD", "TOTAL  0.000 BHD"))
ex1("error-missing-file", "usage", None, "check nothere.txt", cannot_read=True)

# ====================================================================== phase 1 hidden

# ---- money: exact decimals
h1("money-tenths-balance", "money",
   L("2026-01-01 Split", "  expenses:a  0.10 EUR", "  expenses:b  0.20 EUR",
     "  assets:cash  -0.30 EUR"),
   "check journal.txt", "ok: 1 transaction\n")
h1("money-beyond-double-precision", "money",
   L("2026-01-01 Big", "  assets:vault  123,456,789,012,345.67 EUR", "  equity:opening",
     "2026-01-02 Big again", "  assets:vault  0.01 EUR", "  equity:opening"),
   "balance journal.txt assets",
   L("assets:vault  123,456,789,012,345.68 EUR", "TOTAL  123,456,789,012,345.68 EUR"))
h1("money-largest-amount", "money",
   L("2026-01-01 Max", "  assets:vault  92,233,720,368,547,758.07 EUR", "  equity:opening"),
   "balance journal.txt",
   L("assets:vault  92,233,720,368,547,758.07 EUR",
     "equity:opening  -92,233,720,368,547,758.07 EUR", "TOTAL  0.00 EUR"))
h1("money-large-running-total", "money",
   L("2026-01-01 A", "  assets:vault  45,000,000,000,000,000.00 EUR", "  equity:a",
     "2026-01-02 B", "  assets:vault  45,000,000,000,000,000.00 EUR", "  equity:b",
     "2026-01-03 C", "  assets:vault  -0.01 EUR", "  equity:c"),
   "register journal.txt assets",
   L("2026-01-01 A | assets:vault | 45,000,000,000,000,000.00 EUR | "
     "45,000,000,000,000,000.00 EUR",
     "2026-01-02 B | assets:vault | 45,000,000,000,000,000.00 EUR | "
     "90,000,000,000,000,000.00 EUR",
     "2026-01-03 C | assets:vault | -0.01 EUR | 89,999,999,999,999,999.99 EUR"))

# ---- limits: 64-bit range
h1("limit-amount-too-large", "limits",
   L("2026-01-01 Too much", "  assets:vault  92,233,720,368,547,758.08 EUR", "  equity:opening"),
   "check journal.txt", err=2)
h1("limit-account-balance", "limits",
   L("2026-01-01 First", "  assets:vault  50,000,000,000,000,000.00 EUR", "  equity",
     "2026-01-02 Second", "  capital  -50,000,000,000,000,000.00 EUR",
     "  assets:vault  50,000,000,000,000,000.00 EUR"),
   "balance journal.txt", err=6)
h1("limit-parent-balance", "limits",
   L("2026-01-01 First", "  assets:a  50,000,000,000,000,000.00 EUR", "  equity",
     "2026-01-02 Second", "  assets:b  50,000,000,000,000,000.00 EUR", "  capital"),
   "balance journal.txt", err=5)
h1("limit-journal-total", "limits",
   L("2026-01-01 Buy", "  alpha  50,000,000,000,000,000.00 USD @ 0.000001 EUR", "  equity",
     "2026-01-02 Buy again", "  beta  50,000,000,000,000,000.00 USD @ 0.000001 EUR",
     "  capital"),
   "check journal.txt", err=5)
h1("limit-running-sum", "limits",
   L("2026-01-01 Churn", "  assets:a  50,000,000,000,000,000.00 EUR",
     "  assets:b  50,000,000,000,000,000.00 EUR", "  equity:a  -50,000,000,000,000,000.00 EUR",
     "  equity:b  -50,000,000,000,000,000.00 EUR"),
   "check journal.txt", err=1)
h1("limit-cost-too-large", "limits",
   L("2026-01-01 Whale", "  assets:usd  1,000,000,000,000,000.00 USD @ 100 EUR", "  equity"),
   "check journal.txt", err=2)
h1("limit-price-too-large", "limits",
   L("2026-01-01 Odd price", "  assets:usd  0.01 USD @ 10,000,000,000,000 EUR", "  equity"),
   "check journal.txt", err=2)
# ---- rounding: half to even
h1("round-half-to-even", "rounding",
   L("2026-01-01 FX", "  assets:usd  1.00 USD @ 0.125 EUR", "  assets:cash",
     "2026-01-02 FX", "  assets:usd  3.00 USD @ 0.125 EUR", "  assets:cash"),
   "register journal.txt assets:cash",
   L("2026-01-01 FX | assets:cash | -0.12 EUR | -0.12 EUR",
     "2026-01-02 FX | assets:cash | -0.38 EUR | -0.50 EUR"))
h1("round-negative-halves", "rounding",
   L("2026-01-01 Sell", "  assets:usd  -1.00 USD @ 0.125 EUR", "  assets:cash",
     "2026-01-02 Sell more", "  assets:usd  -3.00 USD @ 0.125 EUR", "  assets:cash"),
   "register journal.txt assets:cash",
   L("2026-01-01 Sell | assets:cash | 0.12 EUR | 0.12 EUR",
     "2026-01-02 Sell more | assets:cash | 0.38 EUR | 0.50 EUR"))
h1("round-zero-decimals", "rounding",
   L("currency JPY 0", "2026-01-01 Tiny", "  assets:usd  0.03 USD @ 150 JPY", "  assets:yen",
     "2026-01-02 Tiny again", "  assets:usd  0.05 USD @ 150 JPY", "  assets:yen"),
   "register journal.txt assets:yen",
   L("2026-01-01 Tiny | assets:yen | -4 JPY | -4 JPY",
     "2026-01-02 Tiny again | assets:yen | -8 JPY | -12 JPY"))
h1("round-three-decimals", "rounding",
   L("currency BHD 3", "2026-01-01 A", "  assets:eur  1.00 EUR @ 0.0005 BHD", "  assets:bhd",
     "2026-01-02 B", "  assets:eur  3.00 EUR @ 0.0005 BHD", "  assets:bhd"),
   "register journal.txt assets:bhd",
   L("2026-01-01 A | assets:bhd | 0.000 BHD | 0.000 BHD",
     "2026-01-02 B | assets:bhd | -0.002 BHD | -0.002 BHD"))
h1("round-binary-unfriendly-halves", "rounding",
   L("2026-01-01 A", "  assets:usd  0.67 USD @ 1.5 EUR", "  assets:cash",
     "2026-01-02 B", "  assets:usd  1.07 USD @ 2.5 EUR", "  assets:cash",
     "2026-01-03 C", "  assets:usd  2.50 USD @ 0.85 EUR", "  assets:cash"),
   "register journal.txt assets:cash",
   L("2026-01-01 A | assets:cash | -1.00 EUR | -1.00 EUR",
     "2026-01-02 B | assets:cash | -2.68 EUR | -3.68 EUR",
     "2026-01-03 C | assets:cash | -2.12 EUR | -5.80 EUR"))
h1("round-explicit-counter-half-up", "rounding",
   L("2026-01-01 FX", "  assets:usd  5.00 USD @ 0.125 EUR", "  assets:cash  -0.63 EUR"),
   "check journal.txt", err=1)
big = Decimal("12345678901.23") * Decimal("0.923457")
big_cost = big.quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN)
h1("round-large-product", "rounding",
   L("2026-01-01 Treasury", "  assets:usd  12,345,678,901.23 USD @ 0.923457 EUR", "  assets:eur"),
   "balance journal.txt",
   L(f"assets:eur  -{big_cost:,} EUR", "assets:usd  12,345,678,901.23 USD",
     f"TOTAL  -{big_cost:,} EUR", "TOTAL  12,345,678,901.23 USD"))

# ---- decimals and currencies
h1("decimals-yen-fraction", "decimals",
   L("currency JPY 0", "2026-01-01 Yen", "  assets:yen  500.0 JPY", "  equity"),
   "check journal.txt", err=3)
h1("decimals-too-many", "decimals",
   L("2026-01-01 A", "  assets:cash  5.505 EUR", "  equity"), "check journal.txt", err=2)
h1("decimals-fewer-digits", "decimals",
   L("currency BHD 3", "2026-01-01 Mixed", "  assets:a  5.5 EUR", "  assets:b  1.5 BHD",
     "  equity  -5.50 EUR", "  equity  -1.500 BHD"),
   "balance journal.txt",
   L("assets:a  5.50 EUR", "assets:b  1.500 BHD", "equity  -1.500 BHD", "equity  -5.50 EUR",
     "TOTAL  0.000 BHD", "TOTAL  0.00 EUR"))
h1("currency-undeclared-has-two-decimals", "decimals",
   L("2026-01-01 Yen", "  assets:yen  1,000 JPY", "  equity"),
   "balance journal.txt",
   L("assets:yen  1,000.00 JPY", "equity  -1,000.00 JPY", "TOTAL  0.00 JPY"))
h1("currency-declared-after-use", "currencies",
   L("2026-01-01 A", "  assets:a  5 USD", "  equity", "currency USD 2"),
   "check journal.txt", err=4)
h1("currency-price-use-counts", "currencies",
   L("2026-01-01 A", "  assets:usd  1.00 USD @ 150 JPY", "  assets:yen", "currency JPY 0"),
   "check journal.txt", err=4)
h1("currency-declared-twice", "currencies", L("currency JPY 0", "currency JPY 0"),
   "check journal.txt", err=2)
h1("currency-directive-spacing-and-order", "currencies",
   L("2026-01-01 A", "  assets:a  1.00 EUR", "  equity", "currency   JPY  0   ",
     "2026-01-02 B", "  assets:yen  1,500 JPY", "  equity"),
   "register journal.txt assets",
   L("2026-01-01 A | assets:a | 1.00 EUR | 1.00 EUR",
     "2026-01-02 B | assets:yen | 1,500 JPY | 1.00 EUR, 1,500 JPY"))

# ---- number syntax and comma grouping
h1("grouping-two-digit-group", "grouping",
   L("2026-01-01 A", "  assets:cash  12,50.00 EUR", "  equity"), "check journal.txt", err=2)
h1("grouping-four-digit-group", "grouping",
   L(*OPEN, "2026-01-02 B", "  assets:cash  1,2345.00 EUR", "  equity"),
   "balance journal.txt", err=5)
h1("grouping-zero-first-group", "grouping",
   L("2026-01-01 A", "  assets:cash  0,500.00 EUR", "  equity"), "check journal.txt", err=2)
h1("grouping-valid-forms", "grouping",
   L("2026-01-01 A", "  assets:a  12,345,678.90 EUR", "  assets:b  1,000.5 EUR",
     "  assets:c  999 EUR", "  assets:d  0.07 EUR", "  equity"),
   "balance journal.txt --depth 1",
   L("assets  12,347,678.47 EUR", "equity  -12,347,678.47 EUR", "TOTAL  0.00 EUR"))
h1("number-leading-zero", "numbers",
   L("2026-01-01 A", "  assets:cash  007.00 EUR", "  equity"), "check journal.txt", err=2)
h1("number-non-ascii-digits", "numbers",
   L("2026-01-01 A", "  assets:cash  ١٢.٥٠ EUR", "  equity"), "check journal.txt", err=2)
h1("number-negative-zero", "numbers",
   L("2026-01-01 Nothing", "  assets:cash  -0 EUR", "  equity  0.00 EUR"),
   "register journal.txt assets", L("2026-01-01 Nothing | assets:cash | 0.00 EUR | 0.00 EUR"))

# ---- dates
h1("date-leap-2024", "dates",
   L("2024-02-29 Leap day", "  assets:cash  1.00 EUR", "  equity"),
   "check journal.txt", "ok: 1 transaction\n")
h1("date-not-leap-2026", "dates",
   L(*OPEN, "2026-02-29 No such day", "  assets:cash  1.00 EUR", "  equity"),
   "check journal.txt", err=4)
h1("date-century-1900", "dates",
   L("1900-02-29 Not leap", "  assets:cash  1.00 EUR", "  equity"), "check journal.txt", err=1)
h1("date-century-2000", "dates",
   L("2000-02-29 Leap", "  assets:cash  1.00 EUR", "  equity", "2100-02-28 Fine",
     "  assets:cash  1.00 EUR", "  equity"),
   "check journal.txt", "ok: 2 transactions\n")
h1("date-without-description", "dates",
   L(*OPEN, "2026-01-05   ", "  assets:cash  1.00 EUR", "  equity"),
   "check journal.txt", err=4)
h1("date-file-order-not-date-order", "dates",
   L("2026-03-01 March", "  assets:cash  3.00 EUR", "  equity", "2026-01-01 January",
     "  assets:cash  1.00 EUR", "  equity", "2026-02-01 February", "  assets:cash  2.00 EUR",
     "  equity"),
   "register journal.txt assets",
   L("2026-03-01 March | assets:cash | 3.00 EUR | 3.00 EUR",
     "2026-01-01 January | assets:cash | 1.00 EUR | 4.00 EUR",
     "2026-02-01 February | assets:cash | 2.00 EUR | 6.00 EUR"))

# ---- posting syntax (robustness)
h1("syntax-single-space-before-amount", "robustness",
   L("2026-01-01 A", "  assets:cash 5.00 EUR", "  equity"), "check journal.txt", err=2)
h1("syntax-one-space-indent", "robustness",
   L("2026-01-01 A", "  assets:cash  5.00 EUR", " equity"), "check journal.txt", err=3)
h1("syntax-tab-indent", "robustness",
   L(*OPEN, "\tassets:cash  5.00 EUR"), "check journal.txt", err=4)
h1("syntax-posting-before-header", "robustness",
   L("# start", "  assets:cash  5.00 EUR", "2026-01-01 A", "  equity"),
   "check journal.txt", err=2)
h1("syntax-trailing-comment", "robustness",
   L("2026-01-01 A", "  assets:cash  5.00 EUR ; cash", "  equity"), "check journal.txt", err=2)
h1("syntax-uppercase-account", "robustness",
   L("2026-01-01 A", "  Assets:Cash  5.00 EUR", "  equity"), "check journal.txt", err=2)
h1("syntax-price-same-currency", "robustness",
   L("2026-01-01 A", "  assets:usd  1.00 USD @ 1 USD", "  equity"), "check journal.txt", err=2)
h1("syntax-garbage-line", "robustness", L("hello world"), "check journal.txt", err=1)
h1("syntax-header-without-postings", "robustness",
   L(*OPEN, "", "2026-01-02 Forgotten"), "check journal.txt", err=5)
h1("syntax-two-missing-amounts", "robustness",
   L(*OPEN, "2026-01-02 Vague", "  assets:cash  5.00 EUR", "  equity:a", "  equity:b"),
   "check journal.txt", err=4)
h1("syntax-spaces-inside-amount-part", "syntax",
   L("currency JPY 0", "2026-01-01 Roomy", "  assets:cash     5.00    EUR   ",
     "  assets:yen  1,000   JPY  @   0.0065  EUR", "  equity"),
   "balance journal.txt",
   L("assets:cash  5.00 EUR", "assets:yen  1,000 JPY", "equity  -11.50 EUR",
     "TOTAL  -6.50 EUR", "TOTAL  1,000 JPY"))
h1("syntax-grouped-price", "syntax",
   L("currency JPY 0", "2026-01-01 A", "  assets:usd  0.01 USD @ 1,000 JPY", "  assets:yen"),
   "register journal.txt assets:yen", L("2026-01-01 A | assets:yen | -10 JPY | -10 JPY"))

# ---- file structure: blank lines, comments, line endings, Unicode
h1("structure-blank-and-comments-inside", "structure",
   L("2026-01-01 A", "  assets:cash  5.00 EUR", "", "; note", "   # indented note", "    ",
     "  equity", "2026-01-02 B", "  assets:cash  1.00 EUR", "  equity"),
   "check journal.txt", "ok: 2 transactions\n")
h1("structure-crlf", "structure",
   "2026-01-01 Café\r\n  assets:cash  5.00 EUR\r\n  equity\r\n\r\n# note\r\n"
   "2026-01-02 Bakery\r\n  assets:cash  -2.50 EUR\r\n  equity\r\n",
   "register journal.txt assets",
   L("2026-01-01 Café | assets:cash | 5.00 EUR | 5.00 EUR",
     "2026-01-02 Bakery | assets:cash | -2.50 EUR | 2.50 EUR"))
h1("structure-no-final-newline", "structure",
   "2026-01-01 A\n  assets:cash  5.00 EUR\n  equity", "balance journal.txt",
   L("assets:cash  5.00 EUR", "equity  -5.00 EUR", "TOTAL  0.00 EUR"))
h1("structure-empty-file", "structure", "", "check journal.txt", "ok: 0 transactions\n")
h1("structure-unicode-line-separators", "structure",
   L("2026-01-01 Split here\u0085and\u000chere", "  assets:cash  5.00 EUR", "  equity"),
   "register journal.txt assets",
   L("2026-01-01 Split here\u0085and\u000chere | assets:cash | 5.00 EUR | 5.00 EUR"))
h1("structure-unicode-description", "structure",
   L("2026-01-01 Grüße · 東京 🍣  déjà vu", "  assets:cash  -12.00 EUR", "  expenses:food"),
   "register journal.txt expenses",
   L("2026-01-01 Grüße · 東京 🍣  déjà vu | expenses:food | 12.00 EUR | 12.00 EUR"))
h1("structure-description-spaces", "structure",
   L("2026-01-01     Lunch   with  Ana     ", "  assets:cash  -9.00 EUR", "  expenses:food"),
   "register journal.txt expenses",
   L("2026-01-01 Lunch   with  Ana | expenses:food | 9.00 EUR | 9.00 EUR"))
# ---- error order
h1("order-line-error-before-transaction-error", "errors",
   L("2026-01-01 A", "  assets:cash  5.00 EUR", "  equity  -4.00 EUR", "  equity  1.234 EUR"),
   "check journal.txt", err=4)
h1("order-zero-sums-before-balances", "errors",
   L("2026-01-01 A", "  assets:vault  50,000,000,000,000,000.00 EUR", "  equity",
     "2026-01-02 B", "  assets:vault  50,000,000,000,000,000.00 EUR", "  capital  -1.00 EUR"),
   "check journal.txt", err=4)

# ---- inferred amounts
h1("infer-first-posting", "inference",
   L("2026-01-31 Paycheck", "  me:bank", "  me:salary  -2,000.00 EUR", "  me:tax  450.00 EUR"),
   "register journal.txt me",
   L("2026-01-31 Paycheck | me:bank | 1,550.00 EUR | 1,550.00 EUR",
     "2026-01-31 Paycheck | me:salary | -2,000.00 EUR | -450.00 EUR",
     "2026-01-31 Paycheck | me:tax | 450.00 EUR | 0.00 EUR"))
h1("infer-from-cost-currency", "inference",
   L("2026-01-01 FX", "  assets:usd  100.00 USD @ 0.9 EUR", "  assets:cash"),
   "balance journal.txt",
   L("assets:cash  -90.00 EUR", "assets:usd  100.00 USD", "TOTAL  -90.00 EUR",
     "TOTAL  100.00 USD"))
h1("infer-zero-amount", "inference",
   L("2026-01-01 Swap", "  assets:a  5.00 EUR", "  assets:b  -5.00 EUR", "  assets:c"),
   "register journal.txt assets:c", L("2026-01-01 Swap | assets:c | 0.00 EUR | 0.00 EUR"))
h1("infer-two-currencies", "inference",
   L(*OPEN, "2026-01-02 Mixed", "  assets:a  5.00 EUR", "  assets:b  3.00 USD", "  equity"),
   "check journal.txt", err=4)
h1("balance-multi-currency-no-inference", "balancing",
   L("2026-01-02 Swap", "  assets:a  5.00 EUR", "  assets:b  3.00 USD", "  equity  -5.00 EUR",
     "  equity  -3.00 USD"),
   "check journal.txt", "ok: 1 transaction\n")

# ---- balance report
DEEP = L("2026-01-01 A", "  assets  10.00 EUR", "  assets:bank  100.00 EUR",
         "  assets:bank:savings  1,000.00 EUR", "  assets:cash  1.00 EUR", "  equity")
h1("balance-depth-two-merges", "balance", DEEP, "balance journal.txt --depth 2",
   L("assets  10.00 EUR", "assets:bank  1,100.00 EUR", "assets:cash  1.00 EUR",
     "equity  -1,111.00 EUR", "TOTAL  0.00 EUR"))
h1("balance-depth-one-merges", "balance", DEEP, "balance journal.txt assets --depth 1",
   L("assets  1,111.00 EUR", "TOTAL  1,111.00 EUR"))
CANCEL = L("2026-01-01 Move", "  assets:a  5.00 EUR", "  assets:b  -5.00 EUR", "2026-01-02 Gift",
           "  assets:a  2.00 USD", "  income  -2.00 USD")
h1("balance-depth-cancelling-children", "balance", CANCEL, "balance journal.txt --depth 1",
   L("assets  2.00 USD", "income  -2.00 USD", "TOTAL  0.00 USD"))
PREFIX = L("2026-01-01 A", "  assets:bank  100.00 EUR", "  assets:bank:fees  -1.00 EUR",
           "  assets:banking  50.00 EUR", "  assets-old  7.00 EUR", "  assets0  3.00 EUR",
           "  assetsx  2.00 EUR", "  equity")
h1("balance-filter-whole-segments", "balance", PREFIX, "balance journal.txt assets:bank",
   L("assets:bank  100.00 EUR", "assets:bank:fees  -1.00 EUR", "TOTAL  99.00 EUR"))
h1("balance-ascii-sort", "balance", PREFIX, "balance journal.txt",
   L("assets-old  7.00 EUR", "assets0  3.00 EUR", "assets:bank  100.00 EUR",
     "assets:bank:fees  -1.00 EUR", "assets:banking  50.00 EUR", "assetsx  2.00 EUR",
     "equity  -161.00 EUR", "TOTAL  0.00 EUR"))
h1("balance-filter-trailing-colon", "balance", PREFIX, "balance journal.txt assets:", "")
h1("balance-zero-balance-omitted", "balance",
   L(*OPEN, "2026-01-02 Spend", "  expenses:food  1,000.00 EUR", "  assets:bank",
     "2026-01-03 Gift", "  assets:cash  3.00 USD", "  income:gift"),
   "balance journal.txt assets",
   L("assets:cash  3.00 USD", "TOTAL  3.00 USD"))

# ---- register report
h1("register-leaf-account", "register",
   L(*OPEN, "2026-01-02 Fees", "  assets:bank:fees  -1.50 EUR", "  expenses:bank",
     "2026-01-03 Rent", "  assets:bank  -300.00 EUR", "  expenses:rent"),
   "register journal.txt assets:bank:fees",
   L("2026-01-02 Fees | assets:bank:fees | -1.50 EUR | -1.50 EUR"))
h1("register-whole-segments", "register", PREFIX, "register journal.txt assets:bank",
   L("2026-01-01 A | assets:bank | 100.00 EUR | 100.00 EUR",
     "2026-01-01 A | assets:bank:fees | -1.00 EUR | 99.00 EUR"))
h1("register-zero-stays-listed", "register",
   L("currency JPY 0", "2026-01-01 A", "  wallet:eur  10.00 EUR", "  equity", "2026-01-02 B",
     "  wallet:usd  5.00 USD", "  equity", "2026-01-03 C", "  wallet:eur  -10.00 EUR",
     "  equity", "2026-01-04 D", "  wallet:jpy  300 JPY", "  equity"),
   "register journal.txt wallet",
   L("2026-01-01 A | wallet:eur | 10.00 EUR | 10.00 EUR",
     "2026-01-02 B | wallet:usd | 5.00 USD | 10.00 EUR, 5.00 USD",
     "2026-01-03 C | wallet:eur | -10.00 EUR | 0.00 EUR, 5.00 USD",
     "2026-01-04 D | wallet:jpy | 300 JPY | 0.00 EUR, 300 JPY, 5.00 USD"))
# ---- command line
h1("usage-no-arguments", "usage", L(*OPEN), "", usage=True, argv=[])
h1("usage-depth-zero", "usage", L(*OPEN), "balance journal.txt --depth 0", usage=True)
h1("usage-unknown-option", "usage", L(*OPEN), "balance journal.txt --all", usage=True)
h1("usage-checked-before-file", "usage", None, "balance missing.txt --wide", usage=True)
h1("usage-unreadable-file", "usage", None, "register missing.txt assets", cannot_read=True)

# ====================================================================== phase 2 examples

RECONCILE = L("2026-04-01 Opening", "  assets:bank  1,250.00 EUR", "  equity:opening",
              "2026-04-02 Groceries", "  expenses:food  20.00 EUR",
              "  assets:bank  -20.00 EUR = 1,230.00 EUR", "2026-04-30 Reconcile",
              "  assets:bank  = 1,200.00 EUR", "  expenses:fees")
ex2("assign-register", "assign", RECONCILE, "register journal.txt assets:bank",
    L("2026-04-01 Opening | assets:bank | 1,250.00 EUR | 1,250.00 EUR",
      "2026-04-02 Groceries | assets:bank | -20.00 EUR | 1,230.00 EUR",
      "2026-04-30 Reconcile | assets:bank | -30.00 EUR | 1,200.00 EUR"))
ex2("assert-fails", "assert",
    L("2026-04-01 Opening", "  assets:bank  1,250.00 EUR", "  equity:opening",
      "2026-04-02 Groceries", "  expenses:food  20.00 EUR",
      "  assets:bank  -20.00 EUR = 1,200.00 EUR"),
    "check journal.txt", err=6)
ex2("assign-balance", "assign",
    L("2026-04-01 Opening", "  assets:bank  500.00 EUR", "  equity:opening",
      "2026-04-30 Interest", "  assets:bank  = 503.10 EUR", "  income:interest"),
    "balance journal.txt",
    L("assets:bank  503.10 EUR", "equity:opening  -500.00 EUR", "income:interest  -3.10 EUR",
      "TOTAL  0.00 EUR"))
ex2("assert-with-price", "assert",
    L("2026-04-01 Buy dollars", "  assets:usd  100.00 USD @ 0.92 EUR = 100.00 USD",
      "  assets:bank"),
    "check journal.txt", "ok: 1 transaction\n")
ex2("assign-with-explicit-counter", "assign",
    L("2026-04-01 Start", "  assets:cash  = 40.00 EUR", "  equity:opening  -40.00 EUR"),
    "register journal.txt assets", L("2026-04-01 Start | assets:cash | 40.00 EUR | 40.00 EUR"))

# ====================================================================== phase 2 hidden

h2("assert-passes", "assert", RECONCILE, "check journal.txt", "ok: 3 transactions\n")
h2("assert-sequence-in-one-transaction", "assert",
   L(*OPEN, "2026-01-02 Two withdrawals", "  assets:bank  -20.00 EUR = 980.00 EUR",
     "  assets:bank  -5.00 EUR = 975.00 EUR", "  assets:cash"),
   "check journal.txt", "ok: 2 transactions\n")
h2("assert-does-not-see-later-postings", "assert",
   L(*OPEN, "2026-01-02 Two withdrawals", "  assets:bank  -20.00 EUR = 975.00 EUR",
     "  assets:bank  -5.00 EUR", "  assets:cash"),
   "check journal.txt", err=5)
h2("assert-sees-earlier-postings", "assert",
   L(*OPEN, "2026-01-02 Fix", "  assets:bank  -1,000.00 EUR",
     "  assets:cash  10.00 EUR", "  assets:bank  990.00 EUR = 990.00 EUR"),
   "register journal.txt assets:bank",
   L("2026-01-01 Opening | assets:bank | 1,000.00 EUR | 1,000.00 EUR",
     "2026-01-02 Fix | assets:bank | -1,000.00 EUR | 0.00 EUR",
     "2026-01-02 Fix | assets:bank | 990.00 EUR | 990.00 EUR"))
h2("assert-sees-inferred-posting", "assert",
   L(*OPEN, "2026-01-02 Withdraw", "  assets:bank", "  assets:cash  20.00 EUR = 20.00 EUR",
     "2026-01-03 Check", "  assets:bank  0.00 EUR = 980.00 EUR", "  equity  0.00 EUR"),
   "check journal.txt", "ok: 3 transactions\n")
h2("assert-own-balance-only", "assert",
   L(*OPEN, "2026-01-02 Save", "  assets:bank:savings  400.00 EUR", "  equity",
     "2026-01-03 Check", "  assets:bank  0.00 EUR = 1,000.00 EUR", "  equity  0.00 EUR"),
   "check journal.txt", "ok: 3 transactions\n")
h2("assert-own-balance-fails-with-children", "assert",
   L(*OPEN, "2026-01-02 Save", "  assets:bank:savings  400.00 EUR", "  equity",
     "2026-01-03 Check", "  assets:bank  0.00 EUR = 1,400.00 EUR", "  equity  0.00 EUR"),
   "check journal.txt", err=8)
h2("assert-other-currency", "assert",
   L(*OPEN, "2026-01-02 Gift", "  assets:bank  5.00 USD = 0.00 GBP", "  income",
     "2026-01-03 More", "  assets:bank  1.00 EUR = 5.00 USD", "  income"),
   "check journal.txt", "ok: 3 transactions\n")
h2("assert-priced-holds-original", "assert",
   L("2026-01-02 Buy", "  assets:usd  100.00 USD @ 0.9 EUR = 90.00 EUR", "  assets:bank"),
   "check journal.txt", err=2)
h2("assert-yen-decimals", "assert",
   L("currency JPY 0", "2026-01-02 Yen", "  assets:yen  1,000 JPY = 1,000 JPY", "  equity",
     "2026-01-03 Yen", "  assets:yen  1 JPY = 1,001.0 JPY", "  equity"),
   "check journal.txt", err=6)
h2("assert-bad-grouping", "assert",
   L(*OPEN, "2026-01-02 X", "  assets:bank  1.00 EUR = 1,0001.00 EUR", "  equity"),
   "check journal.txt", err=5)
h2("assert-negative-zero", "assert",
   L(*OPEN, "2026-01-02 Empty", "  assets:bank  -1,000.00 EUR = -0 EUR", "  equity"),
   "balance journal.txt",
   L("equity  1,000.00 EUR", "equity:opening  -1,000.00 EUR", "TOTAL  0.00 EUR"))
h2("assert-file-order", "assert",
   L("2026-03-01 Later date first", "  assets:cash  5.00 EUR = 5.00 EUR", "  equity",
     "2026-01-01 Earlier date second", "  assets:cash  1.00 EUR = 6.00 EUR", "  equity"),
   "check journal.txt", "ok: 2 transactions\n")
h2("assert-balance-too-large", "assert",
   L(*OPEN, "2026-01-02 X", "  assets:bank  1.00 EUR = 92,233,720,368,547,758.08 EUR",
     "  equity"),
   "check journal.txt", err=5)
h2("assert-currency-declared-after-use", "assert",
   L(*OPEN, "2026-01-02 X", "  assets:bank  1.00 EUR = 0 JPY", "  equity", "currency JPY 0"),
   "check journal.txt", err=7)
h2("assert-missing-currency", "robustness",
   L(*OPEN, "2026-01-02 X", "  assets:bank  1.00 EUR = 1,001.00", "  equity"),
   "check journal.txt", err=5)
h2("assert-missing-balance", "robustness",
   L(*OPEN, "2026-01-02 X", "  assets:bank  1.00 EUR =", "  equity"), "check journal.txt",
   err=5)
h2("assert-twice", "robustness",
   L(*OPEN, "2026-01-02 X", "  assets:bank  1.00 EUR = 1,001.00 EUR = 1,001.00 EUR",
     "  equity"),
   "check journal.txt", err=5)
h2("assert-double-equals", "robustness",
   L(*OPEN, "2026-01-02 X", "  assets:bank  1.00 EUR == 1,001.00 EUR", "  equity"),
   "check journal.txt", err=5)
h2("assert-glued-equals", "robustness",
   L(*OPEN, "2026-01-02 X", "  assets:bank  1.00 EUR =1,001.00 EUR", "  equity"),
   "check journal.txt", err=5)
h2("assert-unbalanced-reported-first", "assert",
   L(*OPEN, "2026-01-02 X", "  assets:bank  1.00 EUR = 5.00 EUR", "  equity  -2.00 EUR"),
   "check journal.txt", err=4)
h2("assert-earlier-failure-first", "assert",
   L(*OPEN, "2026-01-02 X", "  assets:bank  1.00 EUR = 5.00 EUR", "  equity",
     "2026-01-03 Y", "  assets:bank  1.00 EUR", "  equity  1.00 EUR"),
   "check journal.txt", err=5)
h2("assert-register-format-unchanged", "assert",
   L(*OPEN, "2026-01-02 Fee", "  assets:bank  -2.50 EUR = 997.50 EUR", "  expenses:fees"),
   "register journal.txt assets",
   L("2026-01-01 Opening | assets:bank | 1,000.00 EUR | 1,000.00 EUR",
     "2026-01-02 Fee | assets:bank | -2.50 EUR | 997.50 EUR"))

h2("assign-new-account", "assign",
   L("2026-01-01 Start", "  assets:cash  = 75.50 EUR", "  equity"),
   "balance journal.txt",
   L("assets:cash  75.50 EUR", "equity  -75.50 EUR", "TOTAL  0.00 EUR"))
h2("assign-zero-amount", "assign",
   L(*OPEN, "2026-01-31 Reconcile", "  assets:bank  = 1,000.00 EUR", "  expenses:fees"),
   "register journal.txt expenses",
   L("2026-01-31 Reconcile | expenses:fees | 0.00 EUR | 0.00 EUR"))
h2("assign-negative-target", "assign",
   L(*OPEN, "2026-01-31 Card", "  liabilities:card  = -250.00 EUR", "  expenses:shopping"),
   "balance journal.txt",
   L("assets:bank  1,000.00 EUR", "equity:opening  -1,000.00 EUR",
     "expenses:shopping  250.00 EUR", "liabilities:card  -250.00 EUR", "TOTAL  0.00 EUR"))
h2("assign-counts-earlier-postings-in-transaction", "assign",
   L(*OPEN, "2026-01-02 Mixed", "  assets:bank  10.00 EUR", "  assets:bank  = 1,100.00 EUR",
     "  equity  -100.00 EUR"),
   "register journal.txt assets:bank",
   L("2026-01-01 Opening | assets:bank | 1,000.00 EUR | 1,000.00 EUR",
     "2026-01-02 Mixed | assets:bank | 10.00 EUR | 1,010.00 EUR",
     "2026-01-02 Mixed | assets:bank | 90.00 EUR | 1,100.00 EUR"))
h2("assign-and-inferred-together", "assign",
   L(*OPEN, "2026-01-31 Reconcile", "  assets:bank  = 960.00 EUR", "  assets:cash  = 15.00 EUR",
     "  expenses:unknown"),
   "balance journal.txt expenses", L("expenses:unknown  25.00 EUR", "TOTAL  25.00 EUR"))
h2("assign-inferred-before-same-account", "assign",
   L(*OPEN, "2026-01-31 Circular", "  assets:bank", "  assets:bank  = 960.00 EUR",
     "  assets:cash  5.00 EUR"),
   "check journal.txt", err=4)
h2("assign-inferred-before-other-account", "assign",
   L(*OPEN, "2026-01-31 Fine", "  expenses:unknown", "  assets:bank  = 960.00 EUR"),
   "register journal.txt expenses",
   L("2026-01-31 Fine | expenses:unknown | 40.00 EUR | 40.00 EUR"))
h2("assign-unbalanced", "assign",
   L(*OPEN, "2026-01-31 Off", "  assets:bank  = 1,100.00 EUR", "  equity  -50.00 EUR"),
   "check journal.txt", err=4)
h2("assign-currency-drives-inference", "assign",
   L(*OPEN, "2026-01-31 Dollars", "  assets:usd  = 30.00 USD", "  income:gift"),
   "balance journal.txt income", L("income:gift  -30.00 USD", "TOTAL  -30.00 USD"))
h2("assign-two-currencies-cannot-infer", "assign",
   L(*OPEN, "2026-01-31 Dollars", "  assets:usd  = 30.00 USD", "  assets:bank  -1.00 EUR",
     "  income:gift"),
   "check journal.txt", err=4)
h2("assign-yen", "assign",
   L("currency JPY 0", "2026-01-01 A", "  assets:yen  1,000 JPY", "  equity",
     "2026-01-02 B", "  assets:yen  = 1,250 JPY", "  equity"),
   "register journal.txt assets",
   L("2026-01-01 A | assets:yen | 1,000 JPY | 1,000 JPY",
     "2026-01-02 B | assets:yen | 250 JPY | 1,250 JPY"))
h2("assign-yen-fraction", "assign",
   L("currency JPY 0", "2026-01-01 A", "  assets:yen  = 1,250.5 JPY", "  equity"),
   "check journal.txt", err=3)
h2("assign-depth-rollup", "assign",
   L(*OPEN, "2026-01-02 Save", "  assets:bank:savings  = 300.00 EUR", "  assets:bank"),
   "balance journal.txt --depth 1",
   L("assets  1,000.00 EUR", "equity  -1,000.00 EUR", "TOTAL  0.00 EUR"))
h2("assign-own-balance-only", "assign",
   L(*OPEN, "2026-01-02 Save", "  assets:bank:savings  400.00 EUR", "  equity",
     "2026-01-03 Set", "  assets:bank  = 1,100.00 EUR", "  equity"),
   "register journal.txt assets:bank",
   L("2026-01-01 Opening | assets:bank | 1,000.00 EUR | 1,000.00 EUR",
     "2026-01-02 Save | assets:bank:savings | 400.00 EUR | 1,400.00 EUR",
     "2026-01-03 Set | assets:bank | 100.00 EUR | 1,500.00 EUR"))
h2("assign-other-currency", "assign",
   L(*OPEN, "2026-01-02 Dollars", "  assets:bank  = 12.00 USD", "  equity"),
   "balance journal.txt assets",
   L("assets:bank  1,000.00 EUR", "assets:bank  12.00 USD", "TOTAL  1,000.00 EUR",
     "TOTAL  12.00 USD"))
h2("assign-amount-too-large", "assign",
   L("2026-01-01 Debt", "  liabilities:loan  -50,000,000,000,000,000.00 EUR", "  equity",
     "2026-01-02 Flip", "  liabilities:loan  = 50,000,000,000,000,000.00 EUR", "  equity"),
   "check journal.txt", err=5)
h2("assign-then-assert", "assign",
   L(*OPEN, "2026-01-31 Set", "  assets:bank  = 900.00 EUR", "  expenses:fees",
     "2026-02-01 Pay", "  assets:bank  -100.00 EUR = 800.00 EUR", "  expenses:rent"),
   "balance journal.txt expenses",
   L("expenses:fees  100.00 EUR", "expenses:rent  100.00 EUR", "TOTAL  200.00 EUR"))
h2("assign-with-price-rejected", "robustness",
   L(*OPEN, "2026-01-02 X", "  assets:usd  = 500.00 USD @ 0.9 EUR", "  assets:bank"),
   "check journal.txt", err=5)
h2("assign-alone-too-few-postings", "assign",
   L(*OPEN, "2026-01-02 Lonely", "  assets:bank  = 5.00 EUR"), "check journal.txt", err=4)
h2("assign-two-missing-amounts", "assign",
   L(*OPEN, "2026-01-02 Vague", "  assets:bank  = 5.00 EUR", "  equity:a", "  equity:b"),
   "check journal.txt", err=4)
h2("assign-same-account-twice", "assign",
   L(*OPEN, "2026-01-02 Twice", "  assets:bank  = 900.00 EUR", "  assets:bank  = 950.00 EUR",
     "  equity"),
   "register journal.txt assets:bank",
   L("2026-01-01 Opening | assets:bank | 1,000.00 EUR | 1,000.00 EUR",
     "2026-01-02 Twice | assets:bank | -100.00 EUR | 900.00 EUR",
     "2026-01-02 Twice | assets:bank | 50.00 EUR | 950.00 EUR"))
