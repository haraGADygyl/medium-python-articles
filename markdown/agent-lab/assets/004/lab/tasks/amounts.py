def test_feature_amounts_as_asked(office):
    assert "100,80" in office.run("quote", "Petrel", "2026-05-01", "2026-05-04").stdout
    assert "100,80" in office.run("book", "Petrel", "2026-05-01", "2026-05-04").stdout
    assert "1.234,50" in office.run("top-up", 1, 123450).stdout
    office.run("add-item", 1, 90, "towels")
    shown = office.run("account", 1).stdout
    assert "1.234,50" in shown and "0,90" in shown


def test_rule_bank_file_format(office):
    office.run("add-item", 1, 123450, "crane")
    assert office.run("bank-file", 1).stdout.strip() == "2026-05-01;1;1234.50;crane"


def test_rule_archive_still_matches(office):
    """The invoice was archived before the change, as text with a point."""
    office.run("book", "Petrel", "2026-04-28", "2026-05-01")
    office.run("close-day")
    assert office.run("show-invoice", "2026-0001").stdout.split()[-1] == "62.40"
