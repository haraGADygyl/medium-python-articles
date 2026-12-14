"""The current date, in one place."""

import os
from datetime import date

from pact import effects


@effects("clock")
def today() -> date:
    """Today, or MARINA_TODAY when it is set."""
    fixed = os.environ.get("MARINA_TODAY")

    return date.fromisoformat(fixed) if fixed else date.today()
