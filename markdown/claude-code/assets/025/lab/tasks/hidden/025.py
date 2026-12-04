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

import json


def test_list_json(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    setup_desk(tmp_path)
    capsys.readouterr()
    assert run(tmp_path, "list", "--json") == 0
    data = json.loads(capsys.readouterr().out)
    assert [d["item_id"] for d in data] == ["T1", "T2", "T3"]
    assert data[0] == {"item_id": "T1", "name": "Cordless Drill", "category": "power-tools",
                       "condition": "good", "deposit_cents": 2500, "tags": ["drill"]}
    run(tmp_path, "list", "--json", "--category", "garden")
    assert [d["item_id"] for d in json.loads(capsys.readouterr().out)] == ["T2"]
