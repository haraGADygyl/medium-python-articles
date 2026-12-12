"""Write the sample bad solutions as small, plausible edits of the reference implementations."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

BADS: dict[tuple[str, str], tuple[str, list[tuple[str, str]]]] = {
    ("phase1", "no-overflow-check"): (
        "INCR trusts unbounded integer arithmetic and never checks the 64-bit range of the result.",
        [("""        result = current + delta
        if not INT_MIN <= result <= INT_MAX:
            raise ProtocolError("overflow")
""", """        result = current + delta
""")]),
    ("phase1", "flat-transactions"): (
        "Nested BEGINs share one undo log, so an inner ROLLBACK undoes the outer levels too.",
        [("""        self.undo.append({})
        return ["OK"]""", """        self.undo.append(self.undo[-1] if self.undo else {})
        return ["OK"]""")]),
    ("phase1", "expiry-off-by-one"): (
        "A key is treated as live while its expiry equals the clock.",
        [("if entry.expiry is not None and entry.expiry <= self.clock:",
          "if entry.expiry is not None and entry.expiry < self.clock:")]),
    ("phase1", "lenient-integers"): (
        "Integers are parsed with the language's own number parser, which accepts +5, 007, -0, 1_000 and spaces.",
        [("""    if INTEGER.fullmatch(text) is None:
        raise ProtocolError("not an integer")
    number = int(text)
""", """    try:
        number = int(text)
    except ValueError:
        raise ProtocolError("not an integer") from None
""")]),
    ("phase1", "fnmatch-keys"): (
        "KEYS uses a stock shell-glob matcher: [...] is a character class and backslash is not an escape.",
        [("import json\n", "import fnmatch\nimport json\n"),
         ("""        regex = glob_regex(args[0])
        found = sorted(key for key in list(self.data)
                       if self.get(key) is not None and regex.fullmatch(key))""",
          """        found = sorted(key for key in list(self.data)
                       if self.get(key) is not None and fnmatch.fnmatchcase(key, args[0]))""")]),
    ("phase1", "rollback-relative-ttl"): (
        "The undo log keeps each key's remaining time to live, so ROLLBACK restarts the countdown.",
        [("""            if key not in log:
                log[key] = self.data.get(key)""",
          """            if key not in log:
                before = self.data.get(key)
                log[key] = None if before is None else Entry(
                    before.value, None if before.expiry is None else before.expiry - self.clock)"""),
         ("""                self.data[key] = before  # an expiry now in the past hides it again""",
          """                self.data[key] = Entry(before.value, None if before.expiry is None
                                       else before.expiry + self.clock)""")]),
    ("phase2", "load-drops-ttl"): (
        "Regression: the snapshot loader rewritten for hashes forgets each key's expiry.",
        [("data = {key: Entry(value, expiry) for key, value, expiry in raw[\"keys\"]}",
          "data = {key: Entry(value, None) for key, value, expiry in raw[\"keys\"]}")]),
    ("phase2", "shallow-undo"): (
        "Hash commands change the stored dict in place, so the undo log's copy changes with it.",
        [("""        found = self.get_hash(args[0])
        fields = {} if found is None else dict(found[0])
        added = 0""", """        found = self.get_hash(args[0])
        fields = {} if found is None else found[0]
        added = 0"""),
         ("""        fields = dict(found[0])
        removed = 0""", """        fields = found[0]
        removed = 0"""),
         ("""        found = self.get_hash(args[0])
        fields = {} if found is None else dict(found[0])
        current = fields.get(args[1])""", """        found = self.get_hash(args[0])
        fields = {} if found is None else found[0]
        current = fields.get(args[1])""")]),
    ("phase2", "hdel-keeps-empty"): (
        "HDEL leaves an empty hash behind instead of removing the key.",
        [("self.put(args[0], Entry(fields, found[1]) if fields else None)",
          "self.put(args[0], Entry(fields, found[1]))")]),
    ("phase2", "hincr-no-overflow"): (
        "HINCR adds without the 64-bit range check that INCR has.",
        [("""        result = add(0 if current is None else parse_int(current), delta)
        fields[args[1]] = str(result)""", """        result = (0 if current is None else parse_int(current)) + delta
        fields[args[1]] = str(result)""")]),
    ("phase2", "incr-skips-undo"): (
        "Regression: INCR, reworked to share code with HINCR, writes the store directly and skips the undo log.",
        [("""        self.put(args[0], Entry(str(result), None if found is None else found[1]))
        return [f"(integer) {result}"]""",
          """        self.data[args[0]] = Entry(str(result), None if found is None else found[1])
        return [f"(integer) {result}"]""")]),
    ("phase3", "lpush-order"): (
        "LPUSH inserts all its elements at the head as one block, keeping their order.",
        [("items = [*reversed(args[1:]), *old] if head else [*old, *args[1:]]",
          "items = [*args[1:], *old] if head else [*old, *args[1:]]")]),
    ("phase3", "lrange-negative-start"): (
        "LRANGE resolves a negative start but forgets to clamp it at 0 before slicing.",
        [("    return max(first, 0), min(last, length - 1)",
          "    return first, min(last, length - 1)")]),
    ("phase3", "lpop-keeps-empty"): (
        "Popping the last element leaves an empty list behind instead of removing the key.",
        [("        self.put(key, Entry(items, expiry) if items else None)",
          "        self.put(key, Entry(items, expiry))")]),
    ("phase3", "list-shallow-undo"): (
        "Pushes and LSET change the stored list in place, so the undo log's copy changes too.",
        [("""        old = [] if found is None else found[0]
        items = [*reversed(args[1:]), *old] if head else [*old, *args[1:]]""",
          """        items = [] if found is None else found[0]
        if head:
            items[:0] = reversed(args[1:])
        else:
            items.extend(args[1:])"""),
         ("""        items = list(found[0])
        position = index + len(items) if index < 0 else index
        if not 0 <= position < len(items):
            raise ProtocolError("index out of range")""",
          """        items = found[0]
        position = index + len(items) if index < 0 else index
        if not 0 <= position < len(items):
            raise ProtocolError("index out of range")""")]),
    ("phase3", "load-drops-hash-ttl"): (
        "Regression: the snapshot loader, extended for lists, drops the expiry of hashes.",
        [("data = {key: Entry(value, expiry) for key, value, expiry in raw[\"keys\"]}",
          "data = {key: Entry(value, None if isinstance(value, dict) else expiry)\n"
          "                    for key, value, expiry in raw[\"keys\"]}")]),
    ("phase4", "rollback-ignores-db"): (
        "ROLLBACK puts every logged key back into the selected database, not the one it came from.",
        [("""        for (db, key), before in self.undo.pop().items():
            if before is None:
                self.dbs[db].pop(key, None)
            else:
                self.dbs[db][key] = before  # an expiry now in the past hides it again""",
          """        for (_db, key), before in self.undo.pop().items():
            if before is None:
                self.data.pop(key, None)
            else:
                self.data[key] = before  # an expiry now in the past hides it again""")]),
    ("phase4", "select-rolled-back"): (
        "BEGIN remembers the selected database and ROLLBACK switches back to it.",
        [("""        self.undo: list[UndoLog] = []""",
          """        self.undo: list[UndoLog] = []
        self.selected_at_begin: list[int] = []"""),
         ("""        self.undo.append({})
        return ["OK"]""", """        self.undo.append({})
        self.selected_at_begin.append(self.selected)
        return ["OK"]"""),
         ("""        child = self.undo.pop()
        if self.undo:""", """        child = self.undo.pop()
        self.selected_at_begin.pop()
        if self.undo:"""),
         ("""        for (db, key), before in self.undo.pop().items():""",
          """        self.selected = self.selected_at_begin.pop()
        for (db, key), before in self.undo.pop().items():""")]),
    ("phase4", "move-overwrites"): (
        "MOVE replaces a key that already exists in the target database.",
        [("        if entry is None or self.get(args[0], target) is not None:",
          "        if entry is None:")]),
    ("phase4", "save-selected-db-only"): (
        "SAVE writes only the selected database; the others come back empty after LOAD.",
        [("""                for key in self.live_keys(db)] for db in range(DATABASES)]""",
          """                for key in self.live_keys(db)] if db == self.selected else []
               for db in range(DATABASES)]""")]),
    ("phase4", "exists-distinct"): (
        "Regression: EXISTS, rewritten for databases, counts each distinct key once.",
        [("""        return [f"(integer) {sum(1 for key in args if self.get(key) is not None)}"]""",
          """        return [f"(integer) {sum(1 for key in set(args) if self.get(key) is not None)}"]""")]),
    ("phase5", "set-keeps-ttl-strings-only"): (
        "SET keeps the old expiry only when it replaces a string; replacing a hash or list drops it.",
        [("            expiry = None if old is None else old.expiry",
          "            expiry = old.expiry if old is not None and isinstance(old.value, str) else None")]),
    ("phase5", "plus-everywhere"): (
        "The shared integer parser now accepts a leading +, so stored values like +5 count too.",
        [("def parse_int(text: str, syntax: re.Pattern[str] = INTEGER) -> int:",
          "def parse_int(text: str, syntax: re.Pattern[str] = ARGUMENT) -> int:")]),
    ("phase5", "plus-only-deltas"): (
        "Only the INCR and HINCR deltas accept a leading +; seconds, indexes, counts and databases do not.",
        [("    return parse_int(text, ARGUMENT)\n", "    return parse_int(text)\n"),
         ("        delta = parse_arg(args[1]) if len(args) == 2 else 1\n",
          "        delta = parse_int(args[1], ARGUMENT) if len(args) == 2 else 1\n"),
         ("        delta = parse_arg(args[2])\n", "        delta = parse_int(args[2], ARGUMENT)\n")]),
    ("phase5", "escape-output-only"): (
        "Output escapes control characters, but quoted tokens still reject \\t, \\r and \\xHH.",
        [("""                if escaped in SIMPLE_ESCAPES:
                    chars.append(SIMPLE_ESCAPES[escaped])
                    i += 2
                elif escaped == "x" and i + 3 < end and line[i + 2] in HEX \\
                        and line[i + 3] in HEX:
                    chars.append(chr(int(line[i + 2:i + 4], 16)))
                    i += 4
                else:
                    raise ProtocolError("syntax error")""",
          """                if escaped == "n":
                    chars.append("\\n")
                elif escaped in ('"', "\\\\"):
                    chars.append(escaped)
                else:
                    raise ProtocolError("syntax error")
                i += 2""")]),
    ("phase5", "hex-uppercase"): (
        "Control characters are printed with uppercase hexadecimal digits (\\x1F instead of \\x1f).",
        [("    return ESCAPES.get(char) or f\"\\\\x{ord(char):02x}\"",
          "    return ESCAPES.get(char) or f\"\\\\x{ord(char):02X}\"")]),
    ("phase5", "set-keeps-expired-ttl"): (
        "Regression: SET reads the old entry without the expiry check, so a key replaced after it "
        "expired inherits an expiry in the past and vanishes at once.",
        [("            old = self.get(args[0])  # SET keeps the expiry of the key it replaces",
          "            old = self.data.get(args[0])  # SET keeps the expiry of the key it replaces")]),
    ("phase6", "rename-keeps-target-ttl"): (
        "RENAME writes the target the way SET does, so the target keeps its own old expiry.",
        [("""        self.put(target, entry)  # value and expiry move; whatever the target held is gone""",
          """        old = self.get(target)  # like SET: keep the expiry of the key being replaced
        self.put(target, Entry(entry.value, entry.expiry if old is None else old.expiry))""")]),
    ("phase6", "copy-drops-ttl"): (
        "COPY copies the value but not the expiry.",
        [("        self.put(args[1], entry, target)  # entries are never changed in place, so sharing is safe",
          "        self.put(args[1], Entry(entry.value, None), target)")]),
    ("phase6", "lrem-always-from-head"): (
        "LREM with a negative count removes matches counting from the head instead of the tail.",
        [("        order = range(len(items)) if count >= 0 else range(len(items) - 1, -1, -1)",
          "        order = range(len(items))")]),
    ("phase6", "linsert-missing-key-minus-one"): (
        "LINSERT on a missing key answers -1 (pivot not found) instead of 0.",
        [("""        found = self.get_list(args[0])
        if found is None:
            return ["(integer) 0"]
        items = found[0]
        if args[2] not in items:""", """        found = self.get_list(args[0])
        if found is None:
            return ["(integer) -1"]
        items = found[0]
        if args[2] not in items:""")]),
    ("phase6", "pops-leave-empty-list"): (
        "Regression: emptiness handling moved out of the shared list writer into LTRIM and LREM, "
        "so LPOP and RPOP now leave an empty list behind.",
        [("""        self.put(key, Entry(items, expiry) if items else None)""",
          """        self.put(key, Entry(items, expiry))"""),
         ("""            if len(kept) != len(items):
                self.put_list(args[0], kept, found[1])""",
          """            if not kept:
                self.put(args[0], None)
            elif len(kept) != len(items):
                self.put_list(args[0], kept, found[1])"""),
         ("""        if drop:
            self.put_list(args[0], [item for position, item in enumerate(items)
                                    if position not in drop], found[1])""",
          """        rest = [item for position, item in enumerate(items) if position not in drop]
        if drop:
            self.put(args[0], Entry(rest, found[1]) if rest else None)""")]),
}

for (phase, name), (why, edits) in BADS.items():
    text = (ROOT / "reference" / phase / "main.py").read_text()
    for old, new in edits:
        assert text.count(old) == 1, (phase, name, old[:60])
        text = text.replace(old, new)
    first, rest = text.split("\n", 1)
    why = why.replace("\\", "\\\\")  # the docstring is not raw
    text = f'"""stash, sample bad solution ({phase}/{name}): {why}"""\n' + rest
    out = ROOT / "bad" / phase / name / "main.py"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text)
    print("wrote", out.relative_to(ROOT))
