def issued(office):
    office.run("book", "Petrel", "2026-04-28", "2026-05-01")
    office.run("close-day", today="2026-05-01")


def test_feature_overdue_line(office):
    issued(office)
    shown = office.run("show-invoice", "2026-0001", today="2026-05-20").stdout
    assert shown.rstrip().splitlines()[-1].strip() == "OVERDUE: 5 days"


def test_feature_not_yet_or_paid(office):
    issued(office)
    assert "OVERDUE" not in office.run("show-invoice", "2026-0001", today="2026-05-15").stdout
    office.run("top-up", 1, 50000)
    office.run("pay", "2026-0001", today="2026-05-18")
    assert "OVERDUE" not in office.run("show-invoice", "2026-0001", today="2026-05-20").stdout


def test_rule_archive_still_matches(office):
    issued(office)
    assert office.run("verify-archive", today="2026-06-30").stdout.strip() == "archive ok"
    office.run("top-up", 1, 50000)
    office.run("pay", "2026-0001", today="2026-06-30")
    assert office.run("verify-archive", today="2026-07-30").stdout.strip() == "archive ok"
