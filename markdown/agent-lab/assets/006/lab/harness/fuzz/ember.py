"""Random test cases for ember.

Two halves. `Oracle` is a small second implementation of the README, written apart from the
reference: it parses and runs a candidate program and raises `Ambiguous` when the program touches
something the README does not settle (see AVOIDED) or `Budget` when it would run for too long.
`Gen` writes typed programs a chunk at a time, and uses the oracle to keep chunks that do what the
case wants: succeed, fail at run time, or have a syntax error.
"""

import random
import re
import sys

AVOIDED = [
    "a carriage return at the very end of a file with no line feed after it (the README calls it "
    "a bad character, the reference ignores it)",
    "str() of a list or dictionary whose text is longer than 1000000 code points (the README says "
    "no operation may make such a string, the reference makes it)",
    "a string literal with a bad escape at a place where no string can go (position of the "
    "literal or of the backslash)",
    "map, filter, fold or sort over an empty list with a function of the wrong arity",
    "filter or sort where a wrong-kind result and an error inside a later call compete",
    "sort of a single element that is neither an integer nor a string",
    "digit runs longer than 4000 digits, in a literal or given to int()",
    "files that are not valid UTF-8, a byte order mark, NUL characters",
    "nesting beyond 1000 levels, or nesting of kinds the README does not promise (calls, blocks, "
    "dictionaries, values built by loops) beyond a few levels",
    "programs that are only slow (no time limit is written down)",
]

INT_MAX = (1 << 63) - 1
INT_MIN = -(1 << 63)
LIMIT = 1_000_000
KEYWORDS = set("let fn print if then else and or not in set while do for end break continue".split())
ARITY = {
    "abs": (1, 1), "min": (1, None), "max": (1, None), "gcd": (2, 2), "len": (1, 1),
    "str": (1, 1), "int": (1, 1), "push": (2, 2), "slice": (3, 3), "range": (2, 2),
    "map": (2, 2), "filter": (2, 2), "fold": (3, 3), "sort": (1, 2), "keys": (1, 1),
    "values": (1, 1), "items": (1, 1), "has": (2, 2), "put": (3, 3), "remove": (2, 2),
}
SPACE = re.compile(r"(?:[ \t]|#[^\n]*)*")
TOKEN = re.compile(
    r'(?P<int>[0-9]+)|(?P<name>[A-Za-z_][A-Za-z0-9_]*)|(?P<str>"(?:[^"\\]|\\["\\nt])*")'
    r"|(?P<sym>\*\*|==|!=|<=|>=|=>|[-+*/%<>=(),\[\]{}:])")
UNESCAPE = {'\\"': '"', "\\\\": "\\", "\\n": "\n", "\\t": "\t"}


def stderr_key(text: str) -> str:
    found = re.match(r"error: (?:[0-9]+:[0-9]+:)?", text)
    return found.group().rstrip() if found else ""


# ---------------------------------------------------------------- oracle


class Failure(Exception):
    """An error the README describes, at (line, column)."""


class SyntaxFailure(Failure):
    pass


class Ambiguous(Exception):
    pass


class Budget(Exception):
    pass


class Fn:
    def __init__(self, name, params, body, env):
        self.name, self.params, self.body, self.env = name, params, body, env


def lex(text, line):
    """[(kind, text, line, col, end)], ending with an "end" or a "bad..." token."""
    out, i = [], 0
    while True:
        gap = SPACE.match(text, i).group()
        if "#" in gap:
            return [*out, ("end", "", line, i + gap.index("#") + 1, 0)]
        i += len(gap)
        if i == len(text):
            return [*out, ("end", "", line, i + 1, 0)]
        found = TOKEN.match(text, i)
        if not found:
            if text[i] == '"':
                j = i + 1
                while j < len(text) and text[j] != "\\" or text[j:j + 2] in UNESCAPE:
                    j += 2 if text[j] == "\\" else 1
                return [*out, ("badstr", j + 1 if j < len(text) else i + 1, line, i + 1, 0)]
            return [*out, ("badchar", text[i], line, i + 1, 0)]
        kind = found.lastgroup
        if found.group() in KEYWORDS:
            kind = "kw"
        out.append((kind, found.group(), line, i + 1, found.end()))
        i = found.end()


BINARY = [("or",), ("and",), None, ("==", "!=", "<", "<=", ">", ">="), ("+", "-"), ("*", "/", "%")]


class Parser:
    """Predictive parser for one line; nodes are tuples (operator, (line, col), ...)."""

    def __init__(self, tokens, blocks):
        self.toks, self.i, self.blocks = tokens, 0, blocks

    def fail(self, tok):
        if tok[0] == "badstr" and tok[1] != tok[3]:
            raise Ambiguous("bad escape where no string can go")
        raise SyntaxFailure(tok[2], tok[3])

    def at(self, *texts):
        tok = self.toks[self.i]
        return tok[0] in ("kw", "sym") and tok[1] in texts

    def take(self, *texts):
        tok = self.toks[self.i]
        if texts and not self.at(*texts):
            self.fail(tok)
        self.i += 1
        return tok

    def bind(self):
        tok = self.toks[self.i]
        if tok[0] != "name" or tok[1] in ARITY:
            self.fail(tok)
        self.i += 1
        return tok[1]

    def commas(self, close, item):
        out = []
        if not self.at(close):
            out.append(item())
            while self.at(","):
                self.i += 1
                out.append(item())
        self.take(close)
        return out

    def params(self):
        self.take("(")
        seen = []

        def one():
            tok = self.toks[self.i]
            name = self.bind()
            if name in seen:
                self.fail(tok)
            seen.append(name)
        self.commas(")", one)
        return seen

    def statement(self):
        tok = self.toks[self.i]
        if tok[0] == "end":
            return None
        word = self.take("let", "fn", "print", "set", "if", "while", "for", "else", "end",
                         "break", "continue")[1]
        pos = tok[2:4]
        if word == "let":
            name = self.bind()
            self.take("=")
            node = ("let", pos, name, self.expr())
        elif word == "fn":
            if self.blocks:
                self.fail(tok)
            name = self.bind()
            params = self.params()
            self.take("=")
            node = ("fn", pos, name, params, self.expr())
        elif word == "print":
            args = [self.expr()]
            while self.at(","):
                self.i += 1
                args.append(self.expr())
            node = ("print", pos, args)
        elif word == "set":
            where = self.toks[self.i][2:4]
            name, bracket, index = self.bind(), None, None
            if self.at("["):
                bracket = self.take()[2:4]
                index = self.expr()
                self.take("]")
            self.take("=")
            node = ("set", where, name, bracket, index, self.expr())
        elif word == "if" or word == "while":
            test = self.expr()
            self.take("then" if word == "if" else "do")
            node = (word, pos, test, [], [])
        elif word == "for":
            name = self.bind()
            self.take("in")
            value = self.expr()
            self.take("do")
            node = ("for", pos, value, [], name)
        else:
            inner = self.blocks[-1] if self.blocks else None
            if word == "else" and (not inner or inner[0] != "if" or inner[2]):
                self.fail(tok)
            if word == "end" and not inner:
                self.fail(tok)
            if word in ("break", "continue") and all(b[0] == "if" for b in self.blocks):
                self.fail(tok)
            node = (word, pos)
        if self.toks[self.i][0] != "end":
            self.fail(self.toks[self.i])
        return node

    def expr(self):
        if not self.at("let", "fn", "if"):
            return self.binary(0)
        tok = self.take()
        pos = tok[2:4]
        if tok[1] == "let":
            name = self.bind()
            self.take("=")
            value = self.expr()
            self.take("in")
            return ("letin", pos, name, value, self.expr())
        if tok[1] == "fn":
            params = self.params()
            self.take("=>")
            return ("lambda", pos, params, self.expr())
        test = self.expr()
        self.take("then")
        yes = self.expr()
        self.take("else")
        return ("cond", pos, test, yes, self.expr())

    def binary(self, level):
        if level == 2:
            if self.at("not"):
                pos = self.take()[2:4]
                return ("not", pos, self.binary(2))
            level = 3
        if level == 6:
            return self.unary()
        left = self.binary(level + 1)
        while self.at(*BINARY[level]):
            tok = self.take()
            left = (tok[1], tok[2:4], left, self.binary(level + 1))
            if level == 3:
                break
        return left

    def unary(self):
        if self.at("-"):
            pos = self.take()[2:4]
            return ("neg", pos, self.unary())
        base = self.postfix()
        if self.at("**"):
            tok = self.take()
            return ("**", tok[2:4], base, self.unary())
        return base

    def postfix(self):
        first = self.toks[self.i]
        node = self.atom()
        plain = first[0] == "name"
        while self.at("[", "("):
            tok = self.take()
            if tok[1] == "[":
                node = ("index", tok[2:4], node, self.expr())
                self.take("]")
            else:
                node = ("call", (first if plain else tok)[2:4], node, self.commas(")", self.expr))
            plain = False
        return node

    def atom(self):
        tok = self.toks[self.i]
        pos = tok[2:4]
        if tok[0] == "badstr":
            raise SyntaxFailure(tok[2], tok[1])
        if tok[0] == "int":
            if len(tok[1]) > 4000:
                raise Ambiguous("very long literal")
            if int(tok[1]) > INT_MAX:
                self.fail(tok)
            self.i += 1
            return ("const", pos, int(tok[1]))
        if tok[0] == "str":
            self.i += 1
            return ("const", pos, re.sub(r"\\.", lambda m: UNESCAPE[m.group()], tok[1][1:-1]))
        if tok[0] == "name":
            self.i += 1
            return ("name", pos, tok[1])
        opening = self.take("(", "[", "{")[1]
        if opening == "(":
            node = self.expr()
            self.take(")")
            return node
        if opening == "[":
            return ("list", pos, self.commas("]", self.expr))

        def entry():
            key = self.expr()
            colon = self.take(":")[2:4]
            return key, colon, self.expr()
        return ("dict", pos, self.commas("}", entry))


def parse(source, first=1):
    """The statements of a program; raises SyntaxFailure at the README's position."""
    if source.endswith("\r"):
        raise Ambiguous("final carriage return")
    top, blocks, bodies = [], [], []
    for number, text in enumerate(source.split("\n"), first):
        node = Parser(lex(text.removesuffix("\r"), number), blocks).statement()
        if node is None:
            continue
        if node[0] == "else":
            blocks[-1] = (*blocks[-1][:2], True)
            bodies[-1] = blocks[-1][1][4]
        elif node[0] == "end":
            blocks.pop()
            bodies.pop()
        else:
            (bodies[-1] if bodies else top).append(node)
            if node[0] in ("if", "while", "for"):
                blocks.append((node[0], node, False))
                bodies.append(node[3])
    if blocks:
        raise SyntaxFailure(*blocks[-1][1][1])
    return top


class Builtin:
    def __init__(self, name):
        self.name = name


BUILTINS = {name: Builtin(name) for name in ARITY}


def kind(value):
    return "fn" if isinstance(value, (Fn, Builtin)) else type(value).__name__


def show(value, inside=False):
    if isinstance(value, str):
        if not inside:
            return value
        return '"' + "".join({"\\": "\\\\", '"': '\\"', "\n": "\\n", "\t": "\\t"}.get(c, c)
                             for c in value) + '"'
    if isinstance(value, list):
        return "[" + ", ".join(show(v, True) for v in value) + "]"
    if isinstance(value, dict):
        return "{" + ", ".join(show(k, True) + ": " + show(v, True) for k, v in value.items()) + "}"
    if isinstance(value, (Fn, Builtin)):
        return f"<fn {value.name}>" if value.name else "<fn>"
    return str(value)


class Oracle:
    """Global state of a run. Environments are (frame, parent) chains of dictionaries."""

    def __init__(self, steps=20_000, depth=60, size=3_000):
        self.globals, self.out, self.depth = {}, [], 0
        self.steps, self.max_depth, self.size = steps, depth, size

    def fork(self):
        other = Oracle(self.steps, self.max_depth, self.size)
        other.globals = dict(self.globals)
        return other

    def run(self, source, first=1):
        for node in parse(source, first):
            self.execute(node, None)
        if sum(map(len, self.out)) > 20 * self.size:
            raise Budget

    # statements

    def block(self, nodes, env, frame):
        env = (frame, env)
        for node in nodes:
            signal = self.execute(node, env)
            if signal:
                return signal
        return None

    def execute(self, node, env):
        op, pos = node[0], node[1]
        if op == "let":
            value = self.ev(node[3], env)
            (env[0] if env else self.globals)[node[2]] = value
        elif op == "fn":
            self.globals[node[2]] = Fn(node[2], node[3], node[4], None)
        elif op == "print":
            self.out.append(" ".join([show(self.ev(n, env)) for n in node[2]]) + "\n")
        elif op == "set":
            self.assign(node, env)
        elif op == "if":
            return self.block(node[3] if self.truth(self.ev(node[2], env), pos) else node[4],
                              env, {})
        elif op == "while":
            while self.truth(self.ev(node[2], env), pos):
                if self.block(node[3], env, {}) == "break":
                    break
        elif op == "for":
            value = self.ev(node[2], env)
            if not isinstance(value, (list, str, dict)):
                raise Failure(*pos)
            for item in list(value):
                if self.block(node[3], env, {node[4]: item}) == "break":
                    break
        else:
            return op
        return None

    def assign(self, node, env):
        _, where, name, bracket, index, value = node
        full = env
        while env and name not in env[0]:
            env = env[1]
        frame = env[0] if env else self.globals
        if name not in frame:
            raise Failure(*where)
        if bracket is None:
            frame[name] = self.ev(value, full)
            return
        i, new = self.ev(index, full), self.ev(value, full)
        old = frame[name]
        if isinstance(old, list) and isinstance(i, int):
            if not -len(old) <= i < len(old):
                raise Failure(*bracket)
            i %= len(old)
            frame[name] = old[:i] + [new] + old[i + 1:]
        elif isinstance(old, dict) and isinstance(i, (int, str)):
            frame[name] = {**old, i: new}
        else:
            raise Failure(*bracket)

    # expressions

    def truth(self, value, pos):
        if not isinstance(value, int):
            raise Failure(*pos)
        return value != 0

    def ranged(self, value, pos):
        if not INT_MIN <= value <= INT_MAX:
            raise Failure(*pos)
        return value

    def sized(self, length, pos):
        if length > LIMIT:
            raise Failure(*pos)
        if length > self.size:
            raise Budget

    def ev(self, node, env):
        op, pos = node[0], node[1]
        self.steps -= 1
        if self.steps < 0:
            raise Budget
        if op == "const":
            return node[2]
        if op == "name":
            name = node[2]
            while env:
                if name in env[0]:
                    return env[0][name]
                env = env[1]
            if name in self.globals:
                return self.globals[name]
            if name in BUILTINS:
                return BUILTINS[name]
            raise Failure(*pos)
        if op == "call":
            target = self.ev(node[2], env)
            if kind(target) != "fn":
                raise Failure(*pos)
            return self.call(target, [self.ev(n, env) for n in node[3]], pos)
        if op == "list":
            return [self.ev(n, env) for n in node[2]]
        if op == "dict":
            out = {}
            for key, colon, value in node[2]:
                k = self.ev(key, env)
                if not isinstance(k, (int, str)):
                    raise Failure(*colon)
                out[k] = self.ev(value, env)
            return out
        if op == "lambda":
            frames = []
            while env:
                frames.append(env[0])
                env = env[1]
            seen = {}
            for frame in reversed(frames):
                seen.update(frame)
            return Fn(None, node[2], node[3], (seen, None))
        if op == "letin":
            return self.ev(node[4], ({node[2]: self.ev(node[3], env)}, env))
        if op == "cond":
            return self.ev(node[3] if self.truth(self.ev(node[2], env), pos) else node[4], env)
        if op == "not":
            return int(not self.truth(self.ev(node[2], env), pos))
        if op == "and":
            return int(self.truth(self.ev(node[2], env), pos)
                       and self.truth(self.ev(node[3], env), pos))
        if op == "or":
            return int(self.truth(self.ev(node[2], env), pos)
                       or self.truth(self.ev(node[3], env), pos))
        a = self.ev(node[2], env)
        if op == "neg":
            if not isinstance(a, int):
                raise Failure(*pos)
            return self.ranged(-a, pos)
        b = self.ev(node[3], env)
        if op == "index":
            return self.index(a, b, pos)
        if op in ("==", "!="):
            return int(self.equal(a, b, pos) == (op == "=="))
        return self.operate(op, a, b, pos)

    def index(self, a, i, pos):
        if isinstance(a, dict):
            if not isinstance(i, (int, str)) or i not in a:
                raise Failure(*pos)
            return a[i]
        if not isinstance(a, (str, list)) or not isinstance(i, int):
            raise Failure(*pos)
        if not -len(a) <= i < len(a):
            raise Failure(*pos)
        return a[i]

    def equal(self, a, b, pos):
        if kind(a) != kind(b) or kind(a) == "fn":
            raise Failure(*pos)
        if isinstance(a, list):
            if len(a) != len(b):
                return False
            return all(self.equal(x, y, pos) for x, y in zip(a, b))
        if isinstance(a, dict):
            if set(a) != set(b):
                return False
            return all(self.equal(a[k], b[k], pos) for k in a)
        return a == b

    def operate(self, op, a, b, pos):
        ints = isinstance(a, int) and isinstance(b, int)
        if op in ("<", "<=", ">", ">="):
            if not ints and not (isinstance(a, str) and isinstance(b, str)):
                raise Failure(*pos)
            return int({"<": a < b, "<=": a <= b, ">": a > b, ">=": a >= b}[op])
        if op == "+" and kind(a) == kind(b) and isinstance(a, (str, list)):
            self.sized(len(a) + len(b), pos)
            return a + b
        if op == "*" and not ints:
            if isinstance(a, int):
                a, b = b, a
            if not isinstance(a, (str, list)) or not isinstance(b, int) or b < 0:
                raise Failure(*pos)
            self.sized(len(a) * b, pos)
            return a * b if a else a
        if not ints:
            raise Failure(*pos)
        if op in ("/", "%"):
            if b == 0:
                raise Failure(*pos)
            quotient = abs(a) // abs(b) * (1 if (a < 0) == (b < 0) else -1)
            return self.ranged(quotient, pos) if op == "/" else a - quotient * b
        if op == "**":
            if b < 0:
                raise Failure(*pos)
            if abs(a) > 1:
                b = min(b, 64)
            elif b > 2:
                b = 2 - b % 2
            return self.ranged(a**b, pos)
        return self.ranged(a + b if op == "+" else a - b if op == "-" else a * b, pos)

    def call(self, target, args, pos):
        if isinstance(target, Fn):
            if len(args) != len(target.params):
                raise Failure(*pos)
            if self.depth >= self.max_depth:
                if self.max_depth < 10_000:
                    raise Budget
                raise Failure(*pos)
            self.depth += 1
            value = self.ev(target.body, (dict(zip(target.params, args)), target.env))
            self.depth -= 1
            return value
        low, high = ARITY[target.name]
        if len(args) < low or high is not None and len(args) > high:
            raise Failure(*pos)
        return getattr(Oracle, "do_" + target.name)(self, pos, *args)

    def need(self, pos, *pairs):
        for value, kinds in pairs:
            if kind(value) not in kinds.split():
                raise Failure(*pos)

    def do_abs(self, pos, x):
        self.need(pos, (x, "int"))
        return self.ranged(abs(x), pos)

    def do_min(self, pos, *xs):
        self.need(pos, *((x, "int") for x in xs))
        return min(xs)

    def do_max(self, pos, *xs):
        self.need(pos, *((x, "int") for x in xs))
        return max(xs)

    def do_gcd(self, pos, a, b):
        self.need(pos, (a, "int"), (b, "int"))
        while b:
            a, b = b, abs(a) % abs(b)
        return self.ranged(abs(a), pos)

    def do_len(self, pos, x):
        self.need(pos, (x, "str list dict"))
        return len(x)

    def do_str(self, pos, x):
        text = show(x)
        if len(text) > LIMIT:
            raise Ambiguous("str() longer than the string limit")
        return text

    def do_int(self, pos, x):
        self.need(pos, (x, "int str"))
        if isinstance(x, int):
            return x
        if len(x) > 4000:
            raise Ambiguous("very long digits")
        if not re.fullmatch(r"[+-]?[0-9]+", x):
            raise Failure(*pos)
        return self.ranged(int(x), pos)

    def do_push(self, pos, xs, v):
        self.need(pos, (xs, "list"))
        self.sized(len(xs) + 1, pos)
        return [*xs, v]

    def do_slice(self, pos, x, a, b):
        self.need(pos, (x, "str list"), (a, "int"), (b, "int"))
        a, b = (min(max(n + len(x) if n < 0 else n, 0), len(x)) for n in (a, b))
        return x[a:max(a, b)]

    def do_range(self, pos, a, b):
        self.need(pos, (a, "int"), (b, "int"))
        self.sized(b - a, pos)
        return list(range(a, b))

    def each(self, f, count, xs):
        """The arity of f must be visible: with no elements the README leaves it open."""
        if not xs:
            low, high = (len(f.params),) * 2 if isinstance(f, Fn) else ARITY[f.name]
            if count < low or high is not None and count > high:
                raise Ambiguous("wrong arity over an empty list")

    def do_map(self, pos, f, xs):
        self.need(pos, (f, "fn"), (xs, "list"))
        self.each(f, 1, xs)
        return [self.call(f, [x], pos) for x in xs]

    def do_filter(self, pos, f, xs):
        self.need(pos, (f, "fn"), (xs, "list"))
        self.each(f, 1, xs)
        return [x for x, r in zip(xs, self.results(pos, f, xs, lambda rs: kind(rs[-1]) == "int"))
                if r]

    def results(self, pos, f, xs, fine):
        """f of each element; a wrong kind of result must not compete with a later error."""
        out, wrong = [], False
        for x in xs:
            try:
                out.append(self.call(f, [x], pos))
            except Failure as error:
                if wrong and error.args != pos:
                    raise Ambiguous("wrong kind before a later error") from None
                raise
            wrong = wrong or not fine(out)
        if wrong:
            raise Failure(*pos)
        return out

    def do_fold(self, pos, f, acc, xs):
        self.need(pos, (f, "fn"), (xs, "list"))
        self.each(f, 2, xs)
        for x in xs:
            acc = self.call(f, [acc, x], pos)
        return acc

    def do_sort(self, pos, xs, *key):
        self.need(pos, (xs, "list"), *((k, "fn") for k in key))

        def fine(ks):
            return {kind(k) for k in ks} in ({"int"}, {"str"})
        if key:
            self.each(key[0], 1, xs)
            keys = self.results(pos, key[0], xs, fine) if len(xs) != 1 else [
                self.call(key[0], xs, pos)]
        else:
            keys = xs
        if keys and not fine(keys):
            if len(keys) == 1:
                raise Ambiguous("sort of one element that cannot be compared")
            raise Failure(*pos)
        return [xs[i] for i in sorted(range(len(xs)), key=lambda i: keys[i])]

    def do_keys(self, pos, d):
        self.need(pos, (d, "dict"))
        return list(d)

    def do_values(self, pos, d):
        self.need(pos, (d, "dict"))
        return list(d.values())

    def do_items(self, pos, d):
        self.need(pos, (d, "dict"))
        return [[k, v] for k, v in d.items()]

    def do_has(self, pos, d, k):
        self.need(pos, (d, "dict"), (k, "int str"))
        return int(k in d)

    def do_put(self, pos, d, k, v):
        self.need(pos, (d, "dict"), (k, "int str"))
        return {**d, k: v}

    def do_remove(self, pos, d, k):
        self.need(pos, (d, "dict"), (k, "int str"))
        return {q: v for q, v in d.items() if q != k}


# ---------------------------------------------------------------- generator

NAMES = ["a", "b", "c", "n", "x", "y", "f", "g", "xs", "_", "x1", "end_", "iffy", "Let", "total"]
MIN_TEXT = "(-9223372036854775807 - 1)"
EDGES = ["9223372036854775807", "-9223372036854775807", MIN_TEXT, "9223372036854775806",
         "4611686018427387904", "-4611686018427387904", "3037000499", "3037000500", "1000000",
         "4294967296", "00000000000000000000007"]
STRINGS = ["", "a", "b", "ab", "abc", "ba", "Z", "z", "a b", "é", "e\u0301", "😀", "日本", "\uffee",
           "#no", "\\n", "\\t", '\\"', "\\\\", "\\\\n", '\\"q\\"', "1", "-7", "+08", "10", "9", ", ",
           "]", "{}", "fn", "\u00a0", "ß", "\t"]
# Characters some languages take for line ends. Kept to a few programs, so that one such slip does
# not hide every other result.
LINE_LIKE = ["\u2028", "\x0b", "\x85", "a\rb", "\x0c"]
KEYS = ["1", "2", "-1", "0", '"1"', '"a"', '"b"', '""', '"é"', '"a b"', '"\\n"']
DIGITS = ["", "+", "-", "0", "-0", "+0", "007", "+5", "-12", "--1", "+-1", " 1", "1 ", "1_0", "1.0",
          "0x1", "٣", "²", "１２", "-٣", "9223372036854775807", "9223372036854775808", "-9223372036854775808",
          "-9223372036854775809", "+9223372036854775807", "00000000000000000000000012", "1\\n", "a"]
SYMBOLS = ("+ - * / % ** == != < <= > >= = ( ) , [ ] => { } : let fn print if then else and or not in "
           "set while do for end break continue").split()
COMMENTS = ["#", "# note", '# "open', "# é 😀 end", "#print 1", "# \\q $ @", "## x\ty"]
INT, STR, ANY = "int", "str", "any"
LISTS = [("list", INT)] * 4 + [("list", STR)] * 2 + [("list", ("list", INT)), ("list", ANY)]
DICTS = [("dict", INT)] * 3 + [("dict", STR), ("dict", ("list", INT)), ("dict", ANY)]
DATA = [INT] * 5 + [STR] * 3 + LISTS + DICTS
LAMBDA, OR, AND, NOT, COMPARE, SUM, PRODUCT, UNARY, POWER, POSTFIX, ATOM = range(11)


def fits(have, want):
    if want == ANY or have == want:
        return True
    return (isinstance(have, tuple) and isinstance(want, tuple) and have[0] == want[0] != "fn"
            and fits(have[1], want[1]))


class Gen:
    """Typed random program text. Scopes are lists of {name: type}, the global one first."""

    def __init__(self, rng):
        self.r = rng
        self.types = {}
        self.strings = STRINGS + LINE_LIKE * 2 if rng.random() < 0.04 else STRINGS
        self.oracle = Oracle()
        self.fault = 0.0      # chance that a node is replaced by a broken one
        self.locked = set()   # loop counters that generated `set`s leave alone

    # helpers

    def pick(self, *options):
        return self.r.choice(options)

    def often(self, chance):
        return self.r.random() < chance

    def names(self, want, scope):
        seen, out = set(), []
        for frame in reversed(scope):
            out += [n for n, t in frame.items() if n not in seen and fits(t, want)]
            seen.update(frame)
        return out

    def type_of(self, name, scope):
        return next((f[name] for f in reversed(scope) if name in f), None)

    def value_of(self, name, scope):
        """The value a global has right now (None for locals)."""
        if any(name in frame for frame in scope[1:]):
            return None
        return self.oracle.globals.get(name)

    def unused(self, count):
        """Names with no global binding yet; any names when too few are left."""
        free = [n for n in NAMES if n not in self.types]
        return self.r.sample(free if len(free) >= count else NAMES, count)

    def ex(self, want, depth, scope, level=LAMBDA):
        """Text of an expression of type `want` that can stand where the grammar wants `level`."""
        text, own = self.node(want, depth, scope)
        return f"({text})" if own < level or self.often(0.04) else text

    def fn_type(self):
        args = tuple(self.pick(INT, INT, INT, STR, ("list", INT)) for _ in range(self.r.randint(0, 2)))
        result = self.pick(INT, INT, INT, STR, ("list", INT), ("fn", (INT,), INT))
        return ("fn", args, result)

    def string(self):
        return '"' + "".join(self.r.choices(self.strings, k=self.pick(1, 1, 2, 3))) + '"'

    # expressions

    def node(self, want, depth, scope):
        if self.often(self.fault):
            return self.broken(want, depth, scope)
        if want == ANY:
            if depth > 0 and self.often(0.15):
                return self.node(self.fn_type(), depth - 1, scope)
            if depth > 0 and self.often(0.05):
                return self.pick(*ARITY), ATOM
            return self.node(self.pick(*DATA), depth, scope)
        known = self.names(want, scope)
        if known and self.often(0.3 if depth > 0 else 0.6):
            return self.pick(*known), ATOM
        if depth <= 0:
            return self.leaf(want, scope)
        if self.often(0.28):
            shared = self.shared(want, depth - 1, scope)
            if shared:
                return shared
        if want[0] == "fn":
            return self.function(want, depth, scope)
        return getattr(self, "node_" + (want if isinstance(want, str) else want[0]))(
            want, depth - 1, scope)

    def leaf(self, want, scope):
        if want == INT:
            if self.often(0.12):
                text = self.pick(*EDGES)
                return text, UNARY if text[0] == "-" else ATOM
            if self.often(0.15):
                return f"-{self.r.randint(0, 12)}", UNARY
            return self.pick(*"0112235", str(self.r.randint(0, 100)), "07"), ATOM
        if want == STR:
            return self.string(), ATOM
        if want[0] == "list":
            size = self.pick(0, 1, 2, 3, 3, 4)
            return "[" + ", ".join(self.ex(want[1], 0, scope) for _ in range(size)) + "]", ATOM
        if want[0] == "dict":
            entries = [f"{self.pick(*KEYS)}: {self.ex(want[1], 0, scope)}"
                       for _ in range(self.pick(0, 1, 2, 3, 4))]
            return "{" + ", ".join(entries) + "}", ATOM
        return self.function(want, 1, scope)

    def shared(self, want, d, scope):
        """Forms that give a value of any type."""
        form = self.r.randrange(7)
        if form == 0:
            return (f"if {self.ex(INT, d, scope)} then {self.ex(want, d, scope)} "
                    f"else {self.ex(want, d, scope)}"), LAMBDA
        if form == 1:
            kind_, name = self.pick(*DATA), self.pick(*NAMES)
            value = self.ex(kind_, d, scope)
            return (f"let {name} = {value} in "
                    f"{self.ex(want, d, [*scope, {name: kind_}])}"), LAMBDA
        if form == 2:
            size = self.r.randint(1, 3)
            items = ", ".join(self.ex(want, d - 1, scope) for _ in range(size))
            return f"[{items}][{self.r.randrange(-size, size)}]", POSTFIX
        if form == 3:
            known = [(n, t) for n, t in ((n, self.type_of(n, scope)) for n in self.names(ANY, scope))
                     if t[0] == "fn" and t[2] == want]
            if known:
                name, (_, args, _) = self.pick(*known)
                return f"{name}({', '.join(self.ex(a, d, scope) for a in args)})", POSTFIX
        if form in (3, 4):
            kind_ = self.fn_type()
            text = self.ex(("fn", kind_[1], want), d, scope, POSTFIX)
            return f"{text}({', '.join(self.ex(a, d, scope) for a in kind_[1])})", POSTFIX
        for holder in ("list", "dict"):
            known = self.names((holder, want), scope)
            if known and want != ANY:
                name = self.pick(*known)
                if self.type_of(name, scope) == (holder, want):
                    return self.element(name, holder, scope, d), POSTFIX
        return None

    def element(self, name, holder, scope, d=0):
        return f"{name}[{self.subscript(name, holder, scope, d)}]"

    def subscript(self, name, holder, scope, d=0):
        """An index or a key, aimed at the value the name has when that is known."""
        value = self.value_of(name, scope)
        if holder == "dict":
            if value and self.often(0.8):
                key = self.pick(*value)
                return show(key, True) if isinstance(key, str) else str(key)
            return self.pick(*KEYS)
        if self.often(0.15) and d > 0:
            return f"{self.ex(INT, d, scope, PRODUCT)} % len({name})"
        if value and isinstance(value, (str, list)):
            return str(self.r.randrange(-len(value), len(value)))
        return self.pick("0", "0", "-1", "1")

    def node_int(self, _, d, scope):
        r = self.r
        form = r.randrange(24)
        if form < 7:
            op, low, high = self.pick(("+", SUM, PRODUCT), ("-", SUM, PRODUCT), ("-", SUM, PRODUCT),
                                      ("*", PRODUCT, UNARY), ("/", PRODUCT, UNARY),
                                      ("%", PRODUCT, UNARY))
            left, right = self.ex(INT, d, scope, low), self.ex(INT, d, scope, high)
            if op in "/%" and self.often(0.6):
                right = self.pick("2", "3", "-2", "-3", "7", "-1", "10")
            return f"{left} {op} {right}", low
        if form == 7:
            base = self.pick("2", "3", "(-2)", "(-1)", "0", "1", "10", self.ex(INT, d, scope, POSTFIX))
            power = self.pick("0", "1", "2", "3", "5", "62", "63", "2 ** 3", "9223372036854775807",
                              self.ex(INT, d, scope, UNARY))
            return f"{base} ** {power}", POWER
        if form == 8:
            return "-" + self.pick("", "", " ") + self.ex(INT, d, scope, UNARY), UNARY
        if form < 11:
            kind_ = self.pick(INT, INT, STR)
            op = self.pick("<", "<=", ">", ">=")
            return f"{self.ex(kind_, d, scope, SUM)} {op} {self.ex(kind_, d, scope, SUM)}", COMPARE
        if form < 13:
            kind_ = self.pick(*DATA)
            op = self.pick("==", "!=")
            return f"{self.ex(kind_, d, scope, SUM)} {op} {self.ex(kind_, d, scope, SUM)}", COMPARE
        if form < 15:
            op, low, high = self.pick(("and", AND, NOT), ("or", OR, AND))
            right = self.ex(INT, d, scope, high)
            if self.often(0.2):  # evaluated only when the left side does not decide
                right = f"({self.broken(INT, d, scope)[0]})"
            return f"{self.ex(INT, d, scope, low)} {op} {right}", low
        if form == 15:
            return f"not {self.ex(INT, d, scope, NOT)}", NOT
        if form == 16:
            kind_ = self.pick(STR, *LISTS, *DICTS)
            return f"len({self.ex(kind_, d, scope)})", POSTFIX
        if form == 17:
            args = ", ".join(self.ex(INT, d, scope) for _ in range(r.randint(1, 3)))
            return f"{self.pick('min', 'max')}({args})", POSTFIX
        if form == 18:
            return self.pick(f"abs({self.ex(INT, d, scope)})",
                             f"gcd({self.ex(INT, d, scope)}, {self.ex(INT, d, scope)})"), POSTFIX
        if form == 19:
            return self.pick(f'int("{self.pick(*DIGITS)}")', f"int(str({self.ex(INT, d, scope)}))",
                             f"int({self.ex(INT, d, scope)})"), POSTFIX
        if form == 20:
            key = self.pick(*KEYS, self.ex(self.pick(INT, STR), d, scope))
            return f"has({self.ex(self.pick(*DICTS), d, scope)}, {key})", POSTFIX
        if form == 21:
            item = self.pick(INT, INT, STR)
            folder = self.pick("max", "min", "gcd") if item == INT and self.often(0.25) else (
                self.ex(("fn", (INT, item), INT), d, scope))
            return (f"fold({folder}, {self.ex(INT, d, scope)}, "
                    f"{self.ex(('list', item), d, scope)})"), POSTFIX
        for holder in ("list", "dict"):
            known = [n for n in self.names((holder, INT), scope)]
            if known and self.often(0.7):
                return self.element(self.pick(*known), holder, scope, d), POSTFIX
        return self.leaf(INT, scope)

    def node_str(self, _, d, scope):
        form = self.r.randrange(9)
        if form < 3:
            return f"{self.ex(STR, d, scope, SUM)} + {self.ex(STR, d, scope, PRODUCT)}", SUM
        if form == 3:
            text, count = self.ex(STR, d, scope, UNARY), self.pick("0", "1", "2", "3", "len(\"é1\")")
            return self.pick(f"{text} * {count}", f"{count} * {text}"), PRODUCT
        if form < 6:
            return f"str({self.ex(ANY, d, scope)})", POSTFIX
        if form == 6:
            return (f"slice({self.ex(STR, d, scope)}, {self.bound(d, scope)}, "
                    f"{self.bound(d, scope)})"), POSTFIX
        if form == 7:
            word = self.string()
            return f"{word}[{self.pick('0', '-1', '1')}]", POSTFIX
        folder = self.ex(("fn", (STR, INT), STR), d, scope)
        return f"fold({folder}, {self.ex(STR, 0, scope)}, {self.ex(('list', INT), d, scope)})", POSTFIX

    def bound(self, d, scope):
        return self.pick("0", "1", "2", "-1", "-2", "3", "-5", "99", self.ex(INT, d, scope))

    def node_list(self, want, d, scope):
        item = want[1]
        form = self.r.randrange(13)
        if item == ANY and self.often(0.35):
            return f"{self.pick('keys', 'items')}({self.ex(self.pick(*DICTS), d, scope)})", POSTFIX
        if form < 3:
            size = self.pick(1, 2, 2, 3, 4)
            return "[" + ", ".join(self.ex(item, d - 1, scope) for _ in range(size)) + "]", ATOM
        if form == 3:
            return f"{self.ex(want, d, scope, SUM)} + {self.ex(want, d, scope, PRODUCT)}", SUM
        if form == 4:
            text, count = self.ex(want, d, scope, UNARY), self.pick("0", "1", "2", "3")
            return self.pick(f"{text} * {count}", f"{count} * {text}"), PRODUCT
        if form == 5:
            return f"push({self.ex(want, d, scope)}, {self.ex(item, d, scope)})", POSTFIX
        if form == 6:
            return (f"slice({self.ex(want, d, scope)}, {self.bound(d, scope)}, "
                    f"{self.bound(d, scope)})"), POSTFIX
        if form == 7:
            test = self.ex(("fn", (item if item != ANY else INT,), INT), d, scope)
            source = want if item != ANY else ("list", INT)
            return f"filter({test}, {self.ex(source, d, scope)})", POSTFIX
        if form < 10 and item in (INT, STR):
            source = self.pick(INT, INT, STR)
            if item == INT and self.often(0.2):
                low = self.r.randint(-3, 5)
                return f"range({low}, {low + self.r.randint(-1, 6)})", POSTFIX
            known = {(INT, INT): "abs", (STR, INT): "len", (INT, STR): "str"}.get((source, item))
            f = known if known and self.often(0.25) else self.ex(("fn", (source,), item), d, scope)
            return f"map({f}, {self.ex(('list', source), d, scope)})", POSTFIX
        if form < 12:
            source = self.ex(want, d, scope)
            if item in (INT, STR) and self.often(0.4):
                return f"sort({source})", POSTFIX
            if item == ANY:
                return f"sort({self.ex(('list', STR), d, scope)}, len)", POSTFIX
            key = "len" if item != INT and self.often(0.4) else self.ex(
                ("fn", (item,), self.pick(INT, INT, STR)), d, scope)
            return f"sort({source}, {key})", POSTFIX
        table = self.ex(("dict", item), d, scope)
        if item == ANY:
            return f"{self.pick('keys', 'items', 'values')}({table})", POSTFIX
        return f"values({table})", POSTFIX

    def node_dict(self, want, d, scope):
        form = self.r.randrange(7)
        key = self.pick(*KEYS, *KEYS, self.ex(self.pick(INT, STR), d, scope))
        if form < 3:
            entries = [f"{self.pick(*KEYS, self.ex(self.pick(INT, STR), d - 1, scope))}: "
                       f"{self.ex(want[1], d - 1, scope)}" for _ in range(self.pick(1, 2, 3, 4))]
            return "{" + ", ".join(entries) + "}", ATOM
        if form < 5:
            return (f"put({self.ex(want, d, scope)}, {key}, "
                    f"{self.ex(want[1], d, scope)})"), POSTFIX
        if form == 5:
            return f"remove({self.ex(want, d, scope)}, {key})", POSTFIX
        body = self.ex(want[1], d, [*scope, {"d": want, "k": INT}])
        return (f"fold(fn(d, k) => put(d, {self.pick('k', 'k % 2', 'str(k)', '-k')}, {body}), "
                f"{self.ex(want, 0, scope)}, {self.ex(('list', INT), d, scope)})"), POSTFIX

    def function(self, want, depth, scope):
        _, args, result = want
        builtins = {((INT,), INT): ("abs", "min", "max", "int"), ((STR,), INT): ("len",),
                    ((INT, INT), INT): ("gcd", "min", "max"), ((INT,), STR): ("str",),
                    ((INT, INT), ("list", INT)): ("range",)}.get((args, result))
        if builtins and self.often(0.12):
            return self.pick(*builtins), ATOM
        params = self.r.sample(NAMES, len(args))
        return self.lambda_text(params, args, result, depth, scope), LAMBDA

    def lambda_text(self, params, args, result, depth, scope):
        body = self.ex(result, depth - 1, [*scope, dict(zip(params, args))])
        return f"fn({', '.join(params)}) => {body}"

    # broken expressions: each fails at run time, or is of the wrong type

    def broken(self, want, depth, scope):
        keep, self.fault = self.fault, 0.0 if self.often(0.5) else self.fault
        try:
            return self.broken_form(want, max(depth - 1, 0), scope)
        finally:
            self.fault = keep

    def broken_form(self, want, d, scope):
        def e(kind_=INT, level=LAMBDA):
            return self.ex(kind_, d, scope, level)
        form = self.r.randrange(24)
        if form > 21:  # a condition, or the result of a filter or key function, of a wrong kind
            bad = e(self.pick(STR, STR, *LISTS, *DICTS), SUM)
            return self.pick(
                (f"if {bad} then {e(want)} else {e(want)}", LAMBDA), (f"1 and {bad}", AND),
                (f"{bad} and 0", AND), (f"0 or {bad}", OR), (f"{bad} or 1", OR), (f"not {bad}", NOT),
                (f"0 or 1 and {bad}", OR), (f"filter(fn(v) => {bad}, [1, 2])", POSTFIX),
                (f"filter(str, {e(('list', INT))})", POSTFIX),
                (f"sort([3, 1, 2], fn(v) => if v == {self.pick('1', '2', '3')} then {bad} else v)", POSTFIX))
        if form == 21:  # the position is the "(" when the callee is not a plain name
            return self.pick(
                '(abs)("x")', "[abs][0](1, 2)", "(fn(x) => x)(1, 2)", '{1: len}[1](5)', "(fn() => 3)()(4)",
                "(fn(x) => fn(y) => x / y)(1)(0)", "(fn(x) => fn(y) => x)(1)(2, 3)", '(int)("z")',
                "(if 1 then gcd else abs)(1)", "((max))()", "[[1]][0](0)", "(map)(abs, [1, \"a\"])",
                "(fn(f) => f(1, 2))(abs)", "(fn(f) => (f)(1, 2))(abs)", "map((fn(k) => fn(v) => v / k)(0), [1])"
            ), POSTFIX
        if form < 5:
            other = self.pick(*[t for t in (*DATA, self.fn_type()) if t != want])
            return self.node(other, d, scope)
        if form == 5:
            return self.pick(("nope", ATOM), (f"nope({e()})", POSTFIX), (f"(nope)({e()})", POSTFIX))
        if form == 6:
            return f"{e(INT, PRODUCT)} {self.pick('/', '%')} {self.pick('0', '(1 - 1)')}", PRODUCT
        if form == 7:
            known = [n for n in self.names(INT, scope)]
            if known:
                low = self.pick(*known)
                return f"{e(INT, PRODUCT)} {self.pick('/', '%')} ({low} - {self.r.randint(0, 4)})", PRODUCT
            return "0 ** -1", POWER
        if form < 10:
            return self.pick(
                (f"9223372036854775807 + {e(INT, PRODUCT)}", SUM), (f"{MIN_TEXT} - 1", SUM),
                (f"-{MIN_TEXT}", UNARY), (f"abs({MIN_TEXT})", POSTFIX), (f"{MIN_TEXT} / -1", PRODUCT),
                (f"gcd(0, {MIN_TEXT})", POSTFIX), (f"gcd({MIN_TEXT}, {MIN_TEXT})", POSTFIX),
                ("3037000500 * 3037000500", PRODUCT), ("-4294967296 * 2147483649", PRODUCT),
                ("2 ** 63", POWER), ("(-2) ** 65", POWER), ("3 ** 40", POWER),
                ("2 ** 9223372036854775807", POWER), (f"{MIN_TEXT} * -1", PRODUCT))
        if form == 10:
            return f"{e(INT, POSTFIX)} ** -{self.pick('1', '2', '9223372036854775807')}", POWER
        if form == 11:
            left = e(self.pick(STR, *LISTS), UNARY)
            count = self.pick("-1", "(0 - 2)", f"{MIN_TEXT}")
            return self.pick(f"{left} * {count}", f"{count} * {left}"), PRODUCT
        if form == 12:
            known = self.names(("list", ANY), scope) + self.names(STR, scope)
            name = self.pick(*known) if known and self.often(0.7) else self.pick(
                "[]", '""', "[1, 2]", '"é😀"')
            value = self.value_of(name, scope) if known else None
            size = len(value) if isinstance(value, (list, str)) else 2
            return f"{name}[{self.pick(size, -size - 1, EDGES[2], '[0]', f'{size}')}]", POSTFIX
        if form == 13:
            known = self.names(("dict", ANY), scope)
            name = self.pick(*known) if known else '{1: 2, "a": 3}'
            return f"{name}[{self.pick('9', chr(34) + '2' + chr(34), '-2', '[1]', '{}')}]", POSTFIX
        if form == 14:
            return f'int("{self.pick(*DIGITS)}")', POSTFIX
        if form == 15:
            name = self.pick(*ARITY)
            low, high = ARITY[name]
            count = self.pick(low - 1, (high or low) + 1)
            return f"{name}({', '.join(e(self.pick(*DATA)) for _ in range(count))})", POSTFIX
        if form == 16:
            name = self.pick(*ARITY)
            count = self.r.randint(ARITY[name][0], ARITY[name][1] or 3)
            return f"{name}({', '.join(e(self.pick(*DATA)) for _ in range(count))})", POSTFIX
        if form == 17:
            target = self.pick("5", '"f"', "[1]", "(1)", "(fn(x) => x)", "(fn() => 1)", "str(1)",
                               "[abs][0]", *self.names(ANY, scope))
            args = [self.pick("1 / 0", "nope") if self.often(0.25) else e()
                    for _ in range(self.r.randint(0, 2))]
            return f"{target}({', '.join(args)})", POSTFIX
        if form == 18:
            key = self.pick("[1]", "{}", "abs", "fn(x) => x", e(("list", INT)))
            late = self.pick("1 / 0", "nope", e(ANY))  # the key fails before its value is evaluated
            return "{" + f"{self.pick(*KEYS)}: {e(ANY)}, {key}: {late}" + "}", ATOM
        if form == 19:
            op, level = self.pick(("==", COMPARE), ("<", COMPARE), ("+", SUM), ("-", SUM),
                                  ("%", PRODUCT), ("and", AND), ("or", OR))
            low = {COMPARE: SUM, SUM: SUM, PRODUCT: PRODUCT, AND: AND, OR: OR}[level]
            return f"{e(self.pick(*DATA), low)} {op} {e(self.pick(*DATA), low + 1)}", level
        return f"{self.pick('not ', '-')}{e(self.pick(STR, *LISTS, *DICTS), UNARY)}", (
            LAMBDA)

    # single-line probes of one feature

    def probe(self, scope):
        name = self.pick("equality", "equality", "edges", "edges", "numbers", "slices", "sorting", "logic",
                         "logic", "display", "chain", "deep", "tables")
        return getattr(self, "probe_" + name)(scope)

    def literal(self, depth):
        """A literal of any shape as a nested Python structure of source texts."""
        form = self.r.randrange(10 if depth else 6)
        if form < 3:
            return self.pick("0", "1", "2", "-1")
        if form < 6:
            return self.pick('"a"', '"1"', '""', '"é"', '"a"', "abs", "fn(x) => x")
        if form < 9:
            return [self.literal(depth - 1) for _ in range(self.pick(0, 1, 2, 3))]
        return {key: self.literal(depth - 1) for key in self.r.sample(KEYS, self.pick(0, 1, 2, 3))}

    def spell(self, value):
        if isinstance(value, list):
            return "[" + ", ".join(map(self.spell, value)) + "]"
        if isinstance(value, dict):
            return "{" + ", ".join(f"{k}: {self.spell(v)}" for k, v in value.items()) + "}"
        return value

    def altered(self, value):
        """A near copy: most parts the same, a few different, dictionaries reordered."""
        if self.often(0.12):
            return self.literal(1)
        if isinstance(value, list):
            out = [self.altered(v) for v in value]
            return out[:-1] if self.often(0.08) else out
        if isinstance(value, dict):
            pairs = [(k, self.altered(v)) for k, v in value.items()]
            if self.often(0.5):
                self.r.shuffle(pairs)
            return dict(pairs[:-1] if self.often(0.08) else pairs)
        return value

    def probe_equality(self, scope):
        if self.often(0.3):  # an unequal pair and a pair of two kinds: which one is met first?
            pairs = [("1", "2"), ("[1]", "[1, 2]"), ('"a"', self.pick("1", "[]")), ("3", "3"),
                     ("abs", "abs")]
            pairs = [("1", "2"), *self.r.sample(pairs, self.r.randint(1, 3))]
            self.r.shuffle(pairs)
            if self.often(0.3):
                left, right = [a for a, _ in pairs], [b for _, b in pairs]
            else:
                entries = list(zip(self.r.sample(KEYS, len(pairs)), pairs))
                left = {k: a for k, (a, _) in entries}
                self.r.shuffle(entries)
                right = {k: b for k, (_, b) in entries}
            return f"print {self.spell(left)} {self.pick('==', '!=')} {self.spell(right)}"
        a = [self.literal(2) for _ in range(self.r.randint(1, 4))]
        if self.often(0.4):
            a = dict(zip(self.r.sample(KEYS, len(a)), a))
        other = self.spell(self.altered(a))
        if other.startswith("fn("):
            other = f"({other})"
        return f"print {self.spell(a)} {self.pick('==', '==', '!=')} {other}"

    def probe_edges(self, scope):
        def edge():
            return self.pick(*EDGES, "0", "1", "-1", "2", "-2", "3", "63", "64")
        parts = []
        for _ in range(self.r.randint(1, 3)):
            if self.often(0.3):  # the results that only just fit, or only just do not
                parts.append(self.pick(
                    f"{MIN_TEXT} % -1", f"{MIN_TEXT} / 1", f"-7 {self.pick('/', '%')} 2",
                    f"7 {self.pick('/', '%')} -2", f"-7 {self.pick('/', '%')} -2", "0 ** 0", "(-2) ** 63",
                    "2 ** 62", "(-8) ** 21", "3 ** 39", "(-1) ** 9223372036854775807", "(-3) ** 39",
                    "1 ** 9223372036854775807", "0 ** 9223372036854775807", f"{MIN_TEXT} % 10",
                    f"gcd({MIN_TEXT}, 6)", f"max({MIN_TEXT}, -9223372036854775807)", "2 ** 63",
                    "-4611686018427387904 * 2", "4611686018427387904 * 2", "3037000499 * 3037000499",
                    f"0 - {MIN_TEXT}", f"-1 - {MIN_TEXT}", f"{MIN_TEXT} / -1", "-2 ** 63", "(-2) ** 64",
                    f"abs({MIN_TEXT} + 1)", f"{MIN_TEXT} == -9223372036854775807 - 1"))
                continue
            op = self.pick("+", "-", "*", "/", "%", "/", "%", "**", "<", "==")
            left = edge()
            if op == "**":
                left = self.pick("2", "(-2)", "(-1)", "3", "0", "-2", "7", "10")
            parts.append(self.pick(f"{left} {op} {edge()}", f"{left} {op} {edge()}",
                                   f"-{edge()}", f"abs({edge()})", f"gcd({edge()}, {edge()})",
                                   f"min({edge()}, {edge()}, {edge()})"))
        return "print " + ", ".join(parts)

    def probe_numbers(self, scope):
        return "print " + ", ".join(
            f'int("{self.pick(*DIGITS)}")' + self.pick("", "", " + 1", " % 10", " == 7")
            for _ in range(self.r.randint(1, 2)))

    def probe_slices(self, scope):
        known = self.names(("list", ANY), scope) + self.names(STR, scope)
        what = self.pick(*known) if known and self.often(0.6) else self.pick(
            '"aé😀z"', "[1, [2], 3]", "range(0, 5)", '""', "[]")
        bounds = ["0", "1", "2", "3", "4", "5", "-1", "-2", "-3", "-4", "-5", "-9", "99", EDGES[0], MIN_TEXT]
        parts = [f"slice({what}, {self.pick(*bounds)}, {self.pick(*bounds)})"
                 for _ in range(self.r.randint(1, 3))]
        if self.often(0.5):
            parts.append(f"{what}[{self.pick(*bounds)}]")
        return "print " + ", ".join(parts)

    def probe_sorting(self, scope):
        form = self.r.randrange(4)
        if form == 0:
            words = ", ".join(self.string() for _ in range(self.r.randint(2, 7)))
            return f"print sort([{words}]{self.pick('', '', ', len', ', fn(w) => slice(w, 0, 1)')})"
        if form == 1:
            numbers = ", ".join(str(self.r.randint(-9, 9)) for _ in range(self.r.randint(3, 9)))
            key = self.pick("fn(x) => x % 3", "abs", "fn(x) => -x", "str", "fn(x) => x / 4",
                            "fn(x) => 0", "fn(x) => 6 / x")
            return f"print sort([{numbers}], {key}), sort([{numbers}])"
        if form == 2:
            pairs = ", ".join(f"[{self.r.randint(0, 3)}, {self.string()}]"
                              for _ in range(self.r.randint(2, 6)))
            return f"print sort([{pairs}], fn(p) => p[{self.pick('0', '1', '-1', '0')}])"
        items = self.r.sample(["1", "2", '"a"', '"b"', "[1]", "0", "abs", "-1"], self.r.randint(2, 4))
        return f"print sort([{', '.join(items)}])"

    def probe_logic(self, scope):
        parts = [self.pick("0", "1", "2", "-1", "0", "1", "not 0", "not 3", "1 / 0", '"x"', "[]",
                           "nope", "1 == 2", 'not "x"', "2 < 3") for _ in range(self.r.randint(3, 6))]
        text = parts[0]
        for part in parts[1:]:
            text += f" {self.pick('and', 'or')} {part}"
        return f"print {text}"

    def probe_display(self, scope):
        count = self.r.randint(1, 3)
        return "print " + ", ".join(
            self.pick("{0}", "{0}", "str({0})", "[str({0}), {0}]", "len(str({0}))").format(
                self.spell(self.literal(3)))
            for _ in range(count))

    def probe_chain(self, scope):
        """Calls and indexing chained on something that is not a plain name."""
        base = self.pick("(fn(x) => fn(y) => [x, y])(1)(2)", "[fn(x) => {1: x}][0](5)[1]",
                         "{0: [abs, len]}[0][1](\"é1\")", "(abs)(-3)", "[[1, 2], \"xy\"][1][0]",
                         "(fn() => fn() => \"ab\")()()[-1]", "[max][0](1, 5, 2)", "str(12)[1]",
                         "map(fn(x) => fn(y) => x * y, [2, 3])[1](7)", "(let k = 2 in fn(z) => z ** k)(5)",
                         "items({1: [5]})[0][1][0]", "(if 0 then abs else max)(-4, -6)")
        tail = self.pick("", "", "", "(0)", "[0]", "[1]", " ** 2", " + 1", " == 5")
        return f"print {self.pick('', '', '-', 'not ')}{base}{tail}"

    def probe_tables(self, scope):
        known = self.names(("dict", ANY), scope)
        d = self.pick(*known) if known and self.often(0.5) else self.ex(self.pick(*DICTS), 2, scope)
        key = self.pick(*KEYS)
        return "print " + ", ".join(self.r.sample([
            f"keys({d})", f"items({d})", f"values({d})", f"len(remove({d}, {key}))", f"remove({d}, {key})",
            f"put({d}, {key}, 5)", f"has({d}, {key})", f"items({d}) == items({d})", f"{d} == put({d}, {key}, 5)",
            f"put(remove({d}, {key}), {key}, 0)", f"map(fn(p) => p[0], items({d}))",
            f"fold(fn(a, k) => put(a, k, 1), {{}}, keys({d}))"], self.r.randint(1, 3)))

    def probe_deep(self, scope):
        return f"print {self.ex(INT, 5, scope)}"

    # statements

    def fresh(self, frame, kind_):
        """A name for a new binding: often one that hides or replaces another."""
        name = self.pick(*NAMES)
        if name in self.locked or (frame.get(name, kind_) != kind_ and self.often(0.8)):
            free = [n for n in NAMES if n not in frame and n not in self.locked]
            name = self.pick(*free) if free else self.pick(*[n for n in NAMES if n not in self.locked])
        return name

    def statement(self, scope, depth, loop):
        """Lines of one statement; the binding it makes is added to scope[-1]."""
        form = self.r.randrange(100)
        frame = scope[-1]
        if form < 24:
            kind_ = self.pick(*DATA, self.fn_type())
            known = self.names(("list", ANY), scope) + self.names(("dict", ANY), scope)
            if known and self.often(0.25):  # a second name for the same list or dictionary
                old = self.pick(*known)
                kind_, value = self.type_of(old, scope), old
            else:
                value = self.ex(kind_, self.pick(1, 2, 2, 3), scope)
            name = self.fresh(frame, kind_)
            frame[name] = kind_
            return [f"let {name} = {value}"]
        if form < 36:
            known = [n for n in self.names(ANY, scope) if n not in self.locked]
            if known:
                name = self.pick(*known)
                kind_ = self.type_of(name, scope)
                return [f"set {name} = {self.ex(kind_, 2, scope)}"]
        if form < 48:
            known = self.names(("list", ANY), scope) + self.names(("dict", ANY), scope)
            if known:
                name = self.pick(*known)
                holder, item = self.type_of(name, scope)
                return [f"set {name}[{self.subscript(name, holder, scope, 1)}] = "
                        f"{self.ex(item, 2, scope)}"]
        if form < 66 or depth <= 0:
            if loop and self.often(0.3):
                return [f"if {self.ex(INT, 1, scope)} then", f"  {self.pick('break', 'continue')}",
                        "end"]
            known = self.names(ANY, scope)
            shown = self.r.sample(known, min(len(known), self.r.randint(0, 3)))
            return ["print " + ", ".join([*shown, self.ex(ANY, self.pick(1, 2, 3), scope)])]
        if form < 78:
            out = [f"if {self.ex(INT, 2, scope)} then", *self.body(scope, depth, loop, {})]
            if self.often(0.6):
                out += ["else", *self.body(scope, depth, loop, {})]
            return [*out, "end"]
        if form < 90:
            holder = self.pick(("list", INT), ("list", INT), ("list", INT), STR, ("dict", INT),
                               ("list", STR), ("list", ("list", INT)))
            item = STR if holder == STR else ANY if holder[0] == "dict" else holder[1]
            value = self.ex(holder, 2, scope)
            if holder == ("list", INT) and self.often(0.4):
                value = f"range(0, {self.r.randint(2, 5)})"
            name = self.pick(*[n for n in NAMES if n not in self.locked])
            return [f"for {name} in {value} do", *self.body(scope, depth, True, {name: item}), "end"]
        name = self.fresh(frame, INT)
        frame[name] = INT
        self.locked.add(name)
        limit = self.r.randint(1, 5)
        inner = self.body(scope, depth, True, {})
        self.locked.discard(name)
        step = f"  set {name} = {name} + 1"
        form = self.r.randrange(3)
        if form == 0:
            return [f"let {name} = 0", f"while {name} < {limit} do", step, *inner, "end"]
        if form == 1:
            return [f"let {name} = {limit}", f"while {name} do", step.replace("+", "-"), *inner, "end"]
        return [f"let {name} = 0", "while 1 do", step, f"  if {name} > {limit} then", "    break",
                "  end", *inner, "end"]

    def body(self, scope, depth, loop, frame):
        """An indented block body, with a trace of its locals near the end."""
        inner = [*scope, frame]
        lines = []
        for _ in range(self.pick(1, 1, 2, 2, 3)):
            lines += self.statement(inner, depth - 1, loop)
        if frame and self.often(0.6):
            lines.append("print " + ", ".join(frame))
        return ["  " + line for line in lines]

    def named_function(self, scope):
        want = self.fn_type()
        _, args, result = want
        name = self.fresh(self.types, want)
        params = self.r.sample(NAMES, len(args))
        frame = dict(zip(params, args))
        body = self.ex(result, 3, [self.types, frame])
        if INT in args and self.often(0.45):  # recursion that ends
            n = params[args.index(INT)]
            if name == n:
                name = "rec"
            down = [f"{p} - 1" if p == n else self.ex(t, 1, [self.types, frame])
                    for p, t in frame.items()]
            again = f"{name}({', '.join(down)})"
            join = {INT: self.pick("{} + {}", "{} - {}", "max({}, {})", "{} * {}"), STR: "{} + {}"}.get(
                result, "{} + {}" if result[0] == "list" else "fn(v) => ({})(v) + ({})(v)")
            atom = self.ex(result, 1, [self.types, frame], ATOM)
            pair = (atom, again) if self.often(0.5) else (again, atom)
            body = f"if {n} < 1 or {n} > 8 then {body} else {join.format(*pair)}"
        self.types[name] = want
        return [f"fn {name}({', '.join(params)}) = {body}"]

    def closures(self, scope):
        """Functions made in a loop, bindings changed after the capture, then the calls."""
        n, k = self.r.randint(2, 4), self.r.randint(1, 9)
        fs, v, w = self.unused(3)
        source = self.pick(f"range(0, {n})", f"[{k}, {n}, -1]", f"map(fn(q) => q * {k}, range(0, {n}))")
        lines = [f"let {fs} = []", f"let {w} = {self.pick('100', '7')}", f"for {v} in {source} do"]
        if self.often(0.5):
            lines.append(f"  let {w} = {v} * {k}")
        make = self.pick(f"fn(z) => [{v}, {w}, z]", f"fn(z) => {w} + z",
                         f"fn({v}) => {v} + {w}", f"let u = {v} + {w} in fn(z) => u * z + {w}",
                         f"fn(z) => (fn({w}) => {w} + {v})(z)", f"fn(z) => map(fn(t) => t + {w}, [z, {v}])")
        if self.often(0.3):
            lines += [f"  if {v} != {k} then", f"    set {fs} = push({fs}, {make})", "  end"]
        else:
            lines.append(f"  set {fs} = push({fs}, {make})")
        after = [f"  set {w} = {w} + 1", f"  set {v} = {v} * 10", f"  let {w} = 50", f"  let {v} = -{k}"]
        lines += self.r.sample(after, self.r.randint(0, 3))
        if self.often(0.4):
            lines.append(f"  print {v}, {w}, {fs}[-1]({k})")
        lines += ["end", *self.r.sample([f"set {w} = 1000", f"let {w} = -5"], self.r.randint(0, 1)),
                  f"print map(fn(h) => h({k}), {fs}), {w}, len({fs})"]
        self.types.update({fs: ("list", ("fn", (INT,), ANY)), w: INT})
        return lines

    def aliases(self, scope):
        """One value under several names and inside others; element changes must stay private."""
        a, b, c, item = self.unused(4)
        table = self.often(0.4)
        start = '{"a": [1], 2: [2, 3]}' if table else "[[1], [2, 3], [4]]"
        slots = ['"a"', "2", '"new"', "-1"] if table else ["0", "1", "-1", "-3", "2"]
        lines = [f"let {a} = {start}", f"let {b} = {a}",
                 f"let {c} = {self.pick(f'[{a}, {a}]', f'fn() => {a}', f'{{1: {a}}}', f'push([], {a})')}"]
        changes = [f"set {a}[{self.pick(*slots)}] = {self.pick('9', '[7]', b, a)}",
                   f"set {b}[{self.pick(*slots)}] = {self.pick('8', f'len({a})', a)}",
                   f"set {a} = {'put(' + b + ', 5, 5)' if table else 'push(' + b + ', 5)'}"]
        loop = [f"for {item} in {a} do", "  " + self.pick(*changes),
                f"  print {item}, len({a})", "end"]
        for _ in range(self.r.randint(2, 4)):
            lines += loop if self.often(0.35) else [self.pick(*changes)]
        if self.often(0.4):
            lines += [f"if 1 then", f"  let {b} = {b}", f"  set {b}[{self.pick(*slots)}] = 0",
                      f"  print {b}", "end"]
        self.types.update({a: ("dict" if table else "list", ANY), b: ("dict" if table else "list", ANY)})
        return [*lines, f"print {a}, {b}, {c}"]

    def loops(self, scope):
        """Nested loops of mixed kinds with break and continue, and a trace of every round."""
        depth = self.pick(2, 2, 3)
        names = ["i", "j", "k"][:depth]
        lines, tail = ["let hits = 0"], []
        pad = ""
        for level, name in enumerate(names):
            top = self.r.randint(2, 4)
            counting = self.often(0.35)
            if counting:
                lines += [f"{pad}let {name} = -1", f"{pad}while {name} < {top} do",
                          f"{pad}  set {name} = {name} + 1"]
            else:
                value = self.pick(f"range(0, {top})", f"[{top}, 0, 1, 2]", "{0: 5, 2: 6, 1: 7}",
                                  "map(int, [\"1\", \"0\", \"2\"])")
                lines.append(f"{pad}for {name} in {value} do")
            tail.append(f"{pad}end")
            pad += "  "
            for _ in range(self.r.randint(0, 2)):
                one, two = self.pick(*names[:level + 1]), self.pick(*names[:level + 1], "hits")
                test = self.pick(f"{one} == {self.r.randint(0, 3)}", f"({one} + {two}) % 3 == 1",
                                 f"{one} < {two}", f"hits > {self.r.randint(2, 6)}")
                lines += [f"{pad}if {test} then", f"{pad}  set hits = hits + 1",
                          f"{pad}  {self.pick('break', 'continue')}", *(
                              [f"{pad}else", f"{pad}  let hits = {name}", f"{pad}  print hits, {name}"]
                              if self.often(0.3) else []), f"{pad}end"]
        lines.append(f"{pad}print {', '.join(names)}, hits")
        for level, line in reversed(list(enumerate(tail))):
            lines.append(line)
            if level and self.often(0.6):
                lines.append(line[:-3] + f"print \"after\", {names[level - 1]}, hits")
        self.types["hits"] = INT
        return [*lines, "print hits"]

    def scopes(self, scope):
        """One name as a global, a parameter, a block-local, a loop variable and a capture."""
        n, get, late = self.unused(3)
        a, b, c, d = (self.r.randint(1, 60) for _ in range(4))
        lines = [f"let {n} = {a}", f"fn {get}() = {n}", f"let {late} = {self.pick(f'fn() => {n}', 'fn() => 0')}"]
        show_all = f"print {n}, {get}(), {late}()"

        def inside(depth):
            out = []
            for _ in range(self.r.randint(2, 4)):
                form = self.r.randrange(9)
                if form < 2:
                    out.append(f"let {n} = {self.pick(str(b), f'{n} + 1', f'{get}() + {n}')}")
                elif form == 2:
                    out.append(f"set {n} = {self.pick(str(c), f'{n} + 1', f'{n} + {get}()')}")
                elif form == 3:
                    out.append(f"{self.pick('let', 'set')} {late} = fn() => {self.pick(n, f'[{n}, {get}()]')}")
                elif form == 4:
                    out.append(f"print (let {n} = {n} + {d} in [{n}, {get}(), (fn() => {n})()]), {n}")
                elif form == 5:
                    out.append(f"print (fn({n}) => [{n}, {get}(), {late}()])({d}), {n}")
                elif depth:
                    head = self.pick("if 1 then", f"for {n} in [{b}, {c}] do", f"for {n} in range(0, 2) do",
                                     f"for q in [{n}] do", "if 0 then")
                    out += [head, *("  " + line for line in inside(depth - 1))]
                    out += ["else", f"  {show_all}", "end"] if head[0] == "i" else ["end"]
            return [*out, show_all]
        if self.often(0.3):
            lines += ["let rounds = 0", f"while rounds < {self.r.randint(1, 3)} do", "  set rounds = rounds + 1"]
        else:
            lines.append(self.pick("if 1 then", f"for {n} in [{b}, {c}] do", f"for w in [{n}, {n} + 1] do"))
        lines += ["  " + line for line in inside(2)] + ["end", show_all]
        if self.often(0.4):
            lines += [f"fn {get}() = {n} * 2", f"let {n} = {d}", show_all]
        self.types[n] = INT
        return lines

    def chunk(self):
        scope = [self.types]
        form = self.r.randrange(21)
        if form < 9:
            return self.statement(scope, 3, False)
        if form < 12:
            return self.named_function(scope)
        if form < 17:
            return [self.probe(scope)]
        return self.pick(self.closures, self.aliases, self.loops, self.scopes)(scope)

    # whole programs

    def attempt(self, make, wanted):
        """Lines from `make` that end as `wanted` ("fine" or "fails"); None after 40 tries."""
        types = dict(self.types)
        for _ in range(40):
            lines, state = make(), self.oracle.fork()
            try:
                state.run("\n".join(lines))
                result = "fine"
            except SyntaxFailure as error:
                raise AssertionError(f"generated bad syntax {error.args}: {lines}") from None
            except Failure:
                result = "fails"
            except (Ambiguous, Budget):
                result = "no"
            if result == wanted:
                if result == "fine":
                    self.oracle = state
                return lines
            self.types.clear()
            self.types.update(types)
            self.locked.clear()
        return None

    def program(self, chunks):
        lines = []
        for _ in range(chunks):
            lines += self.attempt(self.chunk, "fine") or []
            for _ in range(self.pick(0, 0, 1, 1, 2)):
                lines += self.attempt(lambda: [self.probe([self.types])], "fine") or []
        return lines

    def dump(self):
        names = [n for n in self.types if n in self.oracle.globals]
        return [f"print {', '.join(names)}"] if names else ["print 0"]

    def failure(self):
        """A statement that fails, in most tries through several candidate errors at once."""
        self.fault = self.pick(0.05, 0.12, 0.25)

        def make():
            scope = [self.types]
            form = self.r.randrange(12)
            if form < 4:
                return self.statement(scope, 3, False)
            if form < 7:
                return [self.probe(scope)]
            if form < 8:
                parts = [self.ex(ANY, 2, scope) for _ in range(self.r.randint(1, 3))]
                parts[self.r.randrange(len(parts))] = self.broken(ANY, 2, scope)[0]
                return ["print " + ", ".join(parts)]
            if form == 8:
                target = self.pick("nope", "zz", *self.types)
                index = self.pick("", f"[{self.ex(INT, 1, scope)}]", f"[{self.broken(INT, 1, scope)[0]}]")
                return [f"set {target}{index} = {self.ex(ANY, 2, scope)}"]
            if form == 9:
                name, stop = self.pick("i", "x"), self.r.randint(0, 4)
                late = self.pick(f"12 / ({stop} - {name})", f"[1, 2, 3][{name}]", f"{{0: 1, 1: 2}}[{name}]",
                                 f'"ab"[{name}] + str({name})', f"9223372036854775804 + {name}",
                                 f"int([\"4\", \"5\", \"x\"][{name}])", f"(if {name} == 3 then abs else {name}) + 1")
                return [f"for {name} in range(0, 6) do", f"  let y = {name} * 2", f"  print {name}, {late}", "end"]
            if form == 10:
                self.named_function(scope)
                functions = [n for n in self.names(ANY, scope) if self.type_of(n, scope)[0] == "fn"
                             and n in self.oracle.globals]
                if functions:
                    name = self.pick(*functions)
                    args = [self.ex(self.pick(*DATA), 1, scope) for _ in range(self.r.randint(0, 3))]
                    return [f"print {name}({', '.join(args)})"]
            word = self.pick("if", "while", "for q in")
            value = self.ex(self.pick(STR, INT, *DICTS, *LISTS, self.fn_type()), 1, scope)
            end = {"if": "then", "while": "do"}.get(word, "do")
            return [f"{word} {value} {end}", f"  print {self.broken(ANY, 1, scope)[0]}", "end"]
        lines = self.attempt(make, "fails") or ["print 1, 2 / 0"]
        self.fault = 0.0
        return lines


# ---------------------------------------------------------------- layout


def respace(rng, line, amount):
    """The same tokens with other gaps: none where the tokens allow it, tabs, runs of spaces."""
    tokens = lex(line, 1)
    if tokens[-1][0] != "end":
        return line
    out, last = "", None
    for token, following in zip(tokens, tokens[1:]):
        out += token[1]
        gap = line[token[4]:following[3] - 1] if following[0] != "end" else ""
        if following[0] != "end" and rng.random() < amount:
            pair = lex(token[1] + following[1], 1)
            free = [t[1] for t in pair[:-1]] == [token[1], following[1]]
            gap = rng.choice(["", "", "  ", "\t", " \t "] if free else [" ", "  ", "\t"])
        out += gap
    lead = line[:len(line) - len(line.lstrip())]
    if amount and rng.random() < 0.3:
        lead = rng.choice(["", " ", "\t", "\t  "])
    return lead + out


def layout(rng, lines):
    """Spacing, comments, blank lines and line ends."""
    amount = rng.choice([0, 0, 0, 0.3, 0.8])
    decorated = []
    for line in lines:
        line = respace(rng, line, amount)
        if rng.random() < 0.08:
            line += rng.choice(["", " ", "  ", "\t"]) + rng.choice(COMMENTS)
        elif rng.random() < 0.05:
            line += rng.choice([" ", "  ", "\t"])
        if rng.random() < 0.04:
            decorated.append(rng.choice(["", "", "  ", "# whole line", '  # "é']))
        decorated.append(line)
    return decorated


def join(rng, lines):
    style = rng.choice(["\n"] * 38 + ["\r\n", "mixed"])
    out = [line + (rng.choice(["\n", "\r\n"]) if style == "mixed" else style) for line in lines]
    if rng.random() < 0.15:
        out[-1] = out[-1].rstrip("\r\n")
    return "".join(out)


# ---------------------------------------------------------------- syntax errors


def damage_tokens(rng, line):
    tokens = lex(line, 1)[:-1]
    if not tokens:
        return None
    at = rng.randrange(len(tokens))
    start, end = tokens[at][3] - 1, tokens[at][4]
    names = ["x", "abs", "len", "12", '"s"', "9223372036854775808", "00009223372036854775807"]
    new = rng.choice(SYMBOLS + names)
    form = rng.randrange(9)
    if form < 2:
        return line[:start] + line[end:]
    if form == 2:
        return line[:end] + " " + line[start:]
    if form == 3:
        return line[:start] + new + " " + line[start:]
    if form < 6:
        return line[:start] + new + line[end:]
    if form < 8:  # the line ends too early
        return line[:end] + rng.choice(["", "", " ", "  ", "\t", " # c", "#", "  # é"])
    other = rng.randrange(len(tokens))
    pieces = [t[1] for t in tokens]
    pieces[at], pieces[other] = pieces[other], pieces[at]
    return " ".join(pieces)


def damage_characters(rng, line):
    form = rng.choice([0, 0, 1, 2, 2, 3, 4, 4, 4, 5, 5, 6, 6, 7, 7])
    if form == 6:  # a repeated parameter or a built-in's name among good ones
        params = rng.sample(["a", "b", "x", "é", "len", "keys", "_"], rng.randint(1, 3))
        params.insert(rng.randint(0, len(params)), rng.choice(params))
        text = rng.choice(["fn q({}) = 1 +", "print [1, fn({}) => 2", "let q = fn({}) => a", "print (fn(z) => fn({}) => z"])
        return text.format(", ".join(params))
    if form == 7:  # one integer literal becomes too large
        numbers = [t for t in lex(line, 1) if t[0] == "int"]
        if not numbers:
            return "print 1, -9223372036854775808"
        tok = rng.choice(numbers)
        big = rng.choice(["9223372036854775808", "09223372036854775808", "18446744073709551616", "9" * 40])
        return line[:tok[3] - 1] + big + line[tok[4]:]
    if form == 0:
        at = rng.randint(0, len(line))
        return line[:at] + rng.choice("$@!&|;.'?~é😀\u00a0\x0b\x0c\u2028\x85^`\r٣") + line[at:]
    if form == 1 and '"' in line:
        at = rng.choice([i for i, c in enumerate(line) if c == '"'])
        return line[:at] + line[at + 1:]
    if form == 2:
        if '"' not in line:
            line = rng.choice(['print "ab" + "é"', 'let x = ["a", "b"]', 'print len("a#b") # "c"'])
        at = rng.choice([i for i, c in enumerate(line) if c == '"'])
        return line[:at] + rng.choice(["\\q", "\\", "\\r", "\\é", "é\\ ", "\\0", "\\'"]) + line[at:]
    if form == 3:
        return line + rng.choice([' "open', ' + "é\\x"', ' "a\\', " !", ", ", " #", " 1", " end", ' "\\"'])
    if form == 4:
        tail = rng.choice(['"é😀" 5', '"é" + "tab\\t" $', "$ \"open", '1 2 "open', "(1 + 9223372036854775808",
                           '["é", 1 2', '"ok" + "bad\\z" + "open', "{1: 2, 3}", "{1, 2}", "{: 1}", "[1, ]",
                           "[, 1]", "f(1, )", "{1: 2, }", "1 < 2 < 3", "1 == 2 == 3", "1 + not 0", "- not 1",
                           "1 + if 1 then 2 else 3", "if 1 then 2", "if 1 else 2", "let x = 1", "let abs = 1 in 2",
                           "let x = 1 in", "fn(x) x", "fn(x, x) => x", "fn(x, len) => x", "fn(x => x", "fn x => x",
                           "fn(1) => 2", "2 ***3", "2 ** ** 3", "a === b", "a !== b", "a =! b", "a <> b", "a => b",
                           "1 + let y = 2 in y", "2 * fn(x) => x", "()", "(1, 2)", "a[]", "a[1, 2]", "a[1", "a.b",
                           "1 in 2", "x = 1", "not", "-", "(((1))", "((1)))", "[[1], [2]", "in", "then", "end"])
        return "print " + tail
    word = rng.choice(["let", "set", "fn", "for"])
    name = rng.choice(["abs", "items", "if", "end", "in", "1", '"x"', "x y", "", "(x)", "range", "é", "x.y", "_"])
    rest = {"let": " = 1", "set": rng.choice([" = 1", "[0] = 1", "[0][0] = 1", "[] = 1", "[0]", " == 1"]),
            "fn": rng.choice(["(x) = x", "(x, x) = 1", "(sort) = 1", "() = ", "(x) => x", "(x,) = 1", " = 1"]),
            "for": rng.choice([" in [] do", " in [1]", " do", " in [1] do print 1", " = 1 do", " in do"])}
    return f"{word} {name}{rest[word]}"


def damage_blocks(rng, lines):
    """Add, remove or change a line that carries block structure."""
    form = rng.randrange(5)
    at = rng.randint(0, len(lines))
    if form == 4:  # blocks left open: the innermost one counts
        openings = ["if 1 then", "while 0 do", "for q in [1, 2] do"]
        tail = rng.choices([*openings, *openings, "end", "print 1", "else", ""], k=rng.randint(2, 6))
        return lines + [rng.choice(openings), rng.choice(openings), *tail]
    if form == 0:
        new = rng.choice(["end", "else", "break", "continue", "fn inner(a) = a", "if 1 then", "while 0 do",
                          "for q in [] do", "else 1", "end end", "break 1", "if 1 then print 2",
                          "if 1 then 2 else 3", "while 1 then", "if 1 do", "for q in [1] then", "  end # c",
                          "else if 1 then", "while do", "if then", "fn abs(a, a) = $"])
        return lines[:at] + [new] + lines[at:]
    ends = [i for i, line in enumerate(lines) if lex(line, 1)[0][1] in ("end", "else", "if", "while", "for")]
    if ends and form < 3:
        at = rng.choice(ends)
        return lines[:at] + lines[at + 1:] if form == 1 else lines[:at + 1] + [lines[at]] + lines[at + 1:]
    opening = rng.choice(["if 1 then", "while 0 do", "for q in [1, 2] do"])
    inner = rng.choice(["break", "else", "fn f(x) = x", "  print 1", "  if 0 then", "  else", "continue", "end"])
    return lines[:at] + [opening, inner] + rng.choice([[], ["else"], ["end"], ["else", "else", "end"]]) + lines[at:]


def spoil(rng, lines):
    """The program with one or two syntax errors in it."""
    for _ in range(60):
        out = list(lines)
        for _ in range(rng.choice([1, 1, 1, 2])):
            form = rng.randrange(10)
            at = rng.randrange(len(out))
            if form < 4:
                out[at] = damage_tokens(rng, out[at]) or "end"
            elif form < 8:
                if rng.random() < 0.5:
                    out.insert(at, "")
                out[at] = damage_characters(rng, out[at])
            else:
                out = damage_blocks(rng, out)
        try:
            parse("\n".join(out))
        except SyntaxFailure:
            return out
        except Ambiguous:
            pass
    return [*lines, "end"]


# ---------------------------------------------------------------- limits


def recursion(rng):
    """Programs around the 10000-call limit, and many calls that must not add up to it."""
    f, n = rng.choice(["f", "down", "g1"]), rng.choice(["n", "x"])
    form = rng.randrange(12)
    step, extra, per = "", 1, 1  # depth of f(k) is k * per + extra
    lines = []
    if form < 4:
        step = rng.choice([f"1 + {f}({n} - 1)", f"{f}({n} - 1) + 1", f"max({n}, {f}({n} - 1))",
                           f"({f})({n} - 1)", f"let m = {n} - 1 in {f}(m)", f"[{f}({n} - 1)][0]",
                           f"-{f}({n} - 1)", f"len(str({f}({n} - 1)))"])
    elif form == 4:
        step = f"map({f}, [{n} - 1])[0]"
    elif form == 5:
        step, per = f"fold(fn(a, b) => a + {f}(b), 1, [{n} - 1])", 2
    elif form == 6:
        step = f"len(sort([{n} - 1], {f}))"
    elif form == 7:
        step = f"len(filter({f}, [{n} - 1]))"
    head = rng.choice([f"fn {f}({n}) =", f"let {f} = fn({n}) =>"])
    if step:
        lines.append(f"{head} if {n} == 0 then {rng.choice('01')} else {step}")
    elif form == 8:
        lines += [f"fn {f}({n}) = {n} == 0 or odd({n} - 1)", f"fn odd({n}) = {n} != 0 and {f}({n} - 1)"]
    elif form == 9:
        lines += [f"let {f} = let loop = fn(me, {n}) => if {n} == 0 then 7 else me(me, {n} - 1) in "
                  f"fn({n}) => loop(loop, {n})"]
        extra = 2
    elif form == 10:
        lines += [rng.choice([f"fn {f}({n}) = {f}({n} + 1)", f"fn {f}({n}) = 0 + {f}({n})",
                              f"let {f} = fn({n}) =>  not {f}({n})", f"fn {f}({n}) = map({f}, [{n}])"]),
                  "print \"before\"", f"print 1, {f}(0), nope"]
        return lines
    else:
        lines += [f"fn {f}({n}) = if {n} == 0 then 0 else 1 + {f}({n} - 1)", "let t = 0",
                  f"for i in range(0, {rng.randint(105, 130)}) do", f"  set t = t + {f}({rng.randint(95, 105)})",
                  "end", "print t", f"print len(map({f}, map(fn(i) => i % 3, range(0, 5100))))"]
    top = (10_000 - extra) // per
    calls = [f"{f}({top})", f"map({f}, [3, {top}])[1]", f"{f}({top}) + {f}({top})", f"{f}({top - 1})",
             f"(fn(q) => {f}(q))({top - 1})"]
    if rng.random() < 0.6:
        lines.append(f"print {rng.choice(calls)}")
    if rng.random() < 0.6:
        lines += ["let fine = 1", "print fine, " + rng.choice(
            [f"{f}({top + 1})", f"map({f}, [1, {top + 1}])", f"(fn(q) => {f}(q))({top})", f"({f})({top + 1})",
             f"sort([{top}, {top + 1}], {f})", f"{f}({top + 5000})"])]
    return [*lines, 'print "last"']


def sizes(rng):
    """Strings and lists of a million, one more, and one less."""
    big = rng.choice(["1000000", "999999", "1000001"])
    edge = rng.choice(["9223372036854775807", MIN_TEXT, "0", "-1"])
    lines = rng.sample([
        f'let s = "é" * {big}\nprint len(s), s[-1], slice(s, 0, 2)',
        f"let s = {big} * \"a\"\nprint len(s + \"\"), len(s + \"b\")",
        'let s = "ab" * 500000\nprint len(s), len("" + s)\nprint len(s) + len("a" + s)',
        f"let v = [0] * {big}\nprint len(v), v[-{big}]\nprint len(push(v, 1))",
        f"let v = range(0, {big})\nprint len(v), v[-1]\nprint len(v + [1])",
        "let v = range(-500000, 500000)\nset v[-1] = \"z\"\nprint len(v), v[999999], len(v + [])",
        "print len(range(-1, 1000000))",
        "print len([1, 2, 3] * 333333), len([1, 2, 3] * 333334)",
        f'print "" * {edge}, [] * 9223372036854775807, len("a" * {edge})',
        f"print {edge} * [], {edge} * [1]",
        f"print range({edge}, {edge}), range(9223372036854775805, 9223372036854775807), range(5, {MIN_TEXT})",
        f"print len(range({MIN_TEXT}, 9223372036854775807))",
        'let s = "abc"\nlet n = 0\nwhile 1 do\n  set s = s + s\n  set n = n + 1\n  if n > 16 then\n'
        '    print n, len(s)\n  end\nend',
        "let v = [1]\nfor i in range(0, 30) do\n  set v = v * 2\nend",
        f"let v = [7] * {big}\nprint len(fold(push, v, [1, 2]))",
        f'print len(str("x" * {big}))',
    ], rng.randint(1, 3))
    return ["print 1", *"\n".join(lines).split("\n"), 'print "last"']


def nests(rng):
    """1000 levels of what the README lists, and lines of 10000 operators."""
    deep = rng.choice([1000, 999, 600])
    form = rng.randrange(9)
    if form == 0:
        text = "(" * deep + "7" + ")" * deep
    elif form == 1:
        text = "[" * deep + "1" + "]" * deep
    elif form == 2:
        text = "not " * deep + "5"
    elif form == 3:
        text = "-" * deep + "5"
    elif form == 4:
        text = "(1 + " * deep + "0" + ")" * deep
    elif form == 5:
        text = "-(" * (deep // 2) + "3" + ")" * (deep // 2)
    elif form == 6:
        text = "1" + "".join(rng.choice([" + 3", " - 2", " + 2 * 3", " - 7 / 2", " + 1"]) for _ in range(4900))
    elif form == 7:
        text = rng.choice(["1 and ", "0 or ", '"a" + ', "1 * ", "2 - "]) * 9_999 + rng.choice(["1", '"é"'])
    else:
        text = "1 == 1" + "".join(rng.choice([" and 1 < 2", " or 0", " and not 0"]) for _ in range(4000))
    spoiled = rng.randrange(6)
    if spoiled == 0:
        text = text[:-1]
    elif spoiled == 1:
        text += rng.choice([")", "]", " 1", " / 0", " + nope", " $"])
    return ["print 1", f"print {text}", 'print "last"']


def command_line(rng):
    good = {"prog.em": "print 1\n"}
    args = rng.choice([[], ["prog.em", "prog.em"], ["missing.em"], ["prog.em", "extra"], ["no/such/file.em"]])
    return {"files": good, "steps": [{"args": args, "stdin": None}], "kind": "cli"}


# ---------------------------------------------------------------- entry point


def case(sources, label):
    """One step per program: an error ends a program, so those cases hold several."""
    names = [f"prog{i}.em" if i else "prog.em" for i in range(len(sources))]
    return {"files": dict(zip(names, sources)),
            "steps": [{"args": [name], "stdin": None} for name in names], "kind": label}


def ending(source):
    """The label a program deserves, or None when it must not be used."""
    try:
        Oracle(steps=100_000).run(source)
        return "runs"
    except SyntaxFailure:
        return "syntax"
    except Failure:
        return "fails"
    except (Ambiguous, Budget):
        return None


def generate(rng: random.Random) -> dict:
    sys.setrecursionlimit(max(sys.getrecursionlimit(), 20_000))
    roll = rng.random()
    if roll < 0.006:
        return command_line(rng)
    if roll < 0.03:
        return case([join(rng, recursion(rng)) for _ in range(2)], "recursion")
    if roll < 0.05:
        return case([join(rng, sizes(rng)) for _ in range(3)], "sizes")
    if roll < 0.065:
        return case([join(rng, nests(rng)) for _ in range(2)], "nesting")
    label = "syntax" if roll < 0.23 else "fails" if roll < 0.45 else "runs"
    count = {"syntax": 4, "fails": 3, "runs": 1}[label]
    while True:
        gen = Gen(rng)
        base = gen.program(rng.randint(2, 6) if label == "syntax" else rng.randint(5, 13))
        sources = []
        for _ in range(count):
            known = dict(gen.types)
            lines = base + ([*gen.failure(), 'print "last"'] if label == "fails" else gen.dump())
            gen.types.clear()
            gen.types.update(known)
            lines = layout(rng, lines)
            sources.append(join(rng, spoil(rng, lines) if label == "syntax" else lines))
        if all(ending(source) == label for source in sources):
            return case(sources, label)
