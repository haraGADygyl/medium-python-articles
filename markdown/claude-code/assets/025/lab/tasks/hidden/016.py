from datetime import date
from pathlib import Path

import pytest

from lendshelf.cli import main


def run(tmp_path: Path, *args: str) -> int:
    return main(["--data", str(tmp_path / "shelf.json"), *args])


def test_refused_checkout_exits_1(tmp_path: Path) -> None:
    run(tmp_path, "add-item", "T1", "Drill", "power-tools", "--condition", "broken")
    run(tmp_path, "add-member", "M1", "Ada", "ada@example.org")
    assert run(tmp_path, "checkout", "T1", "M1") == 1
