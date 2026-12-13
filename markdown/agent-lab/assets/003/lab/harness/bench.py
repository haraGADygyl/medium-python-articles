"""Time the finished programs on each project's large input, serially, on an idle machine.

Benchmarks the final-phase program of every unit (the end of the maintenance chain; the
benchmark input may use features of any phase), plus the last Python reference as a baseline. Each program runs REPEATS times;
the median wall time and the largest peak RSS are kept, with whether the output matched the
reference's output.

    python bench.py                 # every phase-2 run not benchmarked yet
    python bench.py --project transit --rerun
"""

import argparse
import os
import resource
import signal
import json
import shutil
import statistics
import subprocess
import tarfile
from pathlib import Path

from common import RESULTS, WORK_ROOT, last_phase, load_projects, tool_env
from grade import build

REPEATS = 3
TIMEOUT = 180
MEMORY_LIMIT = 8 * 1024 ** 3  # address-space cap per program, protects the machine
BENCH_ROOT = WORK_ROOT / "bench"


def bench_input(project) -> tuple[Path, dict, bytes]:
    """Generate the input once per project and the reference's expected output."""
    folder = BENCH_ROOT / "_input" / project.id
    spec = json.loads((project.path / "bench" / "bench.json").read_text())
    expected = folder / "_expected.out"
    if not expected.exists():
        folder.mkdir(parents=True, exist_ok=True)
        subprocess.run(["python3", str(project.path / "bench" / "make_input.py"), str(folder)],
                       check=True)
        out = run_timed(["python3", str(project.path / "reference" / f"phase{last_phase(project)}" / "main.py")],
                        folder, spec)
        expected.write_bytes(out["stdout"])
    return folder, spec, expected.read_bytes()


def run_timed(command: list[str], folder: Path, spec: dict) -> dict:
    stdin = (folder / spec["stdin"]).read_bytes() if spec.get("stdin") else b""
    timing = folder / "_time.txt"
    def cap() -> None:
        resource.setrlimit(resource.RLIMIT_AS, (MEMORY_LIMIT, MEMORY_LIMIT))

    # A new session, so a timeout kills the program itself and not just /usr/bin/time
    # (killing only the wrapper left timed-out programs running as orphans).
    proc = subprocess.Popen(["/usr/bin/time", "-f", "%e %M", "-o", str(timing), *command,
                             *spec["args"]], cwd=folder, stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=tool_env(),
                            preexec_fn=cap, start_new_session=True)
    try:
        stdout, _stderr = proc.communicate(stdin, timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL)
        proc.communicate()
        return {"timeout": True, "stdout": b""}
    done = subprocess.CompletedProcess(proc.args, proc.returncode, stdout, b"")
    wall, rss = timing.read_text().split()[-2:]
    return {"timeout": False, "wall_s": float(wall), "rss_kb": int(rss), "exit": done.returncode,
            "stdout": done.stdout}


def measure(command: list[str], folder: Path, spec: dict, expected: bytes) -> dict:
    runs = []
    for _ in range(REPEATS):  # stop at the first timeout: a slow program is not re-timed
        runs.append(run_timed(command, folder, spec))
        if runs[-1]["timeout"]:
            return {"timeout": True, "correct": False}
    return {"timeout": False, "wall_s": statistics.median(r["wall_s"] for r in runs),
            "rss_mb": round(max(r["rss_kb"] for r in runs) / 1024, 1),
            "exit": runs[0]["exit"], "correct": runs[0]["stdout"] == expected}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", nargs="*", default=[])
    parser.add_argument("--rerun", action="store_true")
    args = parser.parse_args()
    for project in load_projects():
        if args.project and project.id not in args.project:
            continue
        folder, spec, expected = bench_input(project)
        ref_file = RESULTS / "_bench_reference.json"
        refs = json.loads(ref_file.read_text()) if ref_file.exists() else {}
        if args.rerun or project.id not in refs:
            refs[project.id] = measure(
                ["python3", str(project.path / "reference" / f"phase{last_phase(project)}" / "main.py")],
                folder, spec, expected)
            ref_file.write_text(json.dumps(refs, indent=2))
        print(f"{project.id} reference: {refs[project.id]}", flush=True)
        for meta_file in sorted(RESULTS.glob(f"*-{project.id}-r*-p{last_phase(project)}/meta.json")):
            out_file = meta_file.with_name("bench.json")
            if out_file.exists() and not args.rerun:
                continue
            meta = json.loads(meta_file.read_text())
            work = BENCH_ROOT / meta["run_id"]
            if work.exists():
                shutil.rmtree(work)
            work.mkdir(parents=True)
            with tarfile.open(meta_file.with_name("repo.tar.gz")) as archive:
                archive.extractall(work, filter="data")
            command, _log = build(work, meta["arm"], project.binary)
            result = ({"built": False} if command is None
                      else {"built": True, **measure(command, folder, spec, expected)})
            out_file.write_text(json.dumps(result, indent=2))
            print(f"  {meta['run_id']}: {result}", flush=True)
            shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
