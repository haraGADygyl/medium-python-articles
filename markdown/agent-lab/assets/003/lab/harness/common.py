"""Paths, models, language arms and the shared tool environment."""

import json
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

LAB = Path(__file__).resolve().parents[1]
PROJECTS_DIR = LAB / "projects"
SKELETONS = LAB / "skeletons"
RESULTS = LAB / "runs"
# Working copies live away from the lab, so an agent looking around never finds the
# hidden cases or the reference implementations.
WORK_ROOT = Path(os.environ.get("RUSTLAB_WORK_ROOT", "/tmp/rustlab-runs"))
VENV = WORK_ROOT / "venv"
PINS = ["pytest==9.1.1", "mypy==2.4.1"]
CARGO_BIN = Path.home() / ".cargo" / "bin"

MODELS = {  # alias -> model id passed to `claude --model`, in price order
    "haiku": "claude-haiku-5-5",
    "sonnet": "claude-sonnet-5-5",
    "opus": "claude-opus-5-5",
}
ARMS = ["py", "pytyped", "rust"]
ARM_LABELS = {"py": "Python", "pytyped": "Python + mypy --strict", "rust": "Rust"}
IGNORE = shutil.ignore_patterns("__pycache__", ".pytest_cache", ".mypy_cache", "*.pyc",
                                "target", ".git")


@dataclass
class Project:
    id: str
    binary: str
    title: str
    path: Path

    @property
    def meta(self) -> dict:
        return json.loads((self.path / "project.json").read_text())


def spec_dir(project: "Project", phase: int) -> Path:
    return project.path / ("spec" if phase == 1 else f"spec{phase}")


def last_phase(project: "Project") -> int:
    """The highest phase with a reference implementation."""
    return max(int(p.name.removeprefix("phase")) for p in (project.path / "reference").iterdir()
               if p.name.startswith("phase"))


def read_list(path: Path) -> list[str]:
    if not path.exists():
        return []
    return [line.strip() for line in path.read_text().splitlines()
            if line.strip() and not line.startswith("#")]


def load_projects() -> list[Project]:
    projects = []
    for folder in sorted(p for p in PROJECTS_DIR.iterdir() if (p / "project.json").exists()):
        spec = json.loads((folder / "project.json").read_text())
        projects.append(Project(spec["id"], spec["binary"], spec["title"], folder))
    return projects


def ensure_venv() -> Path:
    """A shared venv with pinned pytest and mypy, first on PATH for agents and grading."""
    python = VENV / "bin" / "python"
    if not python.exists():
        WORK_ROOT.mkdir(parents=True, exist_ok=True)
        subprocess.run(["python3", "-m", "venv", str(VENV)], check=True)
        subprocess.run([str(python), "-m", "pip", "install", "-q", *PINS], check=True)
    return VENV / "bin"


def tool_env() -> dict[str, str]:
    """PATH with the pinned venv and cargo; no bytecode files left in repos."""
    return dict(os.environ, PATH=f"{ensure_venv()}:{CARGO_BIN}:{os.environ['PATH']}",
                PYTHONDONTWRITEBYTECODE="1", CARGO_TERM_COLOR="never")


def git(root: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True,
                          check=True).stdout


def commit_all(root: Path, message: str) -> None:
    if not (root / ".git").exists():
        git(root, "init", "-q")
    git(root, "add", "-A")
    git(root, "-c", "user.name=lab", "-c", "user.email=lab@localhost", "commit", "-qm", message,
        "--allow-empty")
