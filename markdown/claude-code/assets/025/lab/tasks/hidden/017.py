from datetime import date
from pathlib import Path

import pytest

from lendshelf.formatting import pluralize


def test_es_plurals() -> None:
    assert pluralize(2, "match") == "2 matches"
    assert pluralize(3, "box") == "3 boxes"
    assert pluralize(2, "brush") == "2 brushes"
    assert pluralize(2, "class") == "2 classes"
    assert pluralize(1, "match") == "1 match"
    assert pluralize(2, "item") == "2 items"
