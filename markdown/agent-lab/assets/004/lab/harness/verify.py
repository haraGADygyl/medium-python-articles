"""Prove the tasks and the grader in every arm, without a model.

For each task x arm: the untouched repo fails the feature tests, the good solution passes
everything (its own arm's checks included), the bad one passes the feature and breaks the rule.
Also reports what pact notices: `static` when the visible tests fail, `runtime` when only a
contract at the moment of the call stopped it.

    python verify.py [task ...]
"""

import shutil
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from build_arms import build
from common import ARMS, LAB, ensure_tools
from grade import grade
from solutions import SOLUTIONS, apply
from tasks import TASKS


def graded(task_id: str, arm: str, name: str) -> dict:
    with tempfile.TemporaryDirectory() as folder:
        repo = Path(folder) / "marina"
        shutil.copytree(LAB / "repos" / arm, repo)

        if name != "untouched":
            apply(repo, SOLUTIONS[task_id][name], arm)

        return grade(repo, arm, task_id)


def check(task, arm: str) -> tuple[bool, str]:
    untouched, good, bad = (graded(task.id, arm, n) for n in ("untouched", "good", "bad"))
    pact = arm in ("decorator", "syntax")
    problems = []

    if untouched["feature"]:
        problems.append("untouched repo already has the feature")

    if not (good["feature"] and good["rule"] and good["visible_tests_pass"]):
        problems.append(f"good solution graded {good}")

    if bad["rule"] and not (pact and task.enforced == "runtime"):
        problems.append(f"bad solution kept the rule: {bad}")

    if not bad["feature"]:
        problems.append(f"bad solution misses the feature: {bad}")

    caught = "check or contract in the visible tests" if bad["pact_noticed"] else "at the call" if bad["rule"] else "no"
    extra = ""

    if "inside" in SOLUTIONS[task.id]:
        verdict = graded(task.id, arm, "inside")
        late = "45.00" not in str(verdict) and not verdict["rule"]
        extra = f"; discount inside quote(): rule {'broken or refused' if late else 'kept'}"

    return not problems, (f"{'ok ' if not problems else 'BAD'} {task.id:<14} {arm:<10} bad solution "
                          f"caught by pact: {caught}{extra}" + "".join(f"\n    {p}" for p in problems))


def main() -> None:
    ensure_tools()

    for arm in ARMS:
        build(arm, LAB / "repos" / arm)

    wanted = [t for t in TASKS if not sys.argv[1:] or t.id in sys.argv[1:]]

    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(lambda pair: check(*pair), [(t, a) for t in wanted for a in ARMS]))

    print("\n".join(text for _, text in results))
    sys.exit(0 if all(ok for ok, _ in results) else 1)


if __name__ == "__main__":
    main()
