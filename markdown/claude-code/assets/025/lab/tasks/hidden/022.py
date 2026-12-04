from datetime import date
from pathlib import Path

import pytest

from lendshelf.catalog import Catalog
from lendshelf.loans import LoanBook, LoanError
from lendshelf.members import MemberRegistry
from lendshelf.models import Condition, Item, Loan, Member, Tier


def shelf() -> tuple[Catalog, MemberRegistry, LoanBook]:
    catalog = Catalog()
    catalog.add(Item("T1", "Cordless Drill", "power-tools", deposit_cents=2500, tags=["drill"]))
    catalog.add(Item("T2", "Hedge Trimmer", "garden", deposit_cents=1500))
    catalog.add(Item("T3", "Stand Mixer", "kitchen", Condition.NEW, 1000))
    catalog.add(Item("T4", "Tile Saw", "power-tools", Condition.BROKEN, 4000))
    members = MemberRegistry()
    members.add(Member("M1", "Ada Brennan", "ada@example.org", date(2025, 4, 2)))
    members.add(Member("M2", "Kofi Mensah", "kofi@example.org", date(2025, 9, 18), Tier.PLUS))
    return catalog, members, LoanBook(catalog, members)

from lendshelf import storage


def test_renew() -> None:
    _, _, book = shelf()
    loan = book.checkout("T1", "M1", date(2026, 3, 2))
    assert book.renew(loan.loan_id, date(2026, 3, 5)).due == date(2026, 3, 16)
    assert book.renew(loan.loan_id, date(2026, 3, 12)).due == date(2026, 3, 23)
    assert loan.renewals == 2
    with pytest.raises(LoanError):
        book.renew(loan.loan_id, date(2026, 3, 20))


def test_renew_refused_when_overdue_or_returned() -> None:
    _, _, book = shelf()
    late = book.checkout("T1", "M1", date(2026, 3, 2))
    with pytest.raises(LoanError):
        book.renew(late.loan_id, date(2026, 3, 12))
    back = book.checkout("T2", "M2", date(2026, 3, 2))
    book.return_item(back.loan_id, date(2026, 3, 3))
    with pytest.raises(LoanError):
        book.renew(back.loan_id, date(2026, 3, 4))


def test_renewals_saved(tmp_path: Path) -> None:
    catalog, members, book = shelf()
    loan = book.checkout("T1", "M1", date(2026, 3, 2))
    book.renew(loan.loan_id, date(2026, 3, 5))
    storage.save(tmp_path / "s.json", catalog, members, book)
    _, _, loaded = storage.load(tmp_path / "s.json")
    assert loaded.get("L0001").renewals == 1
