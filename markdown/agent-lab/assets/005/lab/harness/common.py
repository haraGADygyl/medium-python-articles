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
}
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
