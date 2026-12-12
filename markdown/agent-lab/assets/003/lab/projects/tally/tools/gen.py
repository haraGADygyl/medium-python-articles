"""Write every tally example and hidden case, and check each one against the hand-written
expectation and against every reference phase under which it must still hold.

    python3 tools/gen.py            # write and check everything
    python3 tools/gen.py 5 NAME     # write everything, check only phase 5 and case NAME

Cases live in tools/cases_*.py; each calls `case(...)`, and phases that change behaviour call
`supersede(...)` and `remove_example(...)`.
"""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PHASES = sorted(int(p.name.removeprefix("phase")) for p in (ROOT / "reference").iterdir())
J = "journal.txt"
ALL: list[tuple[str, int, dict]] = []
SUPERSEDES: dict[int, list[str]] = {}  # phase -> ["phaseK/name", ...]
REMOVED: dict[int, list[str]] = {}  # phase -> ["name.json", ...]


def case(kind: str, phase: int, name: str, category: str, journal: str | None, args: str,
         out: str | None = None, err: int | None = None, usage: bool = False,
         cannot_read: bool = False, files: dict[str, str] | None = None,
         argv: list[str] | None = None, err_file: str | None = None) -> None:
    if files is None:
        files = {} if journal is None else {J: journal}
    elif journal is not None:
        files = {J: journal, **files}
    raw = {"name": name, "category": category, "args": argv if argv is not None else args.split(),
           "stdin": None, "files": files}
    if err is not None:
        where = f"line {err}" if err_file is None else f"{err_file}: line {err}"
        raw.update(stdout="", exit=1, stderr_prefix=f"error: {where}:")
    elif usage:
        raw.update(stdout="", exit=2, stderr_prefix="usage:")
    elif cannot_read:
        raw.update(stdout="", exit=2, stderr_prefix="error: cannot read ")
    else:
        raw.update(stdout=out, exit=0, stderr_prefix=None)
    ALL.append((kind, phase, raw))


def supersede(phase: int, *keys: str) -> None:
    SUPERSEDES.setdefault(phase, []).extend(keys)


def remove_example(phase: int, *names: str) -> None:
    REMOVED.setdefault(phase, []).extend(names)


def folder(kind: str, phase: int) -> Path:
    if kind == "ex":
        return ROOT / ("spec" if phase == 1 else f"spec{phase}") / "examples"
    return ROOT / "cases" / f"phase{phase}"


def run(phase: int, raw: dict) -> tuple[str, str, int]:
    with tempfile.TemporaryDirectory() as tmp:
        for name, content in raw["files"].items():
            Path(tmp, name).parent.mkdir(parents=True, exist_ok=True)
            Path(tmp, name).write_bytes(content.encode("utf-8"))
        main = ROOT / "reference" / f"phase{phase}" / "main.py"
        done = subprocess.run(["python3", str(main), *raw["args"]], cwd=tmp, capture_output=True)
        return done.stdout.decode(), done.stderr.decode(), done.returncode


def phases_holding(kind: str, phase: int, raw: dict) -> list[int]:
    """The reference phases under which this case or example must hold."""
    holding = []
    for n in PHASES:
        if n < phase:
            continue
        if kind == "hid" and f"phase{phase}/{raw['name']}" in SUPERSEDES.get(n, []):
            break
        if kind == "ex" and f"{raw['name']}.json" in REMOVED.get(n, []):
            break
        holding.append(n)
    return holding


def main() -> None:
    sys.path.insert(0, str(Path(__file__).parent))
    sys.modules["gen"] = sys.modules["__main__"]
    for module in sorted(Path(__file__).parent.glob("cases_*.py")):
        __import__(module.stem)
    for kind in ("ex", "hid"):
        for n in PHASES:
            for old in folder(kind, n).glob("*.json"):
                old.unlink()
    problems = 0
    names: set[str] = set()
    only = set(sys.argv[1:])
    for kind, phase, raw in ALL:
        assert raw["name"] not in names, raw["name"]
        names.add(raw["name"])
        target = folder(kind, phase)
        target.mkdir(parents=True, exist_ok=True)
        if not only or raw["name"] in only or str(phase) in only:
            for n in phases_holding(kind, phase, raw):
                out, err, code = run(n, raw)
                if raw["stdout"] is None:
                    raw["stdout"] = out
                    print(f"--- FILLED {raw['name']} (exit {code}):\n{out}{err}")
                ok = (out == raw["stdout"] and code == raw["exit"]
                      and (raw["stderr_prefix"] is None or err.startswith(raw["stderr_prefix"])))
                if not ok:
                    problems += 1
                    print(f"!!! MISMATCH {kind}{phase} {raw['name']} ref{n}: exit {code}, "
                          f"stdout={out!r}, stderr={err!r}, expected={raw['stdout']!r} "
                          f"{raw['exit']} {raw['stderr_prefix']!r}")
        (target / f"{raw['name']}.json").write_text(json.dumps(raw, indent=2, ensure_ascii=False)
                                                    + "\n")
    for n in PHASES:
        for path, entries, title in (
                (ROOT / "cases" / f"phase{n}" / "SUPERSEDES.txt", SUPERSEDES.get(n),
                 f"# hidden cases that no longer hold at phase {n}"),
                (folder("ex", n).parent / "REMOVE_EXAMPLES.txt", REMOVED.get(n),
                 f"# examples that no longer hold at phase {n}")):
            if entries:  # no comment line: the harness splits these files on whitespace
                path.write_text("".join(e + "\n" for e in entries))
            elif path.exists():
                path.unlink()
    counts: dict[str, int] = {}
    for kind, phase, _ in ALL:
        counts[f"{kind}{phase}"] = counts.get(f"{kind}{phase}", 0) + 1
    print(counts, "problems:", problems)
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
