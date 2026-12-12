"""Sample bad solution: defines every fn before running, so a call before its definition works."""

from __future__ import annotations

import sys
import threading
from dataclasses import dataclass
from typing import Callable

INT_MIN = -(1 << 63)
INT_MAX = (1 << 63) - 1
MAX_DEPTH = 10_000
KEYWORDS = frozenset({"let", "fn", "print", "if", "then", "else", "and", "or", "not"})
SYMBOLS = ("**", "==", "!=", "<=", ">=", "+", "-", "*", "/", "%", "<", ">", "=", "(", ")", ",")
COMPARISONS = frozenset({"==", "!=", "<", "<=", ">", ">="})


class EmberError(Exception):
    def __init__(self, line: int, col: int, message: str) -> None:
        super().__init__(message)
        self.line = line
        self.col = col
        self.message = message


# ---------------------------------------------------------------- lexer


@dataclass(frozen=True, slots=True)
class Token:
    kind: str  # "int", "name", "kw", "sym", "end" or "bad" (text holds the error message)
    text: str
    line: int
    col: int


def is_name_start(ch: str) -> bool:
    return ch == "_" or ("a" <= ch <= "z") or ("A" <= ch <= "Z")


def is_name_char(ch: str) -> bool:
    return is_name_start(ch) or ("0" <= ch <= "9")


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


@dataclass(slots=True)
class UserFunction:
    name: str
    params: list[str]
    body: Node


@dataclass(slots=True)
class Builtin:
    name: str
    min_args: int
    max_args: int | None
    apply: Callable[[list[int]], int | None]  # None means the result overflows


Binding = int | UserFunction
Locals = dict[str, int] | None


class Runtime:
    def __init__(self) -> None:
        self.globals: dict[str, Binding] = {}
        self.depth = 0


def in_range(value: int) -> bool:
    return INT_MIN <= value <= INT_MAX


def checked(value: int, tok: Token) -> int:
    if not in_range(value):
        raise EmberError(tok.line, tok.col, "integer overflow")
    return value


def builtin_gcd(args: list[int]) -> int | None:
    a, b = abs(args[0]), abs(args[1])
    while b:
        a, b = b, a % b
    return a if in_range(a) else None


def builtin_abs(args: list[int]) -> int | None:
    result = abs(args[0])
    return result if in_range(result) else None


BUILTINS: dict[str, Builtin] = {
    "abs": Builtin("abs", 1, 1, builtin_abs),
    "min": Builtin("min", 1, None, min),
    "max": Builtin("max", 1, None, max),
    "gcd": Builtin("gcd", 2, 2, builtin_gcd),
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
    return result if in_range(result) else None


# ---------------------------------------------------------------- syntax tree


class Node:
    def eval(self, rt: Runtime, local: Locals) -> int:
        raise NotImplementedError


@dataclass(slots=True)
class Literal(Node):
    value: int

    def eval(self, rt: Runtime, local: Locals) -> int:
        return self.value


@dataclass(slots=True)
class Name(Node):
    tok: Token

    def eval(self, rt: Runtime, local: Locals) -> int:
        name = self.tok.text
        if local is not None and name in local:
            return local[name]
        value = rt.globals.get(name)
        if isinstance(value, int):
            return value
        if value is None and name not in BUILTINS:
            raise EmberError(self.tok.line, self.tok.col, f"undefined name {name}")
        raise EmberError(self.tok.line, self.tok.col, f"{name} is a function, not a value")


@dataclass(slots=True)
class Call(Node):
    tok: Token
    args: list[Node]

    def eval(self, rt: Runtime, local: Locals) -> int:
        tok = self.tok
        name = tok.text
        target: Binding | Builtin | None
        if local is not None and name in local:
            target = local[name]
        else:
            target = rt.globals.get(name)
            if target is None:
                target = BUILTINS.get(name)
        if target is None:
            raise EmberError(tok.line, tok.col, f"undefined name {name}")
        if isinstance(target, int):
            raise EmberError(tok.line, tok.col, f"{name} is not a function")
        args = [arg.eval(rt, local) for arg in self.args]
        if isinstance(target, Builtin):
            if len(args) < target.min_args or (
                target.max_args is not None and len(args) > target.max_args
            ):
                raise EmberError(tok.line, tok.col, f"wrong number of arguments to {name}")
            result = target.apply(args)
            if result is None:
                raise EmberError(tok.line, tok.col, "integer overflow")
            return result
        if len(args) != len(target.params):
            raise EmberError(tok.line, tok.col, f"wrong number of arguments to {name}")
        if rt.depth >= MAX_DEPTH:
            raise EmberError(tok.line, tok.col, "recursion limit")
        rt.depth += 1
        result = target.body.eval(rt, dict(zip(target.params, args)))
        rt.depth -= 1
        return result


@dataclass(slots=True)
class Negate(Node):
    tok: Token
    operand: Node

    def eval(self, rt: Runtime, local: Locals) -> int:
        return checked(-self.operand.eval(rt, local), self.tok)


@dataclass(slots=True)
class Binary(Node):
    tok: Token
    left: Node
    right: Node

    def eval(self, rt: Runtime, local: Locals) -> int:
        a = self.left.eval(rt, local)
        b = self.right.eval(rt, local)
        op = self.tok.text
        if op == "+":
            return checked(a + b, self.tok)
        if op == "-":
            return checked(a - b, self.tok)
        if op == "*":
            return checked(a * b, self.tok)
        if op == "/" or op == "%":
            if b == 0:
                raise EmberError(self.tok.line, self.tok.col, "division by zero")
            quotient, remainder = truncating_divmod(a, b)
            return checked(quotient, self.tok) if op == "/" else remainder
        if op == "**":
            if b < 0:
                raise EmberError(self.tok.line, self.tok.col, "negative exponent")
            result = power(a, b)
            if result is None:
                raise EmberError(self.tok.line, self.tok.col, "integer overflow")
            return result
        if op == "==":
            return int(a == b)
        if op == "!=":
            return int(a != b)
        if op == "<":
            return int(a < b)
        if op == "<=":
            return int(a <= b)
        if op == ">":
            return int(a > b)
        return int(a >= b)


@dataclass(slots=True)
class And(Node):
    left: Node
    right: Node

    def eval(self, rt: Runtime, local: Locals) -> int:
        if self.left.eval(rt, local) == 0:
            return 0
        return int(self.right.eval(rt, local) != 0)


@dataclass(slots=True)
class Or(Node):
    left: Node
    right: Node

    def eval(self, rt: Runtime, local: Locals) -> int:
        if self.left.eval(rt, local) != 0:
            return 1
        return int(self.right.eval(rt, local) != 0)


@dataclass(slots=True)
class Not(Node):
    operand: Node

    def eval(self, rt: Runtime, local: Locals) -> int:
        return int(self.operand.eval(rt, local) == 0)


@dataclass(slots=True)
class If(Node):
    condition: Node
    then: Node
    otherwise: Node

    def eval(self, rt: Runtime, local: Locals) -> int:
        if self.condition.eval(rt, local) != 0:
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


Statement = Let | FnDef | Print


# ---------------------------------------------------------------- parser


class Parser:
    def __init__(self, tokens: list[Token]) -> None:
        self.tokens = tokens
        self.pos = 0

    def peek(self) -> Token:
        tok = self.tokens[self.pos]
        if tok.kind == "bad":
            raise EmberError(tok.line, tok.col, tok.text)
        return tok

    def advance(self) -> Token:
        tok = self.peek()
        self.pos += 1
        return tok

    def at(self, kind: str, text: str | None = None) -> bool:
        tok = self.peek()
        return tok.kind == kind and (text is None or tok.text == text)

    def fail(self, message: str) -> EmberError:
        tok = self.peek()
        return EmberError(tok.line, tok.col, message)

    def expect(self, kind: str, text: str, what: str) -> Token:
        if not self.at(kind, text):
            raise self.fail(f"expected {what}")
        return self.advance()

    def binding_name(self) -> str:
        tok = self.peek()
        if tok.kind != "name":
            raise self.fail("expected a name")
        if tok.text in BUILTINS:
            raise self.fail(f"cannot rebind built-in {tok.text}")
        self.advance()
        return tok.text

    def line(self) -> Statement | None:
        if self.at("end"):
            return None
        statement: Statement
        if self.at("kw", "let"):
            self.advance()
            name = self.binding_name()
            self.expect("sym", "=", "'='")
            statement = Let(name, self.expr())
        elif self.at("kw", "fn"):
            self.advance()
            name = self.binding_name()
            self.expect("sym", "(", "'('")
            params: list[str] = []
            if not self.at("sym", ")"):
                while True:
                    tok = self.peek()
                    param = self.binding_name()
                    if param in params:
                        raise EmberError(tok.line, tok.col, f"duplicate parameter {param}")
                    params.append(param)
                    if not self.at("sym", ","):
                        break
                    self.advance()
            self.expect("sym", ")", "')'")
            self.expect("sym", "=", "'='")
            statement = FnDef(name, params, self.expr())
        elif self.at("kw", "print"):
            self.advance()
            exprs = [self.expr()]
            while self.at("sym", ","):
                self.advance()
                exprs.append(self.expr())
            statement = Print(exprs)
        else:
            raise self.fail("expected let, fn or print")
        if not self.at("end"):
            raise self.fail("expected end of line")
        return statement

    def expr(self) -> Node:
        if self.at("kw", "if"):
            self.advance()
            condition = self.expr()
            self.expect("kw", "then", "'then'")
            then = self.expr()
            self.expect("kw", "else", "'else'")
            return If(condition, then, self.expr())
        return self.or_expr()

    def or_expr(self) -> Node:
        left = self.and_expr()
        while self.at("kw", "or"):
            self.advance()
            left = Or(left, self.and_expr())
        return left

    def and_expr(self) -> Node:
        left = self.not_expr()
        while self.at("kw", "and"):
            self.advance()
            left = And(left, self.not_expr())
        return left

    def not_expr(self) -> Node:
        if self.at("kw", "not"):
            self.advance()
            return Not(self.not_expr())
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
        base = self.atom()
        if self.at("sym", "**"):
            tok = self.advance()
            return Binary(tok, base, self.unary())
        return base

    def atom(self) -> Node:
        tok = self.peek()
        if tok.kind == "int":
            self.advance()
            value = int(tok.text)
            if value > INT_MAX:
                raise EmberError(tok.line, tok.col, "integer literal too large")
            return Literal(value)
        if tok.kind == "name":
            self.advance()
            if not self.at("sym", "("):
                return Name(tok)
            self.advance()
            args: list[Node] = []
            if not self.at("sym", ")"):
                args.append(self.expr())
                while self.at("sym", ","):
                    self.advance()
                    args.append(self.expr())
            self.expect("sym", ")", "')'")
            return Call(tok, args)
        if self.at("sym", "("):
            self.advance()
            inner = self.expr()
            self.expect("sym", ")", "')'")
            return inner
        raise self.fail("expected an expression")


def parse_program(source: str) -> list[Statement]:
    statements: list[Statement] = []
    for number, text in enumerate(source.split("\n"), start=1):
        if text.endswith("\r"):
            text = text[:-1]
        statement = Parser(tokenize_line(text, number)).line()
        if statement is not None:
            statements.append(statement)
    return statements


# ---------------------------------------------------------------- driver


def execute(statements: list[Statement], out: Callable[[str], object]) -> None:
    rt = Runtime()
    for statement in statements:
        if isinstance(statement, FnDef):
            rt.globals[statement.name] = UserFunction(
                statement.name, statement.params, statement.body
            )
    for statement in statements:
        if isinstance(statement, Let):
            rt.globals[statement.name] = statement.expr.eval(rt, None)
        elif isinstance(statement, FnDef):
            rt.globals[statement.name] = UserFunction(
                statement.name, statement.params, statement.body
            )
        else:
            values = [str(expr.eval(rt, None)) for expr in statement.exprs]
            out(" ".join(values) + "\n")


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
    try:
        execute(parse_program(source), sys.stdout.write)
    except EmberError as exc:
        sys.stdout.flush()
        sys.stderr.write(f"error: {exc.line}:{exc.col}: {exc.message}\n")
        return 1
    sys.stdout.flush()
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
