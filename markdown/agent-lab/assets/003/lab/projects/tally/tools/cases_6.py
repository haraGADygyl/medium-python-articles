"""Phase 6: lots ({COST CODE}), sales with prices, the lots and gains commands."""

from functools import partial

from gen import case

ex6 = partial(case, "ex", 6)
h6 = partial(case, "hid", 6)


def L(*lines: str) -> str:
    return "".join(line + "\n" for line in lines)


BUY = ["2026-07-01 Buy", "  assets:broker  10 ACM {150.00 EUR}", "  assets:bank"]
README = L("currency ACM 0", *BUY, "2026-08-01 Sell",
           "  assets:broker  -4 ACM {150.00 EUR} @ 170.00 EUR", "  assets:bank  680.00 EUR",
           "  income:gains")

# ====================================================================== examples
ex6("lots-balance", "lots", README, "balance journal.txt",
    L("assets:bank  -820.00 EUR", "assets:broker  6 ACM", "income:gains  -80.00 EUR",
      "TOTAL  6 ACM", "TOTAL  -900.00 EUR"))
ex6("lots-command", "lots", README, "lots journal.txt", L("assets:broker  6 ACM {150.00 EUR}"))
ex6("gains-command", "gains", README, "gains journal.txt",
    L("2026-08-01 Sell | assets:broker | -4 ACM | basis 600.00 EUR | proceeds 680.00 EUR"
      " | gain 80.00 EUR"))
ex6("lot-oversold", "lots",
    L("currency ACM 0", *BUY, "2026-08-01 Sell", "  assets:broker  -11 ACM {150.00 EUR}",
      "  assets:bank"),
    "check journal.txt", err=6)
ex6("lot-price-on-purchase", "lots",
    L("currency ACM 0", "2026-07-01 Buy", "  assets:broker  10 ACM {150.00 EUR} @ 155.00 EUR",
      "  assets:bank"),
    "check journal.txt", err=3)

# ====================================================================== hidden
h6("lot-weight-half-even", "lots",
   L("currency ACM 0", "2026-07-01 Buy", "  assets:broker  3 ACM {0.125 EUR}", "  assets:bank",
     "2026-07-02 Buy", "  assets:broker  1 ACM {0.125 EUR}", "  assets:bank"),
   "register journal.txt assets:bank",
   L("2026-07-01 Buy | assets:bank | -0.38 EUR | -0.38 EUR",
     "2026-07-02 Buy | assets:bank | -0.12 EUR | -0.50 EUR"))
h6("lot-sale-balances-at-basis", "lots",
   L("currency ACM 0", *BUY, "2026-08-01 Sell", "  assets:broker  -4 ACM {150.00 EUR} @ 170.00 EUR",
     "  assets:bank  680.00 EUR"),
   "check journal.txt", err=5)
h6("lot-sale-inferred-cash-is-basis", "lots",
   L("currency ACM 0", *BUY, "2026-08-01 Sell", "  assets:broker  -4 ACM {150.00 EUR} @ 170.00 EUR",
     "  assets:bank"),
   "register journal.txt assets:bank",
   L("2026-07-01 Buy | assets:bank | -1,500.00 EUR | -1,500.00 EUR",
     "2026-08-01 Sell | assets:bank | 600.00 EUR | -900.00 EUR"))
h6("lot-sell-everything", "lots",
   L("currency ACM 0", *BUY, "2026-08-01 Sell", "  assets:broker  -10 ACM {150.00 EUR}",
     "  assets:bank"),
   "lots journal.txt", "")
h6("lot-cost-compared-by-value", "lots",
   L("currency ACM 0", "2026-07-01 Buy", "  assets:broker  10 ACM {150 EUR}", "  assets:bank",
     "2026-08-01 Sell", "  assets:broker  -3 ACM {150.000 EUR}", "  assets:bank"),
   "lots journal.txt", L("assets:broker  7 ACM {150.00 EUR}"))
h6("lot-belongs-to-account", "lots",
   L("currency ACM 0", *BUY, "2026-08-01 Sell", "  assets:broker2  -1 ACM {150.00 EUR}",
     "  assets:bank"),
   "check journal.txt", err=6)
h6("lot-belongs-to-cost", "lots",
   L("currency ACM 0", *BUY, "2026-07-02 Buy more", "  assets:broker  5 ACM {160.00 EUR}",
     "  assets:bank", "2026-08-01 Sell", "  assets:broker  -6 ACM {160.00 EUR}", "  assets:bank"),
   "check journal.txt", err=9)
h6("lot-sell-from-second-lot", "lots",
   L("currency ACM 0", *BUY, "2026-07-02 Buy more", "  assets:broker  5 ACM {160.00 EUR}",
     "  assets:bank", "2026-08-01 Sell", "  assets:broker  -5 ACM {160.00 EUR}", "  assets:bank"),
   "lots journal.txt", L("assets:broker  10 ACM {150.00 EUR}"))
h6("lot-belongs-to-cost-currency", "lots",
   L("currency ACM 0", *BUY, "2026-08-01 Sell", "  assets:broker  -1 ACM {150.00 USD}",
     "  assets:usd"),
   "check journal.txt", err=6)
h6("lot-plain-postings-leave-lots-alone", "lots",
   L("currency ACM 0", *BUY, "2026-07-05 Transfer", "  assets:broker  -10 ACM",
     "  assets:other  10 ACM", "2026-08-01 Sell", "  assets:broker  -4 ACM {150.00 EUR}",
     "  assets:bank"),
   "balance journal.txt assets",
   L("assets:bank  -900.00 EUR", "assets:broker  -4 ACM", "assets:other  10 ACM",
     "TOTAL  6 ACM", "TOTAL  -900.00 EUR"))
h6("lot-plain-postings-leave-lots-alone-report", "lots",
   L("currency ACM 0", *BUY, "2026-07-05 Transfer", "  assets:broker  -10 ACM",
     "  assets:other  10 ACM"),
   "lots journal.txt", L("assets:broker  10 ACM {150.00 EUR}"))
h6("lot-plain-price-keeps-old-meaning", "lots",
   L("currency ACM 0", *BUY, "2026-07-05 Sell plainly", "  assets:broker  -2 ACM @ 170 EUR",
     "  assets:bank"),
   "lots journal.txt", L("assets:broker  10 ACM {150.00 EUR}"))
h6("lot-date-order-sale-written-first", "lots",
   L("currency ACM 0", "2026-08-01 Sell", "  assets:broker  -4 ACM {150.00 EUR} @ 170.00 EUR",
     "  assets:bank  680.00 EUR", "  income:gains", *BUY),
   "lots journal.txt", L("assets:broker  6 ACM {150.00 EUR}"))
h6("lot-sale-dated-before-purchase", "lots",
   L("currency ACM 0", "2026-08-01 Buy", "  assets:broker  10 ACM {150.00 EUR}", "  assets:bank",
     "2026-07-01 Sell", "  assets:broker  -4 ACM {150.00 EUR}", "  assets:bank"),
   "check journal.txt", err=6)
h6("lot-price-currency-must-match", "lots",
   L("currency ACM 0", *BUY, "2026-08-01 Sell", "  assets:broker  -4 ACM {150.00 EUR} @ 180.00 USD",
     "  assets:usd"),
   "check journal.txt", err=6)
h6("lot-cost-currency-must-differ", "lots",
   L("2026-07-01 Odd", "  assets:a  5.00 EUR {1 EUR}", "  assets:bank"), "check journal.txt",
   err=2)
h6("lot-unclosed-brace", "robustness",
   L("currency ACM 0", "2026-07-01 Buy", "  assets:broker  10 ACM {150.00 EUR", "  assets:bank"),
   "check journal.txt", err=3)
h6("lot-spaced-braces", "robustness",
   L("currency ACM 0", "2026-07-01 Buy", "  assets:broker  10 ACM { 150.00 EUR }", "  assets:bank"),
   "check journal.txt", err=3)
h6("lot-cost-seven-decimals", "robustness",
   L("currency ACM 0", "2026-07-01 Buy", "  assets:broker  10 ACM {1.1234567 EUR}", "  assets:bank"),
   "check journal.txt", err=3)
h6("lot-negative-cost", "robustness",
   L("currency ACM 0", "2026-07-01 Buy", "  assets:broker  10 ACM {-150 EUR}", "  assets:bank"),
   "check journal.txt", err=3)
h6("lot-zero-quantity-price", "robustness",
   L("currency ACM 0", *BUY, "2026-07-02 Nothing", "  assets:broker  0 ACM {150.00 EUR} @ 1 EUR",
     "  assets:bank"),
   "check journal.txt", err=6)
h6("lot-with-assertion", "lots",
   L("currency ACM 0", *BUY, "2026-08-01 Sell",
     "  assets:broker  -4 ACM {150.00 EUR} @ 170.00 EUR = 6 ACM", "  assets:bank  680.00 EUR",
     "  income:gains"),
   "check journal.txt", "ok: 2 transactions\n")
h6("lot-with-failing-assertion", "lots",
   L("currency ACM 0", *BUY, "2026-08-01 Sell", "  assets:broker  -4 ACM {150.00 EUR} = 4 ACM",
     "  assets:bank"),
   "check journal.txt", err=6)
h6("lot-quantity-too-large", "limits",
   L("currency ACM 0", "2026-07-01 Buy", "  assets:broker  9,000,000,000,000,000,000 ACM {0.000001 EUR}",
     "  assets:bank", "2026-07-02 Sell plainly",
     "  assets:broker  -9,000,000,000,000,000,000 ACM @ 0.000001 EUR", "  assets:bank",
     "2026-07-03 Buy again", "  assets:broker  9,000,000,000,000,000,000 ACM {0.000001 EUR}",
     "  assets:bank"),
   "check journal.txt", err=9)
h6("lot-proceeds-too-large", "limits",
   L("currency ACM 0", "2026-07-01 Buy", "  assets:broker  9,000,000 ACM {0.000001 EUR}",
     "  assets:bank", "2026-07-02 Sell",
     "  assets:broker  -9,000,000 ACM {0.000001 EUR} @ 9,000,000,000,000 EUR", "  assets:bank"),
   "check journal.txt", err=6)

# ---- lots report
h6("lots-sorted-by-cost-value", "lots",
   L("currency ACM 0", "2026-07-01 Buys", "  assets:broker  1 ACM {10 EUR}",
     "  assets:broker  2 ACM {9 EUR}", "  assets:broker  3 ACM {9.5 EUR}",
     "  assets:broker  4 ACM {5 USD}", "  assets:broker  5 ACM {100 EUR}",
     "  assets:bank  -556.50 EUR", "  assets:usd  -20.00 USD"),
   "lots journal.txt",
   L("assets:broker  2 ACM {9.00 EUR}", "assets:broker  3 ACM {9.50 EUR}",
     "assets:broker  1 ACM {10.00 EUR}", "assets:broker  5 ACM {100.00 EUR}",
     "assets:broker  4 ACM {5.00 USD}"))
h6("lots-sorted-by-account-then-code", "lots",
   L("currency ACM 0", "currency BET 0", "2026-07-01 Buys", "  b:x  1 BET {1 EUR}",
     "  b:x  1 ACM {2 EUR}", "  a:y  1 BET {3 EUR}", "  assets:bank"),
   "lots journal.txt",
   L("a:y  1 BET {3.00 EUR}", "b:x  1 ACM {2.00 EUR}", "b:x  1 BET {1.00 EUR}"))
h6("lots-cost-digits", "lots",
   L("currency ACM 0", "currency JPY 0", "currency BHD 3", "2026-07-01 Buys",
     "  assets:a  1 ACM {0.0062 EUR}", "  assets:b  1 ACM {1,234.5 EUR}",
     "  assets:c  1 ACM {0.000001 EUR}", "  equity  -1,234.51 EUR",
     "2026-07-02 Yen", "  assets:d  1 ACM {1500 JPY}", "  assets:e  2 ACM {1,500.5 JPY}",
     "  equity  -4,501 JPY", "2026-07-03 Dinar", "  assets:f  4 ACM {2.5 BHD}", "  equity"),
   "lots journal.txt",
   L("assets:a  1 ACM {0.0062 EUR}", "assets:b  1 ACM {1,234.50 EUR}",
     "assets:c  1 ACM {0.000001 EUR}", "assets:d  1 ACM {1,500 JPY}",
     "assets:e  2 ACM {1,500.5 JPY}", "assets:f  4 ACM {2.500 BHD}"))
h6("lots-quantity-decimals", "lots",
   L("2026-07-01 Buy", "  assets:broker  2.5 XAU {1,800 EUR}", "  assets:bank"),
   "lots journal.txt", L("assets:broker  2.50 XAU {1,800.00 EUR}"))
h6("lots-end-exclusive", "lots", README, "lots journal.txt --end 2026-08-01",
   L("assets:broker  10 ACM {150.00 EUR}"))
h6("lots-account-whole-segments", "lots",
   L("currency ACM 0", "2026-07-01 Buys", "  assets:broker  1 ACM {10 EUR}",
     "  assets:brokerage  2 ACM {10 EUR}", "  assets:bank"),
   "lots journal.txt assets:broker", L("assets:broker  1 ACM {10.00 EUR}"))
h6("lots-none", "lots", L("2026-07-01 Coffee", "  expenses:food  3.00 EUR", "  assets:cash"),
   "lots journal.txt", "")
h6("lots-in-included-file", "lots", None, "lots main.journal",
   L("assets:broker  10 ACM {150.00 EUR}"),
   files={"main.journal": L("currency ACM 0", "include trades/2026.journal"),
          "trades/2026.journal": L(*BUY)})

# ---- gains report
h6("gains-loss", "gains",
   L("currency ACM 0", *BUY, "2026-08-01 Sell", "  assets:broker  -2 ACM {150.00 EUR} @ 120.50 EUR",
     "  assets:bank  241.00 EUR", "  income:gains"),
   "gains journal.txt",
   L("2026-08-01 Sell | assets:broker | -2 ACM | basis 300.00 EUR | proceeds 241.00 EUR"
     " | gain -59.00 EUR"))
h6("gains-half-even", "gains",
   L("currency ACM 0", "2026-07-01 Buy", "  assets:broker  3 ACM {0.125 EUR}", "  assets:bank",
     "2026-08-01 Sell", "  assets:broker  -3 ACM {0.125 EUR} @ 0.135 EUR", "  assets:bank"),
   "gains journal.txt",
   L("2026-08-01 Sell | assets:broker | -3 ACM | basis 0.38 EUR | proceeds 0.40 EUR"
     " | gain 0.02 EUR"))
h6("gains-date-range-and-account", "gains",
   L("currency ACM 0", "2026-07-01 Buy", "  assets:broker  10 ACM {100 EUR}",
     "  assets:broker2  10 ACM {100 EUR}", "  assets:bank",
     "2026-09-01 September", "  assets:broker  -1 ACM {100 EUR} @ 110 EUR", "  assets:bank",
     "2026-08-01 August", "  assets:broker  -1 ACM {100 EUR} @ 105 EUR",
     "  assets:broker2  -1 ACM {100 EUR} @ 107 EUR", "  assets:bank",
     "2026-10-01 October", "  assets:broker  -1 ACM {100 EUR} @ 99 EUR", "  assets:bank"),
   "gains journal.txt assets:broker --begin 2026-08-01 --end 2026-10-01",
   L("2026-08-01 August | assets:broker | -1 ACM | basis 100.00 EUR | proceeds 105.00 EUR"
     " | gain 5.00 EUR",
     "2026-09-01 September | assets:broker | -1 ACM | basis 100.00 EUR | proceeds 110.00 EUR"
     " | gain 10.00 EUR"))
h6("gains-only-sales-with-price", "gains",
   L("currency ACM 0", *BUY, "2026-08-01 Sell", "  assets:broker  -4 ACM {150.00 EUR}",
     "  assets:bank"),
   "gains journal.txt", "")
h6("lots-register-and-where", "lots",
   L("currency ACM 0", *BUY, "2026-08-01 Sell", "  assets:broker  -4 ACM {150.00 EUR} @ 170.00 EUR",
     "    broker: mib", "  assets:bank  680.00 EUR", "  income:gains"),
   "register journal.txt assets --where broker",
   L("2026-08-01 Sell | assets:broker | -4 ACM | -4 ACM"))
h6("usage-lots-begin", "usage", README, "lots journal.txt --begin 2026-01-01", usage=True)
h6("usage-lots-where", "usage", README, "lots journal.txt --where x", usage=True)
h6("usage-gains-two-accounts", "usage", README, "gains journal.txt assets income", usage=True)
