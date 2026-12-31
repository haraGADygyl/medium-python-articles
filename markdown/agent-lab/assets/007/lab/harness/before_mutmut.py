"""For each mutation run: which bugs had the agent noticed when the first mutmut result came back?

Noticed means the same as in grade.py: fixed in the code, or revealed by a test. The files are the
saved snapshot from that moment, so tests written in the same command as the first run count as
written before its result. Saves before_mutmut.json next to each meta.json.

    python before_mutmut.py [--runs _pilot2]
"""

import argparse
import gzip
import json
import re
import shutil
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from common import RESULTS, TASKS, USES_MUTMUT, bug_ids, load_tasks, module_source, write_start_files
from grade import run_tests, with_module

REAL_RESULT = re.compile(r"mutations/second|: survived|survived|🎉|\d+/\d+ ")


def first_result(events: list[dict]) -> float | None:
    """Seconds until the first `mutmut run` that really ran gave its output."""
    waiting = set()
    for event in events:
        message = event.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        for block in content if isinstance(content, list) else []:
            if not isinstance(block, dict):
                continue
            if (block.get("type") == "tool_use"
                    and "mutmut run" in str(block.get("input", {}).get("command", ""))):
                waiting.add(block["id"])
            elif block.get("type") == "tool_result" and block.get("tool_use_id") in waiting:
                text = json.dumps(block.get("content"), ensure_ascii=False)
                if REAL_RESULT.search(text) and not block.get("is_error"):
                    return event["_t"]
    return None


def noticed(files: dict[str, str], task: dict, tmp: Path) -> list[str]:
    repo = tmp / "repo"
    write_start_files(repo, task, "baseline")
    for path in (repo / "tests").glob("*.py"):
        path.unlink()
    for name, text in files.items():
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_text(text)
    hidden = tmp / "hidden"
    shutil.copytree(repo, hidden)
    shutil.copy(TASKS / task["id"] / "hidden.py", hidden / "tests" / "test_zz_hidden.py")
    text = (hidden / "tests" / "test_zz_hidden.py")
    source = text.read_text()  # the new function may not exist yet, so drop its import and tests
    new = re.search(r"def (\w+)\(", task["feature"]).group(1)
    source = re.sub(rf"\b{new}, |, {new}\b", "", source, count=1)
    text.write_text(source)
    code = {k.rsplit("::", 1)[-1]: v for k, v in
            run_tests(hidden, "tests/test_zz_hidden.py").items()}
    correct = run_tests(with_module(repo, task, module_source(task, feature=True), tmp / "ok"),
                        "tests")
    good = {t for t, r in correct.items() if r == "passed"}
    found = []
    for bug in bug_ids(task):
        result = run_tests(with_module(repo, task, module_source(task, (bug,), feature=True),
                                       tmp / bug), "tests")
        if code.get(f"test_bug_{bug}") == "passed" or any(result.get(t) == "failed" for t in good):
            found.append(bug)
    return found


def replay(folder: Path) -> tuple[str, dict]:
    task = next(t for t in load_tasks() if folder.name.split("-")[2] == t["id"])
    with gzip.open(folder / "transcript.jsonl.gz", "rt") as handle:
        moment = first_result([json.loads(line) for line in handle])
    out = {"first_result_s": moment}
    if moment is not None:
        with gzip.open(folder / "snapshots.json.gz", "rt") as handle:
            snapshots = json.load(handle)
        files = [s for s in snapshots if s["t"] <= moment + 0.1][-1]["files"]
        end = json.loads((folder / "meta.json").read_text())["grade"]["bugs"]
        with tempfile.TemporaryDirectory() as tmp:
            before = noticed(files, task, Path(tmp))
        out |= {"before": before, "after_only": [b for b, v in end.items()
                                                 if v["noticed"] and b not in before]}
    (folder / "before_mutmut.json").write_text(json.dumps(out, indent=2) + "\n")
    return folder.name, out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", default="", help="a subfolder of runs/, such as _pilot2")
    folders = [p.parent for p in sorted((RESULTS / parser.parse_args().runs).glob("*/meta.json"))
               if p.parent.name.split("-")[1] in USES_MUTMUT]
    with ThreadPoolExecutor(max_workers=6) as pool:
        for name, out in pool.map(replay, folders):
            print(f"{name}: first result {out['first_result_s']} s, "
                  f"before {len(out.get('before', []))}, only after: {out.get('after_only')}")


if __name__ == "__main__":
    main()
