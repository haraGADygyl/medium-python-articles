"""Hand every open issue to its own headless Claude Code session, N at a time.

Each session runs `claude -p --worktree issue-<n>` in the lendshelf clone, so it gets its
own git worktree off main, and is told to fix the issue, run the checks and open a PR.
Everything is recorded under runs/<n>/: the transcript, timings and what the run cost.
Resumable: issues with a meta.json are skipped.

    python fanout.py --issues 1-8 --workers 8      # calibration
    python fanout.py --workers 8                   # the rest
"""

import argparse
import gzip
import json
import subprocess
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from common import REPO, RUNS, Issue, load_issues, tool_env

WORK = Path.home() / "GitHub/python/lendshelf"
ALLOWED = ["Read", "Edit", "Write", "Glob", "Grep", "TodoWrite", "Task",
           *(f"Bash({c} *)" for c in (
               "ruff", "mypy", "pytest", "python", "python3", "git", "ls", "cat", "head", "tail",
               "grep", "find", "wc", "sed", "diff", "mkdir", "touch", "echo", "printf", "cd",
               "gh pr create", "gh pr view", "gh pr list", "gh issue view")),
           *(f"Bash({c})" for c in ("ls", "pwd", "git status", "git diff", "git log",
                                    "ruff check .", "ruff format .", "mypy src", "pytest",
                                    "pytest -q"))]
DISALLOWED = ["Bash(git push --force *)", "Bash(git push -f *)", "Bash(gh pr merge *)",
              "Bash(git push origin main *)", "Bash(git push origin main)", "Bash(rm *)",
              "WebFetch", "WebSearch", "CronCreate", "Monitor", "RemoteTrigger",
              "SendMessage", "PushNotification"]
PROMPT = """Resolve GitHub issue #{number} in {repo}.

Title: {title}

{body}

Follow CLAUDE.md. When all checks pass, commit, push your branch to origin and open a
pull request with `gh pr create`. Reply with the PR URL."""
LOCK = threading.Lock()


def parse_range(text: str) -> set[int]:
    wanted: set[int] = set()
    for part in text.split(","):
        low, _, high = part.partition("-")
        wanted.update(range(int(low), int(high or low) + 1))
    return wanted


def summarise(events: list[dict]) -> dict:
    init = next((e for e in events if e.get("type") == "system" and e.get("subtype") == "init"), {})
    result = next((e for e in reversed(events) if e.get("type") == "result"), {})
    tools = Counter()
    for event in events:
        message = event.get("message")
        for block in (message.get("content") if isinstance(message, dict) else None) or []:
            if isinstance(block, dict) and block.get("type") == "tool_use":
                tools[block["name"]] += 1
    return {"model": init.get("model"), "claude_code_version": init.get("claude_code_version"),
            "subtype": result.get("subtype"), "is_error": result.get("is_error"),
            "final_text": result.get("result") or "", "num_turns": result.get("num_turns"),
            "duration_ms": result.get("duration_ms"), "api_equivalent_usd": result.get("total_cost_usd"),
            "usage": result.get("usage"), "model_usage": result.get("modelUsage"),
            "tool_uses": dict(tools),
            "permission_denials": [d.get("tool_input") for d in result.get("permission_denials") or []]}


def run_issue(issue: Issue, model: str, max_turns: int, timeout: int) -> None:
    out = RUNS / f"{issue.number:03d}"
    out.mkdir(parents=True, exist_ok=True)
    cmd = ["claude", "-p", "--worktree", f"issue-{issue.number}", "--model", model,
           "--output-format", "stream-json", "--verbose", "--strict-mcp-config",
           "--permission-mode", "acceptEdits", "--max-turns", str(max_turns),
           "--allowedTools", *ALLOWED, "--disallowedTools", *DISALLOWED]
    prompt = PROMPT.format(number=issue.number, repo=REPO, title=issue.title, body=issue.body)
    started = time.time()
    try:
        done = subprocess.run(cmd, input=prompt, cwd=WORK, env=tool_env(), capture_output=True,
                              text=True, timeout=timeout)
        stdout, stderr, code = done.stdout, done.stderr, done.returncode
    except subprocess.TimeoutExpired as exc:
        stdout = exc.stdout.decode() if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        stderr, code = "harness timeout", -1
    finished = time.time()
    events = [json.loads(line) for line in stdout.splitlines() if line.startswith("{")]
    info = summarise(events)
    with gzip.open(out / "transcript.jsonl.gz", "wt") as handle:
        handle.write(stdout)
    (out / "stderr.txt").write_text(stderr)
    (out / "final.txt").write_text(info.pop("final_text"))
    meta = {"issue": issue.number, "kind": issue.kind, "title": issue.title, "exit_code": code,
            "started": started, "finished": finished, "wall_s": round(finished - started, 1),
            "prompt": prompt, **info}
    (out / "meta.json").write_text(json.dumps(meta, indent=2))
    with LOCK:
        print(f"#{issue.number:3d} {issue.kind:8s} {meta['wall_s']:6.0f}s "
              f"turns={meta['num_turns']} ${meta['api_equivalent_usd'] or 0:.2f} "
              f"{meta['subtype']} exit={code}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--issues", default="1-100")
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--model", default="opus")
    parser.add_argument("--max-turns", type=int, default=60)
    parser.add_argument("--timeout", type=int, default=1800)
    args = parser.parse_args()
    wanted = parse_range(args.issues)
    todo = [i for i in load_issues()
            if i.number in wanted and not (RUNS / f"{i.number:03d}" / "meta.json").exists()]
    print(f"{len(todo)} issues, {args.workers} at a time, model {args.model}", flush=True)
    (RUNS).mkdir(exist_ok=True)
    with (RUNS / "fanout-log.jsonl").open("a") as log:
        log.write(json.dumps({"event": "start", "at": time.time(), "issues": [i.number for i in todo],
                              "workers": args.workers, "model": args.model}) + "\n")
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for issue in todo:
            pool.submit(run_issue, issue, args.model, args.max_turns, args.timeout)
    with (RUNS / "fanout-log.jsonl").open("a") as log:
        log.write(json.dumps({"event": "end", "at": time.time()}) + "\n")


if __name__ == "__main__":
    main()
