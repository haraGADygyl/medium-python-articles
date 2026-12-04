"""The lendshelf command."""

import argparse
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

from lendshelf import storage
from lendshelf.dates import parse_date
from lendshelf.fees import deposit_refund, late_fee
from lendshelf.formatting import money, pluralize, table
from lendshelf.loans import LoanError
from lendshelf.models import Condition, Item, Member, Tier
from lendshelf.reports import overdue_report


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="lendshelf")
    parser.add_argument("--data", type=Path, default=Path("lendshelf.json"))
    commands = parser.add_subparsers(dest="command", required=True)

    listing = commands.add_parser("list", help="list items")
    listing.add_argument("--category")

    add_item = commands.add_parser("add-item", help="add an item to the catalog")
    add_item.add_argument("item_id")
    add_item.add_argument("name")
    add_item.add_argument("category")
    add_item.add_argument("--deposit", default="0", help="deposit in dollars")
    add_item.add_argument("--tag", action="append", default=[])
    add_item.add_argument("--condition", default="good", choices=[c.value for c in Condition])

    add_member = commands.add_parser("add-member", help="register a member")
    add_member.add_argument("member_id")
    add_member.add_argument("name")
    add_member.add_argument("email")
    add_member.add_argument("--tier", default="basic", choices=[t.value for t in Tier])

    checkout = commands.add_parser("checkout", help="lend an item")
    checkout.add_argument("item_id")
    checkout.add_argument("member_id")
    checkout.add_argument("--date", type=parse_date)

    give_back = commands.add_parser("return", help="take an item back")
    give_back.add_argument("loan_id")
    give_back.add_argument("--date", type=parse_date)

    overdue = commands.add_parser("overdue", help="show overdue loans")
    overdue.add_argument("--date", type=parse_date)

    search = commands.add_parser("search", help="find items by name")
    search.add_argument("text")

    importing = commands.add_parser("import", help="import items from CSV")
    importing.add_argument("csv_path", type=Path)

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    catalog, members, book = storage.load(args.data)
    today = getattr(args, "date", None) or date.today()

    if args.command == "list":
        items = catalog.all()
        if args.category:
            items = [item for item in items if item.category == args.category]

        rows = [[i.item_id, i.name, i.category, str(i.condition)] for i in items]
        print(table(["ID", "Name", "Category", "Condition"], rows))
        return 0

    if args.command == "add-item":
        cents = int(Decimal(args.deposit) * 100)
        item = Item(
            args.item_id, args.name, args.category, Condition(args.condition), cents, args.tag
        )
        catalog.add(item)
        print(f"added {item.name}")

    elif args.command == "add-member":
        members.add(Member(args.member_id, args.name, args.email, today, Tier(args.tier)))
        print(f"registered {args.name}")

    elif args.command == "checkout":
        try:
            loan = book.checkout(args.item_id, args.member_id, today)
        except LoanError as error:
            print(f"error: {error}", file=sys.stderr)
            return 0

        print(f"{loan.loan_id}: due {loan.due.isoformat()}")

    elif args.command == "return":
        loan = book.return_item(args.loan_id, today)
        item = catalog.get(loan.item_id)
        fee = late_fee(loan, item, today)
        print(f"returned {item.name}; fee {money(fee)}; refund {money(deposit_refund(item, fee))}")

    elif args.command == "overdue":
        print(overdue_report(book, catalog, members, today))
        return 0

    elif args.command == "search":
        found = catalog.search(args.text)
        print(pluralize(len(found), "match"))
        for item in found:
            print(f"  {item.item_id}  {item.name}")
        return 0

    elif args.command == "import":
        added = storage.import_items_csv(args.csv_path, catalog)
        print(f"imported {pluralize(added, 'item')}")

    storage.save(args.data, catalog, members, book)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
