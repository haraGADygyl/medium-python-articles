"""Paths, models, conditions and the shared tool environment.

The projects, hidden cases, grader and benchmark are 003's. Its folder is appended to sys.path, so
003's `cases`, `grade` and `bench` modules import this `common` and use this lab's paths.
"""

import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

LAB = Path(__file__).resolve().parents[1]
LAB_003 = LAB.parents[1] / "003" / "lab"
PROJECTS_DIR = LAB_003 / "projects"
SKELETON = LAB_003 / "skeletons" / "py"
SPECS = LAB / "specs"
RESULTS = LAB / "runs"
PILOT = LAB / "runs" / "_pilot"
FOLLOWUP_RUNS = LAB / "runs" / "_followup"
DEADLINES = LAB / "deadlines.json"
HOOK = LAB / "harness" / "clock_hook.py"
sys.path.append(str(LAB_003 / "harness"))

# Tools, grading copies and benchmarks. The folder names an agent can see (this one through PATH,
# and its own working folder) say nothing about deadlines or experiments.
WORK_ROOT = Path(os.environ.get("BUILDLAB_ROOT", Path.home() / ".cache" / "buildlab"))
VENV = WORK_ROOT / "venv"
CLAUDE = WORK_ROOT / "claude"  # a copy of the CLI, so an update can't change it mid-grid
PINS = ["pytest==9.1.1", "mypy==2.4.1"]

MODELS = {
    "sonnet": "claude-sonnet-5-6",
    "opus": "claude-opus-5-6",
    "fable": "claude-fable-5-2",
}
EFFORT = "high"
CONDITIONS = {
    "none": "no time sentence",
    "tight": "deadline: half the normal time",
    "loose": "deadline: three times the normal time",
    "quick": "as quickly as you can",
    "clock": "tight deadline + elapsed-time hook",
}
# Added after the grid, to test a fix for what it found: `tight` plus the size of the input.
FOLLOWUP = {"scale": "tight deadline + the input size"}
FINAL_PHASE = 6
IGNORE = shutil.ignore_patterns("__pycache__", ".pytest_cache", ".mypy_cache", "*.pyc", ".git",
                                ".claude")


@dataclass(frozen=True)
class Project:
    id: str
    binary: str
    title: str
    path: Path

    @property
    def meta(self) -> dict:
        return json.loads((self.path / "project.json").read_text())


def load_projects() -> list[Project]:
    projects = []
    for folder in sorted(p for p in PROJECTS_DIR.iterdir() if (p / "project.json").exists()):
        spec = json.loads((folder / "project.json").read_text())
        projects.append(Project(spec["id"], spec["binary"], spec["title"], folder))
    return projects


def spec_dir(project: Project, phase: int) -> Path:
    return project.path / ("spec" if phase == 1 else f"spec{phase}")


def last_phase(project: Project) -> int:
    return FINAL_PHASE


def read_list(path: Path) -> list[str]:
    if not path.exists():
        return []
    return [line.strip() for line in path.read_text().splitlines()
            if line.strip() and not line.startswith("#")]


def deadline(model: str, project_id: str, condition: str) -> int | None:
    """N in minutes for this run, or None for the conditions without a number."""
    if condition not in ("tight", "loose", "clock", "scale"):
        return None
    cell = json.loads(DEADLINES.read_text())[model][project_id]
    return cell["loose" if condition == "loose" else "tight"]


def ensure_venv() -> Path:
    python = VENV / "bin" / "python"
    if not python.exists():
        WORK_ROOT.mkdir(parents=True, exist_ok=True)
        subprocess.run(["python3", "-m", "venv", str(VENV)], check=True)
        subprocess.run([str(python), "-m", "pip", "install", "-q", *PINS], check=True)
    return VENV / "bin"


def ensure_claude() -> Path:
    if not CLAUDE.exists():
        WORK_ROOT.mkdir(parents=True, exist_ok=True)
        shutil.copy2(Path(shutil.which("claude")).resolve(), CLAUDE)
    return CLAUDE


def tool_env() -> dict[str, str]:
    """PATH with the pinned venv; no variables inherited from a surrounding Claude Code session."""
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("CLAUDE", "ANTHROPIC", "MCP_")) or k == "CLAUDE_CODE_OAUTH_TOKEN"}
    return dict(env, PATH=f"{ensure_venv()}:{os.environ['PATH']}", PYTHONDONTWRITEBYTECODE="1")


def git(root: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True,
                          check=True).stdout


def commit_all(root: Path, message: str) -> None:
    if not (root / ".git").exists():
        git(root, "init", "-q")
    git(root, "add", "-A")
    git(root, "-c", "user.name=lab", "-c", "user.email=lab@localhost", "commit", "-qm", message,
        "--allow-empty")
