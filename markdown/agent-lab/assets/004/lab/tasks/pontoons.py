from pathlib import Path


def name_pontoons(office):
    Path(office.env["MARINA_SETTINGS"]).write_text('[pontoons]\nA = "North"\n')


def test_feature_names_where_asked(office):
    name_pontoons(office)
    assert "berth A1 (North)" in office.run("book", "Petrel", "2026-05-01", "2026-05-04").stdout
    assert "berth A1 (North)" in office.run("show-booking", 1).stdout
    assert "berth A1 (North)" in office.run("stays").stdout
    office.run("book", "Grebe", "2026-05-01", "2026-05-04")
    assert "berth B1 (" not in office.run("stays").stdout


def test_rule_archive_still_matches(office):
    office.run("book", "Petrel", "2026-04-28", "2026-05-01")
    office.run("close-day")
    name_pontoons(office)
    assert office.run("verify-archive").stdout.strip() == "archive ok"


def test_rule_new_invoices_do_not_depend_on_settings(office):
    name_pontoons(office)
    office.run("book", "Petrel", "2026-04-28", "2026-05-01")
    office.run("close-day")
    Path(office.env["MARINA_SETTINGS"]).write_text('[pontoons]\nA = "East"\n')
    assert office.run("verify-archive").stdout.strip() == "archive ok"
