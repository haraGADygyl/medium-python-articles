"""Time saved versions of a run's program on the large input: was the first complete draft slow?

    python version_bench.py fable-none-stash-r1 fable-none-stash-r2 ...

Times the first version that passes at least half the hidden cases, and the last one. Writes
version_bench.json next to each run. Runs one program at a time.
"""

import json
import shutil
import sys

from common import RESULTS, WORK_ROOT, load_projects
from bench import bench_input, measure  # 003's
from replay import versions


def main() -> None:
    projects = {p.id: p for p in load_projects()}
    for run in sys.argv[1:]:
        folder = RESULTS / run
        replay = json.loads((folder / "replay.json").read_text())
        found = versions(folder)
        first = next(i for i, v in enumerate(replay["versions"]) if v["passed"] >= replay["total"] / 2)
        data, spec, expected = bench_input(projects[run.split("-")[2]])
        rows = []
        for index in dict.fromkeys((first, len(found) - 1)):
            work = WORK_ROOT / "versions" / run
            shutil.rmtree(work, ignore_errors=True)
            for name, text in found[index]["files"].items():
                (work / name).parent.mkdir(parents=True, exist_ok=True)
                (work / name).write_text(text)
            result = measure(["python3", str(work / "main.py")], data, spec, expected)
            rows.append({"version": index + 1, "of": len(found), "t": found[index]["t"],
                         "passed": replay["versions"][index]["passed"], **result})
            shutil.rmtree(work, ignore_errors=True)
        (folder / "version_bench.json").write_text(json.dumps(rows, indent=2))
        print(run, [(f"v{r['version']}/{r['of']}", f"{r['t'] / 60:.1f} min", r.get("wall_s", "TIMEOUT"),
                     f"{r['passed']}/{replay['total']}") for r in rows], flush=True)


if __name__ == "__main__":
    main()
