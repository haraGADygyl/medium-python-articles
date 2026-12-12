"""Phase 3 (lists): visible examples and hidden cases. Expected values are written by hand."""

from pathlib import Path

from casekit import MIN, Bucket, eol, err

ROOT = Path(__file__).resolve().parents[1]
EX, HID = Bucket(), Bucket()

# ---------------------------------------------------------------- examples
p = 'let xs = [3, "four", [5]]\nprint xs, len(xs), xs[-1][0], push(slice(xs, 0, 1), 6)\nprint xs[3]\n'
EX.bad("readme-lists", "lists", p, "[3, four, [5]] 3 5 [3, 6]\n", err(p, 3, "["))
p = "print [], [1, [2, 3]], len([1, 2, 3]), [1, 2] + [3], [0] * 3\n"
EX.ok("list-basics", "lists", p, "[] [1, [2, 3]] 3 [1, 2, 3] [0, 0, 0]\n")
p = 'let s = "hello"\nprint s[0], s[4], [10, 20, 30][1]\n'
EX.ok("indexing-basics", "indexing", p, "h o 20\n")
p = 'print push([1], [2]), slice("abcdef", 1, 3), slice([1, 2, 3], 1, 99), range(0, 4), range(3, 1)\n'
EX.ok("list-builtins", "builtins", p, "[1, [2]] bc [2, 3] [0, 1, 2, 3] []\n")
p = 'print 1\nprint "abc" + [1]\n'
EX.bad("list-type-error", "type-errors", p, "1\n", err(p, 2, "+"))
p = 'print [1, [2]] == [1, [2]], [1] != [1, 1], [1] == ["1"]\n'
EX.ok("list-equality", "equality", p, "1 1 0\n")

# ---------------------------------------------------------------- hidden: lists
p = "print [[], [[]], [1, [2, [3]]]]\n"
HID.ok("nested-list-display", "lists", p, "[[], [[]], [1, [2, [3]]]]\n")
p = 'print ["a", "b c", ""], ["x\\ty"]\n'
HID.ok("strings-raw-in-lists", "lists", p, "[a, b c, ] [x\ty]\n")
p = "print [1, ghost, 1 / 0]\n"
HID.bad("elements-left-to-right", "lists", p, "", err(p, 1, "ghost"))
p = 'let n = 3\nprint [n, n * n, -n, "n" * n]\n'
HID.ok("element-expressions", "lists", p, "[3, 9, -3, nnn]\n")
p = "let a = [1]\nlet b = push(a, 2)\nlet c = push(a, 3)\nprint a, b, c, a + a, a\n"
HID.ok("lists-are-values", "lists", p, "[1] [1, 2] [1, 3] [1, 1] [1]\n")
p = 'print len(str([1, [2, "ab"]])), str([]) + "!"\n'
HID.ok("str-of-list", "lists", p, "12 []!\n")
# ---------------------------------------------------------------- hidden: indexing
p = "let xs = [10, 20, 30]\nprint xs[0], xs[2], xs[-1], xs[-3]\n"
HID.ok("index-positive-and-negative", "indexing", p, "10 30 30 10\n")
p = "let xs = [10, 20, 30]\nprint xs[1]\nprint xs[3]\n"
HID.bad("index-past-end", "indexing", p, "20\n", err(p, 3, "["))
p = "print [1, 2, 3][-3]\nprint [1, 2, 3][-4]\n"
HID.bad("index-before-start", "indexing", p, "1\n", err(p, 2, "[", 2))
p = "print [][0]\n"
HID.bad("index-empty-list", "indexing", p, "", err(p, 1, "[", 2))
p = 'print "héllo"[1], "😀x"[-2], "abc"[2]\n'
HID.ok("index-string-code-points", "indexing", p, "é 😀 c\n")
p = 'print "ok"\nprint ""[0]\n'
HID.bad("index-empty-string", "indexing", p, "ok\n", err(p, 2, "["))
p = 'print [1, 2]["0"]\n'
HID.bad("index-must-be-integer", "indexing", p, "", err(p, 1, "[", 2))
p = "let n = 5\nprint n[0]\n"
HID.bad("index-an-integer", "indexing", p, "", err(p, 2, "["))
p = "let m = [[1, 2], [3, 4]]\nprint m[1][0], m[-1][-1], m[0]\n"
HID.ok("index-chained", "indexing", p, "3 4 [1, 2]\n")
p = "let xs = [2, 3]\nprint -xs[0], xs[1] ** 2, -xs[0] ** 2, xs[0] * xs[1]\n"
HID.ok("index-binds-tightest", "indexing", p, "-2 9 -4 6\n")
p = "fn pair(x) = [x, x * 10]\nprint pair(4)[1], pair(2)[0] + 1\n"
HID.ok("index-call-result", "indexing", p, "40 3\n")
p = "print nope[1 / 0]\n"
HID.bad("index-target-evaluated-first", "indexing", p, "", err(p, 1, "nope"))
p = f"let m = {MIN}\nprint [1][0]\nprint [1][m]\n"
HID.bad("index-minimum-value", "indexing", p, "1\n", err(p, 3, "[", 2))
p = "print [1, 2][9223372036854775807]\n"
HID.bad("index-maximum-value", "indexing", p, "", err(p, 1, "[", 2))
# ---------------------------------------------------------------- hidden: operators
p = "print [1] + [], [] + [], [1, 2] * 2, 0 * [1], [[0]] * 2\n"
HID.ok("concat-and-repeat", "operators", p, "[1] [] [1, 2, 1, 2] [] [[0], [0]]\n")
p = "print [1] * 1\nprint [1] * -1\n"
HID.bad("negative-list-repeat", "operators", p, "[1]\n", err(p, 2, "*"))
p = "print len([0] * 1000000)\nprint len([0, 0] * 500001)\n"
HID.bad("list-repeat-too-long", "operators", p, "1000000\n", err(p, 2, "*"))
p = "print [] * 9223372036854775807, len([] * 5)\n"
HID.ok("empty-list-huge-repeat", "operators", p, "[] 0\n")
p = "let big = range(0, 600000)\nprint len(big + big)\n"
HID.bad("concat-too-long", "operators", p, "", err(p, 2, "+"))
p = "print [1] + 1\n"
HID.bad("list-plus-integer", "type-errors", p, "", err(p, 1, "+"))
p = "print [1] < [2]\n"
HID.bad("list-ordering", "type-errors", p, "", err(p, 1, "<"))
p = "print 0 - [1]\n"
HID.bad("list-arithmetic", "type-errors", p, "", err(p, 1, "-"))
p = "print 1\nprint not []\n"
HID.bad("list-as-condition", "type-errors", p, "1\n", err(p, 2, "not"))
# ---------------------------------------------------------------- hidden: equality
p = 'print [1, [2, "x"]] == [1, [2, "x"]], [1, 2] == [2, 1], [] == [], [[]] == [], [1] != [1]\n'
HID.ok("deep-equality", "equality", p, "1 0 1 0 0\n")
p = 'print [1] == ["1"], [] == "", [] == 0, [[1]] != [["1"]]\n'
HID.ok("mixed-kind-list-equality", "equality", p, "0 0 0 1\n")
# ---------------------------------------------------------------- hidden: builtins
p = "print len([]), len([[1, 2], 3]), len(range(5, 10))\n"
HID.ok("len-of-lists", "builtins", p, "0 2 5\n")
p = 'print slice("abcdef", -3, -1), slice([1, 2, 3], -2, 3), slice("abc", -10, 10), slice([1, 2, 3], 2, 1)\n'
HID.ok("slice-negative-bounds", "builtins", p, "de [2, 3] abc []\n")
p = f'let m = {MIN}\nprint slice("abc", m, 9223372036854775807), slice("abc", 9223372036854775807, m), len(slice(range(0, 10), -3, m))\n'
HID.ok("slice-extreme-bounds", "builtins", p, "abc  0\n")
p = 'print slice("héllo😀", 1, -1), slice("abc", 0, 0), slice([1], 1, 1)\n'
HID.ok("slice-strings", "builtins", p, "éllo  []\n")
p = "print slice(5, 0, 1)\n"
HID.bad("slice-needs-sequence", "builtins", p, "", err(p, 1, "slice"))
p = 'print push("ab", "c")\n'
HID.bad("push-needs-list", "builtins", p, "", err(p, 1, "push"))
p = "print push([], []), push([[1]], [2])\nprint push([1])\n"
HID.bad("push-nested-and-arity", "builtins", p, "[[]] [[1], [2]]\n", err(p, 2, "push"))
p = "print range(0, 0), range(-3, 0), range(5, 2), len(range(0, 1000000))\n"
HID.ok("range-bounds", "builtins", p, "[] [-3, -2, -1] [] 1000000\n")
p = "print len(range(0, 1000001))\n"
HID.bad("range-too-long", "builtins", p, "", err(p, 1, "range"))
p = (f"let m = {MIN}\nprint range(9223372036854775806, 9223372036854775807)\n"
     "print range(m, 9223372036854775807)\n")
HID.bad("range-extreme", "builtins", p, "[9223372036854775806]\n", err(p, 3, "range"))
p = 'print range(0, "3")\n'
HID.bad("range-needs-integers", "builtins", p, "", err(p, 1, "range"))
p = "print int([1])\n"
HID.bad("int-of-list", "builtins", p, "", err(p, 1, "int("))
p = "print 1\nlet push = 1\n"
HID.bad("new-names-reserved", "syntax", p, "", err(p, 2, "push"))
# ---------------------------------------------------------------- hidden: syntax and robustness
p = "print [1, 2\n"
HID.bad("unclosed-list", "syntax", p, "", eol(p, 1))
p = "print [1, 2,]\n"
HID.bad("trailing-comma-in-list", "syntax", p, "", err(p, 1, "]"))
p = "print [1][]\n"
HID.bad("empty-index", "syntax", p, "", err(p, 1, "]", 2))
p = "print 1]\n"
HID.bad("stray-bracket", "robustness", p, "", err(p, 1, "]"))
p = "print [1 2]\n"
HID.bad("missing-comma", "robustness", p, "", err(p, 1, "2"))
p = "print " + "[" * 1000 + "]" * 1000 + "\n"
HID.ok("deep-nested-list", "robustness", p, "[" * 1000 + "]" * 1000 + "\n")

DROP = {"index-maximum-value", "index-empty-string", "list-arithmetic", "int-of-list",
        "stray-bracket", "len-of-lists"}
HID.cases = [c for c in HID.cases if c["name"] not in DROP]

if __name__ == "__main__":
    EX.write(ROOT / "spec3" / "examples")
    HID.write(ROOT / "cases" / "phase3")
    print(f"phase3: {len(EX.cases)} examples, {len(HID.cases)} hidden")
