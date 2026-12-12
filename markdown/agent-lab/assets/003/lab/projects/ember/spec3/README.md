# ember

`ember` runs programs written in Ember, a tiny expression language. A value is a signed 64-bit
integer, between -9223372036854775808 and 9223372036854775807 inclusive, or a string, or **New in this version:** a
list of values (see *Lists*). Sections and rules marked **New in this version** are additions or changes; everything else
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
  - keywords, which are not names: `let fn print if then else and or not`;
  - symbols: `+ - * / % ** == != < <= > >= = ( ) ,` and **new:** `[ ]`
  - string literal: see *Strings* below.
- Any other character outside a comment or a string literal (including every non-ASCII
  character) is a syntax error at that character.

## Grammar

```
line      = [ statement ] END
statement = "let" NAME "=" expr
          | "fn" NAME "(" [ NAME { "," NAME } ] ")" "=" expr
          | "print" expr { "," expr }
expr      = "if" expr "then" expr "else" expr | or
or        = and { "or" and }
and       = not { "and" not }
not       = "not" not | compare
compare   = sum [ ( "==" | "!=" | "<" | "<=" | ">" | ">=" ) sum ]
sum       = product { ( "+" | "-" ) product }
product   = unary { ( "*" | "/" | "%" ) unary }
unary     = "-" unary | power
power     = postfix [ "**" unary ]
postfix   = atom { "[" expr "]" }
atom      = INTEGER | STRING | NAME | NAME "(" [ expr { "," expr } ] ")" | "(" expr ")"
          | "[" [ expr { "," expr } ] "]"
```

`END` is the end of the line (a comment is skipped). Blank and comment-only lines are
allowed. `{ }` means repeated zero or more times, `[ ]` optional. Binary operators in `{ }`
loops group to the left (`10 - 3 - 2` is 5). Consequences worth spelling out:

- An `if` expression may appear only where `expr` appears: as a whole statement expression,
  inside parentheses, as an argument, or as a condition or branch of another `if`. So
  `1 + if c then 2 else 3` is a syntax error; write `1 + (if c then 2 else 3)`. The `else`
  branch extends as far as possible.
- Comparisons do not chain: `a < b < c` is a syntax error at the second `<`.
- `**` groups to the right (`2 ** 3 ** 2` is 512) and binds tighter than a unary minus on its
  left (`-2 ** 2` is -4); its right side may start with a minus (`2 ** -1` parses).
- `not a == b` means `not (a == b)`; `1 + not 0` is a syntax error.
- **New in this version:** Indexing binds tighter than any operator: `-xs[0]` is `-(xs[0])`, `xs[0] ** 2` squares
  the element, and `f(x)[1]` and `xs[0][1]` index the result.

These are also syntax errors, at the token named:

- an integer literal greater than 9223372036854775807, at the literal. The minimum value
  therefore cannot be written as a literal: `-9223372036854775808` is unary minus applied to a
  literal that is too large. Write `-9223372036854775807 - 1`.
- a built-in function name (`abs`, `min`, `max`, `gcd`, `len`, `str`,
  `int`, **new:** `push`, `slice`, `range`) used as the name in `let` or `fn` or as a parameter, at that name;
- the same parameter name twice in one `fn`, at the second one.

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
  turned into the characters they stand for. **New in this version:** A list is written as `[`, its elements
  written the way `print` writes them and separated by `, ` (comma, space), then `]`:
  `print [1, "a b", [2, []]]` writes `[1, a b, [2, []]]`.

There is one global namespace for values and functions. `let` and `fn` may rebind any name,
replacing the old binding whatever its kind. Inside a function body a name is looked up first
among that function's parameters, then among the globals **as they are when the call
happens**: a function sees later `let`s and may call functions defined after it, as long as
they exist by the time the call runs. Functions do not nest and are not values.

A call `NAME(ARGS)` runs in this order:

1. NAME is looked up: not bound at all is `undefined name`; bound to anything that is
   not a function (an integer, a string, a list) is `not a function`.
2. The arguments are evaluated left to right.
3. A wrong number of arguments is `wrong number of arguments`.
4. The call depth is checked (see below), then the body is evaluated with the parameters
   bound to the arguments.

A name used as a value that is not bound is `undefined name`; one bound to a function
(user-defined or built-in) is `not a value`. Operands are evaluated left to right: the left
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
- `==` and `!=` accept any two values. Values of different kinds are never equal, so
  `1 == "1"` is 0 and `1 != "1"` is 1; this is not an error. Two strings are equal when they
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

## Lists (New in this version)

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

Each call of a user-defined function adds one level of depth while its body runs; the top
level is depth 0 and built-in calls do not count. A call that would make the depth greater
than 10000 is the runtime error `recursion limit`, so a recursion 10000 calls deep must work.
Expressions may nest parentheses, **new:** list brackets, `not` and unary minus at least 1000
levels deep, and a line may hold at least 10000 operators; these must work too.

## Runtime errors

Output already printed stays on standard output. Then standard error gets
`error: LINE:COL: message` (message text up to you) and the exit code is 1. The position is:

| Error | Position |
|---|---|
| `integer overflow` from an operator, `division by zero`, `negative exponent` | the operator (for unary minus, the `-`) |
| `type error`, `negative repeat count`, `string too long`, **new:** `list too long` from an operator | the operator |
| **new:** `index out of range`, `type error` of an indexing | the `[` |
| `type error` of a condition | the `not`, `and`, `or` or `if` keyword |
| `undefined name`, `not a value` for a name used as a value | the name |
| any error of a call: `undefined name`, `not a function`, `wrong number of arguments`, `recursion limit`, any error inside a built-in (overflow, `type error`, `invalid integer`) | the called name |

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

## Example with lists (New in this version)

```
let xs = [3, "four", [5]]
print xs, len(xs), xs[-1][0], push(slice(xs, 0, 1), 6)
print xs[3]
```

prints `[3, four, [5]] 3 5 [3, 6]`, then writes `error: 3:9: index out of range`.
