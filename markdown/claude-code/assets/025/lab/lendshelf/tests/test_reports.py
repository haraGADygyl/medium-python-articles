from datetime import date

from lendshelf.catalog import Catalog
from lendshelf.loans import LoanBook
from lendshelf.members import MemberRegistry
from lendshelf.reports import member_summary, overdue_report, popular_items


def test_overdue_report(book: LoanBook, catalog: Catalog, members: MemberRegistry) -> None:
    book.checkout("T1", "M1", date(2026, 3, 2))
    text = overdue_report(book, catalog, members, date(2026, 3, 13))
    assert "Cordless Drill" in text
    assert "$4.50" in text


def test_popular_items(book: LoanBook, catalog: Catalog) -> None:
    loan = book.checkout("T1", "M1", date(2026, 3, 2))
    book.return_item(loan.loan_id, date(2026, 3, 3))
    book.checkout("T1", "M2", date(2026, 3, 4))
    book.checkout("T2", "M1", date(2026, 3, 4))
    assert popular_items(book, catalog) == [("Cordless Drill", 2), ("Hedge Trimmer", 1)]


def test_member_summary(book: LoanBook, members: MemberRegistry) -> None:
    book.checkout("T1", "M1", date(2026, 3, 2))
    text = member_summary(book, members, "M1", date(2026, 3, 4))
    assert "Active loans: 1" in text
    assert "Overdue: 0" in text
