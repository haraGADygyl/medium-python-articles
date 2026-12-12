"""Sample bad solution: regression: the new executor writes each print value as soon as it is evaluated."""

from __future__ import annotations

import sys
import threading
from dataclasses import dataclass
from typing import Callable

INT_MIN = -(1 << 63)
INT_MAX = (1 << 63) - 1
MAX_DEPTH = 10_000
MAX_STRING = 1_000_000
MAX_LIST = 1_000_000
KEYWORDS = frozenset({
    "let", "fn", "print", "if", "then", "else", "and", "or", "not", "in",
    "set", "while", "do", "for", "end", "break", "continue",
})
SYMBOLS = (
    "**", "==", "!=", "<=", ">=", "=>", "+", "-", "*", "/", "%", "<", ">", "=", "(", ")", ",", "[", "]",
    "{", "}", ":",
)
COMPARISONS = frozenset({"==", "!=", "<", "<=", ">", ">="})
ESCAPES = {'"': '"', "\\": "\\", "n": "\n", "t": "\t"}


class EmberError(Exception):
    def __init__(self, line: int, col: int, message: str) -> None:
        super().__init__(message)
        self.line = line
        self.col = col
        self.message = message


# ---------------------------------------------------------------- lexer


@dataclass(frozen=True, slots=True)
class Token:
    # kind: "int", "str" (text is the decoded value), "name", "kw", "sym", "end",
    # or "bad" (text is the error message)
    kind: str
    text: str
    line: int
    col: int


def is_name_start(ch: str) -> bool:
    return ch == "_" or ("a" <= ch <= "z") or ("A" <= ch <= "Z")


def is_name_char(ch: str) -> bool:
    return is_name_start(ch) or ("0" <= ch <= "9")


def read_string(text: str, start: int, line: int) -> tuple[Token, int]:
    """Read the literal whose opening quote is text[start]; return it and the index after it."""
    chars: list[str] = []
    i = start + 1
    while i < len(text):
        ch = text[i]
        if ch == '"':
            return Token("str", "".join(chars), line, start + 1), i + 1
        if ch == "\\":
            escaped = ESCAPES.get(text[i + 1]) if i + 1 < len(text) else None
            if escaped is None:
                return Token("bad", "invalid escape", line, i + 1), len(text)
            chars.append(escaped)
            i += 2
        else:
            chars.append(ch)
            i += 1
    return Token("bad", "unterminated string", line, start + 1), len(text)


def tokenize_line(text: str, line: int) -> list[Token]:
    """Tokens of one line, ending with an "end" token, or with a "bad" token at a lexical error."""
    tokens: list[Token] = []
    i = 0
    while i < len(text):
        ch = text[i]
        col = i + 1
        if ch in " \t":
            i += 1
        elif ch == "#":
            break
        elif ch == '"':
            tok, i = read_string(text, i, line)
            tokens.append(tok)
            if tok.kind == "bad":
                return tokens
        elif "0" <= ch <= "9":
            start = i
            while i < len(text) and "0" <= text[i] <= "9":
                i += 1
            tokens.append(Token("int", text[start:i], line, col))
        elif is_name_start(ch):
            start = i
            while i < len(text) and is_name_char(text[i]):
                i += 1
            word = text[start:i]
            tokens.append(Token("kw" if word in KEYWORDS else "name", word, line, col))
        else:
            symbol = next((s for s in SYMBOLS if text.startswith(s, i)), None)
            if symbol is None:
                tokens.append(Token("bad", f"unexpected character {ch!r}", line, col))
                return tokens
            tokens.append(Token("sym", symbol, line, col))
            i += len(symbol)
    tokens.append(Token("end", "", line, i + 1))
    return tokens


# ---------------------------------------------------------------- values and runtime

type Key = int | str
type Value = int | str | list[Value] | dict[Key, Value] | Closure | Builtin


@dataclass(eq=False, slots=True)
class Closure:
    """A user-defined function: named by a fn statement, or anonymous with captured locals."""

    name: str | None
    params: list[str]
    body: Node
    captured: dict[str, Value] | None


@dataclass(slots=True)
class Builtin:
    name: str
    min_args: int
    max_args: int | None
    apply: Callable[[Runtime, list[Value], Token], Value]


Locals = dict[str, Value] | None


class Runtime:
    def __init__(self) -> None:
        self.globals: dict[str, Value] = {}
        self.depth = 0


def fail(tok: Token, message: str) -> EmberError:
    return EmberError(tok.line, tok.col, message)


def checked(value: int, tok: Token) -> int:
    if not INT_MIN <= value <= INT_MAX:
        raise fail(tok, "integer overflow")
    return value


def integer(value: Value, tok: Token) -> int:
    if not isinstance(value, int):
        raise fail(tok, "type error")
    return value


DISPLAY_ESCAPES = str.maketrans({"\\": "\\\\", '"': '\\"', "\n": "\\n", "\t": "\\t"})


def show(value: Value, inside: bool = False) -> str:
    """The text print writes for a value; strings inside lists and dictionaries are quoted."""
    if isinstance(value, str):
        return '"' + value.translate(DISPLAY_ESCAPES) + '"' if inside else value
    if isinstance(value, list):
        return "[" + ", ".join(show(item, True) for item in value) + "]"
    if isinstance(value, dict):
        entries = (f"{show(k, True)}: {show(v, True)}" for k, v in value.items())
        return "{" + ", ".join(entries) + "}"
    if isinstance(value, Closure):
        return "<fn>" if value.name is None else f"<fn {value.name}>"
    if isinstance(value, Builtin):
        return f"<fn {value.name}>"
    return str(value)


def function(value: Value, tok: Token) -> Closure | Builtin:
    if not isinstance(value, (Closure, Builtin)):
        raise fail(tok, "type error")
    return value


def call_function(rt: Runtime, target: Closure | Builtin, args: list[Value], tok: Token) -> Value:
    """Call a function value with evaluated arguments; errors are reported at tok."""
    if isinstance(target, Builtin):
        if len(args) < target.min_args or (
            target.max_args is not None and len(args) > target.max_args
        ):
            raise fail(tok, f"wrong number of arguments to {target.name}")
        return target.apply(rt, args, tok)
    if len(args) != len(target.params):
        raise fail(tok, "wrong number of arguments")
    if rt.depth >= MAX_DEPTH:
        raise fail(tok, "recursion limit")
    scope = dict(target.captured) if target.captured else {}
    scope.update(zip(target.params, args))
    rt.depth += 1
    result = target.body.eval(rt, scope)
    rt.depth -= 1
    return result


def builtin_map(rt: Runtime, args: list[Value], tok: Token) -> Value:
    target, xs = function(args[0], tok), items(args[1], tok)
    return [call_function(rt, target, [x], tok) for x in xs]


def builtin_filter(rt: Runtime, args: list[Value], tok: Token) -> Value:
    target, xs = function(args[0], tok), items(args[1], tok)
    return [x for x in xs if integer(call_function(rt, target, [x], tok), tok) != 0]


def builtin_fold(rt: Runtime, args: list[Value], tok: Token) -> Value:
    target, acc, xs = function(args[0], tok), args[1], items(args[2], tok)
    for x in xs:
        acc = call_function(rt, target, [acc, x], tok)
    return acc


def builtin_sort(rt: Runtime, args: list[Value], tok: Token) -> Value:
    """Stable ascending sort of a list, by the elements or by key(element)."""
    xs = items(args[0], tok)
    keys = xs
    if len(args) == 2:
        key = function(args[1], tok)
        keys = [call_function(rt, key, [x], tok) for x in xs]
    int_keys = [k for k in keys if isinstance(k, int)]
    str_keys = [k for k in keys if isinstance(k, str)]
    if len(int_keys) == len(keys):
        order = sorted(range(len(xs)), key=int_keys.__getitem__)
    elif len(str_keys) == len(keys):
        order = sorted(range(len(xs)), key=str_keys.__getitem__)
    else:
        raise fail(tok, "type error")
    return [xs[i] for i in order]


def kind(value: Value) -> str:
    if isinstance(value, (Closure, Builtin)):
        return "function"
    return type(value).__name__


def equal(a: Value, b: Value, tok: Token) -> bool:
    """== on two values of one kind: containers element by element, stopping at the first
    unequal pair; functions and values of different kinds are a type error."""
    if kind(a) != kind(b) or kind(a) == "function":
        raise fail(tok, "type error")
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(equal(x, y, tok) for x, y in zip(a, b))
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(equal(v, b[k], tok) for k, v in a.items())
    return a == b


def text(value: Value, tok: Token) -> str:
    if not isinstance(value, str):
        raise fail(tok, "type error")
    return value


def items(value: Value, tok: Token) -> list[Value]:
    if not isinstance(value, list):
        raise fail(tok, "type error")
    return value


def sized(result: list[Value], tok: Token) -> list[Value]:
    if len(result) > MAX_LIST:
        raise fail(tok, "list too long")
    return result


def builtin_abs(rt: Runtime, args: list[Value], tok: Token) -> Value:
    return checked(abs(integer(args[0], tok)), tok)


def builtin_min(rt: Runtime, args: list[Value], tok: Token) -> Value:
    return min(integer(arg, tok) for arg in args)


def builtin_max(rt: Runtime, args: list[Value], tok: Token) -> Value:
    return max(integer(arg, tok) for arg in args)


def builtin_gcd(rt: Runtime, args: list[Value], tok: Token) -> Value:
    a, b = abs(integer(args[0], tok)), abs(integer(args[1], tok))
    while b:
        a, b = b, a % b
    return checked(a, tok)


def builtin_len(rt: Runtime, args: list[Value], tok: Token) -> Value:
    value = args[0]
    if not isinstance(value, (str, list, dict)):
        raise fail(tok, "type error")
    return len(value)


def table(value: Value, tok: Token) -> dict[Key, Value]:
    if not isinstance(value, dict):
        raise fail(tok, "type error")
    return value


def key(value: Value, tok: Token) -> Key:
    if not isinstance(value, (int, str)):
        raise fail(tok, "type error")
    return value


def builtin_keys(rt: Runtime, args: list[Value], tok: Token) -> Value:
    return list(table(args[0], tok))


def builtin_values(rt: Runtime, args: list[Value], tok: Token) -> Value:
    return list(table(args[0], tok).values())


def builtin_items(rt: Runtime, args: list[Value], tok: Token) -> Value:
    return [[k, v] for k, v in table(args[0], tok).items()]


def builtin_has(rt: Runtime, args: list[Value], tok: Token) -> Value:
    return int(key(args[1], tok) in table(args[0], tok))


def builtin_put(rt: Runtime, args: list[Value], tok: Token) -> Value:
    result = dict(table(args[0], tok))
    result[key(args[1], tok)] = args[2]
    return result


def builtin_remove(rt: Runtime, args: list[Value], tok: Token) -> Value:
    result = dict(table(args[0], tok))
    result.pop(key(args[1], tok), None)
    return result


def builtin_push(rt: Runtime, args: list[Value], tok: Token) -> Value:
    return sized(items(args[0], tok) + [args[1]], tok)


def clamp_bound(bound: int, length: int) -> int:
    if bound < 0:
        bound += length
    return min(max(bound, 0), length)


def builtin_slice(rt: Runtime, args: list[Value], tok: Token) -> Value:
    value = args[0]
    if not isinstance(value, (str, list)):
        raise fail(tok, "type error")
    start = clamp_bound(integer(args[1], tok), len(value))
    end = clamp_bound(integer(args[2], tok), len(value))
    return value[start:end] if start < end else value[:0]


def builtin_range(rt: Runtime, args: list[Value], tok: Token) -> Value:
    start, end = integer(args[0], tok), integer(args[1], tok)
    if end - start > MAX_LIST:
        raise fail(tok, "list too long")
    return list(range(start, end))


def builtin_str(rt: Runtime, args: list[Value], tok: Token) -> Value:
    return show(args[0])


def builtin_int(rt: Runtime, args: list[Value], tok: Token) -> Value:
    value = args[0]
    if isinstance(value, int):
        return value
    value = text(value, tok)
    digits = value[1:] if value[:1] in ("+", "-") else value
    if not digits or any(not "0" <= ch <= "9" for ch in digits):
        raise fail(tok, f"invalid integer {value!r}")
    number = int(value)
    if not INT_MIN <= number <= INT_MAX:
        raise fail(tok, f"invalid integer {value!r}")
    return number


BUILTINS: dict[str, Builtin] = {
    "abs": Builtin("abs", 1, 1, builtin_abs),
    "min": Builtin("min", 1, None, builtin_min),
    "max": Builtin("max", 1, None, builtin_max),
    "gcd": Builtin("gcd", 2, 2, builtin_gcd),
    "len": Builtin("len", 1, 1, builtin_len),
    "str": Builtin("str", 1, 1, builtin_str),
    "int": Builtin("int", 1, 1, builtin_int),
    "push": Builtin("push", 2, 2, builtin_push),
    "slice": Builtin("slice", 3, 3, builtin_slice),
    "range": Builtin("range", 2, 2, builtin_range),
    "map": Builtin("map", 2, 2, builtin_map),
    "filter": Builtin("filter", 2, 2, builtin_filter),
    "fold": Builtin("fold", 3, 3, builtin_fold),
    "sort": Builtin("sort", 1, 2, builtin_sort),
    "keys": Builtin("keys", 1, 1, builtin_keys),
    "values": Builtin("values", 1, 1, builtin_values),
    "items": Builtin("items", 1, 1, builtin_items),
    "has": Builtin("has", 2, 2, builtin_has),
    "put": Builtin("put", 3, 3, builtin_put),
    "remove": Builtin("remove", 2, 2, builtin_remove),
}


def truncating_divmod(a: int, b: int) -> tuple[int, int]:
    quotient = abs(a) // abs(b)
    if (a < 0) != (b < 0):
        quotient = -quotient
    return quotient, a - b * quotient


def power(base: int, exponent: int) -> int | None:
    """base ** exponent for exponent >= 0, or None when the result overflows."""
    if base in (0, 1):
        return 1 if exponent == 0 else base
    if base == -1:
        return 1 if exponent % 2 == 0 else -1
    if exponent >= 64:  # |base| >= 2, so the result has at least 64 bits
        return None
    result: int = base**exponent
    return result if INT_MIN <= result <= INT_MAX else None


def repeat(seq: str | list[Value], count: int, tok: Token) -> Value:
    """A string or list repeated count times, within its length limit."""
    if count < 0:
        raise fail(tok, "negative repeat count")
    limit, what = (MAX_STRING, "string") if isinstance(seq, str) else (MAX_LIST, "list")
    if seq and count > limit // len(seq):
        raise fail(tok, f"{what} too long")
    return seq * count


def ordering(op: str, less: bool, equal: bool) -> int:
    if op == "<":
        return int(less)
    if op == "<=":
        return int(less or equal)
    if op == ">":
        return int(not less and not equal)
    return int(not less)


def condition(value: Value, tok: Token) -> bool:
    """A condition must be an integer; any non-zero integer is true."""
    return integer(value, tok) != 0


# ---------------------------------------------------------------- syntax tree


class Node:
    def eval(self, rt: Runtime, local: Locals) -> Value:
        raise NotImplementedError


@dataclass(slots=True)
class Literal(Node):
    value: Value

    def eval(self, rt: Runtime, local: Locals) -> Value:
        return self.value


@dataclass(slots=True)
class Name(Node):
    tok: Token

    def eval(self, rt: Runtime, local: Locals) -> Value:
        name = self.tok.text
        if local is not None and name in local:
            return local[name]
        value = rt.globals.get(name)
        if value is not None:
            return value
        builtin = BUILTINS.get(name)
        if builtin is None:
            raise fail(self.tok, f"undefined name {name}")
        return builtin


@dataclass(slots=True)
class Call(Node):
    tok: Token  # the callee name when it is a bare name, else the "(" of the call
    callee: Node
    args: list[Node]

    def eval(self, rt: Runtime, local: Locals) -> Value:
        target = self.callee.eval(rt, local)
        if not isinstance(target, (Closure, Builtin)):
            raise fail(self.tok, "not a function")
        args = [arg.eval(rt, local) for arg in self.args]
        return call_function(rt, target, args, self.tok)


@dataclass(slots=True)
class Lambda(Node):
    params: list[str]
    body: Node

    def eval(self, rt: Runtime, local: Locals) -> Value:
        return Closure(None, self.params, self.body, dict(local) if local else None)


@dataclass(slots=True)
class LetIn(Node):
    name: str
    value: Node
    body: Node

    def eval(self, rt: Runtime, local: Locals) -> Value:
        scope = dict(local) if local else {}
        scope[self.name] = self.value.eval(rt, local)
        return self.body.eval(rt, scope)


@dataclass(slots=True)
class Negate(Node):
    tok: Token
    operand: Node

    def eval(self, rt: Runtime, local: Locals) -> Value:
        return checked(-integer(self.operand.eval(rt, local), self.tok), self.tok)


@dataclass(slots=True)
class Binary(Node):
    tok: Token
    left: Node
    right: Node

    def eval(self, rt: Runtime, local: Locals) -> Value:
        a = self.left.eval(rt, local)
        b = self.right.eval(rt, local)
        tok = self.tok
        op = tok.text
        if op == "==" or op == "!=":
            return int(equal(a, b, tok) == (op == "=="))
        if isinstance(a, int) and isinstance(b, int):
            return integer_operation(op, a, b, tok)
        return sequence_operation(op, a, b, tok)


@dataclass(slots=True)
class Index(Node):
    tok: Token
    target: Node
    index: Node

    def eval(self, rt: Runtime, local: Locals) -> Value:
        seq = self.target.eval(rt, local)
        position = self.index.eval(rt, local)
        if isinstance(seq, dict):
            wanted = key(position, self.tok)
            if wanted not in seq:
                raise fail(self.tok, "key not found")
            return seq[wanted]
        if not isinstance(seq, (str, list)) or not isinstance(position, int):
            raise fail(self.tok, "type error")
        if position < 0:
            position += len(seq)
        if not 0 <= position < len(seq):
            raise fail(self.tok, "index out of range")
        return seq[position]


@dataclass(slots=True)
class DictLiteral(Node):
    entries: list[tuple[Node, Token, Node]]  # key, the ":" after it, value

    def eval(self, rt: Runtime, local: Locals) -> Value:
        result: dict[Key, Value] = {}
        for key_node, colon, value_node in self.entries:
            k = key(key_node.eval(rt, local), colon)
            result[k] = value_node.eval(rt, local)
        return result


@dataclass(slots=True)
class ListLiteral(Node):
    elements: list[Node]

    def eval(self, rt: Runtime, local: Locals) -> Value:
        return [element.eval(rt, local) for element in self.elements]


def integer_operation(op: str, a: int, b: int, tok: Token) -> int:
    if op == "+":
        return checked(a + b, tok)
    if op == "-":
        return checked(a - b, tok)
    if op == "*":
        return checked(a * b, tok)
    if op == "/" or op == "%":
        if b == 0:
            raise fail(tok, "division by zero")
        quotient, remainder = truncating_divmod(a, b)
        return checked(quotient, tok) if op == "/" else remainder
    if op == "**":
        if b < 0:
            raise fail(tok, "negative exponent")
        result = power(a, b)
        if result is None:
            raise fail(tok, "integer overflow")
        return result
    return ordering(op, a < b, a == b)


def sequence_operation(op: str, a: Value, b: Value, tok: Token) -> Value:
    """An operator other than == and != with at least one string or list operand."""
    if op == "+" and isinstance(a, str) and isinstance(b, str):
        if len(a) + len(b) > MAX_STRING:
            raise fail(tok, "string too long")
        return a + b
    if op == "+" and isinstance(a, list) and isinstance(b, list):
        if len(a) + len(b) > MAX_LIST:
            raise fail(tok, "list too long")
        return a + b
    if op == "*" and isinstance(a, (str, list)) and isinstance(b, int):
        return repeat(a, b, tok)
    if op == "*" and isinstance(a, int) and isinstance(b, (str, list)):
        return repeat(b, a, tok)
    if op in COMPARISONS and isinstance(a, str) and isinstance(b, str):
        return ordering(op, a < b, a == b)
    raise fail(tok, "type error")


@dataclass(slots=True)
class And(Node):
    tok: Token
    left: Node
    right: Node

    def eval(self, rt: Runtime, local: Locals) -> Value:
        if not condition(self.left.eval(rt, local), self.tok):
            return 0
        return int(condition(self.right.eval(rt, local), self.tok))


@dataclass(slots=True)
class Or(Node):
    tok: Token
    left: Node
    right: Node

    def eval(self, rt: Runtime, local: Locals) -> Value:
        if condition(self.left.eval(rt, local), self.tok):
            return 1
        return int(condition(self.right.eval(rt, local), self.tok))


@dataclass(slots=True)
class Not(Node):
    tok: Token
    operand: Node

    def eval(self, rt: Runtime, local: Locals) -> Value:
        return int(not condition(self.operand.eval(rt, local), self.tok))


@dataclass(slots=True)
class If(Node):
    tok: Token
    test: Node
    then: Node
    otherwise: Node

    def eval(self, rt: Runtime, local: Locals) -> Value:
        if condition(self.test.eval(rt, local), self.tok):
            return self.then.eval(rt, local)
        return self.otherwise.eval(rt, local)


# ---------------------------------------------------------------- statements


@dataclass(slots=True)
class Let:
    name: str
    expr: Node


@dataclass(slots=True)
class FnDef:
    name: str
    params: list[str]
    body: Node


@dataclass(slots=True)
class Print:
    exprs: list[Node]


@dataclass(slots=True)
class Set:
    name: Token
    bracket: Token | None  # the "[" of `set NAME[INDEX] = ...`
    index: Node | None
    expr: Node


@dataclass(slots=True)
class IfBlock:
    tok: Token
    test: Node
    body: list[Statement]
    otherwise: list[Statement] | None


@dataclass(slots=True)
class While:
    tok: Token
    test: Node
    body: list[Statement]


@dataclass(slots=True)
class For:
    tok: Token
    name: str
    iterable: Node
    body: list[Statement]


@dataclass(slots=True)
class Break:
    tok: Token


@dataclass(slots=True)
class Continue:
    tok: Token


@dataclass(slots=True)
class ElseLine:
    tok: Token


@dataclass(slots=True)
class EndLine:
    tok: Token


type Statement = Let | FnDef | Print | Set | IfBlock | While | For | Break | Continue
Block = IfBlock | While | For


class Blocks:
    """The blocks still open while the file is parsed line by line."""

    def __init__(self) -> None:
        self.top: list[Statement] = []
        self.open: list[tuple[Block, list[Statement]]] = []  # block, the list being filled

    def check_fn(self, tok: Token) -> None:
        if self.open:
            raise fail(tok, "fn is not allowed inside a block")

    def check_loop(self, tok: Token) -> None:
        if not any(isinstance(block, (While, For)) for block, _ in self.open):
            raise fail(tok, f"{tok.text} outside a loop")

    def check_else(self, tok: Token) -> None:
        if not self.open or not isinstance(self.open[-1][0], IfBlock) or (
            self.open[-1][0].otherwise is not None
        ):
            raise fail(tok, "else without if")

    def check_end(self, tok: Token) -> None:
        if not self.open:
            raise fail(tok, "end without a block")

    def add(self, item: Statement | ElseLine | EndLine) -> None:
        if isinstance(item, ElseLine):
            block = self.open[-1][0]
            assert isinstance(block, IfBlock)
            block.otherwise = []
            self.open[-1] = (block, block.otherwise)
        elif isinstance(item, EndLine):
            self.open.pop()
        else:
            (self.open[-1][1] if self.open else self.top).append(item)
            if isinstance(item, (IfBlock, While, For)):
                self.open.append((item, item.body))

    def finish(self) -> list[Statement]:
        if self.open:
            raise fail(self.open[-1][0].tok, "block is not closed")
        return self.top


# ---------------------------------------------------------------- parser


class Parser:
    def __init__(self, tokens: list[Token], blocks: Blocks) -> None:
        self.tokens = tokens
        self.pos = 0
        self.blocks = blocks

    def peek(self) -> Token:
        tok = self.tokens[self.pos]
        if tok.kind == "bad":
            raise fail(tok, tok.text)
        return tok

    def advance(self) -> Token:
        tok = self.peek()
        self.pos += 1
        return tok

    def at(self, kind: str, text: str | None = None) -> bool:
        tok = self.peek()
        return tok.kind == kind and (text is None or tok.text == text)

    def error(self, message: str) -> EmberError:
        return fail(self.peek(), message)

    def expect(self, kind: str, text: str, what: str) -> Token:
        if not self.at(kind, text):
            raise self.error(f"expected {what}")
        return self.advance()

    def binding_name(self) -> str:
        tok = self.peek()
        if tok.kind != "name":
            raise self.error("expected a name")
        if tok.text in BUILTINS:
            raise self.error(f"cannot rebind built-in {tok.text}")
        self.advance()
        return tok.text

    def line(self) -> Statement | ElseLine | EndLine | None:
        if self.at("end"):
            return None
        statement: Statement | ElseLine | EndLine
        if self.at("kw", "let"):
            self.advance()
            name = self.binding_name()
            self.expect("sym", "=", "'='")
            statement = Let(name, self.expr())
        elif self.at("kw", "fn"):
            self.blocks.check_fn(self.advance())
            name = self.binding_name()
            params = self.parameters()
            self.expect("sym", "=", "'='")
            statement = FnDef(name, params, self.expr())
        elif self.at("kw", "print"):
            self.advance()
            exprs = [self.expr()]
            while self.at("sym", ","):
                self.advance()
                exprs.append(self.expr())
            statement = Print(exprs)
        elif self.at("kw", "set"):
            self.advance()
            target = self.peek()
            self.binding_name()
            bracket: Token | None = None
            index: Node | None = None
            if self.at("sym", "["):
                bracket = self.advance()
                index = self.expr()
                self.expect("sym", "]", "']'")
            self.expect("sym", "=", "'='")
            statement = Set(target, bracket, index, self.expr())
        elif self.at("kw", "if"):
            tok = self.advance()
            test = self.expr()
            self.expect("kw", "then", "'then'")
            statement = IfBlock(tok, test, [], None)
        elif self.at("kw", "while"):
            tok = self.advance()
            test = self.expr()
            self.expect("kw", "do", "'do'")
            statement = While(tok, test, [])
        elif self.at("kw", "for"):
            tok = self.advance()
            name = self.binding_name()
            self.expect("kw", "in", "'in'")
            iterable = self.expr()
            self.expect("kw", "do", "'do'")
            statement = For(tok, name, iterable, [])
        elif self.at("kw", "else"):
            tok = self.advance()
            self.blocks.check_else(tok)
            statement = ElseLine(tok)
        elif self.at("kw", "end"):
            tok = self.advance()
            self.blocks.check_end(tok)
            statement = EndLine(tok)
        elif self.at("kw", "break") or self.at("kw", "continue"):
            tok = self.advance()
            self.blocks.check_loop(tok)
            statement = Break(tok) if tok.text == "break" else Continue(tok)
        else:
            raise self.error("expected a statement")
        if not self.at("end"):
            raise self.error("expected end of line")
        return statement

    def parameters(self) -> list[str]:
        self.expect("sym", "(", "'('")
        params: list[str] = []
        if not self.at("sym", ")"):
            while True:
                tok = self.peek()
                param = self.binding_name()
                if param in params:
                    raise fail(tok, f"duplicate parameter {param}")
                params.append(param)
                if not self.at("sym", ","):
                    break
                self.advance()
        self.expect("sym", ")", "')'")
        return params

    def arguments(self) -> list[Node]:
        """The arguments of a call whose "(" has been consumed, up to and including ")"."""
        args: list[Node] = []
        if not self.at("sym", ")"):
            args.append(self.expr())
            while self.at("sym", ","):
                self.advance()
                args.append(self.expr())
        self.expect("sym", ")", "')'")
        return args

    def expr(self) -> Node:
        if self.at("kw", "let"):
            self.advance()
            name = self.binding_name()
            self.expect("sym", "=", "'='")
            value = self.expr()
            self.expect("kw", "in", "'in'")
            return LetIn(name, value, self.expr())
        if self.at("kw", "fn"):
            self.advance()
            params = self.parameters()
            self.expect("sym", "=>", "'=>'")
            return Lambda(params, self.expr())
        if self.at("kw", "if"):
            tok = self.advance()
            test = self.expr()
            self.expect("kw", "then", "'then'")
            then = self.expr()
            self.expect("kw", "else", "'else'")
            return If(tok, test, then, self.expr())
        return self.or_expr()

    def or_expr(self) -> Node:
        left = self.and_expr()
        while self.at("kw", "or"):
            tok = self.advance()
            left = Or(tok, left, self.and_expr())
        return left

    def and_expr(self) -> Node:
        left = self.not_expr()
        while self.at("kw", "and"):
            tok = self.advance()
            left = And(tok, left, self.not_expr())
        return left

    def not_expr(self) -> Node:
        if self.at("kw", "not"):
            tok = self.advance()
            return Not(tok, self.not_expr())
        return self.compare()

    def compare(self) -> Node:
        left = self.sum()
        tok = self.peek()
        if tok.kind == "sym" and tok.text in COMPARISONS:
            self.advance()
            return Binary(tok, left, self.sum())
        return left

    def sum(self) -> Node:
        left = self.product()
        while self.at("sym", "+") or self.at("sym", "-"):
            tok = self.advance()
            left = Binary(tok, left, self.product())
        return left

    def product(self) -> Node:
        left = self.unary()
        while self.at("sym", "*") or self.at("sym", "/") or self.at("sym", "%"):
            tok = self.advance()
            left = Binary(tok, left, self.unary())
        return left

    def unary(self) -> Node:
        if self.at("sym", "-"):
            tok = self.advance()
            return Negate(tok, self.unary())
        return self.power()

    def power(self) -> Node:
        base = self.postfix()
        if self.at("sym", "**"):
            tok = self.advance()
            return Binary(tok, base, self.unary())
        return base

    def postfix(self) -> Node:
        start = self.peek()
        node = self.atom()
        bare_name = start.kind == "name"
        while self.at("sym", "[") or self.at("sym", "("):
            tok = self.advance()
            if tok.text == "[":
                index = self.expr()
                self.expect("sym", "]", "']'")
                node = Index(tok, node, index)
            else:
                node = Call(start if bare_name else tok, node, self.arguments())
            bare_name = False
        return node

    def atom(self) -> Node:
        tok = self.peek()
        if tok.kind == "int":
            self.advance()
            value = int(tok.text)
            if value > INT_MAX:
                raise fail(tok, "integer literal too large")
            return Literal(value)
        if tok.kind == "str":
            self.advance()
            return Literal(tok.text)
        if tok.kind == "name":
            self.advance()
            return Name(tok)
        if self.at("sym", "("):
            self.advance()
            inner = self.expr()
            self.expect("sym", ")", "')'")
            return inner
        if self.at("sym", "["):
            self.advance()
            elements: list[Node] = []
            if not self.at("sym", "]"):
                elements.append(self.expr())
                while self.at("sym", ","):
                    self.advance()
                    elements.append(self.expr())
            self.expect("sym", "]", "']'")
            return ListLiteral(elements)
        if self.at("sym", "{"):
            self.advance()
            entries: list[tuple[Node, Token, Node]] = []
            if not self.at("sym", "}"):
                while True:
                    key_node = self.expr()
                    colon = self.expect("sym", ":", "':'")
                    entries.append((key_node, colon, self.expr()))
                    if not self.at("sym", ","):
                        break
                    self.advance()
            self.expect("sym", "}", "'}'")
            return DictLiteral(entries)
        raise self.error("expected an expression")


def parse_program(source: str) -> list[Statement]:
    blocks = Blocks()
    for number, text in enumerate(source.split("\n"), start=1):
        if text.endswith("\r"):
            text = text[:-1]
        item = Parser(tokenize_line(text, number), blocks).line()
        if item is not None:
            blocks.add(item)
    return blocks.finish()


# ---------------------------------------------------------------- driver


class Absent:
    """Marks a block-local name that had no outer local binding to restore."""


ABSENT = Absent()


class Scope:
    """The names one execution of a block binds with let, and how to undo them at its end."""

    def __init__(self) -> None:
        self.owned: set[str] = set()
        self.undo: list[tuple[str, Value | Absent]] = []


def assign_index(current: Value, index: Value, value: Value, tok: Token) -> Value:
    """A copy of list or dictionary `current` with one element replaced or added."""
    if isinstance(current, list):
        if not isinstance(index, int):
            raise fail(tok, "type error")
        position = index + len(current) if index < 0 else index
        if not 0 <= position < len(current):
            raise fail(tok, "index out of range")
        replaced = list(current)
        replaced[position] = value
        return replaced
    if isinstance(current, dict):
        updated = dict(current)
        updated[key(index, tok)] = value
        return updated
    raise fail(tok, "type error")


class Executor:
    """Runs statements. `env` holds the visible block-local names (innermost binding wins);
    globals live in the runtime. Loop control travels back as "break" or "continue"."""

    def __init__(self, out: Callable[[str], object]) -> None:
        self.rt = Runtime()
        self.env: dict[str, Value] = {}
        self.out = out

    def block(self, statements: list[Statement], loop_name: str | None = None,
              loop_value: Value = 0) -> str | None:
        scope = Scope()
        if loop_name is not None:
            self.bind(scope, loop_name, loop_value)
        signal = None
        for statement in statements:
            signal = self.execute(statement, scope)
            if signal is not None:
                break
        for name, previous in reversed(scope.undo):
            if isinstance(previous, Absent):
                del self.env[name]
            else:
                self.env[name] = previous
        return signal

    def bind(self, scope: Scope, name: str, value: Value) -> None:
        if name not in scope.owned:
            scope.owned.add(name)
            scope.undo.append((name, self.env.get(name, ABSENT)))
        self.env[name] = value

    def execute(self, statement: Statement, scope: Scope | None) -> str | None:
        rt, env = self.rt, self.env
        if isinstance(statement, Let):
            value = statement.expr.eval(rt, env)
            if scope is None:
                rt.globals[statement.name] = value
            else:
                self.bind(scope, statement.name, value)
        elif isinstance(statement, FnDef):
            rt.globals[statement.name] = Closure(
                statement.name, statement.params, statement.body, None
            )
        elif isinstance(statement, Print):
            for position, expr in enumerate(statement.exprs):
                self.out((" " if position else "") + show(expr.eval(rt, env)))
            self.out("\n")
        elif isinstance(statement, Set):
            self.assign(statement)
        elif isinstance(statement, IfBlock):
            if condition(statement.test.eval(rt, env), statement.tok):
                return self.block(statement.body)
            if statement.otherwise is not None:
                return self.block(statement.otherwise)
        elif isinstance(statement, While):
            while condition(statement.test.eval(rt, env), statement.tok):
                if self.block(statement.body) == "break":
                    break
        elif isinstance(statement, For):
            for item in self.iteration(statement.iterable.eval(rt, env), statement.tok):
                if self.block(statement.body, statement.name, item) == "break":
                    break
        elif isinstance(statement, Break):
            return "break"
        else:
            return "continue"
        return None

    def assign(self, statement: Set) -> None:
        name = statement.name.text
        where = self.env if name in self.env else self.rt.globals
        if name not in where:
            raise fail(statement.name, f"undefined name {name}")
        if statement.index is None or statement.bracket is None:
            where[name] = statement.expr.eval(self.rt, self.env)
            return
        index = statement.index.eval(self.rt, self.env)
        value = statement.expr.eval(self.rt, self.env)
        where[name] = assign_index(where[name], index, value, statement.bracket)

    @staticmethod
    def iteration(value: Value, tok: Token) -> list[Value]:
        if isinstance(value, list):
            return value
        if isinstance(value, str):
            return list(value)
        if isinstance(value, dict):
            return list(value)
        raise fail(tok, "type error")


def execute(statements: list[Statement], out: Callable[[str], object]) -> None:
    executor = Executor(out)
    for statement in statements:
        executor.execute(statement, None)


def run(args: list[str]) -> int:
    if len(args) != 1:
        sys.stderr.write("error: usage: ember FILE\n")
        return 1
    try:
        with open(args[0], "rb") as handle:
            source = handle.read().decode("utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        sys.stderr.write(f"error: cannot read {args[0]}: {exc}\n")
        return 1
    stdout = sys.stdout.buffer
    try:
        execute(parse_program(source), lambda text: stdout.write(text.encode("utf-8")))
    except EmberError as exc:
        stdout.flush()
        sys.stderr.write(f"error: {exc.line}:{exc.col}: {exc.message}\n")
        return 1
    stdout.flush()
    return 0


def main() -> None:
    # Deep Ember recursion becomes deep recursion here: raise both limits and use a big stack.
    sys.setrecursionlimit(1_000_000)
    threading.stack_size(512 * 1024 * 1024)
    status: list[int] = []
    worker = threading.Thread(target=lambda: status.append(run(sys.argv[1:])))
    worker.start()
    worker.join()
    sys.exit(status[0] if status else 1)


if __name__ == "__main__":
    main()
