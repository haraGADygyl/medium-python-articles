"""Check the backlog against the seed repo, with no model calls.

Every hidden test must fail on the seed (the issue isn't already done), every mutant must
apply to the seed and survive the seed's tests (the missing test is really missing), and the
seed itself must be green.
"""

import shutil
import tempfile
from pathlib import Path

from common import SEED, hidden_passes, load_issues, mutant_caught, suite_passes


def main() -> None:
    work = Path(tempfile.mkdtemp()) / "lendshelf"
    shutil.copytree(SEED, work, ignore=shutil.ignore_patterns(".git", "__pycache__", ".*_cache"))
    assert suite_passes(work), "seed suite is red"
    problems = []
    for issue in load_issues():
        if issue.mutant:
            caught = mutant_caught(work, issue.mutant)
            if caught is None:
                problems.append(f"#{issue.number}: mutant does not apply")
            elif caught:
                problems.append(f"#{issue.number}: seed tests already catch the mutant")
        else:
            passed, out = hidden_passes(work, issue.number)
            if passed:
                problems.append(f"#{issue.number}: hidden test already passes on the seed")
            elif "error" in out.lower() and "SyntaxError" in out:
                problems.append(f"#{issue.number}: hidden test has a syntax error")
    shutil.rmtree(work.parent)
    print("\n".join(problems) or "all 100 issues verified")


if __name__ == "__main__":
    main()
