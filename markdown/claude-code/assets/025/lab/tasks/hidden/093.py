import ast
import re
from datetime import date
from pathlib import Path

import pytest

SRC = Path('src/lendshelf')

from lendshelf import errors, loans


def test_errors_module() -> None:
    assert issubclass(errors.LoanError, errors.LendshelfError)
    assert issubclass(errors.LendshelfError, Exception)
    assert loans.LoanError is errors.LoanError
