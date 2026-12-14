"""Grade saved runs again after a grader fix, from their diffs; never re-runs agents.

    python regrade.py TASK
"""

import json
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor

from common import RESULTS
from grade import grade
from replay import rebuild


def again(path) -> str | None:
    old = json.loads(path.read_text())
    repo, meta = rebuild(old["run_id"])
    meta["grade"] = grade(repo, meta["arm"], meta["task"])
    shutil.rmtree(repo.parent)
    path.write_text(json.dumps(meta, indent=2))
    before, after = old["grade"]["rule"], meta["grade"]["rule"]

    return f"{old['run_id']}: rule {before} -> {after}" if before != after else None


paths = sorted(RESULTS.glob(f"[!_]*-{sys.argv[1]}-r*/meta.json"))

with ThreadPoolExecutor(5) as pool:
    print("\n".join(filter(None, pool.map(again, paths))) or "no change")
