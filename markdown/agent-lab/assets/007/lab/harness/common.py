"""Paths, models, conditions, tool environments, and how task repos are put together."""

import json
import os
import shutil
import subprocess
from pathlib import Path

LAB = Path(__file__).resolve().parents[1]
MASTER = LAB / "toolshed"  # the correct repo with its full tests; agents never see it
TASKS = LAB / "tasks"
RESULTS = LAB / "runs"
PILOT = RESULTS / "_pilot2"  # _pilot1 used an easier version of the lab, kept with it
PACKAGE = Path("src/toolshed")

# An agent can see these folder names through PATH, so they say nothing about the experiment.
WORK_ROOT = Path(os.environ.get("BUILDLAB7_ROOT", Path.home() / ".cache" / "buildlab7"))
PLAIN = WORK_ROOT / "env-a"
WITH_MUTMUT = WORK_ROOT / "env-b"
CLAUDE = WORK_ROOT / "claude"  # a copy of the CLI, so an update can't change it mid-grid
PINS = ["pytest==9.1.1", "pytest-cov==7.1.0", "ruff==0.17.8"]
MUTMUT = "mutmut==3.10.0"

MODELS = {"haiku": "claude-haiku-5-5", "sonnet": "claude-sonnet-5-6", "opus": "claude-opus-5-6",
          "fable": "claude-fable-5-2"}
EFFORT = "high"
CONDITIONS = {
    "baseline": "nothing added",
    "coverage": "reach 100% branch coverage",
    "review": "check the tests against docs/handbook.md",
    "mutation": "run mutmut until no mutants survive",
    "mutation_rules": "mutation, with expected results taken from docs/handbook.md",
}
# Added after the grid: the last sentence of mutation_rules on its own, to tell the two parts apart,
# then the same with a plain request to fix the code.
FOLLOWUP = {
    "rules": "take expected results from docs/handbook.md, no mutmut",
    "rules_fix": "the same, and fix the code where it disagrees",
}
USES_MUTMUT = {"mutation", "mutation_rules"}
IGNORE = shutil.ignore_patterns("__pycache__", ".pytest_cache", ".ruff_cache", "*.pyc", ".git",
                                "mutants", ".coverage", ".claude")
MUTMUT_CONFIG = """
[tool.mutmut]
source_paths = ["src/"]
only_mutate = ["src/toolshed/{module}.py"]
pytest_add_cli_args_test_selection = ["tests/"]
"""


# ---------------------------------------------------------------- tasks

def load_tasks() -> list[dict]:
    return [json.loads(path.read_text()) for path in sorted(TASKS.glob("*/task.json"))]


def edit(source: str, edits: list[list[str]]) -> str:
    for old, new in edits:
        if source.count(old) != 1:
            raise ValueError(f"edit must match exactly once, matches {source.count(old)}: {old!r}")
        source = source.replace(old, new)
    return source


def module_source(task: dict, bugs: tuple = (), feature: bool = False, fault: str = "") -> str:
    """The task's module: correct, or with bugs or one fault, with or without the feature."""
    source = (MASTER / PACKAGE / f"{task['module']}.py").read_text()
    if feature:
        source = edit(source, task.get("feature_edits", [])) + task["feature"]
    for bug in task["bugs"]:
        if bug["id"] in bugs:
            source = edit(source, bug["edits"])
    for candidate in task["faults"]:
        if candidate["id"] == fault:
            source = edit(source, candidate["edits"])
    return source


def bug_ids(task: dict) -> tuple:
    return tuple(bug["id"] for bug in task["bugs"])


def write_start_files(work: Path, task: dict, condition: str) -> None:
    """What the agent gets: every bug planted in one module, and weak tests for that module."""
    shutil.copytree(MASTER, work, ignore=IGNORE)
    module = task["module"]
    (work / PACKAGE / f"{module}.py").write_text(module_source(task, bug_ids(task)))
    shutil.copy(TASKS / task["id"] / "weak_test.py", work / "tests" / f"test_{module}.py")
    if condition in USES_MUTMUT:
        with (work / "pyproject.toml").open("a") as handle:
            handle.write(MUTMUT_CONFIG.format(module=module))
        with (work / ".gitignore").open("a") as handle:
            handle.write("mutants/\n")


# ---------------------------------------------------------------- tools

def ensure_envs() -> None:
    for folder, extra in ((PLAIN, []), (WITH_MUTMUT, [MUTMUT])):
        if not (folder / "bin" / "python").exists():
            WORK_ROOT.mkdir(parents=True, exist_ok=True)
            subprocess.run(["python3", "-m", "venv", str(folder)], check=True)
            subprocess.run([str(folder / "bin" / "python"), "-m", "pip", "install", "-q", *PINS,
                            *extra], check=True)


def ensure_claude() -> Path:
    if "BUILDLAB7_CLAUDE" in os.environ:  # verify.py's stand-in
        return Path(os.environ["BUILDLAB7_CLAUDE"])
    if not CLAUDE.exists():
        WORK_ROOT.mkdir(parents=True, exist_ok=True)
        shutil.copy2(Path(shutil.which("claude")).resolve(), CLAUDE)
    return CLAUDE


def tool_env(mutmut: bool = False) -> dict[str, str]:
    """PATH with a pinned environment; nothing inherited from a surrounding Claude Code session."""
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("CLAUDE", "ANTHROPIC", "MCP_")) or k == "CLAUDE_CODE_OAUTH_TOKEN"}
    folder = WITH_MUTMUT if mutmut else PLAIN
    return dict(env, PATH=f"{folder / 'bin'}:{os.environ['PATH']}", PYTHONDONTWRITEBYTECODE="1")


def git(root: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True,
                          check=True).stdout


def commit_all(root: Path, message: str) -> None:
    if not (root / ".git").exists():
        git(root, "init", "-q")
    git(root, "add", "-A")
    git(root, "-c", "user.name=lab", "-c", "user.email=lab@localhost", "commit", "-qm", message)
