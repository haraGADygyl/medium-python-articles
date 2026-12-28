"""Random cases for `tally`.

A case is built in this order: a tree of files with dated, empty transactions; the transactions'
contents, filled in *date order* against a small model of balances and lots, so that assertions,
assignments and sales are right wherever the text stands; currency declarations, placed by
*reading order*; then, for the failing part, one mistake (or two competing ones). Mistakes made on
the model (a wrong balance, an oversold lot) mostly surface while settling, mistakes made on the
rendered lines while reading.
"""

import posixpath
import random
import re
from dataclasses import dataclass, field
from datetime import date, timedelta

AVOIDED = [
    "an out-of-range cost, basis or proceeds competing with another error (reading or settling?)",
    "a COST above the PRICE limit (9223372036854.775807): only a PRICE is listed in Limits",
    "`currency` after a code's only earlier use was a lot's COST (not in the list of first uses)",
    "`currency` with other decimals after a use whose digits only fit the new decimals",
    "a metadata line outside any transaction",
    "an include that leaves FILE's directory and comes back in (`../books/x` from books/): "
    "shown as `../books/x` or as `x`; so also the 'path it was first read under' rule",
    "absolute include paths, `//`, symbolic links, `..` after a folder that does not exist",
    "invalid UTF-8, a byte order mark, NUL characters",
    "an ACCOUNT argument that is not a valid account name (`Assets`, `assets:`, empty)",
    "options before FILE, or FILE starting with `-`",
    "--depth with leading zeros",
    "`--end=DATE` glued for lots and gains (dash arguments are only ruled out by name for "
    "balance and register)",
    "the wording of messages, `amount too large` included (MESSAGE is free text)",
]

LIMIT = 9_223_372_036_854_775_807
ACCOUNTS = ["assets", "assets:bank", "assets:bank:savings", "assets:bank-2", "assets:bank0",
            "assets-old", "assets0", "assets:cash", "expenses", "expenses:food",
            "expenses:food:out", "income:gains", "equity:opening", "liabilities:card", "9:1",
            "a:b:c:d", "a:b", "total"]
BROKERS = ["assets:broker", "assets:broker:eu", "assets:bank", "a:b", "assets-old"]
CODES = ["EUR", "USD", "JPY", "BHD", "ACM", "BTC", "AAA", "ZZZ"]
FRESH = ["XAU", "XAG", "XPT"]  # only used by limit scenarios and by extra declarations
KEYS = ["trip", "paid-by", "tag", "k2", "a"]
VALUES = ["japan", "ana", "Ana", "10", "9", "a=b", "=x", "two  spaces", "ünï", "Z", "a", "!",
          "x ; y", "# hash", "😀", "\uffee", "nb\u00a0", "key: v", "\ttab", "é", "e\u0301",
          "ls\u2028x", "cr\rx"]
DESCRIPTIONS = ["Rent", "Café ☕  with Ana", "Buy", "Sell", "a | b", "# not a comment", "x\u2028y",
                "v\x0bt\x0cf", "nel\x85z", "\ttabbed\t", "\u00a0", "in\rside", "trail\r", "= 5 EUR",
                "currency EUR 2", "trip: japan", "2026-01-01", "-", "{1 EUR}"]
DATE_POOLS = [
    ["2026-03-30", "2026-03-31", "2026-04-01", "2026-04-02", "2026-06-30", "2026-07-01"],
    ["2025-12-31", "2026-01-01", "2026-01-31", "2026-02-28", "2026-03-01", "2026-12-31"],
    ["2024-02-28", "2024-02-29", "2024-03-01", "2023-12-31", "2024-09-30", "2024-10-01"],
    ["0001-01-01", "0999-12-31", "1000-01-01", "2000-02-29", "9999-12-31", "1900-02-28"],
    ["2026-05-01", "2026-05-02", "2026-05-03", "2026-05-04", "2026-05-05", "2026-05-06"],
]


# ---------------------------------------------------------------- model

@dataclass(eq=False)
class Posting:
    account: str
    amount: int  # minor units of `code`; for an assignment or a missing amount, what it comes to
    code: str
    price: int | None = None  # millionths
    price_code: str = ""
    cost: int | None = None  # millionths
    cost_code: str = ""
    weight: int = 0
    weight_code: str = ""
    missing: bool = False
    assign: bool = False
    target: int | None = None
    target_code: str = ""
    meta: list[tuple[str, str]] = field(default_factory=list)

    def plain(self) -> bool:
        return self.price is None and self.cost is None


@dataclass(eq=False)
class Txn:
    date: str
    description: str
    postings: list[Posting] = field(default_factory=list)
    meta: list[tuple[str, str]] = field(default_factory=list)
    repeated: bool = False
    filled: bool = False


@dataclass(eq=False)
class File:
    path: str
    items: list = field(default_factory=list)  # Txn | ("include", File, text) | ("currency", c, d)


@dataclass(eq=False)
class Line:
    kind: str  # header, posting, meta, currency, include, noise, junk
    text: str = ""
    txn: Txn | None = None
    account: str = ""
    indent: str = "  "
    gap: str = "  "
    words: list[str] = field(default_factory=list)
    roles: list[str] = field(default_factory=list)
    trail: str = ""
    spoiled: bool = False  # its words no longer fit its roles

    def render(self) -> str:
        if self.kind != "posting":
            return self.text
        rest = self.gap + " ".join(self.words) if self.words else ""
        return self.indent + self.account + rest + self.trail


class Invalid(Exception):
    pass


def half_even(numerator: int, denominator: int) -> int:
    q, r = divmod(abs(numerator), denominator)
    q += 2 * r > denominator or (2 * r == denominator and q % 2 == 1)
    return q if numerator >= 0 else -q


class World:
    """The currencies in play and, after each settled transaction, every balance and lot."""

    def __init__(self, rng: random.Random) -> None:
        self.rng = rng
        self.decimals: dict[str, int] = {}
        for code in rng.sample(CODES, rng.randint(2, 4)):
            self.decimals[code] = rng.choice([2, 2, 2, 0, 0, 3, 3, 1, 4, 5, 6])
        self.codes = list(self.decimals)
        self.accounts = rng.sample(ACCOUNTS, rng.randint(4, 8))
        self.brokers = rng.sample(BROKERS, rng.randint(1, 3))
        self.own: dict[tuple[str, str], int] = {}
        self.lots: dict[tuple[str, str, int, str], int] = {}
        self.p_assert = rng.choice([0, 0.15, 0.35, 0.6])
        self.p_meta = rng.choice([0, 0, 0.3, 0.6])
        self.weights = [4, rng.choice([0, 2, 4]), rng.choice([0, 5, 8]), rng.choice([0, 6, 10]),
                        rng.choice([0, 2, 5])]  # transfer, priced, buy, sell, assign
        self.costs = [self.price(rng.choice(self.codes)) for _ in range(rng.randint(2, 5))]

    def cost_of(self, amount: int, code: str, price: int, price_code: str) -> int:
        shift = self.decimals.get(code, 2) + 6 - self.decimals.get(price_code, 2)
        return half_even(amount * price, 10**shift)

    def amount(self, code: str) -> int:
        rng, unit = self.rng, 10 ** self.decimals[code]
        size = rng.choice([rng.randint(1, 9) * unit, rng.randint(1, 5000), rng.randint(1, 9),
                           rng.randint(1, 40) * unit // 2, rng.randint(1000, 2_500_000) * unit,
                           rng.randint(1, 99) * unit, 0 if rng.random() < 0.3 else unit])
        return size if rng.random() < 0.6 else -size

    def quantity(self, code: str) -> int:
        """A positive number of units, often odd and whole, so that halves come up."""
        rng, unit = self.rng, 10 ** self.decimals[code]
        return rng.choice([rng.choice([1, 3, 5, 7, 15, 25]) * unit, rng.randint(1, 30) * unit,
                           rng.randint(1, 300), max(1, rng.randint(1, 9) * unit // 2),
                           rng.randint(1000, 4000) * unit])

    def price(self, code: str) -> int:
        """Millionths; half of the time an odd number of half minor units of `code`."""
        rng, places = self.rng, self.decimals[code]
        if places < 6 and rng.random() < 0.5:
            return (2 * rng.randint(0, 400) + 1) * 10 ** (6 - places) // 2
        return rng.choice([rng.randint(1, 20) * 10**6, rng.randint(1, 2000) * 10**4,
                           rng.randint(1, 99999), rng.choice([9, 10, 100, 1500]) * 10**6,
                           rng.randint(1000, 3000) * 10**6 + rng.randint(0, 9) * 10**5,
                           1 if rng.random() < 0.7 else 0])

    # ------------------------------------------------ transaction parts, each balanced

    def split(self, total: int, code: str, parts: int) -> list[Posting]:
        """Plain postings that add up to `total`."""
        out = []
        for i in range(parts):
            share = total if i == parts - 1 else self.amount(code)
            total -= share
            out.append(Posting(self.rng.choice(self.accounts), share, code, weight=share,
                               weight_code=code))
        return out

    def transfer(self) -> list[Posting]:
        code = self.rng.choice(self.codes)
        return self.split(0, code, self.rng.choice([2, 2, 2, 3, 4]))

    def priced(self) -> list[Posting]:
        rng = self.rng
        code, price_code = rng.sample(self.codes, 2)
        out = []
        for _ in range(rng.choice([1, 1, 2])):
            p = Posting(rng.choice(self.accounts + self.brokers),
                        self.quantity(code) * rng.choice([1, 1, -1]), code,
                        price=self.price(price_code), price_code=price_code)
            p.weight, p.weight_code = (self.cost_of(p.amount, code, p.price or 0, price_code),
                                       price_code)
            out.append(p)
        return out + self.split(-sum(p.weight for p in out), price_code, rng.choice([1, 1, 2]))

    def lot(self, account: str, amount: int, code: str, cost: int, cost_code: str) -> Posting:
        return Posting(account, amount, code, cost=cost, cost_code=cost_code,
                       weight=self.cost_of(amount, code, cost, cost_code), weight_code=cost_code)

    def buy(self) -> list[Posting]:
        rng = self.rng
        code, cost_code = rng.sample(self.codes[:3], 2)
        out = [self.lot(rng.choice(self.brokers), self.quantity(code), code,
                        rng.choice(self.costs), cost_code) for _ in range(rng.choice([1, 2, 2, 3]))]
        return out + self.split(-sum(p.weight for p in out), cost_code, 1)

    def sell(self) -> list[Posting]:
        rng = self.rng
        held = [k for k, q in self.lots.items() if q > 0]
        if not held:
            return self.buy()
        cost_code = rng.choice(held)[3]
        held = [k for k in held if k[3] == cost_code]
        out, proceeds = [], 0
        for key in rng.sample(held, min(len(held), rng.choice([1, 1, 2]))):
            most = self.lots[key]
            unit = 10 ** self.decimals[key[1]]
            take = rng.choice([most, most, max(1, most // 2), min(most, unit),
                               rng.randint(1, most)])
            p = self.lot(key[0], -take, key[1], key[2], key[3])
            if rng.random() < 0.8:
                p.price = rng.choice([self.price(cost_code), p.cost or 0])
                p.price_code = cost_code
                proceeds += self.cost_of(take, key[1], p.price, cost_code)
            out.append(p)
        basis = -sum(p.weight for p in out)
        if rng.random() < 0.3:
            return out + self.split(basis, cost_code, 1)
        return out + self.split(proceeds, cost_code, 1) + self.split(basis - proceeds, cost_code, 1)

    def assignment(self) -> list[Posting]:
        out = self.transfer()
        out[0].assign = True
        if len(out) > 2 and self.rng.random() < 0.5:
            out[1].assign = True
        if self.rng.random() < 0.3:
            out[1].account = out[0].account
        if self.rng.random() < 0.2:
            out[0].account = self.rng.choice(self.brokers)
        return out

    # ------------------------------------------------ filling and settling

    def fill(self, txn: Txn) -> None:
        for _ in range(20):
            self.draft(txn)
            try:
                self.settle(txn, dry=True)
                break
            except Invalid:
                continue
        else:
            txn.postings = [Posting(self.accounts[0], 0, self.codes[0], weight_code=self.codes[0]),
                            Posting(self.accounts[1], 0, self.codes[0], weight_code=self.codes[0],
                                    missing=True)]
        txn.filled = True

    def draft(self, txn: Txn) -> None:
        rng = self.rng
        kinds = [self.transfer, self.priced, self.buy, self.buy if txn.repeated else self.sell,
                 self.assignment]
        parts = rng.choices(kinds, self.weights, k=rng.choice([1, 1, 1, 1, 2]))
        postings = [p for part in parts for p in part()]
        rng.shuffle(postings)
        if len({p.weight_code for p in postings}) == 1 and (txn.repeated or rng.random() < 0.55):
            free = [p for p in postings if p.plain() and not p.assign]
            if free:
                gap = rng.choice(free)
                gap.missing = True
                after = postings[postings.index(gap) + 1:]
                if any(p.assign and p.account == gap.account for p in after):
                    postings.remove(gap)
                    postings.append(gap)
        if txn.repeated and not any(p.missing for p in postings):
            for p in postings:
                p.assign = False
        moved: dict[tuple[str, str], int] = {}
        for p in postings:
            key = (p.account, p.code)
            before = self.own.get(key, 0) + moved.get(key, 0)
            moved[key] = moved.get(key, 0) + p.amount
            if p.assign:
                p.target, p.target_code = before + p.amount, p.code
            elif not p.missing and not txn.repeated and rng.random() < self.p_assert:
                p.target_code = p.code if rng.random() < 0.75 else rng.choice(self.codes)
                key = (p.account, p.target_code)
                p.target = self.own.get(key, 0) + moved.get(key, 0)
        for p in postings:
            p.meta = self.metadata()
        txn.postings, txn.meta = postings, self.metadata()

    def metadata(self) -> list[tuple[str, str]]:
        rng = self.rng
        if rng.random() >= self.p_meta:
            return []
        values = VALUES[:4] if rng.random() < 0.6 else VALUES
        return [(k, rng.choice(values)) for k in rng.sample(KEYS[:3] if rng.random() < 0.7
                                                            else KEYS, rng.choice([1, 1, 2]))]

    def settle(self, txn: Txn, dry: bool = False) -> None:
        """Apply `txn`; a repeated one gets its assigned and missing amounts anew."""
        own, lots, sums = dict(self.own), dict(self.lots), dict[str, int]()
        moves: list[tuple[Posting, int]] = []
        ahead = dict(own)
        for p in txn.postings:
            amount = p.amount
            if p.assign:
                amount = (p.target or 0) - ahead.get((p.account, p.target_code), 0)
            if not p.missing:
                ahead[p.account, p.code] = ahead.get((p.account, p.code), 0) + amount
                weight = p.weight if not p.assign else amount
                sums[p.weight_code] = sums.get(p.weight_code, 0) + weight
            moves.append((p, amount))
        for p, amount in moves:
            if p.missing:
                amount = -sums.get(p.weight_code, 0)
            own[p.account, p.code] = own.get((p.account, p.code), 0) + amount
            if p.cost is not None:
                key = (p.account, p.code, p.cost, p.cost_code)
                lots[key] = lots.get(key, 0) + amount
                if lots[key] < 0:
                    raise Invalid
        if not dry:
            self.own, self.lots = own, lots


# ---------------------------------------------------------------- files

def shown(main: File, path: str) -> str:
    return posixpath.relpath(path, posixpath.dirname(main.path) or ".")


def include_text(rng: random.Random, holder: str, target: str, folders: set[str]) -> str:
    """A spelling of `target` relative to the folder of `holder`, sometimes a roundabout one."""
    folder = posixpath.dirname(holder)
    text = posixpath.relpath(target, folder or ".")
    if rng.random() < 0.15:
        text = "./" + text
    inside = [posixpath.relpath(f, folder or ".") for f in folders
              if f and f != folder and (not folder or f.startswith(folder + "/"))]
    if inside and rng.random() < 0.3:
        detour = rng.choice(sorted(inside))
        text = detour + "/.." * (detour.count("/") + 1) + "/" + text
    if rng.random() < 0.05:
        text = text.replace("/", "/./", 1)
    return text


def plan(rng: random.Random) -> list[File]:
    """Files, main first, holding includes and empty transactions."""
    main = File(rng.choice(["main.journal", "main.journal", "main.journal", "books/main.journal"]))
    names = ["rates.journal", "june.journal", "sub/a.journal", "sub/deep/b.journal",
             "sub/c.journal", "my books/2026.journal", "v1..2.journal"]
    if main.path.startswith("books"):
        names = [n if rng.random() < 0.4 else "books/" + n for n in names]
    files = [main] + [File(n) for n in rng.sample(names, rng.choice([0, 0, 0, 1, 1, 2, 3]))]
    folders = {posixpath.dirname(f.path) for f in files}

    pool = rng.choice(DATE_POOLS)
    dates = rng.sample(pool, rng.randint(2, len(pool)))
    txns = [Txn(rng.choice(dates), rng.choice(DESCRIPTIONS[:3] if rng.random() < 0.6
                                              else DESCRIPTIONS))
            for _ in range(rng.choice([1, 2, 3, 3, 4, 4, 5, 5, 6, 7]))]
    for txn in txns:
        rng.choice(files).items.append(txn)

    def link(holder: File, target: File) -> bool:
        text = include_text(rng, holder.path, target.path, folders)
        base = posixpath.dirname(shown(main, holder.path))
        if posixpath.normpath(posixpath.join(base, text)) != shown(main, target.path):
            return False
        holder.items.insert(rng.randint(0, len(holder.items)), ("include", target, text))
        return True

    for i, target in enumerate(files[1:], start=1):
        if not link(files[rng.randrange(i)], target):
            link(main, target)
    if len(files) > 1 and rng.random() < 0.3:
        j = rng.randrange(1, len(files))
        holder = files[rng.randrange(j)]
        if link(holder, files[j]) and len(reading(main)) > 12:
            holder.items.remove(next(x for x in holder.items
                                     if isinstance(x, tuple) and x[1] is files[j]))
    seen = reading(main)
    for txn in seen:
        txn.repeated = seen.count(txn) > 1
    if rng.random() < 0.4:  # dates in reading order
        order = sorted(t.date for t in txns)
        for txn, day in zip(unique(seen), order):
            txn.date = day
    return files


def unique(txns: list[Txn]) -> list[Txn]:
    return list(dict.fromkeys(txns))


def walk(file: File):
    """(file, index, item) for every gap and item in reading order; item None is the end."""
    for i, item in enumerate(file.items):
        yield file, i, item
        if isinstance(item, tuple) and item[0] == "include":
            yield from walk(item[1])
    yield file, len(file.items), None


def reading(main: File) -> list[Txn]:
    return [item for _, _, item in walk(main) if isinstance(item, Txn)]


def reads(main: File, file: File) -> int:
    return sum(1 for f, _, item in walk(main) if f is file and item is None)


def codes_used(txn: Txn, listed_only: bool = False) -> set[str]:
    """Codes written in `txn`; with listed_only, without the ones only a COST uses."""
    out = set()
    for p in txn.postings:
        if not p.missing and not p.assign:
            out |= {p.code, p.price_code}
            if not listed_only:
                out.add(p.cost_code)
        out.add(p.target_code)
    return out - {""}


def gaps(main: File, code: str) -> tuple[list[tuple[File, int]], list[tuple[File, int]]]:
    """Places for a line about `code` before its first use, and after a listed use."""
    before, after, used, listed = [], [], False, False
    for f, i, item in list(walk(main)):
        if reads(main, f) == 1:
            if not used:
                before.append((f, i))
            elif listed:
                after.append((f, i))
        if isinstance(item, Txn):
            used = used or code in codes_used(item)
            listed = listed or code in codes_used(item, listed_only=True)
    return before, after


def declare(rng: random.Random, main: File, world: World) -> None:
    for code in rng.sample(world.codes, len(world.codes)):
        places = world.decimals[code]
        if places == 2 and rng.random() < 0.8:
            continue
        before, _ = gaps(main, code)
        file, i = rng.choice([before[0], before[-1], rng.choice(before)])
        file.items.insert(i, ("currency", code, places))


# ---------------------------------------------------------------- limits

def limit_scenario(rng: random.Random, dates: list[str]) -> tuple[str, list[Txn]]:
    """Transactions in fresh currencies at a limit or one minor unit past it.

    The label starts with `cost` when the README does not say in which stage the error is found.
    """
    over = rng.random() < 0.7
    big, sign = LIMIT + over, rng.choice([1, 1, -1])
    days = sorted(rng.sample(dates, min(3, len(dates))))
    while len(days) < 3:
        days.append(days[-1])
    au, ag = rng.sample(FRESH[:2], 2)

    def plain(account: str, amount: int, code: str = au, **more) -> Posting:
        return Posting(account, amount, code, weight=amount, weight_code=code, **more)

    def txn(day: int, *postings: Posting) -> Txn:
        return Txn(days[day], "Limit", list(postings), filled=True)

    def gap(account: str) -> Posting:
        return Posting(account, 0, au, missing=True)

    kind = rng.choice(["number", "balance", "assigned", "assigned", "price", "sum", "sum",
                       "account", "parent", "journal", "transient", "lot", "lot", "cost",
                       "cost-basis", "cost-proceeds"])
    if kind == "number":
        out = [txn(0, plain("lim:a", sign * big), gap("lim:b"))]
    elif kind == "balance":
        p = plain("lim:a", sign * LIMIT)
        p.target, p.target_code = sign * big, au
        q = plain("lim:a", 0, assign=True, target=-sign * big, target_code=au)
        out = [txn(0, p, gap("lim:b"))] if rng.random() < 0.5 else [txn(0, q, gap("lim:b"))]
    elif kind == "assigned":
        out = [txn(0, plain("lim:a", -sign * over), gap("lim:b")),
               txn(1, plain("lim:a", 0, assign=True, target=sign * LIMIT, target_code=au),
                   gap("lim:c"))]
    elif kind == "price":
        out = [txn(0, Posting("lim:a", rng.choice([1, 0, -1]), au, price=big, price_code=ag),
                   gap("lim:b"))]
    elif kind == "sum":
        amounts = [LIMIT, 1, -1, -LIMIT] if over else [LIMIT, -1, 1, -LIMIT]
        out = [txn(0, *(plain(f"lim:{n}", sign * a) for n, a in zip("abcd", amounts)))]
    elif kind == "account":
        out = [txn(0, plain("lim:a", sign * LIMIT), gap("lim-b")),
               txn(1, *rng.sample([plain("lim:a", sign * over), plain("lim-b", -sign * over)], 2))]
    elif kind == "parent":
        out = [txn(0, plain("lim:a:x", sign * (LIMIT - 1)), gap("lim-b")),
               txn(1, plain("lim-c", -sign * (1 + over)), plain("lim:a:y", sign * (1 + over)))]
    elif kind == "journal":  # priced postings leave the journal's sum in a currency nonzero
        out = [txn(0, Posting("lim:a", sign * (LIMIT - 1), au, price=0, price_code=ag),
                   Posting("lim:b", 0, ag, missing=True)),
               txn(1, Posting("lim-c", sign * (1 + over), au, price=0, price_code=ag),
                   Posting("lim:b", 0, ag, missing=True))]
    elif kind == "transient":  # back in range by the end of the transaction
        steps = [plain("lim:a", sign * (1 if over else -1)), plain("lim:b", sign * 5),
                 plain("lim:c", -sign * (6 if over else 4))]
        out = [txn(0, plain("lim:c", sign * LIMIT), gap("lim-b")), txn(1, *steps)]
    elif kind == "lot":
        half = LIMIT // 2
        out = [txn(0, Posting("lim:a", half + 1, au, cost=1, cost_code=ag), gap("lim:b")),
               # Priced, so that only the lot, not the journal's sum, is near the limit.
               txn(1, Posting("lim:a", -half, au, price=0, price_code=ag), gap("lim:b")),
               txn(2, Posting("lim:a", half + over, au, cost=1, cost_code=ag), gap("lim:b"))]
    elif kind == "cost":  # units x 100 minor units each
        out = [txn(0, Posting("lim:a", sign * 100, au, price=0, price_code=ag), gap("lim:b"))]
        units, rest = divmod(LIMIT, 10**6)
        out[0].postings[0].amount = sign * (units + 1 if over else units) * 100
        out[0].postings[0].price = 10**10  # 10,000 per unit, so 10**6 minor units
    elif kind == "cost-basis":
        units = LIMIT // 10**6 + over
        out = [txn(0, Posting("lim:a", units * 100, au, cost=10**10, cost_code=ag), gap("lim:b"))]
    else:
        units = LIMIT // 10**6 + over
        days = sorted(set(days))
        out = [txn(0, Posting("lim:a", units * 100, au, cost=1, cost_code=ag), gap("lim:b")),
               txn(-1, Posting("lim:a", -units * 100, au, cost=1, cost_code=ag, price=10**10,
                               price_code=ag), gap("lim:b"))]
        if len(days) == 1:
            return limit_scenario(rng, dates + ["2026-08-01"])
    return ("cost" if kind.startswith("cost") else "limit"), out


# ---------------------------------------------------------------- mistakes made on the model

def spoil_model(rng: random.Random, main: File, world: World) -> str:
    """Change one thing; it usually makes one transaction fail while settling."""
    txns = unique(reading(main))
    postings = [(t, p) for t in txns for p in t.postings]
    explicit = [(t, p) for t, p in postings if not p.missing and not p.assign]
    asserted = [(t, p) for t, p in postings if p.target is not None and not p.assign]
    steps = {"amount": 3, "balance": 6 if asserted else 0, "sale": 9 if world.lots else 0,
             "date": 3, "order": 2, "drop": 1, "foreign": 3, "delete": 1, "twice": 1,
             "early": 2, "later": 2}
    kind = rng.choices(list(steps), list(steps.values()))[0]
    if kind == "amount" and explicit:
        t, p = rng.choice([x for x in explicit if not any(q.missing for q in x[0].postings)]
                          or explicit)
        p.amount += rng.choice([1, -1])
    elif kind == "balance" and asserted:
        t, p = rng.choice(asserted)
        assert p.target is not None
        p.target = rng.choice([p.target + 1, p.target - 1, -p.target or 1])
        if rng.random() < 0.2:
            p.target_code = rng.choice(world.codes)
    elif kind == "sale":
        key = rng.choice(list(world.lots))
        account, code, cost, cost_code = key
        amount = max(world.lots[key], 1)
        twist = rng.choice(["too many", "too many", "account", "account", "cost", "currency",
                            "exact"])
        if twist == "too many":
            amount = world.lots[key] + 1
        elif twist == "account":
            account = rng.choice([a for a in ["assets", "assets:broker", *world.accounts,
                                              *world.brokers] if a != account])
            if rng.random() < 0.5:  # the account has the units, just not in this lot
                extra = Txn(min(t.date for t in txns), "Gift", [
                    Posting(account, amount, code, weight=amount, weight_code=code),
                    Posting(rng.choice(world.accounts), 0, code, missing=True)])
                place(rng, main, extra)
        elif twist == "cost":
            cost += rng.choice([1, 10**4, 10**6])
        elif twist == "currency":
            cost_code = rng.choice([c for c in world.codes if c != code])
        sale = world.lot(account, -amount, code, cost, cost_code)
        if rng.random() < 0.7:
            sale.price, sale.price_code = world.price(cost_code), cost_code
        pair = [sale, Posting(rng.choice(world.accounts), 0, cost_code, missing=True)]
        day = max(t.date for t in txns) if rng.random() < 0.7 else rng.choice(txns).date
        place(rng, main, Txn(day, "Sell", pair))
    elif kind == "date" and len(txns) > 1:
        t, u = rng.sample(txns, 2)
        t.date, u.date = u.date, t.date
    elif kind == "order" and any(len(t.postings) > 1 for t in txns):
        t = rng.choice([t for t in txns if len(t.postings) > 1])
        i, j = rng.sample(range(len(t.postings)), 2)
        t.postings[i], t.postings[j] = t.postings[j], t.postings[i]
    elif kind == "drop":
        t = max(txns, key=lambda t: len(t.postings))
        t.postings.pop(rng.randrange(len(t.postings)))
    elif kind == "foreign":
        t = rng.choice([t for t in txns if any(p.missing for p in t.postings)] or txns)
        others = [c for c in world.codes if all(c != p.weight_code for p in t.postings)]
        t.postings.insert(rng.randint(0, len(t.postings)),
                          Posting(rng.choice(world.accounts), rng.choice([0, 0, 1]),
                                  rng.choice(others or world.codes)))
    elif kind == "delete" and len(txns) > 1:
        t = rng.choice(txns)
        for f, i, item in list(walk(main)):
            if item is t:
                del f.items[i]
                break
    elif kind == "early":  # a missing amount before an assignment, valid but for the rule
        t = rng.choice(txns)
        code, account = rng.choice(world.codes), rng.choice(world.accounts)
        unit = 10 ** world.decimals[code]
        pair = [Posting(account, 0, code, missing=True),
                Posting(account if rng.random() < 0.7 else "a:b:c", 0, code, assign=True,
                        target=rng.randint(-9, 99) * unit, target_code=code)]
        if rng.random() < 0.4:
            pair.insert(rng.randint(0, 2), Posting("equity:opening", 5 * unit, code))
        place(rng, main, Txn(t.date, "Reconcile", pair))
    elif kind == "twice":
        place(rng, main, rng.choice(txns))
    else:  # one posting too early in an account that is checked later
        t = rng.choice(txns)
        code = rng.choice(world.codes)
        account = rng.choice(asserted)[1].account if asserted else rng.choice(world.accounts)
        place(rng, main, Txn(t.date, "Late entry", [
            Posting(account, 10 ** world.decimals[code], code, target=0, target_code=code)
            if rng.random() < 0.3 else Posting(account, 10 ** world.decimals[code], code),
            Posting("equity:opening", 0, code, missing=True)]))
    return "settle"


def place(rng: random.Random, main: File, txn: Txn) -> None:
    file, i, _ = rng.choice(list(walk(main)))
    file.items.insert(i, txn)


# ---------------------------------------------------------------- text

def number(rng: random.Random, value: int, places: int) -> str:
    """`value` / 10**places in one of the spellings the README allows."""
    whole, fraction = divmod(abs(value), 10**places)
    digits = str(fraction).zfill(places) if places else ""
    while digits.endswith("0") and rng.random() < 0.5:
        digits = digits[:-1]
    text = f"{whole:,}" if rng.random() < 0.5 else str(whole)
    sign = "-" if value < 0 or (value == 0 and rng.random() < 0.1) else ""
    return sign + text + ("." + digits if digits else "")


def price_text(rng: random.Random, value: int) -> str:
    return number(rng, value, 6).lstrip("-")


def posting_line(rng: random.Random, txn: Txn, p: Posting, places: dict[str, int]) -> Line:
    words: list[tuple[str, str]] = []
    if not p.missing and not p.assign:
        words += [(number(rng, p.amount, places.get(p.code, 2)), "number"), (p.code, "code")]
        if p.cost is not None:
            words += [("{" + price_text(rng, p.cost), "cost"), (p.cost_code + "}", "cost-code")]
        if p.price is not None:
            words += [("@", "at"), (price_text(rng, p.price), "price"),
                      (p.price_code, "price-code")]
    if p.target is not None and not p.missing:
        words += [("=", "equals"), (number(rng, p.target, places.get(p.target_code, 2)), "target"),
                  (p.target_code, "target-code")]
    line = Line("posting", txn=txn, account=p.account, words=[w for w, _ in words],
                roles=[r for _, r in words])
    if rng.random() < 0.15:
        line.indent, line.gap = " " * rng.randint(2, 6), " " * rng.randint(2, 5)
        line.trail = " " * rng.randint(0, 2)
        line.words = [w + " " * rng.choice([0, 0, 1]) for w in line.words]
    return line


def meta_lines(rng: random.Random, txn: Txn, meta: list[tuple[str, str]]) -> list[Line]:
    return [Line("meta", " " * rng.choice([2, 4, 4, 3]) + key + ":" + " " * rng.choice([1, 1, 3])
                 + value + " " * rng.choice([0, 0, 2]), txn) for key, value in meta]


NOISE = ["", "   ", " ", "# note", "; note", "  # assets:cash  5 EUR", " ; one space",
         "    # key: value", "#", "  ;"]


def render(rng: random.Random, file: File, places: dict[str, int], noise: float) -> list[Line]:
    out: list[Line] = []
    for item in file.items:
        if isinstance(item, Txn):
            text = item.date + " " * rng.choice([1, 1, 1, 3]) + item.description
            out.append(Line("header", text + " " * rng.choice([0, 0, 0, 2]), item))
            out += meta_lines(rng, item, item.meta)
            for p in item.postings:
                out.append(posting_line(rng, item, p, places))
                out += meta_lines(rng, item, p.meta)
        elif item[0] == "include":
            out.append(Line("include", "include" + " " * rng.choice([1, 1, 3]) + item[2]
                            + " " * rng.choice([0, 0, 2])))
        else:
            gap = " " * rng.choice([1, 1, 3])
            out.append(Line("currency", f"currency{gap}{item[1]}{gap}{item[2]}"
                            + " " * rng.choice([0, 0, 2])))
    noisy: list[Line] = []
    for line in out:
        while rng.random() < noise:
            noisy.append(Line("noise", rng.choice(NOISE)))
        noisy.append(line)
    return noisy


# ---------------------------------------------------------------- mistakes made on the lines

def bad_number(rng: random.Random, places: int, signed: bool) -> str:
    options = ["1." + "0" * (places + 1), "1." + "0" * places + "5", "5.", ".5", "05", "00",
               "0,500", "12,50", "1,2345", "1,23,456", "1,,000", ",100", "100,", "1000,000", "+5",
               "--5", "5-", "1e3", "1_000", "٥", "５", "²", "0x1", "-", "5.0.0", "1.5,000", "nan",
               "- 5", "1 000", "", "(5)"]
    options += ["٥", "５", "²", "٥.٥", "+5", "1." + "0" * (places + 1)] * 2
    if not signed:
        options += ["-1", "-0", "-0.5"] * 2
    return rng.choice(options)


def bad_code(rng: random.Random) -> str:
    return rng.choice(["eur", "EU", "EURO", "E1R", "EÜR", "ЕUR", "EUR,", "EUR;", "Eur", "€",
                       "EUR\t", "", "EUR EUR", "\u00a0EUR"])


def bad_date(rng: random.Random) -> str:
    return rng.choice(["2026-02-29", "1900-02-29", "2100-02-29", "2026-04-31", "2026-13-01",
                       "2026-00-10", "2026-01-00", "2026-1-01", "2026-01-1", "0000-01-01",
                       "26-01-01", "2026/01/01", "20260101", "2026-01-011", "٢026-01-01",
                       "2026-W01-1", "2026-06-31", "+026-01-01", "2026-01- 1", "12026-01-01"])


def spoil_posting(rng: random.Random, line: Line, places: dict[str, int], codes: list[str]) -> None:
    line.spoiled = True
    line.words = [w.strip(" ") for w in line.words]
    at = {role: i for i, role in enumerate(line.roles)}
    choices = ["account", "indent", "extra"]
    if line.words:
        choices += ["number", "number", "code", "shape", "shape", "gap"]
    if "price" in at or "cost" in at:
        choices += ["lot"] * 5
    kind = rng.choice(choices)
    words = line.words
    if kind == "account":
        line.account = rng.choice([
            "Assets:cash", "assets::cash", ":assets", "assets:-x", "assets:ca_sh", "assets.cash",
            "assets: cash", "assets:cäsh", line.account + ":", "assets\tcash", "-assets",
            line.account + "\t", "assets:Cash", "assets/cash", line.account + "\u00a0"])
    elif kind == "indent":
        line.indent = rng.choice([" ", " ", "", "\t", " \t", "\u00a0\u00a0", "  \t"])
    elif kind == "extra":
        words += rng.choice([["x"], ["#", "note"], [";", "note"], ["EUR"], ["="], ["@"],
                             ["=", "5"], ["{}"]])
    elif kind == "gap":
        line.gap = rng.choice([" ", "\t", "\t", "\t\t", "  \t", "\u00a0\u00a0", " \u00a0 "])
    elif kind == "number":
        role = rng.choice([r for r in ("number", "target", "price", "cost") if r in at])
        code = {"number": "code", "target": "target-code"}.get(role)
        digits = places.get(words[at[code]], 2) if code else 6
        words[at[role]] = "{" * (role == "cost") + bad_number(rng, digits, code is not None)
    elif kind == "code":
        role = rng.choice([r for r in at if r.endswith("code")])
        words[at[role]] = bad_code(rng) + "}" * (role == "cost-code")
    elif kind == "shape":
        i = rng.randrange(len(words))
        twist = rng.choice(["drop", "double", "glue", "tab", "swap"])
        if twist == "drop":
            del words[i]
        elif twist == "double":
            words.insert(i, words[i])
        elif i:
            joined = words[i - 1] + ("\t" if twist == "tab" else "") + words[i]
            words[i - 1:i + 1] = [words[i], words[i - 1]] if twist == "swap" else [joined]
        else:
            words.insert(0, "=")
    elif "cost" in at:
        own, cost_code = words[at["code"]], words[at["cost-code"]].rstrip("}")
        twist = rng.choice(["same", "price", "price", "other", "spaced", "open", "late"])
        if twist == "same":
            words[at["cost-code"]] = own + "}"
        elif twist == "price" and "price" not in at:  # `@` is for sales only
            words[at["cost-code"] + 1:at["cost-code"] + 1] = ["@", "1", cost_code]
            if not words[0].startswith("-") or rng.random() < 0.3:
                words[0] = rng.choice([words[0].lstrip("-"), "0", "0", "-0"])
            else:
                words[at["cost-code"] + 3] = rng.choice([c for c in codes if c != cost_code])
        elif twist in ("price", "other") and "price" in at:
            if rng.random() < 0.5:
                words[at["price-code"]] = rng.choice([c for c in codes if c != cost_code])
            else:
                words[0] = rng.choice([words[0].lstrip("-"), "0", "0", "-0"])
        elif twist == "spaced":
            words[at["cost"]:at["cost"] + 2] = rng.choice([
                ["{", words[at["cost"]][1:], cost_code + "}"],
                [words[at["cost"]], cost_code, "}"], ["{", words[at["cost"]][1:], cost_code, "}"]])
        elif twist == "open":
            i = rng.choice([at["cost"], at["cost-code"]])
            words[i] = words[i].strip("{}") if rng.random() < 0.6 else words[i].replace("{", "{{")
            if words[at["cost"]].startswith("{") and words[at["cost-code"]].endswith("}") \
                    and not words[at["cost"]].startswith("{{"):
                words[at["cost-code"]] += "}"
        else:
            pair = words[at["cost"]:at["cost"] + 2]
            del words[at["cost"]:at["cost"] + 2]
            words += pair if len(words) > 2 else ["@", "1", cost_code, *pair]
    else:
        twist = rng.choice(["same", "glued", "sign"])
        if twist == "same":
            words[at["price-code"]] = words[at["code"]]
        elif twist == "glued":
            words[at["at"]:at["at"] + 2] = ["@" + words[at["price"]]]
        else:
            words[at["price"]] = "-" + words[at["price"]]


def spoil_lines(rng: random.Random, file: File, lines: list[Line], main: File,
                texts: dict[str, list[Line]], world: World) -> str:
    """One mistake in `lines` that is, nearly always, found while reading."""
    postings = [x for x in lines if x.kind == "posting"]
    headers = [x for x in lines if x.kind == "header"]
    metas = [x for x in lines if x.kind == "meta"]
    kinds = ["currency", "include", "include", "junk"]
    if postings:
        kinds += ["posting"] * 9 + ["cut", "gaps", "gaps", "meta", "meta", "directive"]
    if headers:
        kinds += ["header", "header"]
    kind = rng.choice(kinds)
    where = rng.randint(0, len(lines))
    if kind == "posting":
        fresh = [x for x in postings if not x.spoiled]
        lots = [x for x in fresh if "cost" in x.roles]
        line = rng.choice((lots if rng.random() < 0.4 else fresh) or fresh or postings)
        if not line.spoiled:
            spoil_posting(rng, line, world.decimals, world.codes)
    elif kind == "header":
        line = rng.choice(headers)
        if rng.random() < 0.7:
            line.text = bad_date(rng) + line.text[10:]
        else:
            day = line.text[:10]
            options = [day, day + "  ", day + "\tRent", day + "Rent", "\t" + line.text, day[:9],
                       " " + line.text]
            after = [x.kind for x in lines[lines.index(line) + 1:] if x.kind != "noise"]
            if after[:1] != ["meta"]:  # its postings join the transaction above, if there is one
                options += ["# " + line.text] * 2
            line.text = rng.choice(options)
    elif kind == "junk":
        lines.insert(where, Line("junk", rng.choice([
            "garbage", "\t", "\u00a0", "Include x.journal", "currency\tEUR 2", "includes x.journal",
            "currencyx", "---", "\t# note", "// note", "include\tx.journal", "assets:cash  5 EUR",
            "\x0c", " \t", "CURRENCY EUR 2"])))
    elif kind == "currency":
        fresh = FRESH[2]
        bad = [f"currency {fresh}", "currency", f"currency {fresh} 7", f"currency {fresh} 02",
               f"currency {fresh} -1", f"currency {fresh} 2 x", f"currency {fresh} 2 # note",
               f"currency {fresh.lower()} 2", f"currency 2 {fresh}", f"currency {fresh} ２",
               f"currency {fresh}  ", f"currency {fresh}\t2", f"currency {fresh}S 2",
               f"currency {fresh} 2.0", f"currency {fresh} ²"]
        lines.insert(where, Line("currency", rng.choice(bad)))
    elif kind == "include":
        folder = posixpath.dirname(file.path)
        up = posixpath.relpath(main.path, folder or ".")
        good = posixpath.relpath(rng.choice(sorted(texts)), folder or ".")
        path = rng.choice([" missing.journal", "", " ", " " + up, " ./" + up,
                           " " + posixpath.basename(file.path), f" {good} # note", f' "{good}"',
                           " .", " " + good + "x", " " + good.upper()])
        lines.insert(where, Line("include", "include" + path))
    elif kind == "directive":  # it ends the transaction it stands in
        line = rng.choice(postings)
        lines.insert(lines.index(line), Line("currency", f"currency {FRESH[2]} 3"))
    elif kind == "cut":  # fewer than two postings
        txn = rng.choice(postings).txn
        mine = [x for x in postings if x.txn is txn]
        keep = rng.sample(mine, rng.choice([0, 1, 1]))
        lines[:] = [x for x in lines if x not in mine or x in keep]
    elif kind == "gaps":
        txn = rng.choice(postings).txn
        mine = [x for x in postings if x.txn is txn]
        for line in mine:
            line.spoiled = True
        if rng.random() < 0.5 or len(mine) < 2:
            for line in rng.sample(mine, min(2, len(mine))):
                line.words, line.roles = [], []
        else:  # a missing amount before an assignment to the same account
            first, last = mine[0], mine[-1]
            for line in mine:
                if not line.words and line is not first:
                    line.words = ["0", world.codes[0]]
            first.words = []
            last.account, last.words = first.account, ["=", "0", world.codes[0]]
    else:
        line = rng.choice(metas or postings)
        i = lines.index(line)
        key = line.text.strip().split(":")[0] if line.kind == "meta" else "trip"
        new = rng.choice([[f"  {key}: again", f"  {key}: more"], [f"    {key}:"], ["  Trip: x"],
                          ["  tr_ip: x"], ["  9a: x"], ["  a:b: x"], [f" {key}: x"], ["  : x"],
                          ["  -a: x"], ["  trip:   "], ["  café: x"], [f"{key}: x"]])
        lines[i + 1:i + 1] = [Line("meta", text) for text in new]
    return "read"


def spoil_declarations(rng: random.Random, files: list[File], world: World) -> str:
    """Declared twice, declared after its first use, or in a file that is read twice."""
    main = files[0]
    declared = [item for f in files for item in f.items
                if isinstance(item, tuple) and item[0] == "currency"]
    late = [(code, gaps(main, code)[1]) for code in world.codes
            if not any(d[1] == code for d in declared)]
    late = [(code, after) for code, after in late if after]
    again = [f for f in files if reads(main, f) > 1]
    if again and rng.random() < 0.4:
        file = rng.choice(again)
        file.items.insert(rng.randint(0, len(file.items)), ("currency", FRESH[2], 3))
    elif late and (not declared or rng.random() < 0.8):
        code, after = rng.choice(late)
        file, i = rng.choice(after)
        file.items.insert(i, ("currency", code, rng.randint(0, 6)))
    else:
        code = rng.choice(declared)[1] if declared else FRESH[2]
        spots = [(f, i) for f, i, _ in walk(main) if reads(main, f) == 1]
        if not declared:
            main.items.insert(0, ("currency", code, 1))
        before, after = gaps(main, code)
        # Between a use in a COST alone and a listed one there is nothing to dispute here:
        # the line repeats a declaration either way.
        file, i = rng.choice(spots if declared else before)
        file.items.insert(i, ("currency", code, rng.randint(0, 6)))
    return "declare"


# ---------------------------------------------------------------- commands

class Commands:
    def __init__(self, rng: random.Random, main: File, world: World, many_files: bool) -> None:
        self.rng, self.many_files = rng, many_files
        txns = unique(reading(main))
        self.used = sorted({p.account for t in txns for p in t.postings}) or ["assets"]
        self.dates = sorted({t.date for t in txns}) or ["2026-01-01"]
        self.meta = [kv for t in txns for m in (t.meta, *(p.meta for p in t.postings)) for kv in m]
        self.lots = any(p.cost is not None for t in txns for p in t.postings)
        self.priced = any(p.price is not None for t in txns for p in t.postings)
        self.sales = any(p.price is not None and p.cost is not None
                         for t in txns for p in t.postings)
        folder, name = posixpath.split(main.path)
        plain = [main.path] * 6 + ["./" + main.path]
        self.file = rng.choice(plain + ([f"{folder}/../{folder}/{name}"] if folder else []))

    def account(self) -> str:
        rng, name = self.rng, self.rng.choice(self.used)
        parts = name.split(":")
        return rng.choice([name, name, ":".join(parts[:rng.randint(1, len(parts))]), parts[0],
                           parts[0], rng.choice([rng.choice(ACCOUNTS),
                                                 name[:-1].rstrip(":-") or "a"])])

    def day(self) -> str:
        day = date.fromisoformat(self.rng.choice(self.dates))
        shift = timedelta(self.rng.choice([0, 0, 0, 1, -1, 30, -30]))
        try:
            return (day + shift).isoformat()
        except OverflowError:
            return day.isoformat()

    def where(self) -> str:
        rng = self.rng
        key, value = rng.choice(self.meta or [("trip", "japan")])
        if rng.random() < 0.15:
            value = rng.choice([value + " ", value.upper(), value[:1], "=" + value, " " + value])
        return rng.choice([key, f"{key}={value}", f"{key}={value}", f"{key}!={value}",
                           rng.choice(KEYS)])

    def options(self, **odds: float) -> list[list[str]]:
        rng, out = self.rng, []
        if rng.random() < odds.get("depth", 0):
            out.append(["--depth", str(rng.choice([1, 1, 2, 2, 3, 4, 99]))])
        for _ in range(2):
            if rng.random() < (odds.get("where", 0) if self.meta else 0.03 * ("where" in odds)):
                out.append(["--where", self.where()])
        for name in ("begin", "end"):
            if rng.random() < odds.get(name, 0):
                out.append(["--" + name, self.day()])
        if rng.random() < odds.get("period", 0):
            out.append(["--period", rng.choice(["month", "quarter", "year"])])
        return out

    def join(self, name: str, options: list[list[str]], positional: list[str]) -> list[str]:
        """Options in any order around the positional arguments, which keep theirs."""
        rng = self.rng
        rng.shuffle(options)
        slots = sorted(rng.randint(0, len(options)) for _ in positional)
        args = [name, self.file]
        for i in range(len(options) + 1):
            args += [p for p, s in zip(positional, slots) if s == i]
            args += options[i] if i < len(options) else []
        return args

    def maybe(self, odds: float) -> list[str]:
        return [self.account()] if self.rng.random() < odds else []

    def report(self, name: str) -> list[str]:
        if name == "balance":
            options = self.options(depth=0.4, where=0.3, begin=0.25, end=0.25)
            return self.join(name, options, self.maybe(0.4))
        if name == "register":
            options = self.options(where=0.3, begin=0.25, end=0.25, period=0.4)
            return self.join(name, options, [self.account()])
        if name == "meta":
            key = self.rng.choice(self.meta)[0] if self.meta else "trip"
            return self.join(name, self.options(where=0.25), [key, *self.maybe(0.35)])
        if name == "lots":
            return self.join(name, self.options(end=0.4), self.maybe(0.3))
        if name == "gains":
            return self.join(name, self.options(begin=0.25, end=0.25), self.maybe(0.3))
        return [name, self.file]

    def reports(self, count: int) -> list[list[str]]:
        names = ["balance", "register", "balance", "register", "check"]
        names += ["lots", "lots"] if self.lots else []
        names += ["gains", "gains"] if self.sales else ["gains"] if self.priced else []
        names += ["meta", "meta", "register"] if self.meta else []
        names += ["files", "files"] if self.many_files else []
        if self.rng.random() < 0.1:
            names += ["lots", "gains", "meta", "files"]
        self.rng.shuffle(names)
        return [self.report(n) for n in names[:count]]

    def usage(self) -> list[str]:
        """A bad command line; now and then with a FILE that does not exist, which comes second."""
        rng, file = self.rng, self.file if self.rng.random() < 0.8 else "missing.journal"
        day, account = self.day(), self.account()
        depth = rng.choice(["0", "-1", "+1", "1.0", "x", "", "٢", " 1", "²", "1_0"])
        where = rng.choice(["", "=x", "Trip", "trip=", "trip!=", "trip!x", "trip =x", " trip",
                            "9a", "tr_ip=x", "!=x", "trip<x", "-a", "trïp", "trip:japan", "trip!"])
        bad_day = rng.choice([bad_date(rng), "", "2026-01", "today", day + " "])
        size = rng.choice(["week", "Month", "months", "", "day", "mon"])
        dash = rng.choice(["--depth=2", "--dep", "-", "--", "-d", "--where=trip", "--begin=" + day,
                           "--Depth", "-h", "--help"])
        return rng.choice([
            [], ["report", file], ["Check", file], ["check"], ["balance"], ["register"], ["meta"],
            ["check", file, account], ["files", file, account], ["check", file, "--depth", "1"],
            ["balance", file, account, "assets"], ["register", file],
            ["register", file, account, "a"],
            ["register", file, "--begin", day], ["register", file, account, "--depth", "1"],
            ["balance", file, "--depth", depth], ["balance", file, "--depth"],
            ["balance", file, "--depth", "1", account, "--depth", "2"],
            ["balance", file, "--where", where], ["register", file, account, "--where", where],
            ["meta", file, "trip", "--where", where], ["balance", file, "--where"],
            ["balance", file, "--begin", bad_day], ["register", file, account, "--end", bad_day],
            ["lots", file, "--end", bad_day], ["gains", file, "--begin", bad_day],
            ["balance", file, "--end", day, "--end", day], ["gains", file, "--end"],
            ["register", file, "--begin", day, account, "--begin", self.day()],
            ["register", file, account, "--period", size], ["register", file, account, "--period"],
            ["register", file, account, "--period", "year", "--period", "year"],
            ["balance", file, "--period", "year"], ["balance", file, account, dash],
            ["balance", file, dash], ["register", file, account, dash],
            ["register", file, dash, account], ["meta", file],
            ["meta", file, rng.choice(["Trip", "9a", "tr_ip", "", "trip=x", "a:b"])],
            ["meta", file, "trip", "assets", "expenses"], ["meta", file, "trip", "--begin", day],
            ["lots", file, "--begin", day], ["lots", file, "--where", "trip"],
            ["gains", file, "--where", "trip"], ["gains", file, "--period", "year"],
            ["gains", file, "assets", "expenses"], ["lots", file, "assets", "expenses"],
        ])


# ---------------------------------------------------------------- the case

def join_lines(rng: random.Random, lines: list[Line]) -> str:
    style = rng.choice(["\n", "\n", "\n", "\r\n", "mixed"])
    out = []
    for line in lines:
        out.append(line.render())
        out.append(rng.choice(["\n", "\r\n"]) if style == "mixed" else style)
    if out and rng.random() < 0.25:
        out.pop()  # the last line has no ending; a CR left there belongs to the line
        if lines[-1].kind == "meta" and rng.random() < 0.3:
            out.append("\r")
    return "".join(out)


def generate(rng: random.Random) -> dict:
    kind = rng.choices(["valid", "settle", "read", "declare", "two", "limits", "usage"],
                       [43, 16, 14, 3, 9, 10, 5])[0]
    world = World(rng)
    files = plan(rng)
    main = files[0]
    for txn in sorted(reading(main), key=lambda t: t.date):
        if not txn.filled:
            world.fill(txn)
        world.settle(txn)

    label, on_model, on_lines, on_declarations = kind, 0, 0, 0
    if kind == "limits":
        dates = sorted({t.date for t in reading(main)}) + ["2026-08-01"]
        scenario, extra = limit_scenario(rng, dates)
        label = scenario
        spots = [(f, i) for f, i, _ in walk(main) if reads(main, f) == 1]
        chosen = sorted((rng.randrange(len(spots)) for _ in extra), reverse=rng.random() < 0.85)
        for n, txn in zip(chosen, reversed(extra)):
            file, i = spots[n]
            file.items.insert(i, txn)
        if scenario == "cost":  # its stage is open, so it must be the only mistake
            if rng.random() < 0.3:
                main.items.insert(0, ("currency", FRESH[2], 0))
        elif rng.random() < 0.15:
            on_lines = 1
            label = "limit+read"
    elif kind == "two":
        pair = rng.choice([(1, 1, 0), (1, 1, 0), (2, 0, 0), (0, 2, 0), (0, 1, 1), (1, 0, 1)])
        on_model, on_lines, on_declarations = pair
        label = "two:" + "+".join(["settle"] * pair[0] + ["read"] * pair[1] + ["declare"] * pair[2])
    elif kind in ("settle", "read", "declare"):
        on_model, on_lines, on_declarations = (kind == "settle", kind == "read", kind == "declare")

    for _ in range(on_model):
        spoil_model(rng, main, world)
    declare(rng, main, world)  # after the changes above, so that it still precedes every use
    for _ in range(on_declarations):
        spoil_declarations(rng, files, world)
    noise = rng.choice([0, 0, 0.05, 0.25])
    texts = {f.path: render(rng, f, world.decimals, noise) for f in files}
    for _ in range(on_lines):
        file = rng.choice([f for f in files for _ in range(1 + len(f.items))])
        spoil_lines(rng, file, texts[file.path], main, texts, world)

    commands = Commands(rng, main, world, len(files) > 1)
    if kind == "valid" or label in ("limit", "cost"):
        steps = commands.reports(rng.choice([4, 5, 5, 6]))
        if rng.random() < 0.08:
            steps[-1] = commands.usage()
    elif kind == "usage":
        steps = [commands.usage() for _ in range(rng.choice([2, 3, 4]))]
        if rng.random() < 0.3:
            steps.append(["check", rng.choice(["missing.journal", "missing/main.journal", "."])])
        steps += commands.reports(1)
    else:  # often the mistake leaves the journal valid: then these reports are the test
        steps = [["check", commands.file], *commands.reports(rng.choice([2, 3]))]
    steps = [list(args) for args in dict.fromkeys(map(tuple, steps))]
    contents = {path: join_lines(rng, lines) for path, lines in texts.items()}
    return {"files": contents, "steps": [{"args": args, "stdin": None} for args in steps],
            "kind": label}


LOCATION = re.compile(r"error: (?:.*?: )??line [0-9]+: ")


def stderr_key(text: str) -> str:
    if text.startswith("usage:"):
        return "usage:"
    if text.startswith("error: cannot read "):
        return "error: cannot read "
    found = LOCATION.match(text)
    if not found:
        return ""
    more = " (and more lines)" if "\n" in text.rstrip("\n") else ""
    return found.group() + more
