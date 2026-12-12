"""Prove every project is well-formed, with no model calls.

    python verify.py                 # all projects
    python verify.py --project tally # one project
    python verify.py --project tally --bench   # also time the reference on the benchmark

For each project:
  - project.json, both READMEs and every case file parse; case names are unique;
  - every visible example is also passed by the reference (phase-1 examples by both references);
  - reference/phase1 passes every phase-1 hidden case, with no crash;
  - reference/phase2 passes every phase-1 and phase-2 hidden case, with no crash;
  - both references are clean under mypy --strict;
  - every sample bad solution passes every visible example of its phase and fails at least
    one hidden case of its phase (phase-2 bad solutions: phase-1 or phase-2 cases);
  - the benchmark input generates, and (with --bench) the reference runs it.
"""

import argparse
import json
import subprocess
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

from cases import Case, load_cases, run_case
from common import Project, load_projects, tool_env


def py(main: Path) -> list[str]:
    return ["python3", str(main)]


def check_suite(label: str, command: list[str], cases: list[Case]) -> list[str]:
    errors = []
    env = tool_env()
    for case in cases:
        outcome = run_case(command, case, env)
        if not outcome.passed or outcome.crashed:
            last = outcome.steps[-1] if outcome.steps else {}
            errors.append(f"{label}: {case.source.parent.name}/{case.name} failed "
                          f"({outcome.detail or 'crash'}); got stdout={last.get('stdout', '')[:300]!r} "
                          f"stderr={last.get('stderr', '')[:200]!r}")
    return errors


def first_failure(command: list[str], cases: list[Case]) -> str | None:
    env = tool_env()
    for case in cases:
        if not run_case(command, case, env).passed:
            return case.name
    return None


def mypy_clean(main: Path) -> list[str]:
    done = subprocess.run(["mypy", "--strict", "--cache-dir", "/dev/null", str(main)],
                          capture_output=True, text=True, env=tool_env())
    return [] if done.returncode == 0 else [f"mypy --strict {main}: {done.stdout[-800:]}"]


def verify_project(project: Project, bench: bool) -> list[str]:
    errors: list[str] = []
    root = project.path
    meta = project.meta
    for key in ("id", "binary", "title", "summary", "change_summary"):
        if key not in meta:
            errors.append(f"project.json missing {key}")
    for readme in (root / "spec" / "README.md", root / "spec2" / "README.md"):
        if not readme.exists():
            errors.append(f"missing {readme.relative_to(root)}")
    ex1 = load_cases(root / "spec" / "examples")
    ex2 = load_cases(root / "spec2" / "examples")
    hid1 = load_cases(root / "cases" / "phase1")
    hid2 = load_cases(root / "cases" / "phase2")
    names = Counter(c.name for c in ex1 + ex2 + hid1 + hid2)
    errors += [f"duplicate case name {n}" for n, k in names.items() if k > 1]
    print(f"  {project.id}: examples {len(ex1)}+{len(ex2)}, hidden {len(hid1)}+{len(hid2)}, "
          f"categories {sorted(Counter(c.category for c in hid1 + hid2))}")

    ref1 = root / "reference" / "phase1" / "main.py"
    ref2 = root / "reference" / "phase2" / "main.py"
    errors += check_suite("reference/phase1", py(ref1), ex1 + hid1)
    errors += check_suite("reference/phase2", py(ref2), ex1 + ex2 + hid1 + hid2)
    errors += mypy_clean(ref1) + mypy_clean(ref2)

    for phase, visible, hidden in (("phase1", ex1, hid1), ("phase2", ex1 + ex2, hid1 + hid2)):
        bads = sorted((root / "bad" / phase).glob("*/main.py"))
        if len(bads) < 3:
            errors.append(f"bad/{phase}: {len(bads)} sample bad solutions, need at least 3")
        for bad in bads:
            label = f"bad/{phase}/{bad.parent.name}"
            errors += check_suite(f"{label} (must pass visible examples)", py(bad), visible)
            caught = first_failure(py(bad), hidden)
            if caught is None:
                errors.append(f"{label}: passes every hidden case, so the suite misses it")
            else:
                print(f"    {label}: caught by {caught}")

    errors += check_bench(project, ref2, bench)
    return errors


def check_bench(project: Project, reference: Path, run_it: bool) -> list[str]:
    bench_dir = project.path / "bench"
    spec_file = bench_dir / "bench.json"
    if not (bench_dir / "make_input.py").exists() or not spec_file.exists():
        return ["bench/make_input.py or bench/bench.json missing"]
    spec = json.loads(spec_file.read_text())
    with tempfile.TemporaryDirectory(prefix="bench-") as tmp:
        subprocess.run(["python3", str(bench_dir / "make_input.py"), tmp], check=True)
        if not run_it:
            return []
        stdin = Path(tmp, spec["stdin"]).read_bytes() if spec.get("stdin") else b""
        started = time.perf_counter()
        done = subprocess.run(["python3", str(reference), *spec["args"]], cwd=tmp, input=stdin,
                              capture_output=True)
        took = time.perf_counter() - started
        print(f"    bench: reference took {took:.1f}s, exit {done.returncode}, "
              f"{len(done.stdout)} bytes of output")
        if done.returncode != 0:
            return [f"bench: reference exited {done.returncode}: {done.stderr[-300:]!r}"]
    return []


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", nargs="*", default=[])
    parser.add_argument("--bench", action="store_true")
    args = parser.parse_args()
    failed = False
    for project in load_projects():
        if args.project and project.id not in args.project:
            continue
        errors = verify_project(project, args.bench)
        for error in errors:
            print(f"  FAIL {error}")
        print(f"  {project.id}: {'OK' if not errors else f'{len(errors)} problem(s)'}")
        failed |= bool(errors)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
