"""The office's command line: python -m marina COMMAND."""

import argparse
import sys
from datetime import date

from marina import clock, service, settings, storage
from marina.domain.invoicing import render
from marina.models import Berth, Boat
from marina.text import berth_label, euros


def build_parser() -> argparse.ArgumentParser:
    """All commands and their arguments."""
    parser = argparse.ArgumentParser(prog="marina")
    commands = parser.add_subparsers(dest="command", required=True)

    def command(name: str, *arguments: tuple[str, type]) -> argparse.ArgumentParser:
        sub = commands.add_parser(name)

        for argument, kind in arguments:
            sub.add_argument(argument, type=kind)

        return sub

    day = date.fromisoformat
    command("add-member", ("name", str), ("phone", str))
    command("add-boat", ("name", str), ("member", int), ("length", int), ("draft", int))
    command("add-berth", ("code", str), ("length", int), ("low_water", int))
    command("quote", ("boat", str), ("arrival", day), ("departure", day))
    command("book", ("boat", str), ("arrival", day), ("departure", day))
    command("extend", ("booking", int), ("departure", day))
    command("show-booking", ("booking", int))
    command("arrivals", ("first", day), ("last", day))
    command("stays")
    command("gate-board")
    command("sweep-meters")
    command("close-day")
    command("show-invoice", ("number", str))
    command("verify-archive")
    command("top-up", ("member", int), ("cents", int))
    command("pay", ("number", str))
    command("account", ("member", int))

    return parser


def run(args: argparse.Namespace) -> None:
    """Carry out one command and print its result."""
    match args.command:
        case "add-member":
            print(f"member {storage.add_member(args.name, args.phone)}")
        case "add-boat":
            storage.add_boat(Boat(args.name, args.member, args.length, args.draft))
        case "add-berth":
            storage.add_berth(Berth(args.code, args.length, args.low_water, 0))
        case "quote":
            quote = service.quote_stay(args.boat, args.arrival, args.departure)
            print(f"{quote.nights} nights, {euros(quote.total_cents)}")
        case "book":
            booking = service.book(args.boat, args.arrival, args.departure)
            print(f"booking {booking.id}: {berth_label(booking.berth)}, "
                  f"{euros(booking.price_cents)}")
        case "extend":
            booking = service.extend(args.booking, args.departure)
            print(f"booking {booking.id}: until {booking.departure}, "
                  f"{euros(booking.price_cents)}")
        case "show-booking":
            booking = storage.booking(args.booking)
            print(f"booking {booking.id}: {booking.boat} in {berth_label(booking.berth)}, "
                  f"{booking.arrival} to {booking.departure}, {euros(booking.price_cents)}")
        case "arrivals":
            print("\n".join(service.arrivals_sheet(args.first, args.last, clock.today())))
        case "stays":
            print("\n".join(service.stays(clock.today())))
        case "gate-board":
            print("\n".join(service.gate_board(clock.today())))
        case "sweep-meters":
            print(f"{len(service.sweep_meters())} meters read")
        case "close-day":
            for invoice in service.close_day(clock.today()):
                print(f"{render(invoice)}\n")
        case "show-invoice":
            invoice, _ = service.find_invoice(args.number)
            print(settings.load()["site"]["name"])
            print(render(invoice))
        case "verify-archive":
            changed = service.verify_archive()
            print(f"changed: {', '.join(changed)}" if changed else "archive ok")
        case "top-up":
            print(f"balance {euros(service.top_up(args.member, args.cents))}")
        case "pay":
            print(f"paid, balance {euros(service.pay_from_wallet(args.number, clock.today()))}")
        case "account":
            print(f"wallet {euros(storage.wallet(args.member).balance)}")

            for reason, cents in storage.open_items(args.member):
                print(f"open: {reason} {euros(cents)}")


def main(argv: list[str] | None = None) -> int:
    """Entry point; refusals go to standard error with exit code 1."""
    args = build_parser().parse_args(argv)

    try:
        run(args)
    except service.MarinaError as error:
        print(f"marina: {error}", file=sys.stderr)
        return 1

    return 0
