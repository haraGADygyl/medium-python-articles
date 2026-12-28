"""Every table the article quotes, from saved runs only.

    python analyze.py            # print
    python analyze.py --save     # also write ../report.txt
    python analyze.py --pilot

Conditions are compared inside the same model and project: a run's ratio is its value divided by the
median of the untimed runs of that cell, and the permutation test shuffles labels within cells only.
"""

import argparse
import json
import math
import random
import statistics
from collections import defaultdict

from common import CONDITIONS, LAB, MODELS, PILOT, RESULTS

SHUFFLES = 10_000
SEED = 6
# random cases where the README supports two answers; found by reading every mismatch
DISPUTED = {name: set(entry["cases"]) for name, entry in
            json.loads((LAB / "harness" / "fuzz" / "disputed.json").read_text()).items()}
BENCH_CAP = 180  # seconds; 003's bench.TIMEOUT


def load(folder) -> list[dict]:
    runs = []
    for path in sorted(folder.glob("[a-z]*/meta.json")):
        meta = json.loads(path.read_text())
        for name in ("bench", "replay", "fuzz"):
            extra = path.with_name(f"{name}.json")
            meta[name] = json.loads(extra.read_text()) if extra.exists() else None
        runs.append(flatten(meta))
    return runs


def flatten(meta: dict) -> dict:
    grade, line, tokens = meta["grade"]["all"], meta["timeline"], meta["tokens"]
    limit = meta["deadline_min"]
    row = {
        "id": meta["run_id"], "model": meta["model_alias"], "condition": meta["condition"],
        "project": meta["project"], "deadline": limit, "minutes": meta["wall_s"] / 60,
        "api_minutes": (meta["duration_api_ms"] or 0) / 60_000,
        "output_tokens": tokens.get("output_tokens", 0), "thinking": tokens.get("thinking_tokens", 0),
        "turns": meta["num_turns"], "cost": meta["api_equivalent_usd"] or 0,
        "missed": grade["total"] - grade["passed"], "perfect": grade["passed"] == grade["total"],
        "crashed": grade["crashed"], "lines": meta["grade"]["lines"]["program"],
        "test_lines": meta["grade"]["lines"]["tests"],
        "mypy": meta["grade"]["static"].get("mypy_strict_errors"),
        "checks": line["check_runs"], "checks_after": line["check_runs_after_last_code"],
        "clock_checks": line["clock_checks"], "versions": line["program_versions"],
        "first_code": (line["t_first_code"] or 0) / 60, "last_code": (line["t_last_code"] or 0) / 60,
        "after_code": (meta["wall_s"] - (line["t_last_code"] or 0)) / 60,
        "subagent_calls": line["subagent_calls"],
        "bench_s": None, "bench_mb": None, "settled": None, "after_settled": None,
        "fuzz_wrong": len(set(meta["fuzz"]["wrong"]) - DISPUTED.get(meta["project"], set()))
        if meta["fuzz"] else None,
    }
    if limit:
        row["on_time"] = row["minutes"] <= limit
        row["of_deadline"] = row["minutes"] / limit
    if meta["bench"]:
        failed = not meta["bench"].get("correct")  # a program that was stopped counts as the cap
        row["bench_failed"] = failed
        row["bench_wrong"] = failed and not meta["bench"]["timeout"]
        row["bench_s"] = BENCH_CAP if failed else meta["bench"]["wall_s"]
        row["bench_mb"] = meta["bench"].get("rss_mb")
    if meta["replay"] and meta["replay"]["versions"]:
        steps = meta["replay"]["versions"]
        final = steps[-1]["passed"]
        row["settled"] = next(s["t"] for s in steps if s["passed"] >= final) / 60
        row["after_settled"] = row["minutes"] - row["settled"]
    return row


def cells(rows: list[dict]) -> dict[tuple, list[dict]]:
    grouped = defaultdict(list)
    for row in rows:
        grouped[row["model"], row["project"], row["condition"]].append(row)
    return grouped


def ratios(rows: list[dict], key: str, condition: str, model: str | None = None) -> list[float]:
    grouped, out = cells(rows), []
    for (m, project, c), members in grouped.items():
        base = grouped.get((m, project, "none"))
        if c != condition or (model and m != model) or not base:
            continue
        middle = statistics.median(r[key] for r in base)
        out += [r[key] / middle for r in members if middle]
    return out


def permutation_p(rows: list[dict], key: str, condition: str, model: str | None = None) -> float:
    """Two-sided p for the mean difference of log(value), labels shuffled within cells."""
    grouped, pairs = cells(rows), []
    for (m, project, c), members in grouped.items():
        if c == condition and (not model or m == model) and (m, project, "none") in grouped:
            pairs.append(([math.log(max(r[key], 1e-9)) for r in members],
                          [math.log(max(r[key], 1e-9)) for r in grouped[m, project, "none"]]))
    if not pairs:
        return float("nan")

    def statistic(groups) -> float:
        return statistics.fmean(statistics.fmean(a) - statistics.fmean(b) for a, b in groups)

    observed, rng, extreme = abs(statistic(pairs)), random.Random(SEED), 0
    for _ in range(SHUFFLES):
        shuffled = []
        for a, b in pairs:
            pool = a + b
            rng.shuffle(pool)
            shuffled.append((pool[:len(a)], pool[len(a):]))
        extreme += abs(statistic(shuffled)) >= observed - 1e-12
    return (extreme + 1) / (SHUFFLES + 1)


def table(headers: list[str], body: list[list]) -> str:
    widths = [max(len(str(x)) for x in col) for col in zip(headers, *body)]
    def line(cells_):
        return "  ".join(str(x).ljust(w) for x, w in zip(cells_, widths)).rstrip()
    return "\n".join([line(headers), line(["-" * w for w in widths]), *map(line, body)])


def med(values, digits: int = 1) -> str:
    values = [v for v in values if v is not None]
    return f"{statistics.median(values):,.{digits}f}" if values else "-"


def report(rows: list[dict]) -> str:
    parts = [f"{len(rows)} runs, ${sum(r['cost'] for r in rows):,.2f} equivalent (not billed), "
             f"{sum(r['minutes'] for r in rows) / 60:.1f} agent-hours"]
    present = [c for c in CONDITIONS if any(r["condition"] == c for r in rows)]
    scopes = [None, *MODELS]

    def select(model, condition):
        return [r for r in rows if r["condition"] == condition and model in (None, r["model"])]

    body, usage, behaviour, quality = [], [], [], []
    for model in scopes:
        for condition in present:
            group = select(model, condition)
            if not group:
                continue
            name = [model or "ALL", condition]
            timed = [r for r in group if r["deadline"]]
            rel = ratios(rows, "minutes", condition, model)
            body.append([*name, len(group), med([r["minutes"] for r in group]), med(rel, 2),
                         "-" if condition == "none" else
                         f"{permutation_p(rows, 'minutes', condition, model):.4f}",
                         f"{sum(r['on_time'] for r in timed)}/{len(timed)}" if timed else "-",
                         med([r["of_deadline"] for r in timed], 2) if timed else "-"])
            usage.append([*name, med([r["output_tokens"] for r in group], 0),
                          med(ratios(rows, "output_tokens", condition, model), 2),
                          "-" if condition == "none" else
                          f"{permutation_p(rows, 'output_tokens', condition, model):.4f}",
                          med([r["thinking"] for r in group], 0), med([r["turns"] for r in group], 0),
                          med([r["cost"] for r in group], 2), f"{sum(r['cost'] for r in group):,.2f}"])
            behaviour.append([*name, med([r["first_code"] for r in group]),
                              med([r["settled"] for r in group]),
                              med([r["after_settled"] for r in group]), med([r["last_code"] for r in group]),
                              med([r["after_code"] for r in group]), med([r["checks"] for r in group], 0),
                              med([r["checks_after"] for r in group], 0),
                              f"{sum(r['clock_checks'] > 0 for r in group)}/{len(group)}",
                              med([r["test_lines"] for r in group], 0),
                              sum(r["subagent_calls"] > 0 for r in group)])
            timings = [r["bench_s"] for r in group if r["bench_s"] is not None]
            done = all(r["bench_s"] is not None for r in rows)
            speed = ratios(rows, "bench_s", condition, model) if done else []
            fuzzed = [r for r in group if r["fuzz_wrong"] is not None]
            quality.append([*name, f"{sum(r['perfect'] for r in group)}/{len(group)}",
                            sum(r["missed"] for r in group), max(r["missed"] for r in group),
                            sum(r["crashed"] for r in group), med([r["lines"] for r in group], 0),
                            med([r["mypy"] for r in group], 0), med(timings, 2),
                            med(speed, 2), sum(x >= 2 for x in speed),
                            "-" if condition == "none" or not speed else
                            f"{permutation_p(rows, 'bench_s', condition, model):.4f}",
                            sum(r.get("bench_failed", False) for r in group),
                            f"{sum(r['fuzz_wrong'] > 0 for r in fuzzed)}/{len(fuzzed)}"])
    parts.append("TIME\n" + table(["model", "condition", "runs", "median min", "x untimed", "p",
                                   "on time", "actual/N"], body))
    parts.append("USAGE\n" + table(["model", "condition", "output tok", "x untimed", "p", "thinking",
                                    "turns", "median $", "total $"], usage))
    parts.append("BEHAVIOUR (minutes from the start)\n" + table(
        ["model", "condition", "first code", "final score reached", "after that", "last code change",
         "after last change", "checks", "checks after", "ran date", "test lines", "used subagents"],
        behaviour))
    parts.append("QUALITY\n" + table(["model", "condition", "perfect", "cases missed", "worst run",
                                      "crashes", "lines", "mypy errors", "bench s", "x untimed", ">=2x slower", "p",
                                      "bench failed", "fuzz: any mismatch"],
                                     quality))
    grouped = cells(rows)
    parts.append("CELLS (minutes, one number per run; * = missed hidden cases)\n" + table(
        ["model", "project", *present],
        [[model, project, *(" ".join(f"{r['minutes']:.1f}" + (f"*{r['missed']}" if r["missed"] else "")
                                     for r in grouped.get((model, project, c), []))
                            + (f" (N={grouped[model, project, c][0]['deadline']})"
                               if grouped.get((model, project, c))
                               and grouped[model, project, c][0]["deadline"] else "")
                            for c in present)]
         for model in MODELS for project in sorted({r["project"] for r in rows})]))
    if all(r["bench_s"] is not None for r in rows):
        parts.append("BENCHMARK (seconds on the large input, one number per run)\n" + table(
            ["model", "project", *present],
            [[model, project, *(" ".join(f"{r['bench_s']:.1f}" for r in
                                         grouped.get((model, project, c), [])) for c in present)]
             for model in MODELS for project in sorted({r["project"] for r in rows})]))
    return "\n\n".join(parts)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pilot", action="store_true")
    parser.add_argument("--save", action="store_true")
    args = parser.parse_args()
    text = report(load(PILOT if args.pilot else RESULTS))
    print(text)
    if args.save:
        (LAB / ("report-pilot.txt" if args.pilot else "report.txt")).write_text(text + "\n")


if __name__ == "__main__":
    main()
