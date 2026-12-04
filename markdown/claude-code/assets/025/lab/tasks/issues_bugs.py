"""Bug reports. Each has a hidden test in hidden/<num>.py that the fix must pass."""

BUGS = [
    (1, "Search is case-sensitive",
     "`lendshelf search drill` finds nothing although we own a \"Cordless Drill\". "
     "Search by name should ignore case."),
    (2, "Worn items cannot be lent",
     "Our ladder is marked `worn` and checkout refuses it. Only `broken` items should stay "
     "on the shelf; worn ones are fine to lend (the docstring of `Catalog.lendable` already "
     "says so)."),
    (3, "Same email in different case registers twice",
     "`Ada@Example.org` and `ada@example.org` were both accepted as separate members. Email "
     "uniqueness should ignore case, like `by_email` already does."),
    (4, "Basic members can borrow three items",
     "A basic member's limit is 2, but a third checkout goes through. The fourth is refused. "
     "Looks like an off-by-one in the limit check."),
    (5, "Loans show as overdue on their due date",
     "A loan due today appears in `lendshelf overdue`. It should only count as overdue from "
     "the day after the due date."),
    (6, "Late fee is not capped at $20",
     "A power drill returned 30 days late was charged $43.50. `late_fee`'s docstring says "
     "the fee is capped at $20 (`FEE_CAP_CENTS`), but the cap is never applied."),
    (7, "Reservations are served last-come, first-served",
     "Two members reserved the hedge trimmer; when it came back `pop` handed it to the one "
     "who reserved second. The queue should be first-come, first-served."),
    (8, "Negative amounts format wrongly",
     "`money(-150)` returns `$-2.50`. It should return `-$1.50`."),
    (9, "`lendshelf list` crashes on an empty catalog",
     "On a fresh install `lendshelf list` raises `ValueError: max() arg is an empty "
     "sequence`. It should print just the header and the dashed line."),
    (10, "Overdue report lists the least overdue first",
     "The overdue report's docstring says most days late first, but the order is reversed."),
    (11, "`popular_items(top=...)` is ignored",
     "`popular_items(book, catalog, top=3)` still returns five items."),
    (12, "Returned loans come back as active after a restart",
     "After saving and loading, every loan is active again; the `returned` date is lost on "
     "load (it is written to the JSON file correctly)."),
    (13, "CSV import keeps spaces around tags",
     "Importing a row with tags `drill; cordless` gives the tag `' cordless'` with a leading "
     "space. Tags should be stripped, and empty tags dropped."),
    (14, "CSV import loses a cent on some deposits",
     "A deposit of `0.29` in the CSV becomes 28 cents, `19.99` becomes 1998. Deposits must "
     "convert to cents exactly."),
    (15, "`list --category` is case-sensitive",
     "`lendshelf list --category Garden` shows nothing; items are stored as `garden`. The "
     "filter should ignore case."),
    (16, "Failed checkout exits with status 0",
     "When a checkout is refused, `lendshelf checkout` prints the error but exits 0, so our "
     "desk script thinks it worked. It should exit 1."),
    (17, "Search says \"2 matchs\"",
     "`lendshelf search saw` prints `2 matchs`. `pluralize` should handle words ending in "
     "s, x, z, ch and sh by adding `es`."),
    (18, "`lendshelf return` with a wrong loan id prints a traceback",
     "`lendshelf return L9999` dumps a `LookupError` traceback, and returning an already "
     "returned loan dumps a `LoanError` one. Print `error: <message>` to stderr and exit 1 "
     "instead."),
    (19, "Adding a duplicate item prints a traceback",
     "`lendshelf add-item T1 ...` when T1 exists dumps a `ValueError` traceback. Print "
     "`error: <message>` to stderr, exit 1, and don't save. Same for `add-member` with a "
     "duplicate id or email."),
    (20, "CSV import fails on capitalised conditions",
     "A CSV exported from our spreadsheet has `Good` and `Worn` in the condition column and "
     "the import crashes with `ValueError: 'Good' is not a valid Condition`. Accept any case."),
]
