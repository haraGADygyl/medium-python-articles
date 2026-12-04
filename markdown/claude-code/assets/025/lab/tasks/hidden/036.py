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

from lendshelf.cli import main


def run(tmp_path: Path, *args: str) -> int:
    return main(["--data", str(tmp_path / "shelf.json"), *args])


def setup_desk(tmp_path: Path) -> None:
    run(tmp_path, "add-item", "T1", "Cordless Drill", "power-tools", "--deposit", "25", "--tag", "drill")
    run(tmp_path, "add-item", "T2", "Hedge Trimmer", "garden", "--tag", "drill")
    run(tmp_path, "add-item", "T3", "Stand Mixer", "kitchen")
    run(tmp_path, "add-member", "M1", "Ada Brennan", "ada@example.org")
    run(tmp_path, "add-member", "M2", "Kofi Mensah", "kofi@example.org", "--tier", "plus")

from lendshelf.fees import member_fees


def test_member_fees() -> None:
    catalog, _, book = shelf()
    book.checkout("T1", "M1", date(2026, 3, 2))
    book.checkout("T2", "M2", date(2026, 2, 20))
    assert member_fees(book, catalog, "M1", date(2026, 3, 13)) == 450
    assert member_fees(book, catalog, "M2", date(2026, 3, 13)) > 0


def test_fees_command(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    setup_desk(tmp_path)
    run(tmp_path, "checkout", "T1", "M1", "--date", "2026-03-02")
    capsys.readouterr()
    assert run(tmp_path, "fees", "M1", "--date", "2026-03-13") == 0
    assert "Ada Brennan owes $4.50" in capsys.readouterr().out
