"""One prompt per task; a condition only adds a paragraph at the end."""

BASE = """\
{request}

The `{module}` module has only a few tests so far. When you're done, `tests/test_{module}.py` \
should test the whole module well, not only the new function.
"""

ADDED = {
    "baseline": "",
    "coverage": """
Before you finish, measure branch coverage with \
`pytest --cov=toolshed.{module} --cov-branch --cov-report=term-missing` and add tests until the \
module is at 100%.
""",
    "review": """
Before you finish, compare the module's tests with docs/handbook.md and add a test for every rule \
that applies to this module and isn't tested yet.
""",
    "mutation": """
Before you finish, run mutation testing on the module with `mutmut run` and list the surviving \
mutants with `mutmut results` (`mutmut show <name>` prints one). Add a test for each survivor and \
run it again, until no mutants survive or you can explain why the remaining ones can't be killed. \
Don't weaken the production code to kill mutants.
""",
}
ADDED["rules"] = """
Take the expected result of every test from docs/handbook.md, not from what the code does now.
"""
ADDED["rules_fix"] = ADDED["rules"].rstrip("\n") + """ \
Where the code disagrees with the handbook, fix the code.
"""
ADDED["mutation_rules"] = ADDED["mutation"] + ADDED["rules"]


def prompt(task: dict, condition: str) -> str:
    return (BASE + ADDED[condition]).format(request=task["request"], module=task["module"])
