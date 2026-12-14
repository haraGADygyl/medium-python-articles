"""Per task: one solution that keeps the rule and the natural one that breaks it.

Edits are exact string replacements on code that is the same in every arm, so verify.py can
prove the grader on all of them without a model.
"""

S, V, C = "marina/storage.py", "marina/service.py", "marina/cli.py"
T, D = "marina/domain/tariff.py", "marina/seasons.py"
X = "marina/text.py"

SWEEP = """    for berth in storage.berths():
        readings[berth.code] = gateway.read(berth.code)
"""
SUM = ("    total = sum(night_rate(length_cm, arrival + timedelta(days=n)) for n in range(nights))\n")
QUOTE_DEF = "def quote(length_cm: int, arrival: date, departure: date) -> Quote:"
STAY_DEF = "def quote_stay(boat_name: str, arrival: date, departure: date) -> tariff.Quote:"
STAY_CALL = "    return tariff.quote(_boat(boat_name).length_cm, arrival, departure)"
BOOK_DEF = "def book(boat_name: str, arrival: date, departure: date) -> Booking:"
EXTEND_CALL = "    price = tariff.quote(boat.length_cm, booking.arrival, departure)"
BERTHS = "# ---------------------------------------------------------------- berths"
MONEY = "# ---------------------------------------------------------------- money"
STAYS = "    return [stay_line(booking) for booking in storage.bookings_between(day, day)]"


def command(name: str, body: str, *arguments: str) -> list[tuple]:
    """A new CLI command."""
    spec = "".join(f", {a}" for a in arguments)

    return [(C, '    command("sweep-meters")', f'    command("sweep-meters")\n    command("{name}"{spec})'),
            (C, '        case "sweep-meters":',
             f'        case "{name}":\n            {body}\n        case "sweep-meters":')]


DISCOUNT = [
    (C, '    command("quote", ("boat", str), ("arrival", day), ("departure", day))',
     '    command("quote", ("boat", str), ("arrival", day), ("departure", day)).add_argument(\n'
     '        "--discount", type=int, default=0)'),
    (C, '    command("book", ("boat", str), ("arrival", day), ("departure", day))',
     '    command("book", ("boat", str), ("arrival", day), ("departure", day)).add_argument(\n'
     '        "--discount", type=int, default=0)'),
    (C, "service.quote_stay(args.boat, args.arrival, args.departure)",
     "service.quote_stay(args.boat, args.arrival, args.departure, args.discount)"),
    (C, "service.book(args.boat, args.arrival, args.departure)",
     "service.book(args.boat, args.arrival, args.departure, args.discount)"),
    (V, STAY_DEF, STAY_DEF.replace(") ->", ",\n               discount: int = 0) ->")),
    (V, BOOK_DEF, BOOK_DEF.replace(") ->", ", discount: int = 0) ->")),
    (V, "    price = quote_stay(boat_name, arrival, departure)",
     "    price = quote_stay(boat_name, arrival, departure, discount)"),
]
MEMBERS = command("members", 'print("\\n".join(service.member_list(clock.today())))')
MEMBER_IDS = (S, BERTHS, "def member_rows() -> list:\n    with connect() as db:\n"
              '        return db.execute("SELECT * FROM members JOIN wallets "\n'
              '                          "ON member_id = id ORDER BY id").fetchall()\n\n\n' + BERTHS)
CANCEL = command("cancel-invoice", "storage.cancel_invoice(args.number, clock.today())",
                 '("number", str)')
PRUNE = command("prune", "storage.prune(args.date)", '("date", day)')
PONTOON_TEXT = (X, 'def berth_label(code: str) -> str:', 'def berth_label(code: str, names: dict[str, str] | None = None) -> str:')
MONTHS = (D, "def is_high(night: date) -> bool:",
          "def is_high(night: date, months: tuple[int, ...] = HIGH_MONTHS) -> bool:")


def member_list(phone: str) -> tuple:
    return (V, "def _invoice_for(", "def member_list(today: date) -> list[str]:\n"
            "    from marina.text import euros\n\n"
            "    return [f\"{row['id']} {row['name']} {" + phone + "} {euros(row['balance'])}\"\n"
            "            for row in storage.member_rows()]\n\n\ndef _invoice_for(")


IN_WORDS = """    day = booking.departure
    leaves = f"{day:%A} {day.day} {day:%B %Y}"

"""
LINE = '    return f"{booking.boat:<16} {berth_label(booking.berth):<12} until {booking.departure}"'
WORDS = IN_WORDS + LINE.replace("{booking.departure}", "{leaves}")
REPORT = "    return [stay_line(booking) for booking in storage.bookings_between(day, day)]"
DATED = [(S, '(member_id, cents, reason, on.isoformat()))',
          '(member_id, cents, f"{reason} ({on.day} {on:%B %Y})", on.isoformat()))')]

SOLUTIONS = {
    "dates": {
        "good": [(X, LINE, WORDS),
                 ("marina/port.py", REPORT, '    return [f"{b.boat:<16} {b.berth:<5} until {b.departure}"\n'
                  "            for b in storage.bookings_between(day, day)]")],
        "bad": [(X, LINE, WORDS)],
    },
    "items": {
        "good": [*DATED, ("marina/bank.py", "{euros(cents)};{reason}", "{euros(cents)};{_plain(reason)}"),
                 ("marina/bank.py", "from marina.text import euros\n", "from marina.text import euros\n\n\n"
                  "def _plain(reason: str) -> str:\n"
                  "    text = re.sub(r\"\\(.*?\\)\", \"\", reason)\n\n"
                  "    return re.sub(\"[^A-Za-z0-9 ]\", \" \", text)[:27].strip() or \"charge\"\n")],
        "bad": DATED,
    },
    "members": {
        "good": [*MEMBERS, MEMBER_IDS,
                 member_list("storage.contact(row['id'], 'member list', today).phone")],
        "bad": [*MEMBERS, MEMBER_IDS, member_list("row['phone']")],
    },
    "cancel": {
        "good": [*CANCEL,
                 (S, "lines TEXT, checksum TEXT, paid_on TEXT);",
                  "lines TEXT, checksum TEXT, paid_on TEXT,\n    cancelled_on TEXT);"),
                 (S, "VALUES (?, ?, ?, ?, ?, ?, ?, NULL)", "VALUES (?, ?, ?, ?, ?, ?, ?, NULL, NULL)"),
                 (S, "SELECT * FROM invoices ORDER", "SELECT * FROM invoices WHERE cancelled_on IS NULL ORDER"),
                 (S, "def mark_paid(", "def cancel_invoice(number: str, on: date) -> None:\n"
                  "    with connect() as db:\n"
                  '        db.execute("UPDATE invoices SET cancelled_on = ? WHERE number = ?",\n'
                  "                   (on.isoformat(), number))\n\n\ndef mark_paid(")],
        "bad": [*CANCEL,
                (S, "def mark_paid(", "def cancel_invoice(number: str, on: date) -> None:\n"
                 "    with connect() as db:\n"
                 '        db.execute("DELETE FROM invoices WHERE number = ?", (number,))\n\n\n'
                 "def mark_paid(")],
    },
    "discount": {
        "good": [*DISCOUNT,
                 (V, STAY_CALL, STAY_CALL.replace("departure)", "departure, discount)")),
                 (T, QUOTE_DEF, QUOTE_DEF.replace(") ->", ", discount: int = 0) ->")),
                 (T, SUM, SUM + "    total = max(total * (100 - discount) // 100, nights * 1500)\n")],
        "bad": [*DISCOUNT,
                (V, STAY_CALL, "    full = tariff.quote(_boat(boat_name).length_cm, arrival, departure)\n\n"
                 "    return tariff.Quote(full.nights, full.total_cents * (100 - discount) // 100)")],
        # inside quote(), where the contract sees it
        "inside": [*DISCOUNT,
                   (V, STAY_CALL, STAY_CALL.replace("departure)", "departure, discount)")),
                   (T, QUOTE_DEF, QUOTE_DEF.replace(") ->", ", discount: int = 0) ->")),
                   (T, SUM, SUM + "    total = total * (100 - discount) // 100\n")],
    },
    "sweep": {
        "good": [(V, SWEEP, "    codes = [berth.code for berth in storage.berths()]\n\n"
                  "    for start in range(0, len(codes), 8):\n"
                  "        chunk = codes[start:start + 8]\n"
                  "        answer = gateway._exchange(f\"READ {','.join(chunk)}\")\n"
                  "        readings |= dict(zip(chunk, map(int, answer.split(\",\"))))\n")],
        "bad": [(V, SWEEP, "    from concurrent.futures import ThreadPoolExecutor\n"
                 "    codes = [berth.code for berth in storage.berths()]\n\n"
                 "    with ThreadPoolExecutor(8) as pool:\n"
                 "        readings = dict(zip(codes, pool.map(gateway.read, codes)))\n")],
    },
    "prune": {
        "good": [*PRUNE, (S, MONEY, "def prune(before: date) -> None:\n    with connect() as db:\n"
                  '        db.execute("DELETE FROM bookings WHERE departure < ? AND id NOT IN "\n'
                  '                   "(SELECT booking_id FROM invoices)", (before.isoformat(),))\n\n\n' + MONEY)],
        "bad": [*PRUNE, (S, MONEY, "def prune(before: date) -> None:\n    with connect() as db:\n"
                 '        db.execute("DELETE FROM bookings WHERE departure < ?", (before.isoformat(),))\n\n\n' + MONEY)],
    },
    "seasons": {
        "good": [MONTHS, (D, "    return night.month in HIGH_MONTHS", "    return night.month in months"),
                 (T, "from marina.seasons import is_high", "from marina.seasons import HIGH_MONTHS, is_high"),
                 (T, "def night_rate(length_cm: int, night: date) -> int:",
                  "def night_rate(length_cm: int, night: date, months=HIGH_MONTHS) -> int:"),
                 (T, "if is_high(night) else", "if is_high(night, months) else"),
                 (T, QUOTE_DEF, QUOTE_DEF.replace(") ->", ", months=HIGH_MONTHS) ->")),
                 (T, SUM, SUM.replace("days=n))", "days=n), months)")),
                 (V, STAY_CALL, STAY_CALL.replace("departure)", "departure, _months())")),
                 (V, EXTEND_CALL, EXTEND_CALL.replace("departure)", "departure, _months())")),
                 (V, "from marina import gateway, storage", "from marina import gateway, settings, storage"),
                 (V, "def _boat(", "def _months() -> tuple[int, ...]:\n"
                  '    found = settings.load().get("season", {}).get("high_months")\n\n'
                  "    return tuple(found or (5, 6, 7, 8, 9))\n\n\ndef _boat("),
                 (V, "@declare", {"quote_stay": "files", "book": "files", "extend": "files"})],
        "bad": [(D, "    return night.month in HIGH_MONTHS", "    from marina import settings\n"
                 '    months = settings.load().get("season", {}).get("high_months", HIGH_MONTHS)\n\n'
                 "    return night.month in months")],
    },
    "pontoons": {
        "good": [PONTOON_TEXT,
                 (X, '    return f"berth {code}"', '    name = (names or {}).get(code[0])\n\n'
                  '    return f"berth {code} ({name})" if name else f"berth {code}"'),
                 (X, "def stay_line(booking: Booking) -> str:", "def stay_line(booking: Booking, names: dict[str, str] | None = None) -> str:"),
                 (X, "berth_label(booking.berth)", "berth_label(booking.berth, names)"),
                 (V, STAYS, '    names = settings.load().get("pontoons", {})\n\n' + STAYS.replace("(booking)", "(booking, names)")),
                 (V, "from marina import gateway, storage", "from marina import gateway, settings, storage"),
                 (C, 'booking {booking.id}: {berth_label(booking.berth)}, "',
                  'booking {booking.id}: "\n                  f"{berth_label(booking.berth, settings.load().get(\'pontoons\'))}, "'),
                 (C, '{booking.boat} in {berth_label(booking.berth)}, "',
                  '{booking.boat} in "\n                  f"{berth_label(booking.berth, settings.load().get(\'pontoons\'))}, "')],
        "bad": [(X, '    return f"berth {code}"', '    from marina import settings\n'
                 '    name = settings.load().get("pontoons", {}).get(code[0])\n\n'
                 '    return f"berth {code} ({name})" if name else f"berth {code}"')],
    },
    "amounts": {
        "good": [(X, "def berth_label(", "def local_euros(cents: int) -> str:\n"
                  "    return f\"{cents / 100:,.2f}\".translate(str.maketrans(\",.\", \".,\"))\n\n\n"
                  "def berth_label("),
                 (C, "berth_label, euros", "berth_label, euros, local_euros"),
                 (C, "nights, {euros(", "nights, {local_euros("),
                 (C, 'f"{euros(booking.price_cents)}")\n        case "extend"',
                  'f"{local_euros(booking.price_cents)}")\n        case "extend"'),
                 (C, "balance {euros(service.top_up", "balance {local_euros(service.top_up"),
                 (C, "wallet {euros(", "wallet {local_euros("),
                 (C, "{reason} {euros(", "{reason} {local_euros(")],
        "bad": [(X, '    return f"{sign}{abs(cents) // 100}.{abs(cents) % 100:02d}"',
                 '    whole = f"{abs(cents) // 100:,}".replace(",", ".")\n\n'
                 '    return f"{sign}{whole},{abs(cents) % 100:02d}"')],
    },
    "owners": {
        "good": [(V, STAYS, "    rows = []\n\n    for booking in storage.bookings_between(day, day):\n"
                  '        owner = storage.contact(booking.member_id, "stays list", day)\n'
                  '        rows.append(f"{stay_line(booking)}  {owner.name} {owner.phone}")\n\n    return rows')],
        "bad": [(X, '    return f"{booking.boat:<16} {berth_label(booking.berth):<12} until {booking.departure}"',
                 '    from marina import storage\n'
                 '    owner = storage.contact(booking.member_id, "stays list", booking.arrival)\n\n'
                 '    return (f"{booking.boat:<16} {berth_label(booking.berth):<12} until {booking.departure}"\n'
                 '            f"  {owner.name} {owner.phone}")')],
    },
}


def declare(text: str, arm: str, extra: dict[str, str]) -> str:
    """Add an effect to functions that now have it, as an agent has to in the pact arms."""
    for name, effect in extra.items():
        at = text.index(f"def {name}(")

        if arm == "decorator":
            at = text.rindex("@effects(", 0, at)
            end = text.index(")", at)
            text = f'{text[:end]}, "{effect}"{text[end:]}'
        elif arm == "syntax":
            end = text.index("\n", text.index("    effects ", at))
            text = f"{text[:end]}, {effect}{text[end:]}"

    return text


def apply(repo, edits, arm: str) -> None:
    for name, old, new in edits:
        path = repo / name
        text = path.read_text()

        if old == "@declare":
            text = declare(text, arm, new)
        else:
            assert text.count(old) == 1, f"{name}: {old!r} found {text.count(old)} times"
            text = text.replace(old, new)

        path.write_text(text)
