"""Write the sample bad solutions for phases 3-6, each a small plausible edit of the reference
of its phase.

    python3 tools/bads.py
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

BADS: dict[int, dict[str, list[tuple[str, str]]]] = {
    3: {
        # repeated --where filters treated as "any of" instead of "all of"
        "where-any-instead-of-all": [
            ("if not all(f.passes(meta) for f in wheres):",
             "if not any(f.passes(meta) for f in wheres):"),
        ],
        # the shared option parser takes unknown options for ACCOUNT (a phase-1 regression)
        "regression-unknown-option-is-account": [
            ("        if arg.startswith(\"-\") and arg not in OPTIONS[name]:\n"
             "            raise UsageError(f\"unknown option {arg!r}\")\n", ""),
        ],
        # meta sorts values case-insensitively
        "meta-sorted-ignoring-case": [
            ("for value in sorted(counts)]", "for value in sorted(counts, key=str.lower)]"),
        ],
        # a repeated key on a posting silently overwrites the first value
        "duplicate-posting-key-allowed": [
            ("        if key in owner:\n",
             "        if key in owner and owner is txn.meta:\n"),
        ],
        # keys accept uppercase letters
        "uppercase-keys-accepted": [
            ("return text != \"\" and text[0] in KEY_START and all(c in SEGMENT_CHARS for c in text)",
             "return text != \"\" and text[0].lower() in KEY_START and "
             "all(c.lower() in SEGMENT_CHARS for c in text)"),
        ],
    },
    4: {
        # an included file is shown by the path written in the include line
        "path-as-written": [
            ("shown = posixpath.normpath(posixpath.join(posixpath.dirname(self.source.shown or \"\"),\n"
             "                                                  path))",
             "shown = posixpath.normpath(path)"),
        ],
        # cycles detected by comparing shown paths, not files on disk
        "cycle-by-path-text": [
            ("        self.chain.append(os.path.realpath(source.disk))",
             "        self.chain.append(source.shown or os.path.basename(source.disk))"),
            ("        if os.path.realpath(disk) in self.chain:",
             "        if posixpath.normpath(posixpath.join(posixpath.dirname(self.source.shown or \"\"),"
             " path)) in self.chain:"),
        ],
        # include lines and the end of an included file do not end the open transaction
        "transaction-spans-files": [
            ("                self.finish()\n                if line == \"currency\"",
             "                if not (line == \"include\" or line.startswith(\"include \")):\n"
             "                    self.finish()\n                if line == \"currency\""),
            ("                    self.header(line, number)\n            self.finish()",
             "                    self.header(line, number)\n"
             "            if source.shown is None:\n                self.finish()"),
        ],
        # every include path is taken relative to the main FILE's directory
        "paths-relative-to-main-file": [
            ("disk = os.path.join(os.path.dirname(self.source.disk), path)",
             "disk = os.path.join(os.path.dirname(self.chain[0]), path)"),
        ],
        # the new file reader splits lines on every Unicode line break (a phase-1 regression)
        "regression-unicode-line-breaks": [
            ("return split_lines(data.decode(\"utf-8\"))",
             "return data.decode(\"utf-8\").splitlines()"),
        ],
    },
    5: {
        # --begin excludes its own date
        "begin-exclusive": [
            ("(self.begin is None or date >= self.begin)", "(self.begin is None or date > self.begin)"),
        ],
        # same-date transactions ordered by description instead of reading order
        "ties-by-description": [
            ("sort(key=lambda txn: txn.date)", "sort(key=lambda txn: (txn.date, txn.description))"),
        ],
        # --period leaves out currencies whose change is zero
        "period-drops-zero-change": [
            ("            if group is not None and name != group:\n"
             "                out.append(f\"{group} | {amounts(journal, change)} | ",
             "            if group is not None and name != group:\n"
             "                change = {c: v for c, v in change.items() if v}\n"
             "                out.append(f\"{group} | {amounts(journal, change)} | "),
            ("    if group is not None:\n        out.append(",
             "    if group is not None:\n        change = {c: v for c, v in change.items() if v}\n"
             "        out.append("),
        ],
        # errors found while settling lose the included file's name (a phase-4 regression)
        "regression-settling-errors-lose-file": [
            ("exc.located, exc.file = True, txn.source.shown", "exc.located, exc.file = True, None"),
        ],
        # register with --begin starts its running totals from the earlier postings
        "running-total-counts-before-begin": [
            ("    for txn, p in selected(journal, wheres, prefix, period):\n"
             "        assert p.amount is not None\n        if size is not None:",
             "    for txn, p in selected(journal, wheres, prefix, Period(None, period.end)):\n"
             "        assert p.amount is not None\n"
             "        if not period.holds(txn.date):\n"
             "            running[p.currency] = running.get(p.currency, 0) + p.amount\n"
             "            continue\n"
             "        if size is not None:"),
        ],
    },
    6: {
        # a lot is identified without its account
        "lots-ignore-account": [
            ("held = check_range(lots.get(posting.lot(), 0) + posting.amount, posting.line)",
             "held = check_range(lots.get(posting.lot()[1:], 0) + posting.amount, posting.line)"),
            ("            lots[posting.lot()] = held", "            lots[posting.lot()[1:]] = held"),
        ],
        # lot quantities checked while reading, in reading order
        "lots-in-reading-order": [
            ("        self.journal.transactions.append(txn)\n        txn.source.transactions += 1",
             "        for p in txn.postings:\n"
             "            if p.lot_cost is not None and p.amount is not None:\n"
             "                key = p.lot()\n"
             "                self.reading_lots[key] = self.reading_lots.get(key, 0) + p.amount\n"
             "                if self.reading_lots[key] < 0:\n"
             "                    raise JournalError(p.line, \"the lot is empty\")\n"
             "        self.journal.transactions.append(txn)\n        txn.source.transactions += 1"),
            ("        self.source = Source(None, \"\")\n",
             "        self.source = Source(None, \"\")\n        self.reading_lots: dict = {}\n"),
        ],
        # lots sorted by the printed cost, as text
        "lots-cost-sorted-as-text": [
            ("for key in sorted(held, key=lambda k: (k[0], k[1], k[3], k[2])):",
             "for key in sorted(held, key=lambda k: (k[0], k[1], k[3], format_price(k[2], 2))):"),
        ],
        # lot costs printed with exactly the cost currency's decimals
        "cost-printed-with-currency-decimals": [
            ("            price = format_price(cost, journal.decimals.get(cost_code, 2))",
             "            places = journal.decimals.get(cost_code, 2)\n"
             "            price = format_amount(round_half_even(cost, power_of_ten(PRICE_DECIMALS"
             " - places)), places)"),
        ],
        # every negative priced posting is taken for a lot sale (a phase-1 regression)
        "regression-negative-price-is-a-sale": [
            ("        if len(parts) == 5:\n            weight_code = parts[4]",
             "        if len(parts) == 5 and amount < 0:\n"
             "            posting = self.lot_posting(number, account, amount, code,\n"
             "                                       [\"{\" + parts[3], parts[4] + \"}\"], parts[2:])\n"
             "            posting.target, posting.target_currency = target, target_code\n"
             "            txn.postings.append(posting)\n            return\n"
             "        if len(parts) == 5:\n            weight_code = parts[4]"),
        ],
    },
}


def main() -> None:
    for phase, bads in BADS.items():
        source = (ROOT / "reference" / f"phase{phase}" / "main.py").read_text()
        for name, edits in bads.items():
            text = source
            for old, new in edits:
                assert text.count(old) == 1, (phase, name, old)
                text = text.replace(old, new)
            target = ROOT / "bad" / f"phase{phase}" / name / "main.py"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text)
            print(f"bad/phase{phase}/{name}")


if __name__ == "__main__":
    main()
