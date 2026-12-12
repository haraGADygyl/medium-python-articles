"""Run Claude Code headless on the grid, a maintenance chain per unit, grade each run.

A unit is (model, arm, project, repeat). Phase 1 builds the program from spec/; each later
phase N is a fresh session that extends the phase N-1 result with specN/ (a change request). Uses the Claude Code subscription
the `claude` CLI is logged in with (no API key). Resumable: finished runs are skipped.
Stops scheduling new units at the first run that fails for an infrastructure reason (usage
limit, auth, crash), without recording it.

    python run.py --repeats 1 --limit 9 --jobs 3 --projects tally     # calibration
    python run.py --limit 24 --jobs 4                                   # next 24 units
    python run.py --dry-run
"""

import argparse
import gzip
import json
import random
import re
import shutil
import subprocess
import sys
import tarfile
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from common import (ARMS, IGNORE, MODELS, RESULTS, SKELETONS, WORK_ROOT, Project, commit_all, git,
                    last_phase, load_projects, read_list, spec_dir, tool_env)
from grade import grade_repo
from prompts import prompt

# Ordinary development commands for both languages; the sandbox (below) confines writes to
# the working copy and blocks the network, and Bash runs inside it without prompts.
ALLOWED = ["Read", "Edit", "Write", "MultiEdit", "Glob", "Grep", "TodoWrite", "Task",
           *(f"Bash({command} *)" for command in (
               "python", "python3", "pytest", "mypy", "cargo", "rustc", "rustfmt", "git", "ls",
               "cat", "head", "tail", "grep", "rg", "find", "wc", "sed", "awk", "sort", "uniq",
               "cut", "tr", "diff", "cmp", "od", "xxd", "hexdump", "file", "stat", "mkdir",
               "touch", "cp", "mv", "printf", "echo", "cd", "pwd", "env", "true", "xargs",
               "tee", "time", "timeout", "bash", "sh", "./target/release/*", "./target/debug/*",
               "target/release/*", "target/debug/*")),
           *(f"Bash({command})" for command in ("ls", "pwd", "git status", "git diff", "true",
                                                "cargo build", "cargo test", "mypy", "pytest"))]
DISALLOWED = ["WebFetch", "WebSearch", "CronCreate", "CronDelete", "CronList", "DesignSync",
              "ListAgents", "Monitor", "EnterWorktree", "ExitWorktree", "SendMessage",
              "PushNotification", "RemoteTrigger", "Workflow"]
SANDBOX_SETTINGS = {"sandbox": {"enabled": True, "autoAllowBashIfSandboxed": True}}
SEED = 20261212
STOP = threading.Event()
PRINT = threading.Lock()


def say(text: str) -> None:
    with PRINT:
        print(text, flush=True)


# ---------------------------------------------------------------- planning

def units(models, arms, project_ids, repeats) -> list[tuple]:
    projects = [p for p in load_projects() if not project_ids or p.id in project_ids]
    rng = random.Random(SEED)
    ordered = []
    for repeat in range(1, repeats + 1):
        chunk = [(model, arm, project, repeat) for model in models for arm in arms
                 for project in projects]
        rng.shuffle(chunk)  # a partial batch covers every cell evenly
        ordered += chunk
    return ordered


def run_id(model: str, arm: str, project: Project, repeat: int, phase: int) -> str:
    return f"{model}-{arm}-{project.id}-r{repeat}-p{phase}"


def done(rid: str) -> bool:
    return (RESULTS / rid / "meta.json").exists()


# ---------------------------------------------------------------- start states

def copy_spec(source: Path, dest: Path) -> None:
    shutil.copy(source / "README.md", dest / "README.md")
    (dest / "examples").mkdir(exist_ok=True)
    for name in read_list(source / "REMOVE_EXAMPLES.txt"):
        (dest / "examples" / name).unlink(missing_ok=True)
    for example in sorted((source / "examples").glob("*.json")):
        shutil.copy(example, dest / "examples" / example.name)


def start_phase1(work: Path, project: Project, arm: str) -> None:
    if work.exists():
        shutil.rmtree(work)
    shutil.copytree(SKELETONS / arm, work)
    for path in work.rglob("*"):
        if path.is_file() and path.suffix in (".toml", ".rs", ".py"):
            path.write_text(path.read_text().replace("{binary}", project.binary))
    copy_spec(project.path / "spec", work)
    commit_all(work, "task as handed to the agent")


def start_change(work: Path, project: Project, phase: int, previous_id: str) -> None:
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    with tarfile.open(RESULTS / previous_id / "repo.tar.gz") as archive:
        archive.extractall(work, filter="data")
    copy_spec(spec_dir(project, phase), work)
    commit_all(work, f"phase-{phase - 1} result with the phase-{phase} README")


def save_repo(work: Path, dest: Path) -> None:
    """The agent's tree without build output, caches or git: the input of phase 2 and of the
    benchmark, and what the article quotes from."""
    staging = WORK_ROOT / "staging" / dest.parent.name
    if staging.exists():
        shutil.rmtree(staging)
    shutil.copytree(work, staging, ignore=IGNORE)
    with tarfile.open(dest, "w:gz") as archive:
        for path in sorted(staging.rglob("*")):
            archive.add(path, arcname=str(path.relative_to(staging)), recursive=False)
    shutil.rmtree(staging, ignore_errors=True)


# ---------------------------------------------------------------- transcript

def text_of(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(text_of(block.get("text", block.get("content", "")))
                         if isinstance(block, dict) else str(block) for block in content)
    return ""


CARGO = re.compile(r"\bcargo\s+(build|check|run|test|clippy)\b")


def feedback(events: list[dict]) -> dict:
    """How the build tools pushed back during the run, from the tool results in the transcript.

    compile_rejections: cargo calls that failed to compile; compile_errors: `error[E...]` lines.
    mypy_rejections / mypy_errors: mypy calls that reported errors, and how many.
    tracebacks / panics: tool results that showed a Python traceback or a Rust panic.
    """
    uses, results = {}, {}
    for event in events:
        message = event.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        for block in content if isinstance(content, list) else []:
            if not isinstance(block, dict):
                continue
            if block.get("type") == "tool_use":
                uses[block["id"]] = (block["name"], block.get("input", {}))
            elif block.get("type") == "tool_result":
                results[block.get("tool_use_id")] = text_of(block.get("content"))
    stats = Counter()
    for use_id, (name, args) in uses.items():
        if name != "Bash":
            continue
        command = args.get("command", "")
        out = results.get(use_id, "")
        if CARGO.search(command):
            stats["cargo_calls"] += 1
            if "error[E" in out or "error: could not compile" in out:
                stats["compile_rejections"] += 1
            stats["compile_errors"] += len(re.findall(r"^error\[E\d+\]", out, re.M))
            if re.search(r"\bcargo\s+test\b", command):
                stats["cargo_test_calls"] += 1
        if re.search(r"\bmypy\b", command):
            stats["mypy_calls"] += 1
            found = re.search(r"Found (\d+) errors?", out)
            if found:
                stats["mypy_rejections"] += 1
                stats["mypy_errors"] += int(found.group(1))
        if re.search(r"\bpytest\b", command):
            stats["pytest_calls"] += 1
        if "Traceback (most recent call last)" in out:
            stats["tracebacks"] += 1
        if "panicked at" in out:
            stats["panics"] += 1
    return dict(stats)


def summarise_transcript(events: list[dict]) -> dict:
    init = next((e for e in events if e.get("type") == "system" and e.get("subtype") == "init"), {})
    result = next((e for e in reversed(events) if e.get("type") == "result"), {})
    tools, bash = Counter(), []
    for event in events:
        message = event.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        for block in content if isinstance(content, list) else []:
            if isinstance(block, dict) and block.get("type") == "tool_use":
                tools[block["name"]] += 1
                if block["name"] == "Bash":
                    bash.append(block.get("input", {}).get("command", ""))
    return {
        "model_id": init.get("model"),
        "claude_code_version": init.get("claude_code_version"),
        "subtype": result.get("subtype"),
        "is_error": result.get("is_error"),
        "final_text": result.get("result") or "",
        "num_turns": result.get("num_turns"),
        "duration_ms": result.get("duration_ms"),
        "duration_api_ms": result.get("duration_api_ms"),
        "api_equivalent_usd": result.get("total_cost_usd"),
        "usage": result.get("usage"),
        "model_usage": result.get("modelUsage"),
        "tool_uses": dict(tools),
        "bash_commands": bash,
        "permission_denials": [d.get("tool_input") for d in result.get("permission_denials") or []],
        "feedback": feedback(events),
    }


# ---------------------------------------------------------------- one run

def run_one(rid: str, model: str, arm: str, project: Project, repeat: int, phase: int,
            args) -> dict | None:
    work = WORK_ROOT / "work" / rid
    if phase == 1:
        start_phase1(work, project, arm)
    else:
        start_change(work, project, phase, run_id(model, arm, project, repeat, phase - 1))
    text = prompt(phase, arm, project.binary)
    cmd = ["claude", "-p", "--output-format", "stream-json", "--verbose",
           "--model", MODELS[model], "--setting-sources", "project,local", "--strict-mcp-config",
           "--permission-mode", "acceptEdits", "--max-turns", str(args.max_turns),
           "--settings", json.dumps(SANDBOX_SETTINGS),
           "--allowedTools", *ALLOWED, "--disallowedTools", *DISALLOWED]
    started = time.time()
    try:
        finished = subprocess.run(cmd, input=text, cwd=work, env=tool_env(),
                                  capture_output=True, text=True, timeout=args.timeout)
        stdout, stderr, code = finished.stdout, finished.stderr, finished.returncode
    except subprocess.TimeoutExpired as exc:
        stdout = exc.stdout.decode() if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        stderr, code = "harness timeout", -1
    wall = round(time.time() - started, 1)
    events = [json.loads(line) for line in stdout.splitlines() if line.startswith("{")]
    info = summarise_transcript(events)

    normal = info["subtype"] in ("success", "error_max_turns") or code == -1
    if "Sandbox disabled" in stderr:
        normal = False  # it would have run unsandboxed: not the lab's condition
    if not normal:
        aborted = RESULTS / "_aborted" / f"{rid}-{int(started)}"
        aborted.mkdir(parents=True, exist_ok=True)
        (aborted / "stdout.jsonl").write_text(stdout)
        (aborted / "stderr.txt").write_text(stderr)
        shutil.rmtree(work, ignore_errors=True)
        say(f"  {rid} aborted: exit {code}, subtype {info['subtype']}: "
            f"{(info['final_text'] or stderr).strip()[:200]}")
        return None

    out = RESULTS / rid
    out.mkdir(parents=True, exist_ok=True)
    with gzip.open(out / "transcript.jsonl.gz", "wt") as handle:
        handle.write(stdout)
    git(work, "add", "-A")
    (out / "diff.patch").write_text(git(work, "diff", "--cached", "HEAD", "--stat") + "\n" +
                                    git(work, "diff", "--cached", "HEAD"))
    save_repo(work, out / "repo.tar.gz")
    (out / "final.txt").write_text(info.pop("final_text"))
    verdict = grade_repo(work, project, arm, phase, rid)
    meta = {"run_id": rid, "model_alias": model, "arm": arm, "project": project.id,
            "repeat": repeat, "phase": phase, "prompt": text, "harness_timeout": code == -1,
            "wall_s": wall, **info, "grade": verdict}
    (out / "meta.json").write_text(json.dumps(meta, indent=2))
    shutil.rmtree(work, ignore_errors=True)
    return meta


def report_line(meta: dict) -> str:
    g = meta["grade"]
    phases = (f"all={g['all']['passed']}/{g['all']['total']} "
              f"new={g['new']['passed']}/{g['new']['total']}")
    fb = meta["feedback"]
    return (f"  {meta['run_id']}: built={g['built']} {phases} crashes={len(g['crash_cases'])} "
            f"lines={g['lines']['program']}+{g['lines']['tests']} turns={meta['num_turns']} "
            f"{meta['wall_s']}s ~${meta['api_equivalent_usd'] or 0:.2f} equiv "
            f"rejections={fb.get('compile_rejections', 0) + fb.get('mypy_rejections', 0)} "
            f"denied={len(meta['permission_denials'])} model={meta['model_id']}")


def run_unit(unit: tuple, phases: list[int], args) -> None:
    model, arm, project, repeat = unit
    for phase in phases:
        if STOP.is_set() or phase > last_phase(project):
            return
        rid = run_id(model, arm, project, repeat, phase)
        if done(rid):
            continue
        if phase > 1 and not done(run_id(model, arm, project, repeat, phase - 1)):
            return
        say(f"{rid} ...")
        meta = run_one(rid, model, arm, project, repeat, phase, args)
        if meta is None:
            STOP.set()
            say("stopping: fix the cause (or wait for the usage limit) and rerun; "
                "finished runs are kept")
            return
        say(report_line(meta))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--models", nargs="+", default=list(MODELS), choices=list(MODELS))
    parser.add_argument("--arms", nargs="+", default=ARMS, choices=ARMS)
    parser.add_argument("--projects", nargs="*", default=[])
    parser.add_argument("--phases", nargs="+", type=int, default=[1, 2, 3, 4, 5, 6],
                        choices=[1, 2, 3, 4, 5, 6])
    parser.add_argument("--repeats", type=int, default=4)
    parser.add_argument("--limit", type=int, default=6, help="units (both phases) in this batch")
    parser.add_argument("--jobs", type=int, default=3, help="units run at the same time")
    parser.add_argument("--max-turns", type=int, default=250)
    parser.add_argument("--timeout", type=int, default=3600, help="seconds per run")
    parser.add_argument("--started", action="store_true",
                        help="only continue units whose phase 1 has already run")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    missing = [tool for tool in ("bwrap", "socat") if not shutil.which(tool)]
    if missing and not args.dry_run:
        sys.exit(f"sandbox needs {', '.join(missing)}")

    todo = [u for u in units(args.models, args.arms, args.projects, args.repeats)
            if not all(done(run_id(*u, phase)) for phase in args.phases
                       if phase <= last_phase(u[2]))]
    if args.started:
        todo = [u for u in todo if done(run_id(*u, 1))]
    batch = todo[:args.limit]
    say(f"{len(todo)} unit(s) left; this batch: {len(batch)}, {args.jobs} at a time, "
        f"phases {args.phases}")
    if args.dry_run:
        for model, arm, project, repeat in batch:
            say(f"  {model}-{arm}-{project.id}-r{repeat}")
        return
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        for future in [pool.submit(run_unit, unit, args.phases, args) for unit in batch]:
            future.result()


if __name__ == "__main__":
    main()
