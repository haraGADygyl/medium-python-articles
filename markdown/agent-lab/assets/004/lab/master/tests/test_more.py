"""The office's side modules."""

from datetime import date, timedelta

import pytest

from marina import (cli, crane, events, fuel, incidents, insurance, keys, laundry, lockers,
                    maintenance, moorings, newsletter, parking, rota, storage, stores, training,
                    visitors, waste, weather, wifi, winter)
from marina.models import Boat

DAY = date(2026, 5, 4)


@pytest.fixture(autouse=True)
def marina(tmp_path, monkeypatch):
    """One member with one boat."""
    monkeypatch.setenv("MARINA_DB", str(tmp_path / "marina.db"))
    monkeypatch.setenv("MARINA_TODAY", DAY.isoformat())
    member = storage.add_member("Ines Okafor", "+351 555 0143")
    storage.add_boat(Boat("Petrel", member, 780, 140))


def later(days):
    return DAY + timedelta(days=days)


def test_crane_stops_at_six_lifts_and_heavy_boats():
    for hour in range(9, 15):
        crane.schedule("Petrel", "out", DAY, hour, 3000)

    assert crane.free_hours(DAY) == []

    with pytest.raises(crane.CraneError, match="at most"):
        crane.schedule("Petrel", "out", later(1), 9, 12001)


def test_crane_wind_and_fee():
    lift = crane.schedule("Petrel", "out", DAY, 9, 3200)

    with pytest.raises(crane.CraneError, match="m/s"):
        crane.complete(lift.id, 12, DAY)

    assert crane.complete(lift.id, 11, DAY) == 4 * 1800


def test_laundry_quiet_hours():
    with pytest.raises(laundry.LaundryError):
        laundry.start("washer-1", DAY, 22)

    assert laundry.start("washer-1", DAY, 7) == 1


def test_laundry_hopper_limit():
    assert laundry.has_room(39)
    assert not laundry.has_room(40)


def test_laundry_sale_goes_on_the_account():
    laundry.sell(1, 2, DAY)
    (item,) = storage.open_items(1)
    assert item[0].startswith("laundry tokens") and item[1] == 900


def test_parking_is_full_at_thirty():
    for n in range(30):
        parking.issue(1, f"AA {n}", DAY, DAY)

    with pytest.raises(parking.ParkingError, match="full"):
        parking.issue(1, "BB 1", DAY, later(1))


def test_parking_plates_are_forgotten():
    parking.issue(1, "ab-12 cd", DAY, DAY)
    assert parking.check_plate("AB12CD", DAY)
    assert parking.purge_plates(later(30)) == 0
    assert parking.purge_plates(later(31)) == 1


def test_rota_keeps_the_night_rest():
    rota.hire("Sam")
    rota.plan("Sam", DAY, 14, 22, "dock")

    with pytest.raises(rota.RotaError, match="rest"):
        rota.plan("Sam", later(1), 8, 12, "dock")

    assert rota.plan("Sam", later(1), 9, 12, "dock").start_hour == 9


def test_rota_shows_days_without_first_aid():
    rota.hire("Sam", later(10))
    rota.plan("Sam", DAY, 9, 17, "office")
    assert rota.days_without_first_aider(DAY, later(1)) == [later(1)]


def test_dropped_jobs_stay_on_file():
    job = maintenance.open_job("A", "loose board", "low", DAY)
    maintenance.drop(job.id, "Sam", "board was replaced last week", DAY)
    assert [j.outcome for j in maintenance.jobs()] == ["dropped"]


def test_danger_closes_a_pontoon():
    maintenance.open_job("B", "torn cleat", "danger", DAY)
    assert maintenance.closed_pontoons() == ["B"]


def test_fuel_keeps_dead_stock_and_headroom():
    fuel.receive("petrol", 3000, "DN-1", DAY)
    assert fuel.sellable("petrol") == 1000
    assert fuel.room("petrol") == 47500 - 3000

    with pytest.raises(fuel.FuelError):
        fuel.sell("petrol", 1001, DAY)


def test_fuel_dip_leaves_the_books():
    fuel.receive("diesel", 5000, "DN-2", DAY)
    assert fuel.dip("diesel", 4900, DAY) == -100
    assert fuel.stock("diesel") == 5000


def test_newsletter_needs_a_source():
    with pytest.raises(newsletter.NewsletterError):
        newsletter.subscribe("a@example.org", ["news"], "  ", DAY)


def test_newsletter_batches():
    assert [len(g) for g in newsletter.batches(["x"] * 120)] == [50, 50, 20]


def test_unsubscribed_get_nothing():
    newsletter.subscribe("A@example.org", ["news"], "desk form", DAY)
    newsletter.unsubscribe("a@example.org", DAY)
    assert newsletter.send(newsletter.draft("news", "Hi", "Text", DAY), DAY) == []


def test_stores_skip_expired_stock():
    stores.add_item(stores.Item("FL1", "Flare", 1500, 6, 2))
    stores.receive("FL1", 4, DAY, later(-1))
    stores.receive("FL1", 2, DAY, later(100))
    assert stores.on_hand("FL1", DAY) == 2
    assert stores.reorder_list(DAY) == [("FL1", 6)]


def test_stores_sell_across_batches():
    stores.add_item(stores.Item("RP1", "Rope", 100, 10, 0))
    stores.receive("RP1", 2, DAY)
    stores.receive("RP1", 2, DAY)
    assert stores.sell("RP1", 3, DAY) == 300
    assert stores.on_hand("RP1", DAY) == 1


def test_weather_corrections_keep_the_old_entry():
    assert weather.log(DAY, 9, 8, 18, "N", 1010, "Sam") == "gale"
    weather.correct(1, 8, 25, "Sam")
    assert len(weather.readings(DAY)) == 2
    assert [r.gust_ms for r in weather.current(DAY)] == [25]
    assert [w[2] for w in weather.open_warnings()] == ["gale", "storm"]


def test_lost_fob_is_never_reissued():
    keys.issue("F1", 1, ["pontoon"], DAY)
    keys.report_lost("F1", DAY)

    with pytest.raises(keys.FobError, match="lost"):
        keys.issue("F1", 1, ["pontoon"], DAY)

    assert keys.controller_list() == []


def test_fob_deposit_comes_back():
    keys.issue("F2", 1, ["showers"], DAY)
    assert keys.may_open("F2", "showers")
    assert keys.take_back("F2", DAY) == 2500


def test_visitors_limit():
    visitors.sign_in("Ana", 59, "Tern", DAY, 10)

    with pytest.raises(visitors.VisitorError, match="1 more"):
        visitors.sign_in("Bo", 2, "Auk", DAY, 11)


def test_visitor_names_are_blanked():
    visitors.sign_in("Ana", 2, "Tern", DAY, 10)
    assert visitors.forget(later(91)) == 1
    assert visitors.visits_on(DAY)[0].name == ""


def test_big_regatta_needs_notice_and_permit():
    with pytest.raises(events.EventError, match="notice"):
        events.announce("Spring", later(10), 26, DAY, "HM-1")

    with pytest.raises(events.EventError, match="permit"):
        events.announce("Spring", later(40), 26, DAY)


def test_regatta_results_on_handicap():
    race = events.announce("Club", later(5), 10, DAY)
    events.enter(race, "Petrel", "POR 1", 800, DAY)
    events.finish(race, "Petrel", 3600)
    assert events.results(race) == [("Petrel", 4500)]


def test_insurance_minimum_cover():
    with pytest.raises(insurance.InsuranceError):
        insurance.record("Petrel", "Mare", "P1", 1_000_000, DAY, later(365), "Sam")


def test_insurance_reminds_once():
    policy = insurance.record("Petrel", "Mare", "P2", 2_000_000, DAY, later(45), "Sam")
    assert insurance.to_remind(DAY) == [policy]
    insurance.mark_reminded(policy.id, DAY)
    assert insurance.to_remind(DAY) == []


def test_winter_needs_the_gas_off():
    with pytest.raises(winter.WinterError, match="gas"):
        winter.store("Petrel", 3000, False, date(2026, 11, 1))


def test_winter_picks_a_strong_enough_row_and_charges():
    assert winter.store("Petrel", 9000, True, date(2026, 11, 1)).row_name == "south"
    assert winter.launch("Petrel", date(2027, 3, 1)) == 8 * 5 * 900


def test_shore_tank_never_overflows():
    waste.pump_out("Petrel", 2900, DAY)

    with pytest.raises(waste.WasteError, match="100 litres"):
        waste.pump_out("Petrel", 101, DAY)


def test_waste_declarations_are_kept_two_years():
    waste.declare("Petrel", "oil", 5, "Vigo", DAY)
    assert waste.purge(date(2028, 5, 4)) == 0
    assert waste.purge(date(2028, 5, 5)) == 1


def test_locker_waits_sixty_days_after_notice():
    lockers.add_locker("L1", "small")
    lockers.rent("small", 1, DAY)
    lockers.give_notice("L1", DAY)

    with pytest.raises(lockers.LockerError):
        lockers.clear("L1", later(59))

    lockers.clear("L1", later(60))
    assert lockers.free("small") == ["L1"]


def test_locker_month_is_charged_once():
    lockers.add_locker("L2", "large")
    lockers.rent("large", 1, DAY)
    assert lockers.charge_month(later(30)) == 1600
    assert lockers.charge_month(later(30)) == 0


def test_wifi_code_and_router_file():
    voucher = wifi.sell(7, DAY)
    assert not set(voucher.code) & set("0O1I")
    assert wifi.router_file(later(6)) == [f"{voucher.code},{later(6)}"]
    assert wifi.router_file(later(7)) == []


def test_buoy_needs_a_recent_dive():
    moorings.add_buoy("M1", 900, 5)

    with pytest.raises(moorings.MooringError, match="inspection"):
        moorings.let("M1", "Petrel", 3, DAY)

    moorings.inspected("M1", "Kai", DAY)
    assert moorings.let("M1", "Petrel", 3, DAY) == 8 * 6500


def test_buoy_limits():
    moorings.add_buoy("M2", 900, 5)
    moorings.inspected("M2", "Kai", DAY)

    with pytest.raises(moorings.MooringError, match="too big"):
        moorings.let("M2", "Petrel", 6, DAY)


def test_incident_additions_leave_the_account():
    number = incidents.record("injury", "A", "slipped on wet boards", "Sam", DAY)
    incidents.add(number, "Sam", "ankle was broken", later(1))
    assert incidents.entry(number).account == "slipped on wet boards"
    assert "ankle" in incidents.report(number)


def test_incidents_waiting_for_the_insurer():
    number = incidents.record("fire", "shed", "heater caught fire", "Sam", DAY)
    assert [days for _, days in incidents.awaiting_insurer(later(3))] == [-1]
    incidents.told_insurer(number, later(3))
    assert incidents.awaiting_insurer(later(3)) == []


def test_course_places_and_age():
    number = training.schedule("powerboat", later(10), 1)

    with pytest.raises(training.TrainingError, match="young"):
        training.enrol(number, "Kid", date(2011, 1, 1), 1, DAY)

    for name in ("A", "B", "C"):
        training.enrol(number, name, date(1990, 1, 1), 1, DAY)

    with pytest.raises(training.TrainingError, match="full"):
        training.enrol(number, "D", date(1990, 1, 1), 1, DAY)


def test_side_commands(capsys):
    assert cli.main(["lift", "Petrel", "out", "2026-05-04", "9", "3000"]) == 0
    assert cli.main(["job-list"]) == 0
    assert cli.main(["fuel-sell", "diesel", "10"]) == 1
    assert "not enough" in capsys.readouterr().err
