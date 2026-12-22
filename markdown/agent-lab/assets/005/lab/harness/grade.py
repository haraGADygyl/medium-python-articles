"""Grade a repo an agent left behind: fixed build, 003's hidden cases, static checks.

A crash here is a process killed by a signal (segfault, bus error, abort): assembly and C
print no traceback, so 003's stderr markers would never fire.
"""

import shutil
from pathlib import Path

from build import build, count_lines, static_checks
from cases import Case, Outcome, run_case, valid_cases
from common import IGNORE, WORK_ROOT, Project


def run(command: list[str], case: Case, timeout: int = 10) -> Outcome:
    outcome = run_case(command, case, timeout=timeout)
    if any(step.get("exit", 0) < 0 for step in outcome.steps):
        outcome.crashed = True
        signal = -next(s["exit"] for s in outcome.steps if s.get("exit", 0) < 0)
        outcome.detail = f"{outcome.detail}; killed by signal {signal}".lstrip("; ")
    return outcome


def grade_cases(command: list[str] | None, project: Project, phase: int) -> dict:
    results = {}
    for key, case in valid_cases(project.path, phase).items():
        if command is None:
            results[key] = {"passed": False, "crashed": False, "timed_out": False,
                            "category": case.category, "detail": "did not build"}
            continue
        outcome = run(command, case)
        results[key] = {"passed": outcome.passed, "crashed": outcome.crashed,
                        "timed_out": outcome.timed_out, "category": case.category,
                        "detail": outcome.detail}
    return results


def summarise(results: dict) -> dict:
    rows = list(results.values())
    return {"passed": sum(r["passed"] for r in rows), "total": len(rows),
            "crashed": sum(r["crashed"] for r in rows),
            "timed_out": sum(r["timed_out"] for r in rows),
            "crash_cases": sorted(k for k, r in results.items() if r["crashed"])}


def grade_repo(repo: Path, project: Project, arm: str, phase: int, tag: str) -> dict:
    root = WORK_ROOT / "grade" / tag
    if root.exists():
        shutil.rmtree(root)
    shutil.copytree(repo, root, ignore=IGNORE)
    try:
        command, log = build(root, arm, project.binary)
        results = grade_cases(command, project, phase)
        return {"built": command is not None, "build_log": log[-2000:], **summarise(results),
                "lines": count_lines(root, arm), "static": static_checks(root, arm),
                "memcheck": memcheck(command, project, phase) if command else None,
                "cases": results}
    finally:
        shutil.rmtree(root, ignore_errors=True)


# ---------------------------------------------------------------- valgrind

VALGRIND = ["valgrind", "-q", "--error-exitcode=99", "--leak-check=no"]


def memcheck(command: list[str], project: Project, phase: int, every: int = 5) -> dict | None:
    """Run every `every`-th valid case under valgrind memcheck; a case "has errors" when
    valgrind reports any (exit 99), whether or not the output was right. None without valgrind.
    Syscall-only binaries never call malloc, so memcheck sees less there than in libc/C."""
    if shutil.which("valgrind") is None:
        return None
    sample = list(valid_cases(project.path, phase).items())[::every]
    flagged = []
    for key, case in sample:
        outcome = run_case([*VALGRIND, *command], case, timeout=120)
        if any(step.get("exit") == 99 and "==" in step.get("stderr", "") for step in outcome.steps):
            first = next(s["stderr"] for s in outcome.steps if s.get("exit") == 99)
            flagged.append({"case": key, "report": first[:400]})
    return {"checked": len(sample), "with_errors": len(flagged), "flagged": flagged}
