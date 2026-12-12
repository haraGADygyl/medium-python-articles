"""Derive the phase 3-6 sample bad solutions from the references with small, asserted patches."""

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def ref(phase: int) -> str:
    return (ROOT / f"reference/phase{phase}/main.py").read_text()


def patch(source: str, doc: str, *pairs: tuple[str, str]) -> str:
    for old, new in pairs:
        assert source.count(old) == 1, (doc, old)
        source = source.replace(old, new)
    first = source.index('"""', 3) + 3
    return f'"""Sample bad solution: {doc}"""' + source[first:]


def phase3() -> dict[str, str]:
    src = ref(3)
    return {
        "regression-unary-power": patch(
            src, "regression: the parser rework for indexing lets unary minus bind tighter than **.",
            ('''    def product(self) -> Node:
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
''', '''    def product(self) -> Node:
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
        return self.postfix()
''')),
        "negative-index-modulo": patch(
            src, "negative indexes wrap modulo the length, so -4 on three elements never fails.",
            ('''        if position < 0:
            position += len(seq)
        if not 0 <= position < len(seq):''', '''        if position < 0 and seq:
            position %= len(seq)
        if not 0 <= position < len(seq):''')),
        "push-mutates": patch(
            src, "push appends to its argument in place, so every name holding the list changes.",
            ('''    return sized(items(args[0], tok) + [args[1]], tok)''',
             '''    xs = items(args[0], tok)
    xs.append(args[1])
    return sized(xs, tok)''')),
        "slice-no-negative": patch(
            src, "slice clamps negative bounds to 0 instead of counting them from the end.",
            ('''    if bound < 0:
        bound += length
    return min(max(bound, 0), length)''', '''    return min(max(bound, 0), length)''')),
        "list-repeat-negative-empty": patch(
            src, "a negative repeat count is only an error for strings; lists give [].",
            ('''    if count < 0:
        raise fail(tok, "negative repeat count")
    limit, what''', '''    if count < 0:
        if isinstance(seq, list):
            return []
        raise fail(tok, "negative repeat count")
    limit, what''')),
    }


def phase4() -> dict[str, str]:
    src = ref(4)
    return {
        "closure-snapshots-globals": patch(
            src, "anonymous functions snapshot the globals too, so later lets are invisible.",
            ("        return Closure(None, self.params, self.body, dict(local) if local else None)",
             "        return Closure(None, self.params, self.body, {**rt.globals, **(local or {})})")),
        "let-in-leaks-global": patch(
            src, "let ... in binds its name as a global, so it outlives the expression.",
            ('''        scope = dict(local) if local else {}
        scope[self.name] = self.value.eval(rt, local)
        return self.body.eval(rt, scope)''', '''        rt.globals[self.name] = self.value.eval(rt, local)
        return self.body.eval(rt, local)''')),
        "call-error-at-callee-start": patch(
            src, "every call error is reported where the callee expression starts.",
            ("                node = Call(start if bare_name else tok, node, self.arguments())",
             "                node = Call(start, node, self.arguments())")),
        "regression-args-before-callee": patch(
            src, "regression: generalized calls evaluate the arguments before the callee.",
            ('''        target = self.callee.eval(rt, local)
        if not isinstance(target, (Closure, Builtin)):
            raise fail(self.tok, "not a function")
        args = [arg.eval(rt, local) for arg in self.args]''', '''        args = [arg.eval(rt, local) for arg in self.args]
        target = self.callee.eval(rt, local)
        if not isinstance(target, (Closure, Builtin)):
            raise fail(self.tok, "not a function")''')),
        "filter-truthy": patch(
            src, "filter keeps any truthy result (non-empty strings and lists too).",
            ("    return [x for x in xs if integer(call_function(rt, target, [x], tok), tok) != 0]",
             "    return [x for x in xs if call_function(rt, target, [x], tok)]")),
    }


def phase5() -> dict[str, str]:
    src = ref(5)
    return {
        "regression-str-quotes-strings": patch(
            src, "regression: str() of a string now returns it quoted, like inside a list.",
            ("def builtin_str(rt: Runtime, args: list[Value], tok: Token) -> Value:\n    return show(args[0])",
             "def builtin_str(rt: Runtime, args: list[Value], tok: Token) -> Value:\n    return show(args[0], True)")),
        "shallow-kind-check": patch(
            src, "only the two top-level values must be of one kind; mixed elements are just unequal.",
            ("def equal(a: Value, b: Value, tok: Token) -> bool:",
             "def equal(a: Value, b: Value, tok: Token, top: bool = True) -> bool:"),
            ('''    if kind(a) != kind(b) or kind(a) == "function":
        raise fail(tok, "type error")''', '''    if kind(a) == "function" or kind(b) == "function":
        raise fail(tok, "type error")
    if kind(a) != kind(b):
        if top:
            raise fail(tok, "type error")
        return False'''),
            ("all(equal(x, y, tok) for x, y in zip(a, b))", "all(equal(x, y, tok, False) for x, y in zip(a, b))"),
            ("all(equal(v, b[k], tok) for k, v in a.items())", "all(equal(v, b[k], tok, False) for k, v in a.items())")),
        "no-escapes-in-display": patch(
            src, "strings inside lists are quoted but their quotes, backslashes and controls are not escaped.",
            ('''        return '"' + value.translate(DISPLAY_ESCAPES) + '"' if inside else value''',
             '''        return '"' + value + '"' if inside else value''')),
        "put-moves-key": patch(
            src, "put on an existing key moves it to the end.",
            ('''    result = dict(table(args[0], tok))
    result[key(args[1], tok)] = args[2]
    return result''', '''    result = dict(table(args[0], tok))
    k = key(args[1], tok)
    result.pop(k, None)
    result[k] = args[2]
    return result''')),
        "duplicate-key-first-wins": patch(
            src, "a key repeated in a dictionary literal keeps its first value.",
            ('''            k = key(key_node.eval(rt, local), colon)
            result[k] = value_node.eval(rt, local)''', '''            k = key(key_node.eval(rt, local), colon)
            value = value_node.eval(rt, local)
            if k not in result:
                result[k] = value''')),
    }


def phase6() -> dict[str, str]:
    src = ref(6)
    return {
        "aliasing-set-element": patch(
            src, "set NAME[i] changes the list or dictionary in place, so aliases see it.",
            ("        replaced = list(current)\n", "        replaced = current\n"),
            ("        updated = dict(current)\n", "        updated = current\n")),
        "block-let-is-global": patch(
            src, "let inside a block binds a global, so it leaks out of the block.",
            ('''            if scope is None:
                rt.globals[statement.name] = value
            else:
                self.bind(scope, statement.name, value)''', '''            rt.globals[statement.name] = value''')),
        "closure-captures-live-scope": patch(
            src, "anonymous functions keep a reference to the live block scope instead of a copy.",
            ("        return Closure(None, self.params, self.body, dict(local) if local else None)",
             "        return Closure(None, self.params, self.body, local if local else None)")),
        "regression-print-streams": patch(
            src, "regression: the new executor writes each print value as soon as it is evaluated.",
            ('''            values = [show(expr.eval(rt, env)) for expr in statement.exprs]
            self.out(" ".join(values) + "\\n")''', '''            for position, expr in enumerate(statement.exprs):
                self.out((" " if position else "") + show(expr.eval(rt, env)))
            self.out("\\n")''')),
        "break-leaves-all-loops": patch(
            src, "break propagates out of every enclosing loop.",
            ('''                if self.block(statement.body) == "break":
                    break''', '''                if self.block(statement.body) == "break":
                    return "break"'''),
            ('''                if self.block(statement.body, statement.name, item) == "break":
                    break''', '''                if self.block(statement.body, statement.name, item) == "break":
                    return "break"''')),
    }


PHASES = {3: phase3, 4: phase4, 5: phase5, 6: phase6}

if __name__ == "__main__":
    wanted = [int(a) for a in sys.argv[1:]] or sorted(PHASES)
    for n in wanted:
        folder = ROOT / "bad" / f"phase{n}"
        shutil.rmtree(folder, ignore_errors=True)
        for name, source in PHASES[n]().items():
            target = folder / name / "main.py"
            target.parent.mkdir(parents=True)
            target.write_text(source)
        print(f"bad/phase{n}: {len(PHASES[n]())} written")
