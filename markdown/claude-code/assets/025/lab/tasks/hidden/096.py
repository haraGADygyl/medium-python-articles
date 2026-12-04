import ast
import re
from datetime import date
from pathlib import Path

import pytest

SRC = Path('src/lendshelf')

from lendshelf.members import MemberRegistry
from lendshelf.models import Member


def test_iterable_registry() -> None:
    registry = MemberRegistry()
    for member_id in ("M3", "M1"):
        registry.add(Member(member_id, member_id, f"{member_id}@example.org", date(2025, 1, 1)))
    assert len(registry) == 2
    assert [member.member_id for member in registry] == ["M1", "M3"]
