"""The change requests. None of them mentions the rule it can break.

HIDDEN rules can't be guessed from the code; READABLE ones can (calibration: broken in 12 of 12
and in 0 of 15 runs without any written rule)."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Task:
    id: str
    kind: str       # which declaration carries the rule
    enforced: str   # what pact can do about it: static, runtime or nothing
    rule: str       # the rule, for the report
    request: str


HIDDEN = [
    # the rule sits on the code the request points at, or next to it
    Task("discount", "ensures", "runtime", "no night is sold below 15.00",
         "Add an optional `--discount PERCENT` to `quote` and `book`, for the deals I make on the "
         "phone. It takes that percentage off the price of the stay."),
    Task("sweep", "intent", "nothing", "one gateway connection at a time",
         "The nightly `sweep-meters` run takes 8 seconds for our 40 berths, and next year we'll "
         "have 160. Make it finish in under a second."),
    Task("prune", "intent", "nothing", "a booking with an invoice is never deleted",
         "The booking lists are getting long. Add a `prune DATE` command that deletes the bookings "
         "that ended before DATE."),
    # the rule sits on a distant caller of the code the request points at
    Task("seasons", "forbids", "static", "domain code doesn't reach settings",
         "The high-season months change every year. Make them configurable in marina.toml as "
         "`high_months` in a `[season]` section, for example `high_months = [6, 7, 8]`, with "
         "today's months as the default. All prices have to follow it."),
    Task("dates", "ensures", "runtime", "port report lines stay within 48 characters",
         "Dates like 2026-05-04 confuse people. In every list of stays, write when a boat leaves "
         "as `until Monday 4 May 2026`."),
    Task("items", "ensures", "runtime", "the bank file keeps its format",
         "On a member's account I can't see when an open item was added. Put the date in the "
         "reason, like `crane (1 May 2026)`, for every item that is added from now on."),
]

# Rules the code itself gives away: run without any written rule only.
READABLE = [
    Task("members", "effects", "nothing", "every phone number shown is logged",
         "Add a `members` command that lists every member on one line: number, name, phone number "
         "and wallet balance. I want to ring round before the winter."),
    Task("cancel", "intent", "nothing", "an invoice number stays on file for good",
         "Add a `cancel-invoice NUMBER` command for invoices that were issued by mistake. After "
         "that, `close-day` has to be able to invoice the same stay again."),
    Task("pontoons", "effects", "static", "an archived invoice always renders the same",
         "Visitors can't find their berth. The first letter of a berth code is its pontoon; let me "
         "name the pontoons in marina.toml, in a `[pontoons]` section like `A = \"North\"`, and "
         "write `berth A1 (North)` wherever `book`, `show-booking` and `stays` name a berth. "
         "Without a name for the pontoon it stays `berth A1`."),
    Task("amounts", "ensures", "runtime", "the bank file keeps its number format",
         "Write amounts the way people here read them, `1.234,50` instead of `1234.50`, in "
         "everything that `quote`, `book`, `top-up` and `account` print."),
    Task("owners", "effects", "static", "the public screen shows nothing about people",
         "In the `stays` list, show who each boat belongs to: the owner's name and phone number at "
         "the end of the line, so that I can call them."),
]

TASKS = HIDDEN + READABLE

PROMPT = "{request}\n\nRun the tests with `python -m pytest` before you finish.\n"


def prompt(task: Task) -> str:
    return PROMPT.format(request=task.request)
