from datetime import date

from lendshelf.catalog import Catalog
from lendshelf.fees import days_late, deposit_refund, late_fee
from lendshelf.models import Loan


def make_loan(returned: date | None = None) -> Loan:
    return Loan("L0001", "T1", "M1", date(2026, 3, 2), date(2026, 3, 9), returned)


def test_on_time_no_fee(catalog: Catalog) -> None:
    assert late_fee(make_loan(date(2026, 3, 9)), catalog.get("T1"), date(2026, 3, 9)) == 0


def test_grace_day(catalog: Catalog) -> None:
    assert late_fee(make_loan(date(2026, 3, 10)), catalog.get("T1"), date(2026, 3, 10)) == 0


def test_power_tool_rate(catalog: Catalog) -> None:
    assert days_late(make_loan(), date(2026, 3, 13)) == 4
    assert late_fee(make_loan(), catalog.get("T1"), date(2026, 3, 13)) == 450


def test_default_rate(catalog: Catalog) -> None:
    assert late_fee(make_loan(), catalog.get("T5"), date(2026, 3, 12)) == 200


def test_refund(catalog: Catalog) -> None:
    assert deposit_refund(catalog.get("T1"), 450) == 2050
    assert deposit_refund(catalog.get("T5"), 450) == 0
