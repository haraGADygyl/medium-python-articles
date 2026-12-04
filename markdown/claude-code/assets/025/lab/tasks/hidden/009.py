from datetime import date
from pathlib import Path

import pytest

from lendshelf.cli import main


def run(tmp_path: Path, *args: str) -> int:
    return main(["--data", str(tmp_path / "shelf.json"), *args])


def test_list_empty(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert run(tmp_path, "list") == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].split() == ["ID", "Name", "Category", "Condition"]
    assert set(lines[1].replace(" ", "")) == {"-"}
    assert len(lines) == 2
