"""tally: validate a plain-text double-entry journal and report balances (phase 3:
balance assertions and assignments, metadata and --where filters, include files, date
order and --begin/--end, lots and realized gains)."""

import os
import posixpath
import sys
from dataclasses import dataclass, field

LIMIT = 9_223_372_036_854_775_807
DEFAULT_DECIMALS = 2
PRICE_DECIMALS = 6
DIGITS = frozenset("0123456789")
UPPER = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZ")
SEGMENT_START = frozenset("abcdefghijklmnopqrstuvwxyz0123456789")
SEGMENT_CHARS = SEGMENT_START | {"-"}
KEY_START = frozenset("abcdefghijklmnopqrstuvwxyz")
USAGE = ("usage: tally check FILE"
         " | tally balance FILE [--depth N] [--where F]... [--begin DATE] [--end DATE] [ACCOUNT]"
         " | tally register FILE ACCOUNT [--where F]... [--begin DATE] [--end DATE]"
         " [--period month|quarter|year]"
         " | tally meta FILE KEY [--where F]... [ACCOUNT] | tally files FILE"
         " | tally lots FILE [--end DATE] [ACCOUNT]"
         " | tally gains FILE [--begin DATE] [--end DATE] [ACCOUNT]")


class JournalError(Exception):
    def __init__(self, line: int, message: str) -> None:
        super().__init__(message)
        self.line = line
        self.message = message
        self.located = False  # set once the file holding `line` is known
        self.file: str | None = None  # None: the main FILE

    def __str__(self) -> str:
        where = f"line {self.line}" if self.file is None else f"{self.file}: line {self.line}"
        return f"error: {where}: {self.message}"


class UsageError(Exception):
    pass


@dataclass
class Posting:
    line: int
    account: str
    amount: int | None  # minor units of `currency`; None until inferred
    currency: str
    weight: int  # amount, or cost when priced
    weight_currency: str
    target: int | None = None  # asserted or assigned balance, minor units of target_currency
    target_currency: str = ""
    assignment: bool = False  # `= TARGET CODE` with no written amount
    meta: dict[str, str] = field(default_factory=dict)  # the posting's own metadata
    lot_cost: int | None = None  # `{COST CODE}`: per-unit cost in millionths of lot_currency
    lot_currency: str = ""
    proceeds: int | None = None  # a sale's `@ PRICE`: |amount| x price, minor units

    def lot(self) -> tuple[str, str, int, str]:
        assert self.lot_cost is not None
        return (self.account, self.currency, self.lot_cost, self.lot_currency)


@dataclass
class Source:
    """One file read: its path as shown in messages (None for the main FILE) and on disk."""
    shown: str | None
    disk: str
    transactions: int = 0


@dataclass
class Transaction:
    line: int
    date: str
    description: str
    source: Source
    postings: list[Posting] = field(default_factory=list)
    meta: dict[str, str] = field(default_factory=dict)

    def metadata(self, posting: Posting) -> dict[str, str]:
        """A posting's effective metadata: the transaction's, overridden by the posting's."""
        return {**self.meta, **posting.meta} if posting.meta else self.meta


@dataclass
class Journal:
    transactions: list[Transaction] = field(default_factory=list)
    decimals: dict[str, int] = field(default_factory=dict)
    # Balances of every account, every parent account and the whole journal (key "").
    totals: dict[tuple[str, str], int] = field(default_factory=dict)
    # Balances of the accounts themselves, for reports.
    own: dict[str, dict[str, int]] = field(default_factory=dict)
    sources: list[Source] = field(default_factory=list)
    # Quantity held in every lot: (account, code, cost in millionths, cost currency).
    lots: dict[tuple[str, str, int, str], int] = field(default_factory=dict)


# ---------------------------------------------------------------- lexical helpers

def split_lines(text: str) -> list[str]:
    parts = text.split("\n")
    if parts[-1] == "":
        parts.pop()
        return [p[:-1] if p.endswith("\r") else p for p in parts]
    last = parts.pop()
    return [p[:-1] if p.endswith("\r") else p for p in parts] + [last]


def words(text: str) -> list[str]:
    return [w for w in text.split(" ") if w]


def is_digits(text: str) -> bool:
    return text != "" and all(c in DIGITS for c in text)


def valid_code(text: str) -> bool:
    return len(text) == 3 and all(c in UPPER for c in text)


def valid_account(name: str) -> bool:
    for segment in name.split(":"):
        if not segment or segment[0] not in SEGMENT_START:
            return False
        if any(c not in SEGMENT_CHARS for c in segment):
            return False
    return True


def valid_key(text: str) -> bool:
    return text != "" and text[0] in KEY_START and all(c in SEGMENT_CHARS for c in text)


def matches(account: str, prefix: str) -> bool:
    return account == prefix or account.startswith(prefix + ":")


def valid_integer_part(text: str) -> bool:
    if "," not in text:
        return is_digits(text) and (text == "0" or text[0] != "0")
    first, *groups = text.split(",")
    if not (is_digits(first) and len(first) <= 3 and first[0] != "0"):
        return False
    return all(is_digits(g) and len(g) == 3 for g in groups)


def parse_number(text: str, decimals: int, signed: bool) -> int | None:
    """The value of `text` scaled by power_of_ten(decimals), or None when it is malformed."""
    negative = signed and text.startswith("-")
    body = text[1:] if negative else text
    whole, dot, fraction = body.partition(".")
    if not valid_integer_part(whole):
        return None
    if dot and not is_digits(fraction):
        return None
    if len(fraction) > decimals:
        return None
    scaled_fraction = int(fraction.ljust(decimals, "0") or "0")
    value = int(whole.replace(",", "")) * power_of_ten(decimals) + scaled_fraction
    return -value if negative else value


def power_of_ten(exponent: int) -> int:
    return int(10**exponent)


def round_half_even(numerator: int, denominator: int) -> int:
    quotient, remainder = divmod(abs(numerator), denominator)
    if 2 * remainder > denominator or (2 * remainder == denominator and quotient % 2 == 1):
        quotient += 1
    return quotient if numerator >= 0 else -quotient


def check_range(value: int, line: int) -> int:
    if not -LIMIT <= value <= LIMIT:
        raise JournalError(line, "amount too large")
    return value


def format_amount(value: int, decimals: int) -> str:
    whole, fraction = divmod(abs(value), power_of_ten(decimals))
    text = f"{whole:,}"
    if decimals:
        text += "." + str(fraction).zfill(decimals)
    return ("-" if value < 0 else "") + text


# ---------------------------------------------------------------- parsing

class Parser:
    def __init__(self) -> None:
        self.journal = Journal()
        self.used: set[str] = set()
        self.current: Transaction | None = None
        self.chain: list[str] = []  # real paths of the files being read, outermost first
        self.source = Source(None, "")
        self.reading_lots: dict = {}

    def decimals(self, code: str) -> int:
        return self.journal.decimals.get(code, DEFAULT_DECIMALS)

    def use(self, code: str, line: int) -> None:
        if not valid_code(code):
            raise JournalError(line, f"invalid currency code {code!r}")
        self.used.add(code)

    def parse(self, path: str, data: bytes) -> Journal:
        """Stage 1 reads every file in reading order; stage 2 settles in date order."""
        self.read(Source(None, path), data)
        self.journal.transactions.sort(key=lambda txn: txn.date)  # stable: ties keep reading order
        for txn in self.journal.transactions:
            try:
                self.settle(txn)
            except JournalError as exc:
                if not exc.located:
                    exc.located, exc.file = True, txn.source.shown
                raise
        return self.journal

    def read(self, source: Source, data: bytes) -> None:
        """Process one file; errors raised while it is read are located in it."""
        outer = self.source
        self.source = source
        self.chain.append(os.path.realpath(source.disk))
        if not any(s is source for s in self.journal.sources):
            self.journal.sources.append(source)
        try:
            for number, line in enumerate(decode(data), start=1):
                if line.strip(" ") == "" or line.lstrip(" ")[0] in "#;":
                    continue
                if line.startswith(" "):
                    self.indented(line, number)
                    continue
                self.finish()
                if line == "currency" or line.startswith("currency "):
                    self.directive(line, number)
                elif line == "include" or line.startswith("include "):
                    self.include(line[len("include"):].strip(" "), number)
                else:
                    self.header(line, number)
            self.finish()
        except JournalError as exc:
            if not exc.located:
                exc.located, exc.file = True, source.shown
            raise
        self.chain.pop()
        self.source = outer

    def include(self, path: str, number: int) -> None:
        if not path:
            raise JournalError(number, "include needs a file name")
        disk = os.path.join(os.path.dirname(self.source.disk), path)
        if os.path.realpath(disk) in self.chain:
            raise JournalError(number, f"include cycle: {path}")
        try:
            with open(disk, "rb") as handle:
                data = handle.read()
        except OSError as exc:
            raise JournalError(number, f"cannot read {path}: {exc.strerror}") from None
        shown = posixpath.normpath(posixpath.join(posixpath.dirname(self.source.shown or ""),
                                                  path))
        known = [s for s in self.journal.sources if os.path.realpath(s.disk)
                 == os.path.realpath(disk)]
        self.read(known[0] if known else Source(shown, disk), data)

    def directive(self, line: str, number: int) -> None:
        parts = words(line)
        if len(parts) != 3:
            raise JournalError(number, "expected: currency CODE DECIMALS")
        _, code, decimals = parts
        if not valid_code(code):
            raise JournalError(number, f"invalid currency code {code!r}")
        if len(decimals) != 1 or decimals not in "0123456":
            raise JournalError(number, "decimals must be a digit from 0 to 6")
        if code in self.journal.decimals:
            raise JournalError(number, f"currency {code} declared twice")
        if code in self.used:
            raise JournalError(number, f"currency {code} declared after its first use")
        self.journal.decimals[code] = int(decimals)

    def header(self, line: str, number: int) -> None:
        date, rest = line[:10], line[10:]
        if not valid_date(date):
            raise JournalError(number, "expected a valid date YYYY-MM-DD")
        if not rest.startswith(" "):
            raise JournalError(number, "expected a space and a description after the date")
        description = rest.strip(" ")
        if not description:
            raise JournalError(number, "missing description")
        self.current = Transaction(number, date, description, self.source)

    def indented(self, line: str, number: int) -> None:
        """A posting or a metadata line."""
        if not line.startswith("  "):
            raise JournalError(number, "postings must be indented by at least two spaces")
        if self.current is None:
            raise JournalError(number, "posting outside a transaction")
        body = line.strip(" ")
        first = body.split(" ", 1)[0]
        if first.endswith(":"):
            self.metadata(self.current, first[:-1], body[len(first):].strip(" "), number)
        else:
            self.posting(self.current, body, number)

    def metadata(self, txn: Transaction, key: str, value: str, number: int) -> None:
        if not valid_key(key):
            raise JournalError(number, f"invalid metadata key {key!r}")
        if not value:
            raise JournalError(number, f"metadata {key} has no value")
        owner = txn.postings[-1].meta if txn.postings else txn.meta
        if key in owner:
            raise JournalError(number, f"metadata {key} given twice")
        owner[key] = value

    def posting(self, txn: Transaction, body: str, number: int) -> None:
        cut = body.find("  ")
        account, rest = (body, "") if cut < 0 else (body[:cut], body[cut:])
        if not valid_account(account):
            raise JournalError(number, f"invalid account name {account!r}")
        parts = words(rest)
        target: int | None = None
        target_code = ""
        if "=" in parts:
            cut = parts.index("=")
            parts, tail = parts[:cut], parts[cut + 1:]
            if len(tail) != 2:
                raise JournalError(number, "expected: = NUMBER CODE")
            target_code = tail[1]
            self.use(target_code, number)
            target = parse_number(tail[0], self.decimals(target_code), signed=True)
            if target is None:
                raise JournalError(number, f"invalid balance {tail[0]!r} for {target_code}")
            check_range(target, number)
            if not parts:
                txn.postings.append(
                    Posting(number, account, None, "", 0, "", target, target_code, True))
                return
        if not parts:
            txn.postings.append(Posting(number, account, None, "", 0, ""))
            return
        lot = len(parts) in (4, 7) and parts[2].startswith("{") and parts[3].endswith("}")
        if lot:
            lot_words, parts = parts[2:4], parts[:2] + parts[4:]
        if len(parts) not in (2, 5) or (len(parts) == 5 and parts[2] != "@"):
            raise JournalError(number, "expected: ACCOUNT  NUMBER CODE [{COST CODE}]"
                                       " [@ PRICE CODE] [= NUMBER CODE]")
        code = parts[1]
        self.use(code, number)
        amount = parse_number(parts[0], self.decimals(code), signed=True)
        if amount is None:
            raise JournalError(number, f"invalid amount {parts[0]!r} for {code}")
        check_range(amount, number)
        weight, weight_code = amount, code
        if lot:
            posting = self.lot_posting(number, account, amount, code, lot_words, parts[2:])
            posting.target, posting.target_currency = target, target_code
            txn.postings.append(posting)
            return
        if len(parts) == 5:
            weight_code = parts[4]
            self.use(weight_code, number)
            if weight_code == code:
                raise JournalError(number, "a price must be in another currency")
            weight = self.times(amount, code, self.unit_price(parts[3], number), weight_code,
                                number)
        txn.postings.append(Posting(number, account, amount, code, weight, weight_code,
                                    target, target_code))

    def unit_price(self, text: str, number: int) -> int:
        price = parse_number(text, PRICE_DECIMALS, signed=False)
        if price is None:
            raise JournalError(number, f"invalid price {text!r}")
        return check_range(price, number)

    def times(self, amount: int, code: str, price: int, price_code: str, number: int) -> int:
        """amount (minor units of code) x price (millionths), in minor units of price_code."""
        shift = self.decimals(code) + PRICE_DECIMALS - self.decimals(price_code)
        return check_range(round_half_even(amount * price, power_of_ten(shift)), number)

    def lot_posting(self, number: int, account: str, amount: int, code: str,
                    lot_words: list[str], sale: list[str]) -> Posting:
        """`NUMBER CODE {COST CODE2}`, optionally followed by `@ PRICE CODE2` on a sale."""
        cost_code = lot_words[1][:-1]
        self.use(cost_code, number)
        if cost_code == code:
            raise JournalError(number, "a lot cost must be in another currency")
        cost = self.unit_price(lot_words[0][1:], number)
        weight = self.times(amount, code, cost, cost_code, number)
        posting = Posting(number, account, amount, code, weight, cost_code,
                          lot_cost=cost, lot_currency=cost_code)
        if sale:
            self.use(sale[2], number)
            if sale[2] != cost_code:
                raise JournalError(number, "a sale price must be in the lot's cost currency")
            if amount >= 0:
                raise JournalError(number, "only a sale (a negative amount) can have a price")
            posting.proceeds = self.times(-amount, code, self.unit_price(sale[1], number),
                                          cost_code, number)
        return posting

    def finish(self) -> None:
        txn, self.current = self.current, None
        if txn is None:
            return
        line = txn.line
        if len(txn.postings) < 2:
            raise JournalError(line, "a transaction needs at least two postings")
        missing = [p for p in txn.postings if p.amount is None and not p.assignment]
        if len(missing) > 1:
            raise JournalError(line, "more than one posting without an amount")
        if missing:
            later = txn.postings[txn.postings.index(missing[0]) + 1:]
            if any(p.assignment and p.account == missing[0].account for p in later):
                raise JournalError(line, "the posting without an amount comes before an "
                                         "assignment to the same account")
        for p in txn.postings:
            if p.lot_cost is not None and p.amount is not None:
                key = p.lot()
                self.reading_lots[key] = self.reading_lots.get(key, 0) + p.amount
                if self.reading_lots[key] < 0:
                    raise JournalError(p.line, "the lot is empty")
        self.journal.transactions.append(txn)
        txn.source.transactions += 1

    def settle(self, txn: Transaction) -> None:
        """Stage 2, in date order: assigned and inferred amounts, zero sums, balances."""
        line = txn.line
        missing = [p for p in txn.postings if p.amount is None and not p.assignment]
        self.assign(txn)
        sums: dict[str, int] = {}
        for p in txn.postings:
            if p.amount is not None:
                sums[p.weight_currency] = check_range(sums.get(p.weight_currency, 0) + p.weight,
                                                      line)
        if missing:
            if len(sums) != 1:
                raise JournalError(line, "cannot infer an amount: other postings use "
                                         f"{len(sums)} currencies")
            (code, total), = sums.items()
            gap = missing[0]
            gap.amount = gap.weight = -total
            gap.currency = gap.weight_currency = code
            sums[code] = 0
        unbalanced = sorted(c for c, s in sums.items() if s != 0)
        if unbalanced:
            raise JournalError(line, f"transaction does not balance in {', '.join(unbalanced)}")
        for p in txn.postings:
            self.apply(p)

    def own_balance(self, account: str, code: str) -> int:
        return self.journal.own.get(account, {}).get(code, 0)

    def assign(self, txn: Transaction) -> None:
        """Give every assignment posting its amount, in posting order."""
        pending: dict[tuple[str, str], int] = {}
        for p in txn.postings:
            if p.assignment:
                assert p.target is not None
                key = (p.account, p.target_currency)
                before = self.own_balance(*key) + pending.get(key, 0)
                p.amount = p.weight = check_range(p.target - before, p.line)
                p.currency = p.weight_currency = p.target_currency
            if p.amount is not None:
                key = (p.account, p.currency)
                pending[key] = pending.get(key, 0) + p.amount

    def apply(self, posting: Posting) -> None:
        assert posting.amount is not None
        totals = self.journal.totals
        segments = posting.account.split(":")
        names = [""] + [":".join(segments[:i]) for i in range(1, len(segments) + 1)]
        for name in names:
            key = (name, posting.currency)
            totals[key] = check_range(totals.get(key, 0) + posting.amount, posting.line)
        own = self.journal.own.setdefault(posting.account, {})
        own[posting.currency] = own.get(posting.currency, 0) + posting.amount
        if posting.lot_cost is not None:
            lots = self.journal.lots
            held = check_range(lots.get(posting.lot(), 0) + posting.amount, posting.line)
            if held < 0:
                before = format_amount(held - posting.amount, self.decimals(posting.currency))
                raise JournalError(posting.line, f"the lot holds only {before} {posting.currency}")
            lots[posting.lot()] = held
        if posting.target is not None and not posting.assignment:
            actual = own.get(posting.target_currency, 0)
            if actual != posting.target:
                decimals = self.decimals(posting.target_currency)
                raise JournalError(posting.line, "balance assertion failed: expected "
                                   f"{format_amount(posting.target, decimals)}, got "
                                   f"{format_amount(actual, decimals)} {posting.target_currency}")


def is_leap(year: int) -> bool:
    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)


def valid_date(text: str) -> bool:
    if len(text) != 10 or text[4] != "-" or text[7] != "-":
        return False
    y, m, d = text[:4], text[5:7], text[8:]
    if not (is_digits(y) and is_digits(m) and is_digits(d)):
        return False
    year, month, day = int(y), int(m), int(d)
    if year < 1 or not 1 <= month <= 12:
        return False
    days = [31, 29 if is_leap(year) else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][month - 1]
    return 1 <= day <= days


# ---------------------------------------------------------------- reports

@dataclass(frozen=True)
class Filter:
    """--where KEY, --where KEY=VALUE or --where KEY!=VALUE."""
    key: str
    op: str  # "has", "=" or "!="
    value: str = ""

    def passes(self, meta: dict[str, str]) -> bool:
        if self.op == "has":
            return self.key in meta
        if self.op == "=":
            return meta.get(self.key) == self.value
        return meta.get(self.key) != self.value


@dataclass
class Period:
    begin: str | None = None  # first date included
    end: str | None = None  # first date excluded

    def holds(self, date: str) -> bool:
        return (self.begin is None or date >= self.begin) and (self.end is None or date < self.end)


def selected(journal: Journal, wheres: list[Filter], prefix: str | None = None,
             period: Period | None = None) -> list[tuple[Transaction, Posting]]:
    """Every posting, in date order, that matches `prefix`, falls in `period` and passes every
    filter."""
    chosen = []
    for txn in journal.transactions:
        if period is not None and not period.holds(txn.date):
            continue
        for p in txn.postings:
            if prefix is not None and not matches(p.account, prefix):
                continue
            if wheres:
                meta = txn.metadata(p)
                if not all(f.passes(meta) for f in wheres):
                    continue
            chosen.append((txn, p))
    return chosen


def report_balance(journal: Journal, depth: int | None, prefix: str | None,
                   wheres: list[Filter], period: Period) -> list[str]:
    rolled: dict[tuple[str, str], int] = {}
    for _, p in selected(journal, wheres, prefix, period):
        assert p.amount is not None
        name = p.account if depth is None else ":".join(p.account.split(":")[:depth])
        rolled[(name, p.currency)] = rolled.get((name, p.currency), 0) + p.amount
    shown = sorted((key, value) for key, value in rolled.items() if value != 0)
    out: list[str] = []
    totals: dict[str, int] = {}
    for (name, code), value in shown:
        out.append(f"{name}  {format_amount(value, journal.decimals.get(code, 2))} {code}")
        totals[code] = totals.get(code, 0) + value
    for code in sorted(totals):
        out.append(f"TOTAL  {format_amount(totals[code], journal.decimals.get(code, 2))} {code}")
    return out


def amounts(journal: Journal, values: dict[str, int]) -> str:
    """`AMOUNT CODE` for every currency in `values`, sorted by code, joined by ", "."""
    return ", ".join(f"{format_amount(values[c], journal.decimals.get(c, 2))} {c}"
                     for c in sorted(values))


def period_name(date: str, size: str) -> str:
    if size == "year":
        return date[:4]
    if size == "quarter":
        return f"{date[:4]}-Q{(int(date[5:7]) + 2) // 3}"
    return date[:7]


def report_register(journal: Journal, prefix: str, wheres: list[Filter], period: Period,
                    size: str | None) -> list[str]:
    out: list[str] = []
    running: dict[str, int] = {}
    change: dict[str, int] = {}  # per --period group
    group: str | None = None
    for txn, p in selected(journal, wheres, prefix, period):
        assert p.amount is not None
        if size is not None:
            name = period_name(txn.date, size)
            if group is not None and name != group:
                out.append(f"{group} | {amounts(journal, change)} | {amounts(journal, running)}")
                change = {}
            group = name
            change[p.currency] = change.get(p.currency, 0) + p.amount
        running[p.currency] = running.get(p.currency, 0) + p.amount
        if size is None:
            decimals = journal.decimals.get(p.currency, 2)
            out.append(f"{txn.date} {txn.description} | {p.account} | "
                       f"{format_amount(p.amount, decimals)} {p.currency} | "
                       f"{amounts(journal, running)}")
    if group is not None:
        out.append(f"{group} | {amounts(journal, change)} | {amounts(journal, running)}")
    return out


def format_price(value: int, decimals: int) -> str:
    """A per-unit cost in millionths: at least `decimals` fractional digits, more if needed."""
    digits = PRICE_DECIMALS
    while digits > decimals and value % power_of_ten(PRICE_DECIMALS - digits + 1) == 0:
        digits -= 1
    return format_amount(value // power_of_ten(PRICE_DECIMALS - digits), digits)


def report_lots(journal: Journal, prefix: str | None, period: Period) -> list[str]:
    held: dict[tuple[str, str, int, str], int] = {}
    for _, p in selected(journal, [], prefix, Period(None, period.end)):
        if p.lot_cost is not None:
            assert p.amount is not None
            held[p.lot()] = held.get(p.lot(), 0) + p.amount
    out = []
    for key in sorted(held, key=lambda k: (k[0], k[1], k[3], k[2])):
        account, code, cost, cost_code = key
        if held[key]:
            quantity = format_amount(held[key], journal.decimals.get(code, 2))
            price = format_price(cost, journal.decimals.get(cost_code, 2))
            out.append(f"{account}  {quantity} {code} {{{price} {cost_code}}}")
    return out


def report_gains(journal: Journal, prefix: str | None, period: Period) -> list[str]:
    out = []
    for txn, p in selected(journal, [], prefix, period):
        if p.proceeds is None:
            continue
        assert p.amount is not None
        places = journal.decimals.get(p.lot_currency, 2)
        basis, code = -p.weight, p.lot_currency
        out.append(f"{txn.date} {txn.description} | {p.account} | "
                   f"{format_amount(p.amount, journal.decimals.get(p.currency, 2))} {p.currency}"
                   f" | basis {format_amount(basis, places)} {code}"
                   f" | proceeds {format_amount(p.proceeds, places)} {code}"
                   f" | gain {format_amount(p.proceeds - basis, places)} {code}")
    return out


def report_meta(journal: Journal, key: str, prefix: str | None,
                wheres: list[Filter]) -> list[str]:
    counts: dict[str, int] = {}
    for txn, p in selected(journal, wheres, prefix):
        value = txn.metadata(p).get(key)
        if value is not None:
            counts[value] = counts.get(value, 0) + 1
    return [f"{value}  {counts[value]}" for value in sorted(counts)]


# ---------------------------------------------------------------- command line

@dataclass
class Command:
    name: str
    path: str
    depth: int | None = None
    account: str | None = None
    key: str | None = None
    wheres: list[Filter] = field(default_factory=list)
    period: Period = field(default_factory=Period)
    size: str | None = None  # register --period


OPTIONS = {"check": set[str](), "balance": {"--depth", "--where", "--begin", "--end"},
           "register": {"--where", "--begin", "--end", "--period"}, "meta": {"--where"},
           "files": set[str](), "lots": {"--end"}, "gains": {"--begin", "--end"}}
# (fewest, most) positional arguments after FILE
POSITIONAL = {"check": (0, 0), "balance": (0, 1), "register": (1, 1), "meta": (1, 2),
              "files": (0, 0), "lots": (0, 1), "gains": (0, 1)}


def parse_filter(text: str | None) -> Filter:
    if text is None:
        raise UsageError("--where needs a filter")
    end = 0
    while end < len(text) and text[end] in SEGMENT_CHARS:
        end += 1
    key, rest = text[:end], text[end:]
    if valid_key(key):
        if rest == "":
            return Filter(key, "has")
        if rest.startswith("!=") and len(rest) > 2:
            return Filter(key, "!=", rest[2:])
        if rest.startswith("=") and len(rest) > 1:
            return Filter(key, "=", rest[1:])
    raise UsageError(f"bad filter {text!r}: expected KEY, KEY=VALUE or KEY!=VALUE")


def parse_args(argv: list[str]) -> Command:
    if not argv:
        raise UsageError("no command")
    name, rest = argv[0], argv[1:]
    if name not in OPTIONS:
        raise UsageError(f"unknown command {name!r}")
    if not rest:
        raise UsageError(f"{name} takes FILE")
    command = Command(name, rest[0])
    positional: list[str] = []
    options = iter(rest[1:])
    for arg in options:
        if arg.startswith("-") and arg not in OPTIONS[name]:
            raise UsageError(f"unknown option {arg!r}")
        if arg == "--depth":
            value = next(options, None)
            if command.depth is not None or value is None or not is_digits(value) \
                    or int(value) < 1:
                raise UsageError("--depth needs a whole number of at least 1, once")
            command.depth = int(value)
        elif arg == "--where":
            command.wheres.append(parse_filter(next(options, None)))
        elif arg in ("--begin", "--end"):
            value = next(options, None)
            attribute = arg[2:]
            if getattr(command.period, attribute) is not None or value is None \
                    or not valid_date(value):
                raise UsageError(f"{arg} needs a valid date YYYY-MM-DD, once")
            setattr(command.period, attribute, value)
        elif arg == "--period":
            value = next(options, None)
            if command.size is not None or value not in ("month", "quarter", "year"):
                raise UsageError("--period needs month, quarter or year, once")
            command.size = value
        else:
            positional.append(arg)
    fewest, most = POSITIONAL[name]
    if not fewest <= len(positional) <= most:
        raise UsageError(f"wrong number of arguments for {name}")
    if name == "meta":
        command.key = positional.pop(0)
        if not valid_key(command.key):
            raise UsageError(f"invalid metadata key {command.key!r}")
    command.account = positional[0] if positional else None
    return command


def decode(data: bytes) -> list[str]:
    try:
        return split_lines(data.decode("utf-8"))
    except UnicodeDecodeError as exc:
        raise JournalError(data[:exc.start].count(b"\n") + 1, "invalid UTF-8") from None


def load(path: str) -> bytes:
    try:
        with open(path, "rb") as handle:
            return handle.read()
    except OSError as exc:
        print(f"error: cannot read {path}: {exc.strerror}", file=sys.stderr)
        sys.exit(2)


def main(argv: list[str]) -> int:
    try:
        command = parse_args(argv)
    except UsageError as exc:
        print(f"{USAGE}\n({exc})", file=sys.stderr)
        return 2
    data = load(command.path)
    try:
        journal = Parser().parse(command.path, data)
    except JournalError as exc:
        print(exc, file=sys.stderr)
        return 1
    if command.name == "check":
        count = len(journal.transactions)
        lines = [f"ok: {count} transaction{'' if count == 1 else 's'}"]
    elif command.name == "balance":
        lines = report_balance(journal, command.depth, command.account, command.wheres,
                               command.period)
    elif command.name == "lots":
        lines = report_lots(journal, command.account, command.period)
    elif command.name == "gains":
        lines = report_gains(journal, command.account, command.period)
    elif command.name == "files":
        lines = [f"{s.shown or os.path.basename(command.path)}  {s.transactions}"
                 for s in journal.sources]
    elif command.name == "meta":
        assert command.key is not None
        lines = report_meta(journal, command.key, command.account, command.wheres)
    else:
        assert command.account is not None
        lines = report_register(journal, command.account, command.wheres, command.period,
                                command.size)
    sys.stdout.write("".join(line + "\n" for line in lines))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
