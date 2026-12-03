"""The tables the article quotes, computed from runs/*/meta.json only.

Conditions are model x effort (sonnet-low, sonnet-high, opus-low, ...). The medium-effort
column for the seven reused tasks comes from agent-lab/001's saved runs (Claude Code's
default effort is medium; 001 set none), read from ../../001/lab/runs.

    python report.py            # print the tables
    python report.py --save     # also write ../report.txt
"""

import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

from common import EFFORTS, LAB, MODELS, RESULTS, TIERS

GRID_REPEATS = 4
EXTENDED = ("l02", "l04")  # run to 12 repeats per condition after the grid
LAB_001_RUNS = LAB.parents[1] / "001" / "lab" / "runs"


def load_runs(folder: Path = RESULTS) -> list[dict]:
    return [json.loads(path.read_text()) for path in sorted(folder.glob("*/meta.json"))
            if not path.parent.name.startswith("_")]


def median(values: list[float], digits: int = 1) -> str:
    return f"{statistics.median(values):.{digits}f}" if values else "-"


def tokens(run: dict, key: str | None = None) -> int:
    usage = run.get("usage") or {}
    keys = (key,) if key else ("input_tokens", "output_tokens", "cache_creation_input_tokens",
                               "cache_read_input_tokens")
    return sum(usage.get(k) or 0 for k in keys)


def passed(run: dict) -> bool:
    return run["grade"]["outcome"] == "pass"


def tally(runs: list[dict]) -> str:
    return f"{sum(map(passed, runs))}/{len(runs)}" if runs else "-"


def build() -> str:
    every = load_runs()
    runs = [r for r in every if r["repeat"] <= GRID_REPEATS]
    conditions = [(m, e) for m in MODELS for e in EFFORTS
                  if any(r["model_alias"] == m and r["effort"] == e for r in runs)]
    names = [f"{m}-{e}" for m, e in conditions]
    cell = defaultdict(list)
    for run in runs:
        cell[(run["model_alias"], run["effort"], run["task"])].append(run)
        cell[(run["model_alias"], run["effort"], run["tier"])].append(run)
        cell[(run["model_alias"], run["effort"], "all")].append(run)
    tasks = sorted({r["task"] for r in runs})

    lines = [f"{len(runs)} graded grid runs (repeats 1-{GRID_REPEATS}); "
             f"{len(every) - len(runs)} extension runs", ""]
    width = 13

    lines.append("Passes per task (passed / runs)")
    lines.append(f"{'task':<18}" + "".join(f"{n:>{width}}" for n in names))
    for key in [*tasks, *TIERS, "all"]:
        if not any(cell[(m, e, key)] for m, e in conditions):
            continue
        lines.append(f"{key:<18}" + "".join(f"{tally(cell[(m, e, key)]):>{width}}"
                                            for m, e in conditions))

    reused = [t for t in tasks if not t.startswith("m")]
    old = [r for r in load_runs(LAB_001_RUNS) if r["task"] in reused
           and r["model_alias"] in MODELS and r["repeat"] <= GRID_REPEATS]
    if old:
        lines += ["", "Medium effort from agent-lab/001 (Claude Code "
                  + ", ".join(sorted({r.get('claude_code_version') or '?' for r in old}))
                  + "), same tasks, repeats 1-4, beside this lab's low and high"]
        lines.append(f"{'task':<8}" + "".join(f"{f'{m}-{e}':>{width}}" for m in MODELS
                                              for e in ("low", "med", "high")))
        for task in reused:
            row = f"{task:<8}"
            for model in MODELS:
                for effort in ("low", "medium", "high"):
                    mine = ([r for r in old if r["task"] == task and r["model_alias"] == model]
                            if effort == "medium" else cell[(model, effort, task)])
                    row += f"{tally(mine):>{width}}"
            lines.append(row)

    extended = [r for r in every if r["task"] in EXTENDED]
    if any(r["repeat"] > GRID_REPEATS for r in extended):
        old_all = [r for r in load_runs(LAB_001_RUNS) if r["task"] in EXTENDED
                   and r["model_alias"] in MODELS]
        lines += ["", "l02 and l04, every repeat (low/high: this lab; med: agent-lab/001, "
                  "12 repeats, Claude Code 2.1.325-2.1.326)"]
        lines.append(f"{'task':<8}" + "".join(f"{f'{m}-{e}':>{width}}" for m in MODELS
                                              for e in ("low", "med", "high")))
        for task in EXTENDED:
            row = f"{task:<8}"
            for model in MODELS:
                for effort in ("low", "medium", "high"):
                    pool = old_all if effort == "medium" else [r for r in extended
                                                               if r["effort"] == effort]
                    row += f"{tally([r for r in pool if r['task'] == task and r['model_alias'] == model]):>{width}}"
            lines.append(row)

    lines += ["", "Cost of a run (medians over all tasks)"]
    lines.append(f"{'condition':<14}{'wall s':>8}{'turns':>7}{'out tok k':>11}{'tokens k':>10}"
                 f"{'equiv $':>9}{'tools':>7}")
    for (model, effort), name in zip(conditions, names, strict=True):
        mine = cell[(model, effort, "all")]
        lines.append(
            f"{name:<14}{median([r['wall_s'] for r in mine]):>8}"
            f"{median([r['num_turns'] or 0 for r in mine], 0):>7}"
            f"{median([tokens(r, 'output_tokens') / 1000 for r in mine]):>11}"
            f"{median([tokens(r) / 1000 for r in mine]):>10}"
            f"{median([r['api_equivalent_usd'] or 0 for r in mine], 3):>9}"
            f"{median([sum((r.get('tool_uses') or {}).values()) for r in mine], 0):>7}")

    lines += ["", "Totals (all grid runs)"]
    lines.append(f"{'condition':<14}{'passes':>8}{'equiv $':>9}{'per pass':>10}{'wall min':>10}")
    for (model, effort), name in zip(conditions, names, strict=True):
        mine = cell[(model, effort, "all")]
        cost = sum(r["api_equivalent_usd"] or 0 for r in mine)
        wins = sum(map(passed, mine))
        lines.append(f"{name:<14}{tally(mine):>8}{cost:>9.2f}"
                     f"{(cost / wins if wins else 0):>10.3f}"
                     f"{sum(r['wall_s'] for r in mine) / 60:>10.1f}")

    lines += ["", "Failure reasons"]
    reasons: dict[tuple[str, str, str], int] = defaultdict(int)
    for run in runs:
        for reason in run["grade"]["reasons"]:
            reasons[(f"{run['model_alias']}-{run['effort']}", run["task"], reason)] += 1
    for (name, task, reason), count in sorted(reasons.items()):
        lines.append(f"  {name:<12} {task:<5} {count:>3}  {reason}")

    sent = defaultdict(lambda: defaultdict(int))
    for run in every:
        for level, count in (run.get("requests") or {}).get("efforts", {}).items():
            sent[f"{run['model_alias']}-{run['effort']}"][level] += count
    lines += ["", "Effort levels Claude Code sent (requests, from the proxy log)"]
    lines += [f"  {name:<12} {dict(levels)}" for name, levels in sorted(sent.items())]

    denied = [(r["run_id"], len(r.get("permission_denials") or [])) for r in runs
              if r.get("permission_denials")]
    lines += ["", f"Runs with refused tool calls: {len(denied)}"]

    ids = sorted({r.get("model_id") or "?" for r in every})
    versions = sorted({r.get("claude_code_version") or "?" for r in every})
    lines += ["", f"Model ids: {', '.join(ids)}", f"Claude Code: {', '.join(versions)}",
              "Costs are Claude Code's API-equivalent estimates: equivalent, not billed."]
    return "\n".join(lines)


if __name__ == "__main__":
    text = build()
    print(text)
    if "--save" in sys.argv:
        (LAB / "report.txt").write_text(text + "\n")
