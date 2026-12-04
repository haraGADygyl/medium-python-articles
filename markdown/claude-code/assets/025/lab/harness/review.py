"""Time a human review of a random sample of the PRs.

Opens each sampled PR in the browser, starts a stopwatch, and asks for a verdict when you
come back to the terminal. Review it the way you would a teammate's PR: read the diff,
check it does what the issue asks, and decide. Results go to review.jsonl; rerun to resume.

    python3 review.py            # 20 PRs, fixed seed
"""

import json
import random
import subprocess
import time

from common import LAB, REPO

SAMPLE = 20
SEED = 20261204
VERDICTS = {"m": "merge", "c": "changes requested", "r": "reject"}


def main() -> None:
    grades = json.loads((LAB / "grades.json").read_text())["grades"]
    opened = sorted(g["pr"] for g in grades if g.get("pr"))
    sample = sorted(random.Random(SEED).sample(opened, min(SAMPLE, len(opened))))
    log = LAB / "review.jsonl"
    done = {json.loads(line)["pr"] for line in log.read_text().splitlines()} if log.exists() else set()
    for position, number in enumerate(sample, 1):
        if number in done:
            continue
        print(f"\n[{position}/{len(sample)}] PR #{number}: opening in the browser...")
        subprocess.run(["gh", "pr", "view", str(number), "-R", REPO, "--web"],
                       capture_output=True)
        started = time.time()
        verdict = ""
        while verdict not in VERDICTS:
            verdict = input("verdict  m=merge  c=changes requested  r=reject : ").strip().lower()
        seconds = round(time.time() - started)
        note = input("one-line reason (optional): ").strip()
        with log.open("a") as handle:
            handle.write(json.dumps({"pr": number, "seconds": seconds,
                                     "verdict": VERDICTS[verdict], "note": note}) + "\n")
        print(f"  {seconds // 60}m {seconds % 60:02d}s, {VERDICTS[verdict]}")
    print("\nall sampled PRs reviewed")


if __name__ == "__main__":
    main()
