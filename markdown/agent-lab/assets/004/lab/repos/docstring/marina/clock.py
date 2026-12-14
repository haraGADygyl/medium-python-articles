"""The current date, in one place."""

import os
from datetime import date


def today() -> date:
    """Today, or MARINA_TODAY when it is set.

    Side effects: clock
    """
    fixed = os.environ.get("MARINA_TODAY")

    return date.fromisoformat(fixed) if fixed else date.today()
