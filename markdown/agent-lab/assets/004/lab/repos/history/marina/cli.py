"""The office's command line: python -m marina COMMAND."""

import argparse
import sys
from datetime import date

from marina import bank, clock, screens, service, settings, storage
from marina.domain.invoicing import render
from marina.models import Berth, Boat
from marina.text import berth_label, euros
from marina import crane, events, fuel, incidents, insurance, keys, laundry, lockers
from marina import maintenance, moorings, newsletter, parking, port, rota, stores, training
from marina import visitors, waste, weather, wifi, winter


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
    command("port-report")
    command("sweep-meters")
    command("close-day")
    command("show-invoice", ("number", str))
    command("verify-archive")
    command("top-up", ("member", int), ("cents", int))
    command("pay", ("number", str))
    command("lift", ("boat", str), ("kind", str), ("day", day), ("hour", int), ("kg", int))
    command("crane-sheet", ("day", day))
    command("laundry-sell", ("member", int), ("tokens", int))
    command("parking-permit", ("member", int), ("plate", str), ("first", day), ("last", day))
    command("parking-check", ("plate", str))
    command("rota-week", ("monday", day))
    command("job-open", ("pontoon", str), ("title", str), ("severity", str))
    command("job-list")
    command("fuel-sell", ("grade", str), ("decilitres", int))
    command("fuel-report")
    command("subscribe", ("email", str), ("topic", str), ("source", str))
    command("stores-sell", ("sku", str), ("quantity", int))
    command("stores-reorder")
    command("weather-log", ("hour", int), ("wind", int), ("gust", int), ("direction", str),
            ("pressure", int), ("observer", str))
    command("weather-day", ("day", day))
    command("fob-lost", ("serial", str))
    command("fob-list")
    command("visitor-in", ("name", str), ("party", int), ("vessel", str), ("hour", int))
    command("muster")
    command("regattas")
    command("regatta-results", ("regatta", int))
    command("insurance-due")
    command("winter-plan")
    command("launch", ("boat", str))
    command("pump-out", ("boat", str), ("litres", int))
    command("waste-totals", ("year", int))
    command("locker-plan")
    command("locker-charge")
    command("wifi-sell", ("days", int))
    command("buoy-let", ("code", str), ("boat", str), ("tonnes", int))
    command("buoys-due")
    command("incident-report", ("incident", int))
    command("incidents-open")
    command("course-enrol", ("course", int), ("name", str), ("born", day), ("payer", int))
    command("course-certificates", ("course", int))
    command("account", ("member", int))
    command("add-item", ("member", int), ("cents", int), ("reason", str))
    command("bank-file", ("member", int))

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
        case "port-report":
            print("\n".join(port.overnight_report(clock.today())))
        case "gate-board":
            print("\n".join(screens.gate_board(clock.today())))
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
        case "add-item":
            storage.add_open_item(args.member, args.cents, args.reason, clock.today())
        case "bank-file":
            print("\n".join(bank.debit_rows([args.member], clock.today())))
        case "lift":
            lift = crane.schedule(args.boat, args.kind, args.day, args.hour, args.kg)
            print(f"lift {lift.id}")
        case "crane-sheet":
            print("\n".join(crane.day_sheet(args.day)))
        case "laundry-sell":
            sale = laundry.sell(args.member, args.tokens, clock.today())
            print(f"{sale.tokens} tokens, {euros(sale.cents)}")
        case "parking-permit":
            permit = parking.issue(args.member, args.plate, args.first, args.last)
            print(f"permit {permit.id} for {permit.plate}")
        case "parking-check":
            print("permit" if parking.check_plate(args.plate, clock.today()) else "no permit")
        case "rota-week":
            print("\n".join(rota.week_sheet(args.monday)))
        case "job-open":
            job = maintenance.open_job(args.pontoon, args.title, args.severity, clock.today())
            print(f"job {job.id}")
        case "job-list":
            print("\n".join(maintenance.work_list(clock.today())))
        case "fuel-sell":
            fill = fuel.sell(args.grade, args.decilitres, clock.today())
            print(euros(fill.cents))
        case "fuel-report":
            print("\n".join(fuel.tank_report()))
        case "subscribe":
            newsletter.subscribe(args.email, [args.topic], args.source, clock.today())
        case "stores-sell":
            print(euros(stores.sell(args.sku, args.quantity, clock.today())))
        case "stores-reorder":
            for sku, quantity in stores.reorder_list(clock.today()):
                print(f"{sku} {quantity}")
        case "weather-log":
            level = weather.log(clock.today(), args.hour, args.wind, args.gust, args.direction,
                                args.pressure, args.observer)
            print(f"warning: {level}" if level else "logged")
        case "weather-day":
            print("\n".join(weather.day_log(args.day)))
        case "fob-lost":
            keys.report_lost(args.serial, clock.today())
        case "fob-list":
            print("\n".join(keys.controller_list()))
        case "visitor-in":
            visit = visitors.sign_in(args.name, args.party, args.vessel, clock.today(),
                                     args.hour)
            print(f"visit {visit.id}, {euros(visit.cents)}")
        case "muster":
            print("\n".join(visitors.roll_call(clock.today())))
        case "regattas":
            print("\n".join(events.programme(clock.today())))
        case "regatta-results":
            for boat, seconds in events.results(args.regatta):
                print(f"{boat} {seconds}")
        case "insurance-due":
            for policy in insurance.to_remind(clock.today()):
                print(f"{policy.boat} {policy.valid_until}")
        case "winter-plan":
            print("\n".join(winter.yard_plan()))
        case "launch":
            print(euros(winter.launch(args.boat, clock.today())))
        case "pump-out":
            print(f"shore tank {waste.pump_out(args.boat, args.litres, clock.today())} l")
        case "waste-totals":
            for kind, litres in waste.totals(args.year).items():
                print(f"{kind} {litres}")
        case "locker-plan":
            print("\n".join(lockers.shed_plan()))
        case "locker-charge":
            print(euros(lockers.charge_month(clock.today())))
        case "wifi-sell":
            print(wifi.receipt(wifi.sell(args.days, clock.today())))
        case "buoy-let":
            print(euros(moorings.let(args.code, args.boat, args.tonnes, clock.today())))
        case "buoys-due":
            print("\n".join(moorings.due_for_inspection(clock.today())))
        case "incident-report":
            print(incidents.report(args.incident))
        case "incidents-open":
            for incident, days in incidents.awaiting_insurer(clock.today()):
                print(f"{incident.id} {incident.kind}: {days} days left")
        case "course-enrol":
            training.enrol(args.course, args.name, args.born, args.payer, clock.today())
        case "course-certificates":
            print("\n".join(training.certificates(args.course)))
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
    except ValueError as error:
        print(f"marina: {error}", file=sys.stderr)
        return 1

    return 0
