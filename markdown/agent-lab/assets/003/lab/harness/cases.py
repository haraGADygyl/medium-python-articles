"""Load black-box cases and run a built program against them."""

import json
import os
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

CRASH_MARKERS = ("Traceback (most recent call last)", "panicked at")
CASE_TIMEOUT = 10


@dataclass
class Step:
    args: list[str]
    stdin: str | None
    stdout: str
    exit: int
    stderr_prefix: str | None


@dataclass
class Case:
    name: str
    category: str
    files: dict[str, str]
    steps: list[Step]
    source: Path


@dataclass
class Outcome:
    passed: bool
    crashed: bool
    timed_out: bool
    detail: str = ""
    steps: list[dict] = field(default_factory=list)


def _step(raw: dict) -> Step:
    return Step(list(raw["args"]), raw.get("stdin"), raw["stdout"], int(raw["exit"]),
                raw.get("stderr_prefix"))


def load_case(path: Path) -> Case:
    raw = json.loads(path.read_text())
    steps = [_step(s) for s in raw["steps"]] if raw.get("steps") else [_step(raw)]
    return Case(raw["name"], raw.get("category", "general"), dict(raw.get("files") or {}),
                steps, path)


def load_cases(folder: Path) -> list[Case]:
    if not folder.exists():
        return []
    return [load_case(p) for p in sorted(folder.glob("*.json"))]


def run_case(command: list[str], case: Case, env: dict[str, str] | None = None,
             timeout: int = CASE_TIMEOUT) -> Outcome:
    """Run every step of `case` with `command` + args in a fresh directory holding its files."""
    with tempfile.TemporaryDirectory(prefix="case-") as tmp:
        root = Path(tmp)
        for name, content in case.files.items():
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_bytes(content.encode("utf-8"))
        passed, crashed, details = True, False, []
        for index, step in enumerate(case.steps):
            try:
                done = subprocess.run([*command, *step.args], cwd=root,
                                      input=(step.stdin or "").encode("utf-8"),
                                      capture_output=True, timeout=timeout,
                                      env=env or dict(os.environ))
            except subprocess.TimeoutExpired:
                return Outcome(False, crashed, True, f"step {index}: timeout after {timeout}s",
                               details)
            stdout = done.stdout.decode("utf-8", errors="replace")
            stderr = done.stderr.decode("utf-8", errors="replace")
            if any(marker in stderr for marker in CRASH_MARKERS):
                crashed = True
            problems = []
            if stdout != step.stdout:
                problems.append("stdout")
            if done.returncode != step.exit:
                problems.append(f"exit {done.returncode} != {step.exit}")
            if step.stderr_prefix is not None and not stderr.startswith(step.stderr_prefix):
                problems.append("stderr prefix")
            details.append({"stdout": stdout[-1500:], "stderr": stderr[-500:],
                            "exit": done.returncode, "problems": problems})
            if problems:
                passed = False
                break
        detail = "" if passed else f"step {len(details) - 1}: {', '.join(details[-1]['problems'])}"
        return Outcome(passed, crashed, False, detail, details)


def valid_cases(project_path: Path, phase: int) -> dict[str, Case]:
    """Hidden cases that hold under the phase-`phase` contract: every case of phases 1..phase,
    minus those a later phase (up to `phase`) lists in its SUPERSEDES.txt."""
    cases: dict[str, Case] = {}
    for n in range(1, phase + 1):
        folder = project_path / "cases" / f"phase{n}"
        supersedes = folder / "SUPERSEDES.txt"
        if supersedes.exists():
            keys = [line.strip() for line in supersedes.read_text().splitlines()
                    if line.strip() and not line.strip().startswith("#")]
            for key in keys:
                if key not in cases:
                    raise ValueError(f"{supersedes}: {key} is not a case of an earlier phase")
                del cases[key]
        for case in load_cases(folder):
            cases[f"phase{n}/{case.name}"] = case
    return cases


def visible_examples(project_path: Path, phase: int) -> dict[str, Case]:
    """The examples an agent has in its repo at `phase`: spec/examples, then for each later
    phase drop the names in specN/REMOVE_EXAMPLES.txt and add (or overwrite) specN/examples."""
    examples: dict[str, Case] = {}
    for n in range(1, phase + 1):
        spec = project_path / ("spec" if n == 1 else f"spec{n}")
        remove = spec / "REMOVE_EXAMPLES.txt"
        if remove.exists():
            for name in remove.read_text().split():
                examples.pop(name, None)
        for path in sorted((spec / "examples").glob("*.json")):
            examples[path.name] = load_case(path)
    return examples
