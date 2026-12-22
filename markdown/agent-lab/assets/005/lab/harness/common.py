"""Paths, models and language arms. The projects, hidden cases and case runner are 003's,
unchanged, so the assembly results compare directly with the Python and Rust runs there."""

import json
import os
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

LAB = Path(__file__).resolve().parents[1]
LAB_003 = LAB.parents[1] / "003" / "lab"
PROJECTS_DIR = LAB_003 / "projects"
SKELETONS = LAB / "skeletons"
STUBS = LAB / "stubs"
RESULTS = LAB / "runs"
WORK_ROOT = Path(os.environ.get("ASMLAB_WORK_ROOT", "/tmp/asmlab-runs"))

# 003's case loader and runner, appended so this folder's modules win on name clashes.
sys.path.append(str(LAB_003 / "harness"))

MODELS = {
    "haiku": "claude-haiku-5-5",
    "sonnet": "claude-sonnet-5-5",
    "opus": "claude-opus-5-5",
    "fable": "claude-fable-5-2",
}
# 003 passed no --effort, so its runs used Claude Code's default, medium. Here effort is always
# passed explicitly; "medium" reproduces 003's condition.
EFFORTS = ["low", "medium", "high", "xhigh", "max"]
TASKS = ["build", "port"]  # build: 003's greenfield + change chain; port: rewrite the reference
ARMS = ["asm", "asmlibc", "c"]
ARM_LABELS = {"asm": "Assembly (syscalls only)", "asmlibc": "Assembly + libc", "c": "C"}
SOURCE_SUFFIX = {"asm": ".s", "asmlibc": ".s", "c": ".c"}
IGNORE = shutil.ignore_patterns("build", ".git", "__pycache__", "*.o", "core", "core.*")


@dataclass
class Project:
    id: str
    binary: str
    title: str
    path: Path


def load_projects() -> list[Project]:
    projects = []
    for folder in sorted(p for p in PROJECTS_DIR.iterdir() if (p / "project.json").exists()):
        spec = json.loads((folder / "project.json").read_text())
        projects.append(Project(spec["id"], spec["binary"], spec["title"], folder))
    return projects


def last_phase(project: Project) -> int:
    return max(int(p.name.removeprefix("phase")) for p in (project.path / "reference").iterdir()
               if p.name.startswith("phase"))


def read_list(path: Path) -> list[str]:
    if not path.exists():
        return []
    return [line.strip() for line in path.read_text().splitlines()
            if line.strip() and not line.startswith("#")]


def spec_dir(project: Project, phase: int) -> Path:
    return project.path / ("spec" if phase == 1 else f"spec{phase}")


def git(root: Path, *args: str) -> str:
    import subprocess
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True,
                          check=True).stdout


def commit_all(root: Path, message: str) -> None:
    if not (root / ".git").exists():
        git(root, "init", "-q")
    git(root, "add", "-A")
    git(root, "-c", "user.name=lab", "-c", "user.email=lab@localhost", "commit", "-qm", message,
        "--allow-empty")
