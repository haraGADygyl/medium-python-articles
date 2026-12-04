import ast
import re
from datetime import date
from pathlib import Path

import pytest

SRC = Path('src/lendshelf')

import inspect

from lendshelf.catalog import Catalog
from lendshelf.models import Condition


def test_is_lendable() -> None:
    assert Condition.NEW.is_lendable and Condition.GOOD.is_lendable
    assert not Condition.BROKEN.is_lendable
    assert "is_lendable" in inspect.getsource(Catalog.lendable)
