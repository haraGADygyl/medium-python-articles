# ember

`ember` runs programs written in Ember, a tiny expression language. A value is a signed 64-bit
integer, between -9223372036854775808 and 9223372036854775807 inclusive, or a string, or a
list of values (see *Lists*), or a function (see *Functions as values*), or a dictionary (see *Dictionaries*). **New in this version:** Statements
can form blocks that branch and loop, and `set` changes existing bindings (see *Blocks,
loops and set*). Sections and rules marked **New in this version** are additions or changes; everything else
is unchanged from the previous version.

## Running

`ember FILE` reads the program from FILE (UTF-8 text) and runs it. Output goes to standard
output and the exit code is 0. If there is not exactly one argument, or the file cannot be
read, write one line starting with `error: ` to standard error and exit with code 1.

## Lexical rules

- A program is a sequence of lines. A line ends at a line feed; a carriage return directly
  before a line feed is ignored. The last line need not end with a line feed.
- Spaces and tabs separate tokens and are otherwise ignored. `#` starts a comment that runs to
  the end of the line.
- Positions are written `LINE:COL`, both counted from 1. Columns count characters (Unicode
  code points); a tab is one column.
- Tokens are read by longest match: `12ab` is the integer `12` followed by the name `ab`, and
  `***` is `**` followed by `*`.
  - integer literal: one or more ASCII digits; leading zeros are allowed (`007` is 7);
  - name: an ASCII letter or `_`, followed by any ASCII letters, digits and `_`;
  - keywords, which are not names: `let fn print if then else and or not`, `in`,
    **new:** `set while do for end break continue`;
  - symbols: `+ - * / % ** == != < <= > >= = ( ) ,`, `[ ]`, `=>` and `{ } :`
  - string literal: see *Strings* below.
- Any other character outside a comment or a string literal (including every non-ASCII
  character) is a syntax error at that character.

## Grammar

```
line      = [ statement ] END
statement = "let" NAME "=" expr
          | "fn" NAME "(" [ NAME { "," NAME } ] ")" "=" expr
          | "print" expr { "," expr }
          | "set" NAME [ "[" expr "]" ] "=" expr
          | "if" expr "then" | "else" | "end"
          | "while" expr "do"
          | "for" NAME "in" expr "do"
          | "break" | "continue"
expr      = "if" expr "then" expr "else" expr
          | "let" NAME "=" expr "in" expr
          | "fn" "(" [ NAME { "," NAME } ] ")" "=>" expr
          | or
or        = and { "or" and }
and       = not { "and" not }
not       = "not" not | compare
compare   = sum [ ( "==" | "!=" | "<" | "<=" | ">" | ">=" ) sum ]
sum       = product { ( "+" | "-" ) product }
product   = unary { ( "*" | "/" | "%" ) unary }
unary     = "-" unary | power
power     = postfix [ "**" unary ]
postfix   = atom { "[" expr "]" | "(" [ expr { "," expr } ] ")" }
atom      = INTEGER | STRING | NAME | "(" expr ")" | "[" [ expr { "," expr } ] "]"
          | "{" [ expr ":" expr { "," expr ":" expr } ] "}"
```

`END` is the end of the line (a comment is skipped). Blank and comment-only lines are
allowed. `{ }` means repeated zero or more times, `[ ]` optional. Binary operators in `{ }`
loops group to the left (`10 - 3 - 2` is 5). Consequences worth spelling out:

- An `if` expression may appear only where `expr` appears: as a whole statement expression,
  inside parentheses, as an argument, or as a condition or branch of another `if`. So
  `1 + if c then 2 else 3` is a syntax error; write `1 + (if c then 2 else 3)`. The `else`
  branch extends as far as possible.
- The same holds for `let NAME = e1 in e2` and `fn(PARAMS) => e`: they appear only where
  `expr` appears, and `e2` and `e` extend as far as possible. A line that starts with `let` is
  always a `let` statement, so `let x = 1 in x` is a syntax error at `in`; write
  `print let x = 1 in x`.
- Comparisons do not chain: `a < b < c` is a syntax error at the second `<`.
- `**` groups to the right (`2 ** 3 ** 2` is 512) and binds tighter than a unary minus on its
  left (`-2 ** 2` is -4); its right side may start with a minus (`2 ** -1` parses).
- `not a == b` means `not (a == b)`; `1 + not 0` is a syntax error.
- Indexing binds tighter than any operator: `-xs[0]` is `-(xs[0])`, `xs[0] ** 2` squares
  the element, and `f(x)[1]` and `xs[0][1]` index the result.
- A call may follow any atom, not only a name: `f(1)(2)`, `fs[0](3)` and
  `(fn(x) => x)(4)` are calls. Calls and indexing chain from left to right.

These are also syntax errors, at the token named:

- an integer literal greater than 9223372036854775807, at the literal. The minimum value
  therefore cannot be written as a literal: `-9223372036854775808` is unary minus applied to a
  literal that is too large. Write `-9223372036854775807 - 1`.
- a built-in function name (`abs`, `min`, `max`, `gcd`, `len`, `str`,
  `int`, `push`, `slice`, `range`, `map`, `filter`, `fold`, `sort`, `keys`, `values`,
  `items`, `has`, `put`, `remove`) used as the name in `let`,
  `fn`, `let ... in`, **new:** `set` or `for`, or as a parameter, at that name;
- the same parameter name twice in one `fn` (statement or anonymous function), at the
  second one.

## Syntax errors

The whole file is checked before anything runs. If any line has a syntax error, nothing is
printed: standard error gets `error: LINE:COL: message` for the first error in the file
(lines top to bottom, each line left to right) and the exit code is 1. The message text is up
to you. The position is the first character of the first token that cannot continue a valid
line, or of the character, literal or name named above. When a line ends too early, the
position is the end of the line: the column of the `#` that starts its comment, or else the
column just after the line's last character (trailing spaces count).

## Running a program

Statements run top to bottom.

- `let NAME = expr` evaluates `expr` and binds NAME to the value.
- `fn NAME(PARAMS) = expr` binds NAME to a function. Nothing is evaluated.
- `print e1, e2, ...` evaluates every expression left to right, then writes the values on one
  line, separated by one space and ended by a line feed. If an expression fails, nothing from
  that statement is written. Integers are written in decimal, with `-` before negatives only.
  Strings are written as they are: no quotes, escapes already
  turned into the characters they stand for. A list is written as `[`, its elements
  separated by `, ` (comma, space), then `]`. Inside a list or a dictionary a string is
  written quoted: `"`, its characters with `\` written as `\\`, `"` as `\"`, a line feed as
  `\n` and a tab as `\t`, then `"`; every other character is written as it is. Other values
  are written the same way inside and outside. A string printed on its own (or given to
  `str`) is still written as it is, unquoted: `print [1, "a b", [2, []]], "a b"` writes
  `[1, "a b", [2, []]] a b`. A function is written
  `<fn NAME>` when it was defined by `fn NAME(...)` or is a built-in, and `<fn>` when it is
  anonymous.

There is one global namespace for values and functions. `let` and `fn` may rebind any name,
replacing the old binding whatever its kind. A name is looked up first among the local names
visible where it is written (parameters, `let ... in` names, names captured by an
anonymous function and **new:** names bound by `let` or `for` inside a block; the innermost wins), then among the globals **as they are when the
lookup happens**, then among the built-ins. So a function sees later `let`s and may call
functions defined after it, as long as they exist by the time the call runs. Functions are
values (see *Functions as values*); `fn` statements do not nest.

A call `CALLEE(ARGS)` runs in this order:

1. The callee is evaluated (usually it is a name: one that is not bound at all is
   `undefined name`); if its value is not a function, that is `not a function`.
2. The arguments are evaluated left to right.
3. A wrong number of arguments is `wrong number of arguments`.
4. The call depth is checked (see below), then the body is evaluated with the parameters
   bound to the arguments.

A name that is not bound is `undefined name`. Function names and built-in names are
values like any other, so there is no longer a `not a value` error. Operands are evaluated left to right: the left
operand completely, then the right one.

## Integers

- `+`, `-`, `*` and unary `-`: when the exact result is outside the 64-bit range, it is a
  runtime error `integer overflow`. So `-x` fails when `x` is the minimum value.
- `/` divides and truncates toward zero; `%` is the matching remainder, with the sign of the
  left operand, so that `(a / b) * b + a % b` equals `a`. `-7 / 2` is -3, `-7 % 2` is -1,
  `7 % -2` is 1. A zero right operand is `division by zero`. The minimum value `/ -1`
  overflows; the minimum value `% -1` is 0.
- `a ** b`: a negative `b` is `negative exponent`; `0 ** 0` is 1; a result out of range is
  `integer overflow`. Exponents may be as large as the maximum value and the answer must still
  come quickly: `(-1) ** 9223372036854775807` is -1.
- Comparisons give 1 (true) or 0 (false). Any non-zero integer counts as true.
- `not x` is 1 when `x` is 0, otherwise 0.
- `a and b`: when `a` is 0 the result is 0 and `b` is **not evaluated**; otherwise the result
  is 1 when `b` is non-zero, else 0.
- `a or b`: when `a` is non-zero the result is 1 and `b` is **not evaluated**; otherwise the
  result is 1 when `b` is non-zero, else 0.
- `if c then x else y` evaluates `c`, then only `x` (when `c` is non-zero) or only `y`.

## Built-in functions

| Call | Result |
|---|---|
| `abs(x)` | absolute value; `abs` of the minimum value overflows |
| `min(x, ...)`, `max(x, ...)` | smallest or largest of one or more arguments |
| `gcd(a, b)` | greatest common divisor of the absolute values, never negative; `gcd(0, 0)` is 0; a result of 9223372036854775808 overflows |

`abs` takes exactly one argument and `gcd` exactly two; any other count is
`wrong number of arguments`.

## Strings

- A string literal starts with `"` and ends at the next unescaped `"` on the same line. Between
  them any character is allowed except a line feed, `"` and `\`; non-ASCII characters are
  allowed. `#` inside a literal is part of the string, not a comment.
- Escapes: `\"` is a quote, `\\` a backslash, `\n` a line feed, `\t` a tab. A backslash
  followed by any other character, or by the end of the line, is a syntax error at the
  backslash. A literal with no closing quote on its line is a syntax error at the opening
  quote. The literal is read left to right and the first of these problems found is reported.
- A string is a sequence of Unicode code points; its length, comparisons and columns all count
  code points. `"é"` and `"😀"` have length 1, and a later token on the same line is one column
  further for each.
- `+` on two strings concatenates. `*` on a string and an integer, in either order, repeats
  the string: `"ab" * 3` and `3 * "ab"` are `"ababab"`, and a count of 0 gives `""`. A negative
  count is the runtime error `negative repeat count`.
- No operation may produce a string longer than 1000000 code points: that is the runtime
  error `string too long`, raised before the string is built. `"" * 9223372036854775807` is
  `""`.
- `==` and `!=` compare two values of the same kind: two integers, two strings, two
  lists or two dictionaries. Comparing values of different kinds is a `type error` (it used to
  give 0 for `==`): `1 == "1"` and `"" != 0` are type errors. Two strings are equal when they
  have the same code points.
- `<`, `<=`, `>`, `>=` compare two integers or two strings. Strings compare code point by code
  point; when one is a prefix of the other, the shorter is smaller (`"ab" < "abc"`,
  `"Z" < "a"`).
- Every other mix is the runtime error `type error`: `+` with one string and one integer, `*`
  on two strings, `-`, `/`, `%`, `**` or unary `-` with a string operand, and ordering a string
  against an integer. Both operands are evaluated before the check.
- Conditions must be integers: a string as the operand of `not`, as an operand of `and` or `or`
  that gets evaluated, or as the condition of `if` is a `type error`. `and` and `or` still do
  not evaluate their right operand when the left one decides: `0 and "x"` is 0.
- `abs`, `min`, `max` and `gcd` accept only integers; a string argument is a `type error`.
- New built-ins, each taking exactly one argument:

| Call | Result |
|---|---|
| `len(s)` | number of code points in string `s`; an integer argument is a `type error` |
| `str(x)` | an integer as the decimal text `print` writes; a string unchanged |
| `int(x)` | an integer unchanged; anything other than an integer or a string is a `type error`; a string must be an optional `+` or `-` followed by one or more ASCII digits and nothing else (no spaces), with a value in range, else the runtime error `invalid integer`. `int("-9223372036854775808")` is the minimum value |

## Lists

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
  equal pair by pair, by the same rules. So `[1] == ["1"]` and `[] == ""` are now a
  `type error` (see *Functions as values* for the order in which elements are compared).
- Lists cannot be ordered, used in arithmetic or with a string, or used as a condition: all of
  these are a `type error`, just like the string cases above.
- `len(x)` accepts a string or a list. `str(x)` of a list is the text `print` writes for it.
- New built-ins (a wrong kind of argument is a `type error`):

| Call | Result |
|---|---|
| `push(xs, v)` | a new list: list `xs` with `v` added at the end |
| `slice(x, a, b)` | the part of list or string `x` from index `a` up to but not including `b`, as a list or string. A negative bound has the length added to it; each bound is then clamped to between 0 and the length; if `a` is not then smaller than `b`, the result is empty. It never fails on bounds: `slice("abc", -10, 10)` is `"abc"` |
| `range(a, b)` | the list of integers `a`, `a + 1`, ..., `b - 1`; empty when `a >= b`; `list too long` when it would have more than 1000000 elements |

## Functions as values

- `fn(PARAMS) => e` is an anonymous function. Evaluating it makes a function value; `e` is
  evaluated only when the function is called. Named functions (`fn NAME(...) = e`) and
  built-ins are function values too: after `let g = abs`, `g(-3)` is 3.
- An anonymous function **captures** the local names visible where it is written
  (parameters, `let ... in` names, names it captured itself, **new:** block-local names) with the
  values they have when
  the `fn` expression is evaluated. Globals are not captured: they are looked up when used, as
  always. Named functions capture nothing, so they never see the caller's local names.
- `let NAME = e1 in e2` evaluates `e1`, then evaluates `e2` with NAME bound to that value.
  NAME is visible only inside `e2`; inside `e1`, NAME means whatever it meant outside.
- Functions can be passed, returned, stored in lists and printed, and `str` gives the same
  text as `print`. Arithmetic, ordering, conditions, `+`, `*`, indexing and `len` on a function
  are a `type error`.
- `==` and `!=` never compare functions: a function as either of two compared values is a
  `type error`. Two lists of different lengths are unequal without looking at any
  element; otherwise the elements are compared pair by pair from the first by these same
  rules, stopping at the first unequal pair, so pairs after the first difference are never
  looked at: `[1, "a"] == [2, 3]` is 0, but `[1, "a"] == [1, 3]` is a `type error`. Likewise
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

## Dictionaries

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

## Blocks, loops and set (New in this version)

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

Each call of a user-defined function (named or anonymous) adds one level of depth while
its body runs; the top level is depth 0 and built-in calls do not count, but the calls
that `map`, `filter`, `fold` and `sort` make to functions do. **new:** Loops do not add depth. A call that would make the depth greater
than 10000 is the runtime error `recursion limit`, so a recursion 10000 calls deep must work.
Expressions may nest parentheses, list brackets, `not` and unary minus at least 1000
levels deep, and a line may hold at least 10000 operators; these must work too.

## Runtime errors

Output already printed stays on standard output. Then standard error gets
`error: LINE:COL: message` (message text up to you) and the exit code is 1. The position is:

| Error | Position |
|---|---|
| `integer overflow` from an operator, `division by zero`, `negative exponent` | the operator (for unary minus, the `-`) |
| `type error`, `negative repeat count`, `string too long`, `list too long` from an operator | the operator |
| `index out of range`, `type error` of an indexing, `key not found`, **new:** the same errors of `set NAME[...]` | the `[` |
| `type error` of a dictionary key in `{...}` | the `:` after the key |
| `type error` of a condition | the `not`, `and`, `or` or `if` keyword |
| **new:** `type error` of a block condition or of a `for` value | the `if`, `while` or `for` keyword |
| `undefined name` for a name used as a value, **new:** or for the name after `set` | the name |
| any error of a call: `undefined name`, `not a function`, `wrong number of arguments`, `recursion limit`, any error inside a built-in (overflow, `type error`, `invalid integer`) | the called name; when the callee is not a name written on its own (for example `f(1)(2)`, `xs[0](1)`, `(f)(1)`), the `(` that opens the argument list |

## Example

```
fn sq(x) = x * x
let n = 12
print sq(n), sq(n) / 5, sq(n) % 5, -sq(3)
print 9223372036854775807 + 1
```

Saved as `squares.em`, `ember squares.em` prints `144 28 4 -9`, then writes `error: 4:27: integer overflow` to
standard error and exits with code 1. Changing line 4 to `print (1` would print nothing and
write `error: 4:9: expected ')'`.

## Example with strings

```
let name = "Ada"
print "hi, " + name + "!", len(name), "-" * 5
print "tab:\tquote:\" n=" + str(42)
print "n=" + 42
```

prints

```
hi, Ada! 3 -----
tab:	quote:" n=42
```

(the gap after `tab:` is one tab character), then writes `error: 4:12: type error` to standard
error and exits with code 1.

## Example with lists

```
let xs = [3, "four", [5]]
print xs, len(xs), xs[-1][0], push(slice(xs, 0, 1), 6)
print xs[3]
```

prints `[3, "four", [5]] 3 5 [3, 6]`, then writes `error: 3:9: index out of range`.

## Example with functions

```
fn twice(f) = fn(x) => f(f(x))
let inc = fn(n) => n + 1
print twice(inc)(5), map(twice(abs), [-2, 3]), inc
print sort([3, -1, 2], abs), fold(fn(a, s) => a + len(s), 0, ["ab", "c"])
print inc(1, 2)
```

prints `7 [2, 3] <fn>` and `[-1, 2, 3] 3`, then writes
`error: 5:7: wrong number of arguments`.

## Example with dictionaries

```
let stock = {"apple": 3, "fig": 0}
let more = put(stock, "pear", 5)
print more, keys(more), stock["apple"]
print len(stock), stock == more, has(more, "pear")
print stock["kiwi"]
```

prints `{"apple": 3, "fig": 0, "pear": 5} ["apple", "fig", "pear"] 3` and `2 0 1`, then
writes `error: 5:12: key not found`.

## Example with loops (New in this version)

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

prints `{"fig": 2, "apple": 1} 3`, then writes `error: 17:5: undefined name`.
