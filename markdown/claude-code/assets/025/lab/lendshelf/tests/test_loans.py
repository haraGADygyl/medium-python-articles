from datetime import date

import pytest

from lendshelf.loans import LoanBook, LoanError


def test_checkout_sets_due_date(book: LoanBook) -> None:
    loan = book.checkout("T1", "M1", date(2026, 3, 2))
    assert loan.loan_id == "L0001"
    assert loan.due == date(2026, 3, 9)


def test_plus_members_get_two_weeks(book: LoanBook) -> None:
    loan = book.checkout("T1", "M2", date(2026, 3, 2))
    assert loan.due == date(2026, 3, 16)


def test_item_cannot_be_lent_twice(book: LoanBook) -> None:
    book.checkout("T1", "M1", date(2026, 3, 2))
    with pytest.raises(LoanError):
        book.checkout("T1", "M2", date(2026, 3, 3))


def test_broken_item_cannot_be_lent(book: LoanBook) -> None:
    with pytest.raises(LoanError):
        book.checkout("T4", "M1", date(2026, 3, 2))


def test_return(book: LoanBook) -> None:
    loan = book.checkout("T1", "M1", date(2026, 3, 2))
    book.return_item(loan.loan_id, date(2026, 3, 5))
    assert not loan.is_active
    with pytest.raises(LoanError):
        book.return_item(loan.loan_id, date(2026, 3, 6))


def test_overdue(book: LoanBook) -> None:
    book.checkout("T1", "M1", date(2026, 3, 2))
    assert [loan.loan_id for loan in book.overdue(date(2026, 3, 20))] == ["L0001"]
    assert book.overdue(date(2026, 3, 4)) == []


def test_history(book: LoanBook) -> None:
    first = book.checkout("T1", "M1", date(2026, 3, 2))
    book.return_item(first.loan_id, date(2026, 3, 4))
    book.checkout("T2", "M1", date(2026, 3, 5))
    assert [loan.item_id for loan in book.history("M1")] == ["T1", "T2"]
