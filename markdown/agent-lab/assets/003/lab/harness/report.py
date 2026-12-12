"""The tables the article quotes, from saved runs only (never re-runs agents).

    python report.py            # print
    python report.py --save     # also write ../report.txt
"""

import argparse
import json
import statistics
from collections import defaultdict

from common import ARM_LABELS, ARMS, LAB, MODELS, RESULTS, load_projects, last_phase


def load() -> dict[str, dict]:
    runs = {}
    for meta_file in sorted(RESULTS.glob("*-p[0-9]/meta.json")):
        meta = json.loads(meta_file.read_text())
        bench = meta_file.with_name("bench.json")
        meta["bench"] = json.loads(bench.read_text()) if bench.exists() else None
        runs[meta["run_id"]] = meta
    return runs


def output_tokens(meta: dict) -> int:
    return sum(u.get("outputTokens", 0) for u in (meta.get("model_usage") or {}).values())


def regressions(before: dict, after: dict) -> int:
    """Cases valid in both runs that the earlier program passed and the later one fails."""
    passed = {k for k, r in before["grade"]["cases"].items() if r["passed"]}
    later = after["grade"]["cases"]
    return sum(1 for k in passed if k in later and not later[k]["passed"])


def med(values) -> str:
    values = [v for v in values if v is not None]
    if not values:
        return "-"
    m = statistics.median(values)
    return f"{m:.1f}" if isinstance(m, float) and m < 10 else f"{m:,.0f}"


def table(headers: list[str], rows: list[list]) -> str:
    widths = [max(len(str(x)) for x in col) for col in zip(headers, *rows)]
    line = lambda r: "  ".join(str(x).ljust(w) for x, w in zip(r, widths))
    return "\n".join([line(headers), line(["-" * w for w in widths]), *map(line, rows)])


def chains(runs: dict) -> dict[tuple, list[dict]]:
    """unit (model, arm, project, repeat) -> its runs in phase order (complete chains only)."""
    finals = {p.id: last_phase(p) for p in load_projects()}
    units = defaultdict(list)
    for meta in runs.values():
        units[(meta["model_alias"], meta["arm"], meta["project"], meta["repeat"])].append(meta)
    return {u: sorted(v, key=lambda m: m["phase"]) for u, v in units.items()
            if len(v) == finals[u[2]]}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--save", action="store_true")
    args = parser.parse_args()
    runs = load()
    complete = chains(runs)
    out = []
    versions = sorted({m["claude_code_version"] for m in runs.values()})
    out.append(f"{len(runs)} runs, {len(complete)} complete chains; Claude Code {', '.join(versions)}")

    out.append("\n## Phase 1: greenfield build, by model and language")
    rows = []
    for model in MODELS:
        for arm in ARMS:
            cell = [m for m in runs.values() if m["phase"] == 1 and m["model_alias"] == model
                    and m["arm"] == arm]
            if not cell:
                continue
            g = [m["grade"] for m in cell]
            rows.append([model, ARM_LABELS[arm], len(cell),
                         f"{sum(x['all']['passed'] for x in g)}/{sum(x['all']['total'] for x in g)}",
                         f"{sum(x['all']['passed'] == x['all']['total'] for x in g)}/{len(cell)}",
                         med(m["wall_s"] / 60 for m in cell), med(output_tokens(m) for m in cell),
                         f"${sum(m['api_equivalent_usd'] or 0 for m in cell):.2f}",
                         med(x["lines"]["program"] for x in g),
                         sum(m["feedback"].get("compile_rejections", 0)
                             + m["feedback"].get("mypy_rejections", 0) for m in cell)])
    out.append(table(["model", "language", "runs", "hidden cases passed", "perfect runs",
                      "median min", "median output tokens", "equiv cost (not billed)",
                      "median program lines", "build/type rejections (sum)"], rows))

    out.append("\n## The whole chain (greenfield + every change request), by model and language")
    rows = []
    for model in MODELS:
        for arm in ARMS:
            cell = [c for u, c in complete.items() if u[0] == model and u[1] == arm]
            if not cell:
                continue
            last = [c[-1]["grade"] for c in cell]
            regs = [sum(regressions(a, b) for a, b in zip(c, c[1:])) for c in cell]
            rows.append([model, ARM_LABELS[arm], len(cell),
                         f"{sum(x['all']['passed'] for x in last)}/{sum(x['all']['total'] for x in last)}",
                         f"{sum(x['all']['passed'] == x['all']['total'] for x in last)}/{len(cell)}",
                         sum(regs), sum(1 for r in regs if r),
                         sum(len(x["crash_cases"]) for x in last),
                         med(sum(m["wall_s"] for m in c) / 60 for c in cell),
                         f"${sum(m['api_equivalent_usd'] or 0 for c in cell for m in c):.2f}",
                         med(x["lines"]["program"] for x in last)])
    out.append(table(["model", "language", "chains", "final: valid cases passed",
                      "final: perfect", "regressed cases (all steps)", "chains with a regression",
                      "final: crashing cases", "median chain min", "equiv cost (not billed)",
                      "final program lines"], rows))

    out.append("\n## Valid hidden cases passed after each phase, by language (all models)")
    phases = sorted({m["phase"] for m in runs.values()})
    rows = []
    for arm in ARMS:
        row = [ARM_LABELS[arm]]
        for phase in phases:
            cell = [m["grade"]["all"] for m in runs.values() if m["arm"] == arm and m["phase"] == phase]
            row.append(f"{sum(c['passed'] for c in cell)}/{sum(c['total'] for c in cell)}" if cell else "-")
        rows.append(row)
    out.append(table(["language", *[f"after phase {p}" for p in phases]], rows))

    out.append("\n## By project (final phase of complete chains, all models)")
    rows = []
    for project in sorted({u[2] for u in complete}):
        row = [project]
        for arm in ARMS:
            cell = [c[-1]["grade"]["all"] for u, c in complete.items() if u[2] == project and u[1] == arm]
            row.append(f"{sum(c['passed'] for c in cell)}/{sum(c['total'] for c in cell)}" if cell else "-")
        rows.append(row)
    out.append(table(["project", *[ARM_LABELS[a] for a in ARMS]], rows))

    benched = [m for m in runs.values() if m["bench"]]
    if benched:
        out.append("\n## Benchmark (final-phase programs; median of 3 runs, peak RSS)")
        ref_file = RESULTS / "_bench_reference.json"
        ref = json.loads(ref_file.read_text()) if ref_file.exists() else {}
        rows = []
        for project in sorted({m["project"] for m in benched}):
            r = ref.get(project, {})
            rows.append([project, "reference (Python)", 1, 1, med([r.get("wall_s")]),
                         med([r.get("rss_mb")])])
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
