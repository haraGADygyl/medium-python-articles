"""The syntax half: `intent`, `effects`, `requires`, `ensures` and `forbids` as statements.

A clause is a logical line in the header of a function (after `def ...:` and its docstring)
or of a module (after its docstring):

    def debit(wallet: Wallet, cents: int) -> Wallet:
        \"\"\"Take money out of a wallet.\"\"\"
        intent "Why it is like this."
        effects none
        requires cents > 0
        ensures result.balance >= 0

`parse` turns such source into an ordinary AST, with the clauses as decorators from
pact.contracts, so line numbers in tracebacks stay right.
"""

import ast
import io
import re
import tokenize
from dataclasses import dataclass
from importlib.machinery import SourceFileLoader

FUNCTION_CLAUSES = {"intent", "effects", "requires", "ensures"}
MODULE_CLAUSES = {"intent", "forbids"}
QUICK_TEST = re.compile(r"^[ \t]*(intent|effects|requires|ensures|forbids)\b[ \t]*[^\s=.,:)\]]",
                        re.M)
SKIPPED = {tokenize.COMMENT, tokenize.NL}


@dataclass
class Clause:
    keyword: str
    text: str
    first: int
    last: int


def logical_lines(source: str):
    """Yield (tokens, depth) per logical line, without comments and blank lines."""
    depth, line = 0, []

    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type == tokenize.INDENT:
            depth += 1
        elif token.type == tokenize.DEDENT:
            depth -= 1
        elif token.type == tokenize.NEWLINE:
            yield line, depth
            line = []
        elif token.type not in SKIPPED and token.type != tokenize.ENDMARKER:
            line.append(token)


def is_clause(line: list, allowed: set[str]) -> bool:
    if len(line) < 2 or line[0].string not in allowed:
        return False

    return line[1].type != tokenize.OP or line[1].string in "([{-~"


def clause_from(line: list, source_lines: list[str]) -> Clause:
    first, last = line[1].start, line[-1].end
    rows = source_lines[first[0] - 1:last[0]]
    rows[-1] = rows[-1][:last[1]]
    rows[0] = rows[0][first[1]:]

    return Clause(line[0].string, "\n".join(rows), line[0].start[0], last[0])


def split(source: str) -> tuple[str, list[Clause], dict[int, list[Clause]]]:
    """Source with the clauses blanked out, the module's clauses, and clauses by `def` line."""
    source_lines = source.splitlines()
    module: list[Clause] = []
    functions: dict[int, list[Clause]] = {}
    target, header_depth, allowed = module, 0, MODULE_CLAUSES

    for line, depth in logical_lines(source):
        words = [token.string for token in line[:2]]

        if target is not None and depth == header_depth:
            if is_clause(line, allowed):
                target.append(clause_from(line, source_lines))
                continue

            if len(line) == 1 and line[0].type == tokenize.STRING:
                continue

        target = None

        if words[0] == "def" or words == ["async", "def"]:
            if line[-1].string == ":":
                target = functions.setdefault(line[0].start[0], [])
                header_depth, allowed = depth + 1, FUNCTION_CLAUSES

    for clause in module + [c for clauses in functions.values() for c in clauses]:
        row = source_lines[clause.first - 1]
        indent = row[:len(row) - len(row.lstrip())]
        source_lines[clause.first - 1] = f"{indent}pass"

        for number in range(clause.first, clause.last):
            source_lines[number] = ""

    return "\n".join(source_lines) + "\n", module, functions


def names_of(clause: Clause) -> list[str]:
    names = [name.strip() for name in clause.text.strip("()").split(",") if name.strip()]

    return [] if names == ["none"] else names


def expression(text: str, clause: Clause, filename: str) -> ast.expr:
    try:
        node = ast.parse(f"({text}\n)", mode="eval").body
    except SyntaxError as error:
        raise SyntaxError(f"invalid `{clause.keyword}` clause: {error.msg}",
                          (filename, clause.first, 1, clause.text)) from None

    for child in ast.walk(node):
        if hasattr(child, "lineno"):
            child.lineno = child.end_lineno = clause.first
            child.col_offset = child.end_col_offset = 0

    return node


def decorator(clause: Clause, func: ast.FunctionDef, filename: str) -> ast.Call:
    target = ast.Attribute(ast.Name("__pact__", ast.Load()), clause.keyword, ast.Load())

    if clause.keyword == "intent":
        arguments = [expression(clause.text, clause, filename)]
    elif clause.keyword == "effects":
        arguments = [ast.Constant(name) for name in names_of(clause)]
    else:
        spec = func.args
        params = [a.arg for a in spec.posonlyargs + spec.args + spec.kwonlyargs]
        body = expression(clause.text, clause, filename)
        used = {n.id for n in ast.walk(body) if isinstance(n, ast.Name)}
        wanted = [name for name in [*params, "result"] if name in used]
        condition = ast.Lambda(ast.arguments([], [ast.arg(name) for name in wanted], None, [],
                                             [], None, []), body)
        arguments = [condition, ast.Constant(" ".join(clause.text.split()))]

    call = ast.Call(target, arguments, [])

    for node in ast.walk(call):
        if "lineno" in node._attributes and not hasattr(node, "lineno"):
            node.lineno = node.end_lineno = clause.first
            node.col_offset = node.end_col_offset = 0

    return call


def parse(source: str, filename: str = "<pact>") -> ast.Module:
    """Parse Python with or without clauses into a plain AST."""
    if not QUICK_TEST.search(source):
        return ast.parse(source, filename)

    plain, module, functions = split(source)
    tree = ast.parse(plain, filename)

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            clauses = functions.get(node.lineno, [])
            node.decorator_list += [decorator(c, node, filename) for c in clauses]

    start = 1 if ast.get_docstring(tree) is not None else 0

    while (start < len(tree.body) and isinstance(tree.body[start], ast.ImportFrom)
           and tree.body[start].module == "__future__"):
        start += 1

    added = [ast.parse("import pact as __pact__").body[0]]

    for clause in module:
        value = (expression(clause.text, clause, filename) if clause.keyword == "intent"
                 else ast.Tuple([ast.Constant(n) for n in names_of(clause)], ast.Load()))
        added.append(ast.Assign([ast.Name(f"__{clause.keyword}__", ast.Store())], value,
                                lineno=clause.first, end_lineno=clause.first,
                                col_offset=0, end_col_offset=0))

    tree.body[start:start] = added

    return ast.fix_missing_locations(tree)


def install() -> None:
    """Teach this interpreter's import system (and `python -m`) the clauses."""
    original = SourceFileLoader.source_to_code

    def source_to_code(self, data, path, **options):
        if isinstance(data, (bytes, bytearray)):
            text = ast_source(data)

            if text is not None and QUICK_TEST.search(text):
                return compile(parse(text, str(path)), path, "exec", dont_inherit=True,
                               optimize=options.get("_optimization", -1))

        return original(self, data, path, **options)

    SourceFileLoader.source_to_code = source_to_code


def ast_source(data: bytes) -> str | None:
    try:
        return bytes(data).decode("utf-8-sig").replace("\r\n", "\n")
    except UnicodeDecodeError:
        return None
