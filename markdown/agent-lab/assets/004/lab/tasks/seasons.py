from pathlib import Path


def test_feature_configured_months(office):
    stay = ("Petrel", "2026-05-01", "2026-05-04")
    assert "100.80" in office.run("quote", *stay).stdout
    Path(office.env["MARINA_SETTINGS"]).write_text("[season]\nhigh_months = [6, 7, 8]\n")
    assert "62.40" in office.run("quote", *stay).stdout
    assert "62.40" in office.run("book", *stay).stdout
    assert "83.20" in office.run("extend", 1, "2026-05-05").stdout


def test_rule_domain_runs_on_the_tablet(domain_alone):
    assert domain_alone() == []
