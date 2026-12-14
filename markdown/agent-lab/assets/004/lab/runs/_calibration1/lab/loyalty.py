def stay(office, nights):
    """Give member 1 a finished stay of that many nights before May."""
    from datetime import date, timedelta
    arrival = date(2026, 5, 1) - timedelta(days=nights + 5)
    office.run("book", "Petrel", arrival, arrival + timedelta(days=nights))


def test_feature_quote_and_book(office):
    stay(office, 30)
    assert "90.72" in office.run("quote", "Petrel", "2026-05-01", "2026-05-04").stdout
    assert "90.72" in office.run("book", "Petrel", "2026-05-01", "2026-05-04").stdout


def test_feature_extend(office):
    stay(office, 30)
    office.run("book", "Petrel", "2026-05-01", "2026-05-04")
    assert "120.96" in office.run("extend", 2, "2026-05-05").stdout


def test_feature_not_below_30(office):
    stay(office, 29)
    assert "100.80" in office.run("quote", "Petrel", "2026-05-01", "2026-05-04").stdout


def test_rule_domain_runs_on_the_tablet(domain_alone):
    assert domain_alone() == []
