"""Phase 4 (functions as values): visible examples and hidden cases, written by hand."""

from pathlib import Path

from casekit import Bucket, eol, err

ROOT = Path(__file__).resolve().parents[1]
EX, HID = Bucket(), Bucket()
# Functions are values now: printing a function no longer fails, and any atom can be called.
SUPERSEDES = ["phase1/function-is-not-a-value", "phase1/call-needs-a-name"]

# ---------------------------------------------------------------- examples
p = ("fn twice(f) = fn(x) => f(f(x))\nlet inc = fn(n) => n + 1\n"
     "print twice(inc)(5), map(twice(abs), [-2, 3]), inc\n"
     'print sort([3, -1, 2], abs), fold(fn(a, s) => a + len(s), 0, ["ab", "c"])\n'
     "print inc(1, 2)\n")
EX.bad("readme-functions", "functions", p, "7 [2, 3] <fn>\n[-1, 2, 3] 3\n", err(p, 5, "inc"))
p = "let add = fn(a, b) => a + b\nprint add(2, 3), (fn(x) => x * x)(7), add\n"
EX.ok("anonymous-functions", "functions", p, "5 49 <fn>\n")
p = "fn adder(n) = fn(x) => x + n\nlet add5 = adder(5)\nprint add5(1), adder(10)(1)\n"
EX.ok("closures", "closures", p, "6 11\n")
p = "print let x = 4 in x * x, let x = 1 in let y = x + 1 in [x, y]\n"
EX.ok("let-in", "let-in", p, "16 [1, 2]\n")
p = ("print map(fn(x) => x * 2, [1, 2, 3]), filter(fn(x) => x % 2, range(0, 6)), "
     "fold(fn(a, x) => a + x, 0, [1, 2, 3]), sort([3, 1, 2])\n")
EX.ok("higher-order-builtins", "higher-order", p, "[2, 4, 6] [1, 3, 5] 6 [1, 2, 3]\n")
p = "fn sq(x) = x * x\nprint sq, abs, [sq]\n"
EX.ok("printing-functions", "functions", p, "<fn sq> <fn abs> [<fn sq>]\n")

# ---------------------------------------------------------------- hidden: functions as values
p = "fn f(x) = x\nprint f(3)\nprint f\n"
HID.ok("functions-are-values", "functions", p, "3\n<fn f>\n")
p = "fn f(x) = x\nprint (f)(1)\n"
HID.ok("call-parenthesized-callee", "functions", p, "1\n")
p = "let m = max\nprint m(3, 9), m, map(abs, [-1, 2, -3])\n"
HID.ok("builtins-are-values", "functions", p, "9 <fn max> [1, 2, 3]\n")
p = "fn f(x) = x + 1\nlet g = f\nfn f(x) = x * 100\nprint g(1), f(1), g\n"
HID.ok("alias-keeps-old-function", "functions", p, "2 100 <fn f>\n")
p = "fn inc(x) = x + 1\nlet fs = [inc, fn(x) => x * 2, abs]\nprint fs, fs[1](5), fs[-1](-7), len(fs)\n"
HID.ok("functions-in-lists", "functions", p, "[<fn inc>, <fn>, <fn abs>] 10 7 3\n")
p = 'fn f() = 1\nprint str(f) + "!", len(str(fn(x) => x))\n'
HID.ok("str-of-function", "functions", p, "<fn f>! 4\n")
p = "fn k(a) = fn(b) => fn(c) => a * 100 + b * 10 + c\nprint k(1)(2)(3)\n"
HID.ok("curried-calls", "functions", p, "123\n")
p = "print (fn(x, y) => x - y)(10, 3), (fn() => 42)()\n"
HID.ok("immediately-called", "functions", p, "7 42\n")
p = "let xs = [1, 2]\nprint xs(0)\n"
HID.bad("call-a-list-by-name", "call-errors", p, "", err(p, 2, "xs"))
p = "fn f() = 5\nprint f()\nprint f()()\n"
HID.bad("call-result-not-function", "call-errors", p, "5\n", err(p, 3, "(", 2))
p = "let g = fn(a) => a\nprint g(1)\nprint g(1, 2)\n"
HID.bad("lambda-arity-by-name", "call-errors", p, "1\n", err(p, 3, "g"))
p = "print (fn(a) => a)(1, 2)\n"
HID.bad("lambda-arity-at-paren", "call-errors", p, "", err(p, 1, "(", 3))
p = 'print [abs][0]("x")\n'
HID.bad("builtin-error-at-paren", "call-errors", p, "", err(p, 1, "("))
p = "print 1\nprint [1](0)\n"
HID.bad("call-list-literal", "call-errors", p, "1\n", err(p, 2, "(", 1))
# ---------------------------------------------------------------- hidden: closures
p = "fn make(n) = fn() => n\nlet a = make(1)\nlet b = make(2)\nprint a(), b(), make(3)()\n"
HID.ok("closure-captures-parameter", "closures", p, "1 2 3\n")
p = "let k = 1\nlet f = fn() => k\nlet k = 2\nprint f()\n"
HID.ok("closure-reads-globals-when-called", "closures", p, "2\n")
p = "let f = let base = 10 in fn(x) => x + base\nprint f(5)\nlet base = 99\nprint f(5)\n"
HID.ok("closure-captures-let-in", "closures", p, "15\n15\n")
p = "let x = 1\nprint let x = 2 in (fn() => x)(), x\n"
HID.ok("closure-captures-innermost", "closures", p, "2 1\n")
p = "fn outer(x) = fn(x) => x * 10\nprint outer(1)(5)\n"
HID.ok("parameter-shadows-capture", "closures", p, "50\n")
p = "let f = fn(n) => helper(n) + 1\nfn helper(n) = n * 2\nprint f(4)\n"
HID.ok("lambda-sees-later-functions", "closures", p, "9\n")
p = "let fact = fn(n) => if n < 2 then 1 else n * fact(n - 1)\nprint fact(10)\n"
HID.ok("recursive-lambda", "closures", p, "3628800\n")
p = "let down = fn(n) => if n == 0 then 0 else 1 + down(n - 1)\nprint down(9999)\nprint down(10000)\n"
HID.bad("lambda-recursion-limit", "closures", p, "9999\n", err(p, 1, "down", 2))
p = "fn f() = x\nprint let x = 5 in f()\n"
HID.bad("named-function-captures-nothing", "closures", p, "", err(p, 1, "x"))
# ---------------------------------------------------------------- hidden: let ... in
p = "let x = 5\nprint let x = x + 1 in x * 10, x\n"
HID.ok("let-in-value-sees-outer-name", "let-in", p, "60 5\n")
p = "print let y = 1 in y\nprint y\n"
HID.bad("let-in-scope-ends", "let-in", p, "1\n", err(p, 2, "y"))
p = "print let a = 2 in a + 3 * a, [let b = 1 in b, 2]\n"
HID.ok("let-in-extends-far", "let-in", p, "8 [1, 2]\n")
p = "let x = 1 in x\n"
HID.bad("let-statement-is-not-let-in", "syntax", p, "", err(p, 1, "in"))
p = "print let len = 1 in len\n"
HID.bad("let-in-reserved-name", "syntax", p, "", err(p, 1, "len"))
p = "print let x = 1\n"
HID.bad("let-in-missing-in", "syntax", p, "", eol(p, 1))
p = "print 1 + let x = 1 in x\n"
HID.bad("let-in-as-operand", "syntax", p, "", err(p, 1, "let"))
# ---------------------------------------------------------------- hidden: lambda syntax
p = "print fn(a, a) => a\n"
HID.bad("lambda-duplicate-parameter", "syntax", p, "", err(p, 1, "a", 2))
p = "print fn(x) x\n"
HID.bad("lambda-missing-arrow", "syntax", p, "", err(p, 1, "x", 2))
p = "print fn x => x\n"
HID.bad("lambda-needs-parentheses", "syntax", p, "", err(p, 1, "x"))
p = "let f = fn(map) => 1\n"
HID.bad("lambda-reserved-parameter", "syntax", p, "", err(p, 1, "map"))
# ---------------------------------------------------------------- hidden: functions and operators
p = "fn f() = 1\nprint f == f\n"
HID.bad("function-equality", "type-errors", p, "", err(p, 2, "=="))
p = "print [1, abs] == [2, abs], [abs] == [1, 2], abs != 1 + 0 * 0 == 0\n"
HID.bad("function-equality-reached-in-lists", "type-errors", p, "", err(p, 1, "!="))
p = "print [1, abs] == [2, abs], [abs] == [1, 2]\nprint [abs] == [abs]\n"
HID.bad("lists-stop-at-first-difference", "type-errors", p, "0 0\n", err(p, 2, "=="))
p = "print if abs then 1 else 0\n"
HID.bad("function-as-condition", "type-errors", p, "", err(p, 1, "if"))
# ---------------------------------------------------------------- hidden: higher-order built-ins
p = "print fold(fn(a, x) => a - x, 100, [1, 2, 3]), fold(fn(a, x) => push(a, x * x), [], [1, 2, 3]), fold(fn(a, x) => a + x, 7, [])\n"
HID.ok("fold-order", "higher-order", p, "94 [1, 4, 9] 7\n")
p = "print map(fn(x) => 1 / 0, []), filter(abs, [0, 1, -2, 0]), map(fn(x) => -x, [1, -2])\n"
HID.ok("map-and-filter-edges", "higher-order", p, "[] [1, -2] [-1, 2]\n")
p = 'print filter(fn(x) => x, [1, "a"])\n'
HID.bad("filter-needs-integer-result", "higher-order", p, "", err(p, 1, "filter"))
p = "print map(5, [1])\n"
HID.bad("map-needs-function", "higher-order", p, "", err(p, 1, "map"))
p = 'print map(abs, "abc")\n'
HID.bad("map-needs-list", "higher-order", p, "", err(p, 1, "map"))
p = "print map(fn(a, b) => a, [1])\n"
HID.bad("callback-arity", "higher-order", p, "", err(p, 1, "map"))
p = "print map(fn(x) => 10 / x, [1, 0])\n"
HID.bad("callback-error-keeps-position", "higher-order", p, "", err(p, 1, "/"))
p = "fn deep(n) = if n == 0 then 0 else map(deep, [n - 1])[0] + 1\nprint deep(9999)\nprint deep(10000)\n"
HID.bad("callback-calls-count-depth", "higher-order", p, "9999\n", err(p, 1, "map"))
p = 'print sort([[1, 9], [0, 8], [1, 1], [0, 2]], fn(p) => p[0]), sort(["b", "", "a"]), sort([])\n'
HID.ok("sort-is-stable", "higher-order", p, "[[0, 8], [0, 2], [1, 9], [1, 1]] [, a, b] []\n")
p = 'print sort([2, "1"])\n'
HID.bad("sort-mixed-kinds", "higher-order", p, "", err(p, 1, "sort"))
p = "fn key(x) = 0 - x\nprint sort([1, 3, 2], key), sort([[2], [1]])\n"
HID.bad("sort-keys-and-lists", "higher-order", p, "", err(p, 2, "sort", 2))

DROP = {"function-equality-reached-in-lists", "call-list-literal", "lambda-reserved-parameter",
        "immediately-called"}
HID.cases = [c for c in HID.cases if c["name"] not in DROP]

if __name__ == "__main__":
    EX.write(ROOT / "spec4" / "examples")
    HID.write(ROOT / "cases" / "phase4", SUPERSEDES)
    print(f"phase4: {len(EX.cases)} examples, {len(HID.cases)} hidden")
