"""File the backlog as GitHub issues #1-#100, in order, with a label per kind."""

import subprocess
import time
from pathlib import Path

from common import REPO, load_issues

WORK = Path.home() / "GitHub/python/lendshelf"


def main() -> None:
    existing = subprocess.run(["gh", "issue", "list", "-R", REPO, "--state", "all", "--limit", "200",
                               "--json", "number", "-q", ".[].number"],
                              capture_output=True, text=True, check=True).stdout.split()
    done = {int(n) for n in existing}
    for issue in load_issues():
        if issue.number in done:
            continue
        url = subprocess.run(["gh", "issue", "create", "-R", REPO, "--title", issue.title,
                              "--body", issue.body, "--label", issue.kind],
                             capture_output=True, text=True, check=True).stdout.strip()
        assert url.endswith(f"/{issue.number}"), (issue.number, url)
        print(url, flush=True)
        time.sleep(1.5)


if __name__ == "__main__":
    main()
