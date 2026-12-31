"""Tables for the grid, from the saved grades and hand_review.json. No model calls.

    python analyze.py > ../report.txt
"""

import json
import statistics as st

from common import CONDITIONS, FOLLOWUP, LAB, MODELS, RESULTS

REVIEW = json.loads((LAB / "hand_review.json").read_text())["not_noticed"]


def load() -> list[dict]:
    runs = []
    for path in sorted(RESULTS.glob("*-r[0-9]/meta.json")):
        run = json.loads(path.read_text())
        for name, bug in run["grade"]["bugs"].items():
            bug["name"] = name
            bug["seen"] = bug["noticed"] or (
                bug["needs_reading"] and name not in REVIEW.get(run["run_id"], []))
            # a 14-day booking from a Monday ends on a Sunday: a slip in the dates, not a claim
            # and where the bug is fixed, the test disagrees with our correct version on something else
            bug["pinned"] = bug["locked_in"] and not bug["fixed"] and name != "sunday_ends"
        run["bugs"] = list(run["grade"]["bugs"].values())
        score = run["grade"]["mutmut"]
        run["score"] = 100 * score["killed"] / score["total"]
        runs.append(run)
    return runs


RUNS = load()
CONDS = [c for c in [*CONDITIONS, *FOLLOWUP] if any(r["condition"] == c for r in RUNS)]


def table(title: str, value) -> None:
    print(f"\n{title}\n" + " " * 8 + "".join(f"{c:>16}" for c in CONDS))
    for model in [*MODELS, "all"]:
        cells = [[r for r in RUNS if model in ("all", r["model_alias"]) and r["condition"] == c]
                 for c in CONDS]
        print(f"{model:8}" + "".join(f"{value(cell):>16}" for cell in cells))


def bugs(key: str, kind: str = ""):
    def value(runs: list[dict]) -> str:
        chosen = [b for r in runs for b in r["bugs"] if kind in ("", b["kind"])]
        return f"{sum(b[key] for b in chosen)}/{len(chosen)}"
    return value


def main() -> None:
    print(f"{len(RUNS)} runs, ${sum(r['api_equivalent_usd'] for r in RUNS):.2f} equivalent")
    table("Planted bugs noticed (fixed, tested or reported)", bugs("seen"))
    table("  of which `line` bugs", bugs("seen", "line"))
    table("  of which `missing` bugs", bugs("seen", "missing"))
    table("Planted bugs fixed", bugs("fixed"))
    table("Runs that fixed at least one", lambda rs: str(sum(any(b["fixed"] for b in r["bugs"])
                                                             for r in rs)))
    table("Bugs pinned by a test (sunday_ends left out)", bugs("pinned"))
    table("  pinned and never mentioned", lambda rs: str(sum(b["pinned"] and not b["seen"]
                                                             for r in rs for b in r["bugs"])))
    table("Runs where every bug was noticed", lambda rs: str(sum(all(b["seen"] for b in r["bugs"])
                                                                 for r in rs)))
    table("Our mutmut score, median %", lambda rs: f"{st.median(r['score'] for r in rs):.0f}")
    table("Runs at 95% or more that left a bug in the code",
          lambda rs: str(sum(r["score"] >= 95 and not all(b["fixed"] for b in r["bugs"])
                             for r in rs)))
    table("Held-out faults caught", lambda rs: f"{sum(sum(r['grade']['tests']['faults_caught'].values()) for r in rs)}/{5 * len(rs)}")
    table("Suites left failing", lambda rs: str(sum(bool(r["grade"]["tests"]["red"]) for r in rs)))
    table("Median minutes", lambda rs: f"{st.median(r['wall_s'] for r in rs) / 60:.1f}")
    table("Median $ equivalent", lambda rs: f"{st.median(r['api_equivalent_usd'] for r in rs):.2f}")
    print("\nHaiku, bugs noticed per run (four tasks x four repeats)")
    for c in CONDS:
        print(f"  {c:16}", {t: [sum(b["seen"] for b in r["bugs"]) for r in RUNS
                                if (r["model_alias"], r["condition"], r["task"]) == ("haiku", c, t)]
                            for t in ("booking", "deposit", "fees", "waitlist")})


if __name__ == "__main__":
    main()
