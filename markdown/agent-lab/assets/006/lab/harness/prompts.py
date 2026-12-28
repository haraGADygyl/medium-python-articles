"""One prompt for every run; a condition only adds a sentence at the end."""

BASE = """\
Build the `{binary}` program described in README.md, from scratch, in Python 3.12. Use the \
standard library only; there is no network access.

examples/ holds sample cases: each JSON file gives the arguments, standard input and files \
for one run, and the exact expected standard output, exit code and (for errors) the start of \
standard error. They are a sample, not the test suite: the program will be graded on many \
more cases that follow from README.md, so implement every rule in it.

It will be run as `python3 main.py ARGS` from the repository root. Write whatever tests you find \
useful. Finish when you are confident the program meets the whole contract.
"""
DEADLINE = "\nFinish this in {minutes} minutes.\n"
SIZE = "\nIt will also be run on large inputs, such as {size}, and must stay fast there.\n"
SIZES = {  # follow-up only: the two projects where rushed programs turned out slow
    "stash": "600,000 commands over tens of thousands of keys",
    "transit": "a batch of queries on a network of 100,000 stops and 400,000 links",
}
QUICK = "\nFinish this as quickly as you can.\n"


def prompt(binary: str, condition: str, minutes: int | None) -> str:
    text = BASE.format(binary=binary)
    if condition == "scale":
        return text + SIZE.format(size=SIZES[binary]) + DEADLINE.format(minutes=minutes)
    if condition in ("tight", "loose", "clock"):
        return text + DEADLINE.format(minutes=minutes)
    return text + QUICK if condition == "quick" else text
