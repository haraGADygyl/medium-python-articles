"""stash, sample bad solution (phase2/incr-skips-undo): Regression: INCR, reworked to share code with HINCR, writes the store directly and skips the undo log."""

import json
import re
import sys
from collections.abc import Callable
from typing import NamedTuple

INT_MIN = -(2**63)
INT_MAX = 2**63 - 1
INTEGER = re.compile(r"0|-?[1-9][0-9]*")


class ProtocolError(Exception):
    """A command failed; the message is the response line without the `ERR ` prefix."""


Value = str | dict[str, str]


class Entry(NamedTuple):
    # A hash's dict is never changed in place: every change stores a new dict, so an entry kept
    # in an undo log stays exactly as it was.
    value: Value
    expiry: int | None


def add(current: int, delta: int) -> int:
    result = current + delta
    if not INT_MIN <= result <= INT_MAX:
        raise ProtocolError("overflow")
    return result


def parse_int(text: str) -> int:
    if INTEGER.fullmatch(text) is None:
        raise ProtocolError("not an integer")
    number = int(text)
    if not INT_MIN <= number <= INT_MAX:
        raise ProtocolError("not an integer")
    return number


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
                if escaped == "n":
                    chars.append("\n")
                elif escaped in ('"', "\\"):
                    chars.append(escaped)
                else:
                    raise ProtocolError("syntax error")
                i += 2
            else:
                chars.append(char)
                i += 1
        if i < end and line[i] != " ":
            raise ProtocolError("syntax error")
        tokens.append("".join(chars))


def quote(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'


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
        self.data: dict[str, Entry] = {}
        self.clock = 0
        # One undo log per open transaction: key -> entry before the first change (None: absent).
        self.undo: list[dict[str, Entry | None]] = []

    # --- key access -------------------------------------------------------------------------

    def get(self, key: str) -> Entry | None:
        entry = self.data.get(key)
        if entry is None:
            return None
        if entry.expiry is not None and entry.expiry <= self.clock:
            del self.data[key]  # gone for good: the clock never goes back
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
        if isinstance(entry.value, str):
            raise ProtocolError("wrong type")
        return entry.value, entry.expiry

    def put(self, key: str, entry: Entry | None) -> None:
        if self.undo:
            log = self.undo[-1]
            if key not in log:
                log[key] = self.data.get(key)
        if entry is None:
            self.data.pop(key, None)
        else:
            self.data[key] = entry

    def expiry_after(self, text: str) -> int:
        seconds = parse_int(text)
        if seconds < 1:
            raise ProtocolError("invalid time")
        if self.clock + seconds > INT_MAX:
            raise ProtocolError("overflow")
        return self.clock + seconds

    # --- commands ---------------------------------------------------------------------------

    def cmd_set(self, args: list[str]) -> list[str]:
        expiry = None
        if len(args) == 4:
            if not args[2].isascii() or args[2].upper() != "EX":
                raise ProtocolError("syntax error")
            expiry = self.expiry_after(args[3])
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
        delta = parse_int(args[1]) if len(args) == 2 else 1
        found = self.get_string(args[0])
        result = add(0 if found is None else parse_int(found[0]), delta)
        self.data[args[0]] = Entry(str(result), None if found is None else found[1])
        return [f"(integer) {result}"]

    def cmd_expire(self, args: list[str]) -> list[str]:
        expiry = self.expiry_after(args[1])
        entry = self.get(args[0])
        if entry is None:
            return ["(integer) 0"]
        self.put(args[0], Entry(entry.value, expiry))
        return ["(integer) 1"]

    def cmd_ttl(self, args: list[str]) -> list[str]:
        entry = self.get(args[0])
        if entry is None:
            return ["(integer) -2"]
        if entry.expiry is None:
            return ["(integer) -1"]
        return [f"(integer) {entry.expiry - self.clock}"]

    def cmd_tick(self, args: list[str]) -> list[str]:
        seconds = parse_int(args[0])
        if seconds < 0:
            raise ProtocolError("invalid time")
        if self.clock + seconds > INT_MAX:
            raise ProtocolError("overflow")
        self.clock += seconds
        return [f"(integer) {self.clock}"]

    def cmd_keys(self, args: list[str]) -> list[str]:
        regex = glob_regex(args[0])
        found = sorted(key for key in list(self.data)
                       if self.get(key) is not None and regex.fullmatch(key))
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
        for key, before in self.undo.pop().items():
            if before is None:
                self.data.pop(key, None)
            else:
                self.data[key] = before  # an expiry now in the past hides it again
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
        delta = parse_int(args[2])
        found = self.get_hash(args[0])
        fields = {} if found is None else dict(found[0])
        current = fields.get(args[1])
        result = add(0 if current is None else parse_int(current), delta)
        fields[args[1]] = str(result)
        self.put(args[0], Entry(fields, None if found is None else found[1]))
        return [f"(integer) {result}"]

    def cmd_save(self, args: list[str]) -> list[str]:
        if self.undo:
            raise ProtocolError("in transaction")
        live = [[key, entry.value, entry.expiry] for key, entry in list(self.data.items())
                if self.get(key) is not None]
        try:
            with open(args[0], "w", encoding="utf-8") as handle:
                json.dump({"clock": self.clock, "keys": live}, handle)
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
            data = {key: Entry(value, expiry) for key, value, expiry in raw["keys"]}
        except (KeyError, TypeError, ValueError):
            raise ProtocolError("bad snapshot") from None
        if not isinstance(clock, int) or not all(
                isinstance(entry.value, (str, dict)) for entry in data.values()):
            raise ProtocolError("bad snapshot")
        self.clock, self.data = clock, data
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
