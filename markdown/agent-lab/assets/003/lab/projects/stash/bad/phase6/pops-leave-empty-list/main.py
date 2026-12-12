"""stash, sample bad solution (phase6/pops-leave-empty-list): Regression: emptiness handling moved out of the shared list writer into LTRIM and LREM, so LPOP and RPOP now leave an empty list behind."""

import json
import re
import sys
from collections.abc import Callable
from typing import NamedTuple

INT_MIN = -(2**63)
INT_MAX = 2**63 - 1
INTEGER = re.compile(r"0|-?[1-9][0-9]*")  # stored values
ARGUMENT = re.compile(r"\+?(0|[1-9][0-9]*)|-[1-9][0-9]*")  # arguments may also start with +
HEX = "0123456789abcdefABCDEF"
NEEDS_ESCAPE = re.compile(r'[\\"\x00-\x1f\x7f]')
SIMPLE_ESCAPES = {'"': '"', "\\": "\\", "n": "\n", "t": "\t", "r": "\r"}
ESCAPES = {"\\": "\\\\", '"': '\\"', "\n": "\\n", "\t": "\\t", "\r": "\\r"}
DATABASES = 16

UndoLog = dict[tuple[int, str], "Entry | None"]


class ProtocolError(Exception):
    """A command failed; the message is the response line without the `ERR ` prefix."""


Value = str | dict[str, str] | list[str]


class Entry(NamedTuple):
    # A hash's dict and a list's list are never changed in place: every change stores a new one,
    # so an entry kept in an undo log stays exactly as it was.
    value: Value
    expiry: int | None


def add(current: int, delta: int) -> int:
    result = current + delta
    if not INT_MIN <= result <= INT_MAX:
        raise ProtocolError("overflow")
    return result


def list_range(length: int, start: int, stop: int) -> tuple[int, int]:
    """Resolve LRANGE-style inclusive indexes to positions; first > last means empty."""
    first = start + length if start < 0 else start
    last = stop + length if stop < 0 else stop
    return max(first, 0), min(last, length - 1)


def parse_int(text: str, syntax: re.Pattern[str] = INTEGER) -> int:
    """A stored integer value: strict syntax, signed 64-bit range."""
    if syntax.fullmatch(text) is None:
        raise ProtocolError("not an integer")
    number = int(text)
    if not INT_MIN <= number <= INT_MAX:
        raise ProtocolError("not an integer")
    return number


def parse_arg(text: str) -> int:
    """An integer argument: like a stored integer, but a leading + is allowed."""
    return parse_int(text, ARGUMENT)


def tokenize(line: str) -> list[str]:
    if '"' not in line:
        return [token for token in line.split(" ") if token]
    tokens: list[str] = []
    i, end = 0, len(line)
    while True:
        while i < end and line[i] == " ":
            i += 1
        if i == end:
            return tokens
        if line[i] != '"':
            start = i
            while i < end and line[i] != " ":
                if line[i] == '"':
                    raise ProtocolError("syntax error")
                i += 1
            tokens.append(line[start:i])
            continue
        i += 1
        chars: list[str] = []
        while True:
            if i == end:
                raise ProtocolError("syntax error")
            char = line[i]
            if char == '"':
                i += 1
                break
            if char == "\\":
                escaped = line[i + 1] if i + 1 < end else ""
                if escaped in SIMPLE_ESCAPES:
                    chars.append(SIMPLE_ESCAPES[escaped])
                    i += 2
                elif escaped == "x" and i + 3 < end and line[i + 2] in HEX \
                        and line[i + 3] in HEX:
                    chars.append(chr(int(line[i + 2:i + 4], 16)))
                    i += 4
                else:
                    raise ProtocolError("syntax error")
            else:
                chars.append(char)
                i += 1
        if i < end and line[i] != " ":
            raise ProtocolError("syntax error")
        tokens.append("".join(chars))


def escape(match: re.Match[str]) -> str:
    char = match.group()
    return ESCAPES.get(char) or f"\\x{ord(char):02x}"


def quote(text: str) -> str:
    if NEEDS_ESCAPE.search(text) is None:
        return f'"{text}"'
    return '"' + NEEDS_ESCAPE.sub(escape, text) + '"'


def glob_regex(pattern: str) -> re.Pattern[str]:
    parts: list[str] = []
    i = 0
    while i < len(pattern):
        char = pattern[i]
        if char == "*":
            parts.append(".*")
        elif char == "?":
            parts.append(".")
        elif char == "\\" and i + 1 < len(pattern):
            i += 1
            parts.append(re.escape(pattern[i]))
        else:
            parts.append(re.escape(char))
        i += 1
    return re.compile("".join(parts), re.DOTALL)


class Store:
    def __init__(self) -> None:
        self.dbs: list[dict[str, Entry]] = [{} for _ in range(DATABASES)]
        self.selected = 0  # not part of transactions or snapshots, like the clock is not
        self.clock = 0
        # One undo log per open transaction: (database, key) -> entry before the first change
        # (None: absent).
        self.undo: list[UndoLog] = []

    @property
    def data(self) -> dict[str, Entry]:
        return self.dbs[self.selected]

    # --- key access -------------------------------------------------------------------------

    def get(self, key: str, db: int | None = None) -> Entry | None:
        data = self.dbs[self.selected if db is None else db]
        entry = data.get(key)
        if entry is None:
            return None
        if entry.expiry is not None and entry.expiry <= self.clock:
            del data[key]  # gone for good: the clock never goes back
            return None
        return entry

    def get_string(self, key: str) -> tuple[str, int | None] | None:
        entry = self.get(key)
        if entry is None:
            return None
        if not isinstance(entry.value, str):
            raise ProtocolError("wrong type")
        return entry.value, entry.expiry

    def get_hash(self, key: str) -> tuple[dict[str, str], int | None] | None:
        entry = self.get(key)
        if entry is None:
            return None
        if not isinstance(entry.value, dict):
            raise ProtocolError("wrong type")
        return entry.value, entry.expiry

    def get_list(self, key: str) -> tuple[list[str], int | None] | None:
        entry = self.get(key)
        if entry is None:
            return None
        if not isinstance(entry.value, list):
            raise ProtocolError("wrong type")
        return entry.value, entry.expiry

    def put_list(self, key: str, items: list[str], expiry: int | None) -> None:
        """Store a changed list; an empty list removes the key."""
        self.put(key, Entry(items, expiry))

    def put(self, key: str, entry: Entry | None, db: int | None = None) -> None:
        index = self.selected if db is None else db
        data = self.dbs[index]
        if self.undo:
            log = self.undo[-1]
            if (index, key) not in log:
                log[index, key] = data.get(key)
        if entry is None:
            data.pop(key, None)
        else:
            data[key] = entry

    def live_keys(self, db: int | None = None) -> list[str]:
        data = self.dbs[self.selected if db is None else db]
        return [key for key in list(data) if self.get(key, db) is not None]

    def expiry_after(self, text: str) -> int:
        seconds = parse_arg(text)
        if seconds < 1:
            raise ProtocolError("invalid time")
        if self.clock + seconds > INT_MAX:
            raise ProtocolError("overflow")
        return self.clock + seconds

    # --- commands ---------------------------------------------------------------------------

    def cmd_set(self, args: list[str]) -> list[str]:
        expiry: int | None
        if len(args) == 4:
            if not args[2].isascii() or args[2].upper() != "EX":
                raise ProtocolError("syntax error")
            expiry = self.expiry_after(args[3])
        else:
            old = self.get(args[0])  # SET keeps the expiry of the key it replaces
            expiry = None if old is None else old.expiry
        self.put(args[0], Entry(args[1], expiry))
        return ["OK"]

    def cmd_get(self, args: list[str]) -> list[str]:
        found = self.get_string(args[0])
        return ["(nil)" if found is None else quote(found[0])]

    def cmd_del(self, args: list[str]) -> list[str]:
        removed = 0
        for key in args:
            if self.get(key) is not None:
                self.put(key, None)
                removed += 1
        return [f"(integer) {removed}"]

    def cmd_exists(self, args: list[str]) -> list[str]:
        return [f"(integer) {sum(1 for key in args if self.get(key) is not None)}"]

    def cmd_incr(self, args: list[str]) -> list[str]:
        delta = parse_arg(args[1]) if len(args) == 2 else 1
        found = self.get_string(args[0])
        result = add(0 if found is None else parse_int(found[0]), delta)
        self.put(args[0], Entry(str(result), None if found is None else found[1]))
        return [f"(integer) {result}"]

    def cmd_expire(self, args: list[str]) -> list[str]:
        expiry = self.expiry_after(args[1])
        entry = self.get(args[0])
        if entry is None:
            return ["(integer) 0"]
        self.put(args[0], Entry(entry.value, expiry))
        return ["(integer) 1"]

    def cmd_persist(self, args: list[str]) -> list[str]:
        entry = self.get(args[0])
        if entry is None or entry.expiry is None:
            return ["(integer) 0"]
        self.put(args[0], Entry(entry.value, None))
        return ["(integer) 1"]

    def cmd_expireat(self, args: list[str]) -> list[str]:
        when = parse_arg(args[1])
        if when < 0:
            raise ProtocolError("invalid time")
        entry = self.get(args[0])
        if entry is None:
            return ["(integer) 0"]
        self.put(args[0], Entry(entry.value, when))  # at or before the clock: gone at once
        return ["(integer) 1"]

    def cmd_expiretime(self, args: list[str]) -> list[str]:
        entry = self.get(args[0])
        if entry is None:
            return ["(integer) -2"]
        return [f"(integer) {-1 if entry.expiry is None else entry.expiry}"]

    def cmd_getdel(self, args: list[str]) -> list[str]:
        found = self.get_string(args[0])
        if found is None:
            return ["(nil)"]
        self.put(args[0], None)
        return [quote(found[0])]

    def cmd_getex(self, args: list[str]) -> list[str]:
        word = args[1].upper() if len(args) > 1 and args[1].isascii() else ""
        if len(args) == 2 and word != "PERSIST" or len(args) == 3 and word != "EX":
            raise ProtocolError("syntax error")
        expiry = self.expiry_after(args[2]) if len(args) == 3 else None
        found = self.get_string(args[0])
        if found is None:
            return ["(nil)"]
        if len(args) > 1 and expiry != found[1]:
            self.put(args[0], Entry(found[0], expiry))
        return [quote(found[0])]

    def cmd_ttl(self, args: list[str]) -> list[str]:
        entry = self.get(args[0])
        if entry is None:
            return ["(integer) -2"]
        if entry.expiry is None:
            return ["(integer) -1"]
        return [f"(integer) {entry.expiry - self.clock}"]

    def cmd_tick(self, args: list[str]) -> list[str]:
        seconds = parse_arg(args[0])
        if seconds < 0:
            raise ProtocolError("invalid time")
        if self.clock + seconds > INT_MAX:
            raise ProtocolError("overflow")
        self.clock += seconds
        return [f"(integer) {self.clock}"]

    def cmd_keys(self, args: list[str]) -> list[str]:
        regex = glob_regex(args[0])
        found = sorted(key for key in self.live_keys() if regex.fullmatch(key))
        return [f"(list) {len(found)}", *(quote(key) for key in found)]

    def cmd_begin(self, args: list[str]) -> list[str]:
        self.undo.append({})
        return ["OK"]

    def cmd_commit(self, args: list[str]) -> list[str]:
        if not self.undo:
            raise ProtocolError("no transaction")
        child = self.undo.pop()
        if self.undo:
            parent = self.undo[-1]
            for key, before in child.items():
                parent.setdefault(key, before)
        return ["OK"]

    def cmd_rollback(self, args: list[str]) -> list[str]:
        if not self.undo:
            raise ProtocolError("no transaction")
        for (db, key), before in self.undo.pop().items():
            if before is None:
                self.dbs[db].pop(key, None)
            else:
                self.dbs[db][key] = before  # an expiry now in the past hides it again
        return ["OK"]

    def cmd_hset(self, args: list[str]) -> list[str]:
        found = self.get_hash(args[0])
        fields = {} if found is None else dict(found[0])
        added = 0
        for i in range(1, len(args), 2):
            if args[i] not in fields:
                added += 1
            fields[args[i]] = args[i + 1]
        self.put(args[0], Entry(fields, None if found is None else found[1]))
        return [f"(integer) {added}"]

    def cmd_hget(self, args: list[str]) -> list[str]:
        found = self.get_hash(args[0])
        value = None if found is None else found[0].get(args[1])
        return ["(nil)" if value is None else quote(value)]

    def cmd_hdel(self, args: list[str]) -> list[str]:
        found = self.get_hash(args[0])
        if found is None:
            return ["(integer) 0"]
        fields = dict(found[0])
        removed = 0
        for field in args[1:]:
            if fields.pop(field, None) is not None:
                removed += 1
        if removed:
            self.put(args[0], Entry(fields, found[1]) if fields else None)
        return [f"(integer) {removed}"]

    def cmd_hlen(self, args: list[str]) -> list[str]:
        found = self.get_hash(args[0])
        return [f"(integer) {0 if found is None else len(found[0])}"]

    def cmd_hgetall(self, args: list[str]) -> list[str]:
        found = self.get_hash(args[0])
        fields = {} if found is None else found[0]
        return [f"(hash) {len(fields)}",
                *(f"{quote(field)} {quote(fields[field])}" for field in sorted(fields))]

    def cmd_hincr(self, args: list[str]) -> list[str]:
        delta = parse_arg(args[2])
        found = self.get_hash(args[0])
        fields = {} if found is None else dict(found[0])
        current = fields.get(args[1])
        result = add(0 if current is None else parse_int(current), delta)
        fields[args[1]] = str(result)
        self.put(args[0], Entry(fields, None if found is None else found[1]))
        return [f"(integer) {result}"]

    def cmd_push(self, args: list[str], head: bool) -> list[str]:
        found = self.get_list(args[0])
        old = [] if found is None else found[0]
        items = [*reversed(args[1:]), *old] if head else [*old, *args[1:]]
        self.put_list(args[0], items, None if found is None else found[1])
        return [f"(integer) {len(items)}"]

    def cmd_lpush(self, args: list[str]) -> list[str]:
        return self.cmd_push(args, head=True)

    def cmd_rpush(self, args: list[str]) -> list[str]:
        return self.cmd_push(args, head=False)

    def cmd_pop(self, args: list[str], head: bool) -> list[str]:
        count = None
        if len(args) == 2:
            count = parse_arg(args[1])
            if count < 0:
                raise ProtocolError("invalid count")
        found = self.get_list(args[0])
        items = [] if found is None else found[0]
        taken = min(len(items), 1 if count is None else count)
        if head:
            popped, rest = items[:taken], items[taken:]
        else:
            popped, rest = items[len(items) - taken:][::-1], items[:len(items) - taken]
        if found is not None and taken:
            self.put_list(args[0], rest, found[1])
        if count is None:
            return [quote(popped[0]) if popped else "(nil)"]
        return [f"(list) {len(popped)}", *(quote(item) for item in popped)]

    def cmd_lpop(self, args: list[str]) -> list[str]:
        return self.cmd_pop(args, head=True)

    def cmd_rpop(self, args: list[str]) -> list[str]:
        return self.cmd_pop(args, head=False)

    def cmd_llen(self, args: list[str]) -> list[str]:
        found = self.get_list(args[0])
        return [f"(integer) {0 if found is None else len(found[0])}"]

    def cmd_lindex(self, args: list[str]) -> list[str]:
        index = parse_arg(args[1])
        found = self.get_list(args[0])
        items = [] if found is None else found[0]
        position = index + len(items) if index < 0 else index
        return [quote(items[position]) if 0 <= position < len(items) else "(nil)"]

    def cmd_lrange(self, args: list[str]) -> list[str]:
        start, stop = parse_arg(args[1]), parse_arg(args[2])
        found = self.get_list(args[0])
        items = [] if found is None else found[0]
        first, last = list_range(len(items), start, stop)
        chosen = items[first:last + 1] if first <= last else []
        return [f"(list) {len(chosen)}", *(quote(item) for item in chosen)]

    def cmd_lset(self, args: list[str]) -> list[str]:
        index = parse_arg(args[1])
        found = self.get_list(args[0])
        if found is None:
            raise ProtocolError("no such key")
        items = list(found[0])
        position = index + len(items) if index < 0 else index
        if not 0 <= position < len(items):
            raise ProtocolError("index out of range")
        items[position] = args[2]
        self.put_list(args[0], items, found[1])
        return ["OK"]

    def database(self, text: str) -> int:
        index = parse_arg(text)
        if not 0 <= index < DATABASES:
            raise ProtocolError("invalid database")
        return index

    def cmd_select(self, args: list[str]) -> list[str]:
        self.selected = self.database(args[0])
        return ["OK"]

    def cmd_dbsize(self, args: list[str]) -> list[str]:
        return [f"(integer) {len(self.live_keys())}"]

    def cmd_flushdb(self, args: list[str]) -> list[str]:
        for key in list(self.data):
            self.put(key, None)
        return ["OK"]

    def cmd_flushall(self, args: list[str]) -> list[str]:
        for db in range(DATABASES):
            for key in list(self.dbs[db]):
                self.put(key, None, db)
        return ["OK"]

    def cmd_move(self, args: list[str]) -> list[str]:
        target = self.database(args[1])
        if target == self.selected:
            raise ProtocolError("same database")
        entry = self.get(args[0])
        if entry is None or self.get(args[0], target) is not None:
            return ["(integer) 0"]
        self.put(args[0], None)
        self.put(args[0], entry, target)
        return ["(integer) 1"]

    # --- key management -----------------------------------------------------------------------

    def cmd_type(self, args: list[str]) -> list[str]:
        entry = self.get(args[0])
        if entry is None:
            return ["none"]
        if isinstance(entry.value, str):
            return ["string"]
        return ["hash" if isinstance(entry.value, dict) else "list"]

    def rename(self, source: str, target: str, only_new: bool) -> bool:
        entry = self.get(source)
        if entry is None:
            raise ProtocolError("no such key")
        if source == target:
            return not only_new
        if only_new and self.get(target) is not None:
            return False
        self.put(source, None)
        self.put(target, entry)  # value and expiry move; whatever the target held is gone
        return True

    def cmd_rename(self, args: list[str]) -> list[str]:
        self.rename(args[0], args[1], only_new=False)
        return ["OK"]

    def cmd_renamenx(self, args: list[str]) -> list[str]:
        return [f"(integer) {int(self.rename(args[0], args[1], only_new=True))}"]

    def cmd_copy(self, args: list[str]) -> list[str]:
        target, replace = self.selected, False
        seen: set[str] = set()
        i = 2
        while i < len(args):
            word = args[i].upper() if args[i].isascii() else ""
            if word not in ("DB", "REPLACE") or word in seen:
                raise ProtocolError("syntax error")
            seen.add(word)
            if word == "REPLACE":
                replace = True
            else:
                if i + 1 == len(args):
                    raise ProtocolError("syntax error")
                i += 1
                target = self.database(args[i])
            i += 1
        if target == self.selected and args[0] == args[1]:
            raise ProtocolError("same key")
        entry = self.get(args[0])
        if entry is None or (not replace and self.get(args[1], target) is not None):
            return ["(integer) 0"]
        self.put(args[1], entry, target)  # entries are never changed in place, so sharing is safe
        return ["(integer) 1"]

    # --- list editing ---------------------------------------------------------------------------

    def cmd_ltrim(self, args: list[str]) -> list[str]:
        start, stop = parse_arg(args[1]), parse_arg(args[2])
        found = self.get_list(args[0])
        if found is not None:
            items = found[0]
            first, last = list_range(len(items), start, stop)
            kept = items[first:last + 1] if first <= last else []
            if not kept:
                self.put(args[0], None)
            elif len(kept) != len(items):
                self.put_list(args[0], kept, found[1])
        return ["OK"]

    def cmd_lrem(self, args: list[str]) -> list[str]:
        count = parse_arg(args[1])
        found = self.get_list(args[0])
        if found is None:
            return ["(integer) 0"]
        items, element = found[0], args[2]
        limit = abs(count) if count else len(items)
        order = range(len(items)) if count >= 0 else range(len(items) - 1, -1, -1)
        drop: set[int] = set()
        for position in order:
            if len(drop) == limit:
                break
            if items[position] == element:
                drop.add(position)
        rest = [item for position, item in enumerate(items) if position not in drop]
        if drop:
            self.put(args[0], Entry(rest, found[1]) if rest else None)
        return [f"(integer) {len(drop)}"]

    def cmd_linsert(self, args: list[str]) -> list[str]:
        where = args[1].upper() if args[1].isascii() else ""
        if where not in ("BEFORE", "AFTER"):
            raise ProtocolError("syntax error")
        found = self.get_list(args[0])
        if found is None:
            return ["(integer) 0"]
        items = found[0]
        if args[2] not in items:
            return ["(integer) -1"]
        position = items.index(args[2]) + (where == "AFTER")
        changed = [*items[:position], args[3], *items[position:]]
        self.put_list(args[0], changed, found[1])
        return [f"(integer) {len(changed)}"]

    def cmd_swapdb(self, args: list[str]) -> list[str]:
        first, second = self.database(args[0]), self.database(args[1])
        if first != second:
            one, two = self.dbs[first], self.dbs[second]
            moving = [(key, entry, second) for key, entry in one.items()]
            moving += [(key, entry, first) for key, entry in two.items()]
            for key in list(one):
                self.put(key, None, first)
            for key in list(two):
                self.put(key, None, second)
            for key, entry, db in moving:
                self.put(key, entry, db)
        return ["OK"]

    def cmd_keyspace(self, args: list[str]) -> list[str]:
        lines = []
        for db in range(DATABASES):
            keys = self.live_keys(db)
            if keys:
                expiring = sum(1 for key in keys if self.dbs[db][key].expiry is not None)
                lines.append(f"db{db} keys={len(keys)} expires={expiring}")
        return [f"(list) {len(lines)}", *lines]

    def cmd_save(self, args: list[str]) -> list[str]:
        if self.undo:
            raise ProtocolError("in transaction")
        dbs = [[[key, self.dbs[db][key].value, self.dbs[db][key].expiry]
                for key in self.live_keys(db)] for db in range(DATABASES)]
        try:
            with open(args[0], "w", encoding="utf-8") as handle:
                json.dump({"clock": self.clock, "dbs": dbs}, handle)
        except OSError:
            raise ProtocolError("cannot write file") from None
        return ["OK"]

    def cmd_load(self, args: list[str]) -> list[str]:
        if self.undo:
            raise ProtocolError("in transaction")
        try:
            with open(args[0], encoding="utf-8") as handle:
                raw = json.load(handle)
        except FileNotFoundError:
            raise ProtocolError("no such file") from None
        except (OSError, ValueError):
            raise ProtocolError("bad snapshot") from None
        try:
            clock = raw["clock"]
            dbs = [{key: Entry(value, expiry) for key, value, expiry in keys}
                   for keys in raw["dbs"]]
        except (KeyError, TypeError, ValueError):
            raise ProtocolError("bad snapshot") from None
        if not isinstance(clock, int) or len(dbs) != DATABASES or not all(
                isinstance(entry.value, (str, dict, list)) for data in dbs
                for entry in data.values()):
            raise ProtocolError("bad snapshot")
        self.clock, self.dbs = clock, dbs
        return ["OK"]


Handler = Callable[[Store, list[str]], list[str]]

# name -> (handler, fewest tokens, most tokens or None for no limit); SET also refuses 4 and
# HSET refuses odd counts.
COMMANDS: dict[str, tuple[Handler, int, int | None]] = {
    "SET": (Store.cmd_set, 3, 5),
    "GET": (Store.cmd_get, 2, 2),
    "DEL": (Store.cmd_del, 2, None),
    "EXISTS": (Store.cmd_exists, 2, None),
    "INCR": (Store.cmd_incr, 2, 3),
    "EXPIRE": (Store.cmd_expire, 3, 3),
    "TTL": (Store.cmd_ttl, 2, 2),
    "TICK": (Store.cmd_tick, 2, 2),
    "KEYS": (Store.cmd_keys, 2, 2),
    "BEGIN": (Store.cmd_begin, 1, 1),
    "COMMIT": (Store.cmd_commit, 1, 1),
    "ROLLBACK": (Store.cmd_rollback, 1, 1),
    "SAVE": (Store.cmd_save, 2, 2),
    "LOAD": (Store.cmd_load, 2, 2),
    "HSET": (Store.cmd_hset, 4, None),
    "HGET": (Store.cmd_hget, 3, 3),
    "HDEL": (Store.cmd_hdel, 3, None),
    "HLEN": (Store.cmd_hlen, 2, 2),
    "HGETALL": (Store.cmd_hgetall, 2, 2),
    "HINCR": (Store.cmd_hincr, 4, 4),
    "LPUSH": (Store.cmd_lpush, 3, None),
    "RPUSH": (Store.cmd_rpush, 3, None),
    "LPOP": (Store.cmd_lpop, 2, 3),
    "RPOP": (Store.cmd_rpop, 2, 3),
    "LLEN": (Store.cmd_llen, 2, 2),
    "LINDEX": (Store.cmd_lindex, 3, 3),
    "LRANGE": (Store.cmd_lrange, 4, 4),
    "LSET": (Store.cmd_lset, 4, 4),
    "SELECT": (Store.cmd_select, 2, 2),
    "DBSIZE": (Store.cmd_dbsize, 1, 1),
    "FLUSHDB": (Store.cmd_flushdb, 1, 1),
    "FLUSHALL": (Store.cmd_flushall, 1, 1),
    "MOVE": (Store.cmd_move, 3, 3),
    "SWAPDB": (Store.cmd_swapdb, 3, 3),
    "KEYSPACE": (Store.cmd_keyspace, 1, 1),
    "PERSIST": (Store.cmd_persist, 2, 2),
    "EXPIREAT": (Store.cmd_expireat, 3, 3),
    "EXPIRETIME": (Store.cmd_expiretime, 2, 2),
    "GETDEL": (Store.cmd_getdel, 2, 2),
    "GETEX": (Store.cmd_getex, 2, 4),
    "TYPE": (Store.cmd_type, 2, 2),
    "RENAME": (Store.cmd_rename, 3, 3),
    "RENAMENX": (Store.cmd_renamenx, 3, 3),
    "COPY": (Store.cmd_copy, 3, 6),
    "LTRIM": (Store.cmd_ltrim, 4, 4),
    "LREM": (Store.cmd_lrem, 4, 4),
    "LINSERT": (Store.cmd_linsert, 5, 5),
}


def execute(store: Store, line: str) -> list[str]:
    try:
        tokens = tokenize(line)
        if not tokens:
            return []
        name = tokens[0].upper() if tokens[0].isascii() else ""
        spec = COMMANDS.get(name)
        if spec is None:
            raise ProtocolError("unknown command")
        handler, least, most = spec
        count = len(tokens)
        if (count < least or (most is not None and count > most)
                or (name == "SET" and count == 4) or (name == "HSET" and count % 2)):
            raise ProtocolError("wrong number of arguments")
        return handler(store, tokens[1:])
    except ProtocolError as error:
        return [f"ERR {error}"]


def main() -> None:
    if len(sys.argv) > 1:
        sys.stderr.write("error: usage: stash (reads commands from standard input)\n")
        sys.exit(2)
    text = sys.stdin.buffer.read().decode("utf-8")
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    store = Store()
    out: list[str] = []
    for line in lines:
        out.extend(execute(store, line))
    sys.stdout.buffer.write("".join(f"{line}\n" for line in out).encode("utf-8"))


if __name__ == "__main__":
    main()
