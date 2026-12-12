"""Re-grade saved runs from their repo snapshots (repo.tar.gz), never by re-running agents.

Use after fixing the grader or a hidden case. Rewrites meta.json["grade"] in place, keeping the
previous grade under "grade_before" the first time.

    python regrade.py                       # every run
    python regrade.py --runs opus-rust-ember-r1-p2
    python regrade.py --project ember --jobs 6
"""

import argparse
import json
import shutil
import tarfile
from concurrent.futures import ThreadPoolExecutor

from common import RESULTS, WORK_ROOT, load_projects
from grade import grade_repo


def regrade(meta_file, projects) -> str:
    meta = json.loads(meta_file.read_text())
    project = projects[meta["project"]]
    work = WORK_ROOT / "regrade" / meta["run_id"]
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    with tarfile.open(meta_file.with_name("repo.tar.gz")) as archive:
        archive.extractall(work, filter="data")
    verdict = grade_repo(work, project, meta["arm"], meta["phase"], "re-" + meta["run_id"])
    meta.setdefault("grade_before", meta["grade"])
    meta["grade"] = verdict
    meta_file.write_text(json.dumps(meta, indent=2))
    shutil.rmtree(work, ignore_errors=True)
    return f"{meta['run_id']}: {verdict['all']['passed']}/{verdict['all']['total']}"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", nargs="*", default=[])
    parser.add_argument("--project", nargs="*", default=[])
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    projects = {p.id: p for p in load_projects()}
    files = [f for f in sorted(RESULTS.glob("*-p[0-9]/meta.json"))
             if (not args.runs or f.parent.name in args.runs)
             and (not args.project or f.parent.name.split("-")[2] in args.project)]
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        for line in pool.map(lambda f: regrade(f, projects), files):
            print(line, flush=True)


if __name__ == "__main__":
    main()
