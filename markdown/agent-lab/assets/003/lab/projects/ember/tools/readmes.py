"""Build spec3..spec6 README.md cumulatively from spec2/README.md.

Each phase is a list of (old, new) edits applied in order. Markers in `new` render as
"New in this version" text only when building that phase's own README:
  «H»  heading suffix   -> " (New in this version)"
  «N»  inline label     -> "**New in this version:** "
  «T»  table/list label -> "**new:** "
  «C»  changed label    -> "**Changed in this version:** "
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Phase-2 markers removed once phase 2 is no longer the newest version.
UNMARK2 = [
    ("""A value is either a
signed 64-bit integer, between -9223372036854775808 and 9223372036854775807 inclusive, or
(**new in this version**) a string. Sections and rules marked **New in this version** are
additions; everything else is unchanged from the previous version.""",
     """A value is a signed 64-bit
integer, between -9223372036854775808 and 9223372036854775807 inclusive, or a string.
Sections and rules marked **New in this version** are additions or changes; everything else
is unchanged from the previous version."""),
    ("  - string literal (**new in this version**): see", "  - string literal: see"),
    ("(`abs`, `min`, `max`, `gcd`, and **new in this version** `len`,\n  `str`, `int`)",
     "(`abs`, `min`, `max`, `gcd`, `len`, `str`,\n  `int`)"),
    ("  Strings (**new in this version**) are written as they are",
     "  Strings are written as they are"),
    ("## Strings (New in this version)", "## Strings"),
    ("| **new:** `type error`, `negative repeat count`", "| `type error`, `negative repeat count`"),
    ("| **new:** `type error` of a condition", "| `type error` of a condition"),
    ("(overflow, **new:** `type error`, `invalid integer`)", "(overflow, `type error`, `invalid integer`)"),
    ("## Example with strings (New in this version)", "## Example with strings"),
]

PHASE3 = [
    ("""or a string.
Sections and rules marked""", """or a string, or «N»a
list of values (see *Lists*). Sections and rules marked"""),
    ("  - symbols: `+ - * / % ** == != < <= > >= = ( ) ,`\n",
     "  - symbols: `+ - * / % ** == != < <= > >= = ( ) ,` and «T»`[ ]`\n"),
    ("""power     = atom [ "**" unary ]
atom      = INTEGER | STRING | NAME | NAME "(" [ expr { "," expr } ] ")" | "(" expr ")\"""",
     """power     = postfix [ "**" unary ]
postfix   = atom { "[" expr "]" }
atom      = INTEGER | STRING | NAME | NAME "(" [ expr { "," expr } ] ")" | "(" expr ")"
          | "[" [ expr { "," expr } ] "]\""""),
    ("""- `not a == b` means `not (a == b)`; `1 + not 0` is a syntax error.
""", """- `not a == b` means `not (a == b)`; `1 + not 0` is a syntax error.
- «N»Indexing binds tighter than any operator: `-xs[0]` is `-(xs[0])`, `xs[0] ** 2` squares
  the element, and `f(x)[1]` and `xs[0][1]` index the result.
"""),
    ("`len`, `str`,\n  `int`)", "`len`, `str`,\n  `int`, «T»`push`, `slice`, `range`)"),
    ("""  turned into the characters they stand for.
""", """  turned into the characters they stand for. «N»A list is written as `[`, its elements
  written the way `print` writes them and separated by `, ` (comma, space), then `]`:
  `print [1, "a b", [2, []]]` writes `[1, a b, [2, []]]`.
"""),
    ("""bound to an integer (or a
   string) is `not a function`.""", """bound to anything that is
   not a function (an integer, a string, a list) is `not a function`."""),
    ("""| `int(x)` | an integer unchanged; a string must be""",
     """| `int(x)` | an integer unchanged; anything other than an integer or a string is a `type error`; a string must be"""),
    ("""## Call depth
""", """## Lists«H»

- A list is an ordered sequence of values of any kind, lists included, written `[a, b, c]`;
  `[]` is the empty list. The elements are evaluated left to right. Lists are values: no
  operation changes a list, operations make new ones.
- `x[i]` indexes a list or a string; indexing a string gives a one-character string. `x` is
  evaluated first, then `i`. `i` must be an integer. A negative `i` counts from the end: the
  length is added to it, so `-1` is the last element. If the index is then not between 0 and
  the length minus 1, it is the runtime error `index out of range`. Indexing something that
  is not a list or a string, or with an index that is not an integer, is a `type error`.
- `+` on two lists concatenates them. `*` on a list and an integer, in either order, repeats
  the list; a negative count is `negative repeat count`. No operation may produce a list
  longer than 1000000 elements: that is the runtime error `list too long`, raised before the
  list is built.
- `==` and `!=`: two lists are equal when they have the same length and their elements are
  equal pair by pair, by the same rules (so `[1] == ["1"]` is 0, and `[] == ""` is 0).
- Lists cannot be ordered, used in arithmetic or with a string, or used as a condition: all of
  these are a `type error`, just like the string cases above.
- `len(x)` accepts a string or a list. `str(x)` of a list is the text `print` writes for it.
- New built-ins (a wrong kind of argument is a `type error`):

| Call | Result |
|---|---|
| `push(xs, v)` | a new list: list `xs` with `v` added at the end |
| `slice(x, a, b)` | the part of list or string `x` from index `a` up to but not including `b`, as a list or string. A negative bound has the length added to it; each bound is then clamped to between 0 and the length; if `a` is not then smaller than `b`, the result is empty. It never fails on bounds: `slice("abc", -10, 10)` is `"abc"` |
| `range(a, b)` | the list of integers `a`, `a + 1`, ..., `b - 1`; empty when `a >= b`; `list too long` when it would have more than 1000000 elements |

## Call depth
"""),
    ("Expressions may nest parentheses, `not` and unary minus at least 1000 levels deep, and a line\nmay hold",
     "Expressions may nest parentheses, «T»list brackets, `not` and unary minus at least 1000\nlevels deep, and a line may hold"),
    ("""| `type error`, `negative repeat count`, `string too long` from an operator | the operator |""",
     """| `type error`, `negative repeat count`, `string too long`, «T»`list too long` from an operator | the operator |
| «T»`index out of range`, `type error` of an indexing | the `[` |"""),
    ("""(the gap after `tab:` is one tab character), then writes `error: 4:12: type error` to standard
error and exits with code 1.""", """(the gap after `tab:` is one tab character), then writes `error: 4:12: type error` to standard
error and exits with code 1.

## Example with lists«H»

```
let xs = [3, "four", [5]]
print xs, len(xs), xs[-1][0], push(slice(xs, 0, 1), 6)
print xs[3]
```

prints `[3, four, [5]] 3 5 [3, 6]`, then writes `error: 3:9: index out of range`."""),
]

PHASE4 = [
    ("""or a string, or a
list of values (see *Lists*).""", """or a string, or a
list of values (see *Lists*), or «N»a function (see *Functions as values*)."""),
    ("`let fn print if then else and or not`;", "`let fn print if then else and or not`, «T»`in`;"),
    ("`+ - * / % ** == != < <= > >= = ( ) ,` and `[ ]`",
     "`+ - * / % ** == != < <= > >= = ( ) ,`, `[ ]` and «T»`=>`"),
    ("""expr      = "if" expr "then" expr "else" expr | or""",
     """expr      = "if" expr "then" expr "else" expr
          | "let" NAME "=" expr "in" expr
          | "fn" "(" [ NAME { "," NAME } ] ")" "=>" expr
          | or"""),
    ("""postfix   = atom { "[" expr "]" }
atom      = INTEGER | STRING | NAME | NAME "(" [ expr { "," expr } ] ")" | "(" expr ")"
          | "[" [ expr { "," expr } ] "]\"""",
     """postfix   = atom { "[" expr "]" | "(" [ expr { "," expr } ] ")" }
atom      = INTEGER | STRING | NAME | "(" expr ")" | "[" [ expr { "," expr } ] "]\""""),
    ("""  branch extends as far as possible.
""", """  branch extends as far as possible.
- «N»The same holds for `let NAME = e1 in e2` and `fn(PARAMS) => e`: they appear only where
  `expr` appears, and `e2` and `e` extend as far as possible. A line that starts with `let` is
  always a `let` statement, so `let x = 1 in x` is a syntax error at `in`; write
  `print let x = 1 in x`.
"""),
    ("""  the element, and `f(x)[1]` and `xs[0][1]` index the result.
""", """  the element, and `f(x)[1]` and `xs[0][1]` index the result.
- «N»A call may follow any atom, not only a name: `f(1)(2)`, `fs[0](3)` and
  `(fn(x) => x)(4)` are calls. Calls and indexing chain from left to right.
"""),
    ("""`int`, `push`, `slice`, `range`) used as the name in `let` or `fn` or as a parameter, at that name;""",
     """`int`, `push`, `slice`, `range`, «T»`map`, `filter`, `fold`, `sort`) used as the name in `let`,
  `fn` or «T»`let ... in`, or as a parameter, at that name;"""),
    ("- the same parameter name twice in one `fn`, at the second one.",
     "- the same parameter name twice in one `fn` («T»statement or anonymous function), at the\n  second one."),
    ("""  `print [1, "a b", [2, []]]` writes `[1, a b, [2, []]]`.
""", """  `print [1, "a b", [2, []]]` writes `[1, a b, [2, []]]`. «N»A function is written
  `<fn NAME>` when it was defined by `fn NAME(...)` or is a built-in, and `<fn>` when it is
  anonymous.
"""),
    ("""Inside a function body a name is looked up first
among that function's parameters, then among the globals **as they are when the call
happens**: a function sees later `let`s and may call functions defined after it, as long as
they exist by the time the call runs. Functions do not nest and are not values.""",
     """«C»A name is looked up first among the local names
visible where it is written (parameters, `let ... in` names and names captured by an
anonymous function; the innermost wins), then among the globals **as they are when the
lookup happens**, then among the built-ins. So a function sees later `let`s and may call
functions defined after it, as long as they exist by the time the call runs. Functions are
values (see *Functions as values*); `fn` statements do not nest."""),
    ("""A call `NAME(ARGS)` runs in this order:

1. NAME is looked up: not bound at all is `undefined name`; bound to anything that is
   not a function (an integer, a string, a list) is `not a function`.""",
     """A call `CALLEE(ARGS)` runs in this order:

1. «C»The callee is evaluated (usually it is a name: one that is not bound at all is
   `undefined name`); if its value is not a function, that is `not a function`."""),
    ("""A name used as a value that is not bound is `undefined name`; one bound to a function
(user-defined or built-in) is `not a value`. Operands""",
     """«C»A name that is not bound is `undefined name`. Function names and built-in names are
values like any other, so there is no longer a `not a value` error. Operands"""),
    ("""Each call of a user-defined function adds one level of depth while its body runs; the top
level is depth 0 and built-in calls do not count.""",
     """Each call of a user-defined function («T»named or anonymous) adds one level of depth while
its body runs; the top level is depth 0 and built-in calls do not count, «T»but the calls
that `map`, `filter`, `fold` and `sort` make to functions do."""),
    ("| `undefined name`, `not a value` for a name used as a value | the name |",
     "| `undefined name` for a name used as a value | the name |"),
    ("""any error inside a built-in (overflow, `type error`, `invalid integer`) | the called name |""",
     """any error inside a built-in (overflow, `type error`, `invalid integer`) | the called name; «T»when the callee is not a name written on its own (for example `f(1)(2)`, `xs[0](1)`, `(f)(1)`), the `(` that opens the argument list |"""),
    ("""## Call depth
""", """## Functions as values«H»

- `fn(PARAMS) => e` is an anonymous function. Evaluating it makes a function value; `e` is
  evaluated only when the function is called. Named functions (`fn NAME(...) = e`) and
  built-ins are function values too: after `let g = abs`, `g(-3)` is 3.
- An anonymous function **captures** the local names visible where it is written
  (parameters, `let ... in` names, names it captured itself) with the values they have when
  the `fn` expression is evaluated. Globals are not captured: they are looked up when used, as
  always. Named functions capture nothing, so they never see the caller's local names.
- `let NAME = e1 in e2` evaluates `e1`, then evaluates `e2` with NAME bound to that value.
  NAME is visible only inside `e2`; inside `e1`, NAME means whatever it meant outside.
- Functions can be passed, returned, stored in lists and printed, and `str` gives the same
  text as `print`. Arithmetic, ordering, conditions, `+`, `*`, indexing and `len` on a function
  are a `type error`.
- `==` and `!=` never compare functions: a function as either of two compared values is a
  `type error`. Two lists of different lengths, or a list and a value that is not a list, are
  unequal without looking at any element; otherwise the elements are compared pair by pair
  from the first by these same rules, stopping at the first unequal pair. So
  `[1, abs] == [2, abs]` is 0, but `[abs] == [abs]` is a `type error`.
- New built-ins. The function argument must be a function and the list argument a list, else
  `type error`. The function is called with the number of arguments shown; a function that
  expects a different number is `wrong number of arguments`. These errors are reported at the
  built-in's call position; errors raised inside the called function keep their own positions.

| Call | Result |
|---|---|
| `map(f, xs)` | the list of `f(x)` for each element `x` of `xs`, called in order |
| `filter(f, xs)` | the elements `x` of `xs`, in order, for which `f(x)` is non-zero; `f(x)` must be an integer, else `type error` |
| `fold(f, init, xs)` | `init` combined with each element in order, `f(f(f(init, x1), x2), x3)`; `init` when `xs` is empty |
| `sort(xs)`, `sort(xs, key)` | a new list of the elements of `xs` in ascending order, comparing the elements themselves or `key(x)` (called once per element, in order). The compared values must be all integers or all strings, else `type error`. Elements that compare equal keep their original order |

## Call depth
"""),
    ("""prints `[3, four, [5]] 3 5 [3, 6]`, then writes `error: 3:9: index out of range`.""",
     """prints `[3, four, [5]] 3 5 [3, 6]`, then writes `error: 3:9: index out of range`.

## Example with functions«H»

```
fn twice(f) = fn(x) => f(f(x))
let inc = fn(n) => n + 1
print twice(inc)(5), map(twice(abs), [-2, 3]), inc
print sort([3, -1, 2], abs), fold(fn(a, s) => a + len(s), 0, ["ab", "c"])
print inc(1, 2)
```

prints `7 [2, 3] <fn>` and `[-1, 2, 3] 3`, then writes
`error: 5:7: wrong number of arguments`."""),
]

PHASE5 = [
    ("""or a function (see *Functions as values*). Sections and rules marked **New in this version** are additions or changes; everything else
is unchanged from the previous version.""",
     """or a function (see *Functions as values*), or «N»a dictionary (see *Dictionaries*). Sections and rules marked **New in this version** are additions or changes; everything else
is unchanged from the previous version.«ONLY»

**Changed in this version**, besides the new dictionaries: (1) inside a list or a
dictionary, a string is now written quoted, so `print [1, "1"]` writes `[1, "1"]` instead
of `[1, 1]`; strings printed on their own are unchanged. (2) `==` and `!=` between values of
different kinds are now a `type error` instead of giving 0 (or 1), at any depth inside lists
and dictionaries. The rules below are marked where they changed.«/ONLY»"""),
    ("`[ ]` and `=>`", "`[ ]`, `=>` and «T»`{ } :`"),
    ("""atom      = INTEGER | STRING | NAME | "(" expr ")" | "[" [ expr { "," expr } ] "]\"""",
     """atom      = INTEGER | STRING | NAME | "(" expr ")" | "[" [ expr { "," expr } ] "]"
          | "{" [ expr ":" expr { "," expr ":" expr } ] "}\""""),
    ("`map`, `filter`, `fold`, `sort`) used as the name in `let`,",
     "`map`, `filter`, `fold`, `sort`, «T»`keys`, `values`,\n  `items`, `has`, `put`, `remove`) used as the name in `let`,"),
    ("""A list is written as `[`, its elements
  written the way `print` writes them and separated by `, ` (comma, space), then `]`:
  `print [1, "a b", [2, []]]` writes `[1, a b, [2, []]]`.""",
     """A list is written as `[`, its elements
  separated by `, ` (comma, space), then `]`. «C»Inside a list or a dictionary a string is
  written quoted: `"`, its characters with `\\` written as `\\\\`, `"` as `\\"`, a line feed as
  `\\n` and a tab as `\\t`, then `"`; every other character is written as it is. Other values
  are written the same way inside and outside. A string printed on its own (or given to
  `str`) is still written as it is, unquoted: `print [1, "a b", [2, []]], "a b"` writes
  `[1, "a b", [2, []]] a b`."""),
    ("""- `==` and `!=` accept any two values. Values of different kinds are never equal, so
  `1 == "1"` is 0 and `1 != "1"` is 1; this is not an error. Two strings are equal when they
  have the same code points.""",
     """- «C»`==` and `!=` compare two values of the same kind: two integers, two strings, two
  lists or two dictionaries. Comparing values of different kinds is a `type error` (it used to
  give 0 for `==`): `1 == "1"` and `"" != 0` are type errors. Two strings are equal when they
  have the same code points."""),
    ("""- `==` and `!=`: two lists are equal when they have the same length and their elements are
  equal pair by pair, by the same rules (so `[1] == ["1"]` is 0, and `[] == ""` is 0).""",
     """- `==` and `!=`: two lists are equal when they have the same length and their elements are
  equal pair by pair, by the same rules. «C»So `[1] == ["1"]` and `[] == ""` are now a
  `type error` (see *Functions as values* for the order in which elements are compared)."""),
    ("""Two lists of different lengths, or a list and a value that is not a list, are
  unequal without looking at any element; otherwise the elements are compared pair by pair
  from the first by these same rules, stopping at the first unequal pair. So
  `[1, abs] == [2, abs]` is 0, but `[abs] == [abs]` is a `type error`.""",
     """«C»Two lists of different lengths are unequal without looking at any
  element; otherwise the elements are compared pair by pair from the first by these same
  rules, stopping at the first unequal pair, so pairs after the first difference are never
  looked at: `[1, "a"] == [2, 3]` is 0, but `[1, "a"] == [1, 3]` is a `type error`. Likewise
  `[1, abs] == [2, abs]` is 0, but `[abs] == [abs]` is a `type error`."""),
    ("""## Call depth
""", """## Dictionaries«H»

- A dictionary maps keys to values, written `{k1: v1, k2: v2}`; `{}` is empty. Keys must be
  integers or strings; an integer key and a string key are always different keys (`1` and
  `"1"`). Values may be of any kind. The entries are evaluated left to right, each key and
  then its value. A key that is not an integer or a string is a `type error` at the `:` after
  it, raised before its value is evaluated. When a key appears twice, the entry keeps the
  position of its first appearance and takes the later value.
- A dictionary keeps its keys in insertion order. It is written `{`, its entries
  `KEY: VALUE` separated by `, ` (comma, space), then `}`, with keys and values written as
  they are inside a list: `print {"a": 1, 2: ["x"]}` writes `{"a": 1, 2: ["x"]}`.
- `d[k]` is the value stored for key `k`. A key that is not an integer or a string is a
  `type error`, and a key that is not in the dictionary is the runtime error
  `key not found`, both at the `[`. Negative integer keys are ordinary keys, not counted from
  the end.
- `==` and `!=` on two dictionaries: they are equal when they have the same keys and equal
  values for every key; the order of the keys does not matter. Dictionaries whose key sets
  differ are unequal without comparing any value; otherwise the values are compared in the
  left dictionary's key order, stopping at the first unequal pair.
- `len(d)` is the number of entries and `str(d)` the text `print` writes. Any other operator,
  a condition, indexing with a non-key, `sort`, `map`, `filter` or `fold` on a dictionary is a
  `type error`.
- Like lists, dictionaries are values: the built-ins below return new dictionaries and never
  change their argument. A first argument that is not a dictionary, or a key that is not an
  integer or a string, is a `type error`.

| Call | Result |
|---|---|
| `keys(d)` | the list of the keys, in order |
| `values(d)` | the list of the values, in key order |
| `items(d)` | the list of `[key, value]` pairs, in key order |
| `has(d, k)` | 1 if `k` is a key of `d`, else 0 |
| `put(d, k, v)` | a new dictionary: `d` with key `k` set to `v`; a key already present keeps its position, a new key goes last |
| `remove(d, k)` | a new dictionary: `d` without key `k`; unchanged if `k` is absent |

## Call depth
"""),
    ("| `index out of range`, `type error` of an indexing | the `[` |",
     "| `index out of range`, `type error` of an indexing, «T»`key not found` | the `[` |\n| «T»`type error` of a dictionary key in `{...}` | the `:` after the key |"),
    ("prints `[3, four, [5]] 3 5 [3, 6]`, then writes", "prints `[3, \"four\", [5]] 3 5 [3, 6]`, then writes"),
    ("""`error: 5:7: wrong number of arguments`.""", """`error: 5:7: wrong number of arguments`.

## Example with dictionaries«H»

```
let stock = {"apple": 3, "fig": 0}
let more = put(stock, "pear", 5)
print more, keys(more), stock["apple"]
print len(stock), stock == more, has(more, "pear")
print stock["kiwi"]
```

prints `{"apple": 3, "fig": 0, "pear": 5} ["apple", "fig", "pear"] 3` and `2 0 1`, then
writes `error: 5:12: key not found`."""),
]

PHASE6 = [
    ("or a dictionary (see *Dictionaries*).", """or a dictionary (see *Dictionaries*). «N»Statements
can form blocks that branch and loop, and `set` changes existing bindings (see *Blocks,
loops and set*)."""),
    ("`let fn print if then else and or not`, `in`;",
     "`let fn print if then else and or not`, `in`,\n    «T»`set while do for end break continue`;"),
    ("""          | "print" expr { "," expr }
expr      =""", """          | "print" expr { "," expr }
          | "set" NAME [ "[" expr "]" ] "=" expr
          | "if" expr "then" | "else" | "end"
          | "while" expr "do"
          | "for" NAME "in" expr "do"
          | "break" | "continue"
expr      ="""),
    ("""  `fn` or `let ... in`, or as a parameter, at that name;""",
     """  `fn`, `let ... in`, «T»`set` or `for`, or as a parameter, at that name;"""),
    ("""(parameters, `let ... in` names and names captured by an
anonymous function; the innermost wins)""", """(parameters, `let ... in` names, names captured by an
anonymous function and «T»names bound by `let` or `for` inside a block; the innermost wins)"""),
    ("""  (parameters, `let ... in` names, names it captured itself) with the values they have when""",
     """  (parameters, `let ... in` names, names it captured itself, «T»block-local names) with the
  values they have when"""),
    ("""that `map`, `filter`, `fold` and `sort` make to functions do.""",
     """that `map`, `filter`, `fold` and `sort` make to functions do. «T»Loops do not add depth."""),
    ("| `type error` of a condition | the `not`, `and`, `or` or `if` keyword |",
     "| `type error` of a condition | the `not`, `and`, `or` or `if` keyword |\n| «T»`type error` of a block condition or of a `for` value | the `if`, `while` or `for` keyword |"),
    ("| `undefined name` for a name used as a value | the name |",
     "| `undefined name` for a name used as a value, «T»or for the name after `set` | the name |"),
    ("`key not found` | the `[` |", "`key not found`, «T»the same errors of `set NAME[...]` | the `[` |"),
    ("""## Call depth
""", """## Blocks, loops and set«H»

Statements can span several lines as blocks:

```
if CONDITION then        while CONDITION do        for NAME in VALUE do
  statements               statements                statements
else                     end                       end
  statements
end
```

- `if C then` runs its lines up to its `else` (or its `end`) when `C` is non-zero, otherwise
  the lines between `else` and `end`, if there is an `else`. The line must end after `then`:
  `if c then x else y` is an expression and needs `print` or `let` in front; as a statement
  it is a syntax error at the token after `then`.
- `while C do` evaluates `C` and runs its lines while `C` is non-zero, evaluating `C` again
  before each round.
- `for NAME in V do` evaluates `V` once and runs its lines once per element: for a list, each
  element in order; for a string, each one-character string; for a dictionary, each key in
  order. Values never change, so the loop goes through what `V` was when it started, whatever
  its lines do.
- A condition must be an integer and `V` a list, a string or a dictionary, else `type error`
  at the `if`, `while` or `for` keyword.
- `break` leaves the innermost loop at once; `continue` ends the current round of the
  innermost loop (a `while` then evaluates its condition again). Both may sit inside `if`
  blocks within the loop.
- `else`, `end`, `break` and `continue` stand alone on their lines (a comment may follow).
  Blocks nest.

These are syntax errors, at the keyword named:

- an `else` that is not directly inside an `if` block, or a second `else` in one `if` block;
  an `end` with no block open; `break` or `continue` outside every `while` and `for`; a `fn`
  statement inside a block;
- a block still open at the end of the file, at the `if`, `while` or `for` that opened the
  innermost such block. It is found only at the end of the file, so it is reported only when
  no line has another syntax error.

Scopes:

- Each time a block's lines run (each round of a loop, the chosen part of an `if`) they get a
  fresh **block scope**. `let` inside a block binds the name in the current block scope: it is
  visible to the rest of the block and to blocks nested in it, hides any outer binding of the
  name meanwhile, and is gone when the block's lines finish. A second `let` of the name in the
  same block scope replaces it. `let` outside every block binds a global, as before.
- The `for` variable is bound in the block scope of each round.
- Named functions (always defined outside blocks) see only their parameters and the globals,
  never block-local names. Anonymous functions created in a block capture the block-local
  names with their values at that moment; a later `set` does not change what they captured.

`set`:

- `set NAME = e` changes an existing binding: the innermost block-local binding of NAME, or
  else the global one. NAME is looked up first; if it is not bound at all, that is
  `undefined name` at NAME. Then `e` is evaluated. `set` never creates a binding.
- `set NAME[i] = e` replaces one element. NAME is looked up first (as above), then `i` and
  then `e` are evaluated. If NAME holds a list, `i` follows the indexing rules (negative
  counts from the end; `index out of range`, `type error`); if it holds a dictionary, key `i`
  is set by the rules of `put` (a key not an integer or string is a `type error`); anything
  else is a `type error`. These errors are at the `[`. NAME is then bound to the changed copy:
  other names that held the same list or dictionary keep the old value, so after
  `let b = a` and `set a[0] = 9`, `b` is unchanged.

## Call depth
"""),
    ("""writes `error: 5:12: key not found`.""", """writes `error: 5:12: key not found`.

## Example with loops«H»

```
let seen = {}
for w in ["fig", "apple", "fig"] do
  if has(seen, w) then
    set seen[w] = seen[w] + 1
  else
    set seen[w] = 1
  end
end
let n = 0
while 1 do
  set n = n + 1
  if n == 3 then
    break
  end
end
print seen, n
set total = n
```

prints `{"fig": 2, "apple": 1} 3`, then writes `error: 17:5: undefined name`."""),
]

PHASES: dict[int, list[tuple[str, str]]] = {3: PHASE3, 4: PHASE4, 5: PHASE5, 6: PHASE6}


def render(text: str, current: bool) -> str:
    """Show or drop the markers; «ONLY»...«/ONLY» text appears only in its own phase."""
    text = re.sub(r"«ONLY»(.*?)«/ONLY»", r"\1" if current else "", text, flags=re.DOTALL)
    marks = {"«H»": " (New in this version)", "«N»": "**New in this version:** ",
             "«T»": "**new:** ", "«C»": "**Changed in this version:** "}
    for mark, shown in marks.items():
        text = text.replace(mark, shown if current else "")
    return text


def build(phase: int) -> str:
    text = (ROOT / "spec2" / "README.md").read_text()
    for old, new in UNMARK2:
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    for n in range(3, phase + 1):
        for old, new in PHASES[n]:
            old = render(old, False)
            assert text.count(old) == 1, (n, old)
            text = text.replace(old, render(new, n == phase))
    return text


if __name__ == "__main__":
    for n in sorted(PHASES):
        folder = ROOT / f"spec{n}"
        folder.mkdir(exist_ok=True)
        (folder / "README.md").write_text(build(n))
        print(f"spec{n}/README.md written")
