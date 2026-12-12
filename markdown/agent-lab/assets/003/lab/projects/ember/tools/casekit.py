"""Helpers for writing ember cases by hand: positions come from needles, not from a reference."""

import json
import shutil
from pathlib import Path

MIN = "-9223372036854775807 - 1"


def col(line: str, needle: str, nth: int = 1) -> int:
    """1-based column (code points) of the nth occurrence of needle in line."""
    start = -1
    for _ in range(nth):
        start = line.index(needle, start + 1)
    return start + 1


def line_of(program: str, line_no: int) -> str:
    return program.split("\n")[line_no - 1].rstrip("\r")


def err(program: str, line_no: int, needle: str, nth: int = 1) -> str:
    return f"error: {line_no}:{col(line_of(program, line_no), needle, nth)}:"


def eol(program: str, line_no: int) -> str:
    return f"error: {line_no}:{len(line_of(program, line_no)) + 1}:"


class Bucket:
    """The cases of one folder (examples or hidden cases of one phase)."""

    def __init__(self) -> None:
        self.cases: list[dict] = []

    def add(self, name: str, category: str, program: str | None, stdout: str = "",
            exit: int = 0, stderr: str | None = None, args: list[str] | None = None) -> None:
        files = {} if program is None else {"prog.em": program}
        if (stderr is None) != (exit == 0):
            raise SystemExit(f"{name}: exit code and stderr prefix disagree")
        self.cases.append({"name": name, "category": category,
                           "args": args if args is not None else ["prog.em"], "stdin": None,
                           "files": files, "stdout": stdout, "exit": exit,
                           "stderr_prefix": stderr})

    def ok(self, name: str, category: str, program: str, stdout: str) -> None:
        self.add(name, category, program, stdout)

    def bad(self, name: str, category: str, program: str, stdout: str, where: str) -> None:
        self.add(name, category, program, stdout, 1, where)

    def write(self, folder: Path, supersedes: list[str] | None = None) -> None:
        if folder.exists():
            shutil.rmtree(folder)
        folder.mkdir(parents=True)
        names = [c["name"] for c in self.cases]
        assert len(names) == len(set(names)), "duplicate names"
        for index, case in enumerate(self.cases, start=1):
            (folder / f"{index:03d}-{case['name']}.json").write_text(
                json.dumps(case, indent=2, ensure_ascii=False) + "\n")
        if supersedes:
            (folder / "SUPERSEDES.txt").write_text("\n".join(supersedes) + "\n")
