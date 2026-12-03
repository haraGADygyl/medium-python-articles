"""Run Claude Code headless on the task grid, grade each run, keep everything.

Uses the Claude Code subscription the `claude` CLI is logged in with (no API
key). Resumable: finished runs are skipped. Stops at the first run that fails
for an infrastructure reason (usage limit, auth, crash), without recording it.

    python run.py --repeats 1 --limit 60             # calibration: every condition x task once
    python run.py --models sonnet --limit 40         # next 40 Sonnet runs (both efforts)
    python run.py --models fable --efforts low --dry-run

Every request goes through harness/proxy.py on localhost, which records the effort level
and thinking setting Claude Code sent; meta.json keeps the counts ("requests").
"""

import argparse
import gzip
import json
import random
import shutil
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

from common import (EASY_REPEATS, EASY_TASKS, EFFORTS, MODELS, RESULTS, TIERS, WORK_ROOT, build_start, git, load_tasks,
                    tool_env)
from grade import grade_repo

# Calibration showed agents use far more shell than the first allowlist covered (git stash,
# scratch files, here-documents, hex dumps); refused calls cost turns, Haiku's most. This
# list allows ordinary development commands, still without rm, network tools or sudo.
# Subshells "( ... )" and "cd <dir> && git ..." stay refused by Claude Code's own safety
# checks whatever the allowlist says; refusals are recorded per run.
ALLOWED = ["Read", "Edit", "Write", "MultiEdit", "Glob", "Grep", "TodoWrite", "Task",
           *(f"Bash({command} *)" for command in (
               "python", "python3", "pytest", "ruff", "mypy", "git", "ls", "cat", "head",
               "tail", "grep", "rg", "find", "wc", "sed", "awk", "sort", "uniq", "cut", "tr",
               "diff", "cmp", "od", "xxd", "hexdump", "file", "stat", "mkdir", "touch", "cp",
               "mv", "printf", "echo", "cd", "pwd", "set", "env", "true", "xargs", "tee",
               "PYTHONPATH=* python", "PYTHONPATH=* python3", "PYTHONPATH=* pytest",
               "PYTHONPATH=* mypy")),
           *(f"Bash({command})" for command in ("ls", "pwd", "git status", "git diff", "true"))]
DISALLOWED = ["WebFetch", "WebSearch", "CronCreate", "CronDelete", "CronList", "DesignSync",
              "ListAgents", "Monitor", "EnterWorktree", "ExitWorktree", "SendMessage",
              "PushNotification", "RemoteTrigger"]
SEED = 20261124
PROXY_PORT = 8765
PROXY_LOG = WORK_ROOT / "proxy-requests.jsonl"
# Claude Code's sandbox (bubblewrap + socat on Linux): Bash runs without permission
# prompts, writes are confined to the working copy, and the network is blocked. Without
# it, Claude Code's safety checks refuse subshells and "cd ... && git" whatever the
# allowlist says. The allowlist above still applies to non-Bash tools.
SANDBOX_SETTINGS = {"sandbox": {"enabled": True, "autoAllowBashIfSandboxed": True}}


def plan(models, efforts, task_ids, tiers, repeats) -> list[tuple]:
    tasks = [t for t in load_tasks() if (not task_ids or t.id in task_ids)
             and (not tiers or t.tier in tiers)]
    # Repeat by repeat, shuffled within each, so a partial batch covers every
    # model and task evenly and no model is run at a systematically different time.
    rng = random.Random(SEED)
    ordered = []
    for repeat in range(1, repeats + 1):
        chunk = [(model, effort, task, repeat) for model in models for effort in efforts
                 for task in tasks if task.id not in EASY_TASKS or repeat <= EASY_REPEATS]
        rng.shuffle(chunk)
        ordered += chunk
    return [(f"{model}-{effort}-{task.id}-r{repeat}", model, effort, task, repeat)
            for model, effort, task, repeat in ordered]


def start_proxy() -> subprocess.Popen:
    proxy = subprocess.Popen([sys.executable, str(Path(__file__).with_name("proxy.py")),
                              str(PROXY_PORT), str(PROXY_LOG)],
                             stderr=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
    time.sleep(1)
    return proxy


def take_requests() -> dict:
    """Effort levels, thinking modes and models of the requests since the last call."""
    lines = PROXY_LOG.read_text().splitlines() if PROXY_LOG.exists() else []
    PROXY_LOG.write_text("")
    efforts, thinking, models = Counter(), Counter(), Counter()
    for line in lines:
        request = json.loads(line)
        if not request["path"].startswith("/v1/messages") or "count_tokens" in request["path"]:
            continue
        efforts[(request.get("output_config") or {}).get("effort") or "none"] += 1
        thinking[(request.get("thinking") or {}).get("type") or "none"] += 1
        models[request.get("model") or "?"] += 1
    return {"efforts": dict(efforts), "thinking": dict(thinking), "models": dict(models),
            "count": sum(models.values())}


def agent_env() -> dict[str, str]:
    env = {key: value for key, value in tool_env().items()
           if key not in ("CLAUDE_EFFORT", "CLAUDE_CODE_EFFORT_LEVEL")}
    env["ANTHROPIC_BASE_URL"] = f"http://127.0.0.1:{PROXY_PORT}"
    return env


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
    }


def run_one(run_id: str, model: str, effort: str, task, repeat: int, max_turns: int,
            timeout: int, sandbox: bool) -> dict | None:
    work = WORK_ROOT / run_id
    build_start(work, task)
    take_requests()  # drop anything logged between runs
    cmd = ["claude", "-p", "--output-format", "stream-json", "--verbose",
           "--model", MODELS[model], "--effort", effort, "--setting-sources", "project,local", "--strict-mcp-config",
           "--permission-mode", "acceptEdits", "--max-turns", str(max_turns),
           "--allowedTools", *ALLOWED, "--disallowedTools", *DISALLOWED]
    if sandbox:
        cmd += ["--settings", json.dumps(SANDBOX_SETTINGS)]
    started = time.time()
    try:
        done = subprocess.run(cmd, input=task.prompt, cwd=work, env=agent_env(),
                              capture_output=True, text=True, timeout=timeout)
        stdout, stderr, code = done.stdout, done.stderr, done.returncode
    except subprocess.TimeoutExpired as exc:
        stdout = exc.stdout.decode() if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        stderr, code = "harness timeout", -1
    events = [json.loads(line) for line in stdout.splitlines() if line.startswith("{")]
    info = summarise_transcript(events)
    requests = take_requests()

    finished_normally = info["subtype"] in ("success", "error_max_turns") or code == -1
    if sandbox and "Sandbox disabled" in stderr:
        finished_normally = False  # it would have run unsandboxed: not the lab's condition
    main_efforts = {level for level in requests["efforts"] if level != "none"}
    if finished_normally and main_efforts - {effort}:
        finished_normally = False  # Claude Code sent another effort level: not the condition
        stderr += f"\nunexpected effort levels sent: {requests}"
    if not finished_normally:
        aborted = RESULTS / "_aborted" / f"{run_id}-{int(started)}"
        aborted.mkdir(parents=True, exist_ok=True)
        (aborted / "stdout.jsonl").write_text(stdout)
        (aborted / "stderr.txt").write_text(stderr)
        shutil.rmtree(work, ignore_errors=True)
        print(f"  aborted: exit {code}, subtype {info['subtype']}: "
              f"{(info['final_text'] or stderr).strip()[:200]}")
        return None

    verdict = grade_repo(work, task)
    out = RESULTS / run_id
    out.mkdir(parents=True, exist_ok=True)
    with gzip.open(out / "transcript.jsonl.gz", "wt") as handle:
        handle.write(stdout)
    (out / "diff.patch").write_text(git(work, "diff", "--cached", "HEAD"))
    (out / "final.txt").write_text(info.pop("final_text"))
    meta = {"run_id": run_id, "task": task.id, "tier": task.tier, "baseline": task.baseline,
            "repeat": repeat, "sandbox": sandbox,
            "model_alias": model, "effort": effort, "requests": requests,
            "prompt": task.prompt, "harness_timeout": code == -1,
            "wall_s": round(time.time() - started, 1), **info, "grade": verdict}
    (out / "meta.json").write_text(json.dumps(meta, indent=2))
    shutil.rmtree(work, ignore_errors=True)
    return meta


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--models", nargs="+", default=list(MODELS), choices=list(MODELS))
    parser.add_argument("--efforts", nargs="+", default=EFFORTS, choices=EFFORTS)
    parser.add_argument("--tasks", nargs="*", default=[])
    parser.add_argument("--tiers", nargs="*", default=[], choices=TIERS)
    parser.add_argument("--repeats", type=int, default=4)
    parser.add_argument("--limit", type=int, default=10, help="new runs in this batch")
    parser.add_argument("--max-turns", type=int, default=40)
    parser.add_argument("--timeout", type=int, default=1200, help="seconds per run")
    parser.add_argument("--no-sandbox", action="store_true", help="run without Claude Code's sandbox")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    sandbox = not args.no_sandbox
    missing = [tool for tool in ("bwrap", "socat") if sandbox and not shutil.which(tool)]
    if missing and not args.dry_run:
        sys.exit(f"sandbox needs {', '.join(missing)} (apt install bubblewrap socat), "
                 "or pass --no-sandbox")

    todo = [p for p in plan(args.models, args.efforts, args.tasks, args.tiers, args.repeats)
            if not (RESULTS / p[0] / "meta.json").exists()]
    print(f"{len(todo)} run(s) left; this batch: {min(args.limit, len(todo))}")
    if args.dry_run:
        for run_id, *_ in todo[:args.limit]:
            print(" ", run_id)
        return
    proxy = start_proxy()
    try:
        run_batch(todo[:args.limit], args, sandbox)
    finally:
        proxy.terminate()


def run_batch(batch: list[tuple], args, sandbox: bool) -> None:
    for run_id, model, effort, task, repeat in batch:
        print(f"{run_id} ...", flush=True)
        meta = run_one(run_id, model, effort, task, repeat, args.max_turns, args.timeout,
                       sandbox)
        if meta is None:
            print("stopping: fix the cause (or wait for the usage window) and rerun; "
                  "finished runs are kept")
            return
        g = meta["grade"]
        extra = f" kills={g['kills']}/{g['mutants']}" if "kills" in g else ""
        print(f"  {g['outcome']:<5} {'; '.join(g['reasons'])}{extra}  model={meta['model_id']} "
              f"turns={meta['num_turns']} {meta['wall_s']}s "
              f"~${meta['api_equivalent_usd'] or 0:.2f} equiv"
              f"  denied={len(meta['permission_denials'])} sent={meta['requests']['efforts']}",
              flush=True)


if __name__ == "__main__":
    main()
