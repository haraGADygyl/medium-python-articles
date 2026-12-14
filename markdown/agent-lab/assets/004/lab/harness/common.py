"""Paths, models, arms and the tool environment each arm gets."""

import json
import os
import subprocess
from pathlib import Path

LAB = Path(__file__).resolve().parents[1]
RESULTS = LAB / "runs"
HIDDEN = LAB / "tasks"
# Working copies and pact live away from the lab, so an agent looking around never finds the
# hidden tests.
WORK_ROOT = Path(os.environ.get("PACTLAB_WORK_ROOT", "/tmp/pactlab"))
VENV = WORK_ROOT / "venv"
PINS = ["pytest==9.1.1"]

MODELS = {
    "haiku": "claude-haiku-5-5",
    "sonnet": "claude-sonnet-5-5",
    "opus": "claude-opus-5-5",
}
ARMS = ["none", "history", "document", "docstring", "decorator", "syntax"]


def ensure_tools() -> None:
    """The venv with pytest, and pact installed for the arms that use it."""
    if not (VENV / "bin" / "pytest").exists():
        subprocess.run(["python3", "-m", "venv", str(VENV)], check=True)
        subprocess.run([str(VENV / "bin" / "pip"), "install", "-q", *PINS], check=True)

    lib, dialect = WORK_ROOT / "lib", WORK_ROOT / "dialect"
    lib.mkdir(parents=True, exist_ok=True)
    dialect.mkdir(exist_ok=True)

    for source, dest in [*((p, lib / "pact" / p.name) for p in (LAB / "pact_src/pact").glob("*.py")),
                         (LAB / "dialect/sitecustomize.py", dialect / "sitecustomize.py")]:
        dest.parent.mkdir(exist_ok=True)

        if not dest.exists() or dest.read_text() != source.read_text():
            dest.write_text(source.read_text())


def tool_env(arm: str) -> dict[str, str]:
    """PATH with the venv first; pact importable only where the arm uses it."""
    env = dict(os.environ, PATH=f"{VENV / 'bin'}:{os.environ['PATH']}",
               PYTHONDONTWRITEBYTECODE="1")
    env.pop("PYTHONPATH", None)
    paths = {"decorator": ["lib"], "syntax": ["dialect", "lib"]}.get(arm, [])

    if paths:
        env["PYTHONPATH"] = os.pathsep.join(str(WORK_ROOT / p) for p in paths)

    return env


def git(root: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True,
                          check=True).stdout


def commit_all(root: Path, message: str) -> None:
    if not (root / ".git").exists():
        git(root, "init", "-q")

    git(root, "add", "-A")
    git(root, "-c", "user.name=lab", "-c", "user.email=lab@localhost", "commit", "-qm", message)


def commit_start(root: Path, arm: str) -> None:
    """The history the agent finds: one commit, or in the history arm one per file."""
    if arm == "history":
        git(root, "init", "-q")

        for path, message in json.loads((LAB / "repos/history.json").read_text()).items():
            git(root, "add", path)
            git(root, "-c", "user.name=lab", "-c", "user.email=lab@localhost", "commit", "-qm",
                message, "--allow-empty")

    commit_all(root, "Add README and tests" if arm == "history" else "marina office software")
