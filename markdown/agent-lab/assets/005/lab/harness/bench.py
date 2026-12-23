"""Time finished programs on a large input, serially, next to 003's Python and Rust programs.

The input must suit the phase being benchmarked: phase 6 uses 003's own generator
(projects/<id>/bench/make_input.py); phase 1 uses this lab's bench/<id>_phase1.py where one
exists. Benchmarks every 005 run of that phase, the same phase's 003 runs for the chosen
models (Python and Rust, rebuilt from their saved repos), and the Python reference. Median of
REPEATS wall times, the largest peak RSS, and whether the output matched the reference's.

    python bench.py --project stash --phase 1
    python bench.py --project stash --phase 1 --models sonnet opus --rerun
"""

import argparse
import json
import os
import resource
import shutil
import signal
import statistics
import subprocess
import tarfile
from pathlib import Path

from build import build
from common import LAB, LAB_003, RESULTS, WORK_ROOT, load_projects

REPEATS = 3
TIMEOUT = 180
MEMORY_LIMIT = 8 * 1024 ** 3
BENCH_ROOT = WORK_ROOT / "bench"
CARGO = Path.home() / ".cargo" / "bin" / "cargo"


def generator(project, phase: int) -> Path:
    own = LAB / "bench" / f"{project.id}_phase{phase}.py"
    if own.exists():
        return own
    if phase == 6:
        return project.path / "bench" / "make_input.py"
    raise SystemExit(f"no phase-{phase} benchmark input for {project.id}")


def bench_spec(project) -> dict:
    """How to run the benchmark: 003's bench.json (arguments, stdin file or null). This lab's
    own phase-1 inputs (stash only) use the same arguments and stdin file as 003's."""
    return json.loads((project.path / "bench" / "bench.json").read_text())


def bench_input(project, phase: int) -> tuple[Path, bytes, Path, dict]:
    folder = BENCH_ROOT / "_input" / f"{project.id}-p{phase}"
    reference = project.path / "reference" / f"phase{phase}" / "main.py"
    expected = folder / "_expected.out"
    spec = bench_spec(project)
    if not expected.exists():
        folder.mkdir(parents=True, exist_ok=True)
        subprocess.run(["python3", str(generator(project, phase)), str(folder)], check=True)
        expected.write_bytes(run_timed(["python3", str(reference)], folder, spec)["stdout"])
    return folder, expected.read_bytes(), reference, spec


def run_timed(command: list[str], folder: Path, spec: dict) -> dict:
    timing = folder / "_time.txt"

    def cap() -> None:
        resource.setrlimit(resource.RLIMIT_AS, (MEMORY_LIMIT, MEMORY_LIMIT))

    stdin = (folder / spec["stdin"]).read_bytes() if spec.get("stdin") else b""
    proc = subprocess.Popen(["/usr/bin/time", "-f", "%e %M", "-o", str(timing), *command,
                             *spec["args"]],
                            cwd=folder, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, preexec_fn=cap, start_new_session=True)
    try:
        stdout, _ = proc.communicate(stdin, timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL)
        proc.communicate()
        return {"timeout": True, "stdout": b""}
    wall, rss = timing.read_text().split()[-2:]
    return {"timeout": False, "wall_s": float(wall), "rss_kb": int(rss),
            "exit": proc.returncode, "stdout": stdout}


def measure(command: list[str], folder: Path, expected: bytes, spec: dict) -> dict:
    runs = []
    for _ in range(REPEATS):
        runs.append(run_timed(command, folder, spec))
        if runs[-1]["timeout"]:
            return {"timeout": True, "correct": False}
    return {"timeout": False, "wall_s": statistics.median(r["wall_s"] for r in runs),
            "rss_mb": round(max(r["rss_kb"] for r in runs) / 1024, 1),
            "exit": runs[0]["exit"], "correct": runs[0]["stdout"] == expected}


def build_003(root: Path, arm: str, binary: str) -> list[str] | None:
    if arm == "rust":
        done = subprocess.run([str(CARGO), "build", "--release", "--offline", "-q"], cwd=root,
                              capture_output=True)
        exe = root / "target" / "release" / binary
        return [str(exe)] if done.returncode == 0 and exe.exists() else None
    return ["python3", str(root / "main.py")] if (root / "main.py").exists() else None


def programs(project, phase: int, models: list[str]):
    """(label, run folder, builder) for every program to time."""
    for meta_file in sorted(RESULTS.glob(f"*-{project.id}-*-p{phase}/meta.json")):
        meta = json.loads(meta_file.read_text())
        yield meta["run_id"], meta_file.parent, lambda root, arm=meta["arm"]: build(
            root, arm, project.binary)[0]
    for meta_file in sorted((LAB_003 / "runs").glob(f"*-{project.id}-r*-p{phase}/meta.json")):
        meta = json.loads(meta_file.read_text())
        if meta["model_alias"] in models and meta["arm"] in ("py", "rust"):
            yield f"003/{meta['run_id']}", meta_file.parent, lambda root, arm=meta["arm"]: \
                build_003(root, arm, project.binary)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", required=True)
    parser.add_argument("--phase", type=int, required=True)
    parser.add_argument("--models", nargs="+", default=["sonnet", "opus"])
    parser.add_argument("--rerun", action="store_true")
    args = parser.parse_args()
    project = next(p for p in load_projects() if p.id == args.project)
    folder, expected, reference, spec = bench_input(project, args.phase)
    out_file = RESULTS / f"_bench-{project.id}-p{args.phase}.json"
    results = json.loads(out_file.read_text()) if out_file.exists() else {}
    if args.rerun or "reference" not in results:
        results["reference"] = measure(["python3", str(reference)], folder, expected, spec)
        out_file.write_text(json.dumps(results, indent=2))
    print(f"reference: {results['reference']}", flush=True)
    for label, run_dir, builder in programs(project, args.phase, args.models):
        if label in results and not args.rerun:
            print(f"{label}: {results[label]}", flush=True)
            continue
        work = BENCH_ROOT / label.replace("/", "_")
        if work.exists():
            shutil.rmtree(work)
        work.mkdir(parents=True)
        with tarfile.open(run_dir / "repo.tar.gz") as archive:
            archive.extractall(work, filter="data")
        command = builder(work)
        results[label] = ({"built": False} if command is None
                          else {"built": True, **measure(command, folder, expected, spec)})
        out_file.write_text(json.dumps(results, indent=2))
        print(f"{label}: {results[label]}", flush=True)
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
