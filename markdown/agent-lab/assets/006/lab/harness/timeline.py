"""What happened when: program snapshots during a run, and the measures taken from them.

A snapshot holds every .py file of the repo. One is taken after each tool result and every 30 s,
and kept only when something changed, so code changes are timed to within one tool call.
"""

import re
import threading
from collections import Counter
from pathlib import Path

import common  # noqa: F401  (puts 003's harness on the path)
from grade import is_test_file

SKIP_DIRS = {".git", ".claude", "__pycache__", ".pytest_cache", ".mypy_cache", "examples"}
MAX_BYTES = 1_000_000
HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1[^\n]*\n.*?^\s*\2\s*$", re.S | re.M)
RUNS_CODE = re.compile(r"(?:^|[\s;&|(/])(?:python3?|pytest|mypy)(?=\s|$)")
CLOCK = re.compile(r"(?:^|[;&|(]\s*|\bdo\s+)date(?=\s*(?:$|[+;&|)\"'-]|\s\+))|\$SECONDS\b|\$EPOCHSECONDS\b",
                   re.M)


def read_python(root: Path) -> dict[str, str]:
    files = {}
    for path in sorted(root.rglob("*.py")):
        relative = path.relative_to(root)
        if SKIP_DIRS & set(relative.parts):
            continue
        try:
            if path.stat().st_size <= MAX_BYTES:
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


def program_of(files: dict[str, str]) -> dict[str, str]:
    root = Path("/repo")
    return {name: text for name, text in files.items() if not is_test_file(root / name, root)}


def tool_calls(events: list[dict]) -> list[dict]:
    """Every tool call in order: name, input, start and end second, whether a subagent made it."""
    calls: dict[str, dict] = {}
    for event in events:
        message = event.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        for block in content if isinstance(content, list) else []:
            if not isinstance(block, dict):
                continue
            if block.get("type") == "tool_use":
                calls[block["id"]] = {"name": block["name"], "input": block.get("input", {}),
                                      "start": event["_t"], "end": None,
                                      "subagent": bool(event.get("parent_tool_use_id"))}
            elif block.get("type") == "tool_result" and block.get("tool_use_id") in calls:
                calls[block["tool_use_id"]]["end"] = event["_t"]
    return list(calls.values())


def shell_only(command: str) -> str:
    """The command without heredoc bodies, so file contents are not read as commands."""
    return HEREDOC.sub("\n", command)


def measures(events: list[dict], snapshots: list[dict]) -> dict:
    """Times are seconds from the start of the run."""
    start = program_of(snapshots[0]["files"])
    changes, previous = [], start
    for snapshot in snapshots[1:]:
        program = program_of(snapshot["files"])
        if program != previous:
            changes.append(snapshot["t"])
            previous = program
    results = [e["_t"] for e in events if e.get("type") == "result"]
    calls = tool_calls(events)
    bash = [c for c in calls if c["name"] == "Bash"]
    checks = [c for c in bash if RUNS_CODE.search(shell_only(c["input"].get("command", "")))]
    last = changes[-1] if changes else None
    return {
        "t_first_code": changes[0] if changes else None,
        "t_last_code": last,
        "t_done": results[-1] if results else None,
        "program_versions": len(changes),
        "check_runs": len(checks),
        # a call that itself changes the program ends at the change, so compare starts
        "check_runs_after_last_code": sum(c["start"] >= last for c in checks) if last else 0,
        "tool_calls_after_last_code": sum(c["start"] >= last for c in calls) if last else 0,
        "clock_checks": sum(bool(CLOCK.search(shell_only(c["input"].get("command", ""))))
                            for c in bash),
        "subagent_calls": sum(c["subagent"] for c in calls),
        "tool_uses": dict(Counter(c["name"] for c in calls)),
        "tool_seconds": round(sum(c["end"] - c["start"] for c in calls if c["end"]), 1),
    }
