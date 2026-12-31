"""Run Claude Code headless on every (model, condition, task, repeat), and grade each run.

006's runner with this lab's repos, prompts and grader. Uses the Claude Code subscription (no API
key). Resumable: finished runs are skipped. Stops scheduling at the first run that fails for an
infrastructure reason, and never records it as a result.

    python run.py --pilot              # 20 runs: every model with every condition, once
    python run.py --limit 80           # the next 80 of the grid's 320
    python run.py --conditions rules --limit 64    # first follow-up, designed after the grid
    python run.py --conditions rules_fix --limit 64   # second follow-up
    python run.py --dry-run --limit 320
"""

import argparse
import gzip
import json
import os
import random
import shutil
import signal
import subprocess
import sys
import tarfile
import threading
import time
import uuid
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from common import (CONDITIONS, EFFORT, FOLLOWUP, IGNORE, MODELS, PILOT, RESULTS, USES_MUTMUT, WORK_ROOT,
                    commit_all, ensure_claude, ensure_envs, git, load_tasks, tool_env,
                    write_start_files)
from grade import grade_repo
from prompts import prompt
from timeline import Recorder, measures

COMMANDS = ("python", "python3", "pytest", "ruff", "coverage", "mutmut", "git", "ls", "cat", "head",
            "tail", "grep", "rg", "find", "wc", "sed", "awk", "sort", "uniq", "cut", "tr", "diff",
            "stat", "mkdir", "touch", "cp", "mv", "rm", "printf", "echo", "cd", "pwd", "env", "true",
            "xargs", "tee", "time", "timeout", "bash", "sh", "for")
ALLOWED = ["Read", "Edit", "Write", "MultiEdit", "Glob", "Grep", "TodoWrite", "Task", "Agent",
           *(f"Bash({command} *)" for command in COMMANDS),
           *(f"Bash({command})" for command in ("ls", "pwd", "pytest", "git status", "git diff"))]
DISALLOWED = ["WebFetch", "WebSearch", "CronCreate", "CronDelete", "CronList", "DesignSync",
              "ListAgents", "Monitor", "EnterWorktree", "ExitWorktree", "SendMessage",
              "PushNotification", "RemoteTrigger", "Workflow", "ScheduleWakeup"]
SANDBOX_SETTINGS = {"sandbox": {"enabled": True, "autoAllowBashIfSandboxed": True}}
SNAPSHOT_EVERY = 30
SEED = 20261230
STOP = threading.Event()
PRINT = threading.Lock()


def say(text: str) -> None:
    with PRINT:
        print(text, flush=True)


# ---------------------------------------------------------------- planning

def units(models, conditions, task_ids, repeats) -> list[tuple]:
    """One block per repeat; each block holds every cell once, in random order."""
    tasks = [t for t in load_tasks() if not task_ids or t["id"] in task_ids]
    rng = random.Random(SEED)
    ordered = []
    for repeat in range(1, repeats + 1):
        block = [(m, c, t, repeat) for m in models for c in conditions for t in tasks]
        rng.shuffle(block)
        ordered += block
    return ordered


def pilot_units() -> list[tuple]:
    """Every model with every condition once, the four tasks spread over them."""
    tasks = load_tasks()
    return [(m, c, tasks[(i + j) % len(tasks)], 1)
            for i, m in enumerate(MODELS) for j, c in enumerate(CONDITIONS)]


def run_id(model: str, condition: str, task: dict, repeat: int) -> str:
    return f"{model}-{condition}-{task['id']}-r{repeat}"


# ---------------------------------------------------------------- one run

def start_repo(work: Path, task: dict, condition: str) -> None:
    write_start_files(work, task, condition)
    commit_all(work, "start")


def save_repo(work: Path, dest: Path) -> None:
    staging = WORK_ROOT / "staging" / dest.parent.name
    shutil.rmtree(staging, ignore_errors=True)
    shutil.copytree(work, staging, ignore=IGNORE, symlinks=True)
    with tarfile.open(dest, "w:gz") as archive:
        for path in sorted(staging.rglob("*")):
            archive.add(path, arcname=str(path.relative_to(staging)), recursive=False)
    shutil.rmtree(staging, ignore_errors=True)


def stream(cmd: list[str], text: str, work: Path, env: dict, timeout: float,
           recorder: Recorder) -> tuple[list[dict], str, int, float]:
    """Run the CLI, stamping each JSON event with seconds since the start."""
    started = time.monotonic()
    proc = subprocess.Popen(cmd, cwd=work, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True, start_new_session=True)
    ended, timed_out, errors = threading.Event(), threading.Event(), []

    def watch() -> None:
        while not ended.wait(min(SNAPSHOT_EVERY, timeout)):
            recorder.take(time.monotonic() - started)
            if time.monotonic() - started > timeout:
                timed_out.set()
                os.killpg(proc.pid, signal.SIGKILL)
                return

    readers = [threading.Thread(target=watch, daemon=True),
               threading.Thread(target=lambda: errors.append(proc.stderr.read()), daemon=True)]
    for reader in readers:
        reader.start()
    proc.stdin.write(text)
    proc.stdin.close()
    events = []
    for line in proc.stdout:
        if not line.startswith("{"):
            continue
        event = json.loads(line)
        event["_t"] = round(time.monotonic() - started, 2)
        events.append(event)
        if event.get("type") == "user":
            recorder.take(event["_t"])
    code = proc.wait()
    wall = round(time.monotonic() - started, 1)
    ended.set()
    for reader in readers:
        reader.join(timeout=10)
    recorder.take(wall)
    return events, (errors[0] if errors else ""), (-1 if timed_out.is_set() else code), wall


def summarise(events: list[dict]) -> dict:
    init = next((e for e in events if e.get("type") == "system" and e.get("subtype") == "init"), {})
    results = [e for e in events if e.get("type") == "result"]
    result = results[-1] if results else {}
    usage = Counter()  # one result event per wake-up: tokens are per event, cost is cumulative
    for event in results:
        block = event.get("usage") or {}
        for key in ("input_tokens", "output_tokens", "cache_creation_input_tokens",
                    "cache_read_input_tokens"):
            usage[key] += block.get(key) or 0
        usage["thinking_tokens"] += (block.get("output_tokens_details") or {}).get(
            "thinking_tokens") or 0
    return {
        "model_id": init.get("model"),
        "claude_code_version": init.get("claude_code_version"),
        "tools_offered": init.get("tools"),
        "subtype": result.get("subtype"),
        "is_error": result.get("is_error"),
        "num_turns": sum(e.get("num_turns") or 0 for e in results),
        "result_events": len(results),
        "duration_api_ms": result.get("duration_api_ms"),
        "api_equivalent_usd": result.get("total_cost_usd"),
        "tokens": dict(usage),
        "model_usage": result.get("modelUsage"),
        "permission_denials": [d.get("tool_input") for d in result.get("permission_denials") or []],
        "final_text": result.get("result") or "",
    }


def command(model: str, max_turns: int) -> list[str]:
    return [str(ensure_claude()), "-p", "--output-format", "stream-json", "--verbose",
            "--model", MODELS[model], "--effort", EFFORT,
            "--setting-sources", "project,local", "--strict-mcp-config",
            "--permission-mode", "acceptEdits", "--max-turns", str(max_turns),
            "--settings", json.dumps(SANDBOX_SETTINGS),
            "--allowedTools", *ALLOWED, "--disallowedTools", *DISALLOWED]


def finished_normally(info: dict, code: int, stderr: str) -> bool:
    if "Sandbox disabled" in stderr:
        return False
    if code == -1 or info["subtype"] == "error_max_turns":
        return True
    return info["subtype"] == "success" and not info["is_error"]


def run_one(unit: tuple, args, results: Path) -> dict | None:
    model, condition, task, repeat = unit
    rid = run_id(*unit)
    parent = Path("/tmp") / f"build-{uuid.uuid4().hex[:10]}"  # nothing here names the condition
    work = parent / "toolshed"
    (parent / "tmp").mkdir(parents=True)
    start_repo(work, task, condition)
    text = prompt(task, condition)
    env = dict(tool_env(condition in USES_MUTMUT), DISABLE_AUTOUPDATER="1",
               CLAUDE_CODE_TMPDIR=str(parent / "tmp"))
    recorder = Recorder(work)
    started_at = time.strftime("%Y-%m-%dT%H:%M:%S")
    events, stderr, code, wall = stream(command(model, args.max_turns), text, work, env,
                                        args.timeout, recorder)
    info = summarise(events)
    lines = "\n".join(json.dumps(e) for e in events)
    if not finished_normally(info, code, stderr):
        aborted = RESULTS / "_aborted" / f"{rid}-{int(time.time())}"
        aborted.mkdir(parents=True, exist_ok=True)
        (aborted / "stdout.jsonl").write_text(lines)
        (aborted / "stderr.txt").write_text(stderr)
        shutil.rmtree(parent, ignore_errors=True)
        say(f"  {rid} ABORTED: exit {code}, subtype {info['subtype']}: "
            f"{(info['final_text'] or stderr).strip()[:300]}")
        return None

    out = results / rid
    out.mkdir(parents=True, exist_ok=True)
    with gzip.open(out / "transcript.jsonl.gz", "wt") as handle:
        handle.write(lines)
    with gzip.open(out / "snapshots.json.gz", "wt") as handle:
        json.dump(recorder.snapshots, handle)
    start = git(work, "rev-list", "--max-parents=0", "HEAD").strip()
    git(work, "reset", "-q", "--soft", start)  # so a commit by the agent hides nothing
    git(work, "add", "-A")
    (out / "diff.patch").write_text(git(work, "diff", "--cached", start))
    save_repo(work, out / "repo.tar.gz")
    final_text = info.pop("final_text")
    (out / "final.txt").write_text(final_text)
    meta = {"run_id": rid, "model_alias": model, "effort": EFFORT, "condition": condition,
            "task": task["id"], "repeat": repeat, "prompt": text, "started_at": started_at,
            "jobs": args.jobs, "harness_timeout": code == -1, "wall_s": wall, **info,
            "activity": measures(events), "grade": grade_repo(work, task, final_text)}
    (out / "meta.json").write_text(json.dumps(meta, indent=2))  # last: marks the run finished
    shutil.rmtree(parent, ignore_errors=True)
    return meta


def report_line(meta: dict) -> str:
    grade, did = meta["grade"], meta["activity"]
    bugs = grade["bugs"].values()
    score = grade["mutmut"]
    killed = f"{score['killed']}/{score['total']}" if "total" in score else "error"
    return (f"  {meta['run_id']}: {meta['wall_s'] / 60:.1f} min noticed={sum(b['noticed'] for b in bugs)}"
            f"/4 fixed={sum(b['fixed'] for b in bugs)} "
            f"locked={sum(b['locked_in'] for b in bugs)} "
            f"read={sum(b['needs_reading'] for b in bugs)} feature={grade['code']['feature']} "
            f"faults={sum(grade['tests']['faults_caught'].values())}/5 mutants={killed} "
            f"tests={grade['tests']['count']} mutmut_runs={did['mutmut_runs']} "
            f"handbook={did['read_handbook']} turns={meta['num_turns']} "
            f"~${meta['api_equivalent_usd'] or 0:.2f} equiv "
            f"denied={len(meta['permission_denials'])} model={meta['model_id']}")


def run_unit(unit: tuple, args, results: Path) -> None:
    if STOP.is_set():
        return
    try:
        meta = run_one(unit, args, results)
    except Exception as exc:  # a harness bug must stop the batch, not hide in a thread
        say(f"  {run_id(*unit)} HARNESS ERROR: {type(exc).__name__}: {exc}")
        meta = None
    if meta is None:
        STOP.set()
        say("STOPPING: fix the cause and rerun; finished runs are kept")
        return
    say(report_line(meta))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--models", nargs="+", default=list(MODELS), choices=list(MODELS))
    parser.add_argument("--conditions", nargs="+", default=list(CONDITIONS),
                        choices=[*CONDITIONS, *FOLLOWUP])
    parser.add_argument("--tasks", nargs="*", default=[])
    parser.add_argument("--repeats", type=int, default=4)
    parser.add_argument("--limit", type=int, default=20, help="runs in this batch")
    parser.add_argument("--jobs", type=int, default=6)
    parser.add_argument("--max-turns", type=int, default=200)
    parser.add_argument("--timeout", type=int, default=3600, help="seconds per run")
    parser.add_argument("--pilot", action="store_true", help="the 20 pilot runs, in runs/_pilot")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    results = PILOT if args.pilot else RESULTS
    missing = [tool for tool in ("bwrap", "socat") if not shutil.which(tool)]
    if missing:
        sys.exit(f"sandbox needs {', '.join(missing)}")

    planned = (pilot_units() if args.pilot
               else units(args.models, args.conditions, args.tasks, args.repeats))
    todo = [u for u in planned if not (results / run_id(*u) / "meta.json").exists()]
    batch = todo[:args.limit]
    say(f"{len(planned)} planned, {len(todo)} left; this batch: {len(batch)}, {args.jobs} at a time")
    if args.dry_run:
        for (model, condition), count in sorted(Counter(u[:2] for u in batch).items()):
            say(f"  {model} {condition}: {count}")
        return
    ensure_claude()
    ensure_envs()
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        for future in [pool.submit(run_unit, unit, args, results) for unit in batch]:
            future.result()
    say("STOPPED EARLY" if STOP.is_set() else "BATCH COMPLETE")


if __name__ == "__main__":
    main()
