from datetime import date
from pathlib import Path

import pytest

from lendshelf.cli import main


def run(tmp_path: Path, *args: str) -> int:
    return main(["--data", str(tmp_path / "shelf.json"), *args])


def test_duplicate_item(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    run(tmp_path, "add-item", "T1", "Drill", "power-tools")
    capsys.readouterr()
    assert run(tmp_path, "add-item", "T1", "Other", "garden") == 1
    assert capsys.readouterr().err.startswith("error:")


def test_duplicate_member(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    run(tmp_path, "add-member", "M1", "Ada", "ada@example.org")
    capsys.readouterr()
    assert run(tmp_path, "add-member", "M2", "Ada B", "ada@example.org") == 1
    assert capsys.readouterr().err.startswith("error:")
