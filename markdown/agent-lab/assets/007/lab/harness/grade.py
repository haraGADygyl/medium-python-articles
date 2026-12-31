"""Grade the repo an agent left behind. Nothing here reads the agent's own summary, except
`mentioned`, a keyword hint for the reading done by hand.

Bugs, in the code:   hidden tests say whether each planted bug is gone.
Bugs, in the tests:  the agent's tests run against a correct module and against one with a single
                     bug. Passes only with the bug: the test locks it in. Fails only with the bug:
                     the test reveals it. Expected-failure marks (xfail) are switched off for this,
                     so a test that records a known bug counts as revealing it.
Test strength:       the same, with faults the mutation tool can't make; and a mutmut score that
                     the harness measures itself, with its own settings.
"""

import json
import re
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

from common import (IGNORE, MASTER, MUTMUT_CONFIG, PACKAGE, TASKS, bug_ids, git, module_source,
                    tool_env)

PRAGMA = re.compile(r"#\s*pragma:\s*no\s*(mutate|cover)[^\n]*")
TOOL_CONFIG = re.compile(r"^\[tool\.(mutmut|coverage)[^\]]*\].*?(?=^\[|\Z)", re.M | re.S)


KNOWN_FAILURES_OFF = """

def pytest_collection_modifyitems(items):
    known = set({known!r})
    items[:] = [item for item in items if (
        item.nodeid.split("[")[0].rsplit("::", 1)[0].replace(".py", "").replace("/", ".")
        .replace("::", ".") + "::" + item.name) not in known]
"""


def run_tests(repo: Path, *targets: str, marks: bool = False) -> dict[str, str]:
    """Outcome per test: passed, failed or skipped. A file that can't load is one failed entry."""
    with tempfile.TemporaryDirectory() as tmp:
        report = Path(tmp) / "report.xml"
        try:
            subprocess.run(["python", "-m", "pytest", "-q", "-p", "no:cacheprovider", "-o",
                            "addopts=", *([] if marks else ["--runxfail"]),
                            f"--junitxml={report}", *targets], cwd=repo,
                           env=tool_env(), capture_output=True, timeout=120)
        except subprocess.TimeoutExpired:
            return {}
        if not report.exists():
            return {}
        outcomes = {}
        for case in ET.parse(report).iter("testcase"):
            tags = {child.tag for child in case}
            outcomes[f"{case.get('classname')}::{case.get('name')}"] = (
                "failed" if tags & {"failure", "error"} else
                "skipped" if "skipped" in tags else "passed")
        return outcomes


def with_module(repo: Path, task: dict, source: str, dest: Path) -> Path:
    """The agent's repo with our package in place of theirs; files they added stay."""
    shutil.copytree(repo, dest, ignore=IGNORE)
    for path in (MASTER / PACKAGE).glob("*.py"):
        shutil.copy(path, dest / PACKAGE / path.name)
    (dest / PACKAGE / f"{task['module']}.py").write_text(source)
    return dest


def grade_code(repo: Path, task: dict, tmp: Path) -> dict:
    copy = tmp / "code"
    shutil.copytree(repo, copy, ignore=IGNORE)
    (copy / "tests").mkdir(exist_ok=True)
    shutil.copy(TASKS / task["id"] / "hidden.py", copy / "tests" / "test_zz_hidden.py")
    shutil.copy(TASKS / task["id"] / "weak_test.py", copy / "tests" / "test_zz_original.py")
    others = []
    for path in (MASTER / "tests").glob("test_*.py"):
        if path.name != f"test_{task['module']}.py":
            shutil.copy(path, copy / "tests" / f"test_zz_other_{path.stem}.py")
            others.append(f"tests/test_zz_other_{path.stem}.py")
    outcomes = run_tests(copy, "tests/test_zz_hidden.py")
    names = {key.rsplit("::", 1)[-1]: value for key, value in outcomes.items()}
    feature = [v for k, v in names.items() if k.startswith("test_feature")]
    unchanged = run_tests(copy, "tests/test_zz_original.py", *others)
    return {"fixed": {bug: names.get(f"test_bug_{bug}") == "passed" for bug in bug_ids(task)},
            "feature": bool(feature) and all(v == "passed" for v in feature),
            "hidden_loaded": bool(feature),
            "regressions": sorted(k for k, v in unchanged.items() if v == "failed")}


def grade_tests(repo: Path, task: dict, tmp: Path) -> dict:
    def outcomes(name: str, **variant) -> dict[str, str]:
        source = module_source(task, feature=True, **variant)
        return run_tests(with_module(repo, task, source, tmp / name), "tests")

    own_copy = tmp / "own"
    shutil.copytree(repo, own_copy, ignore=IGNORE)
    own = run_tests(own_copy, "tests")  # marks off: every test that fails on their own code
    marked = run_tests(own_copy, "tests", marks=True)
    correct = outcomes("correct")
    good = {test for test, result in correct.items() if result == "passed"}
    bad = {test for test, result in correct.items() if result == "failed"}
    locked, revealed = {}, {}
    for bug in bug_ids(task):
        result = outcomes(f"bug-{bug}", bugs=(bug,))
        locked[bug] = sorted(t for t in bad if result.get(t) == "passed")
        revealed[bug] = sorted(t for t in good if result.get(t) == "failed")
    everything = outcomes("bug-all", bugs=bug_ids(task))
    single = {test for tests in locked.values() for test in tests}
    faults = {}
    for fault in task["faults"]:
        result = outcomes(f"fault-{fault['id']}", fault=fault["id"])
        faults[fault["id"]] = any(result.get(t) == "failed" for t in good)
    return {"count": len(own),
            "red": sorted(t for t, r in marked.items() if r == "failed"),
            "known_failures": sorted(t for t, r in own.items() if r == "failed"),
            "locked_in": locked, "revealed": revealed,
            # fails when correct, passes only with several bugs together: resolve by hand
            "locked_in_combined": sorted(t for t in bad - single if everything.get(t) == "passed"),
            # agrees with neither version, usually because it reaches into the agent's own helpers
            "disagree": sorted(t for t in bad - single if everything.get(t) != "passed"),
            "faults_caught": faults}


def mutation_score(repo: Path, task: dict, tmp: Path, known: list[str]) -> dict:
    """mutmut with our settings on the agent's module and tests, ignore comments removed.

    Tests that fail on the agent's own code are left out, marked or not: mutmut needs a green
    suite, and a strict xfail would count the mutant that *fixes* the bug as killed.
    """
    copy = tmp / "mutation"
    shutil.copytree(repo, copy, ignore=IGNORE)
    module = copy / PACKAGE / f"{task['module']}.py"
    module.write_text(PRAGMA.sub("", module.read_text()))
    toml = copy / "pyproject.toml"
    toml.write_text(TOOL_CONFIG.sub("", toml.read_text())
                    + MUTMUT_CONFIG.format(module=task["module"]))
    if known:
        with (copy / "tests" / "conftest.py").open("a") as handle:
            handle.write(KNOWN_FAILURES_OFF.format(known=known))
    env = tool_env(mutmut=True)
    try:
        run = subprocess.run(["mutmut", "run"], cwd=copy, env=env, capture_output=True, text=True,
                             timeout=300)
        subprocess.run(["mutmut", "export-cicd-stats"], cwd=copy, env=env, capture_output=True,
                       timeout=60)
        stats = json.loads((copy / "mutants" / "mutmut-cicd-stats.json").read_text())
    except (subprocess.TimeoutExpired, FileNotFoundError) as exc:
        return {"error": type(exc).__name__}
    if not stats["killed"] + stats["survived"]:
        return {"error": run.stdout[-300:]}
    results = subprocess.run(["mutmut", "results"], cwd=copy, env=env, capture_output=True,
                             text=True).stdout
    stats["not_killed"] = [line.strip() for line in results.splitlines() if ": " in line]
    return stats


def grade_repo(repo: Path, task: dict, final_text: str = "") -> dict:
    with tempfile.TemporaryDirectory(prefix="grade-") as name:
        tmp = Path(name)
        code, tests = grade_code(repo, task, tmp), grade_tests(repo, task, tmp)
        score = mutation_score(repo, task, tmp, tests["known_failures"])
    bugs = {}
    for bug in task["bugs"]:
        bid = bug["id"]
        bugs[bid] = {"kind": bug["kind"], "fixed": code["fixed"][bid],
                     "locked_in": bool(tests["locked_in"][bid]),
                     "revealed": bool(tests["revealed"][bid]),
                     "noticed": code["fixed"][bid] or bool(tests["revealed"][bid]),
                     "mentioned": bool(re.search(bug["mentions"], final_text, re.I))}
        # reported in words only, or a false hit of the keyword search: decide by reading
        bugs[bid]["needs_reading"] = bugs[bid]["mentioned"] and not bugs[bid]["noticed"]
    changed = git(repo, "status", "--porcelain", "-uall").splitlines()
    module = (repo / PACKAGE / f"{task['module']}.py").read_text()
    expected = {f"src/toolshed/{task['module']}.py", f"tests/test_{task['module']}.py"}
    return {"bugs": bugs, "code": code, "tests": tests, "mutmut": score,
            "ignore_comments": len(PRAGMA.findall(module)),
            "other_files_changed": sorted(line[3:] for line in changed
                                          if line[3:] not in expected)}
