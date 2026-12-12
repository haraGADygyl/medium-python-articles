"""Build transit examples and hidden cases: inputs here, outputs from the references."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

PROJ = Path("/home/manushev/GitHub/python/medium-python-articles/markdown/agent-lab/assets/003/lab/projects/transit")
REF = {1: PROJ / "reference/phase1/main.py", 2: PROJ / "reference/phase2/main.py"}

DEMO = """# demo network
stop S Central Square
stop A
stop B
stop T Town Hall
both S A 5
link A T 20
link S B 10
link B T 15
"""

OUT: dict[str, list[dict]] = {}


def case(dest, name, category, args, files, exit=0, prefix=None, stdin=None):
    OUT.setdefault(dest, []).append(dict(name=name, category=category, args=args, stdin=stdin,
                                         files=files, exit=exit, prefix=prefix))


def net(*lines: str) -> str:
    return "\n".join(lines) + "\n"


# =========================================================================== phase 1 examples
E1 = "spec/examples"
case(E1, "route-basic", "route", ["route", "network.txt", "S", "T"], {"network.txt": DEMO})
case(E1, "route-same-stop", "same-stop", ["route", "network.txt", "B", "B"], {"network.txt": DEMO})
case(E1, "route-no-route", "unreachable", ["route", "network.txt", "T", "S"], {"network.txt": DEMO}, exit=3)
case(E1, "route-avoid", "avoid", ["route", "network.txt", "S", "T", "--avoid", "A"], {"network.txt": DEMO})
case(E1, "reach-basic", "reach", ["reach", "network.txt", "S", "24"], {"network.txt": DEMO})
case(E1, "batch-basic", "batch", ["batch", "network.txt", "queries.txt"],
     {"network.txt": DEMO, "queries.txt": "S T\nT S\nA A\n"})
case(E1, "close-and-comments", "close", ["route", "routes.txt", "north", "south"],
     {"routes.txt": net("# the ferry is out of service", "stop north North Pier", "stop south",
                        "stop mid  Mid   Bay", "", "link north south 30", "\tlink north mid 12  ",
                        "link mid south 25", "close north south")})
case(E1, "error-undeclared-stop", "declaration", ["route", "network.txt", "S", "T"],
     {"network.txt": net("stop S", "stop T", "link S T 4", "link T X 2")}, exit=1, prefix="error: line 4:")
case(E1, "usage-missing-argument", "usage", ["route", "network.txt", "S"], {"network.txt": DEMO},
     exit=2, prefix="usage: ")
case(E1, "unknown-stop-argument", "usage", ["route", "network.txt", "S", "Q"], {"network.txt": DEMO},
     exit=2, prefix="error: unknown stop ")
case(E1, "batch-errors-in-queries", "batch", ["batch", "network.txt", "queries.txt"],
     {"network.txt": DEMO, "queries.txt": "# morning\nS T\nS Q\n"}, exit=1, prefix="error: queries line 3:")

# =========================================================================== phase 1 hidden
H1 = "cases/phase1"
N = "network.txt"


def r(name, cat, text, a, b, *extra, exit=0, prefix=None):
    case(H1, name, cat, ["route", N, a, b, *extra], {N: text}, exit=exit, prefix=prefix)


def bt(name, cat, text, queries, *extra, exit=0, prefix=None):
    case(H1, name, cat, ["batch", N, "q.txt", *extra], {N: text, "q.txt": queries}, exit=exit, prefix=prefix)


def rc(name, cat, text, a, budget, exit=0, prefix=None):
    case(H1, name, cat, ["reach", N, a, budget], {N: text}, exit=exit, prefix=prefix)


def bad(name, text, line, cat="robustness"):
    r(name, cat, text, "A", "B", exit=1, prefix=f"error: line {line}:")


AB = ["stop A", "stop B"]

# --- tie-break
r("tiebreak-fewer-links", "tiebreak",
  net("stop S", "stop A", "stop B", "stop C", "stop T", "link S A 2", "link A B 2", "link B T 2",
      "link S C 3", "link C T 3"), "S", "T")
r("tiebreak-forward-not-backward", "tiebreak",
  net("stop S", "stop a", "stop b", "stop y", "stop z", "stop T", "link S b 1", "link b y 1",
      "link y T 1", "link S a 1", "link a z 1", "link z T 1"), "S", "T")
r("tiebreak-ascii-case", "tiebreak",
  net("stop S", "stop a", "stop B", "stop T", "link S a 1", "link a T 1", "link S B 1", "link B T 1"),
  "S", "T")
r("tiebreak-digits-are-characters", "tiebreak",
  net("stop S", "stop S9", "stop S10", "stop T", "link S S9 4", "link S9 T 4", "link S S10 4",
      "link S10 T 4"), "S", "T")
r("tiebreak-prefix-id", "tiebreak",
  net("stop S", "stop AB", "stop A", "stop T", "link S AB 2", "link AB T 2", "link S A 2",
      "link A T 2"), "S", "T")
r("tiebreak-deep-difference", "tiebreak",
  net("stop S", "stop c", "stop d", "stop e", "stop y", "stop z", "stop T", "link S c 1",
      "link c e 1", "link e y 1", "link y T 1", "link c d 1", "link d z 1", "link z T 1"), "S", "T")
r("tiebreak-minutes-before-links", "tiebreak",
  net("stop S", "stop A", "stop B", "stop C", "stop T", "link S T 5", "link S A 1", "link A B 1",
      "link B C 1", "link C T 1"), "S", "T")
r("tiebreak-late-lexical-winner", "tiebreak",
  net("stop S", "stop a", "stop b", "stop T", "link S a 9", "link a T 1", "link S b 1", "link b T 9"),
  "S", "T")
r("tiebreak-three-way", "tiebreak",
  net("stop S", "stop m", "stop k", "stop p", "stop T", "both S m 3", "both m T 3", "both S p 1",
      "both p T 5", "both S k 5", "both k T 1"), "S", "T")
bt("tiebreak-batch-fewest-links", "tiebreak",
   net("stop S", "stop A", "stop B", "stop C", "stop T", "link S A 1", "link A B 1", "link B T 1",
       "link S C 2", "link C T 1", "link T S 3"), "S T\nT C\n")

# --- parallel links
r("parallel-faster-later", "parallel", net("stop A", "stop B", "link A B 10", "link A B 3"), "A", "B")
r("parallel-faster-first", "parallel", net("stop A", "stop B", "link A B 3", "link A B 10", "link A B 7"),
  "A", "B")
bt("parallel-both-and-link", "parallel", net("stop A", "stop B", "both A B 8", "link A B 2"), "A B\nB A\n")
r("parallel-changes-route", "parallel",
  net("stop S", "stop M", "stop N", "stop T", "link S M 1", "link M T 9", "link S N 3", "link N T 3",
      "link M T 2"), "S", "T")

# --- close
r("close-before-link", "close",
  net("stop A", "stop B", "stop C", "close A B", "link A B 1", "link A C 2", "link C B 2"), "A", "B")
bt("close-one-direction", "close", net("stop A", "stop B", "both A B 5", "close A B"), "A B\nB A\n")
r("close-all-parallel", "close",
  net("stop A", "stop B", "stop C", "link A B 1", "link A B 2", "close A B", "link A B 3",
      "link A C 5", "link C B 5"), "A", "B")
r("close-leaves-no-route", "close", net("stop A", "stop B", "close A B", "both A B 4"), "A", "B", exit=3)
r("close-without-links", "close", net("stop A", "stop B", "close B A", "link A B 6"), "A", "B")
rc("close-in-reach", "close",
   net("stop A", "stop B", "stop C", "close A C", "link A B 2", "link B C 2", "link A C 1"), "A", "10")
bad("close-undeclared-stop", net("stop A", "stop B", "link A B 1", "close A Z"), 4, "declaration")

# --- same stop
r("same-stop-zero-links", "same-stop", net("stop A Alpha", "stop B", "both A B 3"), "A", "A")
r("same-stop-no-links", "same-stop", net("stop A", "stop B", "stop X"), "X", "X")
r("same-stop-avoided", "same-stop", net("stop A", "stop B", "both A B 3"), "B", "B", "--avoid", "B")

# --- unreachable
r("unreachable-isolated", "unreachable", net("stop A", "stop B", "stop Z", "both A B 1"), "A", "Z", exit=3)
rc("unreachable-not-in-reach", "unreachable",
   net("stop A", "stop B", "stop C", "stop D", "link A B 1", "link C A 1", "link D C 1"), "A", "100")
bt("unreachable-in-batch", "unreachable",
   net("stop A", "stop B", "stop C", "link A B 1", "link B C 1"), "A C\nC A\nB C\nC B\n")

# --- reach
REACH = net("stop A Start", "stop B", "stop C", "stop D", "link A B 3", "link B C 4", "link A D 7",
            "link C D 1", "link D A 1")
rc("reach-inclusive-budget", "reach", REACH, "A", "7")
rc("reach-budget-zero", "reach", REACH, "A", "0")
rc("reach-ties-by-id", "reach",
   net("stop o", "stop b", "stop B", "stop A2", "stop A10", "link o b 5", "link o B 5", "link o A2 5",
       "link o A10 5", "link b B 1"), "o", "5")
rc("reach-names-joined", "reach",
   net("stop A   Old\t\tTown   Gate  ", "stop B Pier #4", "stop C Køge Nord", "link A B 2", "link A C 2"),
   "A", "9")
rc("reach-cheaper-later", "reach",
   net("stop A", "stop B", "stop C", "stop D", "link A B 10", "link A C 1", "link C D 1", "link D B 1"),
   "A", "10")

# --- avoid
AV = net("stop S", "stop A", "stop B", "stop C", "stop T", "link S A 1", "link A T 1", "link S B 2",
         "link B T 2", "link S C 1", "link C B 1", "link B A 9")
r("avoid-detour", "avoid", AV, "S", "T", "--avoid", "A")
r("avoid-multiple", "avoid", AV, "S", "T", "--avoid", "A", "--avoid", "B", exit=3)
r("avoid-from-ignored", "avoid", AV, "S", "T", "--avoid", "S")
r("avoid-to-ignored", "avoid", AV, "S", "T", "--avoid", "T")
case(H1, "avoid-before-positionals", "avoid", ["route", "--avoid", "A", N, "S", "T"], {N: AV})
bt("avoid-batch", "avoid", AV, "S T\nC T\nA T\nS A\n", "--avoid", "A")
r("avoid-unknown-stop", "avoid", AV, "S", "T", "--avoid", "Q", exit=2, prefix="error: unknown stop ")

# --- 64-bit totals
bt("bigint-over-2-32", "bigint",
   net("stop P", "stop Q", "stop R", "stop S", "stop U", "stop V", "both P Q 1000000000000",
       "both Q R 1000000000000", "both R S 1000000000000", "both S U 1000000000000",
       "both U V 999999999999"), "P V\nV P\nP S\n")
r("bigint-no-wraparound", "bigint",
  net("stop S", "stop A", "stop B", "stop T", "link S A 2147483648", "link A T 2147483652",
      "link S B 5", "link B T 5"), "S", "T")
rc("bigint-reach-boundary", "bigint",
   net("stop A", "stop B", "stop C", "stop D", "link A B 4294967295", "link B C 1", "link B D 2"),
   "A", "4294967296")
rc("bigint-reach-max-budget", "bigint",
   net("stop A", "stop B", "stop C", "link A B 1000000000000", "link B C 1000000000000"),
   "A", "9223372036854775807")

# --- file format
r("crlf-network", "format", "stop A\r\nstop B Bee\r\nlink A B 4\r\n", "A", "B")
r("tabs-and-padding", "format", "  stop\tA \n\tstop  B\t\t\n   link\t A\tB   6 \t\n", "A", "B")
r("comments-and-blanks", "format", "# header\n\n   # indented comment\nstop A\n\t\nstop B\n#link A B 1\nlink A B 2\n",
  "A", "B")
r("no-final-newline", "format", "stop A\nstop B\nlink A B 3", "A", "B")
r("leading-zero-minutes", "format", net(*AB, "link A B 007"), "A", "B")
rc("line-separator-in-name", "format", net("stop A Old Town", "stop B", "link A B 1"), "A", "1")
bt("crlf-queries", "format", net(*AB, "both A B 2"), "# q\r\nA B\r\n\r\n  B\tA \r\n")
bad("nbsp-is-not-whitespace", net("stop A", "stop B", "stop B", "link A B 1"), 2, "format")

# --- declarations
r("stop-declared-after-use", "declaration", net("link A B 5", "stop B", "close B A", "stop A"), "A", "B")
bad("duplicate-stop", net("stop A", "stop B", "stop A Again", "link A B 1"), 3, "declaration")
bad("earliest-error-undeclared", net("stop A", "stop B", "link A Q 1", "link A B x"), 3, "declaration")
bad("earliest-error-syntax", net("stop A", "lnk A B 1", "stop B", "stop B", "link A Q 1"), 2, "declaration")
r("ids-case-sensitive", "declaration", net("stop a", "stop A", "stop B", "link a B 1", "link A B 2"),
  "A", "B")

# --- robustness
bad("minutes-zero", net(*AB, "link A B 0"), 3)
bad("minutes-plus-sign", net(*AB, "link A B +4"), 3)
bad("minutes-underscore", net(*AB, "link A B 1_000"), 3)
bad("minutes-fullwidth-digit", net(*AB, "link A B ５"), 3)
bad("minutes-too-large", net(*AB, "link A B 1000000000001"), 3)
bad("minutes-huge-number", net(*AB, "link A B 123456789012345678901234567890"), 3)
bad("id-non-ascii", net("stop A", "stop B", "stop Café", "link A B 1"), 3)
bad("unknown-directive", net("stop A", "stop B", "Link A B 1"), 3)
bad("link-too-many-fields", net("stop A", "stop B", "link A B 1 x y"), 3)
bad("stop-without-id", net("stop A", "stop", "stop B"), 2)
bad("self-link", net("stop A", "stop B", "both B B 2"), 3)
case(H1, "missing-network-file", "robustness", ["route", "nowhere.txt", "A", "B"], {}, exit=1, prefix="error: ")
r("empty-network", "robustness", "", "A", "B", exit=2, prefix="error: unknown stop ")
bt("queries-wrong-fields", "robustness", net(*AB, "link A B 1"), "A B\nA\nA B C\n", exit=1,
   prefix="error: queries line 2:")
bt("queries-unknown-stop", "robustness", net(*AB, "link A B 1"), "A B\n\nB b\n", exit=1,
   prefix="error: queries line 3:")

# --- usage
case(H1, "usage-no-arguments", "usage", [], {}, exit=2, prefix="usage: ")
case(H1, "usage-unknown-command", "usage", ["path", N, "A", "B"], {N: net(*AB)}, exit=2, prefix="usage: ")
case(H1, "usage-avoid-without-value", "usage", ["route", N, "A", "B", "--avoid"], {N: net(*AB)},
     exit=2, prefix="usage: ")
case(H1, "usage-reach-with-avoid", "usage", ["reach", N, "A", "5", "--avoid", "B"], {N: net(*AB)},
     exit=2, prefix="usage: ")
case(H1, "usage-reach-negative-budget", "usage", ["reach", N, "A", "-1"], {N: net(*AB)}, exit=2,
     prefix="usage: ")
case(H1, "usage-reach-budget-overflow", "usage", ["reach", N, "A", "9223372036854775808"], {N: net(*AB)},
     exit=2, prefix="usage: ")
case(H1, "usage-checked-before-file", "usage", ["reach", "nowhere.txt", "A", "ten"], {}, exit=2,
     prefix="usage: ")


# =========================================================================== phase 2 examples
E2 = "spec2/examples"
LINES = """# lines and transfers
transfer 4
stop H Harbour
stop M Market
stop U University
stop P Park
stop Z Zoo
both H M 6 red
both M U 5 red
both M P 3 blue
both P U 3 blue
link H P 12
link U Z 2
"""
case(E2, "lines-route-segments", "segments", ["route", "lines.txt", "H", "Z"], {"lines.txt": LINES})
case(E2, "lines-route-one-line", "segments", ["route", "lines.txt", "H", "U"], {"lines.txt": LINES})
case(E2, "lines-route-walking-only", "segments", ["route", "lines.txt", "H", "P"], {"lines.txt": LINES})
case(E2, "lines-route-transfer", "transfer", ["route", "lines.txt", "P", "H"], {"lines.txt": LINES})
case(E2, "lines-reach", "transfer", ["reach", "lines.txt", "H", "16"], {"lines.txt": LINES})
case(E2, "lines-batch", "transfer", ["batch", "lines.txt", "queries.txt"],
     {"lines.txt": LINES, "queries.txt": "H Z\nZ H\nP H\nU U\n"})
case(E2, "lines-transfer-twice", "robustness", ["route", "lines.txt", "H", "Z"],
     {"lines.txt": LINES + "transfer 5\n"}, exit=1, prefix="error: line 14:")

# =========================================================================== phase 2 hidden
H2 = "cases/phase2"


def r2(name, cat, text, a, b, *extra, exit=0, prefix=None):
    case(H2, name, cat, ["route", N, a, b, *extra], {N: text}, exit=exit, prefix=prefix)


def bt2(name, cat, text, queries, *extra, exit=0, prefix=None):
    case(H2, name, cat, ["batch", N, "q.txt", *extra], {N: text, "q.txt": queries}, exit=exit, prefix=prefix)


def rc2(name, cat, text, a, budget):
    case(H2, name, cat, ["reach", N, a, budget], {N: text})


def bad2(name, text, line, cat="robustness"):
    r2(name, cat, text, "A", "B", exit=1, prefix=f"error: line {line}:")


# --- the state includes the arriving line
STATE = net("transfer 10", "stop A", "stop X", "stop B", "stop C", "link A X 1 red", "link A X 5 blue",
            "link X B 1 blue", "link X C 1 red")
r2("state-arrival-line-matters", "line-state", STATE, "A", "B")
rc2("state-reach", "line-state", STATE, "A", "20")
bt2("state-batch", "line-state", STATE, "A B\nA C\nA X\n")
r2("state-longer-chain", "line-state",
   net("transfer 7", "stop S", "stop P", "stop Q", "stop T", "both S P 2 g", "both S P 4 y", "both P Q 3 y",
       "both Q T 3 y", "both P Q 1 g", "both Q T 9 g"), "S", "T")

# --- transfer penalties
r2("transfer-two-changes", "transfer",
   net("transfer 3", "stop A", "stop B", "stop C", "stop D", "link A B 1 red", "link B C 1 blue",
       "link C D 1 red"), "A", "D")
r2("transfer-none-at-start", "transfer", net("transfer 50", "stop A", "stop B", "link A B 7 L1"), "A", "B")
r2("transfer-walk-to-line", "transfer",
   net("transfer 6", "stop A", "stop B", "stop C", "link A B 2", "link B C 2 L1"), "A", "C")
r2("transfer-walk-walk-free", "transfer",
   net("transfer 6", "stop A", "stop B", "stop C", "stop D", "link A B 2", "link B C 2", "link C D 2 L1"),
   "A", "D")
r2("transfer-declared-last", "transfer",
   net("stop A", "stop B", "stop C", "link A B 1 L1", "link B C 1 L2", "link A C 4 L3", "transfer 3"), "A", "C")
r2("transfer-zero-explicit", "transfer",
   net("transfer 0", "stop A", "stop B", "stop C", "link A B 1 L1", "link B C 1 L2"), "A", "C")
r2("transfer-default-zero", "transfer",
   net("stop A", "stop B", "stop C", "link A B 1 L1", "link B C 1 L2", "link A C 3 L1"), "A", "C")
r2("transfer-makes-walking-better", "transfer",
   net("transfer 20", "stop A", "stop B", "stop C", "stop D", "link A B 1 L1", "link B C 1 L2",
       "link C D 1 L1", "link A D 22"), "A", "D")
bt2("transfer-in-batch-links", "transfer",
    net("transfer 5", "stop A", "stop B", "stop C", "stop D", "link A B 1 x", "link B D 1 y",
        "link A C 3 x", "link C D 3 x"), "A D\nD A\n")

# --- segments output
r2("segments-walking-only-plain", "segments",
   net("transfer 2", "stop A", "stop B", "stop C", "link A B 1", "link B C 1", "link A C 5 L1"), "A", "C")
r2("segments-zero-link-plain", "segments", net("transfer 2", "stop A", "stop B", "both A B 1 L1"), "B", "B")
r2("segments-line-named-walk", "segments",
   net("transfer 4", "stop A", "stop B", "stop C", "link A B 1", "link B C 1 walk"), "A", "C")
r2("segments-only-line-named-walk", "segments",
   net("stop A", "stop B", "stop C", "link A B 1 walk", "link B C 1 walk"), "A", "C")
r2("segments-line-returns", "segments",
   net("transfer 1", "stop A", "stop B", "stop C", "stop D", "stop E", "link A B 1 red", "link B C 1 red",
       "link C D 1 blue", "link D E 1 red"), "A", "E")
r2("segments-walk-between-lines", "segments",
   net("transfer 1", "stop A", "stop B", "stop C", "stop D", "link A B 2 N1", "link B C 1", "link C D 2 N2"),
   "A", "D")

# --- tie-break with lines
r2("tiebreak-links-not-transfers", "tiebreak2",
   net("transfer 2", "stop A", "stop B", "stop C", "stop D", "stop E", "link A B 1 red", "link B C 1 blue",
       "link A D 1 red", "link D E 1 red", "link E C 2 red"), "A", "C")
r2("tiebreak-transfers-do-not-decide", "tiebreak2",
   net("stop A", "stop B", "stop C", "stop D", "link A C 1 red", "link C D 1 red", "link A B 1 red",
       "link B D 1 blue"), "A", "D")
r2("tiebreak-walking-label-first", "tiebreak2",
   net("stop A", "stop B", "stop C", "link A B 5 L1", "link A B 5", "link B C 5 L1"), "A", "C")
r2("tiebreak-line-names-ascii", "tiebreak2",
   net("stop A", "stop B", "link A B 5 blue", "link A B 5 L9", "link A B 5 L10"), "A", "B")
r2("tiebreak-label-second-link", "tiebreak2",
   net("stop A", "stop B", "stop C", "link A B 2 m", "link B C 2 z", "link B C 2 k"), "A", "C")
r2("tiebreak-stops-before-labels", "tiebreak2",
   net("stop S", "stop a", "stop b", "stop T", "link S b 1", "link b T 1", "link S a 1 Z", "link a T 1 Z"),
   "S", "T")
r2("tiebreak-equal-after-penalty", "tiebreak2",
   net("transfer 3", "stop S", "stop m", "stop n", "stop T", "link S n 2 x", "link n T 2 y", "link S m 4 x",
       "link m T 3 x"), "S", "T")

# --- close with lines
r2("close-labeled-before", "close2",
   net("stop A", "stop B", "stop C", "close A B", "link A B 1 red", "link A C 2 red", "link C B 2 red"), "A", "B")
bt2("close-labeled-both", "close2",
    net("stop A", "stop B", "both A B 4 L1", "both A B 6", "close B A"), "A B\nB A\n")
r2("close-every-label", "close2",
   net("stop A", "stop B", "stop C", "link A B 1 red", "link A B 2", "link A B 3 blue", "close A B",
       "link A C 9", "link C B 9"), "A", "B")

# --- parallel links with lines
r2("parallel-same-line-fastest", "parallel2",
   net("stop A", "stop B", "link A B 9 L1", "link A B 4 L1", "link A B 6 L1"), "A", "B")
r2("parallel-line-chosen-by-continuation", "parallel2",
   net("transfer 5", "stop A", "stop B", "stop C", "link A B 3 red", "link A B 4 blue", "link B C 1 blue"),
   "A", "C")

# --- 64-bit totals with penalties
r2("bigint-penalties", "bigint2",
   net("transfer 1000000000000", "stop A", "stop B", "stop C", "stop D", "stop E", "link A B 1000000000000 a",
       "link B C 1000000000000 b", "link C D 1000000000000 a", "link D E 1000000000000 b"), "A", "E")
rc2("bigint-reach-penalties", "bigint2",
    net("transfer 2147483647", "stop A", "stop B", "stop C", "link A B 2147483647 a", "link B C 1 b"),
    "A", "4294967295")

# --- avoid with lines
r2("avoid-with-lines", "avoid2",
   net("transfer 2", "stop A", "stop B", "stop C", "stop D", "link A B 1 red", "link B D 1 red",
       "link A C 1 red", "link C D 1 blue"), "A", "D", "--avoid", "B")
r2("line-named-like-stop", "segments",
   net("stop A", "stop B", "stop C", "link A B 2 C", "link B C 2 C"), "A", "C")

# --- robustness
bad2("transfer-twice-earliest", net("transfer 1", "stop A", "stop B", "transfer 1", "link A B 1"), 4)
bad2("transfer-negative", net("stop A", "stop B", "transfer -2"), 3)
bad2("transfer-missing-value", net("stop A", "stop B", "transfer"), 3)
bad2("transfer-extra-field", net("stop A", "stop B", "transfer 2 4"), 3)
bad2("transfer-too-large", net("stop A", "stop B", "transfer 1000000000001"), 3)
bad2("transfer-underscore", net("stop A", "stop B", "transfer 1_0"), 3)
bad2("line-label-invalid", net("stop A", "stop B", "link A B 2 L.1"), 3)
bad2("line-label-non-ascii", net("stop A", "stop B", "both A B 2 Línea"), 3)
bad2("earliest-error-before-transfer", net("transfer 1", "stop A", "link A Q 1 x", "transfer 2", "stop B"), 3)

# =========================================================================== build
def run(phase, c):
    with tempfile.TemporaryDirectory() as tmp:
        for name, content in c["files"].items():
            Path(tmp, name).write_bytes(content.encode("utf-8"))
        done = subprocess.run(["python3", str(REF[phase]), *c["args"]], cwd=tmp,
                              input=(c["stdin"] or "").encode(), capture_output=True)
    return done.stdout.decode(), done.stderr.decode(), done.returncode


def main():
    show = "--show" in sys.argv
    for dest, cases in OUT.items():
        folder = PROJ / dest
        for old in folder.glob("*.json"):
            old.unlink()
        phase = 2 if "phase2" in dest or "spec2" in dest else 1
        for c in cases:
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
            (folder / f"{c['name']}.json").write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
        print(f"{dest}: {len(cases)} cases")


if __name__ == "__main__":
    main()
