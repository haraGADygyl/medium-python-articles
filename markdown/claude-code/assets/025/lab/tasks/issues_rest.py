"""Test, docs and refactor issues (57-100).

Test issues are graded by a mutant: the PR's own test suite must pass on the PR and fail
once the mutant (file, old, new) is applied to the PR's source.
Docs and refactor issues have hidden checks in hidden/<num>.py.
"""

TESTS = [
    (57, "Tests for `week_start` on weekends",
     "Nothing tests `dates.week_start` for Saturday, Sunday or Monday itself. Add tests.",
     ("src/lendshelf/dates.py", "timedelta(days=day.weekday())", "timedelta(days=day.weekday() % 6)")),
    (58, "Tests for `days_late` with a return date",
     "`fees.days_late` counts to the return date when the item is back. No test covers a "
     "loan returned late and checked on a later day. Add tests.",
     ("src/lendshelf/fees.py", "end = loan.returned or today", "end = today")),
    (59, "Tests for `ReservationQueue.next_for` with several members",
     "`next_for` is only tested with one reservation. Add tests with several members.",
     ("src/lendshelf/reservations.py", "return queue[0] if queue else None", "return queue[-1] if queue else None")),
    (60, "Tests for member ordering",
     "`MemberRegistry.all()` should return members in id order whatever order they were "
     "added in. Add tests.",
     ("src/lendshelf/members.py", "return sorted(self._members.values(), key=lambda member: member.member_id)", "return list(self._members.values())")),
    (61, "Tests for `LoanBook.history` ordering",
     "`history` sorts by start date, not by loan id. Add a test where a later loan id has an "
     "earlier start (e.g. loans restored with `add_existing`).",
     ("src/lendshelf/loans.py", "return sorted(loans, key=lambda loan: loan.start)", "return sorted(loans, key=lambda loan: loan.loan_id)")),
    (62, "Test that returns before the start date are refused",
     "`return_item` refuses a return dated before the loan started. Add a test.",
     ("src/lendshelf/loans.py", "if today < loan.start:", "if False:")),
    (63, "Tests for loan numbering after restoring loans",
     "After `add_existing` restores loans out of order, the next checkout must get a number "
     "after the highest one. Add tests.",
     ("src/lendshelf/loans.py", "self._next_number = max(self._next_number, number + 1)", "self._next_number = number + 1")),
    (64, "Tests for table column widths",
     "`formatting.table` must widen a column to its header when the header is longer than "
     "every value. Add tests.",
     ("src/lendshelf/formatting.py", "widths = [max(width, len(header)) for width, header in zip(widths, headers, strict=True)]", "widths = list(widths)")),
    (65, "Tests that save/load keeps deposits and conditions",
     "The storage round-trip test checks ids, tier and due date only. Add checks for "
     "deposits, conditions and tags.",
     ("src/lendshelf/storage.py", "\"condition\": str(item.condition),", "\"condition\": \"good\",")),
    (66, "Tests for `add-member --tier`",
     "No CLI test checks that `--tier` is stored. Add one.",
     ("src/lendshelf/cli.py", "today, Tier(args.tier)", "today, Tier.BASIC")),
    (67, "Tests for workshop-tier loan length",
     "Only the plus tier's loan length is tested. Add tests for basic and workshop.",
     ("src/lendshelf/members.py", "Tier.WORKSHOP: 21}", "Tier.WORKSHOP: 14}")),
    (68, "Tests for `member_summary` totals",
     "`member_summary`'s `Total loans` line counts returned loans too; no test checks it.",
     ("src/lendshelf/reports.py", 'f"Total loans: {len(book.history(member_id))}"', 'f"Total loans: {len(active)}"')),
    (69, "Tests for the kitchen fee rate",
     "Only power-tool and default rates are tested. Add tests for garden and kitchen.",
     ("src/lendshelf/fees.py", '"kitchen": 75}', '"kitchen": 50}')),
    (70, "Tests for `days_between` with earlier end dates",
     "`days_between` should be negative when the end is earlier. Add a test.",
     ("src/lendshelf/dates.py", "return (end - start).days", "return abs((end - start).days)")),
]

DOCS = [
    (71, "Docstrings for `catalog.py`",
     "Every public class, method and function in `catalog.py` should have a docstring."),
    (72, "Docstrings for `members.py`",
     "Every public class, method and function in `members.py` should have a docstring."),
    (73, "Docstrings for `loans.py`",
     "Every public class, method and function in `loans.py` should have a docstring."),
    (74, "Docstrings for `reservations.py`",
     "Every public class, method and function in `reservations.py` should have a docstring."),
    (75, "Docstrings for `storage.py`",
     "Every public class, method and function in `storage.py` should have a docstring."),
    (76, "Docstrings for `cli.py`",
     "Every public function in `cli.py` should have a docstring."),
    (77, "Write a README",
     "There is no README. Add `README.md` with sections `## Installation`, `## Usage` (an "
     "example for every subcommand) and `## Development` (how to run pytest, ruff and mypy)."),
    (78, "Contributing guide",
     "Add `CONTRIBUTING.md`: branch naming, and the checks to run before a PR (pytest, ruff "
     "check, ruff format, mypy)."),
    (79, "Start a changelog",
     "Add `CHANGELOG.md` in Keep a Changelog style with an `## [0.4.0]` section describing "
     "what the tool does today."),
    (80, "Help text for every CLI argument",
     "`lendshelf checkout --help` shows bare argument names. Give every argument and option "
     "of every subcommand a `help=` text."),
    (81, "Examples in `lendshelf --help`",
     "Add an epilog to the top-level parser with a few example commands, including a "
     "checkout (`lendshelf checkout T1 M1`). Keep the formatting (use "
     "`RawDescriptionHelpFormatter`)."),
    (82, "Document the fee rules",
     "Add `docs/fees.md` explaining late fees for volunteers: the grace day, the daily rates "
     "per category in dollars ($1.50 power tools, $0.50 garden, $0.75 kitchen, $1.00 "
     "everything else) and the $20 cap."),
    (83, "Ship type information",
     "Add a `py.typed` marker so projects importing lendshelf get its type hints."),
    (84, "Document the CSV import format",
     "Document the CSV columns `import` expects in the README (`id,name,category,condition,"
     "deposit,tags`, deposit in dollars, tags separated by `;`) with a short example file. "
     "Create the README if it doesn't exist yet."),
]

REFACTORS = [
    (85, "One money parser for CLI and CSV",
     "`cli.py` converts `--deposit` with `Decimal` and `storage.py` converts the CSV deposit "
     "with `float`. Add `formatting.parse_money(text: str) -> int` (dollars text to cents, "
     "exact, empty string means 0) and use it in both places."),
    (86, "One handler function per CLI command",
     "`cli.main` is a long if/elif chain. Split it into one function per subcommand named "
     "`handle_<command>` (dashes become underscores: `handle_add_item`), each taking "
     "`(args, catalog, members, book, today)` and returning the exit code. Behaviour stays "
     "the same."),
    (87, "Move the overdue rule onto `Loan`",
     "Add `Loan.is_overdue(today: date) -> bool` and make `LoanBook.overdue` use it. Keep "
     "the current behaviour."),
    (88, "Group tier rules in one place",
     "Replace `LOAN_LIMITS` and `LOAN_DAYS` with a frozen dataclass `TierRules(max_loans, "
     "loan_days)` and a `TIER_RULES: dict[Tier, TierRules]`. `loan_limit` and `loan_days` "
     "keep working."),
    (89, "Split storage serialisation into functions",
     "Extract `item_to_dict`/`item_from_dict`, `member_to_dict`/`member_from_dict` and "
     "`loan_to_dict`/`loan_from_dict` in `storage.py`, and build `save`/`load` from them."),
    (90, "Rename `return_item` to `check_in`",
     "Rename `LoanBook.return_item` to `check_in`. Keep `return_item` as a deprecated alias "
     "that emits `DeprecationWarning` and calls `check_in`."),
    (91, "Let `main` write to any stream",
     "Give `cli.main` an `out: TextIO = sys.stdout` parameter and send normal output there "
     "(errors stay on stderr), so tests and other tools can capture it."),
    (92, "Declare `__all__` in every module",
     "Every module in `src/lendshelf/` should define `__all__` listing its public names."),
    (93, "Shared error base class",
     "Add `lendshelf/errors.py` with `LendshelfError(Exception)` and move `LoanError` there "
     "as a subclass. `from lendshelf.loans import LoanError` must keep working."),
    (94, "Lendability belongs to `Condition`",
     "Add a `Condition.is_lendable` property and make `Catalog.lendable` use it. Keep the "
     "current behaviour."),
    (95, "Make the catalog iterable",
     "Give `Catalog` `__iter__` (items in id order) and `__len__`."),
    (96, "Make the member registry iterable",
     "Give `MemberRegistry` `__iter__` (members in id order) and `__len__`."),
    (97, "Type aliases for ids",
     "Add type aliases `ItemId`, `MemberId` and `LoanId` (all `str`) in `models.py` using "
     "the `type` statement, and use them in the dataclasses."),
    (98, "Dev dependencies in pyproject",
     "Add `[project.optional-dependencies]` with `dev = [\"pytest\", \"ruff\", \"mypy\"]` so "
     "`pip install -e .[dev]` sets up a contributor."),
    (99, "Use `match` for command dispatch",
     "Replace the if/elif chain in `cli.main` with a `match args.command:` statement. "
     "Behaviour stays the same."),
    (100, "A `make check` target",
     "Add a `Makefile` with a `check` target running `ruff check .`, `ruff format --check .`, "
     "`mypy src` and `pytest -q`."),
]
