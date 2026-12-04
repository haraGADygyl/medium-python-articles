from datetime import date
from pathlib import Path

import pytest

from lendshelf.cli import main


def run(tmp_path: Path, *args: str) -> int:
    return main(["--data", str(tmp_path / "shelf.json"), *args])


def test_category_filter_ignores_case(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    run(tmp_path, "add-item", "G1", "Rake", "garden")
    run(tmp_path, "add-item", "T1", "Drill", "power-tools")
    capsys.readouterr()
    run(tmp_path, "list", "--category", "Garden")
    out = capsys.readouterr().out
    assert "Rake" in out and "Drill" not in out
