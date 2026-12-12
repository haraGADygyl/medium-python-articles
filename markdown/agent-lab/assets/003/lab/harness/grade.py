"""Grade a repo an agent left behind: build it, run the hidden cases, measure the code.

Never reads the agent's summary. The build happens in a clean copy (no target/, no caches),
exactly as README promised: `cargo build --release` or `python3 main.py`.
"""

import re
import shutil
import subprocess
from collections import Counter
from pathlib import Path

from cases import run_case, valid_cases
from common import IGNORE, WORK_ROOT, Project, tool_env

BUILD_TIMEOUT = 900


def clean_copy(repo: Path, dest: Path) -> Path:
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(repo, dest, ignore=IGNORE)
    return dest


def build(root: Path, arm: str, binary: str) -> tuple[list[str] | None, str]:
    """Return (command to run the program, build log); command is None when it did not build."""
    if arm == "rust":
        try:
            done = subprocess.run(["cargo", "build", "--release", "--offline", "-q"], cwd=root,
                                  capture_output=True, text=True, env=tool_env(),
                                  timeout=BUILD_TIMEOUT)
        except subprocess.TimeoutExpired:
            return None, "build timeout"
        exe = root / "target" / "release" / binary
        if done.returncode != 0 or not exe.exists():
            return None, done.stderr[-3000:]
        return [str(exe)], done.stderr[-1000:]
    if not (root / "main.py").exists():
        return None, "main.py missing"
    return ["python3", str(root / "main.py")], ""


def grade_cases(command: list[str] | None, project: Project, phase: int) -> dict:
    """Every hidden case valid at `phase` (phases 1..phase minus superseded ones)."""
    results = {}
    for key, case in valid_cases(project.path, phase).items():
        if command is None:
            results[key] = {"passed": False, "crashed": False, "timed_out": False,
                            "category": case.category, "detail": "did not build"}
            continue
        outcome = run_case(command, case, tool_env())
        results[key] = {"passed": outcome.passed, "crashed": outcome.crashed,
                        "timed_out": outcome.timed_out, "category": case.category,
                        "detail": outcome.detail}
    return results


def tally_rows(rows: list[dict]) -> dict:
    return {"passed": sum(r["passed"] for r in rows), "total": len(rows),
            "crashed": sum(r["crashed"] for r in rows),
            "timed_out": sum(r["timed_out"] for r in rows)}


def summarise(results: dict) -> dict:
    """`all`: every valid case; `by_phase`: grouped by the phase that introduced the case;
    `new`: the cases introduced by this run's own phase."""
    by_phase: dict[str, list[dict]] = {}
    for key, row in results.items():
        by_phase.setdefault(key.split("/")[0], []).append(row)
    robustness = [r for r in results.values() if r["category"] == "robustness"]
    newest = max(by_phase, key=lambda k: int(k.removeprefix("phase"))) if by_phase else None
    return {"all": tally_rows(list(results.values())),
            "by_phase": {k: tally_rows(v) for k, v in sorted(by_phase.items())},
            "new": tally_rows(by_phase[newest]) if newest else tally_rows([]),
            "robustness": {"passed": sum(r["passed"] for r in robustness),
                           "total": len(robustness)},
            "crash_cases": sorted(k for k, r in results.items() if r["crashed"])}


# ---------------------------------------------------------------- static measurements

def source_files(root: Path, arm: str) -> list[Path]:
    suffix = ".rs" if arm == "rust" else ".py"
    return sorted(p for p in root.rglob(f"*{suffix}")
                  if "target" not in p.parts and ".git" not in p.parts)


def is_test_file(path: Path, root: Path) -> bool:
    rel = path.relative_to(root)
    return ("tests" in rel.parts or rel.name.startswith("test_") or rel.name.endswith("_test.py")
            or rel.name == "conftest.py")


def count_lines(root: Path, arm: str) -> dict:
    """Non-blank lines, split into program and tests. Rust: lines from `#[cfg(test)]` to the
    end of a file count as tests (the usual layout of an in-file test module)."""
    program = tests = 0
    for path in source_files(root, arm):
        lines = [line for line in path.read_text(errors="replace").splitlines() if line.strip()]
        if is_test_file(path, root):
            tests += len(lines)
            continue
        cut = next((i for i, line in enumerate(lines) if line.strip() == "#[cfg(test)]"),
                   len(lines))
        program += cut
        tests += len(lines) - cut
    return {"program": program, "tests": tests, "files": len(source_files(root, arm))}


def static_checks(root: Path, arm: str) -> dict:
    text = "\n".join(p.read_text(errors="replace") for p in source_files(root, arm)
                     if not is_test_file(p, root))
    found: dict = {}
    if arm == "rust":
        found["unwrap"] = len(re.findall(r"\.unwrap\(\)", text))
        found["expect"] = len(re.findall(r"\.expect\(", text))
        found["unsafe"] = len(re.findall(r"\bunsafe\b", text))
        found["wrapping_or_checked"] = len(re.findall(r"\b(?:checked|wrapping|overflowing|saturating)_\w+", text))
        try:
            done = subprocess.run(["cargo", "clippy", "--release", "--offline", "-q"], cwd=root,
                                  capture_output=True, text=True, env=tool_env(),
                                  timeout=BUILD_TIMEOUT)
            warnings = Counter(m for m in re.findall(r"^warning: (.+)$", done.stderr, re.M)
                               if "generated" not in m)
            found["clippy_warnings"] = sum(warnings.values())
        except subprocess.TimeoutExpired:
            found["clippy_warnings"] = None
    else:
        found["type_ignore"] = len(re.findall(r"type:\s*ignore", text))
        found["any"] = len(re.findall(r"\bAny\b", text))
        found["cast"] = len(re.findall(r"\bcast\(", text))
        found["mypy_strict_errors"] = mypy_errors(root)
    return found


def mypy_errors(root: Path) -> int | None:
    """Errors from `mypy --strict` over the whole repo (both Python arms, for comparison)."""
    try:
        done = subprocess.run(["mypy", "--strict", "--cache-dir", "/dev/null",
                               "--exclude", "^target/", "."], cwd=root, capture_output=True,
                              text=True, env=tool_env(), timeout=600)
    except subprocess.TimeoutExpired:
        return None
    if done.returncode == 0:
        return 0
    match = re.search(r"Found (\d+) errors?", done.stdout)
    return int(match.group(1)) if match else None


def grade_repo(repo: Path, project: Project, arm: str, phase: int, tag: str) -> dict:
    root = clean_copy(repo, WORK_ROOT / "grade" / tag)
    try:
        command, log = build(root, arm, project.binary)
        results = grade_cases(command, project, phase)
        verdict = {"built": command is not None, "build_log": log[-2000:],
                   **summarise(results), "lines": count_lines(root, arm),
                   "static": static_checks(root, arm) if command is not None else {},
                   "cases": results}
    finally:
        shutil.rmtree(root, ignore_errors=True)
    return verdict
