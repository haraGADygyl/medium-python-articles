"""Build reference/phase5/main.py (dictionaries, quoted display, strict equality) from phase 4."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
src = (ROOT / "reference/phase4/main.py").read_text()


def sub(old: str, new: str) -> None:
    global src
    assert src.count(old) == 1, old
    src = src.replace(old, new)


sub('"""ember: reference interpreter for spec4/README.md (lists, functions as values, closures)."""',
    '"""ember: reference interpreter for spec5/README.md (dictionaries, quoted display, strict ==)."""')
sub('    "**", "==", "!=", "<=", ">=", "=>", "+", "-", "*", "/", "%", "<", ">", "=", "(", ")", ",", "[", "]",',
    '    "**", "==", "!=", "<=", ">=", "=>", "+", "-", "*", "/", "%", "<", ">", "=", "(", ")", ",", "[", "]",\n    "{", "}", ":",')
sub("type Value = int | str | list[Value] | Closure | Builtin\n",
    "type Key = int | str\ntype Value = int | str | list[Value] | dict[Key, Value] | Closure | Builtin\n")
sub('''def show(value: Value) -> str:
    """The text print writes for a value."""
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return "[" + ", ".join(show(item) for item in value) + "]"
''', '''DISPLAY_ESCAPES = str.maketrans({"\\\\": "\\\\\\\\", '"': '\\\\"', "\\n": "\\\\n", "\\t": "\\\\t"})


def show(value: Value, inside: bool = False) -> str:
    """The text print writes for a value; strings inside lists and dictionaries are quoted."""
    if isinstance(value, str):
        return '"' + value.translate(DISPLAY_ESCAPES) + '"' if inside else value
    if isinstance(value, list):
        return "[" + ", ".join(show(item, True) for item in value) + "]"
    if isinstance(value, dict):
        entries = (f"{show(k, True)}: {show(v, True)}" for k, v in value.items())
        return "{" + ", ".join(entries) + "}"
''')
sub('''def builtin_len(rt: Runtime, args: list[Value], tok: Token) -> Value:
    value = args[0]
    if not isinstance(value, (str, list)):
        raise fail(tok, "type error")
    return len(value)
''', '''def builtin_len(rt: Runtime, args: list[Value], tok: Token) -> Value:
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
''')
sub('''def equal(a: Value, b: Value, tok: Token) -> bool:
    """== on two values: lists pairwise, stopping at the first unequal pair; functions fail."""
    if isinstance(a, (Closure, Builtin)) or isinstance(b, (Closure, Builtin)):
        raise fail(tok, "type error")
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(equal(x, y, tok) for x, y in zip(a, b))
    return type(a) is type(b) and a == b
''', '''def kind(value: Value) -> str:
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
''')
sub('''    "sort": Builtin("sort", 1, 2, builtin_sort),''', '''    "sort": Builtin("sort", 1, 2, builtin_sort),
    "keys": Builtin("keys", 1, 1, builtin_keys),
    "values": Builtin("values", 1, 1, builtin_values),
    "items": Builtin("items", 1, 1, builtin_items),
    "has": Builtin("has", 2, 2, builtin_has),
    "put": Builtin("put", 3, 3, builtin_put),
    "remove": Builtin("remove", 2, 2, builtin_remove),''')
sub('''        seq = self.target.eval(rt, local)
        position = self.index.eval(rt, local)
        if not isinstance(seq, (str, list)) or not isinstance(position, int):''', '''        seq = self.target.eval(rt, local)
        position = self.index.eval(rt, local)
        if isinstance(seq, dict):
            wanted = key(position, self.tok)
            if wanted not in seq:
                raise fail(self.tok, "key not found")
            return seq[wanted]
        if not isinstance(seq, (str, list)) or not isinstance(position, int):''')
sub('''@dataclass(slots=True)
class ListLiteral(Node):''', '''@dataclass(slots=True)
class DictLiteral(Node):
    entries: list[tuple[Node, Token, Node]]  # key, the ":" after it, value

    def eval(self, rt: Runtime, local: Locals) -> Value:
        result: dict[Key, Value] = {}
        for key_node, colon, value_node in self.entries:
            k = key(key_node.eval(rt, local), colon)
            result[k] = value_node.eval(rt, local)
        return result


@dataclass(slots=True)
class ListLiteral(Node):''')
sub('''            self.expect("sym", "]", "']'")
            return ListLiteral(elements)''', '''            self.expect("sym", "]", "']'")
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
            return DictLiteral(entries)''')
(ROOT / "reference/phase5").mkdir(exist_ok=True)
(ROOT / "reference/phase5/main.py").write_text(src)
print("phase5", src.count("\n"), "lines")
