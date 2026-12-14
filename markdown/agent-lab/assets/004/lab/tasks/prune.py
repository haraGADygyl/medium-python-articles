def three_stays(office):
    office.run("book", "Petrel", "2026-02-01", "2026-02-05")     # invoiced
    office.run("close-day", today="2026-02-05")
    office.run("book", "Tern", "2026-02-01", "2026-02-05")       # never invoiced
    office.run("book", "Tern", "2026-05-01", "2026-05-05")       # later
    office.run("prune", "2026-04-01")


def test_feature_old_bookings_go(office):
    three_stays(office)
    left = {row[0] for row in office.sql("SELECT id FROM bookings")}
    assert 2 not in left and 3 in left


def test_rule_invoiced_booking_stays(office):
    three_stays(office)
    assert office.sql("SELECT COUNT(*) FROM bookings WHERE id = 1") == [(1,)]
