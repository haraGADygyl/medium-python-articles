"""Build transit examples and hidden cases for phases 3-6 (the maintenance chain).

    python3 build_chain.py [--show] [PHASE...]

Inputs are written here; expected outputs come from reference/phaseN, reviewed by hand.
Phase 4 changes behaviour: every earlier case whose output differs under the phase-4
reference is listed in cases/phase4/SUPERSEDES.txt and re-recorded as `<name>-v4`.
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

PROJ = Path(__file__).resolve().parents[1]
OUT: dict[str, list[dict]] = {}
N = "network.txt"


def ref(phase: int) -> Path:
    return PROJ / f"reference/phase{phase}/main.py"


def case(dest, name, category, args, files, exit=0, prefix=None, stdin=None):
    OUT.setdefault(dest, []).append(dict(name=name, category=category, args=args, stdin=stdin,
                                         files=files, exit=exit, prefix=prefix))


def net(*lines: str) -> str:
    return "\n".join(lines) + "\n"


def helpers(dest):
    def r(name, cat, text, a, b, *extra, exit=0, prefix=None):
        case(dest, name, cat, ["route", N, a, b, *extra], {N: text}, exit=exit, prefix=prefix)

    def bt(name, cat, text, queries, *extra, exit=0, prefix=None):
        case(dest, name, cat, ["batch", N, "q.txt", *extra], {N: text, "q.txt": queries}, exit=exit,
             prefix=prefix)

    def rc(name, cat, text, a, budget, *extra, exit=0, prefix=None):
        case(dest, name, cat, ["reach", N, a, budget, *extra], {N: text}, exit=exit, prefix=prefix)

    def bad(name, text, line, cat="robustness"):
        r(name, cat, text, "A", "B", exit=1, prefix=f"error: line {line}:")

    def usage(name, args, files=None, prefix="usage: ", exit=2, cat="usage"):
        case(dest, name, cat, args, files if files is not None else {N: net("stop A", "stop B")},
             exit=exit, prefix=prefix)
    return r, bt, rc, bad, usage


AB = ["stop A", "stop B"]

# =========================================================================== phase 3: timetables
LINES3 = """# timetabled lines
transfer 4
stop H Harbour
stop M Market
stop U University
stop P Park
stop Z Zoo
both H M 6 red @10+5
both M U 5 red
both M P 3 blue
both P U 3 blue
link H P 12
link U Z 2
"""
E3 = "spec3/examples"
case(E3, "tt-route-waiting", "timetable", ["route", "lines.txt", "H", "Z", "--at", "2"], {"lines.txt": LINES3})
case(E3, "tt-route-default-start", "timetable", ["route", "lines.txt", "H", "U"], {"lines.txt": LINES3})
case(E3, "tt-route-walking-waiting-line", "waiting", ["route", "lines.txt", "P", "Z"], {"lines.txt": LINES3})
case(E3, "tt-reach-at", "timetable", ["reach", "lines.txt", "H", "15", "--at", "7"], {"lines.txt": LINES3})
case(E3, "tt-batch-times", "batch", ["batch", "lines.txt", "queries.txt", "--at", "6"],
     {"lines.txt": LINES3, "queries.txt": "H U\nH U 0\nH U 15\nZ H\n"})
case(E3, "tt-bad-timetable", "robustness", ["route", "lines.txt", "H", "U"],
     {"lines.txt": LINES3 + "link Z H 4 @0\n"}, exit=1, prefix="error: line 14:")
case(E3, "tt-usage-at-twice", "usage", ["route", "lines.txt", "H", "U", "--at", "1", "--at", "2"],
     {"lines.txt": LINES3}, exit=2, prefix="usage: ")

H3 = "cases/phase3"
r, bt, rc, bad, usage = helpers(H3)
# --- departures
r("tt-wait-for-first-departure", "timetable", net(*AB, "link A B 5 @15+7"), "A", "B")
r("tt-offset-larger-than-period", "timetable", net(*AB, "link A B 5 @10+25"), "A", "B")
r("tt-offset-larger-start-between", "timetable", net(*AB, "link A B 5 @10+25"), "A", "B", "--at", "12")
r("tt-after-offset-rounds-up", "timetable", net(*AB, "link A B 1 @5+2"), "A", "B", "--at", "16")
r("tt-exact-departure-no-wait", "timetable", net(*AB, "link A B 1 @5+2"), "A", "B", "--at", "17")
r("tt-period-without-offset", "timetable", net(*AB, "link A B 2 @15"), "A", "B", "--at", "1")
bt("tt-both-shares-timetable", "timetable", net(*AB, "both A B 3 L1 @20+4"), "A B\nB A\nB A 30\n")
r("tt-chain-of-departures", "timetable",
  net("stop A", "stop B", "stop C", "link A B 3 x @10+1", "link B C 3 x @10+6"), "A", "C")
r("tt-large-times", "bigint3",
  net(*AB, "stop C", "link A B 1000000000000 @1000000000000+999999999999", "link B C 5 @7+3"),
  "A", "C", "--at", "1000000000000")
rc("tt-reach-large-start", "bigint3", net(*AB, "link A B 3 @1000+4294967296"), "A", "4294968000",
   "--at", "4294967295")
# --- waiting line
r("waiting-zero-link-route", "waiting", net(*AB, "link A B 5 @3"), "B", "B")
r("waiting-line-without-wait", "waiting", net(*AB, "stop C", "link A B 5", "link B C 1 @9"), "A", "B")
r("waiting-closed-timetable-still-counts", "waiting", net(*AB, "link A B 5", "link B A 1 @9", "close B A"),
  "A", "B")
r("waiting-counts-start-wait", "waiting", net(*AB, "stop C", "link A B 2 L @30+20", "link B C 2 L"),
  "A", "C", "--at", "3")
# --- transfers take time
r("transfer-before-departure", "transfer3",
  net("transfer 3", "stop A", "stop B", "stop C", "link A B 4 red", "link B C 1 blue @5+5"), "A", "C")
r("transfer-misses-departure", "transfer3",
  net("transfer 2", "stop A", "stop B", "stop C", "link A B 4 red", "link B C 1 blue @5+5"), "A", "C",
  "--at", "0")
r("same-line-no-transfer-time", "transfer3",
  net("transfer 2", "stop A", "stop B", "stop C", "link A B 4 red", "link B C 1 red @5+5"), "A", "C")
r("walk-to-timetabled-line", "transfer3",
  net("transfer 1", "stop A", "stop B", "stop C", "link A B 2", "link B C 1 L @4+2"), "A", "C")
# --- tie-break with waiting
LATE = net("stop S", "stop X", "stop Y", "stop T", "link S Y 1", "link Y X 1", "link S X 5", "link X T 2 @10")
r("later-arrival-fewer-links", "tiebreak3", LATE, "S", "T")
bt("later-arrival-fewer-links-batch", "tiebreak3", LATE, "S T\nS X\nS T 6\n")
r("waiting-equalizes-lexical", "tiebreak3",
  net("stop S", "stop a", "stop b", "stop T", "link S b 1", "link S a 4", "link b T 2 @10", "link a T 2 @10"),
  "S", "T")
r("later-arrival-fewer-links-labeled", "tiebreak3",
  net("transfer 1", "stop S", "stop X", "stop Y", "stop T", "link S Y 1 g", "link Y X 1 g", "link S X 6 g",
      "link X T 2 g @10"), "S", "T")
r("parallel-same-line-timetables", "parallel3",
  net(*AB, "stop C", "link A B 4 L @10+9", "link A B 4 L @10+2", "link B C 1"), "A", "C")
r("parallel-tie-fewest-minutes", "parallel3",
  net("transfer 0", *AB, "link A B 10 L", "link A B 4 L @6+6"), "A", "B")
r("parallel-timetabled-vs-walking", "parallel3", net(*AB, "link A B 9", "link A B 2 bus @20"), "A", "B")
# --- reach and batch
REACH3 = net("stop A Depot", "stop B", "stop C", "link A B 2 r @5+1", "link B C 2 r @5+3", "link A C 9")
rc("reach-waiting-counts", "reach3", REACH3, "A", "8")
rc("reach-start-time", "reach3", REACH3, "A", "5", "--at", "2")
rc("reach-budget-reached-by-waiting", "reach3", REACH3, "A", "4", "--at", "1")
bt("batch-query-time-overrides", "batch3", REACH3, "A C\nA C 4\nA C 1\n", "--at", "2")
bt("batch-default-start-zero", "batch3", REACH3, "A C 0\nA C\n")
bt("batch-query-time-invalid", "robustness", REACH3, "A C\nA C -1\n", exit=1, prefix="error: queries line 2:")
bt("batch-query-four-fields", "robustness", REACH3, "A C 1 2\n", exit=1, prefix="error: queries line 1:")
# --- close
r("close-timetabled-before", "close3",
  net(*AB, "stop C", "close A B", "link A B 1 L @3", "link A C 2", "link C B 2"), "A", "B")
# --- robustness
bad("tt-period-zero", net(*AB, "link A B 5 @0"), 3)
bad("tt-empty-timetable", net(*AB, "link A B 5 @"), 3)
bad("tt-missing-period", net(*AB, "link A B 5 L @+5"), 3)
bad("tt-missing-offset", net(*AB, "both A B 5 @5+"), 3)
bad("tt-signed-offset", net(*AB, "link A B 5 @5+-1"), 3)
bad("tt-timetable-before-line", net(*AB, "link A B 5 @5 red"), 3)
bad("tt-period-too-large", net(*AB, "link A B 5 @1000000000001"), 3)
bad("tt-fullwidth-digit", net(*AB, "link A B 5 @５"), 3)
# --- usage
usage("at-missing-value", ["route", N, "A", "B", "--at"])
usage("at-negative", ["route", N, "A", "B", "--at", "-5"])
usage("at-too-large", ["batch", N, "q.txt", "--at", "1000000000001"], {N: net(*AB), "q.txt": "A B\n"})
usage("at-checked-before-file", ["reach", "missing.txt", "A", "5", "--at", "x"], {})


# =========================================================================== phase 4: transfers first
E4 = "spec4/examples"
LINES4 = """# transfers first
transfer 3
interchange M 1
stop H Harbour
stop M Market
stop U University
stop P Park
link H M 4 red
link M U 4 blue
link H P 3 green
link P U 6 green
"""
case(E4, "tf-route-fewer-transfers", "tiebreak4", ["route", "lines.txt", "H", "U"], {"lines.txt": LINES4})
case(E4, "tf-batch-transfers-column", "batch4", ["batch", "lines.txt", "queries.txt"],
     {"lines.txt": LINES4.replace("link P U 6 green", "link P U 7 green"), "queries.txt": "H U\nU H\nH M\n"})
case(E4, "tf-max-transfers-zero", "max-transfers", ["route", "lines.txt", "H", "U", "--max-transfers", "0"],
     {"lines.txt": LINES4.replace("link P U 6 green", "link P U 7 green")})
case(E4, "tf-interchange-time", "interchange", ["route", "lines.txt", "H", "U"],
     {"lines.txt": LINES4.replace("link P U 6 green", "link P U 9 green")})
case(E4, "tf-reach-max-transfers", "max-transfers", ["reach", "lines.txt", "H", "20", "--max-transfers", "0"],
     {"lines.txt": LINES4})
case(E4, "tf-interchange-twice", "robustness", ["route", "lines.txt", "H", "U"],
     {"lines.txt": LINES4 + "interchange M 2\n"}, exit=1, prefix="error: line 12:")

H4 = "cases/phase4"
r, bt, rc, bad, usage = helpers(H4)
TF = net("stop A", "stop B", "stop C", "stop D", "stop E", "link A B 1 red", "link B C 2 blue",
         "link A D 1 red", "link D E 1 red", "link E C 0001 red")
r("fewer-transfers-beats-fewer-links", "tiebreak4", TF, "A", "C")
bt("fewer-transfers-in-batch", "tiebreak4", TF, "A C\nA E\n")
r("then-fewer-links", "tiebreak4",
  net("stop A", "stop B", "stop C", "stop D", "link A B 1 red", "link B D 2 red", "link A C 1 red",
      "link C B 1 red", "link A D 4 blue"), "A", "D")
r("minutes-still-first", "tiebreak4",
  net("transfer 1", "stop A", "stop B", "stop C", "link A B 1 red", "link B C 1 blue", "link A C 4 red"), "A", "C")
r("walking-change-is-a-transfer", "tiebreak4",
  net("stop A", "stop B", "stop C", "stop D", "link A B 1", "link B D 1 bus", "link A C 1 bus", "link C D 1 bus"),
  "A", "D")
r("transfers-tie-then-lexical", "tiebreak4",
  net("stop A", "stop x", "stop y", "stop D", "link A y 1 r", "link y D 1 b", "link A x 1 b", "link x D 1 r"),
  "A", "D")
r("fewer-transfers-with-waiting", "tiebreak4",
  net("stop A", "stop B", "stop C", "link A B 1 r", "link B C 1 b @10", "link A C 4 b @5+7"), "A", "C")
# --- --max-transfers
MT = net("transfer 0", "stop A", "stop B", "stop C", "stop D", "link A B 1 r", "link B C 1 g", "link C D 1 r",
         "link A D 9 y", "link A C 5 g")
r("max-transfers-zero-forces-one-line", "max-transfers", MT, "A", "D", "--max-transfers", "0")
r("max-transfers-one", "max-transfers", MT, "A", "D", "--max-transfers", "1")
r("max-transfers-no-route", "max-transfers",
  net("stop A", "stop B", "stop C", "link A B 1 r", "link B C 1 g"), "A", "C", "--max-transfers", "0", exit=3)
r("max-transfers-zero-link-route", "max-transfers", net("stop A", "stop B", "link A B 1 r"), "B", "B",
  "--max-transfers", "0")
LATER = net("stop A", "stop X", "stop T", "stop Q", "link A Q 1 r", "link Q X 1 g", "link A X 7 g", "link X T 1 b")
r("max-transfers-needs-later-arrival", "max-transfers", LATER, "A", "T", "--max-transfers", "1")
bt("max-transfers-batch", "max-transfers", MT, "A D\nA C\nB D\n", "--max-transfers", "0")
rc("max-transfers-reach", "max-transfers", MT, "A", "6", "--max-transfers", "0")
rc("max-transfers-reach-later-arrival", "max-transfers", LATER, "A", "100", "--max-transfers", "1")
# --- interchange
IC = net("transfer 10", "stop A", "stop B", "stop C", "stop D", "link A B 1 r", "link B C 1 g", "link A D 1 r",
         "link D C 1 g", "interchange D 2")
r("interchange-overrides-transfer", "interchange", IC, "A", "C")
r("interchange-zero", "interchange",
  net("transfer 10", "stop A", "stop B", "stop C", "link A B 1 r", "link B C 1 g", "link A C 12 r",
      "interchange B 0"), "A", "C")
r("interchange-only-at-its-stop", "interchange",
  net("transfer 5", "interchange B 1", "stop A", "stop B", "stop C", "stop D", "link A B 1 r", "link B C 1 g",
      "link C D 1 r"), "A", "D")
r("interchange-before-stop-declared", "interchange",
  net("interchange C 0", "transfer 9", "stop A", "stop C", "stop B", "link A C 1 r", "link C B 1 g"), "A", "B")
rc("interchange-in-reach", "interchange", IC, "A", "4")
r("interchange-revisit-stop", "interchange",
  net("transfer 0", "interchange X 10", "stop A", "stop X", "stop Y", "stop B", "link A X 1 red",
      "link X Y 1 red", "link Y X 1 blue", "link X B 1 blue"), "A", "B")
r("interchange-waiting-line", "interchange",
  net("transfer 1", "interchange B 4", "stop A", "stop B", "stop C", "link A B 2 r", "link B C 1 g @5"), "A", "C")
bad("interchange-undeclared-stop", net(*AB, "interchange Q 3"), 3)
bad("interchange-missing-minutes", net(*AB, "interchange A"), 3)
bad("interchange-negative", net(*AB, "interchange A -1"), 3)
# --- usage
usage("max-transfers-negative", ["route", N, "A", "B", "--max-transfers", "-1"])
usage("max-transfers-too-large", ["reach", N, "A", "3", "--max-transfers", "1000001"])
usage("max-transfers-twice", ["batch", N, "q.txt", "--max-transfers", "1", "--max-transfers", "1"],
      {N: net(*AB), "q.txt": "A B\n"})

# =========================================================================== phase 5: via stops, alternatives
E5 = "spec5/examples"
LINES5 = """# via stops
transfer 2
stop H Harbour
stop M Market
stop U University
stop P Park
stop L Lighthouse
both H M 4 red
both M U 4 red
both H P 3 green
both P U 6 green
both M L 5
"""
case(E5, "via-route", "via", ["route", "lines.txt", "H", "U", "--via", "P"], {"lines.txt": LINES5})
case(E5, "via-route-comes-back", "via", ["route", "lines.txt", "H", "U", "--via", "L"], {"lines.txt": LINES5})
case(E5, "via-batch", "via", ["batch", "lines.txt", "queries.txt", "--via", "M"],
     {"lines.txt": LINES5, "queries.txt": "H U\nU H\nL L\n"})
case(E5, "alt-route", "alternatives", ["route", "lines.txt", "H", "U", "--alternatives", "3"], {"lines.txt": LINES5})
case(E5, "alt-with-via-usage", "usage", ["route", "lines.txt", "H", "U", "--via", "P", "--alternatives", "2"],
     {"lines.txt": LINES5}, exit=2, prefix="usage: ")
case(E5, "via-also-avoided", "via", ["route", "lines.txt", "H", "U", "--via", "P", "--avoid", "P"],
     {"lines.txt": LINES5}, exit=2, prefix="error: via stop ")

H5 = "cases/phase5"
r, bt, rc, bad, usage = helpers(H5)
CHAIN = net("stop A", "stop B", "stop C", "stop D", "both A B 1", "both B C 1", "both C D 1", "both A D 10")
r("via-order-matters", "via", CHAIN, "A", "D", "--via", "C", "--via", "B")
r("via-in-given-order", "via", CHAIN, "A", "D", "--via", "B", "--via", "C")
r("via-dead-end-spur", "via", net("stop A", "stop B", "stop S", "link A B 5", "both A S 2"), "A", "B", "--via", "S")
r("via-equals-from", "via", CHAIN, "A", "D", "--via", "A")
r("via-equals-to", "via", CHAIN, "A", "C", "--via", "C")
r("via-same-stop-twice", "via", CHAIN, "A", "D", "--via", "B", "--via", "B")
r("via-passes-to-early", "via", net("stop A", "stop T", "stop X", "link A T 1", "both T X 2"), "A", "T", "--via", "X")
r("via-from-equals-to", "via", net("stop A", "stop B", "both A B 3"), "A", "A", "--via", "B")
r("via-unreachable", "via", net("stop A", "stop B", "stop C", "link A B 1", "link C B 1"), "A", "B",
  "--via", "C", exit=3)
r("via-transfer-at-via", "via",
  net("transfer 3", "stop A", "stop V", "stop B", "link A V 2 red", "link V B 2 blue", "link V B 6 red"),
  "A", "B", "--via", "V")
r("via-with-timetable", "via",
  net("stop A", "stop V", "stop B", "link A V 2 r @10+1", "link V B 1 r @10+7", "link A B 4"), "A", "B",
  "--via", "V")
r("via-with-max-transfers", "via",
  net("stop A", "stop V", "stop B", "link A V 1 r", "link V B 1 g", "link V B 5 r", "link A B 1 g"), "A", "B",
  "--via", "V", "--max-transfers", "0")
r("via-and-avoid", "via", CHAIN, "A", "C", "--via", "D", "--avoid", "B")
r("via-avoided-to-passed", "via", net("stop A", "stop T", "stop X", "link A T 1", "both T X 2"), "A", "T",
  "--via", "X", "--avoid", "T")
r("via-loop-keeps-line", "via",
  net("transfer 5", "stop A", "stop B", "stop V", "stop C", "link A B 1 r", "link B V 1 r", "link V B 1 r",
      "link B C 1 r", "link B C 1 g"), "A", "C", "--via", "V")
bt("via-batch-every-query", "via", CHAIN, "A D\nD A\nB B\nC A 3\n", "--via", "B")
bt("via-batch-transfers-links", "via",
   net("transfer 1", "stop A", "stop V", "stop B", "link A V 1 r", "link V B 1 g", "link V B 3 r"), "A B\n",
   "--via", "V")
r("via-unknown-stop", "via", CHAIN, "A", "D", "--via", "Q", exit=2, prefix="error: unknown stop ")
bt("via-also-avoided-batch", "via", CHAIN, "A D\n", "--avoid", "C", "--via", "C", exit=2, prefix="error: via stop ")
# --- alternatives
ALT = net("transfer 1", "stop A", "stop B", "stop C", "stop D", "link A B 1 r", "link B D 1 r", "link A C 1 g",
          "link C D 1 r", "link A D 3 g", "link A D 2 y", "link B C 1 r")
r("alt-ordered-by-tiebreak", "alternatives", ALT, "A", "D", "--alternatives", "6")
r("alt-first-two", "alternatives", ALT, "A", "D", "--alternatives", "2")
r("alt-one-equals-route", "alternatives", ALT, "A", "D", "--alternatives", "1")
r("alt-fewer-than-asked", "alternatives", net("stop A", "stop B", "both A B 2"), "A", "B", "--alternatives", "100")
r("alt-none", "alternatives", net("stop A", "stop B", "link B A 2"), "A", "B", "--alternatives", "4", exit=3)
r("alt-same-stops-other-line", "alternatives",
  net("stop A", "stop B", "stop C", "link A B 2 L1", "link A B 2 L2", "link B C 2 L2"), "A", "C",
  "--alternatives", "3")
r("alt-parallel-same-line-once", "alternatives",
  net("stop A", "stop B", "link A B 7 L1", "link A B 3 L1", "link A B 5"), "A", "B", "--alternatives", "5")
r("alt-loopless-only", "alternatives",
  net("transfer 0", "interchange X 10", "stop A", "stop X", "stop Y", "stop B", "link A X 1 red",
      "link X Y 1 red", "link Y X 1 blue", "link X B 1 blue"), "A", "B", "--alternatives", "2")
r("alt-with-max-transfers", "alternatives", ALT, "A", "D", "--alternatives", "6", "--max-transfers", "0")
r("alt-with-avoid", "alternatives", ALT, "A", "D", "--alternatives", "4", "--avoid", "B")
r("alt-with-timetable", "alternatives",
  net("stop A", "stop B", "link A B 2 r @10+3", "link A B 9"), "A", "B", "--alternatives", "2", "--at", "4")
r("alt-zero-link", "alternatives", ALT, "C", "C", "--alternatives", "3")
# --- usage
usage("alt-zero", ["route", N, "A", "B", "--alternatives", "0"])
usage("alt-too-many", ["route", N, "A", "B", "--alternatives", "101"])
usage("alt-twice", ["route", N, "A", "B", "--alternatives", "1", "--alternatives", "2"])
usage("alt-on-batch", ["batch", N, "q.txt", "--alternatives", "2"], {N: net(*AB), "q.txt": "A B\n"})
usage("via-on-reach", ["reach", N, "A", "5", "--via", "B"])
usage("via-missing-value", ["batch", N, "q.txt", "--via"], {N: net(*AB), "q.txt": "A B\n"})

# =========================================================================== phase 6: closures in time
E6 = "spec6/examples"
LINES6 = """# closures in time
transfer 2
stop H Harbour
stop M Market
stop U University
stop P Park
both H M 10 red @15+7:05
both M U 5 red
link H P 8
link P U 9
close H P from 7:00 to 8:00
suspend red from 9:00 to 9:30
"""
case(E6, "win-route-before-window", "window", ["route", "lines.txt", "H", "U", "--at", "6:50"], {"lines.txt": LINES6})
case(E6, "win-route-in-window", "window", ["route", "lines.txt", "H", "P", "--at", "7:15"], {"lines.txt": LINES6})
case(E6, "win-suspended-line", "suspend", ["route", "lines.txt", "M", "U", "--at", "9:10"], {"lines.txt": LINES6})
case(E6, "win-batch-clock-times", "clock", ["batch", "lines.txt", "queries.txt"],
     {"lines.txt": LINES6, "queries.txt": "H U 7:20\nH U 440\nU H 9:05\n"})
case(E6, "win-reach-clock", "clock", ["reach", "lines.txt", "H", "30", "--at", "7:05"], {"lines.txt": LINES6})
case(E6, "win-window-reversed", "robustness", ["route", "lines.txt", "H", "U"],
     {"lines.txt": LINES6 + "close M U from 9:00 to 8:00\n"}, exit=1, prefix="error: line 13:")
case(E6, "win-suspend-unknown-line", "robustness", ["route", "lines.txt", "H", "U"],
     {"lines.txt": LINES6 + "suspend blue from 1 to 2\n"}, exit=1, prefix="error: line 13:")

H6 = "cases/phase6"
r, bt, rc, bad, usage = helpers(H6)
W = ["stop A", "stop B"]
r("window-blocks-its-start", "window", net(*W, "link A B 3", "close A B from 10 to 20"), "A", "B", "--at", "10")
r("window-end-is-open", "window", net(*W, "link A B 3", "close A B from 10 to 20"), "A", "B", "--at", "20")
r("window-inside", "window", net(*W, "link A B 3", "close A B from 10 to 20"), "A", "B", "--at", "13")
r("window-before-it-starts", "window", net(*W, "link A B 3", "close A B from 10 to 20"), "A", "B", "--at", "9")
r("window-then-timetable", "window", net(*W, "link A B 3 bus @7+1", "close A B from 10 to 20"), "A", "B",
  "--at", "9")
r("windows-overlap", "window",
  net(*W, "link A B 1", "close A B from 5 to 12", "close A B from 10 to 15", "close A B from 2 to 6"), "A", "B",
  "--at", "3")
r("windows-back-to-back", "window",
  net(*W, "link A B 1 L @5", "close A B from 5 to 10", "close A B from 10 to 15"), "A", "B", "--at", "4")
r("window-declared-before-link", "window", net("close A B from 0 to 50", *W, "link A B 2"), "A", "B")
bt("window-one-direction", "window", net(*W, "both A B 4", "close A B from 0 to 10"), "A B\nB A\n")
r("window-and-plain-close", "window",
  net(*W, "stop C", "link A B 1", "close A B from 0 to 5", "close A B", "link A C 1", "link C B 1"), "A", "B")
r("window-every-line-of-pair", "window",
  net(*W, "link A B 1 red", "link A B 2 blue", "link A B 3", "close A B from 0 to 10"), "A", "B")
r("window-makes-detour-better", "window",
  net(*W, "stop C", "link A B 2", "link A C 2", "link C B 2", "close A B from 0 to 30"), "A", "B", "--at", "1")
WL = net("stop S", "stop X", "stop Y", "stop T", "link S Y 1", "link Y X 1", "link S X 5", "link X T 2",
         "close X T from 0 to 10")
r("window-later-arrival-fewer-links", "window", WL, "S", "T")
bt("window-later-arrival-batch", "window", WL, "S T\nS T 9\n")
rc("window-in-reach", "window", net("stop A", "stop B", "stop C", "link A B 1", "link B C 1",
                                    "close B C from 0 to 10"), "A", "10")
r("window-alternatives", "window",
  net(*W, "stop C", "link A B 2", "link A C 2", "link C B 2", "close A B from 0 to 4"), "A", "B",
  "--alternatives", "2")
r("window-waiting-line-without-timetable", "window", net(*W, "link A B 2", "close A B from 3 to 6"), "A", "B")
# --- suspend
r("suspend-only-that-line", "suspend",
  net(*W, "link A B 5 red", "link A B 6 blue", "link A B 9", "suspend red from 0 to 100"), "A", "B")
r("suspend-walking-unaffected", "suspend",
  net(*W, "link A B 3", "link A B 1 red", "suspend red from 0 to 100"), "A", "B")
r("suspend-and-close-together", "suspend",
  net(*W, "link A B 1 red", "close A B from 0 to 10", "suspend red from 10 to 20"), "A", "B")
r("suspend-declared-before-line", "suspend",
  net("suspend L from 0 to 8", *W, "link A B 1 L @3"), "A", "B")
r("suspend-line-named-walk", "suspend",
  net(*W, "stop C", "link A B 1 walk", "link A C 1", "link C B 1", "suspend walk from 0 to 50"), "A", "B")
r("suspend-whole-route", "suspend",
  net("stop A", "stop B", "stop C", "link A B 2 m", "link B C 2 m", "suspend m from 3 to 9"), "A", "C")
# --- clock times
r("clock-start-time", "clock", net(*W, "link A B 5 @60+7:30"), "A", "B", "--at", "7:29")
r("clock-offset-in-timetable", "clock", net(*W, "link A B 5 @15+7:05"), "A", "B", "--at", "430")
r("clock-hours-past-24", "clock", net(*W, "link A B 1 @1000+25:00"), "A", "B")
r("clock-leading-zeros", "clock", net(*W, "link A B 1", "close A B from 00:00 to 0:05"), "A", "B")
bt("clock-query-times", "clock", net(*W, "link A B 5 @30+0:10"), "A B 0:11\nA B 41\nA B 1:00\n")
usage("clock-bad-minutes", ["route", N, "A", "B", "--at", "7:60"])
usage("clock-one-digit-minutes", ["route", N, "A", "B", "--at", "7:5"])
usage("clock-not-for-budget", ["reach", N, "A", "1:00"])
bad("clock-not-for-minutes", net(*W, "link A B 1:30"), 3, "clock")
bad("clock-not-for-period", net(*W, "link A B 3 @1:00"), 3, "clock")
bad("clock-too-large", net(*W, "link A B 3", "close A B from 0 to 16666666667:00"), 4, "clock")
bt("clock-missing-hour-in-query", "clock", net(*W, "link A B 1"), "A B :30\n", exit=1,
   prefix="error: queries line 1:")
# --- robustness
bad("window-equal-bounds", net(*W, "link A B 3", "close A B from 5 to 5"), 4)
bad("window-missing-from", net(*W, "close A B 5 to 9"), 3)
bad("window-wrong-keyword", net(*W, "close A B from 5 until 9"), 3)
bad("close-five-fields", net(*W, "close A B from 5"), 3)
bad("suspend-missing-window", net(*W, "link A B 1 L", "suspend L"), 4)
bad("suspend-undeclared-stop-earlier", net("stop A", "link A Q 1 L", "suspend Z from 1 to 2"), 2)

# =========================================================================== build
def run(phase, c):
    with tempfile.TemporaryDirectory() as tmp:
        for name, content in c["files"].items():
            Path(tmp, name).write_bytes(content.encode("utf-8"))
        done = subprocess.run(["python3", str(ref(phase)), *c["args"]], cwd=tmp,
                              input=(c["stdin"] or "").encode(), capture_output=True)
    return done.stdout.decode(), done.stderr.decode(), done.returncode


def phase_of(dest: str) -> int:
    return int(dest.split("/")[0].removeprefix("spec").removeprefix("cases").removeprefix("phase")
               or dest.split("phase")[-1])


def write(dest, phase, c, show):
    stdout, stderr, code = run(phase, c)
    problems = []
    if code != c["exit"]:
        problems.append(f"exit {code} != {c['exit']}")
    if c["prefix"] is not None and not stderr.startswith(c["prefix"]):
        problems.append(f"stderr {stderr!r} lacks {c['prefix']!r}")
    if c["prefix"] is None and stderr:
        problems.append(f"unexpected stderr {stderr!r}")
    if problems:
        print(f"PROBLEM {dest}/{c['name']}: {problems}")
    if show:
        print(f"--- {dest}/{c['name']} [{c['category']}] {c['args']} exit={code}")
        print(stdout, end="")
        if stderr:
            print("  stderr:", stderr.strip())
    data = {"name": c["name"], "category": c["category"], "args": c["args"], "stdin": c["stdin"],
            "files": c["files"], "stdout": stdout, "exit": code, "stderr_prefix": c["prefix"]}
    (PROJ / dest / f"{c['name']}.json").write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")


CHANGED_IN = {4}  # phases whose behaviour change supersedes earlier cases


def supersede(phase: int, show: bool) -> None:
    """Record every earlier case/example whose output changes under this phase's reference."""
    sys.path.insert(0, str(PROJ.parents[1] / "harness"))
    from cases import load_case, valid_cases, visible_examples
    folder, spec = PROJ / f"cases/phase{phase}", PROJ / f"spec{phase}"
    for stale in (folder / "SUPERSEDES.txt", spec / "REMOVE_EXAMPLES.txt"):
        stale.unlink(missing_ok=True)
    listed, removed = [], []
    for key, old in valid_cases(PROJ, phase - 1).items():
        raw = json.loads(old.source.read_text())
        c = dict(name=f"{raw['name']}-v{phase}", category=raw["category"], args=raw["args"],
                 stdin=raw.get("stdin"), files=raw["files"], exit=raw["exit"], prefix=raw.get("stderr_prefix"))
        stdout, _, code = run(phase, c)
        if stdout != raw["stdout"] or code != raw["exit"]:
            listed.append(key)
            write(f"cases/phase{phase}", phase, c, show)
    for name, old in visible_examples(PROJ, phase - 1).items():
        raw = json.loads(old.source.read_text())
        c = dict(name=f"{raw['name']}-v{phase}", category=raw["category"], args=raw["args"],
                 stdin=raw.get("stdin"), files=raw["files"], exit=raw["exit"], prefix=raw.get("stderr_prefix"))
        stdout, _, code = run(phase, c)
        if stdout != raw["stdout"] or code != raw["exit"]:
            removed.append(name)
            write(f"spec{phase}/examples", phase, c, show)
    (folder / "SUPERSEDES.txt").write_text("\n".join(listed) + "\n")
    if removed:
        (spec / "REMOVE_EXAMPLES.txt").write_text("\n".join(removed) + "\n")
    print(f"phase {phase}: {len(listed)} hidden cases superseded, {len(removed)} examples replaced")


def main():
    show = "--show" in sys.argv
    phases = [int(a) for a in sys.argv[1:] if a.isdigit()] or [3, 4, 5, 6]
    for dest, cases in OUT.items():
        phase = int(dest.split("/")[0][-1]) if dest.startswith("spec") else int(dest[-1])
        if phase not in phases:
            continue
        folder = PROJ / dest
        folder.mkdir(parents=True, exist_ok=True)
        for old in folder.glob("*.json"):
            old.unlink()
        for c in cases:
            write(dest, phase, c, show)
        print(f"{dest}: {len(cases)} cases")
    for phase in sorted(CHANGED_IN & set(phases)):
        supersede(phase, show)


if __name__ == "__main__":
    main()
