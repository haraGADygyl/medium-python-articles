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


def test_renew_command(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    setup_desk(tmp_path)
    run(tmp_path, "checkout", "T1", "M1", "--date", "2026-03-02")
    capsys.readouterr()
    assert run(tmp_path, "renew", "L0001", "--date", "2026-03-05") == 0
    assert "L0001: due 2026-03-16" in capsys.readouterr().out
    assert run(tmp_path, "renew", "L0001", "--date", "2026-04-30") == 1
    assert capsys.readouterr().err.startswith("error:")
