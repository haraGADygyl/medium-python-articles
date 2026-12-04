from datetime import date

import pytest

from lendshelf.members import MemberRegistry, loan_days, loan_limit
from lendshelf.models import Member, Tier


def test_duplicate_email_rejected(members: MemberRegistry) -> None:
    with pytest.raises(ValueError):
        members.add(Member("M9", "Ada Again", "ada@example.org", date(2026, 1, 5)))


def test_by_email_ignores_case(members: MemberRegistry) -> None:
    found = members.by_email("KOFI@example.org")
    assert found is not None and found.member_id == "M2"


def test_tier_limits() -> None:
    plus = Member("M3", "Rui Tanaka", "rui@example.org", date(2026, 2, 1), Tier.PLUS)
    assert loan_limit(plus) == 5
    assert loan_days(plus) == 14
