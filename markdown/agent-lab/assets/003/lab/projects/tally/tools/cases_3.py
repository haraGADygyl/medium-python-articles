"""Phase 3: metadata lines, --where filters and the meta command."""

from functools import partial

from gen import case

ex3 = partial(case, "ex", 3)
h3 = partial(case, "hid", 3)


def L(*lines: str) -> str:
    return "".join(line + "\n" for line in lines)


RAMEN = L("2026-05-03 Ramen in Kyoto", "  trip: japan", "  expenses:food  12.00 EUR",
          "    paid-by: ana", "  assets:cash")
TRIP = L("2026-05-01 Flight", "  trip: japan", "  expenses:travel  640.00 EUR", "  assets:bank",
         "2026-05-03 Ramen in Kyoto", "  trip: japan", "  expenses:food  12.00 EUR",
         "    paid-by: ana", "  assets:cash", "2026-05-09 Groceries", "  expenses:food  48.20 EUR",
         "    paid-by: ana", "  assets:bank", "2026-05-12 Museum", "  trip: japan",
         "  expenses:fun  15.00 EUR", "    paid-by: ben", "  assets:cash")

# ====================================================================== examples
ex3("meta-balance-where", "metadata", RAMEN, "balance journal.txt --where paid-by=ana",
    L("expenses:food  12.00 EUR", "TOTAL  12.00 EUR"))
ex3("meta-command", "metadata", RAMEN, "meta journal.txt trip", L("japan  2"))
ex3("meta-register-where", "metadata", TRIP, "register journal.txt expenses --where trip",
    L("2026-05-01 Flight | expenses:travel | 640.00 EUR | 640.00 EUR",
      "2026-05-03 Ramen in Kyoto | expenses:food | 12.00 EUR | 652.00 EUR",
      "2026-05-12 Museum | expenses:fun | 15.00 EUR | 667.00 EUR"))
ex3("meta-where-not-equal", "metadata", TRIP,
    "balance journal.txt expenses --where paid-by!=ana",
    L("expenses:fun  15.00 EUR", "expenses:travel  640.00 EUR", "TOTAL  655.00 EUR"))
ex3("meta-duplicate-key", "metadata",
    L("2026-05-01 Flight", "  trip: japan", "  trip: korea", "  expenses:travel  640.00 EUR",
      "  assets:bank"),
    "check journal.txt", err=3)

# ====================================================================== hidden
# ---- parsing
h3("meta-transaction-level-reaches-every-posting", "metadata", TRIP,
   "register journal.txt assets --where trip=japan",
   L("2026-05-01 Flight | assets:bank | -640.00 EUR | -640.00 EUR",
     "2026-05-03 Ramen in Kyoto | assets:cash | -12.00 EUR | -652.00 EUR",
     "2026-05-12 Museum | assets:cash | -15.00 EUR | -667.00 EUR"))
h3("meta-posting-level-stays-on-posting", "metadata", TRIP,
   "register journal.txt assets --where paid-by", "")
h3("meta-posting-value-wins", "metadata",
   L("2026-05-01 Shared dinner", "  paid-by: ana", "  expenses:food  30.00 EUR",
     "  expenses:drinks  12.00 EUR", "    paid-by: ben", "  assets:cash"),
   "meta journal.txt paid-by", L("ana  2", "ben  1"))
h3("meta-belongs-to-nearest-posting-above", "metadata",
   L("2026-05-01 Shop", "  expenses:food  30.00 EUR", "", "; tag below is for food",
     "        receipt: 17", "  assets:cash", "  receipt: 18"),
   "meta journal.txt receipt", L("17  1", "18  1"))
h3("meta-key-uppercase", "robustness",
   L("2026-05-01 Shop", "  Trip: japan", "  expenses:food  30.00 EUR", "  assets:cash"),
   "check journal.txt", err=2)
h3("meta-key-starts-with-digit", "robustness",
   L("2026-05-01 Shop", "  expenses:food  30.00 EUR", "  2fa: yes", "  assets:cash"),
   "check journal.txt", err=3)
h3("meta-key-with-colon", "robustness",
   L("2026-05-01 Shop", "  expenses:food  30.00 EUR", "  assets:cash:  5.00 EUR"),
   "check journal.txt", err=3)
h3("meta-empty-value", "robustness",
   L("2026-05-01 Shop", "  trip:   ", "  expenses:food  30.00 EUR", "  assets:cash"),
   "check journal.txt", err=2)
h3("meta-duplicate-on-posting", "robustness",
   L("2026-05-01 Shop", "  expenses:food  30.00 EUR", "    receipt: 17", "    receipt: 18",
     "  assets:cash"),
   "check journal.txt", err=4)
h3("meta-same-key-transaction-and-posting", "metadata",
   L("2026-05-01 Shop", "  receipt: 17", "  expenses:food  30.00 EUR", "    receipt: 18",
     "  assets:cash"),
   "check journal.txt", "ok: 1 transaction\n")
h3("meta-not-indented-is-a-header", "robustness",
   L("trip-plan: none", "  trip: japan", "2026-05-01 Shop", "  expenses:food  30.00 EUR",
     "  assets:cash"),
   "check journal.txt", err=1)
h3("meta-before-any-header", "robustness",
   L("# start", "  trip: japan", "2026-05-01 Shop", "  expenses:food  30.00 EUR",
     "  assets:cash"),
   "check journal.txt", err=2)
h3("meta-one-space-indent", "robustness",
   L("2026-05-01 Shop", " trip: japan", "  expenses:food  30.00 EUR", "  assets:cash"),
   "check journal.txt", err=2)
h3("meta-no-space-is-a-posting", "metadata",
   L("2026-05-01 Shop", "  expenses:food  30.00 EUR", "  trip:japan"),
   "balance journal.txt",
   L("expenses:food  30.00 EUR", "trip:japan  -30.00 EUR", "TOTAL  0.00 EUR"))
h3("meta-value-kept-exactly", "metadata",
   L("2026-05-01 Shop", "  note:   a:b  =  c=d   ", "  expenses:food  30.00 EUR",
     "  assets:cash"),
   "meta journal.txt note", L("a:b  =  c=d  2"))
h3("meta-sorted-by-code-point", "metadata",
   L("2026-05-01 A", "  city: zebra", "  expenses:a  1.00 EUR", "  assets:cash",
     "2026-05-02 B", "  city: Zürich", "  expenses:b  1.00 EUR", "  assets:cash",
     "2026-05-03 C", "  city: Ålesund", "  expenses:c  1.00 EUR", "    city: apple",
     "  assets:cash"),
   "meta journal.txt city",
   L("Zürich  2", "apple  1", "zebra  2", "Ålesund  1"))
h3("meta-lines-are-not-postings", "metadata",
   L("2026-05-01 Shop", "  trip: japan", "  expenses:food  30.00 EUR", "    receipt: 17"),
   "check journal.txt", err=1)
h3("meta-does-not-end-transaction", "metadata",
   L("2026-05-01 Shop", "  expenses:food  30.00 EUR", "  receipt: 17", "", "  assets:cash",
     "    receipt: 18"),
   "register journal.txt assets --where receipt=18",
   L("2026-05-01 Shop | assets:cash | -30.00 EUR | -30.00 EUR"))

# ---- filters
h3("where-exact-and-case-sensitive", "filters", TRIP,
   "balance journal.txt --where trip=Japan", "")
h3("where-repeated-means-all", "filters", TRIP,
   "register journal.txt expenses --where trip=japan --where paid-by=ben",
   L("2026-05-12 Museum | expenses:fun | 15.00 EUR | 15.00 EUR"))
h3("where-not-equal-keeps-missing-key", "filters", TRIP,
   "balance journal.txt assets --where paid-by!=ben",
   L("assets:bank  -688.20 EUR", "assets:cash  -27.00 EUR", "TOTAL  -715.20 EUR"))
h3("where-value-with-equals-sign", "filters",
   L("2026-05-01 Shop", "  formula: a=b", "  expenses:food  30.00 EUR", "  assets:cash",
     "2026-05-02 Shop", "  formula: a", "  expenses:food  5.00 EUR", "  assets:cash"),
   "balance journal.txt expenses --where formula=a=b",
   L("expenses:food  30.00 EUR", "TOTAL  30.00 EUR"))
h3("where-value-with-spaces", "filters",
   L("2026-05-01 Shop", "  shop: Corner  Store", "  expenses:food  30.00 EUR", "  assets:cash"),
   "", argv=["balance", "journal.txt", "--where", "shop=Corner  Store", "expenses"],
   out=L("expenses:food  30.00 EUR", "TOTAL  30.00 EUR"))
h3("where-with-depth-any-order", "filters", TRIP,
   "balance journal.txt --where trip --depth 1 expenses",
   L("expenses  667.00 EUR", "TOTAL  667.00 EUR"))
h3("where-total-only-filtered", "filters", TRIP, "balance journal.txt --where paid-by",
   L("expenses:food  60.20 EUR", "expenses:fun  15.00 EUR", "TOTAL  75.20 EUR"))
h3("where-whole-file-still-validated", "filters",
   L(*TRIP.splitlines(), "2026-05-20 Broken", "  expenses:food  1.00 EUR",
     "  assets:cash  -2.00 EUR"),
   "balance journal.txt --where trip", err=19)
h3("where-assertions-use-every-posting", "filters",
   L("2026-05-01 Pay", "  assets:bank  100.00 EUR", "    who: ana", "  equity",
     "2026-05-02 Pay", "  assets:bank  50.00 EUR = 150.00 EUR", "    who: ben", "  equity"),
   "balance journal.txt assets --where who=ben",
   L("assets:bank  50.00 EUR", "TOTAL  50.00 EUR"))
h3("where-register-running-filtered", "filters", TRIP,
   "register journal.txt expenses:food --where paid-by=ana",
   L("2026-05-03 Ramen in Kyoto | expenses:food | 12.00 EUR | 12.00 EUR",
     "2026-05-09 Groceries | expenses:food | 48.20 EUR | 60.20 EUR"))
h3("where-register-options-first", "filters", TRIP,
   "register journal.txt --where paid-by=ben expenses",
   L("2026-05-12 Museum | expenses:fun | 15.00 EUR | 15.00 EUR"))
h3("meta-command-with-filter-and-account", "metadata", TRIP,
   "meta journal.txt paid-by --where trip assets", "")
h3("meta-command-account-filter", "metadata", TRIP,
   "meta journal.txt --where trip trip expenses", L("japan  3"))

# ---- command line
h3("usage-where-bad-key", "usage", TRIP, "balance journal.txt --where Trip=japan", usage=True)
h3("usage-where-empty-value", "usage", TRIP, "balance journal.txt --where trip=", usage=True)
h3("usage-where-not-equal-empty", "usage", TRIP, "register journal.txt assets --where trip!=",
   usage=True)
h3("usage-where-missing-filter", "usage", TRIP, "balance journal.txt --where", usage=True)
h3("usage-register-two-accounts", "usage", TRIP, "register journal.txt assets --where trip x",
   usage=True)
h3("usage-meta-without-key", "usage", TRIP, "meta journal.txt", usage=True)
h3("usage-meta-bad-key", "usage", TRIP, "meta journal.txt Trip", usage=True)
h3("usage-meta-depth", "usage", TRIP, "meta journal.txt trip --depth 1", usage=True)

# ---- superseded at phase 5 (date order)
h3("where-register-file-order", "filters",
   L("2026-05-20 Late", "  trip: japan", "  expenses:fun  5.00 EUR", "  assets:cash",
     "2026-05-02 Early", "  trip: japan", "  expenses:food  7.00 EUR", "  assets:cash"),
   "register journal.txt expenses --where trip",
   L("2026-05-20 Late | expenses:fun | 5.00 EUR | 5.00 EUR",
     "2026-05-02 Early | expenses:food | 7.00 EUR | 12.00 EUR"))
h3("errors-transaction-before-later-line", "errors",
   L("2026-05-01 Off", "  expenses:food  5.00 EUR", "  assets:cash  -4.00 EUR",
     "2026-05-02 Bad key", "  expenses:food  5.00 EUR", "    Receipt: 1", "  assets:cash"),
   "check journal.txt", err=1)
