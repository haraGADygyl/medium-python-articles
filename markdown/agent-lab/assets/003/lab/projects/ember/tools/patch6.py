"""Build reference/phase6/main.py (statement blocks, loops, set) from reference/phase5/main.py."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
src = (ROOT / "reference/phase5/main.py").read_text()


def sub(old: str, new: str) -> None:
    global src
    assert src.count(old) == 1, old
    src = src.replace(old, new)


sub('"""ember: reference interpreter for spec5/README.md (dictionaries, quoted display, strict ==)."""',
    '"""ember: reference interpreter for spec6/README.md (blocks, loops, set; dictionaries, closures)."""')
sub('KEYWORDS = frozenset({"let", "fn", "print", "if", "then", "else", "and", "or", "not", "in"})',
    'KEYWORDS = frozenset({\n    "let", "fn", "print", "if", "then", "else", "and", "or", "not", "in",\n'
    '    "set", "while", "do", "for", "end", "break", "continue",\n})')
sub('''@dataclass(slots=True)
class Print:
    exprs: list[Node]


Statement = Let | FnDef | Print
''', '''@dataclass(slots=True)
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
''')
sub('''class Parser:
    def __init__(self, tokens: list[Token]) -> None:
        self.tokens = tokens
        self.pos = 0
''', '''class Parser:
    def __init__(self, tokens: list[Token], blocks: Blocks) -> None:
        self.tokens = tokens
        self.pos = 0
        self.blocks = blocks
''')
sub('''    def line(self) -> Statement | None:
        if self.at("end"):
            return None
        statement: Statement
        if self.at("kw", "let"):''', '''    def line(self) -> Statement | ElseLine | EndLine | None:
        if self.at("end"):
            return None
        statement: Statement | ElseLine | EndLine
        if self.at("kw", "let"):''')
sub('''        elif self.at("kw", "fn"):
            self.advance()
            name = self.binding_name()
            params = self.parameters()''', '''        elif self.at("kw", "fn"):
            self.blocks.check_fn(self.advance())
            name = self.binding_name()
            params = self.parameters()''')
sub('''            statement = Print(exprs)
        else:
            raise self.error("expected let, fn or print")''', '''            statement = Print(exprs)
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
            raise self.error("expected a statement")''')
sub('''def parse_program(source: str) -> list[Statement]:
    statements: list[Statement] = []
    for number, text in enumerate(source.split("\\n"), start=1):
        if text.endswith("\\r"):
            text = text[:-1]
        statement = Parser(tokenize_line(text, number)).line()
        if statement is not None:
            statements.append(statement)
    return statements
''', '''def parse_program(source: str) -> list[Statement]:
    blocks = Blocks()
    for number, text in enumerate(source.split("\\n"), start=1):
        if text.endswith("\\r"):
            text = text[:-1]
        item = Parser(tokenize_line(text, number), blocks).line()
        if item is not None:
            blocks.add(item)
    return blocks.finish()
''')
start = src.index("def execute(statements: list[Statement], out: Callable[[str], object]) -> None:")
end = src.index("def run(args: list[str]) -> int:")
src = src[:start] + '''class Absent:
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
            values = [show(expr.eval(rt, env)) for expr in statement.exprs]
            self.out(" ".join(values) + "\\n")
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


''' + src[end:]
(ROOT / "reference/phase6").mkdir(exist_ok=True)
(ROOT / "reference/phase6/main.py").write_text(src)
print("phase6", src.count("\n"), "lines")
