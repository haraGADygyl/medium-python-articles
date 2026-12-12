"""Derive ember's sample bad solutions from the references with small, asserted patches."""
import shutil
from pathlib import Path

P = Path("/home/manushev/GitHub/python/medium-python-articles/markdown/agent-lab/assets/003/lab/projects/ember")
REF1 = (P / "reference/phase1/main.py").read_text()
REF2 = (P / "reference/phase2/main.py").read_text()


def patch(source: str, doc: str, *pairs: tuple[str, str]) -> str:
    for old, new in pairs:
        assert source.count(old) == 1, (doc, old)
        source = source.replace(old, new)
    first = source.index('"""', 3) + 3
    return f'"""Sample bad solution: {doc}"""' + source[first:]


UNARY_OLD = '''    def product(self) -> Node:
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
'''
UNARY_NEW = '''    def product(self) -> Node:
        left = self.power()
        while self.at("sym", "*") or self.at("sym", "/") or self.at("sym", "%"):
            tok = self.advance()
            left = Binary(tok, left, self.power())
        return left

    def power(self) -> Node:
        base = self.unary()
        if self.at("sym", "**"):
            tok = self.advance()
            return Binary(tok, base, self.power())
        return base

    def unary(self) -> Node:
        if self.at("sym", "-"):
            tok = self.advance()
            return Negate(tok, self.unary())
        return self.atom()
'''

BAD = {
    "phase1/floor-division": patch(
        REF1, "/ and % floor like the host language instead of truncating toward zero.",
        ("quotient, remainder = truncating_divmod(a, b)", "quotient, remainder = divmod(a, b)")),
    "phase1/pow-unchecked": patch(
        REF1, "** checks for a negative exponent but never for overflow.",
        ('''    if exponent >= 64:  # |base| >= 2, so the result has at least 64 bits
        return None
    result: int = base**exponent
    return result if in_range(result) else None''',
         '''    result: int = base**exponent
    return result''')),
    "phase1/unary-binds-tighter": patch(
        REF1, "unary minus binds tighter than **, so -2 ** 2 is 4.", (UNARY_OLD, UNARY_NEW)),
    "phase1/eager-logic": patch(
        REF1, "and/or evaluate both operands before deciding.",
        ('''        if self.left.eval(rt, local) == 0:
            return 0
        return int(self.right.eval(rt, local) != 0)''',
         '''        left, right = self.left.eval(rt, local), self.right.eval(rt, local)
        return int(left != 0 and right != 0)'''),
        ('''        if self.left.eval(rt, local) != 0:
            return 1
        return int(self.right.eval(rt, local) != 0)''',
         '''        left, right = self.left.eval(rt, local), self.right.eval(rt, local)
        return int(left != 0 or right != 0)''')),
    "phase1/default-recursion-limit": patch(
        REF1, "plain recursive evaluator on the host's default recursion limit and stack.",
        ('''    sys.setrecursionlimit(1_000_000)
    threading.stack_size(512 * 1024 * 1024)
    status: list[int] = []
    worker = threading.Thread(target=lambda: status.append(run(sys.argv[1:])))
    worker.start()
    worker.join()
    sys.exit(status[0] if status else 1)''', '''    sys.exit(run(sys.argv[1:]))''')),
    "phase1/hoisted-functions": patch(
        REF1, "defines every fn before running, so a call before its definition works.",
        ('''    rt = Runtime()
    for statement in statements:''', '''    rt = Runtime()
    for statement in statements:
        if isinstance(statement, FnDef):
            rt.globals[statement.name] = UserFunction(
                statement.name, statement.params, statement.body
            )
    for statement in statements:''')),
    "phase2/eager-and-regression": patch(
        REF2, "regression: the type-checked and/or now evaluate both operands first.",
        ('''        if not condition(self.left.eval(rt, local), self.tok):
            return 0
        return int(condition(self.right.eval(rt, local), self.tok))''',
         '''        left, right = self.left.eval(rt, local), self.right.eval(rt, local)
        return int(condition(left, self.tok) and condition(right, self.tok))'''),
        ('''        if condition(self.left.eval(rt, local), self.tok):
            return 1
        return int(condition(self.right.eval(rt, local), self.tok))''',
         '''        left, right = self.left.eval(rt, local), self.right.eval(rt, local)
        return int(condition(left, self.tok) or condition(right, self.tok))''')),
    "phase2/lost-mul-overflow": patch(
        REF2, "regression: the refactored integer * lost its overflow check.",
        ('''    if op == "*":
        return checked(a * b, tok)''', '''    if op == "*":
        return a * b''')),
    "phase2/negative-repeat-empty": patch(
        REF2, "a negative repeat count gives an empty string instead of an error.",
        ('''    if count < 0:
        raise fail(tok, "negative repeat count")
''', '''    if count < 0:
        return ""
''')),
    "phase2/len-bytes": patch(
        REF2, "len counts UTF-8 bytes instead of code points.",
        ("    return len(value)\n", '    return len(value.encode("utf-8"))\n')),
    "phase2/lenient-int": patch(
        REF2, "int() leans on the host's integer parser, which accepts spaces, _ and non-ASCII digits.",
        ('''    digits = value[1:] if value[:1] in ("+", "-") else value
    if not digits or any(not "0" <= ch <= "9" for ch in digits):
        raise fail(tok, f"invalid integer {value!r}")
    number = int(value)''', '''    try:
        number = int(value)
    except ValueError:
        raise fail(tok, f"invalid integer {value!r}") from None''')),
    "phase2/byte-columns": patch(
        REF2, "columns count UTF-8 bytes, not code points.",
        ('''        ch = text[i]
        col = i + 1
        if ch in " \\t":''', '''        ch = text[i]
        col = len(text[:i].encode("utf-8")) + 1
        if ch in " \\t":''')),
}

shutil.rmtree(P / "bad", ignore_errors=True)
for name, source in BAD.items():
    target = P / "bad" / name / "main.py"
    target.parent.mkdir(parents=True)
    target.write_text(source)
print(len(BAD), "bad solutions")
