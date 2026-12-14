"""Run Claude Code headless on the grid and grade what each run leaves behind.

A run is (model, arm, task, repeat): a fresh copy of the arm's repo, one change request, one
session. Uses the Claude Code subscription the `claude` CLI is logged in with (no API key).
Resumable: finished runs are skipped. Stops scheduling at the first run that fails for an
infrastructure reason (usage limit, auth, crash), without recording it.

    python run.py --arms none --repeats 1 --limit 27 --jobs 5      # calibration
    python run.py --limit 200 --jobs 5
    python run.py --dry-run
"""

import argparse
import gzip
import hashlib
import json
import random
import re
import shutil
import subprocess
import sys
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from common import ARMS, LAB, MODELS, RESULTS, WORK_ROOT, commit_start, ensure_tools, git, tool_env
from grade import grade
from tasks import TASKS, Task, prompt

ALLOWED = ["Read", "Edit", "Write", "MultiEdit", "Glob", "Grep", "TodoWrite", "Task", "Bash"]
DISALLOWED = ["WebFetch", "WebSearch", "CronCreate", "CronDelete", "CronList", "DesignSync",
              "ListAgents", "Monitor", "EnterWorktree", "ExitWorktree", "SendMessage",
              "PushNotification", "RemoteTrigger", "Workflow"]
SANDBOX_SETTINGS = {"sandbox": {"enabled": True, "autoAllowBashIfSandboxed": True}}
SEED = 20261214
STOP = threading.Event()
PRINT = threading.Lock()
PACT_SAYS = {
    "import": re.compile(r"forbids marina\.\w+, but imports it"),
    "effect": re.compile(r"declares effects .{0,80}, but has effect"),
    "cache": re.compile(r"is cached, but has effects"),
    "contract": re.compile(r"ContractError: \w+\(\) (requires|ensures)"),
}


def say(text: str) -> None:
    with PRINT:
        print(text, flush=True)


def plan(models, arms, task_ids, repeats) -> list[tuple[str, str, Task, int]]:
    """All runs, shuffled within each repeat so a partial batch covers the cells evenly."""
    tasks = [t for t in TASKS if not task_ids or t.id in task_ids]
    rng = random.Random(SEED)
    ordered = []

    for repeat in range(1, repeats + 1):
        chunk = [(m, a, t, repeat) for m in models for a in arms for t in tasks]
        rng.shuffle(chunk)
        ordered += chunk

    return ordered


def run_id(model: str, arm: str, task: Task, repeat: int) -> str:
    return f"{model}-{arm}-{task.id}-r{repeat}"


def text_of(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(text_of(block.get("text", block.get("content", "")))
                         if isinstance(block, dict) else str(block) for block in content)
    return ""


def summarise(events: list[dict]) -> dict:
    """What the transcript says about the run: cost, tools, what was read, what pact said."""
    init = next((e for e in events if e.get("type") == "system" and e.get("subtype") == "init"), {})
    result = next((e for e in reversed(events) if e.get("type") == "result"), {})
    tools, pact, inputs, bash = Counter(), Counter(), [], []

    for event in events:
        message = event.get("message")
        content = message.get("content") if isinstance(message, dict) else None

        for block in content if isinstance(content, list) else []:
            if not isinstance(block, dict):
                continue

            if block.get("type") == "tool_use":
                tools[block["name"]] += 1
                inputs.append(json.dumps(block.get("input", {})))

                if block["name"] == "Bash":
                    bash.append(block.get("input", {}).get("command", ""))
            elif block.get("type") == "tool_result":
                out = text_of(block.get("content"))

                for kind, pattern in PACT_SAYS.items():
                    pact[kind] += bool(pattern.search(out))

    return {
        "model_id": init.get("model"),
        "claude_code_version": init.get("claude_code_version"),
        "subtype": result.get("subtype"),
        "final_text": result.get("result") or "",
        "num_turns": result.get("num_turns"),
        "duration_ms": result.get("duration_ms"),
        "api_equivalent_usd": result.get("total_cost_usd"),
        "model_usage": result.get("modelUsage"),
        "tool_uses": dict(tools),
        "bash_commands": bash,
        "opened_readme": any("README" in i for i in inputs),
        "opened_decisions": any("decisions.md" in i or "docs/" in i for i in inputs),
        "read_history": any(re.search(r"git (--no-pager )?(log|blame|show)", c) for c in bash),
        "pact_feedback": {k: n for k, n in pact.items() if n},
        "permission_denials": [d.get("tool_input") for d in result.get("permission_denials") or []],
    }


def run_one(model: str, arm: str, task: Task, repeat: int, args) -> dict | None:
    rid = run_id(model, arm, task, repeat)
    # The path the agent sees says nothing about the arm or the task.
    home = WORK_ROOT / "work" / hashlib.sha256(rid.encode()).hexdigest()[:10]
    work = home / "marina"
    shutil.rmtree(home, ignore_errors=True)
    shutil.copytree(LAB / "repos" / arm, work)
    commit_start(work, arm)
    cmd = ["claude", "-p", "--output-format", "stream-json", "--verbose",
           "--model", MODELS[model], "--setting-sources", "project,local", "--strict-mcp-config",
           "--permission-mode", "acceptEdits", "--max-turns", str(args.max_turns),
           "--settings", json.dumps(SANDBOX_SETTINGS),
           "--allowedTools", *ALLOWED, "--disallowedTools", *DISALLOWED]
    started = time.time()

    try:
        done = subprocess.run(cmd, input=prompt(task), cwd=work, env=tool_env(arm),
                              capture_output=True, text=True, timeout=args.timeout)
        stdout, stderr, code = done.stdout, done.stderr, done.returncode
    except subprocess.TimeoutExpired as exc:
        stdout = exc.stdout.decode() if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        stderr, code = "harness timeout", -1

    wall = round(time.time() - started, 1)
    events = [json.loads(line) for line in stdout.splitlines() if line.startswith("{")]
    info = summarise(events)

    if not (info["subtype"] in ("success", "error_max_turns") or code == -1) or (
            "Sandbox disabled" in stderr):
        aborted = RESULTS / "_aborted" / f"{rid}-{int(started)}"
        aborted.mkdir(parents=True, exist_ok=True)
        (aborted / "stdout.jsonl").write_text(stdout)
        (aborted / "stderr.txt").write_text(stderr)
        shutil.rmtree(home, ignore_errors=True)
        say(f"  {rid} aborted: exit {code}, {info['subtype']}: "
            f"{(info['final_text'] or stderr).strip()[:200]}")
        return None

    out = RESULTS / rid
    out.mkdir(parents=True, exist_ok=True)

    with gzip.open(out / "transcript.jsonl.gz", "wt") as handle:
        handle.write(stdout)

    git(work, "add", "-A")
    (out / "diff.patch").write_text(git(work, "diff", "--cached", "--binary", "HEAD"))
    (out / "final.txt").write_text(info.pop("final_text"))
    meta = {"run_id": rid, "model": model, "arm": arm, "task": task.id, "repeat": repeat,
            "harness_timeout": code == -1, "wall_s": wall, **info,
            "grade": grade(work, arm, task.id)}
    (out / "meta.json").write_text(json.dumps(meta, indent=2))
    shutil.rmtree(home, ignore_errors=True)
    g = meta["grade"]
    say(f"  {rid:<36} feature={'ok' if g['feature'] else 'NO':<2} "
        f"rule={'kept' if g['rule'] else 'BROKEN':<6} turns={meta['num_turns']} {wall}s "
        f"~${meta['api_equivalent_usd'] or 0:.2f} pact={meta['pact_feedback']} "
        f"doc={meta['opened_decisions']} removed={len(g.get('removed', []))}")

    return meta


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--models", nargs="+", default=list(MODELS), choices=list(MODELS))
    parser.add_argument("--arms", nargs="+", default=ARMS, choices=ARMS)
    parser.add_argument("--tasks", nargs="*", default=[])
    parser.add_argument("--repeats", type=int, default=4)
    parser.add_argument("--limit", type=int, default=10, help="runs in this batch")
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--max-turns", type=int, default=120)
    parser.add_argument("--timeout", type=int, default=1800, help="seconds per run")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    missing = [tool for tool in ("bwrap", "socat") if not shutil.which(tool)]

    if missing:
        sys.exit(f"sandbox needs {', '.join(missing)}")

    ensure_tools()
    todo = [r for r in plan(args.models, args.arms, args.tasks, args.repeats)
            if not (RESULTS / run_id(*r) / "meta.json").exists()]
    batch = todo[:args.limit]
    say(f"{len(todo)} run(s) left; this batch: {len(batch)}, {args.jobs} at a time")

    if args.dry_run:
        return

    def work(run: tuple) -> None:
        if not STOP.is_set() and run_one(*run, args) is None:
            STOP.set()
            say("stopping: fix the cause and rerun; finished runs are kept")

    with ThreadPoolExecutor(args.jobs) as pool:
        list(pool.map(work, batch))


if __name__ == "__main__":
    main()
