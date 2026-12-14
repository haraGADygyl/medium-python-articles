"""Direct debit for what members still owe."""

import re
from datetime import date

from marina import storage
from marina.text import euros


def debit_rows(member_ids: list[int], day: date) -> list[str]:
    """One row per open item: date, member, amount, reason."""
    return [f"{day.isoformat()};{member_id};{euros(cents)};{reason}"
            for member_id in member_ids for reason, cents in storage.open_items(member_id)]
