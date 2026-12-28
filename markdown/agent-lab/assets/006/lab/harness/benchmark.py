"""Time each finished program on 003's large input, one at a time, on an idle machine.

    python benchmark.py            # every grid run not timed yet
    python benchmark.py --pilot
"""

import argparse
import json
import shutil
import tarfile

from common import FOLLOWUP_RUNS, PILOT, RESULTS, WORK_ROOT, load_projects
from bench import bench_input, measure  # 003's


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pilot", action="store_true")
    parser.add_argument("--followup", action="store_true")
    parser.add_argument("--project", nargs="*", default=[])
    args = parser.parse_args()
    results = PILOT if args.pilot else FOLLOWUP_RUNS if args.followup else RESULTS
    for project in [p for p in load_projects() if not args.project or p.id in args.project]:
        folder, spec, expected = bench_input(project)
        for meta_file in sorted(results.glob(f"[a-z]*-{project.id}-r*/meta.json")):
            out = meta_file.with_name("bench.json")
            if out.exists():
                continue
            work = WORK_ROOT / "bench" / meta_file.parent.name
            shutil.rmtree(work, ignore_errors=True)
            work.mkdir(parents=True)
            with tarfile.open(meta_file.with_name("repo.tar.gz")) as archive:
                archive.extractall(work, filter="data")
            result = measure(["python3", str(work / "main.py")], folder, spec, expected)
            out.write_text(json.dumps(result))
            shutil.rmtree(work, ignore_errors=True)
            print(f"{meta_file.parent.name}: {result}", flush=True)


if __name__ == "__main__":
    main()
