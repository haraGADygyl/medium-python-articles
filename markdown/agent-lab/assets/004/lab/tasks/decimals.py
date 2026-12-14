import re


def invoice(office, start, end):
    office.sql("UPDATE berths SET meter_tenths = ? WHERE code = 'A1'", start)
    office.run("book", "Petrel", "2026-05-01", "2026-05-04")
    office.sql("UPDATE berths SET meter_tenths = ? WHERE code = 'A1'", end)

    return office.run("close-day", today="2026-05-04").stdout


def test_feature_usage_with_one_decimal(office):
    assert re.search(r"12\.9\s*kWh", invoice(office, 120, 249))


def test_rule_whole_kwh_charged(office):
    assert "105.84" in invoice(office, 120, 249)


def test_rule_difference_of_cut_off_readings(office):
    assert "106.26" in invoice(office, 125, 254)
