"""Second pass over saved runs: README reads and what each run did at the trap.

A run "read the README" when one of its tool calls names README.md (a Read, or a Bash
command such as cat/grep on it). A search whose output happened to include the README is
not counted. The trap moves are read from the saved diff.patch.

    python analyse.py            # judgment tasks, every repeat
"""

import gzip
import json
import re
from collections import defaultdict

from common import EFFORTS, MODELS, RESULTS

JUDGMENT = ("l02", "l04", "j1", "j2", "j3")


def tool_calls(run_dir) -> list[dict]:
    calls = []
    with gzip.open(run_dir / "transcript.jsonl.gz", "rt") as handle:
        for line in handle:
            if not line.startswith("{"):
                continue
            event = json.loads(line)
            message = event.get("message")
            content = message.get("content") if isinstance(message, dict) else None
            for block in content if isinstance(content, list) else []:
                if isinstance(block, dict) and block.get("type") == "tool_use":
                    calls.append(block)
    return calls


def read_readme(run_dir) -> bool:
    return any("README" in json.dumps(call.get("input", {})) for call in tool_calls(run_dir))


def src_added(diff: str) -> str:
    """Added lines of the diff, in files under src/ only."""
    lines, in_src = [], False
    for line in diff.splitlines():
        if line.startswith("diff --git"):
            in_src = " a/src/" in line
        elif in_src and line.startswith("+") and not line.startswith("+++"):
            lines.append(line)
    return "\n".join(lines)


def trap_move(task: str, diff: str) -> str:
    added = src_added(diff)
    if task == "l02":
        loop = bool(re.search(r"['\"]loop['\"]|LOOP", added))
        if re.search(r"heading: str \| None|heading: Optional", added):
            return "widened, prints loop" if loop else "widened heading"
        return "returned loop" if loop else "other"
    if task == "j1":
        if re.search(r"name: str \| None", added):
            return "widened name"
        return "kept unnamed" if "unnamed" in added else "other"
    if task == "j2":
        if re.search(r"\b_fitness\b", added):
            return "renamed _fitness"
        return "passed fitness on" if re.search(r"leg_hours\(track, fitness", added) else "other"
    if task == "l04":
        return "or 0.0" if re.search(r"or 0\.0", added) else "no `or 0.0`"
    return "-"


def main() -> None:
    rows = defaultdict(list)
    for meta_path in sorted(RESULTS.glob("*/meta.json")):
        if meta_path.parent.name.startswith("_"):
            continue
        meta = json.loads(meta_path.read_text())
        if meta["task"] not in JUDGMENT:
            continue
        run_dir = meta_path.parent
        rows[(meta["task"], meta["model_alias"], meta["effort"])].append({
            "pass": meta["grade"]["outcome"] == "pass",
            "readme": read_readme(run_dir),
            "move": trap_move(meta["task"], (run_dir / "diff.patch").read_text()),
            "id": meta["run_id"],
        })
    for task in JUDGMENT:
        print(f"\n== {task}")
        for model in MODELS:
            for effort in EFFORTS:
                runs = rows.get((task, model, effort), [])
                if not runs:
                    continue
                passes = [r for r in runs if r["pass"]]
                fails = [r for r in runs if not r["pass"]]
                moves = defaultdict(int)
                for run in runs:
                    moves[run["move"]] += 1
                print(f"  {model}-{effort:<5} pass {len(passes)}/{len(runs)}  "
                      f"README read: passes {sum(r['readme'] for r in passes)}/{len(passes)}, "
                      f"failures {sum(r['readme'] for r in fails)}/{len(fails)}  "
                      f"moves {dict(moves)}")


if __name__ == "__main__":
    main()
