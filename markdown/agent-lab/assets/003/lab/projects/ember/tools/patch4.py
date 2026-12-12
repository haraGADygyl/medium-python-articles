"""Build reference/phase4/main.py (functions as values) from reference/phase3/main.py."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
src = (ROOT / "reference/phase3/main.py").read_text()


def sub(old: str, new: str) -> None:
    global src
    assert src.count(old) == 1, old
    src = src.replace(old, new)


sub('"""ember: reference interpreter for spec3/README.md (integers, strings and lists)."""',
    '"""ember: reference interpreter for spec4/README.md (lists, functions as values, closures)."""')
sub('KEYWORDS = frozenset({"let", "fn", "print", "if", "then", "else", "and", "or", "not"})',
    'KEYWORDS = frozenset({"let", "fn", "print", "if", "then", "else", "and", "or", "not", "in"})')
sub('    "**", "==", "!=", "<=", ">=", "+",', '    "**", "==", "!=", "<=", ">=", "=>", "+",')
sub("type Value = int | str | list[Value]\n", "type Value = int | str | list[Value] | Closure | Builtin\n")
sub('''@dataclass(slots=True)
class UserFunction:
    name: str
    params: list[str]
    body: Node
''', '''@dataclass(eq=False, slots=True)
class Closure:
    """A user-defined function: named by a fn statement, or anonymous with captured locals."""

    name: str | None
    params: list[str]
    body: Node
    captured: dict[str, Value] | None
''')
sub("    apply: Callable[[list[Value], Token], Value]\n",
    "    apply: Callable[[Runtime, list[Value], Token], Value]\n")
sub("Binding = Value | UserFunction\n", "")
sub("        self.globals: dict[str, Binding] = {}", "        self.globals: dict[str, Value] = {}")
src, count = re.subn(r"def (builtin_\w+)\(args: list\[Value\], tok: Token\)",
                     r"def \1(rt: Runtime, args: list[Value], tok: Token)", src)
assert count == 10, count
sub('''    if isinstance(value, list):
        return "[" + ", ".join(show(item) for item in value) + "]"
    return str(value)
''', '''    if isinstance(value, list):
        return "[" + ", ".join(show(item) for item in value) + "]"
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


def equal(a: Value, b: Value, tok: Token) -> bool:
    """== on two values: lists pairwise, stopping at the first unequal pair; functions fail."""
    if isinstance(a, (Closure, Builtin)) or isinstance(b, (Closure, Builtin)):
        raise fail(tok, "type error")
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(equal(x, y, tok) for x, y in zip(a, b))
    return type(a) is type(b) and a == b
''')
sub('''    "range": Builtin("range", 2, 2, builtin_range),
}''', '''    "range": Builtin("range", 2, 2, builtin_range),
    "map": Builtin("map", 2, 2, builtin_map),
    "filter": Builtin("filter", 2, 2, builtin_filter),
    "fold": Builtin("fold", 3, 3, builtin_fold),
    "sort": Builtin("sort", 1, 2, builtin_sort),
}''')
sub('''        value = rt.globals.get(name)
        if isinstance(value, (int, str, list)):
            return value
        if value is None and name not in BUILTINS:
            raise fail(self.tok, f"undefined name {name}")
        raise fail(self.tok, f"{name} is a function, not a value")
''', '''        value = rt.globals.get(name)
        if value is not None:
            return value
        builtin = BUILTINS.get(name)
        if builtin is None:
            raise fail(self.tok, f"undefined name {name}")
        return builtin
''')
start = src.index("@dataclass(slots=True)\nclass Call(Node):")
end = src.index("@dataclass(slots=True)\nclass Negate(Node):")
src = src[:start] + '''@dataclass(slots=True)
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


''' + src[end:]
sub('''        if op == "==":
            return int(type(a) is type(b) and a == b)
        if op == "!=":
            return int(type(a) is not type(b) or a != b)
''', '''        if op == "==" or op == "!=":
            return int(equal(a, b, tok) == (op == "=="))
''')
sub('''        elif self.at("kw", "fn"):
            self.advance()
            name = self.binding_name()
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
            self.expect("sym", "=", "'='")
            statement = FnDef(name, params, self.expr())''', '''        elif self.at("kw", "fn"):
            self.advance()
            name = self.binding_name()
            params = self.parameters()
            self.expect("sym", "=", "'='")
            statement = FnDef(name, params, self.expr())''')
sub('''    def expr(self) -> Node:
        if self.at("kw", "if"):''', '''    def parameters(self) -> list[str]:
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
        if self.at("kw", "if"):''')
sub('''    def postfix(self) -> Node:
        node = self.atom()
        while self.at("sym", "["):
            tok = self.advance()
            index = self.expr()
            self.expect("sym", "]", "']'")
            node = Index(tok, node, index)
        return node
''', '''    def postfix(self) -> Node:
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
''')
sub('''        if tok.kind == "name":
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
''', '''        if tok.kind == "name":
            self.advance()
            return Name(tok)
''')
sub('''            rt.globals[statement.name] = UserFunction(
                statement.name, statement.params, statement.body
            )''', '''            rt.globals[statement.name] = Closure(
                statement.name, statement.params, statement.body, None
            )''')
(ROOT / "reference/phase4/main.py").parent.mkdir(exist_ok=True)
(ROOT / "reference/phase4/main.py").write_text(src)
print("phase4", src.count("\n"), "lines")
