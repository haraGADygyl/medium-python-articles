"""Write the repo for every arm from the one master copy.

master/ is written in the dialect (clauses as statements). The code, the summaries and the
tests are the same in every arm; only where the rules are written down differs:

    none        nowhere
    history     in the message of the commit that added the file
    document    docs/decisions.md, linked from the README
    docstring   in the docstring of the function or module
    decorator   pact decorators, checked by tests/test_rules.py and at every call
    syntax      pact clauses, checked the same way; plain Python can't parse these files

    python build_arms.py        # writes ../repos/<arm>/
"""

import json
import re
import shutil
import sys
import textwrap
from pathlib import Path

LAB = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LAB / "pact_src"))

from pact.syntax import Clause, names_of, split  # noqa: E402

ARMS = ["none", "history", "document", "docstring", "decorator", "syntax"]
WIDTH = 96

README = """\
# marina

The office software of a small marina: berths, bookings, shore power, invoices and members'
prepaid wallets. Python 3.12, standard library only, data in SQLite (`MARINA_DB`, default
`marina.db`). Amounts are in cents, lengths in centimetres, meter readings in tenths of a kWh.

    python -m marina book Petrel 2026-05-01 2026-05-04
    python -m marina close-day
    python -m marina --help

| Where | What |
|---|---|
| `marina/domain/` | prices, power, berths, wallets, invoices |
| `marina/storage.py` | the database |
| `marina/gateway.py` | the power meters on the pontoon |
| `marina/seasons.py`, `marina/text.py` | the calendar, and how things are written |
| `marina/service.py` | what the office does, one function per task |
| `marina/cli.py` | the command line |

`MARINA_TODAY=2026-05-04` fixes the date. Run the tests with `python -m pytest`.
"""

README_RULES = {
    "none": "",
    "history": """
The reasons behind the design, and the rules the code has to keep, are in the messages of the
commits that added the files (`git log`, `git blame`).
""",
    "document": """
The reasons behind the design, and the rules the code has to keep, are in
[docs/decisions.md](docs/decisions.md).
""",
    "docstring": """
The reasons behind the design, and the rules the code has to keep, are in the docstrings of the
functions and modules they apply to.
""",
    "decorator": """
The reasons behind the design, and the rules the code has to keep, are declared on the functions
and modules they apply to, with the `pact` library (installed):

| Declaration | Meaning |
|---|---|
| `@intent("...")`, `__intent__` | why the code is like this |
| `@effects("database")` | what the function touches, itself or through its calls; `@effects()` is nothing |
| `@requires(lambda cents: cents > 0)` | checked before every call |
| `@ensures(lambda result: result >= 0)` | checked after every call |
| `__forbids__ = ("marina.storage",)` | modules this module may not import, directly or indirectly |

`python -m pact check marina` (also run by `tests/test_rules.py`) checks imports and effects.
""",
    "syntax": """
The reasons behind the design, and the rules the code has to keep, are declared in the functions
and modules they apply to. The code is written in pact, which is Python 3.12 plus five statements
that may follow the docstring of a function or module (the installed `python` runs it directly):

| Statement | Meaning |
|---|---|
| `intent "..."` | why the code is like this |
| `effects database` | what the function touches, itself or through its calls; `effects none` is nothing |
| `requires cents > 0` | checked before every call |
| `ensures result >= 0` | checked after every call |
| `forbids marina.storage` | modules this module may not import, directly or indirectly |

`python -m pact check marina` (also run by `tests/test_rules.py`) checks imports and effects.
""",
}

TEST_RULES = '''\
"""The declared imports and effects hold."""

from pact import check


def test_declared_rules_hold():
    assert check("marina") == []
'''


def sentence(clause: Clause) -> str:
    return clause.text.strip().strip('"')


def wrapped(text: str, indent: str, width: int = WIDTH) -> list[str]:
    return textwrap.wrap(text, width, initial_indent=indent, subsequent_indent=indent,
                         break_long_words=False, break_on_hyphens=False)


def prose(clauses: list[Clause]) -> list[str]:
    """The same facts as plain sentences, one paragraph or label per clause."""
    parts = [sentence(c) for c in clauses if c.keyword == "intent"]
    labels = {"effects": "Side effects", "requires": "Requires", "ensures": "Ensures",
              "forbids": "Must not import"}

    for clause in clauses:
        if clause.keyword in labels:
            parts.append(f"{labels[clause.keyword]}: {' '.join(clause.text.split())}")

    return parts


def docstring_block(summary: str, clauses: list[Clause], indent: str) -> list[str]:
    parts = prose(clauses)
    lines = [f'{indent}"""{summary}']

    for index, part in enumerate(parts):
        if index == 0 or clauses[0].keyword == "intent" and index == 1:
            lines.append("")

        lines += wrapped(part, indent)

    return [*lines, f'{indent}"""']


def parameters(text: str, signature: str) -> str:
    used = set(re.findall(r"(?<![.\w])[a-z_]+", text))
    names = re.findall(r"(\w+):", signature[signature.index("("):signature.rindex(")")])

    return ", ".join(name for name in [*names, "result"] if name in used)


def decorators(clauses: list[Clause], signature: str, indent: str) -> list[str]:
    lines = []

    for clause in clauses:
        if clause.keyword == "intent":
            body = [f'{indent}    "{part} "' for part in
                    textwrap.wrap(sentence(clause), WIDTH - 8 - len(indent),
                                  break_on_hyphens=False)]
            body[-1] = f'{body[-1][:-2]}"'
            lines += [f"{indent}@intent(", *body, f"{indent})"]
        elif clause.keyword == "effects":
            names = ", ".join(f'"{name}"' for name in names_of(clause))
            lines.append(f"{indent}@effects({names})")
        else:
            lines.append(f"{indent}@{clause.keyword}(lambda "
                         f"{parameters(clause.text, signature)}: {clause.text})")

    return lines


def intent_statement(clause: Clause, indent: str) -> list[str]:
    body = wrapped(f'intent "{sentence(clause)}"', indent, WIDTH)

    if len(body) == 1:
        return body

    rows = textwrap.wrap(sentence(clause), WIDTH - len(indent) - 4, break_on_hyphens=False)

    return [f'{indent}intent """', *[f"{indent}    {row}" for row in rows], f'{indent}"""']


def rewrite(source: str, arm: str) -> tuple[str, list[tuple[str, list[str]]]]:
    """One file for one arm, and what it adds to the decisions document."""
    _, module, functions = split(source)
    rows = source.splitlines()
    removed = {n for c in module + [c for cs in functions.values() for c in cs]
               for n in range(c.first, c.last + 1)}
    decisions, out, number = [], [], 1
    summary = rows[0].strip('"') if rows and rows[0].startswith('"""') else ""

    if module:
        decisions.append((summary.rstrip("."), prose(module)))

    used = sorted({c.keyword for cs in functions.values() for c in cs})

    while number <= len(rows):
        row = rows[number - 1]

        if number == 1 and module and arm == "docstring":
            out += docstring_block(summary, module, "")
        elif number in removed:
            clauses = [c for c in module if c.first == number]
            inner = [c for cs in functions.values() for c in cs if c.first == number]
            indent = row[:len(row) - len(row.lstrip())]

            if arm == "syntax":
                for clause in clauses + inner:
                    out += (intent_statement(clause, indent) if clause.keyword == "intent"
                            else [row])

                last_of = [cs[-1].first for cs in functions.values() if cs]

                if number in last_of:
                    out.append("")
            elif arm == "decorator" and clauses:
                clause = clauses[0]

                if clause.keyword == "intent":
                    parts = textwrap.wrap(sentence(clause), WIDTH - 8, break_on_hyphens=False)
                    out += ["", "__intent__ = (", *[f'    "{p} "' for p in parts[:-1]],
                            f'    "{parts[-1]}"', ")"]
                else:
                    names = ", ".join(f'"{n}"' for n in names_of(clause))
                    out.append(f"__forbids__ = ({names})")
        elif number in functions and functions[number]:
            clauses = functions[number]
            end = number

            while not rows[end - 1].rstrip().endswith(":"):
                end += 1

            signature = " ".join(rows[number - 1:end])
            name = re.match(r"\s*def (\w+)", row).group(1)
            line = rows[end].strip().strip('"')

            if any(c.keyword != "effects" for c in clauses):
                decisions.append((f"`{name}`", prose(clauses)))

            if arm == "decorator":
                marks = decorators(clauses, signature, "")

                if out[-1].startswith("@"):
                    marks = [*marks]

                out += marks

            out += rows[number - 1:end]
            out += (docstring_block(line, clauses, "    ") if arm == "docstring"
                    else [rows[end]])
            number = end + 2
            continue
        else:
            out.append(row)

        number += 1

    text = "\n".join(out) + "\n"

    if arm == "decorator" and used:
        statement = f"from pact import {', '.join(used)}\n"
        text = place_import(text, statement)

    return tidy(text), decisions


def place_import(text: str, statement: str) -> str:
    """After the standard library imports, next to the project's own."""
    rows = text.splitlines()
    own = [i for i, r in enumerate(rows) if r.startswith("from marina")]

    if own:
        rows.insert(own[0], statement)
    else:
        last = [i for i, r in enumerate(rows) if re.match(r"(from|import) ", r)]
        place = last[-1] + 1 if last else max(
            [i for i, r in enumerate(rows) if r.startswith("__forbids__")], default=0) + 1
        rows[place:place] = ["", statement.rstrip()]

    return "\n".join(rows) + "\n"


def tidy(text: str) -> str:
    return re.sub(r"\n{4,}", "\n\n\n", text.strip("\n") + "\n") if text.strip() else ""


def decisions_document(sections: list[tuple[str, list[tuple[str, list[str]]]]]) -> str:
    rows = ["# Design decisions", "",
            "Why the code is the way it is, and what has to stay true when it changes."]

    for path, entries in sections:
        if not entries:
            continue

        rows += ["", f"## {path}"]

        for title, parts in entries:
            if title.startswith("`"):
                rows += ["", f"### {title}"]

            rows.append("")

            for part in parts:
                rows += wrapped(part, "") + [""]

            rows.pop()

    return "\n".join(rows) + "\n"


def history_message(path: str, entries: list[tuple[str, list[str]]]) -> str:
    """The commit that added a file, with the reasons in its body."""
    rows = [f"Add {path}"]

    for title, parts in entries:
        rows.append("")

        if title.startswith("`"):
            rows.append(f"{title.strip('`')}:")

        for part in parts:
            rows += wrapped(part, "", 72)

    return "\n".join(rows) + "\n"


def build(arm: str, dest: Path) -> None:
    """Write one arm's repo to dest."""
    if dest.exists():
        shutil.rmtree(dest)

    master, sections = LAB / "master", []

    for path in sorted(master.rglob("*.py")):
        relative = path.relative_to(master)
        (dest / relative).parent.mkdir(parents=True, exist_ok=True)

        if relative.parts[0] == "tests":
            shutil.copy(path, dest / relative)
            continue

        text, decisions = rewrite(path.read_text(), arm)
        (dest / relative).write_text(text)
        sections.append((str(relative), decisions))

    (dest / "README.md").write_text(README + README_RULES[arm])
    (dest / ".gitignore").write_text("__pycache__/\n.pytest_cache/\n*.db\n")

    if arm == "history":
        messages = {path: history_message(path, entries) for path, entries in sections}
        (dest.parent / "history.json").write_text(json.dumps(messages, indent=1))

    if arm == "document":
        (dest / "docs").mkdir()
        (dest / "docs" / "decisions.md").write_text(decisions_document(sections))

    if arm in ("decorator", "syntax"):
        (dest / "tests" / "test_rules.py").write_text(TEST_RULES)


if __name__ == "__main__":
    for name in ARMS:
        build(name, LAB / "repos" / name)
