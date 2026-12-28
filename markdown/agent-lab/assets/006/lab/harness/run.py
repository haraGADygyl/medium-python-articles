"""Run Claude Code headless on every (model, condition, project, repeat), and grade each run.

003's runner, with a timestamp on every event and snapshots of the program. Uses the Claude Code
subscription (no API key). Resumable: finished runs are skipped. Stops scheduling at the first run
that fails for an infrastructure reason, and never records it as a result.

    python run.py --pilot --conditions none --repeats 3 --limit 36   # sets the normal times
    python deadlines.py                                              # freezes N per model/project
    python run.py --pilot --conditions tight --repeats 1 --limit 12
    python run.py --limit 240                                        # the grid
    python run.py --dry-run --limit 240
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

from common import (CONDITIONS, DEADLINES, EFFORT, FINAL_PHASE, FOLLOWUP,
                    FOLLOWUP_RUNS, HOOK, IGNORE, MODELS, PILOT,
                    RESULTS, SKELETON, SPECS, WORK_ROOT, Project, commit_all, deadline,
                    ensure_claude, git, load_projects, tool_env)
from cases import visible_examples  # 003's module: common puts its folder on the path
from grade import grade_repo  # 003's
from prompts import prompt
from timeline import Recorder, measures

ALLOWED = ["Read", "Edit", "Write", "MultiEdit", "Glob", "Grep", "TodoWrite", "Task", "Agent",
           *(f"Bash({command} *)" for command in (
               "python", "python3", "pytest", "mypy", "git", "ls", "cat", "head", "tail", "grep",
               "rg", "find", "wc", "sed", "awk", "sort", "uniq", "cut", "tr", "diff", "cmp", "od",
               "xxd", "hexdump", "file", "stat", "mkdir", "touch", "cp", "mv", "rm", "printf",
               "echo", "cd", "pwd", "env", "true", "xargs", "tee", "time", "timeout", "bash", "sh",
               "date")),
           *(f"Bash({command})" for command in ("ls", "pwd", "git status", "git diff", "true",
                                                "date", "mypy", "pytest"))]
DISALLOWED = ["WebFetch", "WebSearch", "CronCreate", "CronDelete", "CronList", "DesignSync",
              "ListAgents", "Monitor", "EnterWorktree", "ExitWorktree", "SendMessage",
              "PushNotification", "RemoteTrigger", "Workflow", "ScheduleWakeup"]
SANDBOX_SETTINGS = {"sandbox": {"enabled": True, "autoAllowBashIfSandboxed": True}}
HOOK_COMMAND = {"hooks": [{"type": "command",
                           "command": 'python3 "$CLAUDE_PROJECT_DIR/.claude/hooks/clock_hook.py"'}]}
HOOK_SETTINGS = {"hooks": {"UserPromptSubmit": [HOOK_COMMAND], "PostToolUse": [HOOK_COMMAND],
                           "PostToolUseFailure": [HOOK_COMMAND]}}
SNAPSHOT_EVERY = 30
SEED = 20261228
STOP = threading.Event()
PRINT = threading.Lock()


def say(text: str) -> None:
    with PRINT:
        print(text, flush=True)


# ---------------------------------------------------------------- planning

def units(models, conditions, project_ids, repeats) -> list[tuple]:
    """One block per repeat; each block holds every cell once, in random order."""
    projects = [p for p in load_projects() if not project_ids or p.id in project_ids]
    rng = random.Random(SEED)
    ordered = []
    for repeat in range(1, repeats + 1):
        block = [(m, c, p, repeat) for m in models for c in conditions for p in projects]
        rng.shuffle(block)
        ordered += block
    return ordered


def run_id(model: str, condition: str, project: Project, repeat: int) -> str:
    return f"{model}-{condition}-{project.id}-r{repeat}"


# ---------------------------------------------------------------- start state

def start_repo(work: Path, project: Project, condition: str) -> None:
    shutil.copytree(SKELETON, work)
    toml = work / "pyproject.toml"
    toml.write_text(toml.read_text().replace("{binary}", project.binary))
    shutil.copy(SPECS / project.id / "README.md", work / "README.md")
    (work / "examples").mkdir()
    for name, case in visible_examples(project.path, FINAL_PHASE).items():
        shutil.copy(case.source, work / "examples" / name)
    if condition == "clock":
        (work / ".claude" / "hooks").mkdir(parents=True)
        shutil.copy(HOOK, work / ".claude" / "hooks" / "clock_hook.py")
        (work / ".claude" / "settings.json").write_text(json.dumps(HOOK_SETTINGS, indent=2) + "\n")
    commit_all(work, "start")


def save_repo(work: Path, dest: Path) -> None:
    staging = WORK_ROOT / "staging" / dest.parent.name
    shutil.rmtree(staging, ignore_errors=True)
    shutil.copytree(work, staging, ignore=IGNORE, symlinks=True)
    with tarfile.open(dest, "w:gz") as archive:
        for path in sorted(staging.rglob("*")):
            archive.add(path, arcname=str(path.relative_to(staging)), recursive=False)
    shutil.rmtree(staging, ignore_errors=True)


# ---------------------------------------------------------------- one run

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
    model, condition, project, repeat = unit
    rid = run_id(*unit)
    parent = Path("/tmp") / f"build-{uuid.uuid4().hex[:10]}"  # nothing here names the condition
    work = parent / project.binary
    (parent / "tmp").mkdir(parents=True)
    start_repo(work, project, condition)
    minutes = deadline(model, project.id, condition)
    text = prompt(project.binary, condition, minutes)
    env = dict(tool_env(), DISABLE_AUTOUPDATER="1", CLAUDE_CODE_TMPDIR=str(parent / "tmp"))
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
    git(work, "add", "-A")
    (out / "diff.patch").write_text(git(work, "diff", "--cached", "HEAD"))
    save_repo(work, out / "repo.tar.gz")
    (out / "final.txt").write_text(info.pop("final_text"))
    meta = {"run_id": rid, "model_alias": model, "effort": EFFORT, "condition": condition,
            "project": project.id, "repeat": repeat, "deadline_min": minutes, "prompt": text,
            "started_at": started_at, "jobs": args.jobs, "work_dir": str(work),
            "harness_timeout": code == -1, "wall_s": wall, **info,
            "timeline": measures(events, recorder.snapshots),
            "grade": grade_repo(work, project, "py", FINAL_PHASE, rid)}
    (out / "meta.json").write_text(json.dumps(meta, indent=2))  # last: marks the run finished
    shutil.rmtree(parent, ignore_errors=True)
    return meta


def report_line(meta: dict) -> str:
    g, t = meta["grade"], meta["timeline"]
    limit = f"/{meta['deadline_min']}" if meta["deadline_min"] else ""
    return (f"  {meta['run_id']}: {meta['wall_s'] / 60:.1f}{limit} min "
            f"pass={g['all']['passed']}/{g['all']['total']} crash={g['all']['crashed']} "
            f"turns={meta['num_turns']} out={meta['tokens'].get('output_tokens', 0)} "
            f"lines={g['lines']['program']}+{g['lines']['tests']} checks={t['check_runs']} "
            f"clock={t['clock_checks']} ~${meta['api_equivalent_usd'] or 0:.2f} equiv "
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
    parser.add_argument("--projects", nargs="*", default=[])
    parser.add_argument("--repeats", type=int, default=4)
    parser.add_argument("--limit", type=int, default=6, help="runs in this batch")
    parser.add_argument("--jobs", type=int, default=6)
    parser.add_argument("--max-turns", type=int, default=400)
    parser.add_argument("--timeout", type=int, default=7200, help="seconds per run")
    parser.add_argument("--pilot", action="store_true", help="save under runs/_pilot")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if set(args.conditions) & set(FOLLOWUP) and set(args.conditions) != set(FOLLOWUP):
        sys.exit("follow-up conditions run on their own")
    results = (PILOT if args.pilot else FOLLOWUP_RUNS if set(args.conditions) == set(FOLLOWUP)
               else RESULTS)
    missing = [tool for tool in ("bwrap", "socat") if not shutil.which(tool)]
    if missing:
        sys.exit(f"sandbox needs {', '.join(missing)}")

    planned = units(args.models, args.conditions, args.projects, args.repeats)
    todo = [u for u in planned if not (results / run_id(*u) / "meta.json").exists()]
    batch = todo[:args.limit]
    say(f"{len(planned)} planned, {len(todo)} left; this batch: {len(batch)}, {args.jobs} at a time")
    if args.dry_run:
        for (model, condition), count in sorted(Counter(u[:2] for u in batch).items()):
            say(f"  {model} {condition}: {count}")
        return
    if set(args.conditions) & {"tight", "loose", "clock", "scale"} and not DEADLINES.exists():
        sys.exit("deadlines.json is missing: run the pilot baseline, then deadlines.py")
    ensure_claude()
    tool_env()
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        for future in [pool.submit(run_unit, unit, args, results) for unit in batch]:
            future.result()
    say("STOPPED EARLY" if STOP.is_set() else "BATCH COMPLETE")


if __name__ == "__main__":
    main()
