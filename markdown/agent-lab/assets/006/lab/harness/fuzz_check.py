"""Run random cases against the reference and other programs; report disagreements.

    python fuzz_check.py ember --cases 300                      # reference health + the bad solutions
    python fuzz_check.py ember --cases 1000 --runs --pilot      # the pilot's finished programs
    python fuzz_check.py ember --cases 1000 --runs              # the grid's
    python fuzz_check.py ember --show 17 [--against PATH/main.py]

Case i is generate(random.Random(f"{project}:{i}")). With --runs, writes fuzz.json next to each run.
"""

import argparse
import importlib
import json
import random
import shutil
import subprocess
import sys
import tarfile
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from common import FOLLOWUP_RUNS, PILOT, RESULTS, load_projects, tool_env

TIMEOUT = 10
JOBS = 10


def run_steps(main: Path, case: dict, key) -> list:
    """[stdout, exit code, fixed part of stderr] per step; a timeout ends the case."""
    out = []
    with tempfile.TemporaryDirectory(prefix="fuzz-") as tmp:
        for name, text in case["files"].items():
            (Path(tmp) / name).parent.mkdir(parents=True, exist_ok=True)
            (Path(tmp) / name).write_bytes(text.encode("utf-8", "surrogateescape"))
        for step in case["steps"]:
            try:
                done = subprocess.run(
                    ["python3", str(main), *step["args"]], cwd=tmp, capture_output=True,
                    input=(step.get("stdin") or "").encode("utf-8", "surrogateescape"),
                    timeout=TIMEOUT, env=ENV)
            except subprocess.TimeoutExpired:
                return [*out, "TIMEOUT"]
            stderr = done.stderr.decode("utf-8", "replace")
            crash = "Traceback (most recent call last)" in stderr
            out.append([done.stdout.decode("utf-8", "replace"), done.returncode,
                        "CRASH" if crash else key(stderr)])
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("project", choices=[p.id for p in load_projects()])
    parser.add_argument("--cases", type=int, default=300)
    parser.add_argument("--runs", action="store_true")
    parser.add_argument("--pilot", action="store_true")
    parser.add_argument("--followup", action="store_true")
    parser.add_argument("--show", type=int)
    parser.add_argument("--against", type=Path)
    args = parser.parse_args()
    project = next(p for p in load_projects() if p.id == args.project)
    fuzz = importlib.import_module(f"fuzz.{project.id}")
    reference = project.path / "reference" / "phase6" / "main.py"

    def case(i: int) -> dict:
        return fuzz.generate(random.Random(f"{project.id}:{i}"))

    if args.show is not None:
        print(json.dumps(case(args.show), indent=1, ensure_ascii=False))
        for main_file in filter(None, (reference, args.against)):
            print(main_file, json.dumps(run_steps(main_file, case(args.show), fuzz.stderr_key),
                                        indent=1, ensure_ascii=False))
        return

    cases = [case(i) for i in range(args.cases)]
    with ThreadPoolExecutor(JOBS) as pool:
        def outcomes(main_file: Path) -> list:
            return list(pool.map(lambda c: run_steps(main_file, c, fuzz.stderr_key), cases))

        expected = outcomes(reference)
        broken = [i for i, o in enumerate(expected)
                  if "TIMEOUT" in o or any(s[2] == "CRASH" for s in o if s != "TIMEOUT")]
        kinds = Counter(c["kind"] for c in cases)
        failing = sum(any(s[1] != 0 for s in o if s != "TIMEOUT") for o in expected)
        print(f"{project.id}: {len(cases)} cases, {failing} end in an error, reference broken on "
              f"{broken[:5]}; kinds {dict(kinds)}", flush=True)
        if not args.runs:
            for bad in sorted((project.path / "bad" / "phase6").glob("*/main.py")):
                wrong = [i for i, (a, b) in enumerate(zip(expected, outcomes(bad))) if a != b]
                print(f"  bad/{bad.parent.name}: disagrees on {len(wrong)} {wrong[:5]}", flush=True)
            return
        root = PILOT if args.pilot else FOLLOWUP_RUNS if args.followup else RESULTS
        for meta in sorted(root.glob(f"[a-z]*-{project.id}-r*/meta.json")):
            folder = Path(tempfile.mkdtemp(prefix="fuzzrun-"))
            with tarfile.open(meta.with_name("repo.tar.gz")) as archive:
                archive.extractall(folder, filter="data")
            wrong = [i for i, (a, b) in enumerate(zip(expected, outcomes(folder / "main.py")))
                     if a != b]
            shutil.rmtree(folder, ignore_errors=True)
            meta.with_name("fuzz.json").write_text(json.dumps({"cases": len(cases), "wrong": wrong}))
            print(f"  {meta.parent.name}: {len(wrong)} {wrong[:12]}", flush=True)


ENV = tool_env()
if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).parent))
    main()
