import ast
import re
from datetime import date
from pathlib import Path

import pytest

SRC = Path('src/lendshelf')

import dataclasses

import lendshelf.members as members_module
from lendshelf.models import Member, Tier


def test_tier_rules() -> None:
    rules = members_module.TIER_RULES
    assert rules[Tier.PLUS].max_loans == 5 and rules[Tier.PLUS].loan_days == 14
    assert rules[Tier.WORKSHOP].max_loans == 10 and rules[Tier.WORKSHOP].loan_days == 21
    with pytest.raises(dataclasses.FrozenInstanceError):
        rules[Tier.BASIC].max_loans = 99  # type: ignore[misc]
    assert not hasattr(members_module, "LOAN_LIMITS")
    member = Member("M1", "Ada", "ada@example.org", date(2025, 1, 1))
    assert members_module.loan_limit(member) == 2 and members_module.loan_days(member) == 7
