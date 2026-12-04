"""Feature requests (21-56). Each has a hidden test in hidden/<num>.py."""

FEATURES = [
    (21, "Filter the catalog by condition",
     "Add `Catalog.by_condition(condition: Condition) -> list[Item]`, items in id order."),
    (22, "Let members renew a loan",
     "Add `LoanBook.renew(loan_id: str, today: date) -> Loan`. It pushes the due date out by "
     "the member's loan length, counted from the current due date. A loan can be renewed at "
     "most twice; renewing an overdue, returned or third-time loan raises `LoanError`. Track "
     "the count in a new `Loan.renewals: int = 0` field and keep it when saving and loading."),
    (23, "`lendshelf renew` command",
     "Add `lendshelf renew LOAN_ID [--date YYYY-MM-DD]` that renews a loan and prints "
     "`L0001: due 2026-03-16`. On a refused renewal print `error: <message>` to stderr and "
     "exit 1. (Needs `LoanBook.renew`; see the renewal issue.)"),
    (24, "Category breakdown report",
     "Add `reports.category_breakdown(catalog: Catalog, book: LoanBook) -> dict[str, tuple[int, int]]` "
     "mapping each category to (number of items, number of items currently on loan)."),
    (25, "JSON output for `lendshelf list`",
     "Add `lendshelf list --json`, printing a JSON array of objects with keys `item_id`, "
     "`name`, `category`, `condition`, `deposit_cents` and `tags`, in id order. `--category` "
     "still filters."),
    (26, "Export the catalog to CSV",
     "Add `storage.export_items_csv(path: Path, catalog: Catalog) -> int` writing the same "
     "columns `import_items_csv` reads (`id,name,category,condition,deposit,tags`), deposit "
     "in dollars with two decimals (`12.50`), tags joined with `;`. Returns the row count. "
     "Exporting and importing again must give the same items."),
    (27, "`lendshelf export` command",
     "Add `lendshelf export CSV_PATH` that writes the catalog to CSV and prints "
     "`exported 3 items`. (Uses the CSV export function from the export issue.)"),
    (28, "Business-day arithmetic",
     "Add `dates.add_business_days(day: date, count: int) -> date` that moves forward over "
     "Monday-Friday only (count >= 0; a count of 0 on a weekend returns the next Monday)."),
    (29, "Accept `today` and `yesterday` as dates",
     "Let `parse_date(text, today=None)` accept `today` and `yesterday` (any case), relative "
     "to `today` or to `date.today()` when not given. ISO dates still work."),
    (30, "Remove a member",
     "Add `MemberRegistry.remove(member_id: str) -> Member`; unknown ids raise `LookupError`."),
    (31, "Search members",
     "Add `MemberRegistry.search(text: str) -> list[Member]`: members whose name or email "
     "contains the text, ignoring case, in id order."),
    (32, "`lendshelf members` command",
     "Add `lendshelf members` printing a table with columns ID, Name, Email, Tier."),
    (33, "Read a reservation queue",
     "Add `ReservationQueue.queue_for(item_id: str) -> list[str]`, the member ids in order, "
     "as a copy the caller can't use to change the queue."),
    (34, "Drop a member from every queue",
     "Add `ReservationQueue.drop_member(member_id: str) -> int` removing the member from all "
     "queues and returning how many queues they were in."),
    (35, "Total outstanding fees",
     "Add `fees.total_outstanding(book: LoanBook, catalog: Catalog, today: date) -> int`: the "
     "late fees in cents of all active loans as of `today`."),
    (36, "Fees per member",
     "Add `fees.member_fees(book: LoanBook, catalog: Catalog, member_id: str, today: date) -> int` "
     "(late fees of that member's active loans) and a command `lendshelf fees MEMBER_ID "
     "[--date]` that prints `Ada Brennan owes $4.50`."),
    (37, "Change an item's condition",
     "Add `Catalog.update_condition(item_id: str, condition: Condition) -> Item`."),
    (38, "`lendshelf condition` command",
     "Add `lendshelf condition ITEM_ID CONDITION` that updates the item, saves, and prints "
     "`Cordless Drill is now worn`."),
    (39, "Percent formatting",
     "Add `formatting.percent(part: int, whole: int) -> str` with one decimal: "
     "`percent(3, 7) == \"42.9%\"`, and `\"0.0%\"` when whole is 0."),
    (40, "Utilisation report",
     "Add `reports.utilisation(book: LoanBook, catalog: Catalog, start: date, end: date) -> dict[str, float]`: "
     "for every item id, the share of days in [start, end) it was out on loan (a loan covers "
     "its start day up to, not including, its return day; active loans run to `end`), "
     "rounded to 3 decimals."),
    (41, "`lendshelf history` command",
     "Add `lendshelf history MEMBER_ID` printing that member's loans as a table with columns "
     "Loan, Item, Start, Due, Returned (`-` if still out), oldest first. Item shows the name."),
    (42, "Loans due soon",
     "Add `LoanBook.due_soon(today: date, days: int = 2) -> list[Loan]`: active loans due "
     "from today up to today + days inclusive."),
    (43, "`lendshelf due-soon` command",
     "Add `lendshelf due-soon [--days N] [--date]` listing loans due soon as a table with "
     "columns Loan, Item, Member, Due."),
    (44, "Validate member emails",
     "`MemberRegistry.add` should raise `ValueError` for an email without exactly one `@` or "
     "without a dot in the domain part."),
    (45, "Normalise tags",
     "When an item is added to the catalog, lowercase and strip its tags and drop duplicates "
     "and empty tags, keeping first-seen order."),
    (46, "List all tags",
     "Add `Catalog.tags() -> list[str]`: every tag used by any item, sorted, no duplicates "
     "(ignoring case)."),
    (47, "`lendshelf tags` command",
     "Add `lendshelf tags` printing one line per tag with its item count, e.g. "
     "`drill (2)`, sorted by tag."),
    (48, "Clear error for a corrupt data file",
     "If the data file is not valid JSON, `storage.load` should raise a new "
     "`storage.StorageError` whose message contains the file path."),
    (49, "`--version` flag",
     "`lendshelf --version` should print `lendshelf 0.4.0` (from `lendshelf.__version__`) "
     "and exit 0."),
    (50, "Total line in the overdue report",
     "When there are overdue loans, end the overdue report with a line `Total: $X.XX`, the "
     "sum of the fees shown."),
    (51, "Custom loan length",
     "Let `LoanBook.checkout(..., days: int | None = None)` override the tier's loan length; "
     "days outside 1-30 raise `LoanError`."),
    (52, "`lendshelf checkout --days`",
     "Add `--days N` to `lendshelf checkout`, passed to the custom loan length."),
    (53, "Suspend members",
     "Add `Member.suspended: bool = False`, `MemberRegistry.suspend(member_id)` and "
     "`MemberRegistry.reinstate(member_id)`. Suspended members can't check out "
     "(`LoanError`). Save and load the flag."),
    (54, "Persist reservation queues",
     "Add `ReservationQueue.to_dict() -> dict[str, list[str]]` and "
     "`ReservationQueue.from_dict(data) -> ReservationQueue` (a classmethod) that round-trip."),
    (55, "Search within a category",
     "Add an optional keyword argument `category: str | None = None` to `Catalog.search` "
     "that limits results to one category."),
    (56, "`lendshelf stats` command",
     "Add `lendshelf stats [--date]` printing four lines: `Items: N`, `Members: N`, "
     "`Active loans: N`, `Overdue: N`."),
]
