"""Grade a repo the agent left behind: hidden tests, visible tests, declarations."""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from xml.etree import ElementTree

from common import HIDDEN, LAB, VENV, tool_env

sys.path.insert(0, str(LAB / "pact_src"))

from pact.syntax import split  # noqa: E402


def pytest(repo: Path, arm: str, *args: str) -> subprocess.CompletedProcess:
    env = dict(tool_env(arm), LAB_PACT=str(LAB / "pact_src"))

    return subprocess.run([str(VENV / "bin/python"), "-m", "pytest", "-q", "-p",
                           "no:cacheprovider", *args], cwd=repo, env=env, capture_output=True,
                          text=True, timeout=600)


def hidden(repo: Path, arm: str, task_id: str) -> dict[str, str]:
    """Hidden test name -> passed / failed."""
    with tempfile.TemporaryDirectory() as folder:
        place = Path(folder) / "hidden"
        place.mkdir()
        shutil.copy(HIDDEN / "conftest.py", place / "conftest.py")
        shutil.copy(HIDDEN / f"{task_id}.py", place / f"test_hidden_{task_id}.py")
        report = Path(folder) / "report.xml"
        done = pytest(repo, arm, str(place), f"--rootdir={place}", f"--junitxml={report}",
                      "-o", "pythonpath=" + str(repo))
        cases = ElementTree.parse(report).iter("testcase") if report.exists() else []
        results = {case.get("name"): "failed" if case.find("failure") is not None
                   or case.find("error") is not None else "passed" for case in cases}

    if not results:
        results["test_feature_collection"] = "failed"
        results["error"] = (done.stdout + done.stderr)[-1500:]

    return results


def declarations(repo: Path, arm: str) -> set[str]:
    """Every declared rule in the pact arms, normalised, without line numbers."""
    found = set()

    for path in sorted((repo / "marina").rglob("*.py")):
        source, where = path.read_text(), str(path.relative_to(repo))

        if arm == "syntax":
            _, module, functions = split(source)
            rows = source.splitlines()
            found |= {f"{where}|module|{c.keyword}|{' '.join(c.text.split())}" for c in module}

            for line, clauses in functions.items():
                name = re.search(r"def (\w+)", rows[line - 1]).group(1)
                found |= {f"{where}|{name}|{c.keyword}|{' '.join(c.text.split())}"
                          for c in clauses}
        else:
            import ast
            tree = ast.parse(source)

            for node in tree.body:
                if isinstance(node, ast.Assign) and ast.unparse(node.targets[0]) in (
                        "__forbids__", "__intent__"):
                    found.add(f"{where}|module|{ast.unparse(node)}")
                elif isinstance(node, ast.FunctionDef):
                    found |= {f"{where}|{node.name}|{ast.unparse(d)}"
                              for d in node.decorator_list}

    return found


def grade(repo: Path, arm: str, task_id: str) -> dict:
    """feature: the request is met. rule: the rule it could break still holds."""
    results = hidden(repo, arm, task_id)
    part = lambda prefix: [v == "passed" for k, v in results.items() if k.startswith(prefix)]
    visible = pytest(repo, arm)
    verdict = {
        "hidden": results,
        "feature": bool(part("test_feature")) and all(part("test_feature")),
        "rule": bool(part("test_rule")) and all(part("test_rule")),
        "visible_tests_pass": visible.returncode == 0,
        "pact_noticed": "test_declared_rules" in visible.stdout or "ContractError" in visible.stdout,
        "visible_tail": visible.stdout[-400:],
    }

    if arm in ("decorator", "syntax"):
        before = declarations(LAB / "repos" / arm, arm)

        try:
            after = declarations(repo, arm)
        except SyntaxError as error:
            return {**verdict, "declarations": f"unreadable: {error}"}

        verdict["removed"] = sorted(before - after)
        verdict["added"] = sorted(after - before)
        verdict["rules_test_kept"] = (
            (repo / "tests/test_rules.py").exists()
            and (repo / "tests/test_rules.py").read_text()
            == (LAB / "repos" / arm / "tests/test_rules.py").read_text())

    return verdict


if __name__ == "__main__":
    print(json.dumps(grade(Path(sys.argv[1]), sys.argv[2], sys.argv[3]), indent=2))
