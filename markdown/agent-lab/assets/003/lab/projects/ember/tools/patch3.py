"""Build reference/phase3/main.py (lists) from reference/phase2/main.py."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
src = (ROOT / "reference/phase2/main.py").read_text()


def sub(old: str, new: str) -> None:
    global src
    assert src.count(old) == 1, old
    src = src.replace(old, new)


sub('"""ember: reference interpreter for spec2/README.md (integers and strings)."""',
    '"""ember: reference interpreter for spec3/README.md (integers, strings and lists)."""')
sub("MAX_STRING = 1_000_000\n", "MAX_STRING = 1_000_000\nMAX_LIST = 1_000_000\n")
sub('SYMBOLS = ("**", "==", "!=", "<=", ">=", "+", "-", "*", "/", "%", "<", ">", "=", "(", ")", ",")',
    'SYMBOLS = (\n    "**", "==", "!=", "<=", ">=", "+", "-", "*", "/", "%", "<", ">", "=", "(", ")", ",", "[", "]",\n)')
sub("Value = int | str\n", "type Value = int | str | list[Value]\n")
sub("""def show(value: Value) -> str:
    return value if isinstance(value, str) else str(value)
""", """def show(value: Value) -> str:
    \"\"\"The text print writes for a value.\"\"\"
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return "[" + ", ".join(show(item) for item in value) + "]"
    return str(value)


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
""")
sub("""def builtin_len(args: list[Value], tok: Token) -> Value:
    value = args[0]
    if not isinstance(value, str):
        raise fail(tok, "type error")
    return len(value)
""", """def builtin_len(args: list[Value], tok: Token) -> Value:
    value = args[0]
    if not isinstance(value, (str, list)):
        raise fail(tok, "type error")
    return len(value)


def builtin_push(args: list[Value], tok: Token) -> Value:
    return sized(items(args[0], tok) + [args[1]], tok)


def clamp_bound(bound: int, length: int) -> int:
    if bound < 0:
        bound += length
    return min(max(bound, 0), length)


def builtin_slice(args: list[Value], tok: Token) -> Value:
    value = args[0]
    if not isinstance(value, (str, list)):
        raise fail(tok, "type error")
    start = clamp_bound(integer(args[1], tok), len(value))
    end = clamp_bound(integer(args[2], tok), len(value))
    return value[start:end] if start < end else value[:0]


def builtin_range(args: list[Value], tok: Token) -> Value:
    start, end = integer(args[0], tok), integer(args[1], tok)
    if end - start > MAX_LIST:
        raise fail(tok, "list too long")
    return list(range(start, end))
""")
sub("""    value = args[0]
    if isinstance(value, int):
        return value
    digits =""", """    value = args[0]
    if isinstance(value, int):
        return value
    value = text(value, tok)
    digits =""")
sub("""    "int": Builtin("int", 1, 1, builtin_int),
}""", """    "int": Builtin("int", 1, 1, builtin_int),
    "push": Builtin("push", 2, 2, builtin_push),
    "slice": Builtin("slice", 3, 3, builtin_slice),
    "range": Builtin("range", 2, 2, builtin_range),
}""")
sub("""def repeat(text: str, count: int, tok: Token) -> str:
    if count < 0:
        raise fail(tok, "negative repeat count")
    if text and count > MAX_STRING // len(text):
        raise fail(tok, "string too long")
    return text * count
""", """def repeat(seq: str | list[Value], count: int, tok: Token) -> Value:
    \"\"\"A string or list repeated count times, within its length limit.\"\"\"
    if count < 0:
        raise fail(tok, "negative repeat count")
    limit, what = (MAX_STRING, "string") if isinstance(seq, str) else (MAX_LIST, "list")
    if seq and count > limit // len(seq):
        raise fail(tok, f"{what} too long")
    return seq * count
""")
sub("""        if isinstance(value, (int, str)):
            return value
        if value is None and name not in BUILTINS:""", """        if isinstance(value, (int, str, list)):
            return value
        if value is None and name not in BUILTINS:""")
sub("""        if isinstance(target, (int, str)):
            raise fail(tok, f"{name} is not a function")""", """        if isinstance(target, (int, str, list)):
            raise fail(tok, f"{name} is not a function")""")
sub("""        if isinstance(a, int) and isinstance(b, int):
            return integer_operation(op, a, b, tok)
        return string_operation(op, a, b, tok)
""", """        if isinstance(a, int) and isinstance(b, int):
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
        if not isinstance(seq, (str, list)) or not isinstance(position, int):
            raise fail(self.tok, "type error")
        if position < 0:
            position += len(seq)
        if not 0 <= position < len(seq):
            raise fail(self.tok, "index out of range")
        return seq[position]


@dataclass(slots=True)
class ListLiteral(Node):
    elements: list[Node]

    def eval(self, rt: Runtime, local: Locals) -> Value:
        return [element.eval(rt, local) for element in self.elements]
""")
sub('''def string_operation(op: str, a: Value, b: Value, tok: Token) -> Value:
    """An operator other than == and != with at least one string operand."""
    if op == "+" and isinstance(a, str) and isinstance(b, str):
        if len(a) + len(b) > MAX_STRING:
            raise fail(tok, "string too long")
        return a + b
    if op == "*" and isinstance(a, str) and isinstance(b, int):
        return repeat(a, b, tok)
    if op == "*" and isinstance(a, int) and isinstance(b, str):
        return repeat(b, a, tok)''', '''def sequence_operation(op: str, a: Value, b: Value, tok: Token) -> Value:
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
        return repeat(b, a, tok)''')
sub('''    def power(self) -> Node:
        base = self.atom()
        if self.at("sym", "**"):''', '''    def power(self) -> Node:
        base = self.postfix()
        if self.at("sym", "**"):''')
sub('''    def atom(self) -> Node:
        tok = self.peek()''', '''    def postfix(self) -> Node:
        node = self.atom()
        while self.at("sym", "["):
            tok = self.advance()
            index = self.expr()
            self.expect("sym", "]", "']'")
            node = Index(tok, node, index)
        return node

    def atom(self) -> Node:
        tok = self.peek()''')
sub('''            self.expect("sym", ")", "')'")
            return inner
        raise self.error("expected an expression")''', '''            self.expect("sym", ")", "')'")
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
        raise self.error("expected an expression")''')
(ROOT / "reference/phase3/main.py").write_text(src)
print("phase3", src.count("\n"), "lines")
