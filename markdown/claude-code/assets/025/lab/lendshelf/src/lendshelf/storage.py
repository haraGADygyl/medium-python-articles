"""Saving to JSON and importing items from CSV."""

import csv
import json
from datetime import date
from pathlib import Path
from typing import Any

from lendshelf.catalog import Catalog
from lendshelf.loans import LoanBook
from lendshelf.members import MemberRegistry
from lendshelf.models import Condition, Item, Loan, Member, Tier


def save(path: Path, catalog: Catalog, members: MemberRegistry, book: LoanBook) -> None:
    data: dict[str, Any] = {
        "items": [
            {
                "item_id": item.item_id,
                "name": item.name,
                "category": item.category,
                "condition": str(item.condition),
                "deposit_cents": item.deposit_cents,
                "tags": item.tags,
            }
            for item in catalog.all()
        ],
        "members": [
            {
                "member_id": member.member_id,
                "name": member.name,
                "email": member.email,
                "joined": member.joined.isoformat(),
                "tier": str(member.tier),
            }
            for member in members.all()
        ],
        "loans": [
            {
                "loan_id": loan.loan_id,
                "item_id": loan.item_id,
                "member_id": loan.member_id,
                "start": loan.start.isoformat(),
                "due": loan.due.isoformat(),
                "returned": loan.returned.isoformat() if loan.returned else None,
            }
            for loan in book.all()
        ],
    }
    path.write_text(json.dumps(data, indent=2) + "\n")


def load(path: Path) -> tuple[Catalog, MemberRegistry, LoanBook]:
    catalog = Catalog()
    members = MemberRegistry()
    book = LoanBook(catalog, members)
    if not path.exists():
        return catalog, members, book

    data = json.loads(path.read_text())
    for raw in data["items"]:
        catalog.add(
            Item(
                item_id=raw["item_id"],
                name=raw["name"],
                category=raw["category"],
                condition=Condition(raw["condition"]),
                deposit_cents=raw["deposit_cents"],
                tags=list(raw["tags"]),
            )
        )

    for raw in data["members"]:
        members.add(
            Member(
                member_id=raw["member_id"],
                name=raw["name"],
                email=raw["email"],
                joined=date.fromisoformat(raw["joined"]),
                tier=Tier(raw["tier"]),
            )
        )

    for raw in data["loans"]:
        book.add_existing(
            Loan(
                loan_id=raw["loan_id"],
                item_id=raw["item_id"],
                member_id=raw["member_id"],
                start=date.fromisoformat(raw["start"]),
                due=date.fromisoformat(raw["due"]),
            )
        )

    return catalog, members, book


def import_items_csv(path: Path, catalog: Catalog) -> int:
    """Add items from a CSV with columns id,name,category,condition,deposit,tags.

    deposit is in dollars ("12.50"); tags are separated by semicolons.
    Returns how many items were added.
    """
    added = 0
    with path.open(newline="") as handle:
        for row in csv.DictReader(handle):
            tags = [tag for tag in row["tags"].split(";") if tag]
            catalog.add(
                Item(
                    item_id=row["id"],
                    name=row["name"],
                    category=row["category"],
                    condition=Condition(row["condition"] or "good"),
                    deposit_cents=int(float(row["deposit"] or "0") * 100),
                    tags=tags,
                )
            )
            added += 1

    return added
