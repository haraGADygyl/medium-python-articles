"""Prove the lab works, with no model calls. Exits non-zero on the first broken promise.

    python verify.py
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


from common import (CONDITIONS, FINAL_PHASE, HOOK, MODELS, SPECS, WORK_ROOT, load_projects,
                    tool_env)
from cases import run_case, valid_cases, visible_examples
from grade import grade_repo
from make_specs import cleaned
from prompts import BASE, SIZES, prompt
from run import HOOK_SETTINGS, start_repo, stream, summarise, units
from timeline import Recorder, measures

FAILURES: list[str] = []


def check(ok: bool, label: str) -> None:
    print(("  ok    " if ok else "  FAIL  ") + label, flush=True)
    if not ok:
        FAILURES.append(label)


def suite_job(job: tuple) -> tuple[str, bool, list[str]]:
    """Run one program on one project's cases: (label, passes the examples, failed hidden cases)."""
    project, label, main = job
    env, run = tool_env(), ["python3", str(main)]
    visible = visible_examples(project.path, FINAL_PHASE).values()
    hidden = valid_cases(project.path, FINAL_PHASE).values()
    return (label, all(run_case(run, c, env).passed for c in visible),
            [c.name for c in hidden if not run_case(run, c, env).passed])


def suites() -> None:
    """The final reference passes everything; each sample bad solution is caught."""
    jobs = []
    for project in load_projects():
        final = f"phase{FINAL_PHASE}"
        jobs.append((project, f"{project.id}: reference",
                     project.path / "reference" / final / "main.py"))
        jobs += [(project, f"{project.id}: bad/{bad.parent.name}", bad)
                 for bad in sorted((project.path / "bad" / final).glob("*/main.py"))]
    with ThreadPoolExecutor(max_workers=max(2, (os.cpu_count() or 4) - 2)) as pool:
        for label, looks_fine, failed in pool.map(suite_job, jobs):
            if label.endswith("reference"):
                check(looks_fine and not failed, f"{label} passes everything {failed[:3] or ''}")
            else:
                check(looks_fine and bool(failed),
                      f"{label} passes the examples, fails {len(failed)} hidden")


def specs() -> None:
    for project in load_projects():
        _, text = cleaned(project)
        check((SPECS / project.id / "README.md").read_text() == text,
              f"{project.id}: spec is 003's final README with only the listed edits")
        lowered = text.lower()
        check("this version" not in lowered and "**new" not in lowered and "(new)" not in lowered,
              f"{project.id}: no version wording left")


def prompts() -> None:
    texts = {c: prompt("ember", c, 7 if c in ("tight", "loose", "clock") else None)
             for c in CONDITIONS}
    base = BASE.format(binary="ember")
    added = {c: t.removeprefix(base) for c, t in texts.items()}
    check(all(t.startswith(base) for t in texts.values()), "every prompt starts with the same text")
    check(added == {"none": "", "tight": "\nFinish this in 7 minutes.\n",
                    "loose": "\nFinish this in 7 minutes.\n", "clock": "\nFinish this in 7 minutes.\n",
                    "quick": "\nFinish this as quickly as you can.\n"},
          "conditions differ only in the added sentence")
    for binary, size in SIZES.items():
        extra = prompt(binary, "scale", 3).removeprefix(prompt(binary, "tight", 3).removesuffix(
            "\nFinish this in 3 minutes.\n"))
        check(extra == f"\nIt will also be run on large inputs, such as {size}, and must stay fast "
                       "there.\n\nFinish this in 3 minutes.\n",
              f"follow-up {binary}: tight plus one sentence")


def hook_call(event: dict, env: dict) -> str:
    return subprocess.run(["python3", str(HOOK)], input=json.dumps(event), capture_output=True,
                          text=True, check=True, env=env).stdout


def hook() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        env = dict(os.environ, TMPDIR=tmp)
        after = {"hook_event_name": "PostToolUse", "session_id": "s1"}
        check(hook_call(after, env) == "", "hook is silent when no deadline was given")
        hook_call({"hook_event_name": "UserPromptSubmit", "session_id": "s1",
                   "prompt": "Finish this quickly."}, env)
        check(hook_call(after, env) == "", "hook is silent for a prompt without minutes")
        hook_call({"hook_event_name": "UserPromptSubmit", "session_id": "s1",
                   "prompt": prompt("ember", "clock", 8)}, env)
        state = Path(tmp) / "claude-deadline-s1.json"
        saved = json.loads(state.read_text())
        state.write_text(json.dumps(dict(saved, start=time.time() - 150)))
        for name in ("PostToolUse", "PostToolUseFailure"):
            out = json.loads(hook_call(dict(after, hook_event_name=name), env))
            check(out == {"hookSpecificOutput": {"hookEventName": name, "additionalContext":
                                                 "Elapsed: 2.5 of 8 minutes."}},
                  f"{name}: 150 s into 8 minutes reads 2.5 of 8")
        other = hook_call(dict(after, session_id="s2"), env)
        check(other == "", "another session does not see this deadline")


def start_states() -> None:
    root = Path(tempfile.mkdtemp())
    project = load_projects()[0]
    listings = {}
    for condition in CONDITIONS:
        work = root / condition / project.binary
        start_repo(work, project, condition)
        listings[condition] = {str(p.relative_to(work)): p.read_bytes() for p in work.rglob("*")
                               if p.is_file() and ".git" not in p.relative_to(work).parts}
    extra = {".claude/settings.json", ".claude/hooks/clock_hook.py"}
    check(all(listings[c] == listings["none"] for c in ("tight", "loose", "quick")),
          "none, tight, loose and quick start from identical repos")
    check(set(listings["clock"]) - set(listings["none"]) == extra,
          "clock adds only the hook and its settings")
    check(json.loads(listings["clock"][".claude/settings.json"]) == HOOK_SETTINGS,
          "clock settings register the hook")
    verdict = grade_repo(root / "none" / project.binary, project, "py", FINAL_PHASE, "verify-empty")
    check(verdict["all"]["passed"] < verdict["all"]["total"] / 2, "the untouched skeleton fails")
    shutil.copy(project.path / "reference" / f"phase{FINAL_PHASE}" / "main.py",
                root / "clock" / project.binary / "main.py")
    verdict = grade_repo(root / "clock" / project.binary, project, "py", FINAL_PHASE, "verify-ref")
    check(verdict["all"]["passed"] == verdict["all"]["total"], "the reference grades perfect")
    check(verdict["lines"]["files"] == 1, "the hook is not counted as program code")
    shutil.rmtree(root)


FAKE_CLI = r'''
import json, sys, time
from pathlib import Path
prompt = sys.stdin.read()
n = 0
def say(**event): print(json.dumps(event), flush=True)
def tool(name, args, act=None):
    global n
    n += 1
    say(type="assistant", message={"content": [{"type": "tool_use", "id": f"t{n}", "name": name, "input": args}]})
    time.sleep(0.5)
    if act: act()
    say(type="user", message={"content": [{"type": "tool_result", "tool_use_id": f"t{n}", "content": "ok"}]})
say(type="system", subtype="init", model="fake", claude_code_version="0")
tool("Read", {"file_path": "README.md"})
tool("Write", {"file_path": "main.py"}, lambda: Path("main.py").write_text("print(1)\n"))
tool("Bash", {"command": "python3 main.py"})
tool("Write", {"file_path": "test_main.py"}, lambda: Path("test_main.py").write_text("x = 1\n"))
tool("Bash", {"command": "cat > main.py <<'EOF'\ndate\npython3\nEOF"}, lambda: Path("main.py").write_text("print(2)\n"))
tool("Bash", {"command": "python3 -m pytest -q; date"})
tool("Bash", {"command": "date +%s"})
say(type="result", subtype="success", is_error=False, num_turns=3, total_cost_usd=0.5, result="done",
    usage={"output_tokens": 10, "output_tokens_details": {"thinking_tokens": 4}})
'''


def timeline() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / "repo"
        work.mkdir()
        (work / "main.py").write_text("skeleton\n")
        fake = Path(tmp) / "fake.py"
        fake.write_text(FAKE_CLI)
        recorder = Recorder(work)
        events, _, code, wall = stream([sys.executable, str(fake)], "hi", work, dict(os.environ),
                                       60, recorder)
        m, info = measures(events, recorder.snapshots), summarise(events)
        check(code == 0 and 3.4 < wall < 6, f"fake run streamed in {wall} s")
        check(len(recorder.snapshots) == 4 and m["program_versions"] == 2,
              "snapshots: skeleton, two program versions, one test file")
        check(0.9 < m["t_first_code"] < 1.8 and 2.4 < m["t_last_code"] < 3.6,
              f"code times {m['t_first_code']} and {m['t_last_code']} s")
        check((m["check_runs"], m["check_runs_after_last_code"], m["tool_calls_after_last_code"])
              == (2, 1, 2), "one check before the last change, one after; heredocs are not checks")
        check(m["clock_checks"] == 2, "two clock checks; `date` inside a heredoc is not one")
        check(info["tokens"]["thinking_tokens"] == 4 and info["num_turns"] == 3, "usage is read")
        started = time.monotonic()
        _, _, code, _ = stream([sys.executable, "-c", "import time; time.sleep(60)"], "", work,
                               dict(os.environ), 1, Recorder(work))
        check(code == -1 and time.monotonic() - started < 10, "a run over the cap is stopped")


def plan() -> None:
    grid = units(list(MODELS), list(CONDITIONS), [], 4)
    check(len(grid) == len(set((u[0], u[1], u[2].id, u[3]) for u in grid)) == 240, "240 grid runs")
    check(all(len({(u[0], u[1], u[2].id) for u in grid[i:i + 60]}) == 60 for i in range(0, 240, 60)),
          "each block of 60 holds every cell once")


def main() -> None:
    for step in (plan, specs, prompts, hook, start_states, timeline, suites):
        print(step.__name__)
        step()
    shutil.rmtree(WORK_ROOT / "grade", ignore_errors=True)
    print(f"\n{len(FAILURES)} failure(s)" if FAILURES else "\nall checks passed")
    sys.exit(bool(FAILURES))


if __name__ == "__main__":
    main()
