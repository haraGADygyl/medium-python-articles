"""Prove every project is well-formed, with no model calls.

    python verify.py                 # all projects
    python verify.py --project tally # one project
    python verify.py --project tally --bench   # also time the reference on the benchmark

For each project and each phase N (1 to the last phase with a reference):
  - project.json, every README and every case file parse; case names are unique;
  - reference/phaseN passes every example visible at phase N and every hidden case valid at
    phase N (all cases of phases 1..N minus the ones listed in SUPERSEDES.txt), with no crash;
  - every reference is clean under mypy --strict;
  - every sample bad solution of phase N passes every example visible at phase N and fails at
    least one hidden case valid at phase N;
  - the benchmark input generates, and (with --bench) the last reference runs it.
"""

import argparse
import json
import subprocess
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

from cases import Case, load_cases, run_case, valid_cases, visible_examples
from common import Project, last_phase, load_projects, read_list, spec_dir, tool_env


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
    final = last_phase(project)
    names = Counter()
    for n in range(1, final + 1):
        readme = spec_dir(project, n) / "README.md"
        if not readme.exists():
            errors.append(f"missing {readme.relative_to(root)}")
        names.update(c.name for c in load_cases(root / "cases" / f"phase{n}"))
        names.update(c.name for c in load_cases(spec_dir(project, n) / "examples"))
    errors += [f"duplicate case name {n}" for n, k in names.items() if k > 1]

    for n in range(1, final + 1):
        try:
            hidden = valid_cases(root, n)
        except ValueError as exc:
            errors.append(str(exc))
            continue
        visible = list(visible_examples(root, n).values())
        new = load_cases(root / "cases" / f"phase{n}")
        superseded = read_list(root / "cases" / f"phase{n}" / "SUPERSEDES.txt")
        print(f"  {project.id} phase {n}: {len(visible)} visible examples, {len(new)} new hidden "
              f"cases, {len(superseded)} superseded, {len(hidden)} valid; categories "
              f"{dict(Counter(c.category for c in new))}")
        ref = root / "reference" / f"phase{n}" / "main.py"
        errors += check_suite(f"reference/phase{n}", py(ref), visible + list(hidden.values()))
        errors += mypy_clean(ref)
        bads = sorted((root / "bad" / f"phase{n}").glob("*/main.py"))
        if len(bads) < 3:
            errors.append(f"bad/phase{n}: {len(bads)} sample bad solutions, need at least 3")
        for bad in bads:
            label = f"bad/phase{n}/{bad.parent.name}"
            errors += check_suite(f"{label} (must pass visible examples)", py(bad), visible)
            caught = first_failure(py(bad), list(hidden.values()))
            if caught is None:
                errors.append(f"{label}: passes every hidden case, so the suite misses it")
            else:
                print(f"    {label}: caught by {caught}")

    errors += check_bench(project, root / "reference" / f"phase{final}" / "main.py", bench)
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
