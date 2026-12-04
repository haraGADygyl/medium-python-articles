"""Shared paths and the issue list."""

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

LAB = Path(__file__).resolve().parent.parent
SEED = LAB / "lendshelf"
TASKS = LAB / "tasks"
HIDDEN = TASKS / "hidden"
VENV_BIN = LAB / ".venv" / "bin"
RUNS = LAB / "runs"
REPO = "haraGADygyl/lendshelf"

sys.path.insert(0, str(TASKS))
from issues_bugs import BUGS  # noqa: E402
from issues_features import FEATURES  # noqa: E402
from issues_rest import DOCS, REFACTORS, TESTS  # noqa: E402


@dataclass(frozen=True)
class Issue:
    number: int
    kind: str
    title: str
    body: str
    mutant: tuple[str, str, str] | None = None


def load_issues() -> list[Issue]:
    issues = [Issue(n, "bug", t, b) for n, t, b in BUGS]
    issues += [Issue(n, "feature", t, b) for n, t, b in FEATURES]
    issues += [Issue(n, "tests", t, b, m) for n, t, b, m in TESTS]
    issues += [Issue(n, "docs", t, b) for n, t, b in DOCS]
    issues += [Issue(n, "refactor", t, b) for n, t, b in REFACTORS]
    assert [i.number for i in issues] == list(range(1, 101))
    return issues


def tool_env() -> dict[str, str]:
    env = dict(os.environ)
    env["PATH"] = f"{VENV_BIN}:{env['PATH']}"
    env.pop("VIRTUAL_ENV", None)
    return env


def sh(cwd: Path, *cmd: str, check: bool = False) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=cwd, env=tool_env(), capture_output=True, text=True,
                          check=check)


def suite_passes(repo: Path) -> bool:
    return sh(repo, "pytest", "-q", "-p", "no:cacheprovider").returncode == 0


def hidden_passes(repo: Path, number: int) -> tuple[bool, str]:
    """Copy the hidden test in, run only it, remove it again."""
    target = repo / "tests" / f"test_hidden_{number:03d}.py"
    shutil.copy(HIDDEN / f"{number:03d}.py", target)
    try:
        done = sh(repo, "pytest", "-q", "-p", "no:cacheprovider", str(target))
    finally:
        target.unlink()
    return done.returncode == 0, done.stdout[-1500:]


def mutant_caught(repo: Path, mutant: tuple[str, str, str]) -> bool | None:
    """True if the repo's own tests fail with the mutant applied; None if it can't apply."""
    path, old, new = mutant
    source = repo / path
    text = source.read_text()
    if old not in text:
        return None
    source.write_text(text.replace(old, new, 1))
    try:
        return not suite_passes(repo)
    finally:
        source.write_text(text)
