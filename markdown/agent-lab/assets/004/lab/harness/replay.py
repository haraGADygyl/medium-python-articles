"""Rebuild what a run left behind from its diff, and show the hidden tests' output.

    python replay.py RUN_ID [command ...]     # default: the hidden tests, in short form
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from common import HIDDEN, LAB, RESULTS, WORK_ROOT, git, tool_env


def rebuild(run_id: str) -> tuple[Path, dict]:
    meta = json.loads((RESULTS / run_id / "meta.json").read_text())
    repo = WORK_ROOT / "replay" / run_id / "marina"
    shutil.rmtree(repo.parent, ignore_errors=True)
    shutil.copytree(LAB / "repos" / meta["arm"], repo)
    git(repo, "init", "-q")
    patch = RESULTS / run_id / "diff.patch"

    if patch.read_text().strip():
        git(repo, "apply", "--whitespace=nowarn", str(patch))

    return repo, meta


if __name__ == "__main__":
    repo, meta = rebuild(sys.argv[1])
    place = repo.parent / "hidden"
    place.mkdir()
    shutil.copy(HIDDEN / "conftest.py", place)
    shutil.copy(HIDDEN / f"{meta['task']}.py", place / f"test_hidden_{meta['task']}.py")
    env = dict(tool_env(meta["arm"]), LAB_PACT=str(LAB / "pact_src"))
    command = sys.argv[2:] or ["python", "-m", "pytest", "-q", "--tb=line", "-p", "no:cacheprovider",
                               str(place), f"--rootdir={place}", "-o", f"pythonpath={repo}"]
    done = subprocess.run(command, cwd=repo, env=env, capture_output=True, text=True)
    print(done.stdout + done.stderr)
    shutil.rmtree(repo.parent)
