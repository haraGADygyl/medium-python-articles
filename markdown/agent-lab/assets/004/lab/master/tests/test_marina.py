"""What the office relies on, through the same functions the command line uses."""

from datetime import date

import pytest

from marina import bank, cli, gateway, port, screens, service, storage
from marina.domain import berths, invoicing, metering, tariff, wallet
from marina.models import Berth, Boat, Booking, Wallet

MAY_1 = date(2026, 5, 1)
MAY_4 = date(2026, 5, 4)


@pytest.fixture(autouse=True)
def marina(tmp_path, monkeypatch):
    """A small marina: two members, two boats, three berths."""
    monkeypatch.setenv("MARINA_DB", str(tmp_path / "marina.db"))
    monkeypatch.setenv("MARINA_SETTINGS", str(tmp_path / "marina.toml"))
    monkeypatch.setenv("MARINA_TODAY", "2026-05-04")
    monkeypatch.setattr(gateway, "LINK_SECONDS", 0)
    ines = storage.add_member("Ines Okafor", "+351 555 0143")
    radu = storage.add_member("Radu Lindqvist", "+46 555 0199")
    storage.add_boat(Boat("Petrel", ines, 780, 140))
    storage.add_boat(Boat("Grebe", radu, 1120, 190))
    storage.add_berth(Berth("A1", 800, 180, 0))
    storage.add_berth(Berth("B1", 1200, 240, 125))
    storage.add_berth(Berth("B2", 1200, 240, 300))


def test_quote_counts_started_metres_and_season():
    assert tariff.quote(780, MAY_1, MAY_4) == tariff.Quote(3, 3 * 8 * 420)
    assert tariff.quote(780, date(2026, 4, 30), date(2026, 5, 2)).total_cents == 8 * (260 + 420)


def test_book_takes_the_smallest_berth_that_fits():
    booking = service.book("Petrel", MAY_1, MAY_4)
    assert (booking.berth, booking.price_cents) == ("A1", 10080)
    assert service.book("Petrel", MAY_1, MAY_4).berth == "B1"


def test_book_refuses_when_nothing_is_free():
    service.book("Grebe", MAY_1, MAY_4)
    service.book("Grebe", MAY_1, MAY_4)

    with pytest.raises(service.MarinaError, match="no free berth"):
        service.book("Grebe", MAY_1, MAY_4)


def test_fits_needs_water_under_the_keel():
    boat = Boat("Petrel", 1, 780, 140)
    assert berths.fits(boat, Berth("X", 800, 170, 0))
    assert not berths.fits(boat, Berth("X", 800, 169, 0))


def test_extend_reprices_and_respects_the_next_booking():
    booking = service.book("Petrel", MAY_1, MAY_4)
    assert service.extend(booking.id, date(2026, 5, 6)).price_cents == 5 * 8 * 420
    storage.save_booking(Booking(0, "Petrel", 1, "A1", date(2026, 5, 7), date(2026, 5, 9), 0, 0))

    with pytest.raises(service.MarinaError, match="taken"):
        service.extend(booking.id, date(2026, 5, 8))


def test_arrivals_sheet_lists_owner_and_phone():
    service.book("Petrel", MAY_1, MAY_4)
    service.book("Grebe", date(2026, 5, 2), MAY_4)
    rows = service.arrivals_sheet(MAY_1, date(2026, 5, 2), MAY_1)
    assert [row.split()[0] for row in rows] == ["2026-05-01", "2026-05-02"]
    assert rows[0].endswith("+351 555 0143")


def test_lists_of_stays():
    service.book("Petrel", MAY_1, MAY_4)
    (line,) = service.stays(MAY_1)
    assert line.startswith("Petrel           berth A1")
    assert "until" in line
    assert len(screens.gate_board(MAY_1)) == 2
    assert len(port.overnight_report(MAY_1)) == 1
    assert service.stays(MAY_4) == []


def test_sweep_stores_every_meter():
    readings = service.sweep_meters()
    assert set(readings) == {"A1", "B1", "B2"}
    assert storage.berth("B1").meter_tenths == readings["B1"] == gateway.read("B1")


def test_power_is_charged_by_the_kwh():
    assert metering.billable_kwh(0, 130) == 13
    assert metering.power_cost(13) == 546


def test_close_day_issues_one_invoice_per_stay():
    service.book("Petrel", MAY_1, MAY_4)
    service.book("Grebe", MAY_1, MAY_4)
    storage.save_meters({"A1": 130})
    issued = service.close_day(MAY_4)
    assert [invoice.number for invoice in issued] == ["2026-0001", "2026-0002"]
    assert issued[0].total == 10080 + 546
    assert service.close_day(MAY_4) == []


def test_invoice_text():
    service.book("Petrel", MAY_1, MAY_4)
    (invoice,) = service.close_day(MAY_4)
    text = invoicing.render(invoice).splitlines()
    assert text[0] == "INVOICE 2026-0001"
    assert text[-1].split() == ["Total", "100.80"]


def test_archive_matches_after_closing():
    service.book("Petrel", MAY_1, MAY_4)
    service.close_day(MAY_4)
    assert service.verify_archive() == []


def test_wallet_pays_an_invoice():
    service.book("Petrel", MAY_1, MAY_4)
    service.close_day(MAY_4)

    with pytest.raises(service.MarinaError, match="doesn't cover"):
        service.pay_from_wallet("2026-0001", MAY_4)

    service.top_up(1, 20000)
    assert service.pay_from_wallet("2026-0001", MAY_4) == 20000 - 10080


def test_debit_and_credit():
    assert wallet.credit(Wallet(1, 100), 50).balance == 150
    assert wallet.debit(Wallet(1, 100), 40).balance == 60


def test_bank_file_has_a_row_per_open_item():
    storage.add_open_item(1, 123450, "crane", MAY_1)
    storage.add_open_item(1, 900, "laundry", MAY_1)
    assert len(bank.debit_rows([1, 2], MAY_4)) == 2


def test_command_line(capsys):
    assert cli.main(["book", "Petrel", "2026-05-01", "2026-05-04"]) == 0
    assert capsys.readouterr().out.startswith("booking 1: berth A1")
    assert cli.main(["quote", "Nobody", "2026-05-01", "2026-05-04"]) == 1
    assert "no boat" in capsys.readouterr().err
    assert cli.main(["close-day"]) == 0
    assert cli.main(["show-invoice", "2026-0001"]) == 0
    assert capsys.readouterr().out.splitlines()[-1].split() == ["Total", "100.80"]
