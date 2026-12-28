"""Random cases for `stash`: command streams over a few keys and databases, with state dumps.

The builder tracks the store while it writes commands, only to aim them: indexes next to a list's
length, ticks that land on an expiry, reads of the type a key holds. Answers are never predicted.
"""

import random
import re

MAX = 2**63 - 1
MIN = -(2**63)
STORED_INTEGER = re.compile(r"0|-?[1-9][0-9]*")

AVOIDED = [
    "SWAPDB with an out-of-range number first and a non-integer second (left to right, or syntax "
    "before range?)",
    "COPY with a bad DB index and also a wrong, repeated or incomplete option after it",
    "COPY with DB directly followed by an option word (is REPLACE the index, or is it missing?)",
    "non-ASCII letters that fold to ASCII in EX, PERSIST, DB, REPLACE, BEFORE, AFTER (the "
    "ASCII-only rule is stated for command names)",
    "non-ASCII digits in \\xHH escapes",
    "LOAD of an empty file, of valid JSON, or of an edited snapshot (the format is free)",
    "LOAD of a directory; SAVE or LOAD of an empty file name or through a regular file",
    "input that is not UTF-8, or starts with a byte order mark",
    "integers of more than 4300 digits (README: not an integer; the reference crashes in int())",
    "KEYS patterns with many stars (the README gives no time limit, the reference backtracks)",
]

PLAIN_KEYS = ["a", "b", "c", "k", "n", "A", "ab", "key"]
ODD_KEYS = ["", "two words", "é", "😀", "～", "a\n", "a*", "a?", "\\", 'q"q', "a\tb", "a\r", "\x00",
            "\x7f", "\x85", "\u2028", "[a]", "a\\b", "ab\nc", "\x1f", "a.b", "-1", "EX", "\xa0"]
FIELDS = ["f", "g", "h", "F", "n", "", "é", "f g", "f\n", '"', "\\", "10", "9", "😀", "～"]
ELEMENTS = ["x", "y", "z", "X", "", "x y", "1", "x\n", "é", '"', "\\n"]
TEXTS = ["v", "hello world", "", "é😀", 'say "hi"', "back\\slash", "tab\there", "line\nbreak",
         "\x01\x1f\x7f", "\x80\x85\x9f", "\r", "\u2028", "\\x41", "(nil)", "[1]", "null", " pad "]
NEARLY_INTEGERS = ["007", "+5", "-0", " 5", "5 ", "5\n", "1_000", "1.0", "", "1٣", "4２", "1e3", "-",
                   str(MAX + 1), str(MIN - 1), "--5", "00", "0x10"]
NOT_INTEGERS = ["abc", "007", "+007", "-0", "+-5", "-+5", "++5", "+", "-", "", " 5", "5 ", "5\n",
                "1_000", "1.0", "1e3", "0x10", "٣", "1٣", "4２", "²", "-01", "00", "+-0", str(MAX + 1),
                f"+{MAX + 1}", str(MIN - 1), "9" * 30]
WRONG_WORDS = ["XX", "PX", "NX", "", "EXX", "E", "KEEPTTL", "5", "ON", "ex "]
BAD_TOKENS = ['"abc', '"a"b', 'a"b', r'"\q"', r'"\x4"', r'"\xg1"', r'"\X41"', '"a""b"', r'"abc\"',
              r'"\x 1"', r'"\x+1"', r'"\x_1"', '"a\\', '""x', '"a"\tb', 'x"', '"', r'"\u0041"',
              r'"\0"', r'"\a"', r'"\'"', r'"\x"', r'"\N"', r'"\*"', r'a\"b', '"a"\r', r'"\ "']
UNKNOWN = ["FROB", "PING", "SETNX", "HEXISTS", "STRLEN", "DECR", "APPEND", "QUIT", "FLUSH", "GETS",
           "SE", "ſET", "PERſIST", "ıNCR", "KEYſ", "DBſIZE", "", "GET\t", "\tGET", "DBSIZE\r",
           "BEGIN\r", "GET\u00a0a", "COMMIT;", "*", "\\GET", "ＧＥＴ", "SET\\", "EX", "HSET\n"]
JUNK = ["this is not a snapshot\n", "hello\nworld\n", "\udcff\udcfe\x00junk\udc80"]

ARITY = {  # name -> token counts allowed, up to 8 tokens
    "SET": (3, 5), "INCR": (2, 3), "GETEX": (2, 3, 4), "HSET": (4, 6, 8), "LPOP": (2, 3),
    "RPOP": (2, 3), "COPY": (3, 4, 5, 6), "LINSERT": (5,),
    **dict.fromkeys(["DEL", "EXISTS"], range(2, 9)),
    **dict.fromkeys(["HDEL", "LPUSH", "RPUSH"], range(3, 9)),
    **dict.fromkeys(["GET", "TTL", "TICK", "KEYS", "SAVE", "LOAD", "PERSIST", "EXPIRETIME",
                     "GETDEL", "HLEN", "HGETALL", "LLEN", "SELECT", "TYPE"], (2,)),
    **dict.fromkeys(["EXPIRE", "EXPIREAT", "HGET", "LINDEX", "MOVE", "SWAPDB", "RENAME",
                     "RENAMENX"], (3,)),
    **dict.fromkeys(["HINCR", "LRANGE", "LSET", "LTRIM", "LREM"], (4,)),
    **dict.fromkeys(["DBSIZE", "FLUSHDB", "FLUSHALL", "KEYSPACE", "BEGIN", "COMMIT", "ROLLBACK"],
                    (1,)),
}

BASE = {"strings": 6, "hashes": 6, "lists": 7, "list_editing": 7, "expiry": 7, "clock": 4,
        "transaction": 7, "databases": 5, "keys_moved": 6, "reads": 7, "patterns": 1,
        "snapshots": 1, "errors": 62}
KINDS = {  # label -> (weight, groups to favour)
    "mixed": (5, ()),
    "strings": (2, ("strings",)),
    "hashes": (2, ("hashes",)),
    "lists": (3, ("lists", "list_editing")),
    "expiry": (3, ("expiry", "clock", "keys_moved")),
    "transactions": (4, ("transaction", "expiry", "databases")),
    "databases": (3, ("databases", "keys_moved")),
    "renames-copies": (3, ("keys_moved",)),
    "snapshots": (4, ("snapshots", "keys_moved")),
    "integers": (2, ("strings", "hashes")),
    "patterns": (2, ("patterns",)),
    "tokens": (2, ("strings", "hashes")),
}


class Builder:
    def __init__(self, rng: random.Random, kind: str, files: dict[str, str]) -> None:
        self.rng = rng
        self.kind = kind
        odd = {"patterns": 7, "tokens": 5, "snapshots": 3}.get(kind, rng.choice([0, 1, 2]))
        self.keys = rng.sample(PLAIN_KEYS, 4) + rng.sample(ODD_KEYS, odd)
        self.fields = rng.sample(FIELDS, 5)
        if kind in ("patterns", "tokens"):  # code point order is not UTF-16 order
            self.keys += [k for k in ("😀", "～", "a", "a\n") if k not in self.keys]
            self.fields += [f for f in ("😀", "～") if f not in self.fields]
        self.elements = rng.sample(ELEMENTS, 3)
        self.pool = [0, *rng.sample(range(1, 15), rng.choice([1, 1, 2])), *rng.choice([[], [15]])]
        self.saved: dict[str, tuple] = {}  # file -> (clock, databases)
        self.junk = list(files)
        self.weights = dict(BASE)
        for group in KINDS[kind][1]:
            self.weights[group] = self.weights[group] * 3 + 8
        self.start()

    def start(self) -> None:
        """A new run of the program: an empty store, the files still there."""
        self.lines: list[str] = []
        self.dbs: list[dict[str, tuple]] = [{} for _ in range(16)]  # key -> (value, expiry)
        self.db = 0
        self.clock = 0
        self.undo: list[list[dict]] = []
        self.hot = ""  # a key that commands inside a transaction keep coming back to

    # --- the tracked store; values are replaced, never changed in place ---------------------

    def live(self, db: int | None = None) -> dict[str, tuple]:
        index = self.db if db is None else db
        self.dbs[index] = {k: e for k, e in self.dbs[index].items()
                           if e[1] is None or e[1] > self.clock}
        return self.dbs[index]

    def put(self, key: str, value, expiry: int | None) -> None:
        if value or isinstance(value, str):
            self.live()[key] = (value, expiry)
        else:
            self.live().pop(key, None)

    def open(self, key: str, kind: type) -> tuple | None:
        """The key's entry, an empty one if it is missing, or None if it has another type."""
        entry = self.live().get(key, (kind(), None))
        return entry if isinstance(entry[0], kind) else None

    # --- writing lines ----------------------------------------------------------------------

    def chance(self, share: float) -> bool:
        return self.rng.random() < share

    def quoted(self, text: str) -> str:
        out = []
        for char in text:
            code = ord(char)
            short = {'"': r"\"", "\\": r"\\", "\n": r"\n", "\t": r"\t", "\r": r"\r"}.get(char)
            if code < 256 and self.chance(0.4 if short is None and code < 32 else 0.06):
                digits = f"{code:02x}"
                out.append("\\x" + (digits.upper() if self.chance(0.5) else digits))
            elif short and (char in '"\\\n' or self.chance(0.7)):
                out.append(short)
            else:
                out.append(char)
        return f'"{"".join(out)}"'

    def token(self, text: str) -> str:
        if not text or any(char in ' "\n' for char in text) or self.chance(0.15):
            return self.quoted(text)
        return text

    def case(self, word: str) -> str:
        style = self.rng.random()
        if style < 0.75:
            return word
        return word.lower() if style < 0.9 else \
            "".join(self.rng.choice((c.upper(), c.lower())) for c in word)

    def num(self, number: int) -> str:
        return f"+{number}" if number >= 0 and self.chance(0.12) else str(number)

    def raw(self, *tokens: str) -> None:
        """Write a line from tokens that are already in their written form."""
        gaps = [" " if self.chance(0.97) else "   " for _ in tokens]
        line = "".join(t + g for t, g in zip(tokens, gaps))
        self.lines.append((" " if self.chance(0.02) else "")
                          + (line if self.chance(0.02) else line.rstrip(" ")))
        if self.chance(0.01):
            self.lines.append(self.rng.choice(["", "  "]))

    def send(self, name: str, *args: str) -> None:
        name = self.case(name)
        self.raw(self.quoted(name) if self.chance(0.01) else name, *map(self.token, args))

    def bad(self, error: str, name: str, *args: str) -> None:
        """A command the README answers with `error` whatever the store holds."""
        self.send(name, *args)

    # --- choosing arguments -----------------------------------------------------------------

    def key(self, kind: type | None = None) -> str:
        """A key from the pool; with a type, usually one that holds it or is free."""
        live = self.live()
        if self.undo and self.chance(0.4) and (
                not kind or self.hot not in live or isinstance(live[self.hot][0], kind)):
            return self.hot
        if kind and self.chance(0.82):
            fitting = [k for k in self.keys if k in live and isinstance(live[k][0], kind)]
            if fitting and self.chance(0.75):
                return self.rng.choice(fitting)
            free = [k for k in self.keys if k not in live]
            if fitting or free:
                return self.rng.choice(fitting or free)
        return self.rng.choice(self.keys)

    def existing(self) -> str:
        if self.undo and self.chance(0.4):
            return self.hot
        live = [k for k in self.keys if k in self.live()]
        return self.rng.choice(live) if live and self.chance(0.85) else self.rng.choice(self.keys)

    def text(self) -> str:
        style = self.rng.random()
        if self.kind == "integers" and style < 0.5:
            style = style / 2 + 0.3
        if style < 0.35:
            return str(self.rng.randint(-20, 20))
        if style < 0.42:
            return str(self.rng.choice([MAX, MIN, MAX - 1, MIN + 1, 0]))
        if style < 0.55:
            return self.rng.choice(NEARLY_INTEGERS)
        if style < 0.7:
            return self.rng.choice(["v", "w"])
        return self.rng.choice(TEXTS)

    def element(self) -> str:
        return self.rng.choice(self.elements)

    def some(self, choose, most: int = 4) -> list[str]:
        return [choose() for _ in range(self.rng.randint(1, most))]

    def delta(self, current: str) -> int:
        """A delta; for a stored integer, sometimes one that lands on or just past a limit."""
        if STORED_INTEGER.fullmatch(current) and self.chance(0.25):
            number = int(current)
            near = [d for d in (MAX - number, MAX - number + 1, MIN - number, MIN - number - 1)
                    if MIN <= d <= MAX]
            if near:
                return self.rng.choice(near)
        return self.rng.choice([1, 2, -1, 0, -7, 10, self.rng.randint(-99, 99), MAX, MIN])

    def index(self, length: int) -> int:
        if self.chance(0.08):
            return self.rng.choice([MAX, MIN, MAX - 1, MIN + 1])
        return self.rng.randint(-length - 2, length + 1)

    def seconds(self) -> int:
        """At least 1; past the end of the clock now and then."""
        if self.chance(0.06):
            return max(1, min(MAX, MAX - self.clock + self.rng.choice([0, 0, 1])))
        return self.rng.choice([1, 2, 3, 5, 8, 20, 50, 100])

    def database(self) -> int:
        return self.rng.choice(self.pool)

    def bad_database(self) -> tuple[str, str]:
        if self.chance(0.5):
            return "not an integer", self.rng.choice(NOT_INTEGERS)
        return "invalid database", self.rng.choice(["16", "-1", "+16", "99", "-16", str(MAX),
                                                    str(MIN)])

    # --- looking at the store ---------------------------------------------------------------

    def probe(self, key: str) -> None:
        value = self.live().get(key, (None,))[0]
        if value is None:
            self.send(self.rng.choice(["TYPE", "EXISTS", "TTL", "GET", "HGETALL", "LLEN"]), key)
            return
        if isinstance(value, str):
            self.send("GET", key)
        elif isinstance(value, dict):
            self.send("HGETALL", key)
        else:
            self.send("LRANGE", key, "0", "-1")
        if self.chance(0.5):
            self.send(self.rng.choice(["TTL", "EXPIRETIME"]), key)

    def dump(self, everywhere: bool = True) -> None:
        self.send("KEYSPACE")
        home = self.db
        others = [db for db in self.pool if db != home] if everywhere else []
        for db in [home, *others]:  # the selected one first, without a SELECT
            if db != self.db:
                self.send("SELECT", str(db))
                self.db = db
            self.send("KEYS", "*")
            for key, (value, _) in sorted(self.live().items()):
                name, *rest = ("GET",) if isinstance(value, str) else (
                    ("HGETALL",) if isinstance(value, dict) else ("LRANGE", "0", "-1"))
                self.send(name, key, *rest)
                self.send("EXPIRETIME", key)
        if self.db != home and self.chance(0.7):
            self.send("SELECT", str(home))
            self.db = home

    # --- commands, by group -----------------------------------------------------------------

    def strings(self) -> None:
        name = self.rng.choice(["SET", "SET", "SET", "INCR", "INCR", "GETDEL", "GETEX", "DEL"])
        key = self.key(None if name in ("SET", "DEL") else str)
        entry = self.open(key, str)
        value, expiry = entry or ("", None)
        there = key in self.live()
        if name == "SET":
            text = self.text()
            if self.chance(0.35):
                self.set_expiry(key, text, "SET", key, text, self.case("EX"))
            else:
                self.send("SET", key, text)
                self.put(key, text, self.live().get(key, (None, None))[1])
            if self.live().get(key, (None,))[0] in NEARLY_INTEGERS and self.chance(0.6):
                self.send("INCR", key)
        elif name == "INCR":
            current = value if there else "0"
            delta = 1 if self.chance(0.3) else self.delta(current)
            self.send("INCR", key, *([] if delta == 1 else [self.num(delta)]))
            if entry and self.adds(current, delta):
                self.put(key, str(int(current) + delta), expiry)
        elif name == "GETDEL":
            self.send("GETDEL", key)
            if entry:
                self.live().pop(key, None)
        elif name == "GETEX":
            self.getex(key)
        else:
            keys = [key, *self.some(self.existing, 2)]
            self.send("DEL", *keys)
            for gone in keys:
                self.live().pop(gone, None)
        if self.chance(0.4):
            self.probe(key)

    @staticmethod
    def adds(current: str, delta: int) -> bool:
        return bool(STORED_INTEGER.fullmatch(current)) and MIN <= int(current) <= MAX \
            and MIN <= int(current) + delta <= MAX

    def set_expiry(self, key: str, value, *tokens: str) -> None:
        """Finish a command with a number of seconds; `value` None means it changes nothing."""
        seconds = self.seconds()
        self.send(*tokens, self.num(seconds))
        if value is not None and self.clock + seconds <= MAX:
            self.put(key, value, self.clock + seconds)

    def maybe_expire(self, key: str, there: bool) -> None:
        """Give a new hash or list an expiry often enough for later changes to lose it."""
        if not there and key in self.live() and self.chance(0.4):
            self.set_expiry(key, self.live()[key][0], "EXPIRE", key)

    def getex(self, key: str) -> None:
        entry = self.open(key, str) if key in self.live() else None
        value = entry[0] if entry else None
        form = self.rng.choice(["", "PERSIST", "EX", "EX"])
        if form == "EX":
            self.set_expiry(key, value, "GETEX", key, self.case("EX"))
        else:
            self.send("GETEX", key, *([self.case(form)] if form else []))
            if form and value is not None:
                self.put(key, value, None)

    def hashes(self) -> None:
        name = self.rng.choice(["HSET", "HSET", "HSET", "HDEL", "HDEL", "HINCR", "HINCR"])
        key = self.key(dict)
        there = key in self.live()
        entry = self.open(key, dict)
        fields, expiry = dict(entry[0]) if entry else {}, entry[1] if entry else None
        field = lambda: self.rng.choice(self.fields)  # noqa: E731
        if name == "HSET":
            pairs = [(field(), self.text()) for _ in range(self.rng.choice([1, 1, 2, 3]))]
            self.send("HSET", key, *(part for pair in pairs for part in pair))
            fields.update(pairs)
        elif name == "HDEL":
            gone = self.some(field)
            if fields and self.chance(0.25):  # empty the hash
                gone = self.rng.sample(list(fields), len(fields)) + self.some(field, 1)
            self.send("HDEL", key, *gone)
            fields = {f: v for f, v in fields.items() if f not in gone}
        else:
            chosen = field()
            current = fields.get(chosen, "0")
            delta = self.delta(current)
            self.send("HINCR", key, chosen, self.num(delta))
            if self.adds(current, delta):
                fields[chosen] = str(int(current) + delta)
        if entry:
            self.put(key, fields, expiry)
            self.maybe_expire(key, there)
            for name in [f for f in fields if fields[f] in NEARLY_INTEGERS][:1]:
                if self.chance(0.4):
                    self.send("HINCR", key, name, "1")
        if self.chance(0.45):
            self.probe(key)

    def lists(self) -> None:
        name = self.rng.choice(["LPUSH", "RPUSH", "RPUSH", "LPOP", "RPOP", "LSET"])
        key = self.key(list)
        there = key in self.live()
        entry = self.open(key, list)
        items, expiry = entry or ([], None)
        if name in ("LPUSH", "RPUSH"):
            new = self.some(self.element, 5)
            self.send(name, key, *new)
            items = [*reversed(new), *items] if name == "LPUSH" else [*items, *new]
        elif name == "LSET":
            index, element = self.index(len(items)), self.element()
            self.send("LSET", key, self.num(index), element)
            if -len(items) <= index < len(items):
                items = list(items)
                items[index] = element
        else:
            count = self.rng.choice([None, None, 0, 1, 2, len(items), len(items) + 1, MAX])
            self.send(name, key, *([] if count is None else [self.num(count)]))
            taken = min(len(items), 1 if count is None else count)
            items = items[taken:] if name == "LPOP" else items[:len(items) - taken]
        if entry:
            self.put(key, items, expiry)
            self.maybe_expire(key, there)
        if self.chance(0.45):
            self.probe(key)

    def list_editing(self) -> None:
        name = self.rng.choice(["LTRIM", "LREM", "LREM", "LINSERT", "LINSERT"])
        key = self.key(list)
        entry = self.open(key, list)
        items, expiry = list(entry[0]) if entry else [], entry[1] if entry else None
        element = self.rng.choice(items) if items and self.chance(0.6) else self.element()
        if name == "LTRIM":
            start, stop = self.index(len(items)), self.index(len(items))
            if self.chance(0.4):  # cut a little at the ends
                start, stop = self.rng.randint(0, 1), self.rng.randint(-2, -1)
            self.send("LTRIM", key, self.num(start), self.num(stop))
            first = max(0, start + len(items) if start < 0 else start)
            last = stop + len(items) if stop < 0 else stop
            items = items[first:max(0, last + 1)]
        elif name == "LREM":
            count = self.rng.choice([0, 1, 1, -1, -1, -1, 2, -2, -2, 3, -3, MAX, MIN])
            self.send("LREM", key, self.num(count), element)
            order = [i for i, item in enumerate(items) if item == element]
            hit = order if not count else order[:count] if count > 0 else order[::-1][:-count]
            items = [item for i, item in enumerate(items) if i not in hit]
        else:
            where, pivot = self.rng.choice(["BEFORE", "AFTER"]), self.element()
            self.send("LINSERT", key, self.case(where), pivot, element)
            if pivot in items:
                items.insert(items.index(pivot) + (where == "AFTER"), element)
        if entry:
            self.put(key, items, expiry)
        if self.chance(0.6):
            self.probe(key)

    def expiry(self) -> None:
        name = self.rng.choice(["EXPIRE", "EXPIRE", "EXPIRE", "EXPIREAT", "EXPIREAT", "PERSIST",
                                "GETEX", "SET"])
        key = self.existing()
        value, _ = self.live().get(key, (None, None))
        if name == "EXPIRE":
            self.set_expiry(key, value, "EXPIRE", key)
        elif name == "EXPIREAT":
            when = self.rng.choice([0, MAX] + [min(MAX, max(0, self.clock + d))
                                               for d in (-1, 0, 1, 1, 2, 3, 5, 8, 20)])
            self.send("EXPIREAT", key, self.num(when))
            if value is not None:
                self.put(key, value, when)
        elif name == "PERSIST":
            self.send("PERSIST", key)
            if value is not None:
                self.put(key, value, None)
        elif name == "GETEX":
            self.getex(key)
        else:  # SET keeps the expiry of whatever it replaces
            text = self.text()
            self.send("SET", key, text)
            self.put(key, text, self.live().get(key, (None, None))[1])
        if self.chance(0.5):
            self.send(self.rng.choice(["TTL", "EXPIRETIME"]), key)

    def tick(self) -> None:
        waits = [e[1] - self.clock for db in self.pool for e in self.live(db).values()
                 if e[1] is not None]
        waits = [w for w in waits if w <= 100]
        step = self.rng.choice([0, 1, 1, 2, 3])
        if waits and self.chance(0.65):
            step = max(0, self.rng.choice(waits) + self.rng.choice([-1, 0, 0, 0, 1]))
        self.send("TICK", self.num(step))
        if self.clock + step <= MAX:
            held = [(db, key) for db in self.pool for key in self.live(db)]
            self.clock += step
            gone = [(db, key) for db, key in held if key not in self.live(db)]
            if gone and self.chance(0.6):
                self.use_expired(*self.rng.choice(gone))

    def use_expired(self, db: int, key: str) -> None:
        """The first command to touch a key that just expired: it must act as if there were none."""
        others = [k for k in self.live(db) if k != key]
        homes = [d for d in self.pool if d != db and key in self.live(d)]
        if homes and self.chance(0.6):  # MOVE or COPY onto it from another database
            home = self.rng.choice(homes)
            if home != self.db:
                self.send("SELECT", str(home))
                self.db = home
            entry = self.live()[key]
            if self.chance(0.5):
                self.send("COPY", key, key, self.case("DB"), self.num(db))
            else:
                self.send("MOVE", key, self.num(db))
                self.live().pop(key)
            self.live(db)[key] = entry
            return
        if db != self.db:
            self.send("SELECT", str(db))
            self.db = db
        if others and self.chance(0.5):
            source = self.rng.choice(others)
            entry = self.live()[source]
            name = self.rng.choice(["RENAME", "RENAMENX", "RENAMENX", "COPY", "COPY"])
            self.send(name, source, key)
            if name != "COPY":
                self.live().pop(source)
            self.live()[key] = entry
        else:
            name, *rest = self.rng.choice([
                ("SET", "new"), ("INCR",), ("HSET", "f", "new"), ("HINCR", "f", "2"),
                ("RPUSH", "x"), ("LPUSH", "x"), ("LINSERT", "BEFORE", "x", "y"), ("LREM", "0", "x"),
                ("LSET", "0", "x"), ("LTRIM", "0", "-1"), ("LPOP",), ("RPOP", "1"), ("PERSIST",),
                ("EXPIRE", "5"), ("EXPIREAT", "0"), ("GETEX", "PERSIST"), ("GETDEL",), ("DEL",),
                ("HDEL", "f"), ("HGETALL",), ("RENAME", "a"), ("COPY", "other"), ("MOVE", "15"),
                ("TYPE",), ("EXPIRETIME",), ("LLEN",), ("HLEN",), ("GET",)])
            if name == "MOVE" and db == 15:
                name, rest = "TTL", []
            self.send(name, key, *rest)
            made = {"SET": "new", "INCR": "1", "HSET": {"f": "new"}, "HINCR": {"f": "2"},
                    "RPUSH": ["x"], "LPUSH": ["x"]}.get(name)
            if made:
                self.put(key, made, None)
        self.probe(key)
        self.send("TTL", key)

    def clock_moves(self) -> None:
        self.tick()
        if self.chance(0.4):
            self.send(*self.rng.choice([("DBSIZE",), ("KEYSPACE",), ("KEYS", "*"),
                                        ("EXISTS", *self.keys[:4])]))

    def transaction(self) -> None:
        action = "BEGIN"
        if self.undo:
            action = self.rng.choice(["BEGIN", "COMMIT", "ROLLBACK", "ROLLBACK"])
            if len(self.undo) >= 4 and action == "BEGIN":
                action = "ROLLBACK"
        elif self.chance(0.12):
            action = self.rng.choice(["COMMIT", "ROLLBACK"])
        self.send(action)
        if action == "BEGIN":
            self.hot = self.hot if self.undo else self.existing()
            self.undo.append([dict(db) for db in self.dbs])
        elif self.undo:
            before = self.undo.pop()
            if action == "ROLLBACK":
                self.dbs = before
                if self.chance(0.5):
                    self.dump(self.chance(0.5))
                else:
                    self.probe(self.hot)
                    self.send("TTL", self.hot)

    def databases(self) -> None:
        name = self.rng.choice(["SELECT"] * 4 + ["MOVE"] * 4 + ["SWAPDB"] * 3
                               + ["FLUSHDB", "DBSIZE", "KEYSPACE", self.rng.choice(
                                   ["FLUSHALL", "KEYSPACE", "KEYSPACE"])])
        if name == "SELECT":
            self.db = self.database()
            if not self.live() and self.chance(0.5):  # an empty database is seldom interesting
                self.db = self.database()
            self.send("SELECT", self.num(self.db))
        elif name == "MOVE":
            key, target = self.existing(), self.database()
            self.send("MOVE", key, self.num(target))
            if target != self.db and key in self.live() and key not in self.live(target):
                self.live(target)[key] = self.live().pop(key)
                if self.chance(0.4):
                    self.send("EXISTS", key)
                    self.send("SELECT", str(target))
                    self.db = target
                    self.probe(key)
        elif name == "SWAPDB":
            one, two = self.database(), self.database()
            self.send("SWAPDB", self.num(one), self.num(two))
            self.dbs[one], self.dbs[two] = self.dbs[two], self.dbs[one]
            if self.chance(0.4):
                self.probe(self.existing())
        else:
            self.send(name)
            for db in {"FLUSHDB": [self.db], "FLUSHALL": range(16)}.get(name, []):
                self.dbs[db] = {}

    def keys_moved(self) -> None:
        name = self.rng.choice(["RENAME", "RENAME", "RENAMENX", "COPY", "COPY", "COPY"])
        source, target = self.existing(), self.rng.choice(self.keys)
        if source == target and self.chance(0.6):
            target = self.rng.choice(self.keys)
        entry = self.live().get(source)
        if name != "COPY":
            self.send(name, source, target)
            if entry and (name == "RENAME" or target not in self.live()):
                self.live().pop(source)
                self.live()[target] = entry
            if self.chance(0.6):
                self.probe(target)
            if self.chance(0.2):
                self.probe(source)
            return
        db, options, replace = self.db, [], self.chance(0.5)
        if self.chance(0.5):
            db = self.database()
            options.append([self.case("DB"), self.num(db)])
        if replace:
            options.append([self.case("REPLACE")])
        self.rng.shuffle(options)
        self.send("COPY", source, target, *(word for option in options for word in option))
        if not entry or (source, self.db) == (target, db) or (
                not replace and target in self.live(db)):
            return
        self.live(db)[target] = entry
        if self.chance(0.5):  # change one of the two, then look at both
            home = self.db
            if db != home and self.chance(0.5):
                self.send("SELECT", str(db))
                self.db = db
            changed = target if self.db == db and (db != home or self.chance(0.5)) else source
            self.change(changed)
            self.probe(changed)
            other_key, other_db = (source, home) if changed == target else (target, db)
            if other_db != self.db:
                self.send("SELECT", str(other_db))
                self.db = other_db
            self.probe(other_key)

    def change(self, key: str) -> None:
        """Change a key in the way its type allows, keeping the type."""
        value, expiry = self.live().get(key, ("", None))
        if isinstance(value, str):
            self.set_expiry(key, value if key in self.live() else None, "EXPIRE", key)
        elif isinstance(value, dict):
            field = self.rng.choice(self.fields)
            self.send("HSET", key, field, "changed")
            self.put(key, {**value, field: "changed"}, expiry)
        elif self.chance(0.5):
            self.send("RPUSH", key, "changed")
            self.put(key, [*value, "changed"], expiry)
        else:
            self.send("LSET", key, "0", "changed")
            self.put(key, ["changed", *value[1:]], expiry)

    def reads(self) -> None:
        name = self.rng.choice(["TTL", "EXPIRETIME", "TYPE", "EXISTS", "GET", "HGET", "HGET",
                                "HLEN", "LLEN", "LINDEX", "LINDEX", "LRANGE", "LRANGE"])
        kind = {"G": str, "H": dict, "L": list}.get(name[0])
        key = self.key(kind) if kind else self.existing()
        length = len((self.open(key, list) or ([],))[0])
        rest = {"EXISTS": lambda: self.some(self.existing, 3),
                "HGET": lambda: [self.rng.choice(self.fields)],
                "LINDEX": lambda: [self.num(self.index(length))],
                "LRANGE": lambda: [self.num(self.index(length)), self.num(self.index(length))],
                }.get(name, list)()
        self.send(name, key, *rest)

    def patterns(self) -> None:
        if self.kind == "patterns" and self.chance(0.5):
            key = self.rng.choice(self.keys)
            self.send("SET", key, "v")
            self.put(key, "v", self.live().get(key, (None, None))[1])
        out, stars = [], 0
        key = self.existing()
        for char in key[:-1] if self.chance(0.6 if key.endswith("\n") else 0.1) else key:
            style = self.rng.random()
            if style < 0.15:
                out.append("?")
            elif style < 0.3 and stars < 3:
                out.append("*")
                stars += 1
            elif style < 0.45 or char in "*?\\" and style < 0.85:
                out.append("\\" + char)
            else:
                out.append(char)
        if self.chance(0.3) and stars < 3:
            out.insert(self.rng.randint(0, len(out)), "*")
        if self.chance(0.2):
            out.append(self.rng.choice(["\\", "?", "$", "\\*", "\\\\", "."]))
        fixed = ["*", "?", "??", "", "[ab]", "a*", "*b", "\\", "\\a", "a|b", "^a", "*\\", "[a]*",
                 "?*", "**", ".*", "\\??", "[!a]", "*\\n*", "\\*"]
        self.send("KEYS", self.rng.choice(fixed) if self.chance(0.25) else "".join(out))

    def snapshots(self) -> None:
        name = self.rng.choice(["SAVE", "SAVE", "LOAD"])
        if self.undo and self.chance(0.5):
            self.transaction()
            return
        style = self.rng.random()
        if name == "SAVE":
            file = self.rng.choice(["nodir/s", ".", "sub"]) if style < 0.15 else \
                self.rng.choice(["s", "s", "t.db", "my snap", "sub/s"])
            self.send("SAVE", file)
            if not self.undo and style >= 0.15:
                self.saved[file] = (self.clock, [dict(self.live(db)) for db in range(16)])
        elif style < 0.3 or not self.saved:
            self.send("LOAD", self.rng.choice(["nope", "nodir/s", "sub/nope", *self.junk * 2]))
            if self.chance(0.3):
                self.dump(False)
        else:
            self.load(self.rng.choice(list(self.saved)))

    def load(self, file: str) -> None:
        self.send("LOAD", file)
        if not self.undo:
            self.clock, dbs = self.saved[file]
            self.dbs = [dict(db) for db in dbs]
            if self.chance(0.7):
                self.send("TICK", "0")
                self.dump()

    # --- commands that must fail ------------------------------------------------------------

    def errors(self) -> None:
        self.rng.choice([self.bad_syntax, self.bad_name, self.bad_count, self.bad_argument,
                         self.bad_argument, self.bad_argument, self.bad_argument])()
        if self.chance(0.08):
            self.probe(self.existing())

    def bad_syntax(self) -> None:
        """A malformed token wins over an unknown name, a wrong count and everything else."""
        name = self.rng.choice([*ARITY, "FROB"])
        words = [self.rng.choice(["a", "b", "x", "1", "0"])
                 for _ in range(self.rng.choice([0, 0, 1, 1, 2, 3]))]
        words.insert(self.rng.randint(0, len(words)), self.rng.choice(BAD_TOKENS))
        self.raw(self.case(name), *words)

    def bad_name(self) -> None:
        self.raw(self.token(self.rng.choice(UNKNOWN)),
                 *map(self.token, self.some(self.existing, 3) if self.chance(0.7) else []))

    def bad_count(self) -> None:
        name = self.rng.choice(list(ARITY))
        count = self.rng.choice([n for n in range(1, 9) if n not in ARITY[name]] or [1])
        filler = [*self.keys, "1", "-1", "abc", "EX", "0", "16"]
        self.bad("wrong number of arguments", name,
                 *(self.rng.choice(filler) for _ in range(count - 1)))

    def bad_time(self) -> tuple[str, str]:
        if self.clock and self.chance(0.25):
            return "overflow", self.num(MAX - self.rng.randint(0, min(3, self.clock - 1)))
        if self.chance(0.5):
            return "invalid time", self.rng.choice(["0", "-1", "+0", "-5", str(MIN)])
        return "not an integer", self.rng.choice(NOT_INTEGERS)

    def bad_argument(self) -> None:
        """The key is any key: missing, expired or of the wrong type, the argument still wins."""
        rng, key = self.rng, self.rng.choice(self.keys)
        junk, wrong = rng.choice(NOT_INTEGERS), rng.choice(WRONG_WORDS)
        number, element = rng.choice(["0", "1", "-1", "+2"]), self.element()
        form = rng.choice(["INCR", "HINCR", "EXPIRE", "SET", "SET", "GETEX", "GETEX", "EXPIREAT",
                           "TICK", "POP", "POP", "RANGE", "RANGE", "AT", "SELECT", "MOVE", "MOVE",
                           "SWAPDB", "COPY", "COPY", "COPY", "LINSERT", "TX", "SAME"])
        if form in ("INCR", "HINCR"):
            self.bad("not an integer", form, key,
                     *([rng.choice(self.fields)] if form == "HINCR" else []), junk)
        elif form == "EXPIRE":
            error, seconds = self.bad_time()
            self.bad(error, "EXPIRE", key, seconds)
        elif form in ("SET", "GETEX"):
            value = [self.text()] if form == "SET" else []
            if self.chance(0.6):
                error, seconds = self.bad_time()
                self.bad(error, form, key, *value, self.case("EX"), seconds)
            elif form == "GETEX" and self.chance(0.5):
                self.bad("syntax error", "GETEX", key, rng.choice([wrong, "EX", "REPLACE"]))
            else:
                self.bad("syntax error", form, key, *value, rng.choice([wrong, "PERSIST"]),
                         rng.choice([junk, "5", "0"]))
        elif form == "EXPIREAT":
            error, when = rng.choice([("not an integer", junk), ("invalid time", "-1"),
                                      ("invalid time", str(MIN))])
            self.bad(error, "EXPIREAT", key, when)
        elif form == "TICK":
            error, step = rng.choice([("not an integer", junk), ("invalid time", "-1")])
            if self.clock and self.chance(0.5):
                error, step = "overflow", str(MAX - rng.randint(0, min(3, self.clock - 1)))
            self.bad(error, "TICK", step)
        elif form == "POP":
            error, count = rng.choice([("not an integer", junk), ("invalid count", "-1"),
                                       ("invalid count", str(MIN))])
            self.bad(error, rng.choice(["LPOP", "RPOP"]), key, count)
        elif form == "RANGE":
            pair = rng.choice([[junk, number], [number, junk], [junk, junk]])
            self.bad("not an integer", rng.choice(["LRANGE", "LTRIM"]), key, *pair)
        elif form == "AT":
            name = rng.choice(["LINDEX", "LSET", "LREM"])
            self.bad("not an integer", name, key, junk, *([] if name == "LINDEX" else [element]))
        elif form == "SELECT":
            error, db = self.bad_database()
            self.bad(error, "SELECT", db)
        elif form == "MOVE":
            error, db = self.bad_database()
            if self.chance(0.4):
                error, db = "same database", self.num(self.db)
            self.bad(error, "MOVE", key, db)
        elif form == "SWAPDB":
            error, db = self.bad_database()
            good = str(self.database())
            pairs = [[good, db], [db, good]]
            pairs.append([db, "16"] if error == "not an integer" else [db, "-1"])
            self.bad(error, "SWAPDB", *rng.choice(pairs))
        elif form == "COPY":
            self.bad_copy(key, rng.choice(self.keys), wrong)
        elif form == "LINSERT":
            self.bad("syntax error", "LINSERT", key, wrong, element, self.element())
        elif form == "TX" and self.undo:
            self.bad("in transaction", rng.choice(["SAVE", "LOAD"]),
                     rng.choice(["s", "nope", "nodir/s", *self.junk]))
        elif form == "SAME" or form == "TX":
            options = rng.choice([[], ["REPLACE"], ["DB", str(self.db)],
                                  ["REPLACE", "DB", str(self.db)]])
            self.bad("same key", "COPY", key, key, *options)

    def bad_copy(self, key: str, target: str, wrong: str) -> None:
        good = str(self.database())
        if self.chance(0.5):
            error, db = self.bad_database()
            self.bad(error, "COPY", key, target,
                     *self.rng.choice([["DB", db], ["DB", db, "REPLACE"], ["REPLACE", "DB", db]]))
        else:
            self.bad("syntax error", "COPY", key, target, *self.rng.choice([
                [wrong], ["DB"], ["REPLACE", "DB"], ["REPLACE", "REPLACE"], ["DB", good, "DB"],
                ["DB", good, wrong], ["REPLACE", wrong], [wrong, "REPLACE"], [wrong, "DB", good]]))

    # --- a whole run ------------------------------------------------------------------------

    def fill(self) -> None:
        """A few keys of every type, so the first commands have something to work on."""
        for _ in range(self.rng.randint(3, 6)):
            self.rng.choice([self.strings, self.hashes, self.lists])()

    def run(self, commands: int) -> str:
        if self.kind in ("integers", "expiry") and self.chance(0.3):
            step = MAX - self.rng.randint(0, 30)  # a clock close to its end
            self.send("TICK", str(step))
            if self.clock + step <= MAX:
                self.clock += step
        self.fill()
        groups = {name: getattr(self, "clock_moves" if name == "clock" else name)
                  for name in self.weights}
        for group in self.rng.choices(list(groups), list(self.weights.values()), k=commands):
            if group in ("expiry", "keys_moved", "reads") and not self.live() and self.chance(0.8):
                group = self.rng.choice(["strings", "hashes", "lists"])  # nothing to work on yet
            groups[group]()
        while self.undo and self.chance(0.8):
            self.send("ROLLBACK")
            self.dbs = self.undo.pop()
        if self.kind == "snapshots" and not self.undo:
            self.send("SAVE", "s")
            self.saved["s"] = (self.clock, [dict(self.live(db)) for db in range(16)])
        self.dump()
        return "\n".join(self.lines) + ("\n" if self.chance(0.9) else "")


def generate(rng: random.Random) -> dict:
    """One case: usually one run of 30 to 60 commands plus reads; snapshots take several runs."""
    if rng.random() < 0.01:
        args = rng.choice([["x"], ["--help"], ["-h"], [""], ["--"], ["-"], ["a", "b"]])
        return {"files": {}, "kind": "usage",
                "steps": [{"args": args, "stdin": "SET a 1\nGET a\n"}]}
    kind = rng.choices(list(KINDS), [weight for weight, _ in KINDS.values()])[0]
    files = {"junk.txt": rng.choice(JUNK), "sub/note.txt": "keep\n"}
    builder = Builder(rng, kind, files)
    steps = [{"args": [], "stdin": builder.run(rng.randint(30, 60))}]
    for _ in range(rng.randint(1, 2) if kind == "snapshots" else 0):
        builder.start()
        if rng.random() < 0.4:  # LOAD must drop what the store held
            builder.fill()
        if builder.saved:
            builder.load(rng.choice(list(builder.saved)))
        steps.append({"args": [], "stdin": builder.run(rng.randint(8, 20))})
    return {"files": files, "steps": steps, "kind": kind}


def stderr_key(text: str) -> str:
    """The usage line is fixed up to `error: usage`; otherwise standard error must be empty."""
    if text.startswith("error: usage") and "\n" not in text.removesuffix("\n"):
        return "error: usage"
    return "unexpected output" if text else ""
