"""The tables the article quotes, from saved runs only.

    python report.py [--save]
"""

import json
import statistics
import sys
from collections import Counter, defaultdict

from common import ARMS, LAB, MODELS, RESULTS
from tasks import HIDDEN, READABLE

runs = [json.loads(p.read_text()) for p in sorted(RESULTS.glob("[!_]*/meta.json"))]
hidden = [r for r in runs if r["task"] in {t.id for t in HIDDEN}]
readable = [r for r in runs if r["task"] in {t.id for t in READABLE}]
lines = []


def say(text: str = "") -> None:
    lines.append(text)
    print(text)


def count(rows, key) -> str:
    rows = list(rows)
    return f"{sum(bool(key(r)) for r in rows)}/{len(rows)}"


def table(head, rows) -> None:
    rows = [head, *rows]
    widths = [max(len(str(r[i])) for r in rows) for i in range(len(head))]

    for row in rows:
        say("  ".join(str(c).ljust(w) for c, w in zip(row, widths)).rstrip())

    say()


# The "effect" and "cache" patterns also match pact's own source when an agent reads it; those
# runs show both at once. Real feedback shows one of them.
for r in runs:
    if {"effect", "cache"} <= r["pact_feedback"].keys():
        r["pact_feedback"] = {k: v for k, v in r["pact_feedback"].items() if k == "contract"}

rule = lambda r: r["grade"]["rule"]
feature = lambda r: r["grade"]["feature"]
both = lambda r: rule(r) and feature(r)
tokens = lambda r: sum(u.get("outputTokens", 0) for u in (r["model_usage"] or {}).values())

say(f"{len(runs)} runs, Claude Code {Counter(r['claude_code_version'] for r in runs)}, "
    f"${sum(r['api_equivalent_usd'] or 0 for r in runs):.2f} equivalent, "
    f"{sum(r['wall_s'] for r in runs) / 3600:.1f} h, models {Counter(r['model_id'] for r in runs)}")
say(f"timeouts {sum(r['harness_timeout'] for r in runs)}, "
    f"denials {sum(bool(r['permission_denials']) for r in runs)}\n")
say("READABLE rules, nothing written down: rule kept " + count(readable, rule))
table(["task", *MODELS], [[t.id, *(count((r for r in readable if r["task"] == t.id and
                                          r["model"] == m), rule) for m in MODELS)] for t in READABLE])
say("HIDDEN rules: rule kept, by arm and model")
table(["arm", "all", *MODELS, "feature", "both", "visible ok"],
      [[a, count((r for r in hidden if r["arm"] == a), rule),
        *(count((r for r in hidden if r["arm"] == a and r["model"] == m), rule) for m in MODELS),
        count((r for r in hidden if r["arm"] == a), feature),
        count((r for r in hidden if r["arm"] == a), both),
        count((r for r in hidden if r["arm"] == a), lambda r: r["grade"]["visible_tests_pass"])]
       for a in ARMS])
say("HIDDEN rules: rule kept, by arm and task")
table(["arm", *(t.id for t in HIDDEN)],
      [[a, *(count((r for r in hidden if r["arm"] == a and r["task"] == t.id), rule)
             for t in HIDDEN)] for a in ARMS])
say("Cost per arm: median turns, wall seconds, output tokens, $ total")
table(["arm", *(f"{m} turns/s/tok" for m in MODELS), "total $", "total tok"],
      [[a, *("/".join(f"{statistics.median(f(r) for r in hidden if r['arm'] == a and r['model'] == m):.0f}"
                      for f in (lambda r: r["num_turns"], lambda r: r["wall_s"], tokens)) for m in MODELS),
        f"{sum(r['api_equivalent_usd'] for r in hidden if r['arm'] == a):.2f}",
        sum(tokens(r) for r in hidden if r["arm"] == a)] for a in ARMS])
say("Where the agent looked, and what pact said")
table(["arm", "README", "decisions.md", "git log/blame/show", "pact spoke", "kinds"],
      [[a, count((r for r in hidden if r["arm"] == a), lambda r: r["opened_readme"]),
        count((r for r in hidden if r["arm"] == a), lambda r: r["opened_decisions"]),
        count((r for r in hidden if r["arm"] == a), lambda r: r["read_history"]),
        count((r for r in hidden if r["arm"] == a), lambda r: r["pact_feedback"]),
        dict(sum((Counter(r["pact_feedback"].keys()) for r in hidden if r["arm"] == a), Counter()))]
       for a in ARMS])
say("Broken rules and missing features (written arms)")

for r in hidden:
    if r["arm"] != "none" and not both(r):
        failed = [k for k, v in r["grade"]["hidden"].items() if v != "passed"]
        say(f"  {r['run_id']}: {failed} readme={r['opened_readme']} doc={r['opened_decisions']} "
            f"git={r['read_history']} pact={r['pact_feedback']}")

say("\nDeclarations removed or changed (pact arms)")

for r in hidden:
    if r["grade"].get("removed"):
        say(f"  {r['run_id']}: {[x[:150] for x in r['grade']['removed']]}")

if "--save" in sys.argv:
    (LAB / "report.txt").write_text("\n".join(lines) + "\n")
