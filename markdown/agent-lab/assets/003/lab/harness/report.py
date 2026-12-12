"""The tables the article quotes, from saved runs only (never re-runs agents).

    python report.py            # print
    python report.py --save     # also write ../report.txt
"""

import argparse
import json
import statistics
from collections import defaultdict
from pathlib import Path

from common import ARM_LABELS, ARMS, LAB, MODELS, RESULTS


def load() -> dict[str, dict]:
    runs = {}
    for meta_file in sorted(RESULTS.glob("*-p[12]/meta.json")):
        meta = json.loads(meta_file.read_text())
        bench = meta_file.with_name("bench.json")
        meta["bench"] = json.loads(bench.read_text()) if bench.exists() else None
        runs[meta["run_id"]] = meta
    return runs


def output_tokens(meta: dict) -> int:
    return sum(u.get("outputTokens", 0) for u in (meta.get("model_usage") or {}).values())


def regressions(p1: dict, p2: dict) -> int:
    """Phase-1 hidden cases the phase-1 program passed and the phase-2 program fails."""
    before = {k for k, r in p1["grade"]["cases"].items() if r["passed"]}
    after = p2["grade"]["cases"]
    return sum(1 for k in before if not after.get(k, {}).get("passed"))


def med(values) -> str:
    values = [v for v in values if v is not None]
    if not values:
        return "-"
    m = statistics.median(values)
    return f"{m:.2f}" if isinstance(m, float) and m < 10 else f"{m:,.0f}"


def table(headers: list[str], rows: list[list]) -> str:
    widths = [max(len(str(x)) for x in col) for col in zip(headers, *rows)]
    line = lambda r: "  ".join(str(x).ljust(w) for x, w in zip(r, widths))
    return "\n".join([line(headers), line(["-" * w for w in widths]), *map(line, rows)])


def cell_rows(runs: dict, key) -> list[list]:
    groups = defaultdict(list)
    for meta in runs.values():
        groups[key(meta)].append(meta)
    return groups


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--save", action="store_true")
    args = parser.parse_args()
    runs = load()
    out = []
    p1 = {k: m for k, m in runs.items() if m["phase"] == 1}
    p2 = {k: m for k, m in runs.items() if m["phase"] == 2}
    versions = sorted({m["claude_code_version"] for m in runs.values()})
    out.append(f"{len(p1)} phase-1 runs, {len(p2)} phase-2 runs; Claude Code {', '.join(versions)}")

    for title, subset, phase_key in (("Phase 1: greenfield build", p1, "phase1"),
                                     ("Phase 2: change request (all cases)", p2, None)):
        out.append(f"\n## {title}, by model and language")
        rows = []
        for model in MODELS:
            for arm in ARMS:
                cell = [m for m in subset.values() if m["model_alias"] == model and m["arm"] == arm]
                if not cell:
                    continue
                g = [m["grade"] for m in cell]
                if phase_key:
                    passed = sum(x[phase_key]["passed"] for x in g)
                    total = sum(x[phase_key]["total"] for x in g)
                else:
                    passed = sum(x["phase1"]["passed"] + x["phase2"]["passed"] for x in g)
                    total = sum(x["phase1"]["total"] + x["phase2"]["total"] for x in g)
                full = sum(1 for x in g if (x[phase_key]["passed"] == x[phase_key]["total"]
                                            if phase_key else
                                            x["phase1"]["passed"] + x["phase2"]["passed"]
                                            == x["phase1"]["total"] + x["phase2"]["total"]))
                rows.append([model, ARM_LABELS[arm], len(cell), sum(x["built"] for x in g),
                             f"{passed}/{total}", f"{full}/{len(cell)}",
                             sum(len(x["crash_cases"]) for x in g),
                             med(m["wall_s"] / 60 for m in cell), med(m["num_turns"] for m in cell),
                             med(output_tokens(m) for m in cell),
                             f"${sum(m['api_equivalent_usd'] or 0 for m in cell):.2f}",
                             med(x["lines"]["program"] for x in g),
                             med(m["feedback"].get("compile_rejections", 0)
                                 + m["feedback"].get("mypy_rejections", 0) for m in cell)])
        out.append(table(["model", "language", "runs", "built", "hidden cases passed",
                          "perfect runs", "crashing cases", "median min", "median turns",
                          "median output tokens", "equiv cost (not billed)", "median program lines",
                          "median build/type rejections"], rows))

    out.append("\n## Phase 1 by project and language (hidden cases passed, all models)")
    rows = []
    projects = sorted({m["project"] for m in runs.values()})
    for project in projects:
        row = [project]
        for arm in ARMS:
            cell = [m["grade"]["phase1"] for m in p1.values() if m["project"] == project and m["arm"] == arm]
            row.append(f"{sum(c['passed'] for c in cell)}/{sum(c['total'] for c in cell)}" if cell else "-")
        rows.append(row)
    out.append(table(["project", *[ARM_LABELS[a] for a in ARMS]], rows))

    out.append("\n## Phase 2 regressions (phase-1 cases that passed before and fail after)")
    rows = []
    for model in MODELS:
        for arm in ARMS:
            pairs = [(p1[k.replace("-p2", "-p1")], m) for k, m in p2.items()
                     if m["model_alias"] == model and m["arm"] == arm and k.replace("-p2", "-p1") in p1]
            if not pairs:
                continue
            counts = [regressions(a, b) for a, b in pairs]
            rows.append([model, ARM_LABELS[arm], len(pairs), sum(counts),
                         sum(1 for c in counts if c), f"{sum(b['grade']['phase2']['passed'] for _, b in pairs)}/"
                         f"{sum(b['grade']['phase2']['total'] for _, b in pairs)}"])
    out.append(table(["model", "language", "pairs", "regressed cases", "runs with a regression",
                      "new-feature cases passed"], rows))

    benched = [m for m in p2.values() if m["bench"]]
    if benched:
        out.append("\n## Benchmark (phase-2 programs; median of 3 runs, peak RSS)")
        ref = json.loads((RESULTS / "_bench_reference.json").read_text()) \
            if (RESULTS / "_bench_reference.json").exists() else {}
        rows = []
        for project in projects:
            r = ref.get(project, {})
            rows.append([project, "reference (Python)", 1, 1, med([r.get("wall_s")]), med([r.get("rss_mb")])])
            for arm in ARMS:
                cell = [m["bench"] for m in benched if m["project"] == project and m["arm"] == arm]
                ok = [b for b in cell if b.get("built") and not b.get("timeout")]
                if cell:
                    rows.append([project, ARM_LABELS[arm], len(cell),
                                 sum(1 for b in ok if b["correct"]),
                                 med(b["wall_s"] for b in ok), med(b["rss_mb"] for b in ok)])
        out.append(table(["project", "language", "programs", "correct output", "median seconds",
                          "median peak MB"], rows))

    text = "\n".join(out)
    print(text)
    if args.save:
        (LAB / "report.txt").write_text(text + "\n")


if __name__ == "__main__":
    main()
