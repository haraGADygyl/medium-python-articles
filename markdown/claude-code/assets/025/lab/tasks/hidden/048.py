from datetime import date
from pathlib import Path

import pytest

from lendshelf import storage


def test_corrupt_file(tmp_path: Path) -> None:
    path = tmp_path / "broken.json"
    path.write_text("{not json")
    with pytest.raises(storage.StorageError) as info:
        storage.load(path)
    assert str(path) in str(info.value)
