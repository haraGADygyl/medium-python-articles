from datetime import date
from pathlib import Path

import pytest

from lendshelf.cli import main


def test_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as info:
        main(["--version"])
    assert info.value.code == 0
    assert capsys.readouterr().out.strip() == "lendshelf 0.4.0"
