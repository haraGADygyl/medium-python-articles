"""The follow-up table: the same tight deadline with and without a sentence about input size.

    python followup.py            # print
    python followup.py --save     # also write ../report-followup.txt
"""

import statistics
import sys

from analyze import cells, load, table
from common import FOLLOWUP_RUNS, LAB, MODELS, RESULTS


def slow(run: dict, base: float) -> bool:
    """At least twice the untimed median. A fast program with wrong output is not a slow one."""
    return run["bench_s"] / base >= 2 and not run["bench_wrong"]


def main() -> None:
    grid = [r for r in load(RESULTS) if r["project"] in ("stash", "transit")]
    rows = grid + load(FOLLOWUP_RUNS)
    by, body, totals = cells(rows), [], []
    for model in MODELS:
        for project in ("stash", "transit"):
            base = statistics.median(r["bench_s"] for r in by[model, project, "none"])
            for c in ("none", "tight", "scale"):
                group = by[model, project, c]
                body.append([model, project, c, " ".join("wrong" if r["bench_wrong"] else f"{r['bench_s']:.1f}" for r in group),
                             f"{sum(slow(r, base) for r in group)}/{len(group)}",
                             " ".join(f"{r['minutes']:.1f}" for r in group), group[0]["deadline"] or "-",
                             f"{sum(r['perfect'] for r in group)}/{len(group)}"])
    for c in ("none", "tight", "scale"):
        group = [r for r in rows if r["condition"] == c]
        count = sum(slow(r, statistics.median(
            x["bench_s"] for x in by[r["model"], r["project"], "none"])) for r in group)
        timed = [r for r in group if r["deadline"]]
        totals.append([c, len(group), count, f"{statistics.median(r['minutes'] for r in group):.1f}",
                       f"{statistics.median(r['first_code'] for r in group):.1f}",
                       f"{sum(r['on_time'] for r in timed)}/{len(timed)}" if timed else "-",
                       f"{statistics.median(r['output_tokens'] for r in group):,.0f}",
                       f"{sum(r['cost'] for r in group):.2f}",
                       f"{sum(r['perfect'] for r in group)}/{len(group)}",
                       sum(bool(r["fuzz_wrong"]) for r in group),
                       sum(r["bench_wrong"] for r in group)])
    text = "\n\n".join([
        table(["condition", "runs", ">=2x slower", "median min", "first code", "on time", "output tok",
               "total $", "perfect", "fuzz bugs", "wrong on benchmark"], totals),
        table(["model", "project", "condition", "benchmark s", ">=2x slower", "minutes", "N",
               "perfect"], body)])
    print(text)
    if "--save" in sys.argv:
        (LAB / "report-followup.txt").write_text(text + "\n")


if __name__ == "__main__":
    main()
