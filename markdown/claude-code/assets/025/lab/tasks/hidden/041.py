from datetime import date
from pathlib import Path

import pytest

from lendshelf.cli import main


def run(tmp_path: Path, *args: str) -> int:
    return main(["--data", str(tmp_path / "shelf.json"), *args])


def setup_desk(tmp_path: Path) -> None:
    run(tmp_path, "add-item", "T1", "Cordless Drill", "power-tools", "--deposit", "25", "--tag", "drill")
    run(tmp_path, "add-item", "T2", "Hedge Trimmer", "garden", "--tag", "drill")
    run(tmp_path, "add-item", "T3", "Stand Mixer", "kitchen")
    run(tmp_path, "add-member", "M1", "Ada Brennan", "ada@example.org")
    run(tmp_path, "add-member", "M2", "Kofi Mensah", "kofi@example.org", "--tier", "plus")


def test_history_command(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    setup_desk(tmp_path)
    run(tmp_path, "checkout", "T1", "M1", "--date", "2026-03-02")
    run(tmp_path, "return", "L0001", "--date", "2026-03-04")
    run(tmp_path, "checkout", "T2", "M1", "--date", "2026-03-05")
    capsys.readouterr()
    assert run(tmp_path, "history", "M1") == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].split() == ["Loan", "Item", "Start", "Due", "Returned"]
    assert "Cordless Drill" in lines[2] and "2026-03-04" in lines[2]
    assert "Hedge Trimmer" in lines[3] and lines[3].rstrip().endswith("-")
