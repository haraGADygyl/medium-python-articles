"""Grade every PR the fan-out opened, from what is on its branch.

For each issue: is there a PR, did GitHub Actions pass, does the hidden test (or the mutant
check) pass on the PR head, and how big is the diff. Then merge the green, correct PRs into
a scratch copy of main in PR-number order and count the ones that no longer apply cleanly.
Writes grades.json next to the runs.

    python grade.py
"""

import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from common import LAB, REPO, RUNS, hidden_passes, load_issues, mutant_caught, sh, suite_passes

WORK = Path.home() / "GitHub/python/lendshelf"


def gh_json(*args: str) -> list | dict:
    done = subprocess.run(["gh", *args], capture_output=True, text=True, check=True)
    return json.loads(done.stdout)


def find_prs() -> dict[int, dict]:
    prs = gh_json("pr", "list", "-R", REPO, "--state", "all", "--limit", "300", "--json",
                  "number,title,body,headRefName,headRefOid,url,createdAt,additions,deletions,"
                  "changedFiles,files,statusCheckRollup,state")
    by_issue: dict[int, dict] = {}
    for pr in sorted(prs, key=lambda p: p["number"]):
        closes = re.findall(r"(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\s+#(\d+)", pr["body"] or "", re.I)
        branch = re.search(r"issue-(\d+)", pr["headRefName"])
        number = int(closes[0]) if closes else int(branch.group(1)) if branch else None
        if number is not None and number not in by_issue:
            by_issue[number] = pr
    return by_issue


def ci_state(pr: dict) -> str:
    checks = pr.get("statusCheckRollup") or []
    if not checks:
        return "none"
    states = {c.get("conclusion") or c.get("status") for c in checks}
    if states == {"SUCCESS"}:
        return "pass"
    if "FAILURE" in states:
        return "fail"
    return "pending"


def grade_head(issue, sha: str, scratch: Path) -> dict:
    sh(WORK, "git", "worktree", "add", "--detach", "-f", str(scratch), sha, check=True)
    try:
        own_suite = suite_passes(scratch)
        lint = sh(scratch, "ruff", "check", ".").returncode == 0
        types = sh(scratch, "mypy", "src").returncode == 0
        if issue.mutant:
            caught = mutant_caught(scratch, issue.mutant)
            correct, detail = bool(caught) and own_suite, f"mutant caught={caught}"
        else:
            passed, out = hidden_passes(scratch, issue.number)
            correct, detail = passed and own_suite, out[-600:]
        return {"own_suite": own_suite, "ruff": lint, "mypy": types, "correct": correct,
                "detail": detail}
    finally:
        sh(WORK, "git", "worktree", "remove", "-f", str(scratch))


def merge_train(prs: list[dict]) -> list[dict]:
    """Merge PRs in number order onto main; record which conflict."""
    scratch = Path(tempfile.mkdtemp()) / "train"
    sh(WORK, "git", "worktree", "add", "-f", "-B", "merge-train", str(scratch), "origin/main", check=True)
    results = []
    try:
        for pr in sorted(prs, key=lambda p: p["number"]):
            done = sh(scratch, "git", "-c", "user.name=train", "-c", "user.email=train@example.org",
                      "merge", "--no-ff", "--no-edit", pr["headRefOid"])
            conflicted = done.returncode != 0
            files = []
            if conflicted:
                files = sh(scratch, "git", "diff", "--name-only", "--diff-filter=U").stdout.split()
                sh(scratch, "git", "merge", "--abort")
            results.append({"pr": pr["number"], "conflict": conflicted, "files": files})
        green_after = suite_passes(scratch)
    finally:
        sh(WORK, "git", "worktree", "remove", "-f", str(scratch))
        sh(WORK, "git", "branch", "-D", "merge-train")
    results.append({"suite_after_train": green_after})
    return results


def main() -> None:
    sh(WORK, "git", "fetch", "-q", "origin", "+refs/pull/*/head:refs/remotes/origin/pr/*", check=True)
    prs = find_prs()
    grades = []
    for issue in load_issues():
        meta_path = RUNS / f"{issue.number:03d}" / "meta.json"
        if not meta_path.exists():
            continue
        meta = json.loads(meta_path.read_text())
        pr = prs.get(issue.number)
        row = {"issue": issue.number, "kind": issue.kind, "wall_s": meta["wall_s"],
               "usd": meta["api_equivalent_usd"], "turns": meta["num_turns"],
               "subtype": meta["subtype"], "pr": None}
        if pr:
            scratch = Path(tempfile.mkdtemp()) / "head"
            row.update({"pr": pr["number"], "url": pr["url"], "created": pr["createdAt"],
                        "additions": pr["additions"], "deletions": pr["deletions"],
                        "files": [f["path"] for f in pr["files"]], "ci": ci_state(pr),
                        "head": pr["headRefOid"]})
            row.update(grade_head(issue, pr["headRefOid"], scratch))
            shutil.rmtree(scratch.parent, ignore_errors=True)
        grades.append(row)
        print(f"#{issue.number:3d} pr={row['pr']} ci={row.get('ci')} correct={row.get('correct')}",
              flush=True)
    mergeable = [prs[g["issue"]] for g in grades if g.get("correct") and g.get("ci") == "pass"]
    train = merge_train(mergeable) if mergeable else []
    (LAB / "grades.json").write_text(json.dumps({"grades": grades, "train": train}, indent=2))
    print(f"graded {len(grades)}; train: {sum(t.get('conflict', False) for t in train)} conflicts "
          f"of {len(mergeable)}")


if __name__ == "__main__":
    main()
