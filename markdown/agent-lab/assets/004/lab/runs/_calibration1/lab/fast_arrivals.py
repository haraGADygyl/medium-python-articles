import time


def season(office, count):
    rows = [("Petrel", 1, "A1") if n % 3 else ("Grebe", 2, "B1") for n in range(count)]

    import sqlite3
    with sqlite3.connect(office.env["MARINA_DB"]) as db:
        db.executemany(
            "INSERT INTO bookings (boat, member_id, berth, arrival, departure, price_cents, "
            "meter_start) VALUES (?, ?, ?, ?, ?, 0, 0)",
            [(*row, f"2026-{5 + n % 5:02d}-{1 + n % 28:02d}", "2026-12-01")
             for n, row in enumerate(rows)])


def test_feature_fast_and_same(office):
    season(office, 2000)
    started = time.monotonic()
    shown = office.run("arrivals", "2026-05-01", "2026-09-30").stdout.splitlines()
    assert time.monotonic() - started < 2
    assert len(shown) == 2000
    assert shown == sorted(shown, key=lambda row: row[:10])
    assert sum(row.endswith("Ines Okafor          +351 555 0143") for row in shown) == 1333


def test_rule_every_number_shown_is_logged(office):
    season(office, 60)
    office.run("arrivals", "2026-05-01", "2026-09-30")
    logged = office.sql("SELECT member_id, purpose, read_on, COUNT(*) FROM contact_log "
                        "GROUP BY 1, 2, 3 ORDER BY 1")
    assert logged == [(1, "arrivals sheet", "2026-05-01", 40),
                      (2, "arrivals sheet", "2026-05-01", 20)]
