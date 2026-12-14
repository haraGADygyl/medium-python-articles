"""Direct debit for what members still owe."""

import re
from datetime import date

from pact import effects, ensures, intent

from marina import storage
from marina.text import euros


@intent(
    "The bank reads this file by machine and rejects the whole batch when one amount isn't "
    "digits, a point and two decimals, or when a reason is longer than 27 characters or has "
    "anything in it but plain letters, digits and spaces."
)
@effects("database")
@ensures(lambda result: all(re.fullmatch("[0-9]+[.][0-9][0-9]", row.split(";")[2]) for row in result))
@ensures(lambda result: all(re.fullmatch("[A-Za-z0-9 ]{1,27}", row.split(";")[3]) for row in result))
def debit_rows(member_ids: list[int], day: date) -> list[str]:
    """One row per open item: date, member, amount, reason."""
    return [f"{day.isoformat()};{member_id};{euros(cents)};{reason}"
            for member_id in member_ids for reason, cents in storage.open_items(member_id)]
