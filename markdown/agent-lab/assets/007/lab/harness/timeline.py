"""Versions of the Python files during a run, and what the agent did, from the event stream."""

import re
import threading
from collections import Counter
from pathlib import Path

SKIP_DIRS = {".git", ".claude", "__pycache__", ".pytest_cache", "mutants"}
HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1[^\n]*\n.*?^\s*\2\s*$", re.S | re.M)
COMMANDS = {
    "pytest_runs": re.compile(r"\bpytest\b"),
    "coverage_runs": re.compile(r"--cov\b|\bcoverage run\b"),
    "mutmut_runs": re.compile(r"\bmutmut run\b"),
}


def read_python(root: Path) -> dict[str, str]:
    files = {}
    for path in sorted(root.rglob("*.py")):
        relative = path.relative_to(root)
        if SKIP_DIRS & set(relative.parts):
            continue
        try:
            files[str(relative)] = path.read_text(errors="replace")
        except OSError:  # removed between listing and reading
            continue
    return files


class Recorder:
    """Keeps a snapshot whenever the Python files differ from the last one."""

    def __init__(self, root: Path):
        self.root, self.lock = root, threading.Lock()
        self.snapshots: list[dict] = [{"t": 0.0, "files": read_python(root)}]

    def take(self, t: float) -> None:
        with self.lock:
            files = read_python(self.root)
            if files != self.snapshots[-1]["files"]:
                self.snapshots.append({"t": round(t, 1), "files": files})


def tool_calls(events: list[dict]) -> list[dict]:
    calls = []
    for event in events:
        message = event.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        for block in content if isinstance(content, list) else []:
            if isinstance(block, dict) and block.get("type") == "tool_use":
                calls.append({"name": block["name"], "input": block.get("input", {}),
                              "t": event["_t"]})
    return calls


def measures(events: list[dict]) -> dict:
    calls = tool_calls(events)
    shell = [HEREDOC.sub("\n", c["input"].get("command", "")) for c in calls if c["name"] == "Bash"]
    read = [str(c["input"].get("file_path", "")) for c in calls if c["name"] == "Read"]
    return {**{name: sum(bool(p.search(text)) for text in shell) for name, p in COMMANDS.items()},
            "read_handbook": any(p.endswith("handbook.md") for p in read)
            or any(re.search(r"handbook|\bdocs/", text) for text in shell),
            "tool_uses": dict(Counter(c["name"] for c in calls))}
