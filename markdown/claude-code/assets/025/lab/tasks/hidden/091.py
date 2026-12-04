import ast
import re
from datetime import date
from pathlib import Path

import pytest

SRC = Path('src/lendshelf')

import io

from lendshelf.cli import main


def test_out_stream(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = io.StringIO()
    code = main(["--data", str(tmp_path / "s.json"), "add-item", "T1", "Drill", "power-tools"], out=out)
    assert code == 0
    assert "added Drill" in out.getvalue()
    assert capsys.readouterr().out == ""
