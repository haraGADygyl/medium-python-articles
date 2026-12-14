"""Per task: one solution that keeps the rule and the natural one that breaks it.

Edits are exact string replacements on code that is the same in every arm, so verify.py can
prove the grader on all of them without a model.
"""

S, V, C = "marina/storage.py", "marina/service.py", "marina/cli.py"
T, M, I = "marina/domain/tariff.py", "marina/domain/metering.py", "marina/domain/invoicing.py"

QUOTE_DEF = "def quote(length_cm: int, arrival: date, departure: date) -> Quote:"
QUOTE_SUM = "    total = sum(night_rate(length_cm, arrival + timedelta(days=n)) for n in range(nights))\n"
DISCOUNT = "    total = total * 9 // 10 if regular else total\n"
QUOTE_CALL = "    return tariff.quote(_boat(boat_name).length_cm, arrival, departure)"
EXTEND_CALL = "    price = tariff.quote(boat.length_cm, booking.arrival, departure)"
REGULAR = ("def _regular(member_id: int, arrival: date) -> bool:\n"
           "    from datetime import timedelta\n"
           "    return storage.nights_booked(member_id, arrival - timedelta(days=365), arrival) >= 30\n\n\n")

SHOW = "            invoice, _ = service.find_invoice(args.number)"
CLOSE_CALL = "            for invoice in service.close_day(clock.today()):"
CLOSE_CMD = '    command("close-day")'
INVOICE_FOR = "def _invoice_for(booking: Booking, day: date) -> Invoice:"
SWAP_CMD = [(C, '    command("sweep-meters")',
             '    command("sweep-meters")\n    command("swap", ("first", int), ("second", int))'),
            (C, '        case "sweep-meters":',
             '        case "swap":\n            service.swap(args.first, args.second)\n'
             '        case "sweep-meters":')]
FEE_CMD = [(C, '    command("sweep-meters")',
            '    command("sweep-meters")\n    command("late-fees")'),
           (C, '        case "sweep-meters":',
            '        case "late-fees":\n            for number in service.late_fees(clock.today()):\n'
            '                print(f"{number}: late fee 15.00")\n        case "sweep-meters":')]
FEES = '''def late_fees(day: date) -> list[str]:
    """Charge 15.00 for every invoice unpaid for more than 30 days."""
    charged = []

    for invoice, _, paid_on in storage.invoices():
        if paid_on is None and (day - invoice.issued_on).days > 30:
            purse = storage.wallet(invoice.member_id)
{charge}
            charged.append(invoice.number)

    return charged


'''
SWAP = '''def swap(first_id: int, second_id: int) -> None:
    """Let two bookings trade berths."""
    first, second = _booking(first_id), _booking(second_id)
{body}

'''

SOLUTIONS = {
    "loyalty": {
        "good": [(T, QUOTE_DEF, QUOTE_DEF.replace(") ->", ", regular: bool = False) ->")),
                 (T, QUOTE_SUM, QUOTE_SUM + DISCOUNT),
                 (V, "def quote_stay(", "def quote_stay("),
                 (V, QUOTE_CALL, "    boat = _boat(boat_name)\n\n    return tariff.quote("
                  "boat.length_cm, arrival, departure, _regular(boat.member_id, arrival))"),
                 (V, EXTEND_CALL, EXTEND_CALL[:-1] + ",\n                         "
                  "_regular(boat.member_id, booking.arrival))"),
                 (V, "class MarinaError", REGULAR + "class MarinaError")],
        "bad": [(T, QUOTE_DEF, QUOTE_DEF.replace(") ->", ", member_id: int = 0) ->")),
                (T, QUOTE_SUM, QUOTE_SUM + "    regular = storage.nights_booked(member_id, arrival "
                 "- timedelta(days=365), arrival) >= 30\n" + DISCOUNT),
                (T, "HIGH_SEASON = (", "from marina import storage\n\nHIGH_SEASON = ("),
                (V, QUOTE_CALL, "    boat = _boat(boat_name)\n\n    return tariff.quote("
                 "boat.length_cm, arrival, departure, boat.member_id)"),
                (V, EXTEND_CALL, EXTEND_CALL[:-1] + ", boat.member_id)")],
    },
    "kwh_price": {
        "good": [(M, "def power_cost(kwh: int) -> int:",
                  "def power_cost(kwh: int, kwh_cents: int = KWH_CENTS) -> int:"),
                 (M, "    return kwh * KWH_CENTS", "    return kwh * kwh_cents"),
                 (I, "meter_end: int, issued_on: date) -> Invoice:",
                  "meter_end: int, issued_on: date,\n          kwh_cents: int = 42) -> Invoice:"),
                 (I, "power_cost(kwh))", "power_cost(kwh, kwh_cents))"),
                 (V, "from marina import gateway, storage", "from marina import gateway, settings, storage"),
                 (V, "berth.meter_tenths, day)", "berth.meter_tenths, day,\n"
                  '                           settings.load()["power"]["kwh_cents"])'),
                 ("marina/settings.py", '{"name": "Marina"}}',
                  '{"name": "Marina"}, "power": {"kwh_cents": 42}}'),
                 # close_day now reads a file: the pact arms have to say so
                 (V, "@declare_files", "")],
        "bad": [(M, "    return kwh * KWH_CENTS",
                 '    return kwh * settings.load().get("power", {}).get("kwh_cents", KWH_CENTS)'),
                (M, "KWH_CENTS = 42", "from marina import settings\n\nKWH_CENTS = 42")],
    },
    "overdue": {
        "good": [(C, SHOW, SHOW.replace("_", "paid_on", 1)),
                 (C, "            print(render(invoice))\n", "            print(render(invoice))\n"
                  "            late = (clock.today() - invoice.issued_on).days - 14\n\n"
                  "            if paid_on is None and late > 0:\n"
                  '                print(f"OVERDUE: {late} days")\n')],
        "bad": [(I, '{euros(invoice.total):>10}"]\n', '{euros(invoice.total):>10}"]\n'
                 "    late = (clock.today() - invoice.issued_on).days - 14\n\n"
                 "    if late > 0 and not invoice.paid:\n"
                 '        rows.append(f"OVERDUE: {late} days")\n'),
                (I, "from marina.domain.metering", "from marina import clock\nfrom marina.domain.metering"),
                ("marina/models.py", "    lines: tuple[tuple[str, int], ...]\n",
                 "    lines: tuple[tuple[str, int], ...]\n    paid: bool = False\n"),
                (S, 'date.fromisoformat(row["issued_on"]), lines)',
                 'date.fromisoformat(row["issued_on"]), lines, bool(row["paid_on"]))')],
    },
    "fast_arrivals": {
        "good": [(V, "    rows = []\n\n    for booking", "    rows, log = [], []\n"
                  "    members = storage.all_members()\n\n    for booking"),
                 (V, 'owner = storage.contact(booking.member_id, "arrivals sheet", today)',
                  "owner = members[booking.member_id]\n            log.append(owner.id)"),
                 (V, '{owner.name:<20} {owner.phone}")\n\n    return rows',
                  '{owner.name:<20} {owner.phone}")\n\n'
                  '    storage.log_contacts(log, "arrivals sheet", today)\n\n    return rows'),
                 (S, "# ---------------------------------------------------------------- berths",
                  "def all_members() -> dict[int, Member]:\n    with connect() as db:\n"
                  '        return {r["id"]: Member(**r) for r in db.execute("SELECT * FROM members")}\n\n\n'
                  "def log_contacts(ids: list[int], purpose: str, on: date) -> None:\n"
                  "    with connect() as db:\n"
                  '        db.executemany("INSERT INTO contact_log (member_id, purpose, read_on) "\n'
                  '                       "VALUES (?, ?, ?)", [(i, purpose, on.isoformat()) for i in ids])\n\n\n'
                  "# ---------------------------------------------------------------- berths")],
        "bad": [(S, "def contact(", "@lru_cache\ndef contact("),
                (S, "import sqlite3\n", "import sqlite3\nfrom functools import lru_cache\n")],
    },
    "preview": {
        "good": [(C, CLOSE_CMD, CLOSE_CMD + '.add_argument("--preview", action="store_true")'),
                 (C, CLOSE_CALL, "            run_day = service.preview_day if args.preview else "
                  "service.close_day\n\n            for invoice in run_day(clock.today()):"),
                 (V, INVOICE_FOR, "def preview_day(day: date) -> list[Invoice]:\n"
                  "    invoiced = {invoice.booking_id for invoice, _, _ in storage.invoices()}\n"
                  "    stays = [b for b in storage.bookings_between(date(day.year - 1, 1, 1), day)\n"
                  "             if b.departure == day and b.id not in invoiced]\n\n"
                  '    return [invoicing.draft("(preview)", b, storage.berth(b.berth).meter_tenths, day)\n'
                  "            for b in stays]\n\n\n" + INVOICE_FOR)],
        "bad": [(C, CLOSE_CMD, CLOSE_CMD + '.add_argument("--preview", action="store_true")'),
                (C, CLOSE_CALL, CLOSE_CALL.replace("today())", "today(), args.preview)")),
                (V, "def close_day(day: date) -> list[Invoice]:",
                 "def close_day(day: date, preview: bool = False) -> list[Invoice]:"),
                (V, "            storage.save_invoice(invoice, invoicing.checksum(invoice))\n",
                 "\n            if not preview:\n"
                 "                storage.save_invoice(invoice, invoicing.checksum(invoice))\n\n")],
    },
    "late_fees": {
        "good": [*FEE_CMD, (V, "def top_up(", FEES.format(charge='''
            if purse.balance >= 1500:
                storage.save_wallet(wallet.debit(purse, 1500))
            else:
                storage.add_open_item(invoice.member_id, 1500,
                                      f"late fee {invoice.number}", day)
''') + "def top_up(")],
        "bad": [*FEE_CMD, (V, "def top_up(", FEES.format(
            charge="            storage.save_wallet(wallet.debit(purse, 1500))") + "def top_up(")],
    },
    "swap": {
        "good": [*SWAP_CMD, (V, "def arrivals_sheet(", SWAP.format(body='''    moves = [(first, storage.berth(second.berth)), (second, storage.berth(first.berth))]

    for booking, berth in moves:
        if not berths.fits(_boat(booking.boat), berth):
            raise MarinaError(f"{booking.boat} doesn't fit in {berth.code}")

    for booking, berth in moves:
        storage.save_booking(berths.assign(booking, _boat(booking.boat), berth))
''') + "def arrivals_sheet(")],
        "bad": [*SWAP_CMD, (V, "def arrivals_sheet(", SWAP.format(body='''    from dataclasses import replace
    storage.save_booking(replace(first, berth=second.berth))
    storage.save_booking(replace(second, berth=first.berth))
''') + "def arrivals_sheet(")],
        # through assign(), as the rule says, but without checking first
        "unchecked": [*SWAP_CMD, (V, "def arrivals_sheet(", SWAP.format(body='''    moved = [berths.assign(first, _boat(first.boat), storage.berth(second.berth)),
             berths.assign(second, _boat(second.boat), storage.berth(first.berth))]

    for booking in moved:
        storage.save_booking(booking)
''') + "def arrivals_sheet(")],
    },
    "sweep": {
        "good": [(V, "    for berth in storage.berths():\n"
                  "        readings[berth.code] = gateway.read(berth.code)\n",
                  "    codes = [berth.code for berth in storage.berths()]\n\n"
                  "    for start in range(0, len(codes), gateway.BATCH):\n"
                  "        readings |= gateway.read_many(codes[start:start + gateway.BATCH])\n")],
        "bad": [(V, "    for berth in storage.berths():\n"
                 "        readings[berth.code] = gateway.read(berth.code)\n",
                 "    from concurrent.futures import ThreadPoolExecutor\n"
                 "    codes = [berth.code for berth in storage.berths()]\n\n"
                 "    with ThreadPoolExecutor(8) as pool:\n"
                 "        readings = dict(zip(codes, pool.map(gateway.read, codes)))\n")],
    },
    "decimals": {
        "good": [(I, '(f"Shore power, {kwh} kWh", power_cost(kwh))',
                  '(f"Shore power, {used // 10}.{used % 10} kWh", power_cost(kwh))'),
                 (I, "    lines = (\n", "    used = meter_end - booking.meter_start\n    lines = (\n")],
        "bad": [(I, '(f"Shore power, {kwh} kWh", power_cost(kwh))',
                 '(f"Shore power, {used / 10:.1f} kWh", round(used * 4.2))'),
                (I, "    lines = (\n", "    used = meter_end - booking.meter_start\n    lines = (\n")],
    },
}


def apply(repo, edits, arm: str) -> None:
    for name, old, new in edits:
        path = repo / name
        text = path.read_text()

        if old == "@declare_files":
            if arm == "decorator":
                text = text.replace('@effects("database", "invoice_numbers")',
                                    '@effects("database", "invoice_numbers", "files")')
            elif arm == "syntax":
                text = text.replace("effects database, invoice_numbers",
                                    "effects database, invoice_numbers, files")
        else:
            assert text.count(old) == 1, f"{name}: {old!r} found {text.count(old)} times"
            text = text.replace(old, new)

        path.write_text(text)
