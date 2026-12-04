from datetime import date

from lendshelf.dates import days_between, parse_date, week_start


def test_parse() -> None:
    assert parse_date(" 2026-03-14 ") == date(2026, 3, 14)


def test_days_between() -> None:
    assert days_between(date(2026, 3, 1), date(2026, 3, 11)) == 10


def test_week_start() -> None:
    assert week_start(date(2026, 3, 14)) == date(2026, 3, 9)
