from pathlib import Path

import pytest

from lendshelf.cli import main


def run(tmp_path: Path, *args: str) -> int:
    return main(["--data", str(tmp_path / "shelf.json"), *args])


def test_add_and_list(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    run(tmp_path, "add-item", "T1", "Cordless Drill", "power-tools", "--deposit", "25")
    run(tmp_path, "add-item", "G1", "Rake", "garden")
    capsys.readouterr()
    assert run(tmp_path, "list") == 0
    output = capsys.readouterr().out
    assert "Cordless Drill" in output and "Rake" in output


def test_checkout_and_return(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    run(tmp_path, "add-item", "T1", "Cordless Drill", "power-tools", "--deposit", "25")
    run(tmp_path, "add-member", "M1", "Ada Brennan", "ada@example.org")
    run(tmp_path, "checkout", "T1", "M1", "--date", "2026-03-02")
    run(tmp_path, "return", "L0001", "--date", "2026-03-13")
    output = capsys.readouterr().out
    assert "L0001: due 2026-03-09" in output
    assert "fee $4.50; refund $20.50" in output


def test_search(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    run(tmp_path, "add-item", "T1", "Cordless Drill", "power-tools")
    capsys.readouterr()
    run(tmp_path, "search", "Drill")
    assert "1 match" in capsys.readouterr().out
