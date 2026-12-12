"""Write ember's visible examples and hidden cases. Expected values are written by hand."""

import json
import shutil
import sys
from pathlib import Path

ROOT = Path(sys.argv[1])
MIN = "-9223372036854775807 - 1"


def col(line: str, needle: str, nth: int = 1) -> int:
    """1-based column (code points) of the nth occurrence of needle in line."""
    start = -1
    for _ in range(nth):
        start = line.index(needle, start + 1)
    return start + 1


def err(program: str, line_no: int, needle: str | None = None, nth: int = 1,
        column: int | None = None) -> str:
    line = program.split("\n")[line_no - 1].rstrip("\r")
    c = column if column is not None else col(line, needle, nth)  # type: ignore[arg-type]
    return f"error: {line_no}:{c}:"


def eol(program: str, line_no: int) -> str:
    line = program.split("\n")[line_no - 1].rstrip("\r")
    return f"error: {line_no}:{len(line) + 1}:"


BUCKETS: dict[str, list[dict]] = {}


def add(bucket: str, name: str, category: str, program: str | None, stdout: str = "",
        exit: int = 0, stderr: str | None = None, args: list[str] | None = None,
        files: dict[str, str] | None = None) -> None:
    if files is None:
        files = {} if program is None else {"prog.em": program}
    case = {"name": name, "category": category,
            "args": args if args is not None else ["prog.em"], "stdin": None,
            "files": files, "stdout": stdout, "exit": exit, "stderr_prefix": stderr}
    if stderr is not None and exit == 0:
        raise SystemExit(f"{name}: stderr expected but exit 0")
    BUCKETS.setdefault(bucket, []).append(case)


def ok(bucket: str, name: str, category: str, program: str, stdout: str) -> None:
    add(bucket, name, category, program, stdout)


def bad(bucket: str, name: str, category: str, program: str, stdout: str, where: str) -> None:
    add(bucket, name, category, program, stdout, 1, where)


# ====================================================================== phase 1 examples
E1 = "ex1"
p = "fn sq(x) = x * x\nlet n = 12\nprint sq(n), sq(n) / 5, sq(n) % 5, -sq(3)\nprint 9223372036854775807 + 1\n"
bad(E1, "readme-squares", "overflow", p, "144 28 4 -9\n", "error: 4:27:")
p = "print 1 + 2 * 3, (1 + 2) * 3, 10 - 3 - 2, 17 / 5, 17 % 5\n"
ok(E1, "precedence-basics", "arithmetic", p, "7 9 5 3 2\n")
p = ("# factorial and fibonacci\n"
     "fn fact(n) = if n <= 1 then 1 else n * fact(n - 1)\n"
     "fn fib(n) = if n < 2 then n else fib(n - 1) + fib(n - 2)\n"
     "\n"
     "print fact(10), fib(15)\n")
ok(E1, "recursive-functions", "functions", p, "3628800 610\n")
p = "print 1\nlet a = 2\nprint 1 +\n"
bad(E1, "syntax-error-stops-everything", "syntax", p, "", eol(p, 3))
p = "print 5\nprint y + 1\n"
bad(E1, "undefined-name", "errors", p, "5\n", err(p, 2, "y"))
p = "let a = 10\nprint a / (a - 10)\n"
bad(E1, "division-by-zero", "division", p, "", err(p, 2, "/"))
p = "print 3 < 4, 3 == 4, not 0, 2 and 3, 0 or 0, if 1 then 10 else 20\n"
ok(E1, "comparisons-and-logic", "logic", p, "1 0 1 1 0 10\n")
p = "print abs(-5), min(4, 2, 9), max(4, 2, 9), gcd(12, 18)\n"
ok(E1, "builtins", "builtins", p, "5 2 9 6\n")
p = "fn add(a, b) = a + b\nprint add(1)\n"
bad(E1, "wrong-arity", "functions", p, "", err(p, 2, "add"))
p = ("let rate = 3   # a global\n"
     "fn cost(n) = n * rate + extra(n)\n"
     "fn extra(n) = n\n"
     "\n"
     "print cost(2)\n"
     "let rate = 10\n"
     "print cost(2)\n")
ok(E1, "globals-at-call-time", "functions", p, "8\n22\n")
p = "print 1 < 2 < 3\n"
bad(E1, "chained-comparison", "syntax", p, "", err(p, 1, "<", 2))

# ====================================================================== phase 1 hidden
H1 = "hid1"
# ---- arithmetic
p = "print 2 + 3 * 4 - 6 / 2, (2 + 3) * (4 - 6), 2 * 3 % 4, 100 / 10 / 5\n"
ok(H1, "precedence-mixed", "arithmetic", p, "11 -10 2 2\n")
p = "print 100 - 10 - 1, 64 / 4 / 2, 50 % 7 % 3\n"
ok(H1, "left-associative", "arithmetic", p, "89 8 1\n")
p = "print - - 5, -(-(-3)), 4 - -2, -3 * -3\n"
ok(H1, "unary-minus-chain", "arithmetic", p, "5 -3 6 9\n")
p = f"print 9223372036854775807, {MIN}, 3037000499 * 3037000499, 007 + 010\n"
ok(H1, "extremes-in-range", "arithmetic", p,
   "9223372036854775807 -9223372036854775808 9223372030926249001 17\n")
# ---- division
p = "print -7 / 2, -7 % 2\n"
ok(H1, "truncate-negative-dividend", "division", p, "-3 -1\n")
p = "print 7 / -2, 7 % -2, -7 / -2, -7 % -2\n"
ok(H1, "truncate-negative-divisor", "division", p, "-3 1 3 -1\n")
p = "fn chk(a, b) = (a / b) * b + a % b == a\nprint chk(-17, 5), chk(17, -5), chk(-17, -5), -17 / 5, -17 % 5\n"
ok(H1, "division-identity", "division", p, "1 1 1 -3 -2\n")
p = "print -8 / 2, -8 % 2, -1 / 3, -1 % 3, 0 - 10 / 4\n"
ok(H1, "small-negative-quotients", "division", p, "-4 0 0 -1 -2\n")
p = "print 1\nprint 5 % 0\n"
bad(H1, "modulo-by-zero", "division", p, "1\n", err(p, 2, "%"))
p = f"let m = {MIN}\nprint m % -1\nprint m / -1\n"
bad(H1, "min-divided-by-minus-one", "division", p, "0\n", err(p, 3, "/"))
p = f"let m = {MIN}\nprint m / 2, m % 7, m / 9223372036854775807, m % 9223372036854775807\n"
ok(H1, "min-value-division", "division", p, "-4611686018427387904 -1 -1 -1\n")
p = "fn inv(x) = 100 / x\nprint inv(5)\nprint inv(0)\n"
bad(H1, "division-by-zero-in-function", "division", p, "20\n", err(p, 1, "/"))
# ---- overflow
p = "let big = 9223372036854775807\nprint big - 1 + 1\nprint big + 1\n"
bad(H1, "add-overflow", "overflow", p, "9223372036854775807\n", err(p, 3, "+"))
p = f"let m = {MIN}\nprint m + 0\nprint m - 1\n"
bad(H1, "subtract-overflow", "overflow", p, "-9223372036854775808\n", err(p, 3, "-"))
p = "print 3037000500 * 3037000500\n"
bad(H1, "multiply-overflow", "overflow", p, "", err(p, 1, "*"))
p = "print -4611686018427387904 * 2\nprint 4611686018427387904 * -2\nprint 4611686018427387904 * 2\n"
bad(H1, "multiply-to-minimum", "overflow", p, "-9223372036854775808\n-9223372036854775808\n",
    err(p, 3, "*"))
p = f"let m = {MIN}\nprint -m\n"
bad(H1, "negate-minimum", "overflow", p, "", err(p, 2, "-"))
p = "print 1\nprint 9223372036854775808\n"
bad(H1, "literal-too-large", "overflow", p, "", err(p, 2, "9"))
p = "print -9223372036854775808\n"
bad(H1, "minimum-literal-is-syntax-error", "overflow", p, "", err(p, 1, "9"))
p = f"let m = {MIN}\nprint abs(m + 1)\nprint abs(m)\n"
bad(H1, "abs-minimum-overflows", "overflow", p, "9223372036854775807\n", err(p, 3, "abs"))
p = f"let m = {MIN}\nprint gcd(0, 0), gcd(-4, -6), gcd(m, m + 2)\nprint gcd(m, 6), gcd(m, 0)\n"
bad(H1, "gcd-overflow", "overflow", p, "0 2 2\n", err(p, 3, "gcd", 2))
p = "print 9223372036854775807 + 1 - 1\n"
bad(H1, "intermediate-overflow", "overflow", p, "", err(p, 1, "+"))
p = "fn fact(n) = if n <= 1 then 1 else n * fact(n - 1)\nprint fact(20)\nprint fact(21)\n"
bad(H1, "overflow-in-recursion", "overflow", p, "2432902008176640000\n", err(p, 1, "*"))
# ---- power
p = "print 2 ** 3 ** 2, (2 ** 3) ** 2, 2 ** 2 ** 2 ** 2\n"
ok(H1, "power-right-associative", "power", p, "512 64 65536\n")
p = "print -2 ** 2, (-2) ** 2, -3 ** 3, 2 * -3 ** 2\n"
ok(H1, "power-binds-tighter-than-minus", "power", p, "-4 4 -27 -18\n")
p = "print 2 ** 0\nprint 2 ** -1\n"
bad(H1, "negative-exponent", "power", p, "1\n", err(p, 2, "**"))
p = "print 0 ** 0, 0 ** 5, 5 ** 0, (-7) ** 1, (-3) ** 3\n"
ok(H1, "power-small-cases", "power", p, "1 0 1 -7 -27\n")
p = ("print (-1) ** 9223372036854775807, (-1) ** 9223372036854775806, "
     "1 ** 9223372036854775807, 0 ** 9223372036854775807\n")
ok(H1, "power-huge-exponent", "power", p, "-1 1 1 0\n")
p = "print 2 ** 62, (-2) ** 63\nprint 2 ** 63\n"
bad(H1, "power-overflow-boundary", "power", p,
    "4611686018427387904 -9223372036854775808\n", err(p, 2, "**"))
p = "print 7 ** 22\nprint 2 ** 4000000000000000000\n"
bad(H1, "power-overflow-huge-exponent", "power", p, "3909821048582988049\n", err(p, 2, "**"))
p = "print 3 ** 40\n"
bad(H1, "power-overflow-three", "power", p, "", err(p, 1, "**"))
# ---- logic
p = "print 0 and 1 / 0, 1 or 1 / 0\n"
ok(H1, "short-circuit-division", "logic", p, "0 1\n")
p = "print 0 and nope(1), 7 or missing\n"
ok(H1, "short-circuit-undefined", "logic", p, "0 1\n")
p = "fn boom(x) = boom(x + 1)\nprint 0 and boom(0), 1 or boom(0), 1 and 0 and boom(1)\n"
ok(H1, "short-circuit-recursion", "logic", p, "0 1 0\n")
p = "print 5 and 7, 0 or -3, 0 or 0, 2 and 0, -1 and -1\n"
ok(H1, "logic-results-are-0-or-1", "logic", p, "1 1 0 0 1\n")
p = "print not 0, not 5, not -1, not not 9, not 1 == 2\n"
ok(H1, "not-values", "logic", p, "1 0 0 1 1\n")
p = "print 1 or 0 and 0, (1 or 0) and 0, not 0 and 0, 1 + 2 == 3, 2 * 3 > 5 and 1\n"
ok(H1, "logic-precedence", "logic", p, "1 0 0 1 1\n")
p = "print 3 == 3, 3 != 3, -1 < 0, 2 <= 2, 3 > 4, 4 >= 5\n"
ok(H1, "comparison-operators", "logic", p, "1 0 1 1 0 0\n")
p = "print 1 and 1 / 0\n"
bad(H1, "and-evaluates-right-when-needed", "logic", p, "", err(p, 1, "/"))
p = "fn safe(a, b) = if b == 0 then 0 else a / b\nfn spin(n) = spin(n)\nprint safe(10, 2), safe(10, 0), if 1 then 42 else spin(1), if 0 then spin(1) else 7\n"
ok(H1, "lazy-if", "logic", p, "5 0 42 7\n")
p = "print if 0 then 1 else if 0 then 2 else 3, if 1 then if 0 then 4 else 5 else 6, if 2 then 1 else 0 + 100\n"
ok(H1, "nested-if", "logic", p, "3 5 1\n")
# ---- functions
p = "let k = 1\nfn getk() = k\nprint getk()\nlet k = 2\nprint getk()\n"
ok(H1, "global-seen-at-call-time", "functions", p, "1\n2\n")
p = ("fn even(n) = if n == 0 then 1 else odd(n - 1)\n"
     "fn odd(n) = if n == 0 then 0 else even(n - 1)\n"
     "print even(10), odd(7), even(7)\n")
ok(H1, "forward-reference", "functions", p, "1 1 0\n")
p = "print twice(2)\nfn twice(x) = 2 * x\n"
bad(H1, "call-before-definition", "functions", p, "", err(p, 1, "twice"))
p = "fn f(x) = x + 1\nprint f(1)\nlet f = 10\nprint f\nprint f(1)\n"
bad(H1, "rebind-function-to-value", "functions", p, "2\n10\n", err(p, 5, "f"))
p = "fn f(x) = x\nprint f(3)\nprint f\n"
bad(H1, "function-is-not-a-value", "functions", p, "3\n", err(p, 3, "f"))
p = "print 1\nprint max + 1\n"
bad(H1, "builtin-is-not-a-value", "functions", p, "1\n", err(p, 2, "max"))
p = "let x = 100\nfn add(x, y) = x + y\nprint add(1, 2), x\n"
ok(H1, "parameters-shadow-globals", "functions", p, "3 100\n")
p = "fn f(x) = x\nfn apply(f) = f(1)\nprint apply(5)\n"
bad(H1, "parameter-is-not-a-function", "functions", p, "", err(p, 2, "f(1)"))
p = "fn two(a, b) = a + b\nprint two(1 / 0)\n"
bad(H1, "arguments-before-arity", "functions", p, "", err(p, 2, "/"))
p = "print nothing(1 / 0)\n"
bad(H1, "callee-looked-up-first", "functions", p, "", err(p, 1, "nothing"))
p = "print 1\nprint min()\n"
bad(H1, "min-needs-an-argument", "functions", p, "1\n", err(p, 2, "min"))
p = "print gcd(4, 6)\nprint gcd(1, 2, 3)\n"
bad(H1, "gcd-takes-two", "functions", p, "2\n", err(p, 2, "gcd"))
p = "fn seven() = 7\nprint seven() * seven()\nprint seven(1)\n"
bad(H1, "zero-parameter-function", "functions", p, "49\n", err(p, 3, "seven"))
p = "fn f(x) = x\nfn f(x, y) = x * y\nprint f(3, 4)\n"
ok(H1, "redefine-function", "functions", p, "12\n")
p = "fn f(x) = x + ghost\nprint 1\nprint f(1)\n"
bad(H1, "undefined-name-in-body", "functions", p, "1\n", err(p, 1, "ghost"))
# ---- recursion
DOWN = "fn down(n) = if n == 0 then 0 else 1 + down(n - 1)\n"
p = DOWN + "print down(9999)\n"
ok(H1, "depth-10000-works", "recursion", p, "9999\n")
p = DOWN + "print down(5)\nprint down(10000)\n"
bad(H1, "depth-10001-fails", "recursion", p, "5\n", err(p, 1, "down", 2))
p = "fn count(n, acc) = if n == 0 then acc else count(n - 1, acc + n)\nprint count(9999, 0)\n"
ok(H1, "deep-accumulator", "recursion", p, "49995000\n")
p = ("fn even(n) = if n == 0 then 1 else odd(n - 1)\n"
     "fn odd(n) = if n == 0 then 0 else even(n - 1)\n"
     "print even(9999), odd(9999)\nprint even(10000)\n")
bad(H1, "deep-mutual-recursion", "recursion", p, "0 1\n", err(p, 2, "even"))
p = "fn f(n) = if n == 0 then 0 else abs(f(n - 1)) + 1\nprint f(9999)\n"
ok(H1, "builtins-do-not-count", "recursion", p, "9999\n")
p = "print " + "(" * 1000 + "1" + ")" * 1000 + "\n"
ok(H1, "deep-parentheses", "recursion", p, "1\n")
p = "print " + "-" * 1000 + "5, " + "not " * 999 + "0\n"
ok(H1, "deep-unary", "recursion", p, "5 1\n")
p = "print " + " + ".join(["1"] * 10001) + "\n"
ok(H1, "long-operator-chain", "recursion", p, "10001\n")
p = "fn spin(n) = spin(n + 1)\nprint 7\nprint spin(0)\n"
bad(H1, "infinite-recursion", "recursion", p, "7\n", err(p, 1, "spin", 2))
# ---- syntax
p = "print 1 == 1 == 1\n"
bad(H1, "chained-equality", "syntax", p, "", err(p, 1, "==", 2))
p = "print 1\nlet x = 2 *   # missing operand\n"
bad(H1, "end-of-line-at-comment", "syntax", p, "", err(p, 2, "#"))
p = "print (1 + 2   \n"
bad(H1, "end-of-line-trailing-spaces", "syntax", p, "", "error: 1:16:")
p = "let then = 5\n"
bad(H1, "keyword-as-name", "syntax", p, "", err(p, 1, "then"))
p = "print 1\nlet max = 5\n"
bad(H1, "rebind-builtin", "syntax", p, "", err(p, 2, "max"))
p = "fn f(x, gcd) = x\n"
bad(H1, "builtin-as-parameter", "syntax", p, "", err(p, 1, "gcd"))
p = "fn f(a, b, a) = a\n"
bad(H1, "duplicate-parameter", "syntax", p, "", err(p, 1, "a", 2))
p = "print 1 + if 1 then 2 else 3\n"
bad(H1, "if-as-operand", "syntax", p, "", err(p, 1, "if"))
p = "print 1 + not 0\n"
bad(H1, "not-as-operand", "syntax", p, "", err(p, 1, "not"))
p = "print 1\n\nprint (\nlet = 1\n"
bad(H1, "first-error-in-file", "syntax", p, "", eol(p, 3))
p = "let = 5 $\n"
bad(H1, "leftmost-error-on-line", "syntax", p, "", err(p, 1, "="))
p = "let x = 1 print x\n"
bad(H1, "two-statements-on-a-line", "syntax", p, "", err(p, 1, "print"))
p = "print if 1 then 2\n"
bad(H1, "missing-else", "syntax", p, "", eol(p, 1))
p = "fn f(x) = x\nprint (f)(1)\n"
bad(H1, "call-needs-a-name", "syntax", p, "", err(p, 2, "(", 2))
p = "  x = 5\n"
bad(H1, "statement-needs-keyword", "syntax", p, "", err(p, 1, "x"))
p = "print 2 *** 3\n"
bad(H1, "longest-match-operators", "syntax", p, "", "error: 1:11:")
p = "print 12ab\n"
bad(H1, "longest-match-number-then-name", "syntax", p, "", err(p, 1, "ab"))
p = "print max(1, 2,)\n"
bad(H1, "trailing-comma", "syntax", p, "", err(p, 1, ")"))
p = "print 1 / 0\nprint )\n"
bad(H1, "syntax-checked-before-running", "syntax", p, "", err(p, 2, ")"))
# ---- lexical
p = "print 1\r\nprint 2 + 3\r\n"
ok(H1, "crlf-line-endings", "lexical", p, "1\n5\n")
p = "print 1\r\nprint (2\r\n"
bad(H1, "crlf-error-column", "lexical", p, "", "error: 2:9:")
p = "\tprint\t1 +\t\t)\n"
bad(H1, "tab-is-one-column", "lexical", p, "", "error: 1:13:")
p = "# naïve café ☕ — ok\nprint 3 # ünïcödé 😀\n"
ok(H1, "unicode-in-comments", "lexical", p, "3\n")
p = "let café = 1\n"
bad(H1, "unicode-outside-comment", "lexical", p, "", err(p, 1, "é"))
p = "let a1_b2 = 3\nlet _x = 4\nprint a1_b2 * _x,1 ,  2\nprint 7"
ok(H1, "names-and-separators", "lexical", p, "12 1 2\n7\n")
# ---- cli
add(H1, "missing-file", "cli", None, "", 1, "error: ", args=["missing.em"])
add(H1, "no-arguments", "cli", None, "", 1, "error: ", args=[])
# ---- robustness
add(H1, "empty-file", "robustness", "", "")
ok(H1, "only-comments-and-blanks", "robustness", "# a\n\n   \n\t# b\n", "")
p = "@@@@\n"
bad(H1, "garbage-line", "robustness", p, "", "error: 1:1:")
p = "print " + "(" * 1000 + "\n"
bad(H1, "unclosed-deep-parentheses", "robustness", p, "", "error: 1:1007:")
p = "print 1\nprint *\n"
bad(H1, "lone-operator", "robustness", p, "", err(p, 2, "*"))
p = "let x =\n"
bad(H1, "let-without-expression", "robustness", p, "", eol(p, 1))
p = "fn f = 1\n"
bad(H1, "fn-without-parameters", "robustness", p, "", err(p, 1, "="))
p = "print (1))\n"
bad(H1, "extra-close-paren", "robustness", p, "", "error: 1:10:")
p = "print 1\x00 + 2\n"
bad(H1, "control-character", "robustness", p, "", "error: 1:8:")
p = "print\n"
bad(H1, "print-without-values", "robustness", p, "", "error: 1:6:")


# ====================================================================== phase 2 examples
E2 = "ex2"
p = ('let name = "Ada"\nprint "hi, " + name + "!", len(name), "-" * 5\n'
     'print "tab:\\tquote:\\" n=" + str(42)\nprint "n=" + 42\n')
bad(E2, "readme-strings", "strings", p, 'hi, Ada! 3 -----\ntab:\tquote:" n=42\n',
    err(p, 4, "+"))
p = 'print "abc" < "abd", "ab" < "abc", "a" == "a", 1 == "1", "x" != 2\n'
ok(E2, "string-comparisons", "comparison", p, "1 1 1 0 1\n")
p = 'print int("123") + 1, int(-5), str(7) + str(8), len("")\nprint int("12x")\n'
bad(E2, "conversions", "builtins", p, "124 -5 78 0\n", err(p, 2, "int("))
p = 'print "a#b" # comment\nprint "x\\\\y", "line1\\nline2"\n'
ok(E2, "escapes-and-hash", "strings", p, "a#b\nx\\y line1\nline2\n")
p = 'print 1\nlet s = "open\n'
bad(E2, "unterminated-string", "syntax", p, "", err(p, 2, '"'))
p = 'print if "yes" then 1 else 0\n'
bad(E2, "condition-must-be-integer", "conditions", p, "", err(p, 1, "if"))

# ====================================================================== phase 2 hidden
H2 = "hid2"
# ---- strings
p = 'let a = "foo"\nlet b = "bar"\nprint a + b, b + a + a, "" + "", a + ""\n'
ok(H2, "concatenation", "strings", p, "foobar barfoofoo  foo\n")
p = 'print "ab" * 3, 2 * "xy", "z" * 0, 0 * "z", "" * 9223372036854775807, "end"\n'
ok(H2, "repetition", "strings", p, "ababab xyxy    end\n")
p = 'print "a" * 2\nprint "a" * -1\n'
bad(H2, "negative-repeat-count", "strings", p, "aa\n", err(p, 2, "*"))
p = 'print -1 * "abc"\n'
bad(H2, "negative-repeat-count-left", "strings", p, "", err(p, 1, "*"))
p = 'print "q:\\"x\\"", "back\\\\slash", "a\\tb"\n'
ok(H2, "escape-sequences", "strings", p, 'q:"x" back\\slash a\tb\n')
p = 'print "multi\\nline\\n"\nprint "after"\n'
ok(H2, "newline-escape-in-output", "strings", p, "multi\nline\n\nafter\n")
p = 'print "# not a comment", "a" # real comment "b"\n'
ok(H2, "hash-inside-string", "strings", p, "# not a comment a\n")
p = 'fn greet(who) = "hello " + who\nlet w = "world"\nprint greet(w), greet("x" * 2)\n'
ok(H2, "strings-through-functions", "strings", p, "hello world hello xx\n")
p = 'fn rep(s, n) = if n == 0 then "" else s + rep(s, n - 1)\nprint len(rep("ab", 5000))\n'
ok(H2, "deep-string-recursion", "strings", p, "10000\n")
# ---- unicode
p = 'print len("héllo"), len("😀😀"), len("日本語")\n'
ok(H2, "length-counts-code-points", "unicode", p, "5 2 3\n")
p = 'print "héllo" + 1\n'
bad(H2, "column-after-unicode-string", "unicode", p, "", "error: 1:15:")
p = 'let s = "😀é"\nprint s, s * 2, s == "😀é"\nprint s - 1\n'
bad(H2, "unicode-values", "unicode", p, "😀é 😀é😀é 1\n", "error: 3:9:")
p = 'print "é" < "z", "Z" < "a", "é" > "e", "😀" > "é"\n'
ok(H2, "code-point-order", "unicode", p, "0 1 1 1\n")
p = 'let s = "ok"\nlet café = s\n'
bad(H2, "unicode-name-still-invalid", "unicode", p, "", "error: 2:8:")
# ---- comparison
p = 'print 1 == "1", "1" == 1, 1 != "1", "" == 0, "a" != "a", "abc" == "abc"\n'
ok(H2, "mixed-equality", "comparison", p, "0 0 1 0 0 1\n")
p = 'print "ab" < "abc", "abc" <= "abc", "b" > "abc", "" < "a", "abc" >= "abd"\n'
ok(H2, "string-ordering", "comparison", p, "1 1 1 1 0\n")
p = 'print 1\nprint "a" < 1\n'
bad(H2, "mixed-ordering-is-type-error", "comparison", p, "1\n", err(p, 2, "<"))
p = 'print 10 < 9, "10" < "9"\n'
ok(H2, "string-order-is-not-numeric", "comparison", p, "0 1\n")
# ---- type errors
p = 'print 1 + "a"\n'
bad(H2, "int-plus-string", "type-errors", p, "", err(p, 1, "+"))
p = 'print "a" * "b"\n'
bad(H2, "string-times-string", "type-errors", p, "", err(p, 1, "*"))
p = 'let s = "x"\nprint s, 1\nprint 2 - s\n'
bad(H2, "minus-on-string", "type-errors", p, "x 1\n", err(p, 3, "-"))
p = 'print -"x"\n'
bad(H2, "unary-minus-on-string", "type-errors", p, "", err(p, 1, "-"))
p = 'print "a" / 1, 5\n'
bad(H2, "divide-string", "type-errors", p, "", err(p, 1, "/"))
p = 'print 2 ** "3"\n'
bad(H2, "power-with-string", "type-errors", p, "", err(p, 1, "**"))
p = 'print "a" + ghost\n'
bad(H2, "operands-evaluated-before-type-check", "type-errors", p, "", err(p, 1, "ghost"))
p = 'print abs("5")\n'
bad(H2, "builtin-rejects-string", "type-errors", p, "", err(p, 1, "abs"))
p = 'print max(1, "2", 3)\n'
bad(H2, "max-rejects-string", "type-errors", p, "", err(p, 1, "max"))
# ---- conditions
p = 'print 0 and "x", 1 or "y", 0 and 1 / 0\n'
ok(H2, "short-circuit-skips-strings", "conditions", p, "0 1 0\n")
p = 'print 1 and "x"\n'
bad(H2, "and-right-string", "conditions", p, "", err(p, 1, "and"))
p = 'print "x" or 1\n'
bad(H2, "or-left-string", "conditions", p, "", err(p, 1, "or"))
p = 'print not ""\n'
bad(H2, "not-string", "conditions", p, "", err(p, 1, "not"))
p = 'print if 1 then "yes" else 0, if 0 then 1 else "no"\n'
ok(H2, "if-branches-may-be-strings", "conditions", p, "yes no\n")
p = 'print if "" == "" then "empty" else "full"\n'
ok(H2, "comparison-result-as-condition", "conditions", p, "empty\n")
# ---- builtins
p = 'print len("abc"), str(-12), str("s"), int("0042"), int("+7"), int("-0")\n'
ok(H2, "builtin-basics", "builtins", p, "3 -12 s 42 7 0\n")
p = 'print int("9223372036854775807"), int("-9223372036854775808")\nprint int("9223372036854775808")\n'
bad(H2, "int-range", "builtins", p, "9223372036854775807 -9223372036854775808\n",
    err(p, 2, "int("))
p = 'print int(" 12")\n'
bad(H2, "int-rejects-spaces", "builtins", p, "", err(p, 1, "int("))
p = 'print int("1_000")\n'
bad(H2, "int-rejects-underscore", "builtins", p, "", err(p, 1, "int("))
p = 'print int("٣")\n'
bad(H2, "int-rejects-non-ascii-digits", "builtins", p, "", err(p, 1, "int("))
p = 'print int("-")\n'
bad(H2, "int-rejects-bare-sign", "builtins", p, "", err(p, 1, "int("))
p = 'print len(12345)\n'
bad(H2, "len-of-integer", "builtins", p, "", err(p, 1, "len"))
p = 'print str(1, 2)\n'
bad(H2, "str-arity", "builtins", p, "", err(p, 1, "str"))
p = f'let m = {MIN}\nprint str(m), len(str(m)), int(str(m)) == m\n'
ok(H2, "str-int-round-trip", "builtins", p, "-9223372036854775808 20 1\n")
p = 'print int("92") * 99999999999999999\nprint int("93") * 99999999999999999\n'
bad(H2, "int-result-still-overflows", "builtins", p, "9199999999999999908\n", err(p, 2, "*"))
# ---- limits
p = 'print len("ab" * 500000)\nprint len("ab" * 500001)\n'
bad(H2, "repeat-too-long", "limits", p, "1000000\n", err(p, 2, "*"))
p = 'print "x" * 9223372036854775807\n'
bad(H2, "repeat-huge-count", "limits", p, "", err(p, 1, "*"))
p = ('fn dbl(s, n) = if n == 0 then s else dbl(s + s, n - 1)\n'
     'print len(dbl("a", 19))\nprint len(dbl("a", 20))\n')
bad(H2, "concatenation-too-long", "limits", p, "524288\n", err(p, 1, "+"))
# ---- syntax (strings)
p = 'print "bad \\q escape"\n'
bad(H2, "invalid-escape", "syntax", p, "", err(p, 1, "\\"))
p = 'print 1\nprint "ends with backslash\\\n'
bad(H2, "backslash-at-end-of-line", "syntax", p, "", err(p, 2, "\\"))
p = 'print "a" "b"\n'
bad(H2, "adjacent-strings", "syntax", p, "", err(p, 1, '"', 3))
p = 'let len = 3\n'
bad(H2, "len-is-reserved", "syntax", p, "", err(p, 1, "len"))
p = 'fn f(str) = 1\n'
bad(H2, "str-is-reserved", "syntax", p, "", err(p, 1, "str"))
p = 'print "fine"\nprint "unclosed + 1\n'
bad(H2, "unterminated-reports-opening-quote", "syntax", p, "", err(p, 2, '"'))
# ---- robustness
p = 'print "\n'
bad(H2, "lone-quote", "robustness", p, "", err(p, 1, '"'))
p = 'print ""\nprint "", ""\n'
ok(H2, "empty-strings", "robustness", p, "\n \n")
p = 'print "tab\there", "cr"\r\n'
ok(H2, "raw-tab-and-crlf", "robustness", p, "tab\there cr\n")


DROP = {
    # phase 1
    "left-associative", "small-negative-quotients", "division-by-zero-in-function",
    "overflow-in-recursion", "power-overflow-three", "comparison-operators", "nested-if",
    "redefine-function", "zero-parameter-function", "gcd-takes-two", "builtin-is-not-a-value",
    "deep-accumulator", "keyword-as-name", "missing-else", "statement-needs-keyword",
    "trailing-comma", "longest-match-number-then-name", "lone-operator", "fn-without-parameters",
    "extra-close-paren", "two-statements-on-a-line", "subtract-overflow", "crlf-error-column",
    # phase 2
    "strings-through-functions", "newline-escape-in-output", "divide-string", "str-arity",
    "comparison-result-as-condition", "string-order-is-not-numeric", "int-rejects-bare-sign",
}


def write(bucket: str, folder: Path) -> None:
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    kept = [c for c in BUCKETS[bucket] if c['name'] not in DROP]
    for index, case in enumerate(kept, start=1):
        (folder / f"{index:03d}-{case['name']}.json").write_text(
            json.dumps(case, indent=2, ensure_ascii=False) + "\n")


write(E1, ROOT / "spec" / "examples")
write(E2, ROOT / "spec2" / "examples")
write(H1, ROOT / "cases" / "phase1")
write(H2, ROOT / "cases" / "phase2")
for bucket, cases in BUCKETS.items():
    print(bucket, len([c for c in cases if c['name'] not in DROP]))
assert DROP <= {c['name'] for cs in BUCKETS.values() for c in cs}
