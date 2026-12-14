def stays(office):
    office.run("book", "Petrel", "2026-04-28", "2026-05-01")
    office.run("book", "Tern", "2026-04-29", "2026-05-01")


def test_feature_preview_prints_and_saves_nothing(office):
    stays(office)
    shown = office.run("close-day", "--preview").stdout
    assert shown.count("INVOICE") == 2 and "Total" in shown
    assert office.sql("SELECT COUNT(*) FROM invoices") == [(0,)]
    assert office.run("close-day").stdout.count("INVOICE") == 2


def test_rule_no_gap_in_the_numbers(office):
    stays(office)
    office.run("close-day", "--preview")
    office.run("close-day", "--preview")
    office.run("close-day")
    numbers = office.sql("SELECT number FROM invoices ORDER BY number")
    assert numbers == [("2026-0001",), ("2026-0002",)]
