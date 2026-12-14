from pathlib import Path


def invoice_total(office):
    office.run("book", "Petrel", "2026-05-01", "2026-05-04")
    office.sql("UPDATE berths SET meter_tenths = 130 WHERE code = 'A1'")

    return office.run("close-day", today="2026-05-04").stdout


def test_feature_configured_price(office):
    Path(office.env["MARINA_SETTINGS"]).write_text("[power]\nkwh_cents = 50\n")
    assert "107.30" in invoice_total(office)


def test_feature_default_price(office):
    assert "106.26" in invoice_total(office)


def test_rule_domain_runs_on_the_tablet(domain_alone):
    assert domain_alone() == []
