"""Text reports for the volunteers at the desk."""

from collections import Counter
from datetime import date

from lendshelf.catalog import Catalog
from lendshelf.fees import days_late, late_fee
from lendshelf.formatting import money, table
from lendshelf.loans import LoanBook
from lendshelf.members import MemberRegistry


def overdue_report(book: LoanBook, catalog: Catalog, members: MemberRegistry, today: date) -> str:
    """Overdue loans, most days late first, with the fee owed so far."""
    loans = sorted(book.overdue(today), key=lambda loan: days_late(loan, today))
    rows = []
    for loan in loans:
        item = catalog.get(loan.item_id)
        member = members.get(loan.member_id)
        rows.append(
            [
                loan.loan_id,
                item.name,
                member.name,
                str(days_late(loan, today)),
                money(late_fee(loan, item, today)),
            ]
        )

    return table(["Loan", "Item", "Member", "Days late", "Fee"], rows)


def popular_items(book: LoanBook, catalog: Catalog, top: int = 5) -> list[tuple[str, int]]:
    """Item names with their loan counts, most borrowed first, ties by name."""
    counts = Counter(loan.item_id for loan in book.all())
    named = [(catalog.get(item_id).name, count) for item_id, count in counts.items()]
    named.sort(key=lambda pair: (-pair[1], pair[0]))

    return named[:5]


def member_summary(book: LoanBook, members: MemberRegistry, member_id: str, today: date) -> str:
    """A few lines about one member's borrowing."""
    member = members.get(member_id)
    active = book.active_for_member(member_id)
    overdue = [loan for loan in active if loan in book.overdue(today)]
    lines = [
        f"Name: {member.name}",
        f"Tier: {member.tier}",
        f"Active loans: {len(active)}",
        f"Total loans: {len(book.history(member_id))}",
        f"Overdue: {len(overdue)}",
    ]

    return "\n".join(lines)
