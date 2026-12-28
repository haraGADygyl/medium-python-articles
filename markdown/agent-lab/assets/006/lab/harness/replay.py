"""Grade the program as it stood at each moment of a run, from the saved snapshots (no agents).

Writes replay.json next to each run: one row per distinct program version, with the second it
appeared and the hidden cases it passes. Shows when a run was already as good as it would get.

    python replay.py                    # every grid run not replayed yet
    python replay.py --pilot --jobs 4
"""

import argparse
import gzip
import json
import shutil
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from common import FINAL_PHASE, PILOT, RESULTS, load_projects, tool_env
from cases import run_case, valid_cases
from timeline import program_of


def versions(folder: Path) -> list[dict]:
    with gzip.open(folder / "snapshots.json.gz", "rt") as handle:
        snapshots = json.load(handle)
    kept, previous = [], program_of(snapshots[0]["files"])
    for snapshot in snapshots[1:]:
        program = program_of(snapshot["files"])
        if program != previous:
            kept.append({"t": snapshot["t"], "files": program})
            previous = program
    return kept


def score(project, files: dict[str, str]) -> int:
    root = Path(tempfile.mkdtemp(prefix="replay-"))
    try:
        for name, text in files.items():
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_text(text)
        if "main.py" not in files:
            return 0
        env, run = tool_env(), ["python3", str(root / "main.py")]
        return sum(run_case(run, case, env).passed
                   for case in valid_cases(project.path, FINAL_PHASE).values())
    finally:
        shutil.rmtree(root, ignore_errors=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pilot", action="store_true")
    parser.add_argument("--jobs", type=int, default=10)
    args = parser.parse_args()
    projects = {p.id: p for p in load_projects()}
    folders = [m.parent for m in sorted((PILOT if args.pilot else RESULTS).glob("[a-z]*/meta.json"))
               if not (m.parent / "replay.json").exists()]
    with ThreadPoolExecutor(args.jobs) as pool:
        pending = []
        for folder in folders:
            meta = json.loads((folder / "meta.json").read_text())
            found = versions(folder)
            project = projects[meta["project"]]
            pending.append((folder, meta, found,
                            [pool.submit(score, project, v["files"]) for v in found]))
        for folder, meta, found, scores in pending:
            rows = [{"t": v["t"], "passed": s.result()} for v, s in zip(found, scores)]
            (folder / "replay.json").write_text(json.dumps(
                {"total": meta["grade"]["all"]["total"], "versions": rows}))
            final = meta["grade"]["all"]["passed"]
            note = "" if rows and rows[-1]["passed"] == final else f"  MISMATCH with grade {final}"
            print(f"{folder.name}: {[(round(r['t'] / 60, 1), r['passed']) for r in rows]}{note}",
                  flush=True)


if __name__ == "__main__":
    main()
