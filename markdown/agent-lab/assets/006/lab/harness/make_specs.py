"""Build specs/<project>/README.md from 003's final spec, minus the "new in this version" wording.

003's last README is written for an agent extending an older program. Here the whole program is
built from scratch, so nothing is "new". Each edit below must match exactly once per listed count;
no rule is added, removed or changed.

    python make_specs.py            # write specs/
    python make_specs.py --diff     # show every changed line
"""

import argparse
import difflib

from common import SPECS, load_projects, spec_dir

EDITS: dict[str, list[tuple[str, str]]] = {
    "ember": [
        ("(see *Dictionaries*). **New in this version:** Statements\n"
         "can form blocks that branch and loop, and `set` changes existing bindings (see *Blocks,\n"
         "loops and set*). Sections and rules marked **New in this version** are additions or changes; "
         "everything else\nis unchanged from the previous version.\n",
         "(see *Dictionaries*). Statements\n"
         "can form blocks that branch and loop, and `set` changes existing bindings (see *Blocks,\n"
         "loops and set*).\n"),
        ("    **new:** `set while do", "    `set while do"),
        ("`let ... in`, **new:** `set` or `for`", "`let ... in`, `set` or `for`"),
        ("and **new:** names bound by", "and names bound by"),
        ("so there is no longer a `not a value` error.", "so there is no `not a value` error."),
        ("is a `type error` (it used to\n  give 0 for `==`): ", "is a `type error`:\n  "),
        ("- New built-ins, each taking", "- Built-ins, each taking"),
        ('`[] == ""` are now a\n', '`[] == ""` are a\n'),
        ("- New built-ins (a wrong kind", "- Built-ins (a wrong kind"),
        ("itself, **new:** block-local", "itself, block-local"),
        ("- New built-ins. The function", "- Built-ins. The function"),
        ("## Blocks, loops and set (New in this version)", "## Blocks, loops and set"),
        ("make to functions do. **new:** Loops", "make to functions do. Loops"),
        ("`key not found`, **new:** the same", "`key not found`, the same"),
        ("| **new:** `type error` of a block", "| `type error` of a block"),
        ("used as a value, **new:** or for", "used as a value, or for"),
        ("## Example with loops (New in this version)", "## Example with loops"),
    ],
    "stash": [
        ("**New in this version:** `TYPE`, `RENAME`, `RENAMENX` and `COPY` work on keys of every type,\n"
         "and `LTRIM`, `LREM` and `LINSERT` edit lists. Sections marked \"New in this version\" describe\n"
         "them; everything else is unchanged.\n",
         "`TYPE`, `RENAME`, `RENAMENX` and `COPY` work on keys of every type,\n"
         "and `LTRIM`, `LREM` and `LINSERT` edit lists.\n"),
        ("`\\xe9` is `é` (`\\t`, `\\r` and `\\xHH` changed in\n  this version). Every",
         "`\\xe9` is `é`. Every"),
        ("the result of `TYPE` (new in this version) |", "the result of `TYPE` |"),
        ("`ERR same database`, and (new in this version)\n", "`ERR same database`, and\n"),
        ("rest of the syntax is unchanged:", "rest of the syntax is the same:"),
        ("| `TYPE key` (new) |", "| `TYPE key` |"),
        ("`RENAMENX key newkey` (new) |", "`RENAMENX key newkey` |"),
        ("[REPLACE]` (new) |", "[REPLACE]` |"),
        ("`LREM key count element` (new) |", "`LREM key count element` |"),
        ("pivot element` (new) |", "pivot element` |"),
        ("## Key management and list editing (new in this version)",
         "## Key management and list editing"),
    ],
    "tally": [
        ("This version adds lots (`{COST CODE}` on postings), and the `lots` and `gains`\n"
         "commands. Every part that changed is marked **New in this version**. Everything else is "
         "unchanged.\n",
         "Postings can carry lots (`{COST CODE}`), reported by the `lots` and `gains`\ncommands.\n"),
        ("or\n(**new in this version**) in *Lots*.", "or\nin *Lots*."),
        ("- a cost (**new in this version**: and a lot's quantity, a sale's\n",
         "- a cost (and a lot's quantity, a sale's\n"),
        ("range checked, (**new in this version**) its lot", "range checked, its lot"),
        ("Earlier versions settled and reported transactions in file order. Now *reading order* is the\n",
         "*Reading order* is the\n"),
        ("## Lots (New in this version)", "## Lots"),
    ],
    "transit": [
        ("> **New in this version: closures in time and clock times.** A `close` can now last only for a\n"
         "> time window, a whole line can be suspended for a window, and every TIME may be written as a\n"
         "> clock time such as `7:30`. The changes are marked \"New in this version\" below; everything\n"
         "> else is unchanged.\n",
         "A `close` can last only for a\n"
         "time window, a whole line can be suspended for a window, and every TIME may be written as a\n"
         "clock time such as `7:30`.\n"),
        ("departs in a time window (New in this version) |\n| `suspend",
         "departs in a time window |\n| `suspend"),
        ("no link of LINE departs in a time window (New in this version) |",
         "no link of LINE departs in a time window |"),
        ("- **Closure windows** (New in this version). ", "- **Closure windows**. "),
        ("- **suspend LINE from T1 to T2** (New in this version): ",
         "- **suspend LINE from T1 to T2**: "),
        ("a clock time (New in this version): `@15", "a clock time: `@15"),
        ("digits only, or (New in this version) as a clock", "digits only, or as a clock"),
        ("previous link's, and (New in this version) that is", "previous link's, and that is"),
        ("has a timetable, or (New in this version) the\n", "has a timetable, or the\n"),
    ],
}


def cleaned(project) -> tuple[str, str]:
    original = (spec_dir(project, 6) / "README.md").read_text()
    text = original
    for old, new in EDITS[project.id]:
        if text.count(old) != 1:
            raise SystemExit(f"{project.id}: expected exactly one match, got {text.count(old)}: "
                             f"{old[:80]!r}")
        text = text.replace(old, new)
    return original, text


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--diff", action="store_true")
    args = parser.parse_args()
    for project in load_projects():
        original, text = cleaned(project)
        if args.diff:
            print("\n".join(difflib.unified_diff(original.splitlines(), text.splitlines(),
                                                 f"003/{project.id}", f"006/{project.id}",
                                                 lineterm="", n=0)))
            continue
        folder = SPECS / project.id
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "README.md").write_text(text)
        print(f"{project.id}: {len(EDITS[project.id])} edits, {len(text.split())} words")


if __name__ == "__main__":
    main()
