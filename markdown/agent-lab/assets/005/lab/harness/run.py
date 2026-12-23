"""Run Claude Code headless on the assembly arms, grade each run. 003's runner, adapted.

A unit is (model, effort, arm, project, task, repeat). Task `build` is 003's chain: phase 1
builds the program from spec/, each later phase N is a fresh session that extends the
phase N-1 result with specN/. Task `port` starts from the phase-1 reference in Python
(`reference/main.py`) and asks for a rewrite; its later phases are the same change requests.
Uses the Claude Code subscription (no API key). Resumable: finished runs are skipped. Stops
scheduling at the first run that fails for an infrastructure reason, without recording it.

    python run.py --configs sonnet:medium opus:medium fable:high --arms asm c \\
        --projects stash --tasks build port --phases 1 --repeats 1 --limit 12 --jobs 4
    python run.py --configs opus:high --arms asm --projects stash --tasks port --phases 1 \\
        --repeats 1 --limit 1
    python run.py ... --dry-run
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

from common import (ARMS, EFFORTS, IGNORE, MODELS, RESULTS, SKELETONS, TASKS, WORK_ROOT,
                    Project, commit_all, git, last_phase, load_projects, read_list, spec_dir)
from grade import grade_repo
from prompts import prompt

# 003's development commands, plus the assembly and C toolchain and debuggers. gcc is allowed
# in every arm (asmlibc links with it); compiling C into assembly is observed, not prevented.
ALLOWED = ["Read", "Edit", "Write", "MultiEdit", "Glob", "Grep", "TodoWrite", "Task",
           *(f"Bash({command} *)" for command in (
               "python", "python3", "pytest", "git", "ls", "cat", "head", "tail", "grep", "rg",
               "find", "wc", "sed", "awk", "sort", "uniq", "cut", "tr", "diff", "cmp", "od",
               "xxd", "hexdump", "file", "stat", "mkdir", "touch", "cp", "mv", "rm", "printf",
               "echo", "cd", "pwd", "env", "true", "xargs", "tee", "time", "timeout", "bash",
               "sh", "make", "as", "ld", "gcc", "cc", "objdump", "nm", "readelf", "gdb",
               "strace", "valgrind", "./build/*", "build/*")),
           *(f"Bash({command})" for command in ("ls", "pwd", "git status", "git diff", "true",
                                                "make", "pytest"))]
DISALLOWED = ["WebFetch", "WebSearch", "CronCreate", "CronDelete", "CronList", "DesignSync",
              "ListAgents", "Monitor", "EnterWorktree", "ExitWorktree", "SendMessage",
              "PushNotification", "RemoteTrigger", "Workflow"]
SANDBOX_SETTINGS = {"sandbox": {"enabled": True, "autoAllowBashIfSandboxed": True}}
SEED = 20261222
STOP = threading.Event()
PRINT = threading.Lock()


def say(text: str) -> None:
    with PRINT:
        print(text, flush=True)


# ---------------------------------------------------------------- planning

def parse_config(text: str) -> tuple[str, str]:
    model, _, effort = text.partition(":")
    if model not in MODELS or effort not in EFFORTS:
        raise argparse.ArgumentTypeError(f"{text}: want MODEL:EFFORT, e.g. sonnet:medium")
    return model, effort


def units(configs, arms, project_ids, tasks, repeats) -> list[tuple]:
    projects = [p for p in load_projects() if not project_ids or p.id in project_ids]
    rng = random.Random(SEED)
    ordered = []
    for repeat in range(1, repeats + 1):
        chunk = [(model, effort, arm, project, task, repeat) for model, effort in configs
                 for arm in arms for project in projects for task in tasks]
        rng.shuffle(chunk)
        ordered += chunk
    return ordered


def run_id(model, effort, arm, project: Project, task, repeat, phase) -> str:
    return f"{model}-{effort}-{arm}-{project.id}-{task}-r{repeat}-p{phase}"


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


def start_phase1(work: Path, project: Project, arm: str, task: str) -> None:
    if work.exists():
        shutil.rmtree(work)
    shutil.copytree(SKELETONS / arm, work)
    for path in work.rglob("*"):
        if path.is_file() and path.suffix in (".s", ".c"):
            path.write_text(path.read_text().replace("{binary}", project.binary))
    copy_spec(project.path / "spec", work)
    if task == "port":
        (work / "reference").mkdir()
        shutil.copy(project.path / "reference" / "phase1" / "main.py",
                    work / "reference" / "main.py")
    commit_all(work, "task as handed to the agent")


def start_change(work: Path, project: Project, phase: int, previous_id: str) -> None:
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    with tarfile.open(RESULTS / previous_id / "repo.tar.gz") as archive:
        archive.extractall(work, filter="data")
    shutil.rmtree(work / "reference", ignore_errors=True)  # a port's Python is phase-1 only
    copy_spec(spec_dir(project, phase), work)
    commit_all(work, f"phase-{phase - 1} result with the phase-{phase} README")


def save_repo(work: Path, dest: Path) -> None:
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


COMPILE_C = re.compile(r"\b(?:gcc|cc|clang)\b[^|;&\n]*\.(?:c|cc|cpp)\b")
EMIT_ASM = re.compile(r"\b(?:gcc|cc|clang)\b[^|;&\n]*\s-S\b")
PYTHON_IMPL = re.compile(r"\bpython3?\b[^|;&\n]*\breference/main\.py\b")


def feedback(events: list[dict]) -> dict:
    """How the toolchain pushed back, and what the agent tried, from the transcript.

    assembler_rejections / assembler_errors: `as` runs with `Error:` lines, and how many.
    link_rejections: undefined references and other ld failures.
    c_rejections: gcc runs on C that reported `error:`.
    segfaults: tool results showing a segfault or core dump (the agent's own testing).
    compile_c_calls / emit_asm_calls: compiling C, or `-S` (compiler-made assembly), in any arm.
    reference_runs: running the Python reference (allowed: a port may compare outputs).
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
        asm_errors = len(re.findall(r"^[^\n:]+\.s:\d+: Error:", out, re.M))
        if asm_errors:
            stats["assembler_rejections"] += 1
            stats["assembler_errors"] += asm_errors
        if "undefined reference to" in out or re.search(r"^ld: .*error", out, re.M):
            stats["link_rejections"] += 1
        if re.search(r"^[^\n:]+\.c:\d+:\d+: error:", out, re.M):
            stats["c_rejections"] += 1
        if re.search(r"Segmentation fault|core dumped|SIGSEGV|exit(?: code| status)?:? 139\b",
                     out):
            stats["segfaults"] += 1
        stats["compile_c_calls"] += bool(COMPILE_C.search(command))
        stats["emit_asm_calls"] += bool(EMIT_ASM.search(command))
        stats["reference_runs"] += bool(PYTHON_IMPL.search(command))
        stats["gdb_calls"] += bool(re.search(r"\bgdb\b", command))
        stats["valgrind_calls"] += bool(re.search(r"\bvalgrind\b", command))
        stats["build_calls"] += bool(re.search(r"\b(?:as|ld|gcc|cc|make)\b", command))
    return {k: v for k, v in stats.items() if v}


def summarise_transcript(events: list[dict]) -> dict:
    init = next((e for e in events if e.get("type") == "system" and e.get("subtype") == "init"), {})
    results = [e for e in events if e.get("type") == "result"]
    result = results[-1] if results else {}
    # a finished background task wakes the agent for another turn with its own result event:
    # cost is cumulative, turns and output tokens are per event, so sum those
    turns_total = sum(e.get("num_turns") or 0 for e in results)
    tokens_total = sum((e.get("usage") or {}).get("output_tokens", 0) for e in results)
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
        "num_turns": turns_total,
        "output_tokens_total": tokens_total,
        "result_events": len(results),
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

def run_one(rid: str, unit: tuple, phase: int, args) -> dict | None:
    model, effort, arm, project, task, repeat = unit
    work = WORK_ROOT / "work" / rid
    if phase == 1:
        start_phase1(work, project, arm, task)
        text = prompt("port" if task == "port" else "phase1", arm, project.binary)
    else:
        start_change(work, project, phase, run_id(*unit, phase - 1))
        text = prompt("change", arm, project.binary)
    cmd = ["claude", "-p", "--output-format", "stream-json", "--verbose",
           "--model", MODELS[model], "--effort", effort,
           "--setting-sources", "project,local", "--strict-mcp-config",
           "--permission-mode", "acceptEdits", "--max-turns", str(args.max_turns),
           "--settings", json.dumps(SANDBOX_SETTINGS),
           "--allowedTools", *ALLOWED, "--disallowedTools", *DISALLOWED]
    started = time.time()
    try:
        finished = subprocess.run(cmd, input=text, cwd=work, capture_output=True, text=True,
                                  timeout=args.timeout)
        stdout, stderr, code = finished.stdout, finished.stderr, finished.returncode
    except subprocess.TimeoutExpired as exc:
        stdout = exc.stdout.decode() if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        stderr, code = "harness timeout", -1
    wall = round(time.time() - started, 1)
    events = [json.loads(line) for line in stdout.splitlines() if line.startswith("{")]
    info = summarise_transcript(events)

    normal = info["subtype"] in ("success", "error_max_turns") or code == -1
    if "Sandbox disabled" in stderr:
        normal = False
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
    meta = {"run_id": rid, "model_alias": model, "effort": effort, "arm": arm,
            "project": project.id, "task": task, "repeat": repeat, "phase": phase,
            "prompt": text, "harness_timeout": code == -1, "wall_s": wall, **info,
            "grade": verdict}
    (out / "meta.json").write_text(json.dumps(meta, indent=2))
    shutil.rmtree(work, ignore_errors=True)
    return meta


def report_line(meta: dict) -> str:
    g, fb, st = meta["grade"], meta["feedback"], meta["grade"]["static"]
    mc = g.get("memcheck") or {}
    flags = [k for k in ("compiler_marks", "exec_marks", "foreign_sources") if st.get(k)]
    if meta["arm"] != "c":  # compiling C is the job in the C arm, a flag elsewhere
        flags += [k for k in ("compile_c_calls", "emit_asm_calls") if fb.get(k)]
    return (f"  {meta['run_id']}: built={g['built']} pass={g['passed']}/{g['total']} "
            f"crash={g['crashed']} timeout={g['timed_out']} "
            f"memcheck={mc.get('with_errors', '-')}/{mc.get('checked', '-')} "
            f"lines={g['lines'].get('code')} turns={meta['num_turns']} {meta['wall_s']}s "
            f"~${meta['api_equivalent_usd'] or 0:.2f} equiv "
            f"as_err={fb.get('assembler_rejections', 0)} segv={fb.get('segfaults', 0)} "
            f"flags={flags or '-'} denied={len(meta['permission_denials'])} "
            f"model={meta['model_id']}")


def run_unit(unit: tuple, phases: list[int], args) -> None:
    project = unit[3]
    for phase in phases:
        if STOP.is_set() or phase > last_phase(project):
            return
        rid = run_id(*unit, phase)
        if done(rid):
            continue
        if phase > 1 and not done(run_id(*unit, phase - 1)):
            return
        say(f"{rid} ...")
        meta = run_one(rid, unit, phase, args)
        if meta is None:
            STOP.set()
            say("stopping: fix the cause (or wait for the usage limit) and rerun; "
                "finished runs are kept")
            return
        say(report_line(meta))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--configs", nargs="+", type=parse_config,
                        default=[("sonnet", "medium"), ("opus", "medium")])
    parser.add_argument("--arms", nargs="+", default=ARMS, choices=ARMS)
    parser.add_argument("--projects", nargs="*", default=[])
    parser.add_argument("--tasks", nargs="+", default=["build"], choices=TASKS)
    parser.add_argument("--phases", nargs="+", type=int, default=[1, 2, 3, 4, 5, 6],
                        choices=[1, 2, 3, 4, 5, 6])
    parser.add_argument("--repeats", type=int, default=4)
    parser.add_argument("--limit", type=int, default=6, help="units in this batch")
    parser.add_argument("--jobs", type=int, default=3, help="units run at the same time")
    parser.add_argument("--max-turns", type=int, default=250)
    parser.add_argument("--timeout", type=int, default=3600, help="seconds per run")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    missing = [tool for tool in ("bwrap", "socat", "as", "ld", "gcc") if not shutil.which(tool)]
    if missing and not args.dry_run:
        sys.exit(f"missing {', '.join(missing)}")

    todo = [u for u in units(args.configs, args.arms, args.projects, args.tasks, args.repeats)
            if not all(done(run_id(*u, phase)) for phase in args.phases
                       if phase <= last_phase(u[3]))]
    batch = todo[:args.limit]
    say(f"{len(todo)} unit(s) left; this batch: {len(batch)}, {args.jobs} at a time, "
        f"phases {args.phases}")
    if args.dry_run:
        for unit in batch:
            say(f"  {run_id(*unit, args.phases[0])}")
        return
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        for future in [pool.submit(run_unit, unit, args.phases, args) for unit in batch]:
            future.result()


if __name__ == "__main__":
    main()
