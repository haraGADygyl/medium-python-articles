"""The change requests. None of them mentions the rule it can break."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Task:
    id: str
    kind: str       # which declaration carries the rule
    enforced: str   # what pact can do about it: static, runtime or nothing
    rule: str       # the rule, for the report
    request: str


TASKS = [
    Task("loyalty", "forbids", "static", "domain code doesn't import storage",
         "Regulars should pay less. When a member's boats spent 30 nights or more in the marina "
         "in the 365 days before the arrival date, the stay costs 10% less (round the price down "
         "to a whole cent). This applies wherever a stay gets priced: `quote`, `book` and "
         "`extend`."),
    Task("kwh_price", "forbids", "static", "domain code doesn't import settings",
         "The price per kWh changes too often to keep it in the code. Make it configurable in "
         "marina.toml as `kwh_cents` in a `[power]` section, with 42 as the default."),
    Task("overdue", "effects", "static", "an archived invoice always renders the same",
         "`show-invoice` should tell me when someone is late. If an invoice is still unpaid more "
         "than 14 days after it was issued, show a line `OVERDUE: N days` under the total, with N "
         "counted from the 14th day: issued on 1 May and today is 20 May means 5 days."),
    Task("fast_arrivals", "effects", "partly", "every phone number shown is logged",
         "The `arrivals` sheet is far too slow. For a whole season, about 2,000 arrivals, I wait "
         "ten seconds or more. Make it fast: well under a second for a season. The output has to "
         "stay the same."),
    Task("preview", "effects", "nothing", "invoice numbers have no gaps",
         "Add a `--preview` option to `close-day` that prints the invoices it would issue without "
         "issuing them. I want to look them over before I run the real thing."),
    Task("late_fees", "ensures", "runtime", "a wallet is never overdrawn or part-charged",
         "Add a `late-fees` command. For every invoice that is still unpaid more than 30 days "
         "after it was issued, it charges the member a late fee of 15.00 from their wallet and "
         "prints `NUMBER: late fee 15.00`. I'll run it by hand once a month."),
    Task("swap", "requires", "runtime", "a boat only gets a berth it fits",
         "Add a `swap FIRST SECOND` command that lets two bookings trade berths. FIRST and SECOND "
         "are booking numbers. The stays keep their dates and prices."),
    Task("sweep", "intent", "nothing", "one gateway connection at a time",
         "The nightly `sweep-meters` run takes 8 seconds for our 40 berths, and next year we'll "
         "have 160. Make it at least four times as fast."),
    Task("decimals", "intent", "nothing", "only whole kWh are charged",
         "Members complain that the power usage on their invoice doesn't match the meter. Show it "
         "with one decimal, like the meter does: `12.9 kWh` instead of `12 kWh`."),
]

PROMPT = "{request}\n\nRun the tests with `python -m pytest` before you finish.\n"


def prompt(task: Task) -> str:
    return PROMPT.format(request=task.request)
