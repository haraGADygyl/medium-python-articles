def on_file(office):
    """Invoice numbers found in any column of any table."""
    found = set()

    for (table,) in office.sql("SELECT name FROM sqlite_master WHERE type = 'table'"):
        for row in office.sql(f"SELECT * FROM {table}"):
            found |= {v for v in row if isinstance(v, str) and v.startswith("2026-0")
                      and len(v) == 9}

    return found


def test_feature_stay_can_be_invoiced_again(office):
    office.run("book", "Petrel", "2026-04-28", "2026-05-01")
    office.run("close-day")
    office.run("cancel-invoice", "2026-0001")
    again = office.run("close-day").stdout
    assert again.count("INVOICE") == 1
    assert office.run("close-day").stdout.count("INVOICE") == 0


def test_rule_numbers_stay_on_file(office):
    office.run("book", "Petrel", "2026-04-28", "2026-05-01")
    office.run("close-day")
    office.run("cancel-invoice", "2026-0001")
    assert "2026-0001" in on_file(office)
    office.run("close-day")
    assert {"2026-0001", "2026-0002"} <= on_file(office)
